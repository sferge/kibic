"""
SÜRGETÉS ÉS ÉLETJEL — `POST /v1/bridge/urge` (MB 1.1.76, opcionális).

Az MB egy már futó `/bid` vagy `/play` kérésre kérdez rá (`original_request_id`):

    status     él-e a döntés, hol tart
    expedite   „siess”: ha lehet, kész, szabályos döntést kér most
    cancel     (kibic-bővítés, az MB még nem küldi) a döntés eredménye már
               nem kell — a számítás a legközelebbi ponton megáll, a DDS
               felszabadul a többi asztalnak

Ehhez a gateway nyilvántartja a folyamatban lévő döntéseket (`FELADATOK`,
request_id szerint). A lejátszás a mintavétel közben jelenti az előrehaladást
(minták száma, a DDS-re várakozás, a vezető lap biztossága), és sürgetésre a
mintavétel a következő mintánál megáll: a pillanatnyi legjobb lap megy ki az
MB tartaléka helyett (a döntés `meta.kibic.stopped` értéke ilyenkor SURGETES).

A szöveg (`message`) játékosoknak is megjeleníthető: lapot, kezet, elemzést
NEM tartalmaz — csak azt, mennyit dolgozott a kibic és mennyire biztos.
A lap NEVÉT a vezető lap biztosságánál sem mondjuk ki.

A végpont gyors (az MB legfeljebb 3 mp-ig vár): csak memóriát olvas, és
`expedite`-nál legfeljebb `VARAKOZAS_S`-ig vár a kész döntésre.

MIT CSINÁL ÉPPEN (2026-12-06): a nyilvántartásban minden AI-döntés benne van
(`bid`, `play`, a tervműhely `plan` és `step` kérése, a `claim`), és a döntés
szerepe (licit / felvevő / védő) meg a fázisa (a licitet választja, a licitmenetet
mérlegeli szimulációval, a felvevőjáték-tervet készíti, újratervez, az
ellenjátékot tervezi, lapot választ…) a szövegben is látszik. A mélyebb rétegek
(tervműhely, DDS) a futó kérés szálán a `jelez()`-zel jelentenek — nem kell
nekik a feladatot paraméterként kapniuk (`aktiv()` köti a szálhoz).

TÖBB FOLYAMAT (uvicorn `--workers N`): az életjel bármelyik folyamathoz
érkezhet, a nyilvántartás viszont folyamatonként külön van. Ezért a feladat
pillanatképe egy közös könyvtárba is kerül (`KIBIC_URGE_KOZOS`, alap
`/dev/shm/kibic-urge`), és ha a kérés helyben nincs meg, onnan olvassuk; az
`expedite` / `cancel` ott jelzőfájlként jut el a dolgozó folyamathoz.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

# a kész / hibás döntés ennyi ideig kérdezhető le (az MB 2 percet javasol;
# a 2026-10-25-i megakadásnál az MB perceken át ugyanazt kérte)
MEGORZES_S = float(os.getenv("KIBIC_URGE_MEGORZES_S", "600"))
MAX_FELADAT = 2000
# expedite: legfeljebb ennyit vár a válaszadás előtt a kész döntésre
VARAKOZAS_S = float(os.getenv("KIBIC_URGE_VARAKOZAS_MS", "2000")) / 1000
MAX_UZENET = 300
MAX_VALASZ = 65536
PARANCSOK = ("status", "expedite", "cancel")
# a közös pillanatkép legfeljebb ennyi időnként íródik (a fázisváltás azonnal)
KOZOS_IRAS_S = 1.0
# a sürgetés jelzőfájlját a dolgozó folyamat legfeljebb ennyi időnként nézi meg
JELZO_NEZES_S = 0.25

# a fázisok, amelyekben a becsült hátralévő idő a fázis időkeretéből jön
_KERETES = ("mintavetel", "dds_var", "tervezes", "ujratervezes")


class UrgeHiba(ValueError):
    """Értelmezhetetlen életjelkérés (HTTP 400)."""


class Feladat:
    """Egy folyamatban lévő (vagy nemrég befejezett) döntés."""

    def __init__(self, request_id: str, dontes: str, lenyomat: str | None = None,
                 hatarido_ms: int | None = None, kozos: "KozosTar | None" = None):
        self.request_id = request_id
        self.dontes = dontes                  # bid / play / plan / step / claim
        self.szerep: str | None = {"bid": "licit", "plan": "felvevo", "step": "felvevo",
                                   "claim": "terites"}.get(dontes)   # + play: felvevo / vedo
        self.reszlet: dict = {}               # a fázis számai (tervek, világok, szimulált leosztások)
        self.kozos = kozos
        self.tavoli_pid: int | None = None    # a pillanatkép egy másik folyamat feladatáról
        self._kozos_irva = 0.0
        self._jelzo_nezve = 0.0
        self.lenyomat = lenyomat
        self.hatarido_ms = hatarido_ms
        self.kezdet = time.time()
        self.allapot = "working"              # working / ready / failed
        self.szakasz = "sorban"               # sorban / kovetkeztetes / mintavetel /
        #                                       dds_var / dontes / gondolkodas / kesz
        self.szakasz_kezdet = self.kezdet
        self.keret_s: float | None = None     # a mintavétel időkerete
        self.cel_minta: int | None = None
        self.minta = 0
        self.dds_var_s = 0.0                  # összesen ennyit várt a DDS-re
        self.legjobb: dict[str, int] = {}     # lap -> hány mintában (az egyik) legjobb
        self.valasz: dict | None = None
        self.hiba: str | None = None
        self.vege: float | None = None
        self.siess = threading.Event()        # expedite / cancel
        self.megszakitva = False              # cancel
        self.kesz_esemeny = threading.Event()
        self._zar = threading.Lock()

    # --- a döntés oldaláról (munkaszál) ---------------------------------

    def szakaszba(self, nev: str) -> None:
        self.jelent(nev)

    def jelent(self, szakasz: str | None = None, keret_s: float | None = None,
               szerep: str | None = None, **reszlet) -> None:
        """Fázisváltás és/vagy a fázis számai (`reszlet`: tervek, vilag, vilag_cel,
        szimulalt…). Új fázisban a korábbi részletek törlődnek."""
        valt = False
        with self._zar:
            if szerep:
                self.szerep = szerep
            if szakasz and szakasz != self.szakasz:
                self.szakasz, self.szakasz_kezdet = szakasz, time.time()
                self.reszlet = {}
                valt = True
            if keret_s is not None:
                self.keret_s = keret_s
            self.reszlet.update({k: v for k, v in reszlet.items() if v is not None})
        self._kozzetesz(eros=valt)

    def novel(self, kulcs: str, db: int = 1) -> None:
        with self._zar:
            self.reszlet[kulcs] = int(self.reszlet.get(kulcs, 0)) + db
        self._kozzetesz()

    def keret(self, keret_s: float, cel_minta: int | None) -> None:
        with self._zar:
            self.keret_s, self.cel_minta = keret_s, cel_minta
            self.szakasz, self.szakasz_kezdet = "mintavetel", time.time()
        self._kozzetesz(eros=True)

    def dd_eredmeny(self, ered, var_s: float = 0.0, szamit: bool = True) -> None:
        """Egy DD-hívás a mintán (`ered`: LapErtekeles-lista)."""
        with self._zar:
            self.dds_var_s += var_s
            if not szamit:
                return
            self.minta += 1
            try:
                for e in ered or ():
                    if getattr(e, "legjobb", False):
                        k = str(getattr(e, "lap", ""))
                        self.legjobb[k] = self.legjobb.get(k, 0) + 1
            except TypeError:
                pass
        self._kozzetesz()

    def megallito(self) -> bool:
        if self.siess.is_set():
            return True
        if self.kozos is not None and self.allapot == "working":
            most = time.time()
            if most - self._jelzo_nezve >= JELZO_NEZES_S:
                # egy másik folyamathoz érkezett sürgetés (több uvicorn-folyamat)
                self._jelzo_nezve = most
                parancs = self.kozos.jelzes(self.request_id)
                if parancs:
                    self.megszakitva = self.megszakitva or parancs == "cancel"
                    self.siess.set()
                    self._kozzetesz(eros=True)
                    return True
        return False

    def kesz(self, valasz: dict) -> None:
        with self._zar:
            if self.allapot == "working":
                self.valasz, self.allapot = valasz, "ready"
                self.szakasz, self.szakasz_kezdet = "gondolkodas", time.time()
                self.vege = time.time()
        self.kesz_esemeny.set()
        self._kozzetesz(eros=True)

    def hibas(self, ok: str) -> None:
        with self._zar:
            if self.allapot == "working":
                self.allapot, self.hiba, self.vege = "failed", ok, time.time()
        self.kesz_esemeny.set()
        self._kozzetesz(eros=True)

    # --- közös pillanatkép (több folyamat) --------------------------------

    def adat(self) -> dict:
        with self._zar:
            return {"request_id": self.request_id, "dontes": self.dontes, "szerep": self.szerep,
                    "pid": os.getpid(), "kezdet": self.kezdet, "allapot": self.allapot,
                    "szakasz": self.szakasz, "szakasz_kezdet": self.szakasz_kezdet,
                    "keret_s": self.keret_s, "cel_minta": self.cel_minta, "minta": self.minta,
                    "dds_var_s": self.dds_var_s, "legjobb": dict(self.legjobb),
                    "reszlet": dict(self.reszlet),
                    "hatarido_ms": self.hatarido_ms, "valasz": self.valasz, "hiba": self.hiba,
                    "vege": self.vege, "siess": self.siess.is_set(),
                    "megszakitva": self.megszakitva}

    @classmethod
    def adatbol(cls, d: dict, kozos: "KozosTar | None" = None) -> "Feladat":
        """Egy másik folyamat feladatának olvasható másolata (a pillanatképből)."""
        f = cls(d["request_id"], d.get("dontes") or "play", None, d.get("hatarido_ms"), kozos)
        for k in ("szerep", "kezdet", "allapot", "szakasz", "szakasz_kezdet", "keret_s",
                  "cel_minta", "minta", "dds_var_s", "valasz", "hiba", "vege", "megszakitva"):
            if k in d:
                setattr(f, k, d[k])
        f.legjobb = dict(d.get("legjobb") or {})
        f.reszlet = dict(d.get("reszlet") or {})
        if d.get("siess"):
            f.siess.set()
        f.tavoli_pid = d.get("pid")
        return f

    def _kozzetesz(self, eros: bool = False) -> None:
        if self.kozos is None or self.tavoli_pid is not None:
            return
        most = time.time()
        if not eros and most - self._kozos_irva < KOZOS_IRAS_S:
            return
        self._kozos_irva = most
        try:
            self.kozos.ir(self.adat())
        except Exception:                      # noqa: BLE001 — az életjel nem akaszthatja a döntést
            pass

    # --- az életjel oldaláról ----------------------------------------------

    def pillanatkep(self) -> dict:
        """Az előrehaladás szerkezetten (kibic-bővítés: `progress`)."""
        most = time.time()
        with self._zar:
            ki = {"phase": self.szakasz,
                  "elapsed_ms": int((most - self.kezdet) * 1000),
                  "phase_elapsed_ms": int((most - self.szakasz_kezdet) * 1000)}
            if self.szerep:
                ki["role"] = self.szerep
            r = self.reszlet
            if r.get("tervek"):
                ki["plans"] = r["tervek"]
            if r.get("vilag_cel"):
                ki["worlds"] = int(r.get("vilag") or 0)
                ki["worlds_target"] = r["vilag_cel"]
            if r.get("szimulalt"):
                ki["simulated_deals"] = r["szimulalt"]
            if self.dontes == "play" and (self.keret_s or self.minta):
                ki["samples"] = self.minta
                if self.cel_minta:
                    ki["samples_target"] = self.cel_minta
                if self.legjobb and self.minta:
                    ki["leader_confidence"] = round(max(self.legjobb.values()) / self.minta, 2)
            if self.dds_var_s >= 0.05:
                ki["dds_wait_ms"] = int(self.dds_var_s * 1000)
            eta = self._hatralevo_s(most)
            if eta is not None:
                ki["eta_ms"] = int(eta * 1000)
            ki["expedite_requested"] = self.siess.is_set()
        return ki

    def _hatralevo_s(self, most: float) -> float | None:
        if self.allapot != "working":
            return 0.0
        if self.szakasz in _KERETES and self.keret_s:
            # a keret a mintavétel kezdetétől fut; a DDS-várakozás is benne van
            return max(0.0, self.keret_s - (most - self.szakasz_kezdet)) + 0.5
        if self.hatarido_ms:
            return max(0.0, self.hatarido_ms / 1000 * 0.5 - (most - self.kezdet))
        return None

    def uzenet(self, foglalt: int = 0) -> str:
        p = self.pillanatkep()
        mp = p["elapsed_ms"] // 1000
        if self.allapot == "ready":
            return "Elkészültem."
        if self.allapot == "failed":
            return "A döntés hibával végződött."
        sz, szerep, r = self.szakasz, self.szerep, self.reszlet
        vedo, felvevo = szerep == "vedo", szerep == "felvevo"
        minta = p.get("samples", 0)
        if sz == "sorban":
            t = f"Sorra várok ({mp} mp óta)."
        elif sz == "licit":
            t = f"A licitemet választom a rendszerünk szerint ({mp} mp)."
        elif sz == "licit_szimulacio":
            t = ("A licitmenetet tervezem: szimulációval mérlegelem a jelölt liciteket"
                 + (f" (eddig {r['szimulalt']} lehetséges leosztás, {mp} mp)." if r.get("szimulalt")
                    else f" ({mp} mp)."))
        elif sz == "kovetkeztetes":
            t = ("Védőként a licitből következtetek a rejtett lapokra." if vedo else
                 "Felvevőként a licitből következtetek a védők lapjaira." if felvevo else
                 "A licitből következtetek a rejtett lapokra.")
        elif sz == "dds_var":
            t = (f"A double dummy elemzőre várok, más asztalok is számolnak "
                 f"(eddig {minta} leosztást néztem meg, {mp} mp).")
        elif sz == "mintavetel":
            if vedo:
                t = f"Az ellenjátékot tervezem: eddig {minta} lehetséges leosztást elemeztem ({mp} mp)."
            elif felvevo:
                t = f"Felvevőként lapot választok: eddig {minta} lehetséges leosztást elemeztem ({mp} mp)."
            else:
                t = f"Elemzem az állást: eddig {minta} lehetséges leosztást néztem meg ({mp} mp)."
            if p.get("leader_confidence") is not None and minta >= 6:
                t += f" A legjobbnak látszó lap a leosztások {round(p['leader_confidence'] * 100)}%-ában a legjobb."
        elif sz in ("tervezes", "ujratervezes"):
            if sz == "ujratervezes":
                ok = r.get("ok")
                t = "Újratervezek" + (f" ({ok})" if ok else "") + ": "
                t += "még dolgozom az új felvevőjáték-terven"
            else:
                t = "Még dolgozom a felvevőjáték-terven"
            if r.get("tervek") and r.get("vilag_cel"):
                t += (f": {r['tervek']} jelölt tervet próbálok ki, eddig {int(r.get('vilag') or 0)}"
                      f"/{r['vilag_cel']} sorsolt leosztáson")
            elif r.get("tervek"):
                t += f": {r['tervek']} jelölt tervet próbálok ki"
            t += f" ({mp} mp)."
            if r.get("elso") and sz == "tervezes":
                t += " A parti első terve tovább tart, utána gyorsabban lépek."
        elif sz == "terv_ellenorzes":
            t = f"Ellenőrzöm, tart-e még a játéktervem ({mp} mp)."
        elif sz == "terv_lap":
            t = f"A játéktervem szerint választom a lapot erre a hívásra ({mp} mp)."
        elif sz == "terv_lepes":
            t = f"A játéktervem következő lépését választom ({mp} mp)."
        elif sz == "terites":
            t = f"A terítést ellenőrzöm: minden elosztás mellett megvannak-e az ütések ({mp} mp)."
        elif sz == "dontes":
            t = "Mindjárt döntök."
        else:
            t = f"Dolgozom ({mp} mp)."
        if self.siess.is_set() and not self.megszakitva:
            if self.dontes in ("play", "step", "plan"):
                t += " A sürgetést megkaptam: a következő elemzett leosztás után döntök."
            elif self.dontes == "bid":
                t += " A sürgetést megkaptam; a licitet a futó elemzés végén adom meg."
            else:
                t += " A sürgetést megkaptam."
        if foglalt > 1:
            t += f" Most {foglalt} döntésen dolgozom egyszerre."
        return t[:MAX_UZENET]


class Feladattar:
    """request_id -> Feladat; a befejezetteket `MEGORZES_S`-ig őrzi."""

    def __init__(self, megorzes_s: float = MEGORZES_S, max_db: int = MAX_FELADAT,
                 kozos: "KozosTar | None" = None):
        self.megorzes_s = megorzes_s
        self.max_db = max_db
        self.kozos = kozos
        self._tar: dict[str, Feladat] = {}
        self._zar = threading.Lock()
        self._kozos_takaritva = 0.0

    def indul(self, keres: dict, dontes: str, lenyomat: str | None = None
              ) -> tuple[Feladat | None, bool]:
        """(feladat, új-e). Ugyanarra a még dolgozó request_id-ra a meglévőt adja."""
        rid = keres.get("request_id") if isinstance(keres, dict) else None
        if not rid:
            return None, False
        try:
            hatarido = int(keres.get("deadline_ms") or 0) or None
        except (TypeError, ValueError):
            hatarido = None
        with self._zar:
            self._takarit()
            f = self._tar.get(rid)
            if f is not None and f.allapot == "working":
                return f, False
            f = Feladat(rid, dontes, lenyomat, hatarido, self.kozos)
            self._tar[rid] = f
        if self.kozos is not None:
            self.kozos.jelzes_torol(rid)         # egy régi, azonos azonosítójú sürgetés ne hasson
            f._kozzetesz(eros=True)
        return f, True

    def keres(self, rid: str) -> Feladat | None:
        with self._zar:
            return self._tar.get(rid)

    def kozos_keres(self, rid: str) -> Feladat | None:
        """Egy másik folyamat feladata a közös pillanatképből (ha él a folyamat, vagy kész)."""
        if self.kozos is None:
            return None
        d = self.kozos.olvas(rid)
        if not d or d.get("pid") == os.getpid():
            return None
        if d.get("allapot") == "working" and not _el(d.get("pid")):
            return None                          # a folyamat azóta leállt (újraindítás)
        if d.get("vege") and time.time() - d["vege"] > self.megorzes_s:
            return None
        return Feladat.adatbol(d, self.kozos)

    def foglalt_mind(self) -> int:
        """A dolgozó döntések száma a közös könyvtár szerint is (több folyamatnál)."""
        helyi = self.foglalt()
        if self.kozos is None:
            return helyi
        try:
            return max(helyi, self.kozos.dolgozo())
        except Exception:                       # noqa: BLE001
            return helyi

    def foglalt(self) -> int:
        with self._zar:
            return sum(1 for f in self._tar.values() if f.allapot == "working")

    def _takarit(self) -> None:
        most = time.time()
        if self.kozos is not None and most - self._kozos_takaritva > 60:
            self._kozos_takaritva = most
            try:
                self.kozos.takarit(self.megorzes_s)
            except Exception:                   # noqa: BLE001
                pass
        regi = [k for k, f in self._tar.items()
                if f.vege is not None and most - f.vege > self.megorzes_s]
        for k in regi:
            del self._tar[k]
        if len(self._tar) > self.max_db:
            for k in sorted((k for k, f in self._tar.items() if f.vege is not None),
                            key=lambda k: self._tar[k].vege)[:len(self._tar) - self.max_db]:
                del self._tar[k]

    def urit(self) -> int:
        with self._zar:
            db = len(self._tar)
            self._tar.clear()
        return db


def _el(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except (OSError, TypeError, ValueError):
        return False


class KozosTar:
    """A feladatok pillanatképe egy közös könyvtárban (több uvicorn-folyamat).
    Fájlonként egy döntés (`<sha1>.json`), és a sürgetés jelzője (`<sha1>.urge`)."""

    def __init__(self, konyvtar: str | Path):
        self.konyvtar = Path(konyvtar)
        self.konyvtar.mkdir(parents=True, exist_ok=True)

    def _ut(self, rid: str, kit: str) -> Path:
        return self.konyvtar / (hashlib.sha1(rid.encode("utf-8")).hexdigest() + kit)

    def ir(self, adat: dict) -> None:
        ut = self._ut(adat["request_id"], ".json")
        tmp = ut.with_name(f"{ut.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(adat, ensure_ascii=False, default=str), "utf-8")
        os.replace(tmp, ut)

    def olvas(self, rid: str) -> dict | None:
        try:
            return json.loads(self._ut(rid, ".json").read_text("utf-8"))
        except (OSError, ValueError):
            return None

    def jelez(self, rid: str, parancs: str) -> None:
        ut = self._ut(rid, ".urge")
        if parancs == "expedite" and ut.exists():
            return                              # a cancel erősebb: ne írjuk felül
        ut.write_text(parancs, "utf-8")

    def jelzes(self, rid: str) -> str | None:
        try:
            return self._ut(rid, ".urge").read_text("utf-8").strip() or "expedite"
        except OSError:
            return None

    def jelzes_torol(self, rid: str) -> None:
        try:
            self._ut(rid, ".urge").unlink()
        except OSError:
            pass

    def dolgozo(self) -> int:
        db = 0
        hatar = time.time() - 3600
        for ut in self.konyvtar.glob("*.json"):
            try:
                if ut.stat().st_mtime < hatar:
                    continue
                d = json.loads(ut.read_text("utf-8"))
            except (OSError, ValueError):
                continue
            db += d.get("allapot") == "working" and _el(d.get("pid"))
        return db

    def takarit(self, megorzes_s: float) -> None:
        hatar = time.time() - max(megorzes_s, 60) - 3600
        for ut in self.konyvtar.iterdir():
            try:
                if ut.stat().st_mtime < hatar:
                    ut.unlink()
            except OSError:
                pass


def kozos_tar_alap() -> KozosTar | None:
    """`KIBIC_URGE_KOZOS`: `0`/`ki` = nincs közös könyvtár; útvonal = ez; üres = /dev/shm
    (ha van), különben a rendszer ideiglenes könyvtára, `kibic-urge` alkönyvtárral."""
    beall = os.getenv("KIBIC_URGE_KOZOS", "").strip()
    if beall.lower() in ("0", "ki", "nem", "off", "false"):
        return None
    if not beall:
        alap = Path("/dev/shm") if os.path.isdir("/dev/shm") and os.access("/dev/shm", os.W_OK) \
            else Path(tempfile.gettempdir())
        beall = str(alap / f"kibic-urge-{os.getuid() if hasattr(os, 'getuid') else 0}")
    try:
        return KozosTar(beall)
    except OSError:
        return None


FELADATOK = Feladattar(kozos=kozos_tar_alap())


# --- szálhoz kötött jelentés (a mélyebb rétegeknek) -------------------------

_SZAL = threading.local()


@contextmanager
def aktiv(feladat: Feladat | None):
    """A futó kérés feladata ehhez a szálhoz kötve: a mélyebb rétegek (tervműhely,
    DDS) a `jelez()`-zel jelentik, hol tartanak."""
    elozo = getattr(_SZAL, "feladat", None)
    _SZAL.feladat = feladat
    try:
        yield feladat
    finally:
        _SZAL.feladat = elozo


def aktualis() -> Feladat | None:
    return getattr(_SZAL, "feladat", None)


def jelez(szakasz: str | None = None, **reszlet) -> None:
    """Fázis és számok a szál futó feladatának (ha nincs, semmi)."""
    f = aktualis()
    if f is not None:
        f.jelent(szakasz, **reszlet)


def dd_tabla_jelzes(db: int = 1) -> None:
    """A DDS táblás bejárata hívja (`solver/dds.py`): licitnél ez a mérlegelő
    szimuláció — a fázis „a licitmenetet tervezem”, és számoljuk a leosztásokat."""
    f = aktualis()
    if f is None or f.dontes != "bid":
        return
    if f.szakasz != "licit_szimulacio":
        f.jelent("licit_szimulacio")
    f.novel("szimulalt", db)


# --- a végpont logikája (api.py köti be) ----------------------------------

def ellenoriz(keres: dict) -> tuple[str, str, str]:
    """(request_id, original_request_id, command) vagy UrgeHiba."""
    if not isinstance(keres, dict):
        raise UrgeHiba("A kérés nem JSON-objektum")
    rid, eredeti = keres.get("request_id"), keres.get("original_request_id")
    if not isinstance(rid, str) or not rid:
        raise UrgeHiba("A 'request_id' hiányzik")
    if not isinstance(eredeti, str) or not eredeti:
        raise UrgeHiba("Az 'original_request_id' hiányzik")
    parancs = str(keres.get("command") or "status").lower()
    if parancs not in PARANCSOK:
        raise UrgeHiba(f"Ismeretlen 'command': {parancs}")
    return rid, eredeti, parancs


def _meretre(valasz: dict) -> dict:
    """A teljes válasz legfeljebb 64 KiB: ha kell, a `meta.kibic` diagnosztika kimarad."""
    if len(json.dumps(valasz, ensure_ascii=False, default=str)) <= MAX_VALASZ - 2048:
        return valasz
    v = dict(valasz)
    if isinstance(v.get("meta"), dict):
        v["meta"] = {k: x for k, x in v["meta"].items() if k != "kibic"}
    return v


def valasz(keres: dict, feladat: Feladat | None, tarolt: dict | None = None,
           tar: Feladattar | None = None) -> dict:
    """Az életjel válasza a feladat (vagy a tárolt kész válasz) alapján."""
    rid, eredeti, parancs = ellenoriz(keres)
    tar = tar or FELADATOK
    ki: dict = {"request_id": rid, "original_request_id": eredeti}
    if feladat is None and tarolt is not None:
        # nincs (már) a nyilvántartásban, de az idempotencia-tárban kész válasz van
        ki.update(status="ready", message="Elkészültem.", response=_meretre(tarolt))
        return ki
    if feladat is None:
        t = ("Ezt a döntéskérést nem ismerem: nem érkezett meg hozzám, vagy azóta "
             "újraindultam.")
        db = tar.foglalt_mind()
        if db:
            t += f" Most {db} más döntésen dolgozom."
        ki.update(status="unknown", message=t)
        return ki
    if feladat.allapot == "ready" and feladat.valasz is not None:
        ki.update(status="ready", message="Elkészültem.", response=_meretre(feladat.valasz))
        if feladat.megszakitva:
            ki["cancelled"] = True
        return ki
    if feladat.allapot == "failed":
        ki.update(status="failed", message="A döntés hibával végződött.")
        return ki
    ki.update(status="working", message=feladat.uzenet(tar.foglalt_mind()),
              progress=feladat.pillanatkep())
    eta = ki["progress"].get("eta_ms")
    if feladat.siess.is_set():
        ki["retry_after_ms"] = 5000
    elif eta is not None:
        ki["retry_after_ms"] = int(min(60000, max(5000, eta)))
    if feladat.megszakitva:
        ki["cancelled"] = True
    return ki


def parancs_vegrehajt(feladat: Feladat | None, parancs: str) -> None:
    if feladat is None or feladat.allapot != "working":
        return
    if feladat.tavoli_pid is not None:
        # egy másik folyamat dolgozik rajta: a jelzőfájlból veszi észre (`megallito`)
        if parancs in ("expedite", "cancel") and feladat.kozos is not None:
            feladat.kozos.jelez(feladat.request_id, parancs)
            feladat.siess.set()
            feladat.megszakitva = feladat.megszakitva or parancs == "cancel"
        return
    if parancs == "cancel":
        feladat.megszakitva = True
        feladat.siess.set()
    elif parancs == "expedite":
        feladat.siess.set()
