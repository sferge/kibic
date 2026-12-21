"""
A tervkönyvelő — első változat (2026-11-18, Felvevő tervjáték).
Tervezet: claude/terv-tervvaz-2026-11-17.md

A terv logikai egységekből áll (a technikasémák példányai, sorrendben: az
esélyek sora); a végrehajtó ezeket KÖRÖKRE bontva illeszti össze, az első
ütéstől. Minden körnél csak azt nézi, melyik kéz hív és melyik visz el:

  * a soron következő egység köre, ha a hívó kéz a mienk; ha nem, átmenet a
    hívó kézbe — az átmenet bármely kör lehet, amely ott ér véget (szabad
    nyerő, adukör, lopás, vagy egy KÉSŐBBI egység köre: a közös lap);
  * a kiaduzás az általános adukezelés szerint: annyi adukör, amennyit a
    lopásokra foglalt aduk megengednek (a lopások előtt is);
  * a hozzátevés is döntés: a foglalt lapokat (az egységek lapjai, az
    impasszhoz a kéz felé hívandó kis lap, a lopásokhoz a kis lapok) csak
    végső esetben adjuk le;
  * a döntési pontok csak megfigyelt tényre ágaznak: az impassz ütött-e, és
    a `csak_ha: siker` kör lapja nyerő-e, amikor sorra kerül.

Az esélyt ebben a változatban sorsolt világokon, DD-védők ellen számoljuk (a
védők a nekünk legrosszabbat játsszák). Az osztályonkénti, keresés nélküli
könyvelés a következő lépés; ez a változat a tervmodell és a végrehajtás
próbája.
"""
from __future__ import annotations

import os
import math

from dataclasses import dataclass, field

from ..domain import Lap, kovetkezo_ules, vonal
from . import tervjatszo as tj
from .tervsema import Allas, Kor, Peldany, peldanyok

SZINJEL = dict(zip("SHDC", "♠♥♦♣"))

import os as _os
from dataclasses import replace as _dc_replace
# a mérésekhez: a 2026-11-18-i szabályok ki-be kapcsolhatók (1: be)
SZABALY = {n: _os.getenv(f"KIBIC_K_{n}", "1") != "0" for n in
           ("MASODIK", "HARMADIK", "DOBAS", "HOSSZU_LOP", "SZAKASZ", "ELEMZO",
            "HASZNOS_DOBAS", "DOBAS_ELOBB", "KIMERULT", "ELEMZO_LOP", "ELEMZO_ATM", "ATMENET_VEDES", "ADU_IGENY", "DEBLOKK", "ADU_LEALLAS", "ELEMZO_ATM_ADU", "ATMENET_ELOSZTAS", "MAGAS_LOPAS", "HIVAS_ATADAS", "MEGFIGYELT_NYERO", "ATMENET_ADUKOR", "BEDOBAS_TARTALEK", "BIZTONSAGI_KEZELES", "KOMBINACIO", "SZABAD_HELY_UTES", "FOGAS_VEDES", "VESZTORE_DOB", "LOPAS_ELOTT_ADU", "FELTETELES", "FELULUTES", "VESZELYES_KEZ", "ADU_LOPO_LAP", "DEBLOKK_DOBAS", "LEHIVAS_SORREND", "KIENGEDES", "DOBAS_POTENCIAL", "VESZTORE_ADU", "VESZTOCSERE_KIMAGASITAS", "KONTROLL_MEGTARTAS", "DONTO_SZAKASZ", "DOBAS_A_KIUTES_ELOTT", "VESZTO_A_KIUTES_ELOTT", "MAGAS_ADU_PRIORITAS", "LOPASOS_ATMENET", "KIMAGASITAS_KIKERGETESSEL", "FELTETELES_LOPAS", "ADU_ATMENET", "ELELOPAS_KONTROLL", "AZONNAL_UT", "BEGYUJTES_HALASZTAS", "KIKERGETO_NYERT", "MAGAS_ADU_CSAK_NYERO", "VESZTO_CSOKKENTO_DOBAS", "KULSO_NYERO_IDOBEN", "LOPAS_HIVAS_FELSO", "TERV_FA", "RESZLEGES_KIADUZAS", "KOMBINALT_FOGLALAS", "UTKOZO_ALAP", "KERESZT_ATRENDEZES", "MAGAS_KERESZT_LOPO", "MARADEK_LOPAS", "ELEMZO_HIVO",
                    "LOPHATO_NYERO", "SEMA_LAP_VEDES", "DOBAS_KONTROLL", "ATMENET_MEGORZES", "ELIM_DOBASSAL", "ADU_KERET_TERV", "DEBLOKK_ALA", "IMPASSZ_OKAFOGYOTT", "VETKOZTETO", "DOBAS_SORREND", "KVAZI_NAGY_LAP", "HOSSZU_LOP_FELTETEL", "MAGAS_LOPAS_LEGNAGYOBB",
                    "ADU_OSZTALY", "JELOLT_VEDES", "JELOLT_EGYSEG", "SEMA_MEGORZES", "MAGAS_ADU_ELOBB",
                "SZINKEZELES_VEDOHIVASRA", "KET_KEZ_VESZTO", "ADU_LEALLAS_FELTETEL", "VEDOHIVAS_ATMENET", "BEDOBAS_SZAKASZOK", "BEDOBAS_FEDES", "LOPO_KIURITES", "DOB_LOP_KERESZT", "VETKOZTETES_SZAMOL", "ELZARAS", "KOZOS_LAP_ATMENET", "KIADASI_KERET", "VESZTO_LEGJOBB_VEDES", "KERET_NULLA")}
# a régi, kikerült feltétel (összevetéshez, alapból ki)
SZABALY["ADU_LEALLAS_KERET"] = _os.getenv("KIBIC_K_ADU_LEALLAS_KERET", "0") != "0"

# --- A dobás elvlistája (DOBAS_ELVLISTA) ----------------------------------------------
# Mit dobunk, egy helyen, kimondott sorrendben. Előbb a kizárólagos elvek: az első, amelyik
# lapot ad, dönt. Ha egyik sem, a pontozás: a szempontok ebben a sorrendben (kisebb érték =
# előbb dobjuk; a következő szempont csak egyenlőségnél számít). Soronként: név, kapcsoló
# (None: mindig él), az ok szövege (a lépés indoklásába).
DOBAS_KIZAROLAGOS = (
    ("DEBLOKK", "DEBLOKK_DOBAS", "deblokk (blokkoló lap: a hosszú kéz lapjai beragadnának)"),
    ("FIGURAPAR_FED", None, "a figurapár-impassz „fed” ága: a szín maradéka a dobóhelyre"),
    ("TERV_DOBASSZIN", None, "a terv dobásszíne (vesztőcsere / bedobás)"),
    ("LOPHATO_NYERO", "LOPHATO_NYERO", "ellopható nyerő (a védő lophatja, nem tudjuk felüllopni)"),
)
DOBAS_SZEMPONTOK = (
    ("NYERO", None, "a nyerőket megtartja"),
    ("ADU", None, "az adut megtartja"),
    ("SEMA_AR", "SEMA_MEGORZES", "egyik sémát sem adja fel"),
    ("JELOLT_ERTEK", "JELOLT_VEDES", "a legjobb jelölt terv ép marad"),
    ("VESZTO_CSOKKENTES", "VESZTO_CSOKKENTO_DOBAS", "a színe vesztőit csökkenti"),
    ("KOLTSEG", "DOBAS_POTENCIAL", "a színe nem veszít ütést"),
    ("KEMENY", "DOBAS_POTENCIAL", "a terv kemény foglalásait kíméli"),
    ("FOGLALT", None, "a terv foglalt lapjait kíméli"),
    ("VESZTOK", "DOBAS", "a több vesztős színből"),
    ("HOSSZ", None, "a hosszabb színből"),
    ("RANG", None, "a legkisebbet"),
)


# --- 1. A terv -----------------------------------------------------------------------

@dataclass
class KTerv:
    """A terv egységei: a biztos egységek (mindig), és utánuk az esélyes egységek
    sorban — amíg a megszerzett hozam el nem éri az igényt (a hiányzó ütések, illetve
    a vesztőtöbblet)."""
    lepesek: list[Peldany]
    igeny: int = 1
    # a sorrend: egységenként "E" (a kiaduzás előtt) vagy "U" (utána); None: a régi,
    # körönkénti döntés
    fazis: tuple | None = None
    adus: bool = True                    # színfelvétel: a nevben a kiaduzás helye is látszik
    elozetes: float | None = None        # az esély keresés nélkül (a forrásokból)
    # RESZLEGES_KIADUZAS (a szerkesztő, 2026-12-16, 4P01 #1): ennyi védőadu kint maradhat —
    # a kiaduzás itt megáll, a megmaradt aduinkkal lopunk (a kint maradt adu vesztő lehet)
    adu_kint: int = 0

    @property
    def nev(self) -> str:
        if not self.lepesek:
            return "csak begyűjtés"
        if self.fazis is None or not self.adus:
            return " → ".join(p.rovid for p in self.lepesek)
        elotte = [p.rovid for p, f in zip(self.lepesek, self.fazis) if f == "E"]
        utana = [p.rovid for p, f in zip(self.lepesek, self.fazis) if f != "E"]
        kiad = "kiaduzás" if not self.adu_kint else f"részleges kiaduzás ({self.adu_kint} adu kint marad)"
        return " → ".join(elotte + [kiad] + utana)


def alap_fazis(p: Peldany) -> str:
    """Az alapsorrend: a lopás a kiaduzás előtt (a lopó kéz aduja kell hozzá); az
    aduszín kezelése (az elemzővel) maga a kiaduzás, ezért előre; minden más utána."""
    if any(k.fajta == "lop" for k in p.korok):
        return "E"
    if p.sema.fajta == "elemzo" and p.szerepek.get("adu"):
        return "E"
    if p.sema.azon == "BEDOBAS_IMPASSZ" and any(k.szin == p.szin and k.fajta == "impassz" for k in p.korok) \
            and p.szerepek.get("ADUSZIN") == p.szin:
        return "E"                       # az adu-impassz a kiaduzás előtt (BM A-6 #3)
    return "U"


def terv_fazis(lepesek: list[Peldany]) -> tuple:
    """Az alapsorrend egy tervre: az egységek alapszakasza; ha a kiaduzás előtt van
    olyan egység, amely kiadja a hívást (kiengedés, impassz), akkor a vesztőcsere is a
    kiaduzás elé kerül — a dobás a hívás elvesztése előtt (BridgeMasters #1)."""
    f = [alap_fazis(p) for p in lepesek]
    # DOBAS_ELOBB (általános szabály, a szerkesztő 2026-11-19): a vesztőt a magas lapra
    # azelőtt dobjuk, hogy a terv kockázatos körbe menne — kiadás, impassz, vagy lopásos
    # egység (a mellékszín második köre ellopható: a ♦A előtt a ♣K-ra a ♥ vesztő)
    fajtak = ("kiad", "impassz", "lop") if SZABALY["DOBAS_ELOBB"] else ("kiad", "impassz")
    hivast_ad = any(fz == "E" and any(k.fajta in fajtak for k in p.korok)
                    for p, fz in zip(lepesek, f))
    if hivast_ad:
        f = ["E" if p.sema.azon == "VESZTOCSERE" else fz for p, fz in zip(lepesek, f)]
    return tuple(f)


def szakasz_valtozatok(t: KTerv, max_db: int = 8) -> list[KTerv]:
    """A terv sorrendváltozatai: az egységek a kiaduzás előtt vagy után (az alapsorrend
    az első). A lopásos egység mindig előtte marad."""
    from itertools import product
    alap = terv_fazis(t.lepesek)
    ki = [KTerv(t.lepesek, t.igeny, alap, t.adus, t.elozetes)]
    if not t.adus:
        return ki                    # szanzadu: nincs kiaduzás, a fázis nem számít
    szabad = [i for i, p in enumerate(t.lepesek)
              if alap[i] == "U" or p.sema.azon == "VESZTOCSERE"]
    for valaszt in product("UE", repeat=len(szabad)):
        f = list(alap)
        for i, v in zip(szabad, valaszt):
            f[i] = v
        f = tuple(f)
        if f != alap:
            ki.append(KTerv(t.lepesek, t.igeny, f, t.adus, t.elozetes))
        if len(ki) >= max_db:
            break
    if SZABALY["RESZLEGES_KIADUZAS"] and any(k.fajta == "lop" for p in t.lepesek for k in p.korok):
        # RESZLEGES_KIADUZAS: a lopásos terv változata egy kint maradó védőaduval (a
        # sorrendváltozatai közül az alap és az első másik) — a szimuláció dönt; a DD-védők
        # hívásba jutva adut hívnak vissza, ha az a lopásainkat elviszi (adukontroll)
        for v in list(ki[:2]):
            ki.append(KTerv(v.lepesek, v.igeny, v.fazis, v.adus, v.elozetes, adu_kint=1))
    return ki


@dataclass
class Egyseg:
    p: Peldany
    i: int = 0
    allapot: str = "var"            # var / siker / kudarc / elmarad / kesz
    fazis: str | None = None        # "E": a kiaduzás előtt, "U": utána, None: nincs megadva
    ag: str | None = None           # ÁGAS KÖRÖK: az egység ága („fed” / „nem”), ha már eldőlt

    def kor(self) -> Kor | None:
        # ÁGAS KÖRÖK: a más ágba tartozó körök kimaradnak
        while self.i < len(self.p.korok) and getattr(self.p.korok[self.i], "ag", None) is not None \
                and self.ag is not None and self.p.korok[self.i].ag != self.ag:
            self.i += 1
        return self.p.korok[self.i] if self.i < len(self.p.korok) else None

    @property
    def el(self) -> bool:
        return self.allapot in ("var", "siker")

    @property
    def biztos(self) -> bool:
        """Biztos egység (pl. vesztőcsere, lopás): nincs rejtett feltétele; mindig a
        terv része, és nem az esélyek sorának tagja."""
        return biztos_egyseg(self.p)


def tuple_keret(m, szerep: str, n: int):
    """A keret (összes, V1, V2), ha a `szerep` védő felé legfeljebb n vesztés mehet."""
    from .tervszinkezeles import keret_szukit
    return keret_szukit(m, szerep, n)


def biztos_egyseg(p: Peldany) -> bool:
    # ELOZETES: a becsült esélyű (feltételes) forrás nem biztos egység
    from .tervsema import biztos_siker
    return biztos_siker(p) and getattr(p.sema, "elozetes", None) is None


def dobas_valtozatok(p: Peldany, allas: Allas) -> list[Peldany]:
    """A vesztőcsere változatai a dobás színe szerint (a szerkesztő: „én treffet
    dobnék”): a dobó kéz (DK) minden olyan színe, amelyben van nem nyerő lapja (az adu
    és a vesztőcsere színe nélkül). A dobás színe a terv része."""
    import dataclasses
    if p.sema.azon != "VESZTOCSERE":
        return [p]
    dk = p.szerepek.get("DK")
    ki = []
    for c in "SHDC":
        if c in (p.szin, allas.adu) or not dk:
            continue
        lapok = allas.szin(dk, c)
        kint = allas.kint_szin(c)
        if any(not kint or l.rang < kint[0].rang for l in lapok):
            q = dataclasses.replace(p, szerepek=dict(p.szerepek, CELSZIN=c))
            ki.append(q)
    return ki or [p]


def kontrollos(allas: Allas, c: str) -> bool:
    """DOBAS_KONTROLL: van-e a színben kontrollunk — a két kezünk legnagyobb lapja a kint
    lévők fölött (vagy nincs kint lap)."""
    kint = allas.kint_szin(c)
    mi = allas.mi_szin(c)
    return not kint or (bool(mi) and max(l.rang for l in mi) > max(l.rang for l in kint))


def hasznos_dobas(p: Peldany, lepesek: list[Peldany], allas: Allas) -> str | None:
    """LEGHASZNOSABB_DOBAS (általános szabály, a szerkesztő 2026-11-19): a magas lapra a
    dobó kéz abból a színből dob, amelynek a vesztőit a terv más egysége nem kezeli
    (nem lopja, nem fejleszti, nem impasszolja), és amelyben a legtöbb olyan vesztője
    van, amelyet a partner sem lophat el. (MB 4♠: a ♦ a szöktetésé, tehát treffet;
    BridgeMasters #1: a ♦ a lopásé, tehát kőrt.)"""
    dk = p.szerepek.get("DK")
    if not dk:
        return None
    pk = allas.partner(dk) if hasattr(allas, "partner") else (
        allas.asztal if dk == allas.felvevo else allas.felvevo)
    mas = {q.szin for q in lepesek if q is not p}
    adu = allas.adu
    p_adu = len(allas.szin(pk, adu)) if adu else 0
    legjobb, kulcs0 = None, None
    for c in "SHDC":
        if c in (p.szin, adu):
            continue
        d, q = allas.szin(dk, c), allas.szin(pk, c)
        kint = allas.kint_szin(c)
        if not any(not kint or l.rang < kint[0].rang for l in d):
            continue
        # a felső nyerők a két kézben (a kint lévő legnagyobb fölött, sorban)
        sajat = sorted(d + q, key=lambda l: -l.rang)
        nyer = 0
        for l in sajat:
            if kint and l.rang < max(x.rang for x in kint):
                break
            nyer += 1
        vesztok = max(0, len(d) - nyer)
        if adu and len(q) < len(d):
            vesztok -= min(len(d) - len(q), p_adu, vesztok)    # a partner ellophatja
        # DOBAS_KONTROLL (a szerkesztő, 2026-12-07, a 69. tábla): előbb abból a színből
        # dobunk, amelyben nincs kontrollunk (biztos kiadás: a kint lévő legnagyobb lap a
        # mieink fölött) — ha a hívást kiadjuk, a védő azonnal lehívná; a kontrollos szín
        # vesztője (tempóvesztő) várhat
        kulcs = ((not kontrollos(allas, c),) if SZABALY["DOBAS_KONTROLL"] else ()) \
            + (c not in mas, vesztok, -len(d))
        if kulcs0 is None or kulcs > kulcs0:
            legjobb, kulcs0 = c, kulcs
    return legjobb


ADU_KERET_MAX = float(_os.getenv("KIBIC_ADU_KERET_MAX", "1.0"))
ELEMZO_MAX_KINT = int(_os.getenv("KIBIC_K_ELEMZO_KINT", "8"))   # ennél több kint lévő lapnál lassú


def _vedo_hianyok(allas: Allas):
    """BIZTOS_ADUVESZTO: a két védő (a felvevő bal-, jobbkeze) megfigyelt színhiányai."""
    from .tervfelmeres import VOID_TUDAS
    h = getattr(allas, "hiany", None) or {}
    if not VOID_TUDAS or not h:
        return None
    from ..domain import kovetkezo_ules as _ku
    return (set(h.get(_ku(allas.felvevo, 1), ())), set(h.get(_ku(allas.felvevo, 3), ())))


def _szin_ures(allas: Allas, ures: tuple[int, int] | None, sz: str) -> tuple[int, int]:
    """A szabad helyek a színre: a kimutatott védőnél 0 (a szín lapjai a másiknál)."""
    u1, u2 = ures or (13, 13)
    hy = _vedo_hianyok(allas)
    if hy is not None:
        if sz in hy[0] and sz not in hy[1]:
            u1 = 0
        elif sz in hy[1] and sz not in hy[0]:
            u2 = 0
    return u1, u2


def _felmeres(allas: Allas, ures: tuple[int, int] | None):
    from .tervfelmeres import felmeres
    u1, u2 = ures or (13, 13)
    return felmeres({allas.felvevo: set(allas.kezek[allas.felvevo]), allas.asztal: set(allas.kezek[allas.asztal])},
                    allas.felvevo, allas.asztal, set(allas.kint), (u1, u2), allas.adu, allas.cel, allas.hatra,
                    hianyok=_vedo_hianyok(allas))


# a kiaduzáshoz várhatóan szükséges adukörök a kint lévő aduk számából (a leggyakoribb
# elosztás hosszabbik fele: 5 kint → 3-2 → 3 kör)
ADUKOROK = {0: 0, 1: 1, 2: 1, 3: 2, 4: 3, 5: 3, 6: 4, 7: 4, 8: 5, 9: 5}


def elemzo_lopasok(adu: str | None, sz: str, adu_x: int, adu_y: int, kint_adu: int,
                   hossz_x: int = 0, hossz_y: int = 0, kint_sz: int = 0) -> tuple[int, int]:
    """Színjátékban a mellékszín elemzője lophat is (lopásos kimagasítás): kezenként az
    aduk, amelyek a kiaduzás után megmaradnak (a rövid adus kéz is követ a körökben).
    BM A-2 #3 (6♥): AK5432 / 76, a kézben ♥AKQJT — a ♣ két kis lapját a kéz lopja."""
    if not adu or sz == adu or not SZABALY["ELEMZO_LOP"]:
        return 0, 0
    if kint_sz > 6 or hossz_x == hossz_y:
        return 0, 0                      # a keresés túl nagy lenne / nincs rövid kéz
    d = ADUKOROK.get(kint_adu, (kint_adu + 1) // 2 + 1)
    # csak a színben rövidebb kéz lop (a hosszú kéz a saját színét nem lopja), legfeljebb
    # kétszer — a keresési tér így kezelhető marad
    lx = min(2, max(0, adu_x - d)) if hossz_x < hossz_y else 0
    ly = min(2, max(0, adu_y - d)) if hossz_y < hossz_x else 0
    return lx, ly


def elemzo_atmenetek(kezek: dict, F: str, A: str, kint: list, adu: str | None, sz: str) -> tuple[int, int] | tuple[None, None]:
    """Az átmenetek a színen kívül, kezenként (a mellékszín elemzőjének korlátja): a
    többi színben a kéz nyerői, amelyekhez a partnernek kisebb lapja van. Durva
    becslés (a lopásos átmenetet nem számolja). BM A-2 #3: ♠A2 / ♠KQ — az asztalra egy
    átmenet van, ezért a ♣-ot egy kiengedéssel kell kezdeni, nem két lopással."""
    if not SZABALY["ELEMZO_ATM"]:
        return None, None
    ax, ay = atmenet_szam(kezek, F, A, kint, sz)
    if SZABALY["LOPASOS_ATMENET"] and adu and sz != adu:
        # csak a rövidebb adus kézben: a hosszú adus kéz lopása az adukontrollt rontja
        # (BM A-2 #5: Dél ♥QJ9875, ♦ szingli — az ő lopása nem átmenet)
        nf = sum(1 for l in kezek[F] if l.szin == adu)
        na = sum(1 for l in kezek[A] if l.szin == adu)
        if nf < na:
            ax += lopasos_atmenet(kezek[F], kint, adu, sz)
        if na < nf:
            ay += lopasos_atmenet(kezek[A], kint, adu, sz)
    return ax, ay


def lopasos_atmenet(kez, kint: list, adu: str, sz: str) -> int:
    """LOPASOS_ATMENET (a szerkesztő, 2026-12-06, a 54. tábla): a kéznek lopásos átmenete
    van, ha egy mellékszínből (nem `sz`, nem adu) üres, van adója, és a védőknél még van
    abból a színből — kezenként legfeljebb egy, csak a rövidebb adus kézben. Durva becslés: a védő másik színt is
    hívhat; a szimuláció dönt. ♥8 ♦KD1094 (Észak) / ♠KD ♥B109 ♦6, kint az ♦Á: az ♦Á után
    a pikkre Észak lop — a ♦ 1 ütése biztos."""
    if not any(l.szin == adu for l in kez):
        return 0
    for s in "SHDC":
        if s in (sz, adu):
            continue
        if not any(l.szin == s for l in kez) and any(x.szin == s for x in kint):
            return 1
    return 0


def atmenet_szam(kezek: dict, F: str, A: str, kint: list, sz: str) -> tuple[int, int]:
    """Az átmenetek száma a `sz` színen kívül, kezenként (lásd elemzo_atmenetek).

    FELULUTES (a szerkesztő, 2026-11-23, MB 49): a partner kis lapja alá tett nyerő
    átmenet; a partner NYERŐJÉT felülütő nyerő (♦K alá az ♦Á) csak REDUNDANCIA esetén —
    ha több a magas lapunk a színben, mint ahány ütést a szín ad (a hosszabb kéz hossza):
    ahányszoros a redundancia, annyi felülütés (így a szín ütésszáma nem csökken).
    ♦K2 / ♦Á10, kint a ♦9 alatt: 3 magas lap, 2 ütés — a ♦2-t a 10 üti, a ♦K-t az Á: két
    átmenet. ♦K2 / ♦Á4 (a 10 kint): nincs redundancia — egy átmenet."""
    def be(H, P):
        n = 0
        for s in "SHDC":
            if s == sz:
                continue
            ks = [x for x in kint if x.szin == s]
            felul = max((x.rang for x in ks), default=0)
            hl = [l for l in kezek[H] if l.szin == s]
            pl = [l for l in kezek[P] if l.szin == s]
            ny = sorted((l.rang for l in hl if l.rang > felul), reverse=True)
            if not ny:
                continue
            kicsi = sum(1 for l in pl if l.rang <= felul)
            alatt = min(len(ny), kicsi)
            n += alatt
            if not SZABALY["FELULUTES"]:
                # a régi számolás: minden kisebb lapja a partnernek (a felülütés korlát nélkül)
                n += min(len(ny), sum(1 for l in pl if l.rang < ny[0])) - alatt
                continue
            p_ny = sorted((l.rang for l in pl if l.rang > felul), reverse=True)
            red = max(0, len(ny) + len(p_ny) - max(len(hl), len(pl)))
            maradt = sorted(ny, reverse=True)[:len(ny) - alatt]      # a legnagyobbak ütnek felül
            fel = 0
            for w in maradt:
                if fel >= red:
                    break
                x = next((r for r in p_ny if r < w), None)
                if x is None:
                    continue
                p_ny.remove(x)
                fel += 1
            n += fel
        return n
    return be(F, A), be(A, F)


def szinkezeles_peldany(allas: Allas, technikak: dict, sz: str, k: int, m: int,
                        ures: tuple[int, int] | None = None, esely_min: float = 0.01,
                        fm=None, biztonsagi: bool = False, csak_politika: bool = False,
                        hozam_nelkul: bool = False):
    """Egy elemzős színkezelési egység (a szín, a cél: k ütés, legfeljebb m vesztés).
    `hozam_nelkul`: hozam nélkül is egység (ELZARAS: az adu kezelése, nem forrás).
    `csak_politika`: maga a kezelés (SzinPolitika), egység nélkül (ADU_OSZTALY)."""
    from .tervszinpolitika import SzinPolitika
    sema = technikak.get("SZINKEZELES")
    if sema is None:
        return None
    F, A = allas.felvevo, allas.asztal
    ures1, ures2 = _szin_ures(allas, ures, sz)
    X = frozenset(l.rang for l in allas.szin(F, sz))
    Y = frozenset(l.rang for l in allas.szin(A, sz))
    kint = frozenset(l.rang for l in allas.kint_szin(sz))
    if not (X or Y) or not kint:
        return None
    adu = sz == allas.adu
    lx, ly = elemzo_lopasok(allas.adu, sz, len(allas.szin(F, allas.adu)) if allas.adu else 0,
                            len(allas.szin(A, allas.adu)) if allas.adu else 0,
                            len(allas.kint_szin(allas.adu)) if allas.adu else 0,
                            len(X), len(Y), len(kint))
    ax, ay = (None, None) if (adu and not SZABALY["ELEMZO_ATM_ADU"]) else elemzo_atmenetek(
        {F: allas.szin_mind(F) if hasattr(allas, "szin_mind") else set(allas.kezek[F]),
         A: set(allas.kezek[A])}, F, A, list(allas.kint), allas.adu, sz)
    try:
        # a szín első hívása is átmenetbe kerül (a terv más egységei után nem tudjuk,
        # melyik kézben leszünk): „-”
        pol = SzinPolitika(X, Y, kint, ures1, ures2, k, m, adu, lx, ly, ax, ay,
                           None if ax is None else "-")
    except Exception:                            # noqa: BLE001
        return None
    if csak_politika:
        return pol
    if pol.p <= esely_min:
        return None
    fm = fm or _felmeres(allas, ures)
    sf = next(x for x in fm.szinek if x.szin == sz)
    biztos = sf.biztos
    lapok = set(allas.szin(F, sz)) | set(allas.szin(A, sz))
    # hozam: a mellékszínben a biztosakon felüli ütések; az aduban a várható vesztők
    # (a helyzetfelmérés) csökkenése
    # az aduban: a legrosszabb (legalább 5%-os) elosztás vesztőiből ennyitől véd meg —
    # a szerkesztő (2026-11-20, BM A-2 #5): „a kőrben simán kiadhatunk 3-at is”; a
    # várható 2,3 vesztő a 2-es keret mellett nem „0 hozam”
    if not adu:
        hozam = k - biztos
    else:
        hozam = int(max(0.0, sf.vesztok - m) + 0.5)
        if hozam <= 0 and m <= sf.kiado and sf.vesztok_max > m:
            # a legszigorúbb aduszín-cél (csak a biztos vesztők): ha a legrosszabb
            # elosztás több vesztőt ad, ez véd meg tőle — jelölt marad (a többi m-nél nem:
            # azok kiszorították a jobb terveket, 4A01 #1)
            hozam = 1
        if hozam <= 0 and biztonsagi and sf.vesztok_max > m:
            # BIZTONSAGI_KEZELES (a szerkesztő, 2026-11-21, BM A-6 #4): a szín biztonsági
            # kezelése — a kötelező ütésszám a teljes vesztéskerettel, a legnagyobb
            # biztonságra (nem a legtöbb ütésre): a legrosszabb elosztás vesztőitől véd
            hozam = 1
    if hozam <= 0 and hozam_nelkul:
        hozam = 0
    elif hozam <= 0:
        # (többlet nélküli aduszín-egységgel próbálva — BM A-2 #4 — nem segített, és a
        # jelöltszűrésből kiszorította a jobb terveket: a kiaduzás marad)
        return None
    sz_ = {"k": k, "m": m, "biztos": biztos, "esely": pol.p, "aduval": False, "adu": adu}
    if adu and SZABALY["ADU_OSZTALY"]:
        sz_["_eloszlas"] = adu_eloszlas(pol)
    return Peldany(sema, sz, sz_, [Kor("elemzo", sz)], set(lapok), set(lapok),
                   {l for l in allas.kint_szin(sz)}, hozam)


def szabad_helyek(lejatszott, v1: str, v2: str) -> tuple[int, int]:
    """A két védő ismeretlen lapjainak száma (szabad helyek). A folyó, még be nem
    fejezett ütésre a hátralévő védő is tesz egy lapot (a hívott színből, ha követ):
    azt is lement lapnak számoljuk, különben a szabad helyek az ütés közepén
    aszimmetrikusak lennének (BM A-11: az indulás után Nyugat 12, Kelet 13 — pedig
    Kelet is tesz egy pikket; a szerkesztő, 2026-11-21)."""
    L = list(lejatszott)
    ures = [13 - sum(1 for u, _ in L if u == v) for v in (v1, v2)]
    if SZABALY["SZABAD_HELY_UTES"] and len(L) % 4:
        folyo = {u for u, _ in L[len(L) - len(L) % 4:]}
        ures = [x - (1 if v not in folyo else 0) for x, v in zip(ures, (v1, v2))]
    return ures[0], ures[1]


def _egyetlen_feladat(allas: Allas, technikak: dict, sz: str, fm) -> bool:
    """BIZTONSAGI_KEZELES feltétele (a szerkesztő, 2026-11-21): a szín biztonsági
    kezelése csak akkor érvényes, ha ez a teljesítés egyetlen feltétele — a többi
    színben nincs feladat. Egy színben nincs feladat, ha nincs várható vesztője, vagy a
    vesztőit biztos egység tünteti el (lopás abban a színben, dobás abból a színből: BM
    A-6 #4, a kézi ♦ vesztő a magas kőrre esik). Különben kombinációs játék kell: egy
    szín sem rögzíthető a maximuma alatt."""
    from .tervsema import peldanyok as _pld
    biztosak = [q for p in _pld(allas, technikak) for q in dobas_valtozatok(p, allas) if biztos_egyseg(q)]
    tobbi = [x for x in fm.szinek if x.szin != sz and x.vesztok > 0.05]
    if not tobbi:
        return True
    # a biztos egységek ütközésmentes készletei (mint a tervjelölteknél): elég, ha egy
    # készlet minden más szín vesztőit eltünteti
    for p0 in biztosak or [None]:
        x = [p0] if p0 is not None else []
        for q in biztosak:
            if q is not p0 and not any(_utkozik(q, r) for r in x):
                x.append(q)
        fedett: dict[str, int] = {}
        for q in x:
            cel = q.szerepek.get("CELSZIN") if q.sema.azon == "VESZTOCSERE" else q.szin
            if cel:
                fedett[cel] = fedett.get(cel, 0) + q.hozam
        if all(t.vesztok - fedett.get(t.szin, 0) <= 0.05 for t in tobbi):
            return True
    return False


def szinkezeles_peldanyok(allas: Allas, technikak: dict, igeny: int,
                          ures: tuple[int, int] | None = None) -> list[Peldany]:
    """Az egyszínű elemző kezelései forrásként: színenként a cél k ütés (a biztosakon
    felül legfeljebb az igényig) legfeljebb m vesztéssel (a megengedett kiadásból, ami
    a többi szín biztos kiadása után marad). Az aduszínben a vesztés 0–2 (a kiaduzás
    kezelése: „legfeljebb egy aduvesztő”)."""
    if "SZINKEZELES" not in technikak or not SZABALY.get("ELEMZO", True):
        return []
    F, A = allas.felvevo, allas.asztal
    fm = _felmeres(allas, ures)
    ki = []
    for sz in "SHDC":
        X, Y = allas.szin(F, sz), allas.szin(A, sz)
        kint = allas.kint_szin(sz)
        if not (X or Y) or not kint or len(kint) > ELEMZO_MAX_KINT:
            continue
        sf = next(x for x in fm.szinek if x.szin == sz)
        hossz = max(len(X), len(Y))
        # a vesztéskeret: a megengedett kiadás, mínusz a többi szín biztosan kiadó ütései
        keret = max(0, fm.megengedett - (fm.kiado - sf.kiado))
        if sz == allas.adu:
            celok = [(hossz - v, v) for v in range(sf.kiado, min(keret, sf.kiado + 2) + 1) if hossz - v > 0]
            if SZABALY["BIZTONSAGI_KEZELES"] and keret > sf.kiado and hossz - keret > 0 \
                    and keret <= sf.kiado + 2 and _egyetlen_feladat(allas, technikak, sz, fm):
                p = szinkezeles_peldany(allas, technikak, sz, hossz - keret, keret, ures, fm=fm, biztonsagi=True)
                # csak ha érdemben biztonságosabb a szigorúbb céloknál (különben csak
                # kiszorítaná a többi tervet az előszűrésből — 4A01 #1, 4Q01 #2)
                p_szig = [szinkezeles_peldany(allas, technikak, sz, hossz - v, v, ures, fm=fm, esely_min=-1)
                          for v in range(sf.kiado, keret) if hossz - v > 0]
                e_szig = max((float(q.szerepek.get("esely", 0)) for q in p_szig if q is not None), default=0.0)
                if p is not None and float(p.szerepek.get("esely", 0)) >= e_szig + 0.10:
                    ki.append(p)
                celok = [c for c in celok if c != (hossz - keret, keret)]
        else:
            # a keret két határa: a többi szín biztos kiadása után maradó (óvatos), és a
            # teljes megengedett kiadás — a „biztosan kiadó” vesztő nem mindig kiadó: a
            # többi szín vesztőit eldobhatjuk erre a színre (BridgeMasters #2, 6NT: a ♣
            # kiengedése a ♥ és a ♦ vesztők helyett; ezt a szimuláció dönti el)
            # csak ha a szín hosszkülönbsége elég dobást ad a többi szín biztos vesztőire
            tobbi = fm.kiado - sf.kiado
            dobhato = abs(len(X) - len(Y)) >= tobbi > 0
            celok = [(k, keret) for k in range(sf.biztos + 1, min(hossz, sf.biztos + max(1, igeny)) + 1)]
            if dobhato and fm.megengedett > keret:
                # a bővebb keret csak akkor jelölt, ha érdemben jobb (különben csak
                # kiszorítaná a többit az előszűrésből)
                for k, _ in list(celok):
                    p0 = szinkezeles_peldany(allas, technikak, sz, k, keret, ures, fm=fm)
                    p1 = szinkezeles_peldany(allas, technikak, sz, k, fm.megengedett, ures, fm=fm)
                    e0 = float(p0.szerepek.get("esely", 0)) if p0 else 0.0
                    if p1 is not None and float(p1.szerepek.get("esely", 0)) >= e0 + 0.10:
                        ki.append(p1)
        for k, m in celok:
            p = szinkezeles_peldany(allas, technikak, sz, k, m, ures, fm=fm)
            if p is not None:
                ki.append(p)
        if SZABALY["MARADEK_LOPAS"] and allas.adu and sz != allas.adu:
            ki += maradek_lopas_peldanyok(allas, technikak, sz, fm, keret, ures)
    return ki


def maradek_lopas_peldanyok(allas: Allas, technikak: dict, sz: str, fm, keret: int,
                            ures=None) -> list[Peldany]:
    """MARADEK_LOPAS (a szerkesztő, 2026-12-17, 4A01 #19): a színkezelés a rövid kéz
    hosszáig szól (n kör, k ütés, legfeljebb n − k vesztés); a hosszú kéz maradék lapja
    (3-3-nál nyerő, különben vesztő) a rövid kézben lopva tűnik el. ♣ÁD95 / ♣642: az első
    három kör egy kiadóval (az asztalról, fedéssel), a negyedik treffet az asztal lopja.
    Aduköltségvetés: minden kiadásnál a védő adut hív vissza — a lopó kéznek ezután is
    marad adója (a kiaduzás részleges: a lopókör foglalja)."""
    F, A = allas.felvevo, allas.asztal
    X, Y = allas.szin(F, sz), allas.szin(A, sz)
    n, L = min(len(X), len(Y)), max(len(X), len(Y))
    if n < 1 or L <= n:
        return []
    rovid, hosszu = (F, A) if len(X) < len(Y) else (A, F)
    adu_r = len(allas.szin(rovid, allas.adu))
    if adu_r < 1 or adu_r >= len(allas.szin(hosszu, allas.adu)):
        return []                                  # csak a rövid adus kéz lop
    sf = next(x for x in fm.szinek if x.szin == sz)
    ki = []
    for k in range(max(1, sf.biztos), n):
        m = n - k
        if m < 1 or m > keret:
            continue
        R = min(L - n, adu_r - m)
        if R < 1:
            continue
        p = szinkezeles_peldany(allas, technikak, sz, k, m, ures, fm=fm)
        if p is None:
            continue
        sz_ = dict(p.szerepek, maradek=L - n, lopo=rovid, R=R, n=n)
        korok = [p.korok[0]] + [Kor("lop", sz, hivo=hosszu, lopo=rovid, amig="kint_tobb")
                                for _ in range(R)]
        ki.append(Peldany(p.sema, sz, sz_, korok, set(p.hasznal), set(p.elfogyaszt),
                          set(p.relevans), p.hozam + R))
    return ki


# --- ADU_OSZTALY (a szerkesztő, 2026-12-10, a 101. tábla) -------------------------------
# A terv az aduvesztők száma szerint ágazik el: az aduszín kezelése j vesztőt ad P(j)
# eséllyel (az elemző a tartásokon végigjátssza), és j-től függ, hány forrás kell még a
# mellékszínekből: r_j = ⌈(a mellékszínek várható vesztői + j) − a megengedett kiadás − 0,25⌉.
# A terv esélye Σ_j P(j) · P(a mellékszín-egységek hozama ≥ r_j). A jelöltek a
# szimulációba osztályonként is bejutnak (minden j-re a legjobb kiegészítések), nem csak
# ugyanannak a vázlatnak a változatai.
ADU_OSZTALY_MIN = float(_os.getenv("KIBIC_ADU_OSZTALY_MIN", "0.05"))   # ennél ritkább osztály nem számít
JELOLT_EGYSEG_MAX = int(_os.getenv("KIBIC_JELOLT_EGYSEG_MAX", "4"))     # ennyi plusz jelölt a szimulációba


def adu_eloszlas(pol) -> dict[int, float]:
    """A kezelés vesztéseinek eloszlása (j → P): a tartásokon a választott kezeléssel."""
    try:
        el = pol.el
        ki = el.kimenetek(pol.k, pol.keret)
        d: dict[int, float] = {}
        for i, km in ki.items():
            d[km.vesztes] = d.get(km.vesztes, 0.0) + el.tart[i][2]
        w = sum(d.values())
        return {j: x / w for j, x in sorted(d.items())} if w else {}
    except Exception:                            # noqa: BLE001
        return {}


@dataclass
class AduOsztalyok:
    eloszlas: dict            # az alapkezelés (csak a biztos aduvesztők kerete) vesztői: j → P
    mellek_vesztok: float     # a mellékszínek várható vesztői (a helyzetfelmérés)
    megengedett: int

    def igeny(self, j: int) -> int:
        return max(0, math.ceil(self.mellek_vesztok + j - self.megengedett - 0.25))

    def osztalyok(self) -> list[int]:
        return [j for j, p in self.eloszlas.items() if p >= ADU_OSZTALY_MIN]


def adu_osztalyok(allas: Allas, technikak: dict, ures, fm=None) -> AduOsztalyok | None:
    if not (SZABALY["ADU_OSZTALY"] and allas.adu):
        return None
    fm = fm or _felmeres(allas, ures)
    sfa = next((x for x in fm.szinek if x.szin == allas.adu), None)
    kint = allas.kint_szin(allas.adu)
    if sfa is None or not kint or len(kint) > ELEMZO_MAX_KINT:
        return None
    hossz = max(len(allas.szin(allas.felvevo, allas.adu)), len(allas.szin(allas.asztal, allas.adu)))
    if hossz - sfa.kiado <= 0:
        return None
    pol = szinkezeles_peldany(allas, technikak, allas.adu, hossz - sfa.kiado, sfa.kiado, ures,
                              fm=fm, csak_politika=True)
    d = adu_eloszlas(pol) if pol is not None else {}
    if not d:
        return None
    return AduOsztalyok(d, sum(x.vesztok for x in fm.szinek if x.szin != allas.adu), fm.megengedett)


def _hozam_eloszlas(lepesek, eselyek: dict) -> dict[int, float]:
    eloszlas = {0: 1.0}
    for p in lepesek:
        q = eselyek.get(id(p), 0.0)
        uj: dict = {}
        for h, w in eloszlas.items():
            uj[h + p.hozam] = uj.get(h + p.hozam, 0.0) + w * q
            uj[h] = uj.get(h, 0.0) + w * (1 - q)
        eloszlas = uj
    return eloszlas


def osztaly_esely(t: "KTerv", eselyek: dict, ao: AduOsztalyok) -> tuple[float, dict, dict]:
    """(a terv esélye, osztályonként: j → P(siker | j), a terv aduvesztő-eloszlása)."""
    adu_egyseg = next((p for p in t.lepesek if p.sema.fajta == "elemzo" and p.szerepek.get("adu")
                       and p.szerepek.get("_eloszlas")), None)
    d = adu_egyseg.szerepek["_eloszlas"] if adu_egyseg is not None else ao.eloszlas
    h = _hozam_eloszlas([p for p in t.lepesek if p is not adu_egyseg], eselyek)
    felt = {}
    for j in sorted(set(d) | set(ao.eloszlas)):
        r = ao.igeny(j)
        felt[j] = sum(w for x, w in h.items() if x >= r)
    return sum(d.get(j, 0.0) * felt[j] for j in d), felt, d


def egyseg_esely(p: Peldany, allas: Allas, ures: tuple[int, int] | None) -> float:
    """Egy egység esélye keresés nélkül: a biztosé 1, az elemzősé az elemzőé, a többié a
    `siker` feltétel az elosztásosztályokon (tervforras)."""
    if getattr(p.sema, "elozetes", None) is not None:
        return p.sema.elozetes                   # ELOZETES: a séma becslése
    if biztos_egyseg(p):
        return 1.0
    if p.sema.fajta == "elemzo":
        return float(p.szerepek.get("esely", 0.0))
    from .tervforras import esely
    from ..domain import kovetkezo_ules as _ku
    u1, u2 = ures or (13, 13)
    try:
        return esely(p, allas.kint, {_ku(allas.felvevo, 1): u1, _ku(allas.felvevo, 3): u2})
    except Exception:                            # noqa: BLE001
        return 0.0


def elozetes_esely(t: "KTerv", eselyek: dict) -> float:
    """A terv esélye keresés nélkül (a szerkesztő 5–6. lépése): annak a valószínűsége,
    hogy a sikeres egységek hozama eléri az igényt — az egységeket függetlennek véve."""
    eloszlas = {0: 1.0}
    for p in t.lepesek:
        q = eselyek.get(id(p), 0.0)
        uj: dict = {}
        for h, w in eloszlas.items():
            uj[h + p.hozam] = uj.get(h + p.hozam, 0.0) + w * q
            uj[h] = uj.get(h, 0.0) + w * (1 - q)
        eloszlas = uj
    return sum(w for h, w in eloszlas.items() if h >= t.igeny)


def _utkozik(a: Peldany, b: Peldany) -> bool:
    # a bedobás kényszerszíneit a védő hívja meg: más egység nem kezelheti őket
    # (BEDOBAS_TARTALEK: ha az adu a kiadó szín, egy kényszerszín-egység a bedobás
    # tartaléka — a végrehajtó visszatartja, amíg a bedobás körei tartanak, és csak a
    # kudarca után indul; más kiadó színnél a borulás nem ismerhető fel: ütközés)
    for x, y in ((a, b), (b, a)):
        if x.sema.azon in ("BEDOBAS", "BEDOBAS_IMPASSZ") and y.szin in (x.szerepek.get("K") or []) \
                and not (SZABALY["BEDOBAS_TARTALEK"] and x.szerepek.get("ADUKIAD") and not biztos_egyseg(y)):
            return True
    return _utkozik_alap(a, b)


def _elim_dobassal(a: Peldany, b: Peldany) -> bool:
    """ELIM_DOBASSAL (a szerkesztő, 2026-12-07, a 69. tábla): a vesztőcsere dobása a bedobó
    színből az egyik kezünket kiüríti — ez elimináció, nem ütközés: a másik kéz lapja a
    bedobó kiadás (a védő dob-lopot ad, vagy a tartalékszínt / az adut nyitja)."""
    return SZABALY["ELIM_DOBASSAL"] and a.sema.azon == "VESZTOCSERE" \
        and b.sema.azon == "BEDOBAS" and a.szerepek.get("CELSZIN") == b.szin


def _utkozik_alap(a: Peldany, b: Peldany) -> bool:
    if _elim_dobassal(a, b) or _elim_dobassal(b, a):
        return bool((a.hasznal | a.elfogyaszt) & (b.hasznal | b.elfogyaszt))
    if a.szerepek.get("CELSZIN") and a.szerepek["CELSZIN"] == b.szin:
        return True                      # amiből dobunk, azt nem kezeljük másképp
    if b.szerepek.get("CELSZIN") and b.szerepek["CELSZIN"] == a.szin:
        return True
    return bool((a.hasznal | a.elfogyaszt) & (b.hasznal | b.elfogyaszt)) or a.szin == b.szin


def max_hozam(lepesek: list[Peldany]) -> int:
    return sum(p.hozam for p in lepesek)


def _tartalom(p: Peldany) -> tuple:
    return (p.sema.azon, p.szin, p.hozam,
            tuple((k.fajta, k.lap, k.hivo, getattr(k, "lopo", None)) for k in p.korok),
            tuple(sorted((x, str(v)) for x, v in p.szerepek.items() if not str(x).startswith("_"))))


def tervjeloltek(allas: Allas, technikak: dict, max_db: int = 60, igeny: int = 1,
                 ures: tuple[int, int] | None = None, max_szim: int | None = None) -> list[KTerv]:
    """A jelölt tervek: a biztos egységek (vesztőcsere, lopás — nincs rejtett
    feltételük) egy ütközésmentes készlete, és utánuk egy- vagy kételemű esélysor a
    többi technikából (az első próba: a kudarca nem kerül ütésbe, és nem fogyaszthatja
    el a második lapjait)."""
    P = [q for p in peldanyok(allas, technikak) for q in dobas_valtozatok(p, allas)]
    P += szinkezeles_peldanyok(allas, technikak, igeny, ures)
    # a biztos egységek sorrendje: előbb azok, amelyek nem adják ki a hívást (pl. a
    # vesztőcsere: a dobás a hívás elvesztése előtt — BridgeMasters #1), aztán a többi
    elobb = SZABALY["DOBAS_ELOBB"] and allas.adu is not None
    biztosak = sorted((p for p in P if biztos_egyseg(p)),
                      key=lambda p: (not (elobb and p.sema.azon == "VESZTOCSERE"),
                                     any(k.fajta in ("kiad", "impassz") for k in p.korok), -p.hozam))
    esely = [p for p in P if not biztos_egyseg(p)]
    adu_igeny = 0
    adu_keret = None
    if allas.adu and SZABALY["ADU_IGENY"]:
        fm = _felmeres(allas, ures)
        sfa = next((x for x in fm.szinek if x.szin == allas.adu), None)
        if sfa is not None:
            # ADU_KERET_TERV (a szerkesztő, 2026-12-07, a 69. tábla — BIZTOS_ADUVESZTO): a
            # többi szín biztos kiadásait a terv mellékszín-egységei (dobás, lopás, bedobás)
            # eltüntethetik — ezekkel csökkentve marad keret az aduvesztőnek (a ♥D)
            adu_keret = (fm.megengedett, fm.kiado - sfa.kiado, sfa.vesztok)
            szin_vesztok = {x.szin: x.vesztok for x in fm.szinek}
            keret_adu = max(0, fm.megengedett - (fm.kiado - sfa.kiado))
            # (a legrosszabb elosztással kötelezővé téve rontott: 4A01 #1, 4Q01 #2 — az
            # aduszín-egység ott jelölt, de a szimuláció dönt)
            adu_igeny = max(0, math.ceil(sfa.vesztok - keret_adu - 0.25))
            if adu_igeny and not any(p.szin == allas.adu for p in P):
                adu_igeny = 0            # nincs aduszín-egység (pl. túl sok kint lap)
    keszletek: list[list[Peldany]] = []
    rend = {id(p): i for i, p in enumerate(biztosak)}
    # a biztos egységek ütközésmentes készletei: mindegyik egységből indulva mohón
    # (így a változatok — pl. a két ♦-lopás vagy a dobás színei — mind sorra kerülnek)
    teljesek = []
    for p0 in biztosak:
        x = [p0]
        for p in biztosak:
            if p is not p0 and not any(_utkozik(p, q) for q in x):
                x.append(p)
        x.sort(key=lambda p: rend[id(p)])
        if x not in teljesek:
            teljesek.append(x)
    for x in teljesek + [[p] for p in biztosak] + [[]]:
        if x not in keszletek:
            keszletek.append(x)
    egy_keszletre = max(8, max_db // max(1, len(keszletek)))
    ki: list[KTerv] = []
    latott = set()
    # ADU_OSZTALY: ha valamelyik aduvesztő-osztályban kevesebb forrás is elég (pl. a jó
    # adu-elosztásnál semmi), az ennyit hozó tervek is jelöltek
    ao = adu_osztalyok(allas, technikak, ures) if max_szim else None
    min_igeny = igeny
    if ao is not None and ao.osztalyok():
        min_igeny = min(igeny, min(ao.igeny(j) for j in ao.osztalyok()))

    # KOMBINACIO (a szerkesztő, 2026-11-21, BM A-11): pontos kombináció — ha egy szín
    # magában megoldja a partit (a kezelése ugyanazzal a vesztéskerettel fedi az igényt),
    # a kombinációban nem rögzíthető a maximuma alatt („a káró 2 ütésért nem pontos; a
    # káró 3 ütésért úgy, hogy a 2 ütés nincs kockáztatva”)
    megoldo = {(p.szin, int(p.szerepek.get("m", 0))): int(p.szerepek.get("k", 0))
               for p in P if p.sema.fajta == "elemzo" and p.hozam >= igeny
               and not p.szerepek.get("adu") and float(p.szerepek.get("esely", 0)) >= 0.5} \
        if SZABALY["KOMBINACIO"] else {}

    def hozzaad(lepesek):
        # a terv csak akkor jelölt, ha minden egysége sikere esetén fedi az igényt
        if max_hozam(lepesek) < min_igeny:
            return
        if megoldo and sum(1 for p in lepesek if p.sema.fajta == "elemzo") >= 2:
            for p in lepesek:
                if p.sema.fajta != "elemzo" or p.szerepek.get("adu"):
                    continue
                kk = megoldo.get((p.szin, int(p.szerepek.get("m", 0))))
                if kk is not None and kk > int(p.szerepek.get("k", 0)):
                    return
        if adu_igeny > 0:
            # ADU_IGENY: az aduszín vesztőtöbbletét csak az aduszín kezelése fedheti; a
            # lopás és a dobás csak a mellékszínek vesztőire számít
            # (a magas keresztlopás az aduszínben áll, de a mellékszínek vesztőit lopja)
            adu_h = sum(p.hozam for p in lepesek if p.szin == allas.adu and p.sema.azon != "MAGAS_KERESZTLOPAS")
            mellek = sum(p.hozam for p in lepesek if p.szin != allas.adu or p.sema.azon == "MAGAS_KERESZTLOPAS")
            ai = adu_igeny
            if SZABALY["ADU_KERET_TERV"] and adu_keret is not None and adu_keret[2] <= ADU_KERET_MAX:
                # (csak legfeljebb egy aduvesztőnél — a biztos aduvesztő, pl. a ♥D; több
                # várható aduvesztőnél az aduszín kezelése kell: 4♠ K8752 / D43)
                meg, tobbi_kiado, adu_v = adu_keret
                # csak a kontroll nélküli színek (biztos kiadás) vesztőit eltüntető
                # egységek számítanak (a dobás színe, ill. a bedobás / lopás színe)
                # (színenként legfeljebb a szín vesztőinek számáig, a felmérés szerint)
                fedes: dict = {}
                for p in lepesek:
                    if p.szin == allas.adu:
                        continue
                    c = p.szerepek.get("CELSZIN") or p.szin
                    fedes[c] = fedes.get(c, 0) + p.hozam
                fedo = sum(min(h, round(szin_vesztok.get(c, 0))) for c, h in fedes.items())
                ai = max(0, math.ceil(adu_v - (meg - max(0, tobbi_kiado - fedo)) - 0.25))
            if adu_h < ai or min(mellek, max(0, igeny - ai)) + adu_h < igeny:
                return
        # BEDOBAS: a lopással eliminálandó színeket egy lopó egységnek kell
        # eltüntetnie (pl. asztalfordítás) — enélkül a bedobás nem működik
        for p in lepesek:
            for sz in (p.szerepek.get("LOPVA") or []) if p.sema.azon in ("BEDOBAS", "BEDOBAS_IMPASSZ") else []:
                # (ELIM_LOPASSAL: a bedobás saját lopó körei is eliminálhatják)
                # (ELIM_DOBASSAL: a vesztőcsere is kiüríti a színt: a nyerőkre a rövidebb
                # kéz követ, aztán dob)
                if not any(any(k.fajta == "lop" and k.szin == sz for k in q.korok)
                           or (SZABALY["ELIM_DOBASSAL"] and q.sema.azon == "VESZTOCSERE" and q.szin == sz
                               and sum(1 for k in q.korok if k.fajta == "lehiv")
                               >= max(len(allas.szin(u, sz)) for u in allas.kezek))
                           for q in lepesek):
                    return
        if SZABALY["HASZNOS_DOBAS"] and any(
                p.sema.azon == "VESZTOCSERE" and p.szerepek.get("CELSZIN")
                and p.szerepek["CELSZIN"] != hasznos_dobas(p, lepesek, allas)
                # DOBAS_KONTROLL: a kontroll nélküli szín dobása mindig jelölt (a szimuláció
                # dönt, ha egy esélyes egység is kezelné a színt)
                and not (SZABALY["DOBAS_KONTROLL"] and not kontrollos(allas, p.szerepek["CELSZIN"]))
                for p in lepesek):
            return
        if allas.adu is None:
            # szanzaduban a biztos lehívások (vesztőcsere) a végére: előbb a szín
            # kifejlesztése, amíg az átmenetek megvannak; dobni úgysem lehet ellopni
            lepesek = ([p for p in lepesek if not biztos_egyseg(p)]
                       + [p for p in lepesek if biztos_egyseg(p)])
        # tartalom szerinti kulcs: ugyanaz az egység más szerepkötésből (pl. a két
        # kéz azonos hosszánál) ne legyen külön jelölt — az előszűrésben kiszorítaná a többit
        kulcs = tuple(_tartalom(p) for p in lepesek)
        if kulcs not in latott:
            latott.add(kulcs)
            ki.append(KTerv(list(lepesek), igeny,
                        terv_fazis(lepesek) if SZABALY["SZAKASZ"] else None,
                        allas.adu is not None))

    if min_igeny <= 0:
        hozzaad([])
    for alap in keszletek:
        eleje = len(ki)
        hozzaad(alap)
        szabad = [p for p in esely if not any(_utkozik(p, q) for q in alap)]
        for p in szabad:
            hozzaad(alap + [p])
        if SZABALY["UTKOZO_ALAP"]:
            # UTKOZO_ALAP (a szerkesztő, 2026-12-16, 4E01 #3): az esélyes egység, amely a
            # biztos készlet egy egységével ütközik (az előkészített szöktetés maga hívja le a
            # ♣ÁKD-t, mint a ♣ vesztőcsere), a készlet nem ütköző részével is jelölt
            for p in esely:
                if p in szabad:
                    continue
                maradek = [q for q in alap if not _utkozik(p, q)]
                if len(maradek) < len(alap):
                    hozzaad(maradek + [p])
        for a in szabad:
            if a.sema.kudarc_koltseg and not (
                    # FELTETELES (a szerkesztő, 2026-11-23, MB 49): próba az is, aminek a
                    # kudarca még nem bukás (strategiak.yaml ESELYEK_KOMBINACIOJA: kudarc_koltseg
                    # <= tartalek) — az impassz is lehet első esély, ha utána a második még
                    # végrehajtható (az átmenetek számolása a második esély elemzőjében)
                    SZABALY["FELTETELES"] and any(k.fajta == "impassz" for k in a.korok)
                    and a.sema.kudarc_koltseg <= allas.hatra - allas.cel):
                continue
            for b in szabad:
                if len(ki) - eleje >= egy_keszletre:
                    break
                if a is b or a.elfogyaszt & (b.hasznal | b.elfogyaszt):
                    continue
                hozzaad(alap + [a, b])
    if ki and max_szim:
        # előszűrés a források esélyéből: csak a legjobbak mennek a szimulációba
        eselyek = {id(p): egyseg_esely(p, allas, ures) for p in P}
        for t in ki:
            t.elozetes = elozetes_esely(t, eselyek)
        # egyenlő előzetes esélynél (pl. csupa biztos egység: 100%) az egyszerűbb terv
        # előbb — a szimuláció dönt, de csak a legjobb `max_szim` jut el oda
        # FOGAS_VEDES (a szerkesztő, 2026-11-23): a kiadás / kiengedés feltétele a megfelelő
        # fogás minden színben — a feltételt teljesítő tervek előbb jutnak a szimulációba
        # (kizárva nincs egyik sem: ha nincs jobb, a szimuláció dönt)
        if SZABALY["FOGAS_VEDES"]:
            from .tervfogas import terv_feltetel
            for t in ki:
                t.fogas_ok = terv_feltetel(allas, t)
        if ao is not None and ao.osztalyok():
            for t in ki:
                t.elozetes, t.osztaly_esely, t.adu_eloszlas = osztaly_esely(t, eselyek, ao)
                t.adu_osztalyok = ao
        ki.sort(key=lambda t: (not getattr(t, "fogas_ok", True), -round(t.elozetes, 3), len(t.lepesek)))
        mind = list(ki)
        if ao is not None and ao.osztalyok() and len(ki) > max_szim:
            # osztályonként a legjobb kiegészítések, a többi hely az összesített esély szerint
            J = ao.osztalyok()
            kvota = max(1, max_szim // (2 * len(J)))
            valasztott: list[KTerv] = []
            for j in J:
                sor = sorted(ki, key=lambda t: (not getattr(t, "fogas_ok", True),
                                                -round(t.osztaly_esely.get(j, 0.0), 3),
                                                -round(t.elozetes, 3), len(t.lepesek)))
                for t in sor[:kvota]:
                    if all(t is not x for x in valasztott):
                        valasztott.append(t)
            for t in ki:
                if len(valasztott) >= max_szim:
                    break
                if all(t is not x for x in valasztott):
                    valasztott.append(t)
            ki = sorted(valasztott, key=lambda t: (not getattr(t, "fogas_ok", True), -round(t.elozetes, 3),
                                                   len(t.lepesek)))
        ki = ki[:max_szim]
        if SZABALY["JELOLT_EGYSEG"] and len(mind) > max_szim:
            # JELOLT_EGYSEG (a szerkesztő, 2026-12-11, a 108. tábla): minden alkalmazható
            # sémaegység (séma + szín) legjobb előzetes esélyű tervét a szimuláció is lássa —
            # különben pl. a kvázi nagy lap (előzetes esély 25%) ki sem kerül a lejátszásra,
            # és az esélye nem vethető össze (JELOLT_VEDES: melyik terv lapjait őrizzük)
            bent = {(p.sema.azon, p.szin) for t in ki for p in t.lepesek}
            for t in mind:
                if len(ki) >= max_szim + JELOLT_EGYSEG_MAX:
                    break
                if any(t is x for x in ki):
                    continue
                uj = {(p.sema.azon, p.szin) for p in t.lepesek if p.sema.fajta != "elemzo"} - bent
                if uj:
                    ki.append(t)
                    bent |= {(p.sema.azon, p.szin) for p in t.lepesek}
    if not ki:
        # egyik terv sem fedi az igényt: a legtöbbet hozók (a tartalék dönt majd)
        osszes = sorted(P, key=lambda p: -p.hozam)
        valasztott: list[Peldany] = []
        for p in osszes:
            if not any(_utkozik(p, q) for q in valasztott):
                valasztott.append(p)
        ki.append(KTerv(valasztott, igeny, tuple(alap_fazis(p) for p in valasztott), allas.adu is not None))
    if SZABALY["KIADASI_KERET"] and allas.adu:
        ki = _kiadasi_keret(allas, ki, ures)
    if SZABALY["KERET_NULLA"] and allas.adu and _keret_betelt(allas, ures):
        ki = _keret_nulla(allas, technikak, ki, ures)
    if SZABALY["ELZARAS"] and allas.adu:
        ki = _elzaras_adu(allas, technikak, ki, ures)
    return ki[:max_db]


def _keret_betelt(allas: Allas, ures) -> bool:
    """KERET_NULLA: a felmért biztos kiadók már kitöltik a még kiadható ütéseket
    (4B01 #20: 2 kőr + 1 káró = 3)."""
    fm = _felmeres(allas, ures)
    return fm.megengedett >= 0 and sum(x.kiado for x in fm.szinek) >= fm.megengedett


def _keret_nulla(allas: Allas, technikak: dict, tervek: list[KTerv], ures) -> list[KTerv]:
    """KERET_NULLA (a szerkesztő, 2026-12-21, 4B01 #20): ha a kiadási keret betelt, minden
    színben csak olyan színkezelés jöhet, amely a felmért vesztőkön felül nem ad ki. A
    végrehajtó az elemzős egységek keretét úgyis a tartalékra szűkíti; az aduszín (ha nem
    tömör) viszont eddig az általános kiaduzással (Á, K) ment — most elemzővel, 0
    többletvesztéssel, a rövid kéz lopásai után (4B01 #20: ♥ lopás, aztán ♠Á; ha Dél figurát
    tesz, impassz). (A mellékszínek elemzős egységeit nem szűrjük: a felmért vesztőket a
    terv más színen eltüntetheti — a ♣ kiengedése a ♦ vesztőket dobatja.)"""
    return _adu_elemzo_beszur(allas, technikak, tervek, ures, 0, {"keret": "betelt"}, csak_rovid_lopassal=True)


def _adu_elemzo_beszur(allas: Allas, technikak: dict, tervek: list[KTerv], ures, m: int,
                       cimke: dict, csak_rovid_lopassal: bool = False) -> list[KTerv]:
    """A nem tömör aduszín elemzős egysége (hozam nélkül) a még aduegység nélküli
    tervekbe: a rövid adus kéz lopásai után, különben az első helyre."""
    import dataclasses
    adu = allas.adu
    sajat = sorted((l.rang for k in (allas.felvevo, allas.asztal) for l in allas.szin(k, adu)), reverse=True)
    kint = sorted((l.rang for l in allas.kint_szin(adu)), reverse=True)
    if not kint or not sajat or sum(1 for r in sajat if r > kint[0]) >= len(kint):
        return tervek
    F, A = allas.felvevo, allas.asztal
    nf, na = len(allas.szin(F, adu)), len(allas.szin(A, adu))
    rovid = F if nf < na else A if na < nf else None
    p = szinkezeles_peldany(allas, technikak, adu, max(nf, na), m, ures, hozam_nelkul=True)
    if p is None:
        return tervek
    p = dataclasses.replace(p, hozam=0, szerepek=dict(p.szerepek, **cimke))
    ki = []
    for t in tervek:
        if any(q.szin == adu for q in t.lepesek):
            ki.append(t)
            continue
        hely = 0
        for i, q in enumerate(t.lepesek):
            if rovid and any(k.fajta == "lop" and k.lopo == rovid for k in q.korok):
                hely = i + 1
        if csak_rovid_lopassal and hely == 0:
            # (KERET_NULLA: csak a rövid adus kéz lopásai mellé — az asztalfordítás saját
            # adukezelését nem írjuk felül)
            ki.append(t)
            continue
        lep = list(t.lepesek)
        lep.insert(hely, p)
        f = None
        if t.fazis:
            f = list(t.fazis)
            f.insert(hely, "E")
            f = tuple(f)
        ki.append(dataclasses.replace(t, lepesek=lep, fazis=f))
    return ki


# KIADASI_KERET: a sémák, amelyek a kiadásukkal (kiengedés, elé-lopás) a felmért vesztőkön
# felül adnak ki ütést
KERET_KIADO = {"LOPAS_ROVID_KEZBEN", "LOPAS_ROVID_KIENGEDESSEL", "LOPAS_ROVID_ELELOPASSAL"}


def _kiadasi_keret(allas: Allas, tervek: list[KTerv], ures) -> list[KTerv]:
    """KIADASI_KERET (a szerkesztő, 2026-12-20, 4T01 #1): a terv kiadásai nem léphetik túl a
    még kiadható ütéseket. Színenként a felmért biztos kiadás és a terv kiadó köreinek
    nagyobbika (egy `amig` feltételes kiadás-sor egy kör), és még egy, ha a rövid adus kéz
    lop, és minden aduja kisebb egy kint lévő adunál: az előtte ülő védő elé lophat (az
    elé-lopásos terv ezt kiadásként már számolja). 4T01 #1, a 4. ütés: 2 ütés adható még
    ki; a kiengedéses lopás 1 kőr + 1 káró + 1 elé-lopás = 3 — elvetve; a ♥Á utáni két
    lopás 1 káró + 1 elé-lopás = 2 — marad. Ha minden terv túllépné, mind marad."""
    fm = _felmeres(allas, ures)
    kiado = {x.szin: x.kiado for x in fm.szinek}
    # a terv által nem kezelt színben a várható vesztők egész része is (♦Q73 / ♦Á6542: 1,94 → 1)
    vart = {x.szin: max(x.kiado, int(x.vesztok)) for x in fm.szinek}
    adu = allas.adu
    F, A = allas.felvevo, allas.asztal
    na = {k: len(allas.szin(k, adu)) for k in (F, A)}
    rovid = F if na[F] < na[A] else A if na[A] < na[F] else None
    kint_adu = max((l.rang for l in allas.kint_szin(adu)), default=0)
    rovid_max = max((l.rang for l in allas.szin(rovid, adu)), default=0) if rovid else 0

    def kiadas(t: KTerv) -> tuple[int, int]:
        """(a terv saját többletkiadása, az összes kiadás)."""
        plusz = 0
        for p in t.lepesek:
            if p.sema.azon in KERET_KIADO:
                # a rövid kezes lopás kiengedése (a kis lap kiadása a lopás előtt)
                # (az elé-lopás kontrollszerző kiadása a felmért vesztő — azt nem számoljuk újra)
                sajat_kiad = sum(1 for k in p.korok if k.fajta == "kiad" and (k.szin or p.szin) == p.szin)
                # (a felmért vesztők kiadása nem többlet: ♥B64 / ♥D2, az Á K kint — a két
                # kiengedés a két felmért kőr vesztő, a harmadik lopva; 4B01 #20)
                sajat_kiad = max(0, sajat_kiad - kiado.get(p.szin, 0))
                plusz += sajat_kiad
                # az elé-lopás kockázata csak a kiengedéses lopásnál: a kiengedés után a
                # védők adut hívhatnak, és a lopás a kis adukkal kint lévő aduk mellett megy
                # (a 215-ös mérés: a sima rövid kezes lopást is elvetette — 4A01#19, 4D01#2)
                if sajat_kiad and p.sema.azon != "LOPAS_ROVID_ELELOPASSAL" and rovid and kint_adu > rovid_max \
                        and any(k.fajta == "lop" and k.lopo == rovid for k in p.korok):
                    plusz += 1           # az előtte ülő védő elé lophat (kis aduk)
        tuntet = {k.szin or p.szin for p in t.lepesek for k in p.korok if k.fajta == "lop"}
        dob = {p.szerepek.get("CELSZIN") for p in t.lepesek if p.szerepek.get("CELSZIN")}
        # a dobó egység célszínének vesztőit eldobjuk (BM A-1: a ♥ vesztő a ♣-ra megy)
        alap = sum(0 if sz in dob else kiado.get(sz, 0) if sz in tuntet or sz == adu else vart.get(sz, 0)
                   for sz in "SHDC")
        return plusz, alap + plusz

    jo = []
    for t in tervek:
        plusz, ossz = kiadas(t)
        if plusz and ossz > fm.megengedett:
            continue             # a terv maga ad ki többet, mint amennyi belefér
        jo.append(t)
    return jo or tervek


def _elzaras_adu(allas: Allas, technikak: dict, tervek: list[KTerv], ures) -> list[KTerv]:
    """ELZARAS (a szerkesztő, 2026-12-19, 4B01 #11): ha van elzárandó védő, és az aduszín
    nem tömör (a felső lapjainkkal nem ejthető minden kint lévő adu), az adu nem az
    általános kiaduzással megy (Á, K lehívása), hanem színkezelésként, legfeljebb egy
    vesztéssel — a kezelés a közel azonos vonalak közül azt választja, amelyiknél az
    elzárandó védő nem kerül ütésbe (♥ÁK10643 / ♥852: ♥Á, aztán impassz Kelet ellen; ha nem
    ül, Nyugat üt). Hozama 0 (nem forrás): a tervek esélysora nem változik, csak az adu
    kezelése. Csak a még aduegység nélküli tervekbe kerül, az első helyre (kiaduzás előtt)."""
    import dataclasses
    from .tervfogas import elzarando
    adu = allas.adu
    try:
        elz = elzarando(allas)
    except Exception:                            # noqa: BLE001
        return tervek
    if elz is None:
        return tervek
    sajat = sorted((l.rang for k in (allas.felvevo, allas.asztal) for l in allas.szin(k, adu)), reverse=True)
    kint = sorted((l.rang for l in allas.kint_szin(adu)), reverse=True)
    if not kint or not sajat:
        return tervek
    felso = sum(1 for r in sajat if r > kint[0])
    if felso >= len(kint):
        return tervek                            # tömör: a lehívás minden adut ejt
    hossz = max(len(allas.szin(allas.felvevo, adu)), len(allas.szin(allas.asztal, adu)))
    p = szinkezeles_peldany(allas, technikak, adu, hossz, 1, ures, hozam_nelkul=True)
    if p is None:
        return tervek
    nev = {"N": "Észak", "E": "Kelet", "S": "Dél", "W": "Nyugat"}[elz[1]]
    p = dataclasses.replace(p, hozam=0, szerepek=dict(p.szerepek, elzaras=f"{nev} ({elz[2]})"))
    ki = []
    for t in tervek:
        if any(q.szin == adu for q in t.lepesek):
            ki.append(t)
            continue
        f = ("E",) + tuple(t.fazis) if t.fazis else None
        ki.append(dataclasses.replace(t, lepesek=[p] + list(t.lepesek), fazis=f))
    return ki


# --- 2. A végrehajtó ------------------------------------------------------------------

# MEGFIGYELT_NYERO régi része: a negyedik kéz „nem ütött fölé” következtetése (kikapcsolva)
NEGYEDIK_KOVETKEZTETES = _os.getenv("KIBIC_K_NEGYEDIK_KOVETKEZTETES", "0") != "0"


# a hozzátevési séma teendője a kényszerben (Vegrehajto.kenyszer): a színből a legkisebb lap
KICSI = "KICSI"
KIUTES = "KIUTES"      # KIUTES_DONTES: a kiaduzás most
HALASZT = "HALASZT"    # KIUTES_DONTES: a kiaduzás vár
DOB = "DOB"          # VESZTORE_ADU: lopás helyett egy valódi vesztő dobása


_VEDOHIVAS_TAR: dict = {}

# a keresztlopás sémái (felváltott lopáskörök: KULSO_NYERO_IDOBEN, KERESZT_ATRENDEZES)
KERESZT_SEMAK = ("KERESZTLOPAS", "KERESZTLOPAS_KIURITESSEL", "MAGAS_KERESZTLOPAS")
SZIN_JEL = dict(zip("SHDC", "♠♥♦♣"))


def _vedohivas_ertekek(X, Y, kint, ures1, ures2, lx, ly, adu, hivo, lead, celok,
                       ax=None, ay=None) -> list:
    """SZINKEZELES_VEDOHIVASRA: célonként a második kezünk lapjainak esélye (a hívott
    lappal összeférő tartásokon). A szimulációk ugyanazt a helyzetet sokszor kérdezik
    (a kint lévő lapok a mi szemünkből egyformák): gyorsítótárban.
    VEDOHIVAS_ATMENET: `ax`/`ay` a kezek átmenetei a színen kívül (None: korlátlan); a
    kört a védő hívja, utána az üt tovább, aki a kört vitte."""
    from . import tervszinkezeles as ts
    kulcs = (X, Y, kint, ures1, ures2, lx, ly, adu, hivo, lead, celok, ax, ay)
    if kulcs in _VEDOHIVAS_TAR:
        return _VEDOHIVAS_TAR[kulcs]
    el = ts.Elemzo(ts.Feladat(X, Y, kint, ures1, ures2, lx, ly, ax, ay,
                              None if ax is None and ay is None else "-", adu=adu))
    ki = []
    for k, m in celok:
        try:
            ert, W = el.vedo_hivas(hivo, lead, k, m)
        except Exception:                        # noqa: BLE001
            ki = []
            break
        if not W:
            ki = []
            break
        ki.append(((k, m), {c: v[0] / W for c, v in ert.items()}))
    if len(_VEDOHIVAS_TAR) > 20000:
        _VEDOHIVAS_TAR.clear()
    _VEDOHIVAS_TAR[kulcs] = ki
    return ki


class Vegrehajto:
    """A felvevő oldal politikája egy világon: a terv egységei körökre bontva."""

    def __init__(self, terv: KTerv, j: tj.Jatek, naplo: list | None = None):
        self.egysegek = [Egyseg(p, fazis=(terv.fazis[i] if terv.fazis else None))
                         for i, p in enumerate(terv.lepesek)]
        self.szakaszos = terv.fazis is not None
        self.adu_kint = getattr(terv, "adu_kint", 0)
        self.j = j
        self.adu = j.adu
        self.folyo: tuple | None = None      # (egység, kör, az ütés kezdő indexe)
        self.szandek: dict[str, tuple] = {}  # a partner kéz teendője a mostani ütésben
        self.szandek_utes = -1
        self.naplo = naplo
        self.cel = None                      # az összes kell ütés (a lejátszó adja)
        self.igeny = terv.igeny
        # a megszerzett hozam: a biztos egységeké előre beszámít
        self.megszerzett = sum(e.p.hozam for e in self.egysegek if e.biztos)
        self.kitekintes = False              # előrenézés (egyszerű védőkkel): még nem segít, lásd a doksit
        self.politikak: dict[int, object] = {}   # az elemzős egységek politikája (egység sorszáma)
        self.kezdo = len(j.lapok)
        self.feldolgozott = len(j.lapok) - len(j.lapok) % 4
        self.kitekintes_db = 5
        self.kitekintes_vilag = 4
        # MAGAS_LOPAS: a licit és a lejátszás szerint sorsolt világok (a lépéskérésnél a
        # tervműhely adja, lustán): f(lapszám) -> list[Leosztas] | None
        self.vilag_fv = None

    # -- látott tények --
    def _mi_kezek(self) -> tuple[str, str]:
        return (self.j.felvevo, self.j.asztal)

    def _kint_felett(self, l: Lap) -> bool:
        return any(x.rang > l.rang for x in self.j.kint(l.szin))

    def _nyero(self, l: Lap) -> bool:
        return not self._kint_felett(l)

    def _megfigyelt_nyero(self, l: Lap, utes) -> bool:
        """A folyó ütésben `l` biztosan üt-e a látott lapok szerint (MEGFIGYELT_NYERO, a
        szerkesztő 2026-11-21, BM A-2 #5): ha a színt élő elemzős egység kezeli, a
        tartásai közül csak azok maradnak, amelyek a lement lapokkal összeférnek (egy
        sikerült impassz után a király nem lehet a mögötte ülő védőnél). Ha a még tevő
        védőknek egyik ilyen tartásban sincs `l`-nél nagyobb lapja, `l` biztos ütés."""
        if self._nyero(l):
            return True
        if not SZABALY["MEGFIGYELT_NYERO"]:
            return False
        j = self.j
        sz = l.szin
        pol = next((p for ei, p in self.politikak.items()
                    if self.egysegek[ei].p.szin == sz and self.egysegek[ei].el), None)
        if pol is None or (self.adu and sz != self.adu and any(
                x.szin == self.adu for _, x in utes)):
            return False
        try:
            _, idx, l1, l2, *_ = pol.node
            tart = [(pol.el.tart[i][0] - l1[n], pol.el.tart[i][1] - l2[n]) for n, i in enumerate(idx)]
        except Exception:                        # noqa: BLE001
            return False
        if not tart:
            return False
        v1, v2 = kovetkezo_ules(j.felvevo, 1), kovetkezo_ules(j.felvevo, 3)
        tett = {u for u, _ in utes}
        latott = {v: {x.rang for u, x in utes if u == v and x.szin == sz} for v in (v1, v2)}
        hatra = [v for v in (v1, v2) if v not in tett]
        if not hatra:
            return True
        # a korábbi ütések a színben: ha a negyedik kéz védője nem ütött fölé, pedig
        # tudott volna, az ilyen tartás kiesett — EZ MÁR NEM ÉL (a szerkesztő,
        # 2026-11-22): a felvevő hívására tett lapjukból nem olvasunk semmit (nincs
        # ütéskényszer); a lement lap csak annyit mond, hogy nála volt.
        L = j.lapok if NEGYEDIK_KOVETKEZTETES else []
        kesz = len(L) - len(L) % 4
        negyedik = []                            # (védő, a nyerő rangja, később tett lapjai)
        for i in range(0, kesz, 4):
            ut = L[i:i + 4]
            if ut[0][1].szin != sz:
                continue
            gy, gl = j.nyertes(ut)
            d, dl = ut[3]
            if j.mi(gy) and gl.szin == sz and d in (v1, v2) and dl.szin == sz and dl.rang < gl.rang:
                kesobb = {x.rang for u, x in L[i + 4:] if u == d and x.szin == sz}
                negyedik.append((d, gl.rang, kesobb))
        for a, b in tart:
            kez = {v1: a, v2: b}
            if any(not latott[v] <= kez[v] for v in (v1, v2)):
                continue                         # a látott lappal össze nem férő tartás
            if any(any(r > w for r in (kez[d] | k)) for d, w, k in negyedik):
                continue                         # a negyedik kéz nem engedett volna
            if any(r > l.rang for v in hatra for r in kez[v]):
                return False
        return True

    def _bedobasra_var(self, e: "Egyseg") -> bool:
        """BEDOBAS_TARTALEK: a kényszerszín egysége vár, amíg a bedobás körei tartanak;
        a sikeres bedobás után elmarad (a kényszerszínt a védő nyitja), csak a kudarca
        után indul."""
        if not SZABALY["BEDOBAS_TARTALEK"]:
            return False
        if e.allapot == "var" and any(
                b is not e and b.allapot in ("siker", "kesz") and b.p.sema.azon in ("BEDOBAS", "BEDOBAS_IMPASSZ")
                and e.p.szin in (b.p.szerepek.get("K") or []) for b in self.egysegek):
            e.allapot = "elmarad"
            return True
        # ELIM_TARTALEK: a tartalékszín (TK) egysége is vár a bedobás végéig, de utána
        # nem marad el — a bedobás erre a színre nem kényszerít
        return any(b is not e and b.allapot == "var" and b.p.sema.azon in ("BEDOBAS", "BEDOBAS_IMPASSZ")
                   and e.p.szin in ((b.p.szerepek.get("K") or []) + (b.p.szerepek.get("TK") or []))
                   for b in self.egysegek)

    def _vetkoztetve(self, sz: str) -> bool:
        """VETKOZTETES_SZAMOL (a szerkesztő, 2026-12-19, 4R01 #2): a licit és a lejátszás
        szerint sorsolt világok legalább felében a kiadást megütő védőnek (akinél a színben
        a legnagyobb kint lévő lap van) ez az egyetlen lapja a színben — a vetkőztetés kész.
        Világok nélkül (a szimulációban) igaz: ott a lejátszás maga dönt."""
        vl = self.vilag_fv(len(self.j.lapok)) if self.vilag_fv is not None else None
        if not vl or len(vl) < 10:
            return True
        jatszott = {l for _, l in self.j.lapok}
        jo = 0
        for w in vl:
            ny = None
            for v in (kovetkezo_ules(self.j.felvevo, 1), kovetkezo_ules(self.j.felvevo, 3)):
                lap = [l for l in w.kezek[v].lapok if l.szin == sz and l not in jatszott]
                if lap and (ny is None or max(x.rang for x in lap) > ny[0]):
                    ny = (max(x.rang for x in lap), len(lap))
            jo += ny is not None and ny[1] == 1
        return jo * 2 >= len(vl)

    def _bedobas_folosleges(self, e: "Egyseg", k: Kor) -> bool:
        if not SZABALY["BEDOBAS_TARTALEK"] or e.p.sema.azon != "BEDOBAS":
            return False
        j = self.j
        mi = max((l.rang for u in self._mi_kezek() for l in j.szin(u, k.szin)), default=0)
        return mi > 0 and not any(l.rang > mi for l in j.kint(k.szin))

    def _bedobas_borult(self, e: "Egyseg") -> bool:
        """Az aduszín a kiadó szín, a felső adukat már lehívtuk, de a mieink fölött
        vagy mellett egynél több adu maradt kint (pl. 4-1-es aduelosztás): a nyerő védő
        adut hívhat vissza (vagy egy eliminált színt kis aduval lop) — a bedobás nem
        kényszerít, a tartaléka (a kényszerszín egysége) indul."""
        if not SZABALY["BEDOBAS_TARTALEK"] or e.p.sema.azon != "BEDOBAS" or e.p.szin != self.adu:
            return False
        j = self.j
        mieink = j.kezek[j.felvevo] | j.kezek[j.asztal]
        if any(l in mieink for l in (e.p.szerepek.get("NY") or [])):
            return False
        return len(j.kint(e.p.szin)) > 1

    def _kint_adu(self) -> int:
        return len(self.j.kint(self.adu)) if self.adu else 0

    def _tartalek(self) -> int:
        """Ennyi ütést veszthetünk még (a kiadási keret)."""
        if self.cel is None:
            return 0
        j = self.j
        kesz = len(j.lapok) // 4
        mi = j.felvevo_utesek()
        return (13 - self.cel) - (kesz - mi)

    def _szin_igeny(self, sz: str) -> int | None:
        """FELTETELES (a szerkesztő, 2026-11-23, MB 49): ennyi ütés kell még a `sz` színből
        — a felvétel céljából a már megszerzett ütések és a többi szín biztos (felső)
        ütései után. Az esélyek kombinációjában a második esély célja az első kimenetétől
        függ: ha a káró 3 ütést hozott, a kőrből elég 4 (egy kiadással); ha csak 2-t, 5
        kell (két impasszal)."""
        if self.cel is None:
            return None
        from .tervfogas import biztos_utesek
        j = self.j
        kezek = {u: [l for l in j.kezek[u] if l.szin != sz] for u in (j.felvevo, j.asztal)}
        kint = [l for s in "SHDC" for l in j.kint(s)]
        return self.cel - j.felvevo_utesek() - biztos_utesek(kezek, kint, self.adu)

    def _hianyok(self) -> dict:
        """Ülés → a színek, amelyekből már kimutatott (a lement lapokból)."""
        j = self.j
        ki: dict = {u: set() for u in "NESW"}
        for i in range(0, len(j.lapok), 4):
            utes = j.lapok[i:i + 4]
            hivott = utes[0][1].szin
            for u, l in utes[1:]:
                if l.szin != hivott:
                    ki[u].add(hivott)
        return ki

    def _veszely(self, sz: str, m: int):
        """VESZELYES_KEZ (a szerkesztő, 2026-11-24, BM A-11): a vesztéskeret védőnként. Egy
        védő veszélyes, ha ütésbe kerülve olyan hívása van, ami a védőknek plusz ütést hoz
        — lehív a kereten túl, vagy átimpasszolja a figuránkat. Csak a látott lapokból és a
        kimutatásokból (a védők lapválasztásából nem): ha D minden lehetséges elosztásban
        többet visz, mint amennyi a keretből a színbeli vesztés után marad, felé legfeljebb
        annyi mehet; ha csak egyes elosztásokban, D a kerülendő kéz (egyenlő esélynél
        felé ne adjunk ki). Visszaadja: (keret — egész, vagy (összes, V1, V2) —, kerülendő
        szerep vagy None)."""
        from .tervfogas import tervezett_vesztes, vedo_hivas
        if not SZABALY["VESZELYES_KEZ"] or self.cel is None or m <= 0:
            return m, self._elzaras_kerul(sz)
        j = self.j
        tar = getattr(self, "_veszely_tar", None)
        if tar is not None and tar[0] == (len(j.lapok), sz, m):
            return tar[1]
        ki = self._veszely_szamol(sz, m)
        if ki[1] is None:
            ki = (ki[0], self._elzaras_kerul(sz))
        self._veszely_tar = ((len(j.lapok), sz, m), ki)
        return ki

    def _allas_most(self) -> Allas:
        """A pillanatnyi állás a látott lapokból (ELZARAS)."""
        j = self.j
        F, A = j.felvevo, j.asztal
        return Allas(felvevo=F, adu=self.adu, kezek={F: set(j.kezek[F]), A: set(j.kezek[A])},
                     kint={l for s_ in "SHDC" for l in j.kint(s_)}, cel=0, hatra=0, soron=F)

    def _elzaras_kerul(self, sz: str) -> str | None:
        """ELZARAS (a szerkesztő, 2026-12-19, 4B01 #11): az elzárandó védő szerepe ("V1"/"V2")
        a pillanatnyi lapokból (minden újratervezésnél és lapnál újra), ha nem a kezelt
        színben veszélyes; vagy None."""
        if not SZABALY["ELZARAS"]:
            return None
        from .tervfogas import elzarando
        j = self.j
        kulcs = len(j.lapok)
        tar = getattr(self, "_elzaras_tar", None)
        if tar is None or tar[0] != kulcs:
            try:
                tar = (kulcs, elzarando(self._allas_most()))
            except Exception:                    # noqa: BLE001
                tar = (kulcs, None)
            self._elzaras_tar = tar
        e = tar[1]
        return e[0] if e is not None and e[2] != sz else None

    def _veszely_szamol(self, sz: str, m: int):
        from .tervfogas import tervezett_vesztes, vedo_hivas
        j = self.j
        hiany = self._hianyok()
        kezek = {u: list(j.kezek[u]) for u in (j.felvevo, j.asztal)}
        kint_l = [l for s_ in "SHDC" for l in j.kint(s_)]
        tervszin = {e.p.szin for e in self._aktiv() if not biztos_egyseg(e.p) and e.p.szin}
        terv = {s_: tervezett_vesztes(kezek, kint_l, [s_]) for s_ in tervszin}
        szabad = max(0, self._tartalek()) - sum(v for s_, v in terv.items() if s_ != sz)
        keret, kockazat = m, {}
        for szerep in ("V1", "V2"):
            D = kovetkezo_ules(j.felvevo, 1 if szerep == "V1" else 3)
            P = j.partner(D)
            bal, jobb = kovetkezo_ules(D, 1), kovetkezo_ules(D, 3)
            ext_min = ext_max = 0
            for s_ in "SHDC":
                if s_ == sz or s_ == self.adu:
                    continue
                kint = frozenset(l.rang for l in j.kint(s_))
                if not kint:
                    continue
                B = frozenset(l.rang for l in j.szin(bal, s_))
                J = frozenset(l.rang for l in j.szin(jobb, s_))
                lb = bool(self.adu) and not B and bool(j.szin(bal, self.adu))
                lj = bool(self.adu) and not J and bool(j.szin(jobb, self.adu))
                lo, hi = vedo_hivas(B, J, kint, s_ in hiany[D], s_ in hiany[P], lb, lj)
                t = terv.get(s_, 0)
                ext_min, ext_max = max(ext_min, lo - t), max(ext_max, hi - t)
            if ext_min > 0 and 1 + ext_min > szabad:
                keret = tuple_keret(keret, szerep, max(0, min(m, szabad - ext_min)))
            elif ext_max > 0 and 1 + ext_max > szabad:
                kockazat[szerep] = ext_max
        kerul = None
        if len(kockazat) == 1:
            kerul = next(iter(kockazat))
        elif len(kockazat) == 2 and kockazat["V1"] != kockazat["V2"]:
            kerul = max(kockazat, key=kockazat.get)
        return keret, kerul

    def _fogas_foglalt(self) -> set[Lap]:
        """FOGAS_VEDES (a szerkesztő, 2026-11-23): a megfelelő fogás lapjai nem átmenetek
        és nem dobhatók, amíg a hátralévő tervezett ütések — a fogás ütésével együtt —
        nincsenek meg biztos ütésként, és amíg a terv még ütést ad ki (a kiadás feltétele a
        megfelelő fogás). A tervezett ütés a terv célja (`cel`)."""
        from .tervfogas import biztos_utesek, foglalt_fogas, tervezett_vesztes
        j = self.j
        if self.cel is None:
            return set()
        kulcs = len(j.lapok)
        tar = getattr(self, "_fogas_tar", None)
        if tar is not None and tar[0] == kulcs:
            return tar[1]
        kezek = {u: list(j.kezek[u]) for u in (j.felvevo, j.asztal)}
        kint = [l for sz in "SHDC" for l in j.kint(sz)]
        kell = self.cel - j.felvevo_utesek()
        szinek = {e.p.szin for e in self._aktiv() if not biztos_egyseg(e.p) and e.p.szin}
        szinenkent = {sz: tervezett_vesztes(kezek, kint, [sz]) for sz in szinek}
        tervezett = sum(szinenkent.values())
        ki: set[Lap] = set()
        # a fogás szabad, ha a tervezett ütések (a fogáséval együtt) biztosan megvannak, és a
        # terv már nem ad ki ütést (a kiadás feltétele a megfelelő fogás); a hátralévő
        # kiadások száma a kiadási alkalmak száma (a szerkesztő, 2026-11-23, MB 49)
        if kell > 0 and (tervezett > 0 or biztos_utesek(kezek, kint, self.adu) < kell):
            ki = foglalt_fogas(kezek, kint, self.adu, self._tartalek() - tervezett,
                               alkalom=max(1, tervezett),
                               kiado={sz for sz, db in szinenkent.items() if db})
        self._fogas_tar = (kulcs, ki)
        return ki

    def _jegyez(self, s: str):
        if self.naplo is not None:
            self.naplo.append(f"{len(self.j.lapok) // 4 + 1}. ütés: {s}")

    # -- foglalások --
    def _adu_parok(self):
        """ADU_ATMENET (a szerkesztő, 2026-12-14, 4U01 #2, 6♦): ha egy élő egység még a
        hosszabb adus kézben lop (a lopó kéz H, a hívó — a lopáshoz átmenet kell bele — P), a P-be vezető
        aduátmenetek: P aduit alulról párosítjuk H nála kisebb aduival, alulról.
        W ♦KJ3 / E ♦AQ1076 52: ♦3–♦2, ♦J–♦5, ♦K–♦6 — három átmenet; a ♦3-as csak akkor
        üt, ha a védők nagyobb adui elfogytak.
        Visszaad: (H, P, a párok [(P lapja, H lapja)], a hátralévő lopások) vagy None."""
        if not SZABALY["ADU_ATMENET"] or not self.adu:
            return None
        j = self.j
        for e in self._aktiv():
            lop = [k for k in e.p.korok[e.i:] if k.fajta == "lop" and k.hivo and k.lopo]
            if not lop:
                continue
            H, P = lop[0].lopo, lop[0].hivo
            if H not in (j.felvevo, j.asztal) or P not in (j.felvevo, j.asztal):
                continue
            if len(j.szin(H, self.adu)) <= len(j.szin(P, self.adu)):
                # a rövidebb adus kéz minden adója lopás (BridgeMasters #1): ott nem
                # cserélhetjük átmenetre
                continue
            hh = list(j.szin(H, self.adu))
            parok = []
            for p in j.szin(P, self.adu):
                h = next((x for x in hh if x.rang < p.rang), None)
                if h is not None:
                    hh.remove(h)
                    parok.append((p, h))
            return H, P, parok, len(lop)
        return None

    def _aktiv(self) -> list[Egyseg]:
        return [e for e in self.egysegek if e.el]

    def _foglalt_kemeny(self) -> set[Lap]:
        """A sémák (nem elemzős egységek) kifejezetten megnevezett lapjai — a szöktetés
        figurája és kísérője, a dobóhely és kísérője —, és a hozzátevési séma megtartott
        lapjai. A dobás ezeket a színpotenciál előtt kíméli; az elemzős színkezelés a szín
        minden lapját foglalja, azt a potenciál dönti el (a 30. parti, 4. ütés)."""
        mieink = self.j.kezek[self.j.felvevo] | self.j.kezek[self.j.asztal]
        f = set(getattr(self, "megtart", set())) & mieink
        for e in self._aktiv():
            if e.p.sema.fajta != "elemzo":
                f |= (e.p.hasznal | e.p.elfogyaszt) & mieink
                # a szöktetés / impassz hívó kezének kis lapja (a 38. tábla: a ♠2-t a
                # dobóhelyre dobta, és a D felé már csak az Á-val hívhatott)
                for k in e.p.korok[e.i:]:
                    if k.fajta == "impassz" and k.hivo:
                        kicsi = [l for l in self.j.szin(k.hivo, k.szin) if l not in f and l != k.lap]
                        if kicsi:
                            f.add(min(kicsi, key=lambda x: x.rang))
        return f

    def _foglalt(self) -> set[Lap]:
        """A még élő egységek lapjai, és a köreikhez szükséges kis lapok."""
        f: set[Lap] = set()
        mieink = self.j.kezek[self.j.felvevo] | self.j.kezek[self.j.asztal]
        # a hozzátevési séma megtartott lapjai (Bath-csel: a szín fogásai — nem átmenet,
        # nem dobás, a védők színe ellen kellenek)
        f |= getattr(self, "megtart", set()) & mieink
        if SZABALY["FOGAS_VEDES"]:
            f |= self._fogas_foglalt()
        aktiv = self._aktiv()
        for e in aktiv:
            f |= (e.p.hasznal | e.p.elfogyaszt) & mieink
        if SZABALY["MAGAS_KERESZT_LOPO"] and self.adu and any(
                e.p.sema.azon == "MAGAS_KERESZTLOPAS" for e in aktiv):
            # MAGAS_KERESZT_LOPO: a magas aduk a lopásoké — aduhívásra a kicsi (♠5) megy
            mi_max = max((l.rang for x in self._mi_kezek() for l in self.j.szin(x, self.adu)), default=0)
            kint = [l.rang for l in self.j.kint(self.adu) if l.rang < mi_max]
            f |= {l for x in self._mi_kezek() for l in self.j.szin(x, self.adu)
                  if not kint or l.rang > max(kint)}
        pr = self._adu_parok()
        if pr is not None:
            # ADU_ATMENET: a párok lapjai az átmenetekhez kellenek (a partner a páron
            # kívüli aduját teszi a lopó kéz magas adujára)
            f |= {l for par in pr[2] for l in par}

        def kicsit(kez, sz, felso=False):
            kicsi = [l for l in self.j.szin(kez, sz) if l not in f]
            if kicsi:
                f.add(max(kicsi, key=lambda x: x.rang) if felso else kicsi[0])

        for e in aktiv:
            for k in e.p.korok[e.i:]:
                if k.fajta == "impassz" and k.hivo:
                    kicsit(k.hivo, k.szin)                 # a kéz felé hívott kis lap
                elif k.fajta in ("lop", "kiad") and k.hivo:
                    # a lopásra / a kiadásra hívott lap: bármelyik megfelel, ezért a
                    # nagyobbat tartjuk meg (LOPAS_HIVAS_FELSO, a szerkesztő, 2026-12-16,
                    # 4E01 #12: a ♦Á alá a ♦4 megy, nem a ♦B)
                    kicsit(k.hivo, k.szin, SZABALY["LOPAS_HIVAS_FELSO"] and k.fajta == "lop")
                elif k.fajta == "lehiv" and k.lap is not None and k.lap in mieink:
                    # kísérő lap: a másik kéz is tesz egy lapot, ne a kulcslapját
                    X = j_keze(self.j, k.lap)
                    Y = self.j.partner(X)
                    if self.j.szin(Y, k.szin) and not any(
                            kk.lap in self.j.kezek[Y] for kk in e.p.korok if kk is not k and kk.lap is not None
                            and kk.szin == k.szin and kk.fajta == "lehiv" and False):
                        kicsit(Y, k.szin)
        return f

    def _lopas_igeny(self, kez: str) -> int:
        return sum(1 for e in self._aktiv() for k in e.p.korok[e.i:]
                   if k.fajta == "lop" and k.lopo == kez)

    def _adukor_mehet(self) -> bool:
        """Egy adukör nem viheti el a lopásokra foglalt adukat; az aduszín elemzős
        kezelése alatt (az a kiaduzás) nincs általános adukör."""
        if not self.adu:
            return False
        if self.adu_kint and self._kint_adu() <= self.adu_kint:
            return False                          # RESZLEGES_KIADUZAS: a kiaduzás itt megáll
        if any(e.el and e.p.sema.fajta == "elemzo" and e.p.szin == self.adu for e in self.egysegek):
            return False
        for u in self._mi_kezek():
            n = len(self.j.szin(u, self.adu))
            if n - (1 if n else 0) < self._lopas_igeny(u):
                return False
        return True

    # -- egy körünk eredménye --
    def _szerep(self, u: str) -> str:
        j = self.j
        if u == j.felvevo:
            return "X"
        if u == j.asztal:
            return "Y"
        return "V1" if u == kovetkezo_ules(j.felvevo, 1) else "V2"

    def _politika_lep(self):
        """A lement teljes ütések az elemzős egységek politikájának (a szín ütései)."""
        from .tervszinkezeles import LOP
        j = self.j
        while self.feldolgozott + 4 <= len(j.lapok):
            utes = j.lapok[self.feldolgozott:self.feldolgozott + 4]
            self.feldolgozott += 4
            hivott = utes[0][1].szin
            for ei, pol in list(self.politikak.items()):
                sz = self.egysegek[ei].p.szin
                if hivott != sz:
                    continue
                lepes = []
                for u, l in utes:
                    if l.szin == sz:
                        c = l.rang
                    elif self.adu and l.szin == self.adu and sz != self.adu:
                        c = LOP
                    else:
                        c = None
                    lepes.append((self._szerep(u), c))
                try:
                    pol.lep(tuple(lepes))
                except Exception:                # noqa: BLE001 — a politika elveszett: újraépül
                    del self.politikak[ei]

    def _atm_nyers(self, sz: str):
        j = self.j
        if sz == self.adu and not SZABALY["ELEMZO_ATM_ADU"]:
            return None, None
        return elemzo_atmenetek(
            {j.felvevo: set(j.kezek[j.felvevo]), j.asztal: set(j.kezek[j.asztal])},
            j.felvevo, j.asztal, [l for s_ in "SHDC" for l in j.kint(s_)], self.adu, sz)

    def _atmenet_elosztas(self, ei: int, ax: int, ay: int) -> tuple[int, int]:
        """ATMENET_ELOSZTAS (általános szabály, a szerkesztő 2026-11-20, BM A-2 #5): ha két
        színkezelés ugyanazokra az átmenetekre számít, a terv osztja el őket úgy, hogy a
        két kezelés együttes esélye a legnagyobb legyen. „Az 1. problémát (a ♠K
        elfogása, két impassz) csak egy módon lehet megoldani, ahhoz két híd kell az
        asztalra; a 2. probléma (a kőr) megoldásához nem marad asztalra menet, tehát csak
        az eltalálás marad.” Visszaadja az `ei` egységnek jutó átmeneteket."""
        if not SZABALY["ATMENET_ELOSZTAS"]:
            return ax, ay
        masok = []
        for ej, e in enumerate(self.egysegek):
            if ej == ei or not e.el or e.p.sema.fajta != "elemzo" or not self.j.kint(e.p.szin):
                continue
            pj = self._politika(ej, osztas=False)
            if pj is not None and pj.el.korlatos:
                masok.append(pj)
        if len(masok) != 1:
            return ax, ay
        pi, pj = self.politikak.get(ei), masok[0]
        if pi is None or not pi.el.korlatos:
            return ax, ay
        hol_i = pi.node[0][6]
        legjobb, val = None, (ax, ay)
        for a in range(0, ax + 1):
            for b in range(0, ay + 1):
                p = pi.esely_atmenettel(a, b, hol_i) * pj.esely_atmenettel(ax - a, ay - b, "-")
                kulcs = (round(p, 6), a + b)          # egyenlő esélynél a több
                if legjobb is None or kulcs > legjobb:
                    legjobb, val = kulcs, (a, b)
        return val

    def _hivas_atadasa(self, ei: int) -> int | None:
        """ATMENET_ELOSZTAS, a mostani hívással (a szerkesztő 2026-11-21, BM A-2 #5): a kéz,
        amelyben most a hívás van, maga is egy átmenet. Ha két elemzős kezelés verseng az
        átmenetekért, és a másik kezelés ebből a kézből jobban tud indulni (az együttes
        esély nagyobb), most a másik kezelés köre jön. „Ha az asztalon kell ütnünk, onnan
        pikk impasszal jövünk kézbe az aduzás befejezéséhez.” Visszaadja a másik egység
        indexét, vagy None-t."""
        if not (SZABALY["ATMENET_ELOSZTAS"] and SZABALY["HIVAS_ATADAS"]):
            return None
        j = self.j
        if j.aktualis():
            return None
        soron = j.soron()
        if soron not in (j.felvevo, j.asztal):
            return None
        hol = "X" if soron == j.felvevo else "Y"
        pi = self._politika(ei)
        if pi is None or not pi.el.korlatos:
            return None
        ax, ay = self._atm_nyers(self.egysegek[ei].p.szin)
        if ax is None:
            return None
        masik = None
        for ej, e in enumerate(self.egysegek):
            if ej == ei or not e.el or e.p.sema.fajta != "elemzo" or not j.kint(e.p.szin):
                continue
            k = e.kor()
            if k is None or k.fajta != "elemzo":
                continue
            pj = self._politika(ej, osztas=False)
            if pj is not None and pj.el.korlatos:
                if masik is not None:
                    return None
                masik = (ej, pj)
        if masik is None:
            return None
        ej, pj = masik
        akc = pj.dontes()
        if akc is None or akc[0] != hol:
            return None                       # a másik kezelés sem innen indulna

        def legjobb(hol_i, hol_j):
            return max(pi.esely_atmenettel(a, b, hol_i) * pj.esely_atmenettel(ax - a, ay - b, hol_j)
                       for a in range(ax + 1) for b in range(ay + 1))
        # a másik kezelés köre után a hívás ott lesz, ahol a színben a nagyobb lapunk
        # van (egy impassz a villa kezében végződik, ha sikerül)
        szj = self.egysegek[ej].p.szin
        H, P = (j.felvevo, j.asztal) if hol == "X" else (j.asztal, j.felvevo)
        hlap = [l.rang for l in j.szin(H, szj)]
        plap = [l.rang for l in j.szin(P, szj)]
        utana = ("Y" if hol == "X" else "X") if plap and (not hlap or max(plap) > max(hlap)) else hol
        marad = legjobb(hol, "-")
        atad = legjobb(utana, hol)
        if atad > marad + 0.02:
            self._jegyez(f"a hívás a {self.egysegek[ej].p.rovid} kezelésé "
                         f"(együtt {atad:.0%}, nem {marad:.0%})")
            return ej
        return None

    def _politika(self, ei: int, osztas: bool = True):
        """Az elemzős egység politikája (lustán; ha a lapjaink nem egyeznek, újraépül a
        mostani állásból, a cél még hiányzó részével)."""
        from .tervszinpolitika import SzinPolitika
        j = self.j
        e = self.egysegek[ei]
        sz = e.p.szin
        X = frozenset(l.rang for l in j.szin(j.felvevo, sz))
        Y = frozenset(l.rang for l in j.szin(j.asztal, sz))
        pol = self.politikak.get(ei)
        if pol is not None and SZABALY["KOMBINACIO"] and self.cel is not None \
                and pol.m > max(0, self._tartalek()):
            pol = None                           # a közös keret szűkült: újraépül (KOMBINACIO)
        igeny = self._szin_igeny(sz) if SZABALY["FELTETELES"] else None
        if pol is not None and igeny is not None and 1 <= igeny < pol.k:
            pol = None                           # kevesebb ütés kell a színből: újraépül (FELTETELES)
        if pol is not None and SZABALY["VESZELYES_KEZ"] and pol.m > 0:
            # VESZELYES_KEZ: ha egy védő (pl. egy kimutatás óta) veszélyes lett, vagy más a
            # kerülendő kéz, a kezelés újraépül
            mv, kerul = self._veszely(sz, pol.m)
            most = pol.keret if not isinstance(pol.keret, int) else (pol.keret,) * 3
            uj = mv if not isinstance(mv, int) else (mv,) * 3
            if kerul != pol.f.kerul or any(a < b for a, b in zip(uj[1:], most[1:])):
                pol = None
        if pol is not None and pol.lapjaink() == (X, Y):
            ax, ay = self._atm_nyers(sz)
            if ax is not None and not j.aktualis():
                soron = j.soron()
                pol.frissit(ax, ay, "X" if soron == j.felvevo else ("Y" if soron == j.asztal else "-"))
                if osztas:
                    ax2, ay2 = self._atmenet_elosztas(ei, ax, ay)
                    if (ax2, ay2) != (ax, ay):
                        pol.frissit(ax2, ay2, pol.node[0][6])
            return pol
        # a cél: a terv óta a színben szerzett / vesztett ütések levonásával
        nyert = vesztett = 0
        L = j.lapok
        for i in range(self.kezdo - self.kezdo % 4, len(L) - len(L) % 4, 4):
            ut = L[i:i + 4]
            if len(ut) == 4 and sz == self.adu and ut[0][1].szin != sz:
                # az aduszín kezelésében a lopásunk is aduütés (egy adunk elfogyott rá)
                gy, gl = j.nyertes(ut)
                if j.mi(gy) and gl.szin == sz:
                    nyert += 1
                continue
            if len(ut) < 4 or ut[0][1].szin != sz:
                continue
            gy, gl = j.nyertes(ut)
            if j.mi(gy):
                nyert += gl.szin == sz
            else:
                vesztett += 1
        ut = j.aktualis()
        if ut and sz == self.adu and ut[0][1].szin != sz and any(j.mi(u_) and l_.szin == sz for u_, l_ in ut):
            nyert += 1        # a folyó ütésben lopunk: aduütés (a lopó adu kikerült a kezünkből)
        k = e.p.szerepek["k"] - nyert
        m = e.p.szerepek["m"] - vesztett
        if SZABALY["KOMBINACIO"] and self.cel is not None:
            # KOMBINACIO: a vesztéskeret közös — a kezelés legfeljebb annyit veszíthet,
            # amennyi a teljes keretből még megmaradt (BM A-11: a ♦A kiadása után a ♣ már
            # vesztés nélkül, a látott lapok szerinti legbiztosabb módon)
            m = min(m, max(0, self._tartalek()))
        k_eredeti = k
        if igeny is not None and 1 <= igeny < k:
            # FELTETELES: a színből csak a még hiányzó ütések kellenek — a kezelés a
            # kisebb célra a legbiztosabb (pl. egy kiadással), nem a terv eredeti céljára;
            # a többletütés esélye ráadás, ha nem kockáztat (lent: ha az eredeti célú
            # kezelés ugyanakkora eséllyel hozza a szükségeset, az marad)
            k = igeny
        kint = frozenset(l.rang for l in j.kint(sz))
        v1, v2 = kovetkezo_ules(j.felvevo, 1), kovetkezo_ules(j.felvevo, 3)
        ures = list(szabad_helyek(L, v1, v2))
        lx, ly = elemzo_lopasok(self.adu, sz, len(j.szin(j.felvevo, self.adu)) if self.adu else 0,
                                len(j.szin(j.asztal, self.adu)) if self.adu else 0,
                                len(j.kint(self.adu)) if self.adu else 0,
                                len(X), len(Y), len(kint))
        ax, ay = self._atm_nyers(sz)
        hivas = None
        if ax is not None:
            soron = j.soron() if not j.aktualis() else None
            hivas = "X" if soron == j.felvevo else ("Y" if soron == j.asztal else "-")
        mv, kerul = self._veszely(sz, m)
        try:
            pol = SzinPolitika(X, Y, kint, ures[0], ures[1], k, mv, sz == self.adu, lx, ly, ax, ay, hivas,
                               kerul)
        except Exception:                        # noqa: BLE001
            return None
        if k < k_eredeti:
            try:
                pe = SzinPolitika(X, Y, kint, ures[0], ures[1], k_eredeti, mv, sz == self.adu, lx, ly,
                                  ax, ay, hivas, kerul)
                ki = pe.el.kimenetek(k_eredeti, mv)
                mt = mv if not isinstance(mv, int) else (mv,) * 3
                w = sum(pe.el.tart[i][2] for i, km in ki.items() if km.utes >= k and km.vesztes <= mt[0]
                        and km.vesztes1 <= mt[1] and km.vesztes2 <= mt[2])
                if w / pe.el.W >= pol.p - 1e-9:
                    pol = pe                     # a többletütésre is játszó kezelés nem kockáztat
            except Exception:                    # noqa: BLE001
                pass
        self.politikak[ei] = pol
        if osztas and ax is not None:
            ax2, ay2 = self._atmenet_elosztas(ei, ax, ay)
            if (ax2, ay2) != (ax, ay):
                pol.frissit(ax2, ay2, pol.node[0][6])
        return pol

    def _frissit(self):
        j = self.j
        self._politika_lep()
        if self.folyo and len(j.lapok) >= self.folyo[2] + 4:
            e, k, kezd = self.folyo
            nyu, _ = j.nyertes(j.lapok[kezd:kezd + 4])
            if k.fajta == "impassz" and getattr(k, "ag_lap", None) is not None:
                # ÁGAS KÖRÖK: ha az ág lapja (az ász) ütött, a védő figurát tett — „fed”
                tett = [l for _, l in j.lapok[kezd:kezd + 4]]
                e.ag = "fed" if k.ag_lap in tett else "nem"
                self._jegyez(f"{e.p.rovid}: " + ("a védő figurát tett — dobás és lopimpassz"
                                                  if e.ag == "fed" else "a kis lap ütött"))
            if k.fajta == "impassz":
                if j.mi(nyu):
                    self._siker(e)
                    e.allapot = "siker"
                else:
                    e.allapot = "kudarc"
                    self._jegyez(f"{e.p.rovid}: nem sikerült")
            if k.fajta != "elemzo":                # az elemzős egység körei a politikában
                e.i += 1
            self.folyo = None
        if SZABALY["IMPASSZ_OKAFOGYOTT"]:
            self._okafogyott_impassz()
        if SZABALY["VETKOZTETO"]:
            self._szamolo_korok()

    def _szamolo_korok(self):
        """VETKOZTETO_BESZORITAS: a „szamol” kör nem tesz lapot — az ág a kint maradt lapok
        száma szerint dől el a színben: hány lapot dobott a védő (0, 1, 2 vagy több)."""
        j = self.j
        for e in self.egysegek:
            if e.allapot != "var":
                continue
            k = e.kor()
            if k is None or k.fajta != "szamol" or (self.folyo and self.folyo[0] is e):
                continue
            if len(j.lapok) % 4:
                continue                           # az ütés végén számolunk
            dobott = max(0, (k.ag_n or 0) - len(j.kint(k.szin)))
            e.ag = str(min(2, dobott))
            self._jegyez(f"{e.p.rovid}: a védő {dobott} lapot dobott {k.szin}-ből — az ág: {e.ag}")
            e.i += 1

    def _okafogyott_impassz(self):
        """IMPASSZ_OKAFOGYOTT (a szerkesztő, 2026-12-08, a 89. tábla, 3♠): az impassz /
        szöktetés köre elmarad, ha a figura, amely mellett játszanánk, már lement — a lapunk
        a színben a legnagyobb, biztos ütés. Az egység sikerült (a lapja szabad nyerő), és a
        kis lap foglalása sem tartja tovább a hívó kéz lapjait (a ♣8 helyett a ♣D-t adta)."""
        j = self.j
        mieink = j.kezek[j.felvevo] | j.kezek[j.asztal]
        for e in self.egysegek:
            if e.allapot != "var" or (self.folyo and self.folyo[0] is e):
                continue
            k = e.kor()
            if k is None or k.fajta != "impassz" or k.lap is None or k.lap not in mieink \
                    or getattr(k, "ag_lap", None) is not None:
                continue
            if any(l.rang > k.lap.rang for l in j.kint(k.szin)):
                continue
            self._jegyez(f"{e.p.rovid}: a figura már lement — {k.lap} biztos ütés, az impassz elmarad")
            self._siker(e)
            e.allapot = "siker"
            e.i += 1

    def _siker(self, e: Egyseg):
        self._jegyez(f"{e.p.rovid}: sikerült")
        # az esélyek sora: ha egy sikerült, a többi elmarad (a lapjaik szabadok)
        if e.biztos:
            return
        self.megszerzett += e.p.hozam
        if self.megszerzett < self.igeny:
            return                               # még hiányzik: a többi esély is kell
        for x in self.egysegek:
            if x is not e and x.allapot == "var" and not x.biztos:
                x.allapot = "elmarad"

    # -- döntés --
    def lap(self, u: str) -> Lap:
        l = self._lap_alap(u)
        return self._hid_megorzes(u, l) if SZABALY["ATMENET_MEGORZES"] else l

    def _hid_megorzes(self, u: str, l):
        """ATMENET_MEGORZES (a szerkesztő, 2026-12-07, a 69. tábla): az egyenértékű lapok
        (a színben köztük nincs kint lévő, sem a folyó ütésben lement lap) közül az megy,
        amelyik után a két kezünk nem nyerő lapjai között mindkét irányban a legtöbb átmenet
        marad (a kéz egy lapja alatt a partnernek nagyobb van, és fordítva). Ingyen van: a
        lapok egyenértékűek. ♥B9764 / ♥Á53, kint ♥D10: a ♥6 (nem a ♥4) — a ♥4 a híd az
        asztal ♥5-éhez."""
        if l is None:
            return l
        j = self.j
        sz = l.szin
        if l not in j.kezek[u]:
            return l
        kint = j.kint(sz)
        if not kint:
            return l
        P = j.partner(u)
        lement = [x for _, x in j.aktualis() if x.szin == sz]
        tilos = [x.rang for x in kint] + [x.rang for x in lement]
        felso = max(x.rang for x in kint)

        def egyenerteku(a, b):
            lo, hi = sorted((a.rang, b.rang))
            return not any(lo < r < hi for r in tilos)

        jelolt = [c for c in j.szin(u, sz) if egyenerteku(c, l)]
        if len(jelolt) < 2:
            return l
        partner = [x.rang for x in j.szin(P, sz) if x.rang < felso]

        def pont(c):
            sajat = [x.rang for x in j.szin(u, sz) if x != c and x.rang < felso]
            oda = any(x < y for x in sajat for y in partner)
            vissza = any(y < x for x in sajat for y in partner)
            return int(oda) + int(vissza)

        alap = pont(l)
        legjobb = max(jelolt, key=lambda c: (pont(c), c == l, -c.rang))
        if pont(legjobb) > alap:
            self._jegyez(f"átmenet megőrzése: {legjobb} a(z) {l} helyett")
            return legjobb
        return l

    def _lap_alap(self, u: str) -> Lap:
        self._frissit()
        j = self.j
        kv = getattr(self, "kenyszer", None)
        if kv and len(j.lapok) in kv and kv[len(j.lapok)][0] == u:
            # HIVASRA_TETT_LAP: a terv lapja a védő hívására (a tervezéskor kiválasztva) —
            # egy lap, vagy a hozzátevési séma teendője (KICSI: a színből a legkisebb)
            d = kv[len(j.lapok)]
            l = d[1]
            ok = d[2] if len(d) > 2 and d[2] else "a terv lapja a hívásra (a tervek szimulációja szerint)"
            if l in (KIUTES, HALASZT):
                # KIUTES_DONTES: a hívás a terv szerint, de a kiaduzás most / később
                self.kiutes_kenyszer = (len(j.lapok), l)
                l = None
            elif l == KICSI:
                utes = j.aktualis()
                van = j.szin(u, utes[0][1].szin) if utes else []
                l = min(van, key=lambda x: x.rang) if van else None
            elif l == DOB:
                l = self._vesztore_dob(u)
                if l is not None:
                    # a terv vonala: a szín további hívásaira is vesztőt dobunk, amíg van
                    self.vesztore_szin = j.aktualis()[0][1].szin
            if l is not None and l in j.kezek[u]:
                self._jegyez(f"{l}: {ok}")
                return l
        utes_i = len(j.lapok) // 4
        if self.szandek_utes != utes_i:
            self.szandek, self.szandek_utes = {}, utes_i
        if not j.aktualis():
            return self._hivas(u)
        return self._kovetes(u)

    def _elotte_aktiv(self) -> bool:
        """Van-e még élő, kiaduzás előtti egység (a szakaszos tervben)."""
        return self.szakaszos and any(e.el and e.fazis == "E" and e.kor() is not None
                                      and not self._halasztott(e.kor()) for e in self.egysegek)

    def _halasztott(self, k: Kor) -> bool:
        """BEGYUJTES_HALASZTAS (a szerkesztő, 2026-12-15, 4E01 #12): a kiaduzás előtti
        egység `begyujtes` köre (biztos nyerők lehívása) a kiaduzás utánra marad, amíg
        kint adu van — a kikergetés a kiaduzás előtt, a magas lapok utána (különben
        ellopják). Ha adukör nem mehet, a kör a kiaduzás utáni sorban jön."""
        if SZABALY["BEDOBAS_SZAKASZOK"] and k.kiaduzas_utan and k.szin != self.adu \
                and self._kint_adu() > self.adu_kint and self._adukor_mehet():
            return True                      # BEDOBAS_SZAKASZOK: a kiadás a kiaduzás után
        return SZABALY["BEGYUJTES_HALASZTAS"] and k.begyujtes and bool(self._kint_adu())

    def _kikergeto_nyert(self, e: Egyseg, k: Kor) -> bool:
        """KIKERGETO_NYERT (a szerkesztő, 2026-12-15, 4E01 #12): a kikergetéses
        kimagasításban a védők nem ütötték a kikergetőnket (a ♥K-ra kicsi): a kör a
        miénk, de a kint lévő felső lap megmaradt — a következő magas lapunk lesz a
        kikergető (a hozam ugyanannyi: a kikergető ütött, a sor végén egy lap kevesebb).
        Igaz, ha a lement kikergetők közül több ütött, mint ahány magas körünk eddig
        kikergetőként lement."""
        if not SZABALY["KIKERGETO_NYERT"] or e.p.sema.azon != "VESZTOCSERES_KIMAGASITAS":
            return False
        mieink = self.j.kezek[self.j.felvevo] | self.j.kezek[self.j.asztal]
        kik = [kk.lap for kk in e.p.korok[:e.i] if not kk.csak_ha_siker and kk.lap is not None
               and kk.lap not in mieink]
        csere = [kk.lap for kk in e.p.korok[:e.i] if kk.csak_ha_siker and kk.lap is not None
                 and kk.lap not in mieink and not self._utott(kk.lap)]
        return sum(1 for l in kik if self._utott(l)) > len(csere)

    def _egyseg_sor(self, csak: str | None = None) -> list:
        """Az egységek sora; ha az első élő elemzős egység a mostani hívást egy másik
        elemzős egységnek adja át (HIVAS_ATADAS), az kerül előre."""
        sor = list(self.egysegek)
        for ei, e in enumerate(sor):
            if (csak is not None and e.fazis != csak) or not e.el:
                continue
            k = e.kor()
            if k is None or k.fajta != "elemzo":
                return sor
            ej = self._hivas_atadasa(ei)
            if ej is not None and (csak is None or self.egysegek[ej].fazis == csak):
                sor.remove(self.egysegek[ej])
                sor.insert(ei, self.egysegek[ej])
            return sor
        return sor

    def _kovetkezo_kor(self, csak: str | None = None, kihagy: tuple = ()) -> tuple[Egyseg, Kor] | None:
        """Az esélyek sorában az első élő egység soron következő köre. A már lement
        lapok köreit (átmenetként vagy védői hívásra tettük le) átlépi; a `csak_ha:
        siker` körnél dönt: a lap most nyerő-e (megfigyelt tény)."""
        j = self.j
        mieink = j.kezek[j.felvevo] | j.kezek[j.asztal]
        sor = self._egyseg_sor(csak)
        for e in sor:
            if csak is not None and e.fazis != csak:
                continue
            if e in kihagy:
                continue
            if self._bedobasra_var(e):
                continue
            while e.el:
                k = e.kor()
                if csak == "E" and k is not None and self._halasztott(k):
                    break                        # BEGYUJTES_HALASZTAS: a kiaduzás után
                if k is not None and k.fajta == "elemzo":
                    ei = self.egysegek.index(e)
                    pol = self._politika(ei)
                    akc = pol.dontes() if pol is not None else None
                    if SZABALY["KIMERULT"] and akc is None and pol is not None and pol.k > 0 and pol.m >= 0 \
                            and not j.kint(e.p.szin) and max(len(j.szin(j.felvevo, e.p.szin)),
                                                             len(j.szin(j.asztal, e.p.szin))) >= pol.k:
                        # a színben már nincs kint lap: a hátralévő ütések biztosak (a
                        # döntési fa itt véget ér), a begyűjtés viszi őket. Az egység
                        # lezárul, de a hozamát nem könyveljük: a terv többi egysége
                        # (pl. egy szöktetés) így tovább él — ez mérve jobb
                        e.allapot = "kudarc"
                        self._jegyez(f"{e.p.rovid}: a színben nincs több kint lap — a maradék begyűjtés")
                        break
                    if akc is None:
                        if pol is not None and pol.k <= 0 and e.p.szerepek.get("maradek") \
                                and e.i + 1 < len(e.p.korok):
                            # MARADEK_LOPAS: a színkezelés megvan — a maradék lap lopása jön
                            self._jegyez(f"{e.p.rovid}: a színkezelés megvan, a maradék lopása jön")
                            e.i += 1
                            continue
                        if pol is not None and pol.k <= 0:
                            if e.allapot == "var":
                                self._siker(e)
                            e.allapot = "kesz"
                        else:
                            e.allapot = "kudarc"
                            self._jegyez(f"{e.p.rovid}: nem sikerült (a látott lapokkal már nem érhető el)")
                        break
                    hivo = j.felvevo if akc[0] == "X" else j.asztal
                    lap = next((l for l in j.szin(hivo, k.szin) if l.rang == akc[1]), None)
                    if lap is None:
                        e.allapot = "kudarc"
                        break
                    return e, Kor("elemzo", k.szin, lap=lap, hivo=hivo)
                if k is None:
                    if e.allapot == "var":
                        self._siker(e)
                    e.allapot = "kesz"
                    break
                if k.fajta == "lehiv" and k.lap is not None and k.lap not in mieink:
                    e.i += 1
                    continue
                if k.fajta == "lop" and k.amig == "kint_tobb" and SZABALY["FELTETELES_LOPAS"] \
                        and len(j.kint(k.szin)) <= sum(1 for l in mieink
                                                       if l.szin == k.szin and self._nyero(l)):
                    # FELTETELES_LOPAS: a védők maradék lapjait a nyerőink elviszik — nem lopunk
                    self._jegyez(f"{e.p.rovid}: nem kell több lopás (kint {len(j.kint(k.szin))} lap)")
                    e.i += 1
                    continue
                if k.fajta == "lop" and getattr(e, "elelopas_lopott", False):
                    # ELELOPAS_KONTROLL: a védő nem lopott elé, a rövid kéz már lopott
                    self._jegyez(f"{e.p.rovid}: a lopás az elé-lopás körében megvolt")
                    e.i += 1
                    continue
                if k.fajta == "kiad" and k.amig == "nincs_kontroll" and SZABALY["ELELOPAS_KONTROLL"] \
                        and self._van_kontroll(k.szin):
                    # ELELOPAS_KONTROLL: a színben már van kontrollunk — nem kell kiadni
                    e.i += 1
                    continue
                if k.fajta == "kiad" and k.amig == "vetkoztetve" and SZABALY["VETKOZTETES_SZAMOL"] \
                        and not self._vetkoztetve(k.szin):
                    # VETKOZTETES_SZAMOL: a számolás szerint a kiadást megütő védőnek marad
                    # lapja a kiadó színben — a kényszerhívás nem jön létre, a tartalék jön
                    e.allapot = "kudarc"
                    self._jegyez(f"{e.p.rovid}: a számolás szerint az ütő védőnek marad kijátszója a színben")
                    break
                if k.fajta == "kiad" and self._bedobas_folosleges(e, k):
                    # a kiadandó vesztő eltűnt (pl. a hiányzó adudáma leesett): nincs mit
                    # kiadni — a bedobás célja teljesült, a tartaléka elmarad
                    self._jegyez(f"{e.p.rovid}: nincs kiadandó vesztő — a terv teljesült")
                    if e.allapot == "var":
                        self._siker(e)
                    e.allapot = "kesz"
                    break
                if self._bedobas_borult(e):
                    e.allapot = "kudarc"
                    self._jegyez(f"{e.p.rovid}: nem sikerült (a kiadás után a védőnek marad kijátszója)")
                    break
                if k.fajta == "impassz" and k.lap is not None and k.lap not in mieink:
                    # a villa lapja egy védői hívásra már lement: a megfigyelés dönt
                    e.i += 1
                    if self._utott(k.lap):
                        if e.allapot == "var":
                            self._siker(e)
                        e.allapot = "siker"
                    else:
                        e.allapot = "kudarc"
                        self._jegyez(f"{e.p.rovid}: nem sikerült ({k.lap} nem ütött)")
                    continue
                if k.csak_ha_siker and k.lap is not None and e.p.sema.azon in VARO_SEMAK \
                        and not self._nyero(k.lap):
                    break                        # a dobóhely még nem magas: az egység vár
                if k.csak_ha_siker and k.lap is not None and not self._nyero(k.lap) \
                        and self._kikergeto_nyert(e, k):
                    self._jegyez(f"{e.p.rovid}: a kikergető ütött — {k.lap} a következő kikergető")
                    return e, k
                if k.csak_ha_siker and k.lap is not None:
                    if not self._nyero(k.lap):
                        e.allapot = "kudarc"
                        self._jegyez(f"{e.p.rovid}: nem sikerült ({k.lap} nem nyerő)")
                        break
                    if e.allapot == "var":
                        self._siker(e)
                        e.allapot = "siker"
                return self._dobas_sorrend(e, k, kihagy) or (e, k)
        return None

    def _dobas_sorrend(self, e: Egyseg, k: Kor, kihagy: tuple = ()) -> tuple[Egyseg, Kor] | None:
        """DOBAS_SORREND (a szerkesztő, 2026-12-09, FS01 8. tábla, 6♠): a védőknek biztos
        adu ütésük van, és több vesztőcseréből dobunk. Az utolsó dobás köre lophatja a
        kint lévő adu birtokosa — az úgyis az övé, a dobás megvan (vesztőre vesztő); az
        előtte lévőket lopás nélkül kell elvinnünk. Ezért:
        1. előbb a közös mag: minden vesztőcsere azon körei, amelyekre a dobó kéz még
           színt ad (ezek minden esetben kellenek, és közben látjuk az elosztást);
        2. utána a dobási körök közül az jön, amelyikben az adu birtokosa még színt ad
           (legkisebb az esélye, hogy üres); amelyikben kifogyhatott, az marad utoljára.
        ♠AJ7652 ♥D5 ♦DB2 ♣K2 / ♠K83 ♥KT ♦ÁK64 ♣ÁD74, Északnál a ♠D: a 2-2 kör után a 3.
        káró; ha a káró 3-3, a 3. treff, ha 4-2 (a 4. káró Északnál), a 4. káró."""
        if not SZABALY["DOBAS_SORREND"] or self.adu is None or e.p.sema.azon != "VESZTOCSERE":
            return None
        j = self.j
        kint = j.kint(self.adu)
        if not kint:
            return None
        sajat = j.szin(j.felvevo, self.adu) + j.szin(j.asztal, self.adu)
        rang = "AKQJT98765432"
        if sajat and min(rang.index(l.ertek) for l in kint) > min(rang.index(l.ertek) for l in sajat):
            return None                       # a kint lévő adu nem biztos ütés a védőknek
        mieink = j.kezek[j.felvevo] | j.kezek[j.asztal]
        jeloltek = []
        for x in self.egysegek:
            if x in kihagy or not x.el or x.p.sema.azon != "VESZTOCSERE" or self._bedobasra_var(x):
                continue
            kor = k if x is e else x.kor()
            if kor is None or kor.fajta != "lehiv" or kor.lap is None or kor.lap not in mieink:
                continue
            dk = x.p.szerepek.get("DK")
            if dk not in (j.felvevo, j.asztal):
                continue
            jeloltek.append((x, kor, bool(j.szin(dk, kor.lap.szin))))
        if len(jeloltek) < 2:
            return None
        mag = [(x, kor) for x, kor, kovet in jeloltek if kovet]
        if mag:
            return None if any(x is e for x, _ in mag) else mag[0]
        vedok = (kovetkezo_ules(j.felvevo, 1), kovetkezo_ules(j.felvevo, 3))
        birtokos = [v for v in vedok if not self._mutatott_hiany(v, self.adu)] or list(vedok)

        def lop_esely(kor):
            sz = kor.lap.szin
            return max(self._ures_esely(v, sz) for v in birtokos)
        esely = {id(x): lop_esely(kor) for x, kor, _ in jeloltek}
        legjobb = min(jeloltek, key=lambda t: esely[id(t[0])])
        if esely[id(legjobb[0])] >= esely[id(e)] - 1e-9:
            return None
        self._jegyez(f"dobási sorrend: előbb {legjobb[0].p.rovid} (a kint lévő adu birtokosa "
                     f"ott még színt ad), a lopható dobás marad utoljára")
        return legjobb[0], legjobb[1]

    def _maradek_adukor(self, H: str, e: "Egyseg") -> Lap | None:
        """MARADEK_LOPAS (a szerkesztő, 2026-12-17, 4A01 #19): a rövid kéz utolsó köre
        előtt (a harmadik treff előtt) a hívó kéz nyerő adujával adukör — így a színben
        rövid védő már csak a természetes aduütésével lophat, nem egy kis aduval. Csak ha
        az adukör nem ad ki ütést (a mi adunk minden kint lévőnél nagyobb), és a lopó
        kéznek a hátralévő lopásaira elég adója marad."""
        if not SZABALY["MARADEK_LOPAS"] or not self.adu or not e.p.szerepek.get("maradek"):
            return None
        j = self.j
        L = e.p.szerepek.get("lopo")
        sz = e.p.szin
        if L is None or len(j.szin(L, sz)) != 1 or j.aktualis():
            return None
        kint = j.kint(self.adu)
        if not kint:
            return None
        sajat = sorted(j.szin(H, self.adu), key=lambda l: -l.rang)
        if not sajat or sajat[0].rang < max(l.rang for l in kint):
            return None
        kell = sum(1 for k in e.p.korok[e.i:] if k.fajta == "lop" and k.lopo == L)
        if len(j.szin(L, self.adu)) - 1 < kell:
            return None
        return sajat[0]

    def _elemzo_uto_kez(self, u: str, hivott: str, van: list, utes, nyl) -> str | None:
        """Ha a védő hívását mindkét kezünk biztosan üthetné, melyikben üssük: ahonnan a
        terv következő elemzős színkezelése (nem az aduban) nagyobb eséllyel indul — a
        kezelés esélye a hívás helyével és az ütő lap nélküli átmenetekkel. None: nincs
        különbség / nem dönthető el."""
        j = self.j
        P = j.partner(u)
        if P not in self._hatra(utes):
            return None
        kint = [x for x in j.kint(hivott) if x != nyl]
        def _biztos(kez):
            return sorted([l for l in j.szin(kez, hivott) if _ut(l, nyl, self.adu)
                           and all(l.rang > x.rang for x in kint)], key=lambda x: x.rang)
        bu, bp = _biztos(u), _biztos(P)
        if not bu or not bp:
            return None
        elotte = self._elotte_aktiv()
        for ei, e in enumerate(self.egysegek):
            if not e.el or (elotte and e.fazis != "E") or self._bedobasra_var(e):
                continue
            k = e.kor()
            if k is None:
                continue
            if k.fajta != "elemzo" or e.p.szin in (self.adu, hivott):
                return None                       # a terv következő köre nem színkezelés
            pol = self._politika(ei)
            if pol is None or not hasattr(pol, "esely_atmenettel"):
                return None
            ert = {}
            for kez, lap in ((u, bu[0]), (P, bp[0])):
                kezek = {j.felvevo: set(j.kezek[j.felvevo]), j.asztal: set(j.kezek[j.asztal])}
                kezek[kez].discard(lap)
                ax, ay = elemzo_atmenetek(kezek, j.felvevo, j.asztal,
                                          [l for s_ in "SHDC" for l in j.kint(s_)], self.adu, e.p.szin)
                if ax is None:
                    return None
                try:
                    ert[kez] = pol.esely_atmenettel(ax, ay, "X" if kez == j.felvevo else "Y")
                except Exception:                 # noqa: BLE001
                    return None
            if abs(ert[u] - ert[P]) < 0.02:
                return None
            jobb = u if ert[u] > ert[P] else P
            self._jegyez(f"a védő hívását {'itt' if jobb == u else 'a partnernél'} ütjük: a "
                         f"{e.p.rovid} innen {max(ert.values()):.0%} (a másik kézből {min(ert.values()):.0%})")
            return jobb
        return None

    def _kovetkezo_hivo(self) -> str | None:
        """Melyik kezünkből indul a terv következő köre (mellékhatás nélkül)."""
        j = self.j
        mieink = j.kezek[j.felvevo] | j.kezek[j.asztal]
        elotte = self._elotte_aktiv()
        for e in self.egysegek:
            if not e.el or (elotte and e.fazis != "E") or self._bedobasra_var(e):
                continue
            for k in e.p.korok[e.i:]:
                if k.lap is not None and k.lap not in mieink:
                    continue
                if k.fajta == "elemzo":
                    ei = self.egysegek.index(e)
                    pol = self.politikak.get(ei)
                    if pol is None and SZABALY["ELEMZO_HIVO"]:
                        # ELEMZO_HIVO (a szerkesztő, 2026-12-17, 4A01 #19): a még fel nem
                        # épített kezelés is megmondja, honnan indul — az aduindulást az
                        # asztalon ütjük, ha a treff az asztalról jön
                        pol = self._politika(ei)
                    akc = pol.dontes() if pol is not None else None
                    if akc is None:
                        return None
                    return j.felvevo if akc[0] == "X" else j.asztal
                if k.fajta == "kiad" and k.fedes and k.hivo and SZABALY["BEDOBAS_FEDES"]:
                    return k.hivo
                if k.fajta == "kiad":
                    for kez in (j.felvevo, j.asztal):
                        if any(not self._nyero(l) for l in j.szin(kez, k.szin)):
                            return None          # bármelyik kézből mehet
                    return k.hivo
                if k.fajta in ("impassz", "lop", "lopimpassz"):
                    return k.hivo
                if k.fajta == "parlap" and k.lap is not None:
                    return j_keze(j, k.lap)
                if k.fajta == "lehiv" and k.lap is not None:
                    if e.p.sema.azon in VARO_SEMAK and not self._nyero(k.lap):
                        break                    # a dobóhely vár: a következő egység dönt
                    return j_keze(j, k.lap)
                return None
        return None

    def _utott(self, lap: Lap) -> bool:
        """A lement `lap` vitte-e az ütését."""
        L = self.j.lapok
        for i, (_, l) in enumerate(L):
            if l == lap:
                kezd = i - i % 4
                if kezd + 4 > len(L):
                    return False
                return self.j.nyertes(L[kezd:kezd + 4])[1] == lap
        return False

    def _adu_nyero(self) -> Lap | None:
        if not self.adu:
            return None
        for u in self._mi_kezek():
            for l in reversed(self.j.szin(u, self.adu)):
                if self._nyero(l):
                    return l
        return None

    # -- hívás: a jelölt körök, és a lánc előrenézése --
    def _hivas(self, H: str) -> Lap:
        jel = self._jeloltek(H)
        kk = getattr(self, "kiutes_kenyszer", None)
        if kk and kk[0] == len(self.j.lapok) and self.adu:
            # KIUTES_DONTES (a szerkesztő, 2026-12-07): a lépéskérés szimulációja döntött —
            # KIUTES: az adu hívása (kiaduzás) előre; HALASZT: a nem-adu hívások előre
            adu = [v for v in jel if v.lap.szin == self.adu]
            mas = [v for v in jel if v.lap.szin != self.adu]
            if kk[1] == KIUTES and not adu and self._kint_adu():
                # (2026-12-11, a 114. tábla) a szakaszos tervben a kiaduzás előtti egységek
                # mellett nincs adukör-jelölt — a KIUTES ág eddig ugyanazt játszotta, mint a
                # HALASZT (a szimuláció „nincs különbség”-et mért); most az adukör jelöltjei
                adu = self._kiutes_jeloltek(H)
            if kk[1] == KIUTES and adu:
                jel = adu + mas
            elif kk[1] == HALASZT and mas:
                jel = mas + adu
            if jel:
                v = jel[0]
                self._alkalmaz(v)
                self._jegyez(f"{'kiaduzás most' if kk[1] == KIUTES else 'a kiaduzás vár'} "
                             f"(a szimuláció döntése)")
                return v.lap
        if self.kitekintes and len(jel) > 1:
            v = self._kitekint(jel)
        else:
            v = jel[0]
        self._alkalmaz(v)
        return v.lap

    def _alkalmaz(self, v: "Jelolt"):
        self.szandek.update(v.szandek)
        if v.folyo is not None:
            ei, k = v.folyo
            self.folyo = (self.egysegek[ei], k, len(self.j.lapok))
        self._jegyez(v.leiras)

    def _bedobas_frissites(self):
        """A borult bedobás már a jelöltek előtt kudarc: a kiaduzás és a tartalék
        egység ugyanebben a lépésben a helyzethez igazodik."""
        for e in self.egysegek:
            if e.allapot == "var" and self._bedobas_borult(e):
                e.allapot = "kudarc"
                self._jegyez(f"{e.p.rovid}: nem sikerült (a kiadás után a védőnek marad kijátszója)")

    def _jeloltek(self, H: str) -> list["Jelolt"]:
        self._bedobas_frissites()
        if self.szakaszos:
            return self._jeloltek_szakaszos(H)
        out: list[Jelolt] = []
        kihagy = self._varo_adu_egysegek()
        kk = self._kovetkezo_kor(kihagy=kihagy)
        if self._kint_adu() and self._adukor_mehet():
            adu = self._adukor_jeloltek(H, 0)
            # a nyerők begyűjtése előtt aduzni kell (különben ellopják): ilyenkor a felső
            # adu kiütése is az egység köre elé kerül
            begyujt = kk is None or kk[1].begyujtes or kk[1].csak_ha_siker
            if begyujt:
                for v in adu:
                    v.ar = min(v.ar, -0.5)
            self._dobas_a_kiutes_elott(adu, kk)
            self._veszto_a_kiutes_elott(adu)
            out += adu
        while kk is not None:
            e, k = kk
            ej = self._egyseg_jeloltek(H, e, k, 1)
            if ej:
                out += self._kulso_nyero_elobb(H, kk) + self._magas_adu_elobb(H, kk) + ej
                break
            if self._kereszt_atrendez(e, H):
                kk = self._kovetkezo_kor(kihagy=kihagy)
                continue
            e.allapot = "kudarc"
            self._jegyez(f"{e.p.rovid}: nem játszható (nincs átmenet)")
            kk = self._kovetkezo_kor(kihagy=kihagy)
        if kk is None:
            out += self._begyujtes_jeloltek(H, 1)
        out += self._varo_adu_jeloltek(H, kihagy)
        if not out:
            out.append(self._feladas(H))
        out.sort(key=lambda v: v.ar)
        egyedi, latott = [], set()
        for v in out:
            if v.lap not in latott:
                latott.add(v.lap)
                egyedi.append(v)
        return egyedi

    def _magas_adu_elobb(self, H: str, kk) -> list["Jelolt"]:
        """MAGAS_ADU_ELOBB (a szerkesztő, 2026-12-11, a 113. tábla): „a nyerők begyűjtése
        előtt aduzni kell (különben ellopják)” — minden tervben, szakaszosban is, és az
        aduszín élő elemzős kezelése mellett is: ha a terv következő köre egy mellékszín
        nyerőjének lehívása, és van magas adunk (a kint lévő aduk fölött), előbb az megy.
        Ésszerű keretek: a magas adu a hívást nem adja ki (nem kerülhetünk bukó ütés elé);
        a lopásokra foglalt adukat nem visszük el; az ADU_LEALLAS megállíthatja. Ha az
        aduszínt élő egység kezeli, az ő köre megy, ha az magas adu.
        A 113. táblán: a ♦ dobóhely ♦B-je (♣6 → ♣K) előtt a ♥B (kint a ♥10 7)."""
        j, adu = self.j, self.adu
        if not SZABALY["MAGAS_ADU_ELOBB"] or not adu or kk is None or not self._kint_adu():
            return []
        e, k = kk
        if e.p.szin == adu or k.szin == adu or not (k.fajta == "lehiv" or k.begyujtes or k.csak_ha_siker):
            return []
        if SZABALY["MAGAS_ADU_CSAK_NYERO"] and k.fajta == "lehiv" and k.lap is not None \
                and not (k.begyujtes or k.csak_ha_siker) and not self._nyero(k.lap):
            # (a szerkesztő, 2026-12-15, 4E01 #12) a vesztő hívása (kikergető: a ♥K az Á
            # ellen) nem nyerő lehívása: a szabály nem érvényes rá
            return []
        # a lopásos egységek maguk ütemezik az adukat (asztalfordítás, keresztlopás: BM A-6
        # #2, BM A-2 #1 — a magas adu ott a terv adott pontján jön)
        if any(e2.el and any(k2.fajta in ("lop", "lopimpassz") for k2 in e2.p.korok[e2.i:])
               for e2 in self.egysegek):
            return []
        for u in self._mi_kezek():
            n = len(j.szin(u, adu))
            if n - (1 if n else 0) < self._lopas_igeny(u):
                return []
        if self._adu_leallas():
            return []
        kint_max = max(l.rang for l in j.kint(adu))
        P = j.partner(H)

        def magas(v: "Jelolt") -> bool:
            # a hívott adu, vagy a partner rá tett adúja üt biztosan
            if v.lap.szin != adu:
                return False
            if v.lap.rang > kint_max:
                return True
            m = v.szandek.get(P)
            return bool(m) and m[0] == "lap" and m[1].szin == adu and m[1].rang > kint_max

        ki = []
        adu_egysegek = [e2 for e2 in self.egysegek if e2.el and e2.p.szin == adu and e2.kor() is not None]
        if adu_egysegek:
            e2 = adu_egysegek[0]
            kk2 = self._kovetkezo_kor(kihagy=tuple(x for x in self.egysegek if x is not e2))
            if kk2 is not None and kk2[0] is e2:
                ki = [v for v in self._egyseg_jeloltek(H, e2, kk2[1], -1.0) if magas(v)]
        else:
            ki = [v for v in self._adukor_jeloltek(H, -1.0) if magas(v)]
        for v in ki:
            v.ar = -1.0
            v.leiras = f"{v.leiras} — a magas adu a {e.p.rovid} lehívása előtt (különben ellophatják)"
        return ki

    def _kulso_nyero_elobb(self, H: str, kk) -> list["Jelolt"]:
        """KULSO_NYERO_IDOBEN (a szerkesztő, 2026-12-16, 4E01 #12): a keresztlopás
        lopásköre előtt a külső (nem adu, nem lopandó) színek biztos nyerőit lehívjuk,
        amint már nincs rájuk szükség — különben egy védő a lopáskörökre eldobja a színét,
        és ellopja a magas lapunkat. Szükség van rájuk:
        - átmenetnek: a hátralévő lopáskörök sorában ahányszor a hívás nem abban a kézben
          van, ahonnan a következő kör indul, annyi átmenet kell abba a kézbe (ha az egyik
          lopandó szín rövidebb, a felváltás megszakad);
        - kontrollnak: amíg a tervben kiadás (vesztő hívása) van hátra, a nyerők a
          védők színét tartják.
        Csak a hívó kéz szabad nyerője megy (a kéz nyerői mínusz az átmeneti igénye)."""
        if not SZABALY["KULSO_NYERO_IDOBEN"] or kk is None:
            return []
        e, k = kk
        if e.p.sema.azon not in KERESZT_SEMAK or k.fajta != "lop":
            return []
        for e2 in self.egysegek:
            if not e2.el:
                continue
            for k2 in e2.p.korok[e2.i:]:
                if k2.fajta == "kiad" or (k2.fajta == "lehiv" and k2.lap is not None
                                          and not k2.csak_ha_siker and not self._nyero(k2.lap)):
                    return []                              # kontroll: kiadás van hátra
        j = self.j
        lopott = {e.p.szin, e.p.szerepek.get("Y"), self.adu} | {k2.szin for k2 in e.p.korok if k2.fajta == "lop"}
        if e.p.sema.azon == "MAGAS_KERESZTLOPAS":
            # (a szerkesztő, 2026-12-17) a lopott színben a hívó kéz nyerőjére (♥K) a
            # partner — ha ott üres — valódi vesztőt dob: +1 ütés; ha egy védő ellopja,
            # vesztőre vesztő (nem veszteség). Amíg a partnernek van ilyen vesztője.
            P = j.partner(H)
            v = self._dobhato_veszto(P, self._foglalt())
            sajat_lop = {k2.szin for k2 in e.p.korok[e.i:] if k2.fajta == "lop" and k2.lopo == P}
            if v is not None and v.szin not in sajat_lop and not self._dobas_nyerore_kell(e, H, v):
                v = None
            if v is not None and v.szin not in sajat_lop:
                dn = [l for l in j.kezek[H] if l.szin != self.adu and self._nyero(l) and not j.szin(P, l.szin)]
                if dn:
                    l = min(dn, key=lambda x: (x.rang, x.szin))
                    return [Jelolt(l, -1.0, f"dobás nyerőre a {e.p.rovid} közben ({l}): a partner "
                                            f"vesztőt dob ({v})")]
        nyerok = [l for l in j.kezek[H] if l.szin not in lopott and self._nyero(l)]
        if not nyerok:
            return []
        igeny, L = 0, H
        for k2 in e.p.korok[e.i:]:
            if k2.fajta != "lop" or not k2.hivo:
                continue
            if L != k2.hivo and k2.hivo == H:
                igeny += 1
            L = k2.lopo or L
        if len(nyerok) <= igeny:
            return []
        l = min(nyerok, key=lambda x: (x.rang, x.szin))
        return [Jelolt(l, -1.0, f"külső nyerő a {e.p.rovid} előtt ({l}) — már nem kell sem "
                                f"átmenetnek, sem kontrollnak")]

    def _kiadas_keze(self) -> str | None:
        """BEDOBAS_SZAKASZOK: a váró (a kiaduzás utánra halasztott) fedéses kiadás kéze."""
        if not SZABALY["BEDOBAS_SZAKASZOK"]:
            return None
        for e in self.egysegek:
            if e.el:
                for k in e.p.korok[e.i:]:
                    if k.kiaduzas_utan and k.fedes and k.hivo:
                        return k.hivo
        return None

    def _kiutes_jeloltek(self, H: str) -> list["Jelolt"]:
        """KIUTES_DONTES, KIUTES ág: az adukör jelöltjei akkor is, ha a terv (szakaszos
        tervben a kiaduzás előtti egységek, vagy az aduszín élő elemzős kezelése) mellett
        nincs általános adukör. Ha az aduszínt élő egység kezeli, az ő köre."""
        adu = self.adu
        egys = [e2 for e2 in self.egysegek if e2.el and e2.p.szin == adu and e2.kor() is not None]
        if egys:
            e2 = egys[0]
            kk2 = self._kovetkezo_kor(kihagy=tuple(x for x in self.egysegek if x is not e2))
            if kk2 is not None and kk2[0] is e2:
                ki = [v for v in self._egyseg_jeloltek(H, e2, kk2[1], -1.0) if v.lap.szin == adu]
                if ki:
                    return ki
        return [v for v in self._adukor_jeloltek(H, -1.0) if v.lap.szin == adu]

    def _varo_adu_egysegek(self) -> tuple:
        """VESZTO_A_KIUTES_ELOTT (a 49. tábla): ha a kiütésnek várnia kell, az adu színében
        játszó egységek (pl. „♠ színkezelés”) is várnak — azok is kiaduzás."""
        if not SZABALY["LOPHATO_NYERO"] or not self._kiutes_varjon():
            return ()
        return tuple(e for e in self.egysegek
                     if e.el and e.p.szin == self.adu and e.p.sema.azon == "SZINKEZELES")

    def _varo_adu_jeloltek(self, H: str, kihagy: tuple) -> list["Jelolt"]:
        """A váró adu-egység köre hátul (ár 3): ha nincs más, akkor megy."""
        for e in kihagy:
            if not e.el:
                continue
            kk = self._kovetkezo_kor(kihagy=tuple(x for x in kihagy if x is not e))
            if kk is None or kk[0] is not e:
                continue
            ej = self._egyseg_jeloltek(H, e, kk[1], 1)
            for v in ej:
                v.ar = max(v.ar, 3.0)
            return ej
        return []

    def _jeloltek_szakaszos(self, H: str) -> list["Jelolt"]:
        """A szakaszos terv: előbb a kiaduzás előtti egységek (aduzás nélkül), aztán a
        kiaduzás (felső aduval vagy a felső adu kiütésével), aztán a többi egység és a
        begyűjtés."""
        out: list[Jelolt] = []
        kk = None
        kihagy = self._varo_adu_egysegek()
        if self._elotte_aktiv():
            kk = self._kovetkezo_kor("E", kihagy)
            while kk is not None:
                e, k = kk
                ej = self._egyseg_jeloltek(H, e, k, 1)
                if ej:
                    out += self._kulso_nyero_elobb(H, kk) + self._magas_adu_elobb(H, kk) + ej
                    break
                if self._kereszt_atrendez(e, H):
                    kk = self._kovetkezo_kor("E", kihagy)
                    continue
                e.allapot = "kudarc"
                self._jegyez(f"{e.p.rovid}: nem játszható (nincs átmenet)")
                kk = self._kovetkezo_kor("E", kihagy)
        if not out:
            if self._kint_adu() and self._adukor_mehet():
                adu = self._adukor_jeloltek(H, 0)
                for v in adu:
                    v.ar = -1.0
                self._dobas_a_kiutes_elott(adu, self._kovetkezo_kor())
                self._veszto_a_kiutes_elott(adu)
                out += adu
            kk = self._kovetkezo_kor(kihagy=kihagy)
            while kk is not None:
                e, k = kk
                ej = self._egyseg_jeloltek(H, e, k, 1)
                if ej:
                    out += self._kulso_nyero_elobb(H, kk) + self._magas_adu_elobb(H, kk) + ej
                    break
                if self._kereszt_atrendez(e, H):
                    kk = self._kovetkezo_kor(kihagy=kihagy)
                    continue
                if out and k.kiaduzas_utan and self._halasztott(k):
                    break                        # BEDOBAS_SZAKASZOK: előbb a kiaduzás, a kiadás vár
                e.allapot = "kudarc"
                self._jegyez(f"{e.p.rovid}: nem játszható (nincs átmenet)")
                kk = self._kovetkezo_kor(kihagy=kihagy)
            if kk is None:
                out += self._begyujtes_jeloltek(H, 1)
            out += self._varo_adu_jeloltek(H, kihagy)
        if not out:
            out.append(self._feladas(H))
        out.sort(key=lambda v: v.ar)
        egyedi, latott = [], set()
        for v in out:
            if v.lap not in latott:
                latott.add(v.lap)
                egyedi.append(v)
        return egyedi

    def _egyeb_vesztok(self) -> int:
        """A mellékszínek vesztői: ennyi ütést vihetnek el bennük a védők.
        KET_KEZ_VESZTO (a szerkesztő, 2026-12-11, a 115. tábla: „a terv a két kézre együtt
        értendő — ütésenként, amibe mindkét kéz ad”): színenként körről körre — a védők a
        legnagyobb kint lévő lapjukat hívják; a kört mi visszük, ha valamelyik kezünkben van
        nála nagyobb lap (vagy a színből üres adus kezünk lop), különben ők. A 115. tábla 41.
        lapján: Kelet ♠32, Nyugat ♠D9, kint ♠K B 10 — egy vesztő (a ♠K), nem kettő.
        Kikapcsolva a régi: a hosszú adus kéz lapjai a két kéz felső lapjai fölött."""
        j, adu = self.j, self.adu
        if SZABALY["KET_KEZ_VESZTO"]:
            F, A = self._mi_kezek()
            osszes = 0
            for sz in "SHDC":
                if sz == adu:
                    continue
                if SZABALY["VESZTO_LEGJOBB_VEDES"]:
                    osszes += max(self._ket_kez_szin(sz), self._vedo_legjobb(sz))
                    continue
                ovek = sorted((l.rang for l in j.kint(sz)), reverse=True)
                kez = {u: sorted(l.rang for l in j.szin(u, sz)) for u in (F, A)}
                lop = {u: len(j.szin(u, adu)) if adu else 0 for u in (F, A)}
                while ovek and (kez[F] or kez[A]):
                    t = ovek.pop(0)
                    fole = [(r, u) for u in (F, A) for r in kez[u] if r > t]
                    if fole:
                        r, u = min(fole)
                        kez[u].remove(r)
                        o = A if u == F else F
                        if kez[o]:
                            kez[o].pop(0)
                        continue
                    lopo = [u for u in (F, A) if not kez[u] and lop[u] > 0]
                    if lopo:
                        lop[lopo[0]] -= 1
                        for u in (F, A):
                            if kez[u]:
                                kez[u].pop(0)
                        continue
                    osszes += 1
                    for u in (F, A):
                        if kez[u]:
                            kez[u].pop(0)
            return osszes
        fo = max(self._mi_kezek(), key=lambda u: len(j.szin(u, adu)))
        P = j.partner(fo)
        egyeb = 0
        for sz in "SHDC":
            if sz == adu:
                continue
            km = max((l.rang for l in j.kint(sz)), default=0)
            felso = sum(1 for l in j.szin(fo, sz) + j.szin(P, sz) if l.rang > km)
            egyeb += max(0, len(j.szin(fo, sz)) - felso)
        return egyeb

    def _ket_kez_szin(self, sz: str) -> int:
        """KET_KEZ_VESZTO egy színre (a védők a legnagyobb kint lévő lapjukat hívják)."""
        j, adu = self.j, self.adu
        F, A = self._mi_kezek()
        osszes = 0
        ovek = sorted((l.rang for l in j.kint(sz)), reverse=True)
        kez = {u: sorted(l.rang for l in j.szin(u, sz)) for u in (F, A)}
        lop = {u: len(j.szin(u, adu)) if adu else 0 for u in (F, A)}
        while ovek and (kez[F] or kez[A]):
            t = ovek.pop(0)
            fole = [(r, u) for u in (F, A) for r in kez[u] if r > t]
            if fole:
                r, u = min(fole)
                kez[u].remove(r)
                o = A if u == F else F
                if kez[o]:
                    kez[o].pop(0)
                continue
            lopo = [u for u in (F, A) if not kez[u] and lop[u] > 0]
            if lopo:
                lop[lopo[0]] -= 1
                for u in (F, A):
                    if kez[u]:
                        kez[u].pop(0)
                continue
            osszes += 1
            for u in (F, A):
                if kez[u]:
                    kez[u].pop(0)
        return osszes

    def _vedo_legjobb(self, sz: str) -> int:
        """VESZTO_LEGJOBB_VEDES (a szerkesztő, 2026-12-20, 4E01 #2): ha a szín felső lapja
        nálunk van, a hosszvesztők úgy, ahogy a színt mi játsszuk: körönként a legnagyobb
        lapunkat tesszük (a másik kéz a legkisebbet), a védők a felső lapjukat csak akkor adják,
        ha ütnek vele (különben kicsit tesznek alá). ♥Á83 / ♥B9 a ♥D 10 7 6 5 ellen: az Á-ra
        kicsi jön, a második kört a ♥D viszi — 1 vesztő (a „legnagyobbat hívják” számolás 0-t
        adott: a ♥D-t az Á, a ♥10-et a B ütötte volna). Ha a felső lap kint van (a 115. tábla:
        ♥32 / ♥D9 a ♥K B 10 ellen), marad a két kezes számolás."""
        j, adu = self.j, self.adu
        F, A = self._mi_kezek()
        ovek = sorted((l.rang for l in j.kint(sz)), reverse=True)
        kez = {u: sorted((l.rang for l in j.szin(u, sz)), reverse=True) for u in (F, A)}
        mi = [r for u in (F, A) for r in kez[u]]
        if not ovek or not mi or max(mi) < ovek[0]:
            return 0
        lop = {u: len(j.szin(u, adu)) if adu else 0 for u in (F, A)}
        vesztes = 0
        while ovek and (kez[F] or kez[A]):
            u = max((x for x in (F, A) if kez[x]), key=lambda x: kez[x][0])
            o = A if u == F else F
            sajat = kez[u].pop(0)
            if kez[o]:
                kez[o].pop()                     # a másik kéz a legkisebbet
            elif lop[o] > 0 and sajat < ovek[0]:
                lop[o] -= 1                      # az üres adus kéz lop
                ovek.pop()
                continue
            if sajat > ovek[0]:
                ovek.pop()                       # a védők kicsit tesznek alá
            else:
                ovek.pop(0)                      # a felső lapjuk elviszi
                vesztes += 1
        return vesztes

    def _csak_magas_adu_kint(self) -> bool:
        """A kint lévő aduk mind nagyobbak a mieinknél (minden adukör csak kiadás)."""
        j, adu = self.j, self.adu
        kint = j.kint(adu) if adu else []
        mi = [l for u in self._mi_kezek() for l in j.szin(u, adu)] if adu else []
        return bool(kint and mi) and max(l.rang for l in mi) < min(l.rang for l in kint)

    def _rovid_esely(self, v: str, sz: str, n: int) -> float:
        """Annak esélye a lapszámolás szerint, hogy a `v` védőnél a `sz` színből `n`-nél
        kevesebb lap van (n=1: üres). A védők ismeretlen lapjai a kint lévők; a már
        kimutatott színhiány kötött (a színt a másik védő tartja). Hipergeometrikus."""
        from math import comb
        j = self.j
        vedok = [u for u in "NESW" if not j.mi(u)]
        w = next(u for u in vedok if u != v)
        hely = {u: 13 - sum(1 for uu, _ in j.lapok if uu == u) for u in vedok}
        kotott = {u: 0 for u in vedok}
        szabad_szin, szabad_mas = 0, 0
        for t in "SHDC":
            db = len(j.kint(t))
            if self._mutatott_hiany(v, t):
                if t == sz:
                    return 1.0
                kotott[w] += db
            elif self._mutatott_hiany(w, t):
                if t == sz:
                    return 0.0 if db >= n else 1.0
                kotott[v] += db
            elif t == sz:
                szabad_szin += db
            else:
                szabad_mas += db
        hv = hely[v] - kotott[v]                   # v szabad helyei
        ossz = szabad_szin + szabad_mas
        if hv < 0 or hv > ossz:
            return 0.0
        return sum(comb(szabad_szin, k) * comb(szabad_mas, hv - k)
                   for k in range(0, min(n, szabad_szin + 1)) if 0 <= hv - k <= szabad_mas) / comb(ossz, hv)

    def _lophat_esely(self, sz: str, n: int) -> float:
        """Annak esélye, hogy a magas adus védő a `sz` szín `n`-edik körét ellophatja (a
        legrosszabb védőre; adut csak az tarthat, aki nem mutatott aduhiányt)."""
        j, adu = self.j, self.adu
        return max((self._rovid_esely(v, sz, n) for v in "NESW"
                    if not j.mi(v) and not self._mutatott_hiany(v, adu)), default=0.0)

    def _elvaghato(self, H: str) -> bool:
        """A „rosszkor” lopás (a szerkesztő, 2026-12-04): a H kézben egy hosszú színben
        magas lapjaink vannak, amelyeket mind le szeretnénk hívni (több nyerő, mint a
        partner lapja a színben). El leszünk vágva, ha ebbe a kézbe
        - csak egyetlen külső átmenet van, és azt ellopják; vagy
        - csak a hosszú színben van átmenet (akár több is), és az utolsót lopják el.
        Ha a külső színekben legalább két átmenet van, nyugodtan lophatják a hosszú szín
        bármelyik lapját. Átmenet: H nyerője egy külső (nem adu) színben. A veszélyt a lapszámolás méri: elvágás akkor fenyeget, ha a magas adus védő
        legalább ELVAGAS_KUSZOB eséllyel ellophatja az átmenetet (a 41. táblán a ♣K-t
        csak 6-0-s treffel lophatná: ~0,2%). A magas lap ellopása önmagában nem baj: a
        vesztőre-vesztő dobás marad. Átmenet csak akkor kell, ha a partner hívásba
        kerülhet."""
        j, adu = self.j, self.adu
        P = j.partner(H)

        def nyerok(sz: str) -> int:
            km = max((l.rang for l in j.kint(sz)), default=0)
            return sum(1 for l in j.szin(H, sz) if l.rang > km)

        # A partner hívásba kerülhet-e? Ha nem — most nem ő hív, nincs nyerője, és a
        # védő bármit hív, H maga viszi (nyerővel, vagy üres és lop) —, H-ba nem kell
        # átmenet, és nincs mit elvágni (BM A-2 #4: Dél ♦K ♣KDB, Észak csak kőr és adu).
        def h_viszi(sz: str) -> bool:
            return nyerok(sz) > 0 or (not j.szin(H, sz) and bool(j.szin(H, adu)))
        p_nyer = any(l.rang > max((k.rang for k in j.kint(l.szin)), default=0)
                     for l in j.kezek[P] if l.szin != adu)
        if j.soron() != P and not p_nyer and all(h_viszi(sz) for sz in "SHDC"
                                                 if sz != adu and j.kint(sz)):
            return False

        for L in "SHDC":
            if L == adu or nyerok(L) <= len(j.szin(P, L)):
                continue
            # külső átmenet: H nyerője egy másik (nem adu) színben
            kulsok = [sz for sz in "SHDC" if sz not in (adu, L) and nyerok(sz)]
            kulso = sum(nyerok(sz) for sz in kulsok)
            if kulso >= 2:
                continue
            if kulso == 1:
                veszely = self._lophat_esely(kulsok[0], 1)
            else:                                     # csak a hosszú színben: az utolsó kör
                veszely = self._lophat_esely(L, nyerok(L))
            if veszely >= ELVAGAS_KUSZOB:
                return True
        return False

    def _adu_leallas(self) -> bool:
        """ADU_LEALLAS (a szerkesztő 2026-11-20, BM A-2 #4; pontosítva 2026-12-04): nem
        hívunk több adut, ha
        1. a kint lévő aduk mind nagyobbak a mieinknél — így is, úgy is ütnek, minden
           adukör csak kiadás, és két adunkba kerül;
        2. a kint hagyott aduval a védő nem tud „rosszkor” lopni, vagyis nem tudja
           elvágni a két kezet (_elvaghato). Ha ez fenyeget, a magas adut ki kell
           kergetni.
        A korábbi „belefér a kiadási keretbe” (a VESZTO_A_KIUTES_ELOTT szabályé lett) és
        „a terv nem vár dobást a hosszú adus kézből” feltétel kikerült.
        ♠A5432 / ♠876, kint KQJT9: az ász után megállunk."""
        if not self.adu or not SZABALY["ADU_LEALLAS"]:
            return False
        j, adu = self.j, self.adu
        if not self._csak_magas_adu_kint():
            return False
        if SZABALY["ADU_LEALLAS_KERET"] and len(j.kint(adu)) + self._egyeb_vesztok() > self._tartalek():
            return False                          # a régi 2. feltétel (összevetéshez)
        if any(self._elvaghato(H) for H in self._mi_kezek()):
            return False                          # rosszkor lopva elvághatja a két kezet
        if SZABALY["ADU_LEALLAS_FELTETEL"]:
            # ADU_LEALLAS_FELTETEL (a szerkesztő, 2026-12-11, a 115. tábla): nem hívunk
            # tovább adut, ha
            #   (a) az adun kívül minden ütésünk magas (a védők csak a magas adujukkal
            #       lophatják): a meglévő ütéseink és a mellékszínek felső lapjai (a két
            #       kéz együtt) kiadják a célt; vagy
            #   (b) a tervhez minden adunk kell a lopásokhoz (keresztlopáshoz) — felüllopni
            #       csak a magas adujukkal tudnak;
            # ÉS
            #   (c) nem fenyeget, hogy a kint lévő aduk külön-külön ütnek, és a védők a
            #       megengedettnél többet visznek (3 magas adu 2-1-ben: egy adukör kettőt
            #       egy ütésbe hoz) — a kint lévő aduk és a biztos kiadók beleférnek a keretbe;
            #   (d) nem fenyeget, hogy kirövidítenek: ha a lopásokhoz kell minden adunk (b),
            #       a hosszabb adus kezünkben több adu legyen, mint kint (ha minden ütésünk
            #       magas (a), a kirövidítés nem árt: a magas adujuk úgyis üt — az a (c)).
            # Különben az adukör megy (pl. a 115. tábla 41. lapján a ♥9: bedobás).
            mi = self._mi_kezek()
            sajat = sum(len(j.szin(u, adu)) for u in mi)
            from .tervfogas import biztos_utesek
            mellek = {u: [l for l in j.kezek[u] if l.szin != adu] for u in mi}
            kint_m = [l for sz in "SHDC" if sz != adu for l in j.kint(sz)]
            a = self.cel is not None and j.felvevo_utesek() + biztos_utesek(mellek, kint_m, None) >= self.cel
            b = sajat > 0 and sum(self._lopas_igeny(u) for u in mi) >= sajat
            if not (a or b):
                return False
            if len(j.kint(adu)) + self._biztos_kiadok() > self._tartalek():
                return False
            if not a and max(len(j.szin(u, adu)) for u in mi) <= len(j.kint(adu)):
                return False
        return True

    def _szinkezeles_vedohivasra(self, u: str, hivott: str, van: list, utes) -> tuple[Lap, str] | None:
        """SZINKEZELES_VEDOHIVASRA (a szerkesztő, 2026-12-11/12, a 115. és a 116. tábla): a
        színkezelés nem függ attól, ki hívott — ha a védő hív, a második kezünk lapját a
        színelemző dönti el (tervszinkezeles.Elemzo.vedo_hivas: a védő lapja megfigyelés, a mi
        lapjaink a látott lapokon választott döntések, a védők mindent látnak), a cél szerint:
        „k ütés legfeljebb m vesztéssel”. A cél: a terv élő színkezelésének célja, ha van; aztán
        sorban (k, 0), (k, korlátlan) a legtöbb ütéstől lefelé — az első, amelyben a lapok
        különböznek (2%-nál többel; az 5% alatti cél nem számít), dönt. Ha minden célban
        egyformák, az általános szabályok döntenek.
        A 115. táblán Észak ♠7-ére Kelet ♠Á32, Nyugat ♠D95: 2 ütés vesztés nélkül a ♠2-vel
        49%, az ♠Á-val 1% (a ♠D csak a ♠K Délnél ér ütést). A 116. táblán Dél kis pikkjére
        Nyugat ♠D95, Kelet ♠Á2: 2 ütés vesztés nélkül a ♠D-vel 49%, a ♠9-cel 23%, a ♠5-tel 1%
        (a kicsi után a ♠K mindig üt, a kimagasodó ♠D-re nincs vesztőnk).
        Feltételek: a színt a terv egy élő egysége kezeli (bármilyen sémával; a terven kívüli
        színben az általános szabályok döntenek), és a kiengedés nem kockáztatja a felvételt
        (különben „üt a nyerővel” — ha a védők az ütés után lehívhatnák a bukó ütést)."""
        if not SZABALY["SZINKEZELES_VEDOHIVASRA"] or len(utes) != 1 or len(van) < 2:
            return None
        j = self.j
        if j.mi(utes[0][0]):
            return None
        # csak a terv színeiben (a terv élő egysége kezeli a színt — bármilyen sémával); a
        # terven kívüli színben az általános szabályok (pl. „üt a nyerővel: a terv innen
        # folytatódik” — MB 4♠, BM A-2 #5)
        if not any(e.el and e.p.szin == hivott for e in self.egysegek):
            return None
        if SZABALY["KOMBINALT_FOGLALAS"]:
            # KOMBINALT_FOGLALAS (a szerkesztő, 2026-12-16, 4P01 #1): kombinált terv — amíg az
            # egyik lehetőséget próbáljuk, a másik lefoglalt lapjaihoz nem nyúlunk. Ha a
            # színt a terv lopásra tartja (♣ÁB5 a ♣4 ellen: ♣Á-ütés, két kis treff
            # ellopásra, a színben 0 kiadó), a védő hívására nem impasszolunk és nem
            # engedünk ki: üt a nyerő
            lopo = next((e for e in self.egysegek if e.el and any(
                k.fajta == "lop" and (k.szin or e.p.szin) == hivott for k in e.p.korok[e.i:])), None)
            nyero = [l for l in van if self._nyero(l)]
            if lopo is not None and nyero:
                l = min(nyero, key=lambda x: x.rang)
                return l, (f"üt a nyerővel ({l}): a {lopo.p.rovid} lapjai foglaltak — ebből a "
                           f"színből a tervben nincs kiadó")
        from . import tervszinkezeles as ts
        F, A = j.felvevo, j.asztal
        vedo = {"V1": kovetkezo_ules(F, 1), "V2": kovetkezo_ules(F, 3)}
        hivo = self._szerep(utes[0][0])
        X = frozenset(l.rang for l in j.szin(F, hivott))
        Y = frozenset(l.rang for l in j.szin(A, hivott))
        lead = utes[0][1].rang
        kint = frozenset(l.rang for l in j.kint(hivott)) | {lead}
        if len(kint) > 10:
            return None
        ures = {}
        for v in ("V1", "V2"):
            n = 13 - sum(1 for uu, _ in j.lapok if uu == vedo[v]) + (1 if v == hivo else 0)
            ures[v] = 0 if (v != hivo and self._mutatott_hiany(vedo[v], hivott)) else n
        adu = self.adu
        lx = len(j.szin(F, adu)) if adu and hivott != adu and not X else 0
        ly = len(j.szin(A, adu)) if adu and hivott != adu and not Y else 0
        celok = []
        for ei, e in enumerate(self.egysegek):
            if e.el and e.p.szin == hivott and e.p.sema.fajta == "elemzo":
                pol = self._politika(ei, osztas=False)
                if pol is not None and pol.k > 0:
                    celok.append((pol.k, pol.keret))
                break
        kmax = max(len(X), len(Y))
        for k in range(kmax, 0, -1):
            celok += [(k, 0), (k, 99)]
        # VEDOHIVAS_ATMENET (a szerkesztő, 2026-12-12, a 3. tábla): a színkezelés a
        # közlekedéssel együtt — Észak ♣ÁD6, Dél ♣K1097, Délnek a ♣K-n kívül nincs
        # átmenete: a ♣6 után a ♣K üt, a ♣ÁD az asztal ♣10-esét elzárja („nem lehet
        # leközlekedni”), a 4 ütés ♣-ból nem vihető haza
        ax, ay = self._atm_nyers(hivott) if SZABALY["VEDOHIVAS_ATMENET"] else (None, None)
        ertekek = _vedohivas_ertekek(X, Y, kint, ures["V1"], ures["V2"], lx, ly, hivott == adu,
                                     hivo, lead, tuple(celok), ax, ay)
        if not ertekek:
            return None
        jelolt = {c: next((l for l in van if l.rang == c), None) for c in ertekek[0][1]}
        jelolt = {c: l for c, l in jelolt.items() if l is not None}
        maradt = set(jelolt)
        dont = None
        for (k, m), p in ertekek:
            # a szinte elérhetetlen cél (5% alatt) nem dönt, és a 2%-on belüli lapok egyformák
            legj = max(p[c] for c in maradt)
            if legj < 0.05:
                continue
            jok = {c for c in maradt if p[c] >= legj - 0.02}
            if jok != maradt:
                maradt, dont = jok, ((k, m), p)
            if len(maradt) == 1:
                break
        if dont is None or len(maradt) != 1:
            return None
        c = next(iter(maradt))
        lap = jelolt[c]
        # „üt a nyerővel”, ha a kiengedés bukáshoz vezethet: ha a védők elviszik ezt az
        # ütést, a lehívható biztos ütéseik (biztos kiadók, a kiadandó aduk) már nem
        # férnek a keretbe
        nyero = [l for l in van if self._nyero(l)]
        if nyero and lap not in nyero and self.cel is not None:
            if 1 + self._biztos_kiadok() + self._kiadando_aduk() > self._tartalek():
                return None
        (k, m), p = dont
        mjel = "vesztés nélkül" if not ts.keret_ossz(m) else ("" if ts.keret_ossz(m) >= 99 else
                                                              f"legfeljebb {ts.keret_ossz(m)} vesztéssel")
        tobbi = ", ".join(f"{jelolt[x]}: {p[x]:.0%}" for x in jelolt if x != c)
        return lap, (f"a színkezelés szerint (a védő hívására): {lap} — {k} ütés {mjel}".rstrip()
                     + f": {p[c]:.0%} ({tobbi}); a kiengedés belefér a keretbe")

    def _mutatott_hiany(self, u: str, sz: str) -> bool:
        """A védő `u` már nem adott színt `sz`-re (a lejátszott lapok szerint)."""
        L = self.j.lapok
        for kezd in range(0, len(L), 4):
            ut = L[kezd:kezd + 4]
            hivott = ut[0][1].szin
            if hivott == sz and any(uu == u and l.szin != sz for uu, l in ut[1:]):
                return True
        return False

    def _dobas_a_kiutes_elott(self, adu: list, kk) -> None:
        """DOBAS_A_KIUTES_ELOTT (a 41. tábla, 2026-12-03): a kint lévő felső adu kiütése
        kiadja a hívást, és a védő a nyerőjét (♠K) lehívhatja. Ha a terv következő köre egy
        magas lap lehívása, amelyre a másik kezünk vesztőt dob (dobóhely, vesztőcsere), és
        a színt adus védő még nem lophatja (nem mutatott színhiányt), a dobás jön előbb:
        a kiütés a köre után következik."""
        if not SZABALY["DOBAS_A_KIUTES_ELOTT"] or kk is None or not adu:
            return
        e, k = kk
        if k.fajta != "lehiv" or k.lap is None or not self._nyero(k.lap):
            return
        j = self.j
        X = j_keze(j, k.lap)
        if X not in (j.felvevo, j.asztal):
            return
        P = j.partner(X)
        if j.szin(P, k.szin):
            return                                   # a másik kéz követ: nincs dobás
        if not any(l.szin not in (self.adu, k.szin) and not self._nyero(l) for l in j.kezek[P]):
            return                                   # nincs vesztő, amit dobhatna
        for v in "NESW":
            if v not in (j.felvevo, j.asztal) and self._mutatott_hiany(v, k.szin):
                return                               # ellophatja (a kint lévő aduval)
        for v in adu:
            if v.leiras.startswith("adukör: a felső adu kiütése"):
                v.ar = max(v.ar, 3.0)               # az egység köre (átmenettel is) előbb

    def _veszto_a_kiutes_elott(self, adu: list) -> None:
        """VESZTO_A_KIUTES_ELOTT (a szerkesztő, 2026-12-04, a 41. tábla): ha már csak
        magas adu van kint, de a kiadása a többi vesztővel együtt nem fér bele a kiadási
        keretbe, nem folytatjuk az aduzást, amíg meg nem szabadultunk a többi vesztőtől
        (a nem-adu vesztőktől, amelyektől elvileg meg lehet szabadulni). A kiütés a terv
        többi köre után jön; ha nincs más, akkor megy.
        Prioritás (2026-12-05, a 46. tábla): ha a magas aduk + a BIZTOSAN kiadó ütések
        (_biztos_kiadok) száma már nagyobb a keretnél, a vesztőktől meg kell próbálni
        megszabadulni akkor is, ha a védő rosszkor lopva elvághatja a két kezet — hibátlan
        védők a magas aduval ütésbe kerülve úgyis lehívnák a buktató ütéseket. Az elvágás
        elleni védekezés (a magas adu kikergetése) csak akkor jön, ha a magas aduk + a
        biztos kiadók beleférnek, de az összes vesztővel együtt már nem."""
        if not adu or not self._kiutes_varjon():
            return
        for v in adu:
            if v.leiras.startswith("adukör: a felső adu kiütése"):
                v.ar = max(v.ar, 3.0)

    def _kiutes_varjon(self) -> bool:
        """A VESZTO_A_KIUTES_ELOTT feltétele: a kiaduzás várjon, előbb a vesztők."""
        if not SZABALY["VESZTO_A_KIUTES_ELOTT"] or not self.adu:
            return False
        # (2026-12-06, a 49. tábla) nem csak ha minden kint lévő adu magasabb: elég, ha van
        # köztük a mieinknél magasabb (a kiaduzás kiadja a hívást); a kint maradó alacsonyabb
        # adu is veszélyes (felüllop, vagy a magas adunkkal elé-lopás kimagasítja)
        magas = self._kiadando_aduk() if SZABALY["LOPHATO_NYERO"] else \
            (len(self.j.kint(self.adu)) if self._csak_magas_adu_kint() else 0)
        if magas == 0:
            return False
        lophato = self._lophato_nyerok() if SZABALY["LOPHATO_NYERO"] else 0
        if lophato == 0 and not self._csak_magas_adu_kint() and not (
                SZABALY["VESZTO_LEGJOBB_VEDES"] and self._dobo_egyseg_el()):
            # ha alacsonyabb adu is kint van, csak az ellopható nyerő ok a várakozásra
            # (enélkül a hiányzó felső aduk mellett is a kiaduzás jön előbb) — vagy egy élő
            # dobó egység (4E01 #2: a ♣Á-ra az asztal a kőr vesztőt dobja, előbb az)
            return False
        egyeb = self._egyeb_vesztok() + lophato
        if egyeb == 0 or magas + egyeb <= self._tartalek():
            return False
        if (not SZABALY["MAGAS_ADU_PRIORITAS"] or magas + self._biztos_kiadok() <= self._tartalek()) and \
                any(self._elvaghato(H) for H in self._mi_kezek()):
            return False           # rosszkor lopva elvághatja a két kezet: a magas adut kikergetjük
        return True

    def _dobo_egyseg_el(self) -> bool:
        """Van-e élő, még be nem fejezett vesztőcsere (dobás) egység a tervben."""
        return any(e.el and e.p.szerepek.get("CELSZIN") and e.i < len(e.p.korok) for e in self.egysegek)

    def _biztos_kiadok(self) -> int:
        """A BIZTOSAN kiadó ütések (a szerkesztő, 2026-12-05): vesztők, amelyekkel szemben
        nincs kontrollunk — a védők a színben a legfelső lapunk fölötti lapjaikat
        lehívhatják, amíg mindkét kezünk követ (az a kéz, amelyik kifogy és van adója,
        lop). Színenként: a legfelső lapunk fölötti kint lévő lapok száma, legfeljebb az
        adus kezeink legrövidebb hossza a színben."""
        j, adu = self.j, self.adu
        osszes = 0
        for sz in "SHDC":
            if sz == adu or not j.kint(sz):
                continue
            mi = [l.rang for u in self._mi_kezek() for l in j.szin(u, sz)]
            felso = max(mi, default=0)
            felett = sum(1 for l in j.kint(sz) if l.rang > felso)
            hatar = min((len(j.szin(u, sz)) for u in self._mi_kezek()
                         if adu and j.szin(u, adu)), default=13)
            osszes += min(felett, hatar)
        if SZABALY["LOPHATO_NYERO"]:
            osszes += self._lophato_nyerok()
        return osszes

    def _kiadando_aduk(self) -> int:
        """A kint lévő aduk közül a legnagyobb adunknál magasabbak száma: ennyiszer adja ki
        a kiaduzás a hívást (0: a kiaduzás nem ad ki ütést)."""
        j, adu = self.j, self.adu
        mi = [l.rang for u in self._mi_kezek() for l in j.szin(u, adu)] if adu else []
        if not mi:
            return 0
        return sum(1 for l in j.kint(adu) if l.rang > max(mi))

    def _lophato_nyerok(self) -> int:
        """LOPHATO_NYERO (a szerkesztő, 2026-12-06, a 49. tábla): a nem-adu nyerőnk (a
        kint lévők fölötti lap) vesztő, amíg van kint adu, egy adut tartható védő a színből
        kimutatott vagy nagy valószínűséggel üres (MAGAS_LOPAS (b)), és nem tudjuk
        felüllopni (nincs olyan, a színből üres kezünk, amelynek az adui között van a kint
        lévő aduk legnagyobbjánál magasabb)."""
        return len(self._lophato_lapok())

    def _lophato_lapok(self) -> set:
        """LOPHATO_NYERO: az ellopható nyerőink (lásd _lophato_nyerok)."""
        j, adu = self.j, self.adu
        out: set = set()
        if not SZABALY["LOPHATO_NYERO"] or not adu or not j.kint(adu):
            return out
        kint_max = max(l.rang for l in j.kint(adu))
        vedok = [x for x in "NESW" if not j.mi(x) and not self._mutatott_hiany(x, adu)]
        for sz in "SHDC":
            if sz == adu:
                continue
            km = max((l.rang for l in j.kint(sz)), default=0)
            nyerok = [l for u in self._mi_kezek() for l in j.szin(u, sz) if l.rang > km]
            if not nyerok:
                continue
            if not any(self._ures_esely(x, sz) >= FELULLOPAS_KUSZOB for x in vedok):
                continue
            if any(not j.szin(u, sz) and any(l.rang > kint_max for l in j.szin(u, adu))
                   for u in self._mi_kezek()):
                continue                       # felül tudunk lopni
            out |= set(nyerok)
        return out

    def _adukor_jeloltek(self, H: str, ar: float) -> list["Jelolt"]:
        j, adu = self.j, self.adu
        P = j.partner(H)
        ki = []
        if self._adu_leallas():
            return ki
        sajat, par = j.szin(H, adu), j.szin(P, adu)
        if sajat and self._nyero(sajat[-1]):
            ki.append(Jelolt(sajat[-1], ar, f"adukör ({sajat[-1]})"))
        if sajat and par and self._nyero(par[-1]) and sajat[0].rang < par[-1].rang:
            ki.append(Jelolt(sajat[0], ar + 0.1, f"adukör a másik kézbe ({par[-1]})", {P: ("lap", par[-1])}))
        cel = self._kiadas_keze() if len(ki) == 2 else None
        if cel == P:
            # BEDOBAS_SZAKASZOK: a kiaduzás abban a kézben fejeződik be, ahonnan a kiadás indul
            ki = [ki[1]]
            ki[0].ar = ar
        if not ki and any(e.el and e.p.sema.azon in ("BEDOBAS", "BEDOBAS_IMPASSZ") and e.p.szin == adu
                          for e in self.egysegek):
            # a kint lévő felső adu a bedobásé (BM A-6 #3): a kiaduzás itt megáll, a kiadás
            # az elimináció után jön
            return ki
        if not ki and sajat and not any(self._nyero(l) for l in sajat + par):
            # nincs felső adunk: a kint lévő felső adu kiütése (egy ütés kiadás)
            if par and par[-1].rang > sajat[-1].rang:
                ki.append(Jelolt(sajat[0], ar + 1.2, f"adukör: a felső adu kiütése ({par[-1]} a másik kézből)",
                                 {P: ("lap", par[-1])}))
            else:
                ki.append(Jelolt(sajat[-1], ar + 1.2, f"adukör: a felső adu kiütése ({sajat[-1]})"))
        return ki

    def _egyseg_jeloltek(self, H: str, e: Egyseg, k: Kor, ar: float) -> list["Jelolt"]:
        j = self.j
        P = j.partner(H)
        ei = self.egysegek.index(e)
        fogl = self._foglalt()
        cim = f"{e.p.rovid}: {k.fajta}" + (f" {k.lap}" if k.lap else "")
        if k.fajta == "lehiv":
            X = j_keze(j, k.lap)
            if X == H:
                return [Jelolt(k.lap, ar, cim, folyo=(ei, k))]
            ki = []
            kicsi = self._kicsi(H, k.szin, fogl)
            # a hívó kéz kis lapja nem lehet az egység saját kulcslapja (pl. a villa lapja)
            if kicsi is not None and kicsi.rang < k.lap.rang \
                    and kicsi not in (e.p.hasznal | e.p.elfogyaszt):
                ki.append(Jelolt(kicsi, ar, cim, {P: ("lap", k.lap)}, (ei, k)))
            elif SZABALY["DEBLOKK_ALA"]:
                # DEBLOKK_ALA (a 69. tábla): a hívó kéz az egység egy nagyobb lehívandó
                # lapját hívja, a partner a sajátját alá teszi (♠ÁDB / ♠K8: az ♠Á-ra a ♠K) —
                # nem kell átmenet a rövid kézbe (a ♣K kontroll marad)
                lehiv = [kk.lap for kk in e.p.korok if kk.fajta == "lehiv" and kk.lap is not None]
                nagy = [l for l in j.szin(H, k.szin) if l in lehiv and l.rang > k.lap.rang]
                if nagy:
                    l = min(nagy, key=lambda x: x.rang)
                    ki.append(Jelolt(l, ar, f"{cim} — deblokk: {l} alá", {P: ("lap", k.lap)}, (ei, k)))
            return ki + self._atmenet_jeloltek(H, X, e, ar + 0.5)
        if k.fajta == "lopimpassz":
            # LOPIMPASSZ: H a sorozat lapját hívja; a lopó kéz (üres a színben) fedésre lop,
            # különben vesztőt dob. Amíg a lopó kézben van a színből, a kör vár (a dobások
            # előbb mennek): addig a hívás a többi körre marad
            if j.szin(k.lopo, k.szin):
                return []
            if k.hivo != H:
                return self._atmenet_jeloltek(H, k.hivo, e, ar + 0.5)
            if k.lap is None or k.lap not in j.kezek[H]:
                return []
            return [Jelolt(k.lap, ar, f"{e.p.rovid}: lopimpassz {k.lap}", {k.lopo: ("lopimpassz", k.lap)},
                           (ei, k))]
        if k.fajta == "impassz":
            if k.hivo != H:
                return self._atmenet_jeloltek(H, k.hivo, e, ar + 0.5)
            sajat = j.szin(H, k.szin)
            if not sajat:
                return []
            if e.p.sema.azon == "IMPASSZ_RAHIVAS" and k.lap in j.kezek[H]:
                # ráhívás: a villa alsó lapját hívjuk; a partner csak fedésre üt fölé
                return [Jelolt(k.lap, ar, cim, {P: ("rahivas", k.lap)}, (ei, k))]
            return [Jelolt(sajat[0], ar, cim, {P: ("impassz", k.lap)}, (ei, k))]
        if k.fajta == "elemzo":
            ma = self._maradek_adukor(H, e)
            if ma is not None:
                return [Jelolt(ma, ar, f"{e.p.rovid}: adukör a harmadik kör előtt ({ma}) — a rövid "
                                       "védő ne lophasson kis aduval, az asztal adója marad")]
            if k.hivo != H:
                return self._atmenet_jeloltek(H, k.hivo, e, ar + 0.5)
            pol = self._politika(ei)
            akc = pol.dontes() if pol is not None else None
            if akc is None:
                return []
            return [Jelolt(k.lap, ar, f"{e.p.rovid}: hívás {k.lap}", {P: ("elemzo", ei, akc)}, (ei, k))]
        if k.fajta == "kiad" and k.fedes and k.hivo and SZABALY["BEDOBAS_FEDES"]:
            # BEDOBAS_FEDES: a villa partneréből a legkisebb lap, a villa fedi a második kezet
            if k.hivo != H:
                ki = self._atmenet_jeloltek(H, k.hivo, e, ar + 0.5)
                sa, pa = (j.szin(H, self.adu), j.szin(k.hivo, self.adu)) if self.adu else ([], [])
                if not ki and sa and pa and self._nyero(pa[-1]) and sa[0].rang < pa[-1].rang:
                    # a villa partneréhez aduval megyünk át, ha kell a nyerőt átütve (♥D → ♥K)
                    ki = [Jelolt(sa[0], ar + 0.5, f"{e.p.rovid}: átmenet aduval a kiadáshoz ({pa[-1]})",
                                 {k.hivo: ("lap", pa[-1])})]
                return ki
            sajat = j.szin(H, k.szin)
            if not sajat:
                return []
            l = min(sajat, key=lambda x: x.rang)
            return [Jelolt(l, ar, f"{e.p.rovid}: kiadás a villa felé ({l}), fedéssel", {P: ("fedes",)},
                           folyo=(ei, k))]
        if k.fajta == "kiad":
            # a kiengedés bármelyik kezünkből indulhat, amelyikben van szabad kis lap a
            # színből (a partner a legkisebbjét adja) — így nem kell átmenet (BridgeMasters #1)
            sajat = j.szin(H, k.szin)
            szabad = [l for l in sajat if l not in fogl and not self._nyero(l)]
            P = j.partner(H)
            if not szabad and any(not self._nyero(l) for l in j.szin(P, k.szin)):
                # a kiengedés körében a partner is kicsit tesz: a foglalt kis lap is
                # vezethet (a kísérőnek szánt lap helyett a partner kis lapja megy rá)
                szabad = [l for l in sajat if not self._nyero(l)]
            if szabad:
                return [Jelolt(szabad[0], ar, f"{e.p.rovid}: kiengedés ({szabad[0]})", folyo=(ei, k))]
            cel_kez = k.hivo
            if cel_kez is None:
                # bármelyik kezünkből mehet: abba, amelyikben van nem nyerő lap
                cel_kez = P if any(not self._nyero(l) for l in j.szin(P, k.szin)) else H
            if cel_kez != H:
                return self._atmenet_jeloltek(H, cel_kez, e, ar + 0.5)
            if not sajat:
                return []
            szabad = [l for l in sajat if l not in fogl] or sajat
            return [Jelolt(szabad[0], ar, f"{e.p.rovid}: kiengedés ({szabad[0]})", folyo=(ei, k))]
        if k.fajta == "parlap":
            # VETKOZTETO_BESZORITAS: a hívó kéz lapjára a partner a megadott lapot teszi (átütés vagy kicsi)
            X = j_keze(j, k.lap)
            if X != H or k.fole is None or k.fole not in j.kezek[P]:
                return []
            return [Jelolt(k.lap, ar, cim, {P: ("lap", k.fole)}, (ei, k))]
        if k.fajta == "lop":
            if k.hivo != H:
                return self._atmenet_jeloltek(H, k.hivo, e, ar + 0.5)
            sajat = [l for l in j.szin(H, k.szin) if l not in (e.p.hasznal | e.p.elfogyaszt)] \
                or j.szin(H, k.szin)
            if sajat and j.szin(P, k.szin) and e.p.szerepek.get("maradek") and j.szin(P, self.adu):
                # MARADEK_LOPAS: a rövid kéz még nem üres — egy kör a hosszú kéz
                # legnagyobb lapjával (ha nyerő, ütés; ha nem, kiadás), a rövid kéz követ
                l = max(j.szin(H, k.szin), key=lambda x: x.rang)
                return [Jelolt(l, ar, f"{e.p.rovid}: a rövid kéz kiürítése ({l})")]
            if not sajat or j.szin(P, k.szin) or not j.szin(P, self.adu):
                return []
            adukor = self._lopas_elotti_adukor(H, P, e, k.szin)
            if adukor is not None:
                return [Jelolt(adukor, ar, f"{e.p.rovid}: adukör a lopás előtt ({adukor})")]
            return [Jelolt(sajat[0], ar, cim, {P: ("lop",)}, (ei, k))]
        return []

    def _lopas_elotti_adukor(self, H: str, L: str, e: Egyseg, sz: str | None = None) -> Lap | None:
        """LOPAS_ELOTT_ADU (BM A-13, a szerkesztő: „két aduzás után az asztal lopja”): a
        rövid kezes lopás előtt annyi adukört hívunk a hívó kéz felső aduival, amennyi
        után a lopó kéznek a hátralévő lopásaihoz elég adója marad — így a védők közül,
        akinek kevés adója volt, már nem tud felülopni. Csak ha a hívó kéz adója minden
        kint lévő adunál nagyobb (az adukör nem ad ki ütést)."""
        if not SZABALY["LOPAS_ELOTT_ADU"] or not self.adu:
            return None
        if e.p.sema.azon not in ("VESZTORE_VESZTO", "SZOKTETES_ELOKESZITVE"):
            # egyelőre csak a vesztőre vesztő lopásánál: általánosan (minden rövid kezes
            # lopás előtt) a 40 partin rontott (4N01 #2: 93% → 63%, 4P01 #1, 4D01 #1)
            return None
        j = self.j
        # a kint lévő aduk: amit nem mi tartunk, és még nem ment le (nem a védők kezéből)
        lement = {l for _, l in j.lapok}
        kint = [Lap(self.adu, r) for r in "AKQJT98765432"
                if Lap(self.adu, r) not in lement and Lap(self.adu, r) not in j.kezek[H]
                and Lap(self.adu, r) not in j.kezek[L]]
        if not kint:
            return None
        kell = sum(1 for k in e.p.korok[e.i:] if k.fajta == "lop" and k.lopo == L)
        if len(j.szin(L, self.adu)) <= kell:
            return None
        legf = max(l.rang for l in kint)
        if e.p.sema.azon == "SZOKTETES_ELOKESZITVE" and not SZABALY_ELOK_ADUKOR:
            return None                           # a kotta teszi a felső adukat a lopások közé
        if e.p.sema.azon == "SZOKTETES_ELOKESZITVE":
            # (a szerkesztő, 2026-12-16, 4E01 #3) „aduzás közben kőrt lopni”: az adu is
            # átmenet — csak akkor hívunk adut a lopás előtt, ha a lopó kéz után ülő védő
            # felülophat (üres lehet a színben), és a felső adu a lopó kézben van: a hívó
            # kéz kis adujával megyünk át hozzá (a ♥3 a ♥Á-hoz, a ♥D lehull); a lopásokhoz
            # marad elég adu. (A hívó kéz felső aduja átmenetnek kell, nem hívjuk le.)
            utana = kovetkezo_ules(L, 1)
            if sz and j.szin(H, self.adu) and any(l.rang > legf for l in j.szin(L, self.adu)) \
                    and len(j.szin(L, self.adu)) - 1 >= kell and not any(l.rang > legf for l in j.szin(H, self.adu)) \
                    and self._ures_esely(utana, sz) >= ELOK_FELULLOPAS_KUSZOB:
                return min(j.szin(H, self.adu), key=lambda l: l.rang)
            return None
        felso = sorted((l for l in j.szin(H, self.adu) if l.rang > legf), key=lambda l: l.rang)
        return felso[0] if felso else None

    def _kicsi(self, H: str, sz: str, fogl: set[Lap]) -> Lap | None:
        lapok = self.j.szin(H, sz)
        if not lapok:
            return None
        szabad = [l for l in lapok if l not in fogl]
        return (szabad or lapok)[0]

    def _atmenet_jeloltek(self, H: str, R: str, kero: Egyseg | None, ar0: float) -> list["Jelolt"]:
        """Átmenetek H-ból R-be: a körök, amelyek R-ben érnek véget, áruk szerint."""
        j, adu = self.j, self.adu
        fogl = self._foglalt()
        kint_adu = self._kint_adu()
        kesobbi = {}                             # egy másik egység lehívó köre: a közös lap
        for e in self._aktiv():
            if e is kero:
                continue
            k = e.kor()
            if k is not None and k.fajta == "lehiv" and k.lap is not None and j_keze(j, k.lap) == R:
                kesobbi[k.lap] = e
        ki = []
        adu_atmenet = None
        for sz in "SHDC":
            hl = j.szin(H, sz)
            if not hl:
                continue
            hivo_ar = 0 if any(l not in fogl for l in hl) else 3
            rl = j.szin(R, sz)
            nyerok = [l for l in rl if self._nyero(l)]
            par = None
            if sz == adu and nyerok:
                pr = self._adu_parok()
                if pr is not None and pr[0] == H and pr[1] == R:
                    # ADU_ATMENET: a lopáshoz az aduátmenet megy (a külső átmenetek előtt),
                    # a legkisebb most nyerő partnerlappal, és a hozzá rendelt lappal hívunk
                    par = next(((p, h) for p, h in pr[2] if p in nyerok), None)
            if par is not None:
                w, h = par
                ki.append(Jelolt(h, ar0 + 0.05, f"átmenet {w} (aduátmenet, a pár: {h})", {R: ("lap", w)}))
                adu_atmenet = (h, w)
            elif nyerok and any(l.rang < nyerok[0].rang for l in hl):
                w = nyerok[0]
                if SZABALY["KOZOS_LAP_ATMENET"] and w not in kesobbi:
                    w = next((l for l in nyerok if l in kesobbi and any(h.rang < l.rang for h in hl)), w)
                hivo = [l for l in hl if l.rang < w.rang and l not in fogl] or [l for l in hl if l.rang < w.rang]
                if sz == adu:
                    ar = 1 if self._adukor_mehet() else 5
                    if len(hl) <= self._lopas_igeny(H):
                        ar = 6               # a lopásokra foglalt adu nem átmenet
                    elif SZABALY["KOMBINALT_FOGLALAS"] and len(rl) - 1 < self._lopas_igeny(R):
                        # KOMBINALT_FOGLALAS: a fogadó kéz aduja is a lopásokra foglalt
                        # (a 4P01 #1-en Kelet aduja a két treff lopásra)
                        ar = 6

                elif w in kesobbi:
                    # KOZOS_LAP_ATMENET (a szerkesztő, 2026-12-19, 4B01 #11): a közös lap (egy
                    # másik egység lehívó köre: a ♠Á) olcsóbb átmenet a tiszta átmenetnél (♦K) —
                    # azt úgyis lehívnánk, a tiszta átmenet később kellhet (a ♠B-hez)
                    ar = 1.8 if SZABALY["KOZOS_LAP_ATMENET"] else 2.5
                    if SZABALY["KOZOS_LAP_ATMENET"]:
                        hivo_ar = 0          # a hívó kis lap is az egység köre (a ♠2 a ♠Á-hoz)
                elif w in fogl:
                    ar = 4
                else:
                    ar = 2
                if self._nyero(hivo[0]):
                    # átvétel: a hívó kéz nyerője a partner nagyobb nyerője alá megy — két
                    # nyerő egy ütésre, és a visszaút is elfogy (BM A-2 #3: a ♠K a ♠A alá,
                    # a ♦ kis lap a ♦A-hoz helyett)
                    ar += 3
                leiras = f"átmenet {w}" + (f" — egyben {kesobbi[w].p.rovid} köre (közös lap)" if w in kesobbi else "")
                ki.append(Jelolt(hivo[0], ar0 + (ar + hivo_ar) / 10, leiras, {R: ("lap", w)}))
                if sz == adu:
                    adu_atmenet = (hivo[0], w)
            elif not rl and sz != adu and adu and j.szin(R, adu) \
                    and len(j.szin(R, adu)) > self._lopas_igeny(R):
                hivo = [l for l in hl if l not in fogl] or hl
                kint_a = j.kint(adu)
                felul = max((x.rang for x in kint_a), default=0)
                # magas aduval lopva a negyedik kéz sem lophat felül
                ar = 0 if kint_adu == 0 else (1 if all(l.rang > felul for l in j.szin(R, adu)) else 3)
                if ar == 3 and SZABALY["LOPHATO_NYERO"]:
                    # (a 49. tábla) a lopó kéz után jövő védő kimutatott a színből vagy nagy
                    # valószínűséggel üres benne, és felüllophat: ez az átmenet ütést ad
                    utana = "NESW"[("NESW".index(R) + 1) % 4]
                    if not self._mutatott_hiany(utana, adu) and \
                            self._ures_esely(utana, sz) >= FELULLOPAS_KUSZOB:
                        ar = 8
                ki.append(Jelolt(hivo[0], ar0 + (ar + hivo_ar) / 10, f"átmenet lopással ({SZINJEL[sz]})",
                                 {R: ("lop",)}))
        if adu_atmenet is not None and SZABALY["ATMENET_ADUKOR"] and kint_adu \
                and not any(x.lap.szin != adu for x in ki):
            # ATMENET_ADUKOR (a szerkesztő, BM A-6 #2, 12:45): ha az aduval való átmenet
            # az utolsó lehetőség a partnerhez, előbb annyi magas adut hívunk a kézből,
            # amennyi a terv végrehajtását nem veszélyezteti: a kézben maradjon meg a
            # lopásaira szánt adu, és — ha a terv bedobással (dob-lop) zárul — még egy.
            hl = j.szin(H, adu)
            tartalek = self._lopas_igeny(H) + (1 if any(
                e.el and e.p.sema.azon in ("BEDOBAS", "BEDOBAS_IMPASSZ") for e in self.egysegek) else 0)
            ny_h = [l for l in hl if self._nyero(l) and l != adu_atmenet[0]]
            pr = self._adu_parok()
            if pr is not None and pr[0] == H and pr[1] == R:
                # ADU_ATMENET (a szerkesztő, 2026-12-14): magas adut a lopó kézből csak
                # akkor és annyit, amennyi az aduátmenetek számát nem csökkenti — a
                # partnernek kell egy páron kívüli adu, amelyet rátehet
                parban = {l for par in pr[2] for l in par}
                tartalek_p = [l for l in j.szin(R, adu) if l not in parban]
                ny_h = [l for l in ny_h if l not in parban] if tartalek_p else []
            if ny_h and len(hl) - 1 - 1 >= tartalek:
                elso = min((x.ar for x in ki if x.lap.szin == adu), default=ar0)
                ki.append(Jelolt(ny_h[-1], elso - 0.005,
                                 f"az utolsó átmenet (adu) előtt egy magas adu a kézből ({ny_h[-1]})"))
        return ki

    def _begyujtes_jeloltek(self, H: str, ar: float) -> list["Jelolt"]:
        j = self.j
        P = j.partner(H)
        ki = []
        if self._kint_adu():
            ki += self._adukor_jeloltek(H, ar - 0.5)
        for sz in "SHDC":
            if sz == self.adu and self._kint_adu():
                continue
            ny = [l for l in j.szin(H, sz) if self._nyero(l)]
            if not ny:
                continue
            rovid = len(j.szin(H, sz)) <= len(j.szin(P, sz))
            l = ny[-1] if rovid else ny[0]
            if sz != self.adu:
                sl = self._sorrend_lap(H, sz, l)
                if sl is not None:
                    l = sl
            pl = j.szin(P, sz)
            # ha a partner csak nagyobb lapot tehet rá, átveszi a hívást: két nyerő egy
            # ütésre, és a hívó kéz többi nyerője ott ragadhat (BM A-2 #3: az asztal ♠K-ja a
            # kéz ♠A-ja alá, a két hosszú treff az asztalon maradt) — a végére
            atvesz = bool(pl) and all(x.rang > l.rang for x in pl)
            ki.append(Jelolt(l, ar + (0.2 if sz == self.adu else 0) + (0 if rovid else 0.1)
                             + (0.8 if atvesz else 0), f"begyűjtés {l}"))
        if any(self._nyero(l) for l in j.kezek[P]):
            ki += self._atmenet_jeloltek(H, P, None, ar + 1)
        return ki

    def _feladas(self, H: str) -> "Jelolt":
        j = self.j
        fogl = self._foglalt()
        szabad = [l for l in j.kezek[H] if l not in fogl] or list(j.kezek[H])
        hossz = {sz: len(j.szin(H, sz)) for sz in "SHDC"}
        l = min(szabad, key=lambda l: (l.szin == self.adu, -hossz[l.szin], l.rang))
        k = self._kikergeto(H, l.szin) if SZABALY["KIMAGASITAS_KIKERGETESSEL"] else None
        if k is not None:
            return Jelolt(k, 9, f"kimagasítás kikergetéssel {k}")
        return Jelolt(l, 9, f"kiadás {l}")

    def _ingyen_lopas(self, u: str) -> bool:
        """KERESZTLOPAS (a 46. tábla, 2026-12-07): a hosszú adus kéz lopása nem rontja az
        adukontrollt, ha a kint lévő aduk mind magasabbak a mieinknél — azokat a védők úgyis
        elviszik, egy kis aduval lopni ingyen van (a HOSSZU_LOP itt nem érvényes)."""
        adu = self.adu
        kint = self.j.kint(adu) if adu else []
        mi = [l.rang for x in self._mi_kezek() for l in self.j.szin(x, adu)] if adu else []
        return bool(kint) and bool(mi) and min(l.rang for l in kint) > max(mi)

    def _kereszt_lop(self, u: str, sz: str) -> bool:
        """KERESZTLOPAS: van-e élő keresztlopás-egység, amelyben `u` lopja a `sz` színt (ott
        a hosszú adus kéz is lop)."""
        for e in self.egysegek:
            if e.el and e.p.sema.azon == "KERESZTLOPAS":
                sz_ = e.p.szerepek
                if (sz_.get("A") == u and e.p.szin == sz) or (sz_.get("B") == u and sz_.get("Y") == sz):
                    return True
            if e.el and e.p.sema.azon == "MAGAS_KERESZTLOPAS" and any(
                    k.fajta == "lop" and k.lopo == u and k.szin == sz for k in e.p.korok[e.i:]):
                return True
        return False

    def _dobas_nyerore_kell(self, e: "Egyseg", H: str, v: Lap) -> bool:
        """MAGAS_KERESZTLOPAS, dobás nyerőre (a szerkesztő, 2026-12-17): csak ha muszáj, vagy
        ha a sikeres dobás ütést hoz. A partner `v` vesztője:
        - valódi vesztő (a hívó kéz H nem lophatja: van lapja a színben) — a dobás ütést
          hoz (a teljesítéshez kell, vagy szűrt ad): mehet;
        - H lopná (üres a színben): csak ha H magas aduja kevesebb, mint a hátralévő
          lopásai (nincs elég adu a magas keresztlopásra)."""
        j = self.j
        if j.szin(H, v.szin):
            return True
        mi_max = max((l.rang for x in self._mi_kezek() for l in j.szin(x, self.adu)), default=0)
        kint = [l.rang for l in j.kint(self.adu) if l.rang < mi_max]
        magas = [l for l in j.szin(H, self.adu) if not kint or l.rang > max(kint)]
        lopas = sum(1 for k2 in e.p.korok[e.i:] if k2.fajta == "lop" and k2.lopo == H)
        return len(magas) < lopas + 1

    def _kereszt_atrendez(self, e: "Egyseg", H: str) -> bool:
        """KERESZT_ATRENDEZES (a szerkesztő, 2026-12-17): a keresztlopás felváltott köreinek
        sorrendje a hívástól függ — ha a soron lévő lopáskört a másik kézből kellene hívni,
        de egy későbbi lopáskör hívója a hívó kéz (H), az kerül előre (a felváltás így is
        megmarad). Az egység saját példányán (a közös példány nem változik)."""
        if not SZABALY["KERESZT_ATRENDEZES"] or e.p.sema.azon not in KERESZT_SEMAK:
            return False
        k = e.kor()
        if k is None or k.fajta != "lop" or k.hivo == H:
            return False
        korok = list(e.p.korok)
        for i in range(e.i + 1, len(korok)):
            if korok[i].fajta == "lop" and korok[i].hivo == H and self.j.szin(H, korok[i].szin):
                korok.insert(e.i, korok.pop(i))
                e.p = _dc_replace(e.p, korok=korok)
                self._jegyez(f"{e.p.rovid}: a lopáskörök sorrendje a hívás szerint "
                             f"({SZIN_JEL[korok[e.i].szin]} lopás előbb)")
                return True
        return False

    def _kimagasitas_igeny(self, sz: str) -> int:
        """KIMAGASITAS_KIKERGETESSEL: a terv által az adott színben várt számú kimagasított
        lap — a színt kezelő élő egység céljából (szerepek „k”) a színben már megnyert ütések
        levonásával; egység nélkül 1. (Nem _szin_igeny: az a FELTETELES-é, a #127-ben
        véletlenül felülírtuk vele.)"""
        j = self.j
        celok = [e.p.szerepek.get("k") for e in getattr(self, "egysegek", ()) or ()
                 if e.el and e.p.szin == sz and isinstance(e.p.szerepek.get("k"), int)]
        if not celok:
            return 1
        nyert = 0
        for i in range(0, len(j.lapok) - len(j.lapok) % 4, 4):
            ut = j.lapok[i:i + 4]
            gy, gl = j.nyertes(ut)
            if j.mi(gy) and gl.szin == sz:
                nyert += 1
        return max(1, max(celok) - nyert)

    def _kikergeto(self, H: str, sz: str):
        """KIMAGASITAS_KIKERGETESSEL (a szerkesztő, 2026-12-06, az 56. tábla): ha egy színben
        ütést adunk ki, és a védőknél a legfelső lapunk fölött van lap, a kiadás a kikergető
        lappal megy (H legkisebb lapja, amely a védők többi lapjánál nagyobb), nem kicsivel —
        a cél a kimagasítással szerzett plusz ütés; a kicsi egy olcsó ütést ad, és a felső
        lapjuk is kint marad. Csak ha a kikergetés után marad a terv által az adott
        színben várt számú kimagasított lap: a színt kezelő egység még hiányzó ütései
        (ha nincs ilyen egység: 1). ♦KD1094 / ♦6, kint ♦ÁB8...: a ♦D (nem a ♦4)."""
        j = self.j
        mi = j.szin(H, sz) + j.szin(j.partner(H), sz)
        kint = j.kint(sz)
        if not mi or not kint or sz == self.adu:
            return None
        felso = max(l.rang for l in mi)
        felett = [x for x in kint if x.rang > felso]
        if not felett:
            return None
        alatt = max((x.rang for x in kint if x.rang < felso), default=0)
        sor = [l for l in mi if l.rang > alatt]
        if len(sor) - len(felett) < self._kimagasitas_igeny(sz):
            return None
        kik = [l for l in j.szin(H, sz) if l.rang > alatt]
        return min(kik, key=lambda l: l.rang) if kik else None

    def _kitekint(self, jel: list["Jelolt"]) -> "Jelolt":
        """A jelölt körök közül az, amelyikkel a terv további körei a legjobban
        mennek végig: néhány sorsolt elosztáson, egyszerű védőkkel (a lánc
        végrehajthatósága a kérdés, nem a védekezés)."""
        import random
        j = self.j
        jel = jel[:self.kitekintes_db]
        vedok = [u for u in "NESW" if not j.mi(u)]
        kint = [l for sz in "SHDC" for l in j.kint(sz)]
        rnd = random.Random(len(j.lapok) * 7919 + sum(l.rang for _, l in j.lapok))
        vilagok = []
        for _ in range(self.kitekintes_vilag):
            rnd.shuffle(kint)
            n0 = len(j.kezek[vedok[0]])
            vilagok.append({vedok[0]: set(kint[:n0]), vedok[1]: set(kint[n0:])})
        legjobb, legjobb_pont = jel[0], None
        for v in jel:
            pont = 0.0
            for vk in vilagok:
                kezek = {u: set(j.kezek[u]) for u in (j.felvevo, j.asztal)}
                kezek.update({u: set(x) for u, x in vk.items()})
                j2 = tj.Jatek(kezek, j.felvevo, j.adu, [], tj.Terv(()))
                j2.lapok = list(j.lapok)
                kl = self._klon(j2)
                kl._alkalmaz(v)
                j2.tesz(j.soron(), v.lap)
                while len(j2.lapok) < 52:
                    u = j2.soron()
                    lap = kl.lap(u) if j2.mi(u) else _egyszeru_vedo(j2, u)
                    utes = j2.aktualis()
                    if lap not in j2.kezek[u] or (utes and lap.szin != utes[0][1].szin
                                                  and any(x.szin == utes[0][1].szin for x in j2.kezek[u])):
                        van = [x for x in j2.kezek[u] if utes and x.szin == utes[0][1].szin]
                        lap = min(van or j2.kezek[u], key=lambda x: x.rang)
                    j2.tesz(u, lap)
                n = j2.felvevo_utesek()
                pont += (100 if self.cel is not None and n >= self.cel else 0) + n
            if legjobb_pont is None or pont > legjobb_pont + 1e-9:
                legjobb, legjobb_pont = v, pont
        return legjobb

    def _klon(self, j2: tj.Jatek) -> "Vegrehajto":
        kl = Vegrehajto.__new__(Vegrehajto)
        kl.egysegek = [Egyseg(e.p, e.i, e.allapot, e.fazis) for e in self.egysegek]
        kl.szakaszos = self.szakaszos
        import copy as _copy
        kl.politikak = {i: _copy.copy(p) for i, p in self.politikak.items()}
        kl.kezdo = self.kezdo
        kl.feldolgozott = self.feldolgozott
        kl.j = j2
        kl.adu = self.adu
        kl.folyo = None
        if self.folyo is not None:
            e, k, kezd = self.folyo
            kl.folyo = (kl.egysegek[self.egysegek.index(e)], k, kezd)
        kl.szandek = dict(self.szandek)
        kl.szandek_utes = self.szandek_utes
        kl.naplo = None
        kl.cel = self.cel
        kl.igeny = self.igeny
        kl.megszerzett = self.megszerzett
        kl.kitekintes = False
        kl.kitekintes_db = self.kitekintes_db
        kl.kitekintes_vilag = self.kitekintes_vilag
        return kl

    # -- hozzátevés --
    def _van_kontroll(self, x: str) -> bool:
        """ELELOPAS_KONTROLL (a szerkesztő, 2026-12-15): kontrollunk van a színben, ha a
        legnagyobb kint lévő lapja fölött van lapunk, vagy az egyik kezünk üres benne, és
        van adója (a védő hívását ütjük, a védők nem mehetnek át egymáshoz)."""
        j = self.j
        kint = j.kint(x)
        if not kint:
            return True
        felso = max(l.rang for l in kint)
        if any(l.rang > felso for k in (j.felvevo, j.asztal) for l in j.szin(k, x)):
            return True
        return bool(self.adu) and any(not j.szin(k, x) and j.szin(k, self.adu)
                                      for k in (j.felvevo, j.asztal))

    def _azonnal_ut(self, u: str) -> Lap | None:
        """AZONNAL_UT (a szerkesztő, 2026-12-15, 4T01 #1): az elé-lopás után, amíg a rövid
        kéz lopása hátravan, a védők hívására az a kezünk, amelyik biztosan üt, azonnal
        üt (a legkisebb biztos nyerőjével) — nem engedjük körbe (♦A az asztalon a ♦D
        helyett): a védők ne mehessenek át egymáshoz egy újabb elé-lopásért."""
        j = self.j
        utes = j.aktualis()
        if not utes or j.mi(utes[0][0]):
            return None
        aktiv = [e for e in self._aktiv() if e.p.sema.azon == "LOPAS_ROVID_ELELOPASSAL"]
        if not any(not any(k.fajta == "kiad" and k.szin == e.p.szin for k in e.p.korok[e.i:])
                   and any(k.fajta == "lop" for k in e.p.korok[e.i:]) for e in aktiv):
            return None
        nyu, _ = j.nyertes(utes)
        if j.mi(nyu):
            return None
        sz = utes[0][1].szin
        van = j.szin(u, sz)
        kint = [l for l in j.kint(sz) if l not in {x for _, x in utes}]
        felso = max((l.rang for l in kint), default=0)
        biztos = [l for l in van if l.rang > felso and j.mi(j.nyertes(utes + [(u, l)])[0])]
        return min(biztos, key=lambda l: l.rang) if biztos else None

    def _elelopas_kor(self, u: str) -> Lap | None:
        """ELELOPAS_KONTROLL (a szerkesztő, 2026-12-15): az elé-lopás körében (a hosszú
        kéz a vesztőjét hívja) a rövid kéz akkor dob, ha a második kéz védő elé-lopott; ha
        nem lopott, a rövid kéz lop (a saját legkisebb adujával) — így a lopás nem marad
        el, és a védő nem tartogathatja az aduját egy későbbi felüllopásra."""
        if self.folyo is None:
            return None
        e, k, kezd = self.folyo
        if e.p.sema.azon != "LOPAS_ROVID_ELELOPASSAL" or k.fajta != "kiad" or k.szin != e.p.szin:
            return None
        j = self.j
        utes = j.aktualis()
        if u != e.p.szerepek.get("L") or kezd != len(j.lapok) - len(utes) or j.szin(u, k.szin):
            return None
        aduk = j.szin(u, self.adu) if self.adu else []
        if not aduk or any(l.szin == self.adu for _, l in utes):
            return None                                      # elé-lopott: dobunk
        e.elelopas_lopott = True       # a rövid kéz lopása megvolt: a záró lopáskör elmarad
        return min(aduk, key=lambda l: l.rang)

    def _kovetes(self, u: str) -> Lap:
        if SZABALY["ELELOPAS_KONTROLL"]:
            l = self._elelopas_kor(u)
            if l is not None:
                self._jegyez(f"elé-lopás köre: a védő nem lopott, a rövid kéz lop ({l})")
                return l
        if SZABALY["AZONNAL_UT"]:
            l = self._azonnal_ut(u)
            if l is not None:
                self._jegyez(f"azonnal üt: {l} (a védők ne mehessenek át egymáshoz)")
                return l
        lap, ok = self._kovetes_ok(u)
        if SZABALY["ATMENET_VEDES"]:
            lap, ok = self._atmenet_vedes(u, lap, ok)
        self._jegyez(ok)
        return lap

    def _deblokk(self, u: str, sz: str, van: list[Lap], utes: list) -> Lap | None:
        """DEBLOKK (általános szabály, BM A-2 #4): ha a színben minden kör a miénk (a
        két kéz felső lapjai elég kört visznek), a rövidebb kéz a nagy lapját adja, hogy
        a hosszú kéz lapjai ne ragadjanak be. ♣A2 / ♣KQJT: a védő treffhívására az
        asztal az ászt teszi, a kéz a tízest — később az asztal kettese átmenet a KQJ-hez."""
        j = self.j
        P = j.partner(u)
        p_lapok = j.szin(P, sz)
        p_tett = next((l for x, l in utes if x == P), None)
        p_hossz = len(p_lapok) + (1 if p_tett is not None and p_tett.szin == sz else 0)
        if len(van) >= p_hossz or not p_lapok:
            return None                                  # nem mi vagyunk a rövid kéz
        kint = j.kint(sz)
        kmax = max((l.rang for l in kint), default=0)
        mind = list(van) + list(p_lapok) + ([p_tett] if p_tett is not None and p_tett.szin == sz else [])
        felso = sum(1 for l in mind if l.rang > kmax)
        if felso < p_hossz:
            return None                                  # a szín nem zárt
        legnagyobb = max(van, key=lambda l: l.rang)
        if legnagyobb.rang <= kmax:
            return None
        nyu, nyl = j.nyertes(utes + [(u, legnagyobb)])
        if not j.mi(nyu):
            return None
        return legnagyobb

    def _atmenet_vedes(self, u: str, lap: Lap, ok: str) -> tuple[Lap, str]:
        """ATMENET_VEDES (általános szabály, a szerkesztő 2026-11-20): a terv által
        igényelt átmenetek védése. Ha az ütés így is, úgy is a miénk, azt a lapot tesszük
        (és abban a kézben ütünk), amely után a terv hátralévő része a legjobban
        végrehajtható:
        - az elemzős egységeknél a kezelések együttes esélye a megmaradó átmenetekkel (ha
          két kezelés ugyanazokra az átmenetekre számít, a legjobb elosztással);
        - a többi egységnél a soron következő kör hívó keze legyen elérhető.
        BM A-2 #3: a ♠B visszahívásra az asztal ♠D-jét a kéz ♠A-val üti át (negyedik kéz).
        BM A-2 #5: a védő treffhívására a kéz második kézen az ♣A-val üt — az asztal ♣KD-je
        a két pikkimpassz átmenete marad („kézben ütünk és folytatjuk az aduzást”)."""
        j = self.j
        utes = j.aktualis()
        if not utes:
            return lap, ok
        P = j.partner(u)
        hivott = utes[0][1].szin
        van = j.szin(u, hivott)
        if lap not in van:
            return lap, ok
        F, A = j.felvevo, j.asztal
        # a lehetőségek: (a kezünkből tett lap, a partner lapja vagy None, ki üt)
        opciok = []
        if any(x == P for x, _ in utes) and len(utes) == 3:
            for l in van:
                nyu, _ = j.nyertes(utes + [(u, l)])
                if j.mi(nyu):
                    opciok.append((l, None, nyu))
        elif len(utes) == 1 and not j.mi(utes[0][0]) and self._hatra(utes)[-1] == P:
            # második kéz, a partner negyedik: ütünk a biztos nyerőnkkel, vagy kicsit
            # teszünk, és a partner üt a legolcsóbb biztos nyerőjével
            for l in van:
                if self._nyero(l) and _ut(l, utes[0][1], self.adu):
                    opciok.append((l, None, u))
            p_ny = [x for x in j.szin(P, hivott) if self._nyero(x)]
            kicsik = [l for l in van if not self._nyero(l)]
            if p_ny and kicsik:
                opciok.append((kicsik[0], p_ny[0], P))
        if len(opciok) < 2 or not any(o[0] == lap for o in opciok):
            return lap, ok
        kint = [l for s_ in "SHDC" for l in j.kint(s_)]
        elemzosok = []
        korok = []
        for ei, e in enumerate(self.egysegek):
            if not e.el or e.p.szin == hivott:
                continue
            if e.p.sema.fajta == "elemzo":
                if j.kint(e.p.szin):
                    pol = self._politika(ei, osztas=False)
                    if pol is not None and pol.el.korlatos:
                        elemzosok.append((e.p.szin, pol))
            else:
                k = e.kor()
                if k is not None and getattr(k, "hivo", None) in (F, A):
                    korok.append((k.hivo, k.szin))
        if not elemzosok and not korok:
            return lap, ok

        def pont(o):
            l, pl, gy = o
            kezek = {F: set(j.kezek[F]), A: set(j.kezek[A])}
            kezek[u].discard(l)
            if pl is not None:
                kezek[P].discard(pl)
            hivas = "X" if gy == F else "Y"
            if len(elemzosok) == 2:
                (sz1, p1), (sz2, p2) = elemzosok
                ax, ay = atmenet_szam(kezek, F, A, kint, sz1)
                p = max(p1.esely_atmenettel(a, b, hivas) * p2.esely_atmenettel(ax - a, ay - b, "-")
                        for a in range(ax + 1) for b in range(ay + 1))
            else:
                p = 0.0
                for sz, pol in elemzosok:
                    ax, ay = atmenet_szam(kezek, F, A, kint, sz)
                    p += pol.esely_atmenettel(ax, ay, hivas)
            elerheto = 0
            for R, sz in korok:
                ax, ay = atmenet_szam(kezek, F, A, kint, sz)
                elerheto += gy == R or (ax if R == F else ay) > 0
            return (round(p, 6), elerheto)
        alap_o = next(o for o in opciok if o[0] == lap)
        alap = pont(alap_o)
        legjobb = max(((pont(o), o) for o in opciok if o is not alap_o), key=lambda x: (x[0], -x[1][0].rang))
        if legjobb[0] > alap:
            l, pl, gy = legjobb[1]
            if pl is not None:
                self.szandek[P] = ("lap", pl)
            return l, f"{l} — a terv átmenetét védi ({ok})"
        return lap, ok

    def _kovetes_ok(self, u: str) -> tuple[Lap, str]:
        """A hozzátevés és az oka (a tanári asztal ezt mutatja)."""
        j, adu = self.j, self.adu
        utes = j.aktualis()
        hivott = utes[0][1].szin
        nyu, nyl = j.nyertes(utes)
        van = j.szin(u, hivott)
        fogl = self._foglalt()
        sz = self.szandek.pop(u, None)
        if SZABALY["KVAZI_NAGY_LAP"] and not j.mi(utes[0][0]):
            kv = self._kvazi_kovetes(u, utes, hivott, van)
            if kv is not None:
                return kv
        if sz is not None and sz[0] == "fedes" and van and len(utes) == 2:
            # BEDOBAS_FEDES: a második kéz lapját a legkisebb fölé ütő lappal fedjük; ha nem
            # tudjuk (a nagy lapot tette), kicsi — a villa felső lapja szökik
            l2 = utes[1][1]
            fole = [l for l in van if l2.szin == hivott and l.rang > l2.rang]
            if fole:
                return fole[0], f"a villa felé: fedés {fole[0]}"
            return van[0], "a villa felé: nem fedhető, kicsi (a villa felső lapja szökik)"
        if (self.folyo is not None and self.folyo[1].fajta == "kiad" and van
                and j.mi(utes[0][0]) and self.folyo[2] == len(j.lapok) - len(utes)):
            # kiengedés: a terv szerint ezt az ütést átadjuk — a partner is kicsit tesz
            kicsik = [l for l in van if not self._nyero(l)] or van
            l = self._legkisebb(kicsik, fogl)
            return l, f"kiengedés: kicsi ({l})"
        if (SZABALY["VESZTORE_DOB"] and self.folyo is not None and self.folyo[1].fajta == "kiad"
                and self.folyo[1].dob and not van and j.mi(utes[0][0])
                and self.folyo[2] == len(j.lapok) - len(utes)):
            # vesztőre vesztő (BM A-13): a kiadott vesztőre nem lopunk, hanem a terv
            # színéből dobunk (később abban a színben lopunk)
            dob = sorted(j.szin(u, self.folyo[1].dob), key=lambda l: l.rang)
            if dob:
                return dob[0], f"vesztőre vesztő: {dob[0]}"
        if sz is not None and sz[0] == "elemzo" and len(utes) == 2:
            from .tervszinkezeles import LOP
            ei, akc = sz[1], sz[2]
            pol = self.politikak.get(ei)
            l2 = utes[1][1]
            r2 = l2.rang if l2.szin == hivott else None
            c3 = pol.harmadik(akc, r2) if pol is not None else None
            if c3 == LOP and not van and adu:
                adu_l = [l for l in j.szin(u, adu) if _ut(l, nyl, adu)]
                if adu_l:
                    return adu_l[0], f"a színkezelés szerint lop: {adu_l[0]}"
            if isinstance(c3, int) and c3 != LOP:
                lap = next((l for l in van if l.rang == c3), None)
                if lap is not None:
                    return lap, f"a színkezelés szerint: {lap}"
            sz = None
        if sz is not None:
            if sz[0] == "lap" and sz[1] in j.kezek[u] and (sz[1].szin == hivott or not van):
                if j.mi(nyu) or _ut(sz[1], nyl, adu):
                    return sz[1], f"a kör lapja: {sz[1]}"
                fole = [l for l in van if _ut(l, nyl, adu)]
                return (fole[0], f"fölé: {fole[0]}") if fole else (sz[1], f"a kör lapja: {sz[1]}")
            if sz[0] == "impassz" and van and sz[1] in j.kezek[u]:
                # a partner lapja csak akkor „üt”, ha a negyedik kéz már tett, vagy nincs kint
                # nála nagyobb lap (a 46. tábla, 2026-12-07: a ♦6-ra a ♦4 harmadik kézben, a
                # ♦7 vitte — a szöktetésben a ♦K a kör lapja)
                if j.mi(nyu) and (len(utes) == 3 or not [x for x in j.kint(hivott) if x.rang > nyl.rang]):
                    return van[0], "a partnerünk üt: kicsi"
                if _ut(sz[1], nyl, adu):
                    return sz[1], f"impassz: {sz[1]}"
                fole = [l for l in van if _ut(l, nyl, adu)]
                return (fole[0], f"a védő fedett: fölé {fole[0]}") if fole else (van[0], "kicsi")
            if sz[0] == "lopimpassz" and not van:
                # LOPIMPASSZ: ha a második kéz fedett (ő vezet), lopunk; ha nem, vesztőt dobunk
                if not j.mi(nyu):
                    adu_l = [l for l in j.szin(u, adu) if _ut(l, nyl, adu)] if adu else []
                    if adu_l:
                        l = self._lopo_lap(adu_l, utes)
                        return l, f"lopimpassz: a védő fedett — lopás {l}"
                l = self._dobas(u, self._foglalt())
                return l, f"lopimpassz: nem fedtek — dobás {l}"
            if sz[0] == "rahivas" and van:
                # IMPASSZ_RAHIVAS: ha a második kéz fedett, a legkisebb fölé ütő lap; ha nem,
                # a kicsi (a hívott lap fut, a felső lap átmenetnek megmarad)
                if j.mi(nyu):
                    return van[0], "ráhívás: a hívott lap fut, kicsi"
                fole = [l for l in van if _ut(l, nyl, adu)]
                return (fole[0], f"ráhívás: a védő fedett, fölé {fole[0]}") if fole else (van[0], "kicsi")
            if sz[0] == "lop" and not van:
                adu_l = [l for l in j.szin(u, adu) if _ut(l, nyl, adu)] if adu else []
                if adu_l:
                    l = self._lopo_lap(adu_l, utes)
                    return l, f"lopás: {l}"
        szk = self._szinkezeles_vedohivasra(u, hivott, van, utes)
        if szk is not None:
            return szk
        partner_nyer = j.mi(nyu)
        R = self._kovetkezo_hivo()
        P = j.partner(u)
        if van and not partner_nyer and not j.mi(utes[0][0]) and hivott != adu:
            kl = self._kiengedes(u, hivott, van, utes)
            if kl is not None:
                return kl
        if van and utes[0][0] == P and hivott != adu and \
                not any(e.el and e.p.szin == hivott for e in self.egysegek):
            # (csak begyűjtésnél: ha a színt egy élő egység kezeli — pl. elimináció —, a
            # partner hívása annak a köre, a hozzátevést az egység dönti el)
            sl = self._sorrend_lap(u, hivott, van[0])
            if sl is not None:
                return sl, f"a szín lehívási sorrendje: {sl} (a hosszú kéz lapjai ne ragadjanak be)"
        if SZABALY["DEBLOKK"] and van and hivott != adu:
            l = self._deblokk(u, hivott, van, utes)
            if l is not None:
                return l, f"deblokk: a rövid kéz a nagy lapját adja ({l})"
        hatra_van_partner = len(utes) <= 2 and any(x == P for x in self._hatra(utes))
        if SZABALY["LOPO_KIURITES"] and van and len(utes) == 1 and hatra_van_partner and hivott != adu \
                and any(e.el and any(k.fajta == "lop" and k.lopo == P and k.szin == hivott
                                     for k in e.p.korok[e.i:]) for e in self.egysegek):
            # LOPO_KIURITES (a szerkesztő, 2026-12-19, 4D01 #26): a partner ebben a színben
            # lopni fog — most a kis lapját adja (kiürül), az ütést itt visszük a nyerőnkkel
            # (♦Á, a ♦K-nak a ♦2 marad mögötte: a ♦K-t később hívjuk le)
            ny = sorted((l for l in van if self._nyero(l) and _ut(l, nyl, adu)), key=lambda x: x.rang)
            if ny:
                return ny[0], f"második kéz: ütünk ({ny[0]}) — a partner kicsit tesz (a lopáshoz kiürül)"
        if SZABALY["LOPO_KIURITES"] and van and len(utes) == 1 and hatra_van_partner and hivott != adu \
                and any(e.el and any(k.fajta == "lop" and k.lopo == u and k.szin == hivott
                                     for k in e.p.korok[e.i:]) for e in self.egysegek) \
                and any(self._nyero(l) and _ut(l, nyl, adu) for l in j.szin(P, hivott)):
            # LOPO_KIURITES (4R01 #1): mi lopunk ebben a színben — a kis lapunkat adjuk, a
            # partner üt (a ♣7, a ♣K üt; a ♣Á a lopás előtti lehívásra marad)
            l = min(van, key=lambda x: x.rang)
            return l, f"második kéz: kicsi ({l}) — a lopáshoz kiürülünk, a partner üt"
        if van and not partner_nyer and not j.mi(utes[0][0]) and SZABALY["ELEMZO_HIVO"]:
            # ELEMZO_HIVO (a szerkesztő, 2026-12-17, 4A01 #19): a védő hívását abban a
            # kezünkben ütjük, ahonnan a színkezelés jobban indul — „az adu indulást azonnal
            # ütni kellene az asztalon … ÉS azonnal a treffhez kell nyúlni”
            hk = self._elemzo_uto_kez(u, hivott, van, utes, nyl)
            if hk is not None:
                R = hk
        if van and not partner_nyer and R == u:
            # a terv innen folytatódik: ha biztosan üthetünk, itt üssünk — negyedik kézen a
            # legolcsóbb ütő lap is biztos (ingyen impassz: a ♠B a ♠6-ra, nem az ász)
            if len(utes) == 3:
                biztos = [l for l in sorted(van, key=lambda x: x.rang) if _ut(l, nyl, adu)]
            else:
                biztos = [l for l in sorted(van, key=lambda x: x.rang)
                          if _ut(l, nyl, adu) and self._megfigyelt_nyero(l, utes)]
            if biztos:
                return biztos[0], f"üt a nyerővel ({biztos[0]}): a terv innen folytatódik"
        if van and len(utes) == 1 and R == P and hatra_van_partner:
            p_nyero = [l for l in j.szin(P, hivott) if self._nyero(l) and _ut(l, nyl, adu)]
            if p_nyero:
                l = self._legkisebb(van, fogl)
                return l, "második kéz: kicsi — a partnerünk üt, a terv onnan folytatódik"
        kint_szin = [x for x in j.kint(hivott) if x != nyl]
        # a mögöttünk ülő védő lophat-e: ha a színből alig van kint, és van kint adu
        vedo_lophat = bool(adu) and hivott != adu and self._kint_adu() and len(kint_szin) < 2
        if bool(adu) and hivott != adu and self._kint_adu() and SZABALY["MAGAS_LOPAS"]:
            # (a 47. tábla, 2026-12-06) a mögöttünk ülő védő kimutatott a színből, vagy nagy
            # valószínűséggel üres benne: ellopja a partnerünk nyerőjét
            vedo_lophat = vedo_lophat or any(
                self._ures_esely(x, hivott) >= FELULLOPAS_KUSZOB
                for x in self._hatra(utes) if not j.mi(x) and not self._mutatott_hiany(x, adu))
        if not van and len(utes) == 1 and hatra_van_partner and hivott != adu and not vedo_lophat:
            # (a hívott lapnál is nagyobb kell: a védő ♣D-jére a partner ♣B-je nem üt — 4E01 #2)
            p_nyero = [l for l in j.szin(P, hivott) if self._nyero(l)
                       and (not SZABALY["MAGAS_KERESZT_LOPO"] or l.rang > nyl.rang)]
            if p_nyero:
                l = self._dobas(u, fogl)
                if getattr(self, "_utolso_dobas_ok", None) == "deblokk":
                    return l, (f"nem lop: a partnerünk üt ({p_nyero[-1]}); dobás: {l} — deblokk (blokkoló "
                               "lap: a hosszú kéz lapjai beragadnának)")
                return l, f"nem lop: a partnerünk üt ({p_nyero[-1]}); dobás: {l}"
        if van and len(utes) == 1:
            P = j.partner(u)
            p_legjobb = max((l.rang for l in j.szin(P, hivott)), default=0)
            kint_felett = [x for x in j.kint(hivott) if x != nyl and x.rang > p_legjobb]
            p_lop = not j.szin(P, hivott) and adu and hivott != adu and j.szin(P, adu)
            if kint_felett and not p_lop:
                # a partner nem tud biztosan ütni: ha van biztos nyerőnk, nem adjuk a
                # harmadik kéznek az ütést („második kéz kicsi” csak ott jó, ahol a
                # partner fedez, vagy nincs nyerőnk)
                nyerok = [l for l in van if self._nyero(l) and l.rang > nyl.rang]
                megf = [l for l in van if l.rang > nyl.rang and self._megfigyelt_nyero(l, utes)]
                if megf and (not nyerok or megf[0].rang < nyerok[0].rang):
                    return megf[0], (f"második kéz: üt a legolcsóbb biztos lappal ({megf[0]}) — a "
                                     "látott lapok szerint a mögöttünk ülő nem tudja megütni")
                if nyerok and (self._tartalek() <= 0 or (SZABALY["MASODIK"] and (
                        not any(l in fogl for l in nyerok) or len(nyerok) >= 2))):
                    return nyerok[0], (f"második kéz: üt a nyerővel ({nyerok[0]}) — a partner "
                                       "nem tudja biztosan megütni")
            l = self._legkisebb(van, fogl)
            return l, "második kéz: kicsi" + _megtart(l, van, fogl)
        if van:
            if SZABALY["HARMADIK"] and partner_nyer and len(utes) == 2 and nyl.szin == hivott \
                    and not self._nyero(nyl) \
                    and [x for x in j.kint(hivott) if x.rang > nyl.rang]:
                # harmadik kéz: a partner lapja áll, de a negyedik (védő) megütheti
                biztos = [l for l in van if self._nyero(l)]
                if biztos:
                    return biztos[0], f"harmadik kéz: a nyerővel ({biztos[0]}) — a partner lapját megüthetik"
                fole = [l for l in van if l.rang > nyl.rang]
                if fole and not all(l in fogl for l in fole):
                    l = [x for x in fole if x not in fogl][-1]
                    return l, f"harmadik kéz: magasan ({l})"
            if partner_nyer:
                l = self._legkisebb(van, fogl)
                return l, "a partnerünk üt: kicsi" + _megtart(l, van, fogl)
            fole = [l for l in van if _ut(l, nyl, adu)]
            if fole:
                return fole[0], f"üt a legolcsóbbal: {fole[0]}"
            l = self._legkisebb(van, fogl)
            return l, "nem tud ütni: kicsi" + _megtart(l, van, fogl)
        if SZABALY["DOB_LOP_KERESZT"] and not van and len(utes) == 1 and adu and hivott != adu \
                and not j.mi(utes[0][0]) and not j.szin(P, hivott) and j.szin(P, adu) \
                and j.szin(u, adu) and not j.kint(adu):
            # DOB_LOP_KERESZT (a szerkesztő, 2026-12-19, 4R01 #2): dob-lop — a második kéz
            # abból a színből dob, amelyben a partnernek legalább annyi lapja van: a dobás
            # után a partner lapjait ez a kéz lophatja (♦8 dob, Észak lop a ♥8-cal, aztán a
            # ♦7-et Dél lopja az ♥Á-val). A partner a negyedik kézben lop.
            jo = [sz for sz in "SHDC" if sz != adu and j.szin(u, sz)
                  and not any(self._nyero(l) for l in j.szin(u, sz))
                  and len(j.szin(u, sz)) <= len(j.szin(P, sz))]
            if jo:
                sz = min(jo, key=lambda x: len(j.szin(u, x)))
                d = min(j.szin(u, sz), key=lambda x: x.rang)
                return d, f"dob-lop: {d} dob, a partner lop (utána a partner {sz} lapjait ez a kéz lopja)"
        if not partner_nyer and adu and hivott != adu:
            adu_l = [l for l in j.szin(u, adu) if _ut(l, nyl, adu)]
            if adu_l and SZABALY["VESZTOCSERE_KIMAGASITAS"] and self._vk_el(u, hivott):
                # VESZTOCSERES_KIMAGASITAS / DOBOHELY_VARAS: a terv ebben a színben nem lop,
                # hanem valódi vesztőt dob (a partner dobóhelye megmarad)
                d = self._vesztore_dob(u)
                if d is not None and not self._nyero(d) and self._dobas_koltseg(u)(d) <= 1e-9 \
                        and d not in self._foglalt_kemeny():
                    return d, f"vesztőre vesztő (dobóhely): {d}"
            kint_adu = len(j.kint(adu))
            if (adu_l and getattr(self, "vesztore_szin", None) == hivott and SZABALY["VESZTORE_ADU"]
                    and kint_adu and len(j.szin(u, adu)) - 1 <= kint_adu):
                # (csak amíg az adukontroll veszélyben van: kint adu, és a lopás után a
                # kezünk aduja nem több a kint lévőknél)
                # VESZTORE_ADU: a terv ebben a színben lopás helyett vesztőt dob (a
                # dobóhelyre is: a kimagasodott lapunkra), amíg van valódi vesztő
                d = self._vesztore_dob(u)
                if d is not None and not self._nyero(d) and self._dobas_koltseg(u)(d) <= 1e-9 \
                        and d not in self._foglalt_kemeny():
                    return d, f"vesztőre vesztő (adukontroll): {d}"
            if adu_l:
                vesztoje = self._dobhato_veszto(u, fogl)
                if SZABALY["HOSSZU_LOP_FELTETEL"] and vesztoje is not None:
                    vesztoje = self._hosszu_lop_veszto(u, fogl)
                if SZABALY["HOSSZU_LOP"] and vesztoje is not None and self._fo_kez() == u \
                        and self._kint_adu() and not self._kereszt_lop(u, hivott) \
                        and not self._ingyen_lopas(u):
                    # a hosszú adus kézben a lopás nem hoz plusz ütést (az adu úgyis ütne),
                    # csak a kontrollt rontja: vesztőt dobunk (vesztő a vesztőre)
                    return vesztoje, f"nem lop a hosszú adus kézben: vesztő a vesztőre ({vesztoje})"
                l = self._lopo_lap(adu_l, utes)
                if SZABALY["MAGAS_LOPAS_LEGNAGYOBB"] and l != min(adu_l, key=lambda x: x.rang):
                    # felüllopás-veszély miatt magasan lopunk: az adukezelés nem írja felül
                    return l, f"lop magasan: {l} (a mögöttünk ülő védő felüllophatna)"
                ak = self._adukezeles_lopo_lap(u, adu_l, l)
                if ak is not None:
                    return ak
                return l, f"lop: {l}"
        l = self._dobas(u, fogl)
        if getattr(self, "_utolso_dobas_ok", None) == "deblokk":
            return l, f"dobás: {l} — deblokk (blokkoló lap: a hosszú kéz lapjai beragadnának)"
        if getattr(self, "_utolso_dobas_szoveg", None):
            return l, f"dobás: {l} — {self._utolso_dobas_szoveg}"
        return l, f"dobás: {l}" + (" (a foglalt és a nyerő lapokat megtartja)" if fogl & j.kezek[u] else "")

    def _hosszu_lop_veszto(self, u: str, fogl: set[Lap]) -> Lap | None:
        """HOSSZU_LOP (pontosítva, a szerkesztő, 2026-12-09, a 96. tábla): második kézben a
        hosszú adus kéz akkor dob lopás helyett, ha
        1. a lopás rövidít: utána A − K < F (A: a kéz aduinak száma, K: a kint lévőké, F:
           ahányszor az ellenvonal a teljesítésig még hívásba jut — adukiadóink és a
           biztos kiadóink; mindegyik újabb lopásra kényszeríthet);
        2. van még keretünk (ez az ütés még nem bukás);
        3. van VALÓDI vesztőnk: amelyet a terv más úton (lopás a rövid adus kézben,
           vesztőcsere) nem visz el — ezt dobjuk (vesztőre vesztő).
        Vissza: a valódi vesztő, vagy None (lopunk)."""
        j, adu = self.j, self.adu
        A = len(j.szin(u, adu)) - 1
        K = len(j.kint(adu))
        F = self._kiadando_aduk() + self._biztos_kiadok()
        if not A - K < F:
            self._jegyez(f"a hosszú adus kéz lop: nem rövidít (A={A}, K={K}, F={F})")
            return None
        if self._tartalek() < 1:
            self._jegyez("a hosszú adus kéz lop: nincs keret a kiadásra")
            return None
        P = j.partner(u)
        p_adu = len(j.szin(P, adu))
        valodi = []
        for sz in "SHDC":
            if sz == adu:
                continue
            sajat = j.szin(u, sz)
            ny = sum(1 for k_ in (j.felvevo, j.asztal) for l in j.szin(k_, sz) if self._nyero(l))
            vesztok = len(sajat) - ny
            # a rövid adus kéz lopja (ha rövidebb a színben, és van aduja)
            if p_adu and len(j.szin(P, sz)) < len(sajat):
                vesztok -= min(p_adu, len(sajat) - len(j.szin(P, sz)))
            # a terv más úton viszi el (vesztőcsere erre a színre, lopás a színben)
            for e in self.egysegek:
                if not e.el:
                    continue
                sz_ = e.p.szerepek
                if (sz_.get("CELSZIN") == sz and sz_.get("DK") == u) or \
                        (e.p.sema.azon.startswith("LOPAS") and e.p.szin == sz):
                    vesztok -= max(1, e.p.hozam)
            if vesztok > 0:
                valodi += [l for l in sajat if l not in fogl and not self._nyero(l)]
        if not valodi:
            self._jegyez("a hosszú adus kéz lop: nincs valódi vesztő")
            return None
        alap = self._dobas(u, fogl)
        return alap if alap in valodi else min(valodi, key=lambda l: l.rang)

    def _fo_kez(self) -> str | None:
        """A hosszabb adus kezünk (a fő kéz)."""
        if not self.adu:
            return None
        j = self.j
        a1, a2 = len(j.szin(j.felvevo, self.adu)), len(j.szin(j.asztal, self.adu))
        return j.felvevo if a1 >= a2 else j.asztal

    def _adukezeles_lopo_lap(self, u: str, adu_l: list[Lap], alap: Lap):
        """ADU_LOPO_LAP (a szerkesztő, 2026-11-24, MB 56): ha az aduszínnek elemzős kezelése
        van, a lopó adut az dönti el — melyik lap hiánya rontja a legkevésbé a kiaduzást.
        6♦: ♦ÁDB2 / ♦10987, a ♦K Keletnél harmadmagával: két impassz kell az asztalról, és
        egyetlen beütés van (♥K). A ♦10 alá a kézből a ♦2 megy, így az asztal hívásban marad —
        a ♦2-vel lopva ez elvész (17%), a ♦B-vel lopva megmarad (50%). Egyenlőségnél a
        szokásos lap (`alap`). Visszaad: (lap, indok) vagy None."""
        if not SZABALY["ADU_LOPO_LAP"] or len(adu_l) < 2:
            return None
        j = self.j
        ei = next((i for i, e in enumerate(self.egysegek)
                   if e.el and e.p.sema.fajta == "elemzo" and e.p.szin == self.adu), None)
        if ei is None:
            return None
        pol = self._politika(ei, osztas=False)
        if pol is None or pol.k <= 1:
            return None
        from .tervszinpolitika import SzinPolitika
        X = frozenset(l.rang for l in j.szin(j.felvevo, self.adu))
        Y = frozenset(l.rang for l in j.szin(j.asztal, self.adu))
        kint = frozenset(l.rang for l in j.kint(self.adu))
        v1, v2 = kovetkezo_ules(j.felvevo, 1), kovetkezo_ules(j.felvevo, 3)
        ures = list(szabad_helyek(j.lapok, v1, v2))
        ax, ay = self._atm_nyers(self.adu)
        hivas = None if ax is None else ("X" if u == j.felvevo else "Y")
        ertek = []
        latott = set()
        for l in sorted(adu_l, key=lambda x: x.rang):
            X2 = X - {l.rang} if u == j.felvevo else X
            Y2 = Y - {l.rang} if u == j.asztal else Y
            if (X2, Y2) in latott:
                continue
            latott.add((X2, Y2))
            try:
                p = SzinPolitika(X2, Y2, kint, ures[0], ures[1], pol.k - 1, pol.keret, True, 0, 0,
                                 ax, ay, hivas, pol.f.kerul).p
            except Exception:                                # noqa: BLE001
                return None
            ertek.append((round(p, 6), l))
        if not ertek:
            return None
        legjobb = max(p for p, _ in ertek)
        alap_p = next((p for p, l in ertek if l == alap), None)
        if alap_p is not None and alap_p >= legjobb - 1e-6:
            return None
        l = next(l for p, l in ertek if p >= legjobb - 1e-6)
        return l, (f"lop: {l} — az adukezelés szerint (a kiaduzás esélye {legjobb:.0%}, "
                   f"a {alap}-vel {alap_p if alap_p is not None else 0:.0%})")

    def _lopo_lap(self, adu_l: list[Lap], utes: list) -> Lap:
        """A lopó adu: ha utánunk még védő jön (felüllophat), annyira magasan lopunk, hogy
        csak a „természetes” aduütései (a mi legnagyobb adunk fölötti lapjai) üthessék
        felül — azok úgyis ütnek (BM A-2 #5: ♥QJ98-ból a ♥8-cal lopva Nyugat a ♥10-zel
        felüllopott; a ♥J-vel csak az ász üthetett volna, az pedig amúgy is ütés)."""
        adu_l = sorted(adu_l, key=lambda l: l.rang)
        if SZABALY["MAGAS_KERESZT_LOPO"] and len(utes) < 3 and any(
                e.el and e.p.sema.azon == "MAGAS_KERESZTLOPAS" for e in self.egysegek):
            # MAGAS_KERESZT_LOPO: a magas keresztlopásban a legkisebb MAGAS aduval lopunk
            # (nagyobb a védők nem-kiadó aduinál) — a kicsi (♠5) nem lop
            mi_max = max(l.rang for x in self._mi_kezek() for l in self.j.szin(x, self.adu))
            kint = [l.rang for l in self.j.kint(self.adu) if l.rang < mi_max]
            jo = [l for l in adu_l if not kint or l.rang > max(kint)]
            if jo:
                return jo[0]
        pr = self._adu_parok()
        if pr is not None and pr[0] == self.j.soron():
            l = self._adu_atmenet_lopo(adu_l, utes, pr)
            if l is not None:
                return l
        if len(utes) >= 3 or not SZABALY["MAGAS_LOPAS"]:
            return adu_l[0]
        j = self.j
        hivott = utes[0][1].szin
        hatra = [x for x in self._hatra(utes) if not j.mi(x) and not self._mutatott_hiany(x, self.adu)]
        # (a) a hátralévő védő már kimutatott a színből: biztos veszély
        kimutatott = any(self._mutatott_hiany(x, hivott) for x in hatra)
        # (b) NAGY VALÓSZÍNŰSÉGGEL üres a színben (a licit, az indulás és a lapszámolás
        # szerint): legalább FELULLOPAS_KUSZOB esély
        if not kimutatott and max((self._ures_esely(x, hivott) for x in hatra), default=0.0) < FELULLOPAS_KUSZOB:
            return adu_l[0]
        # asztalfordításnál a hosszú adus kéz nagy adui a kiaduzáshoz kellenek: csak a
        # tényleges kimutatás (biztos felüllopás-veszély) ér meg egy nagy adut (BM A-6 #2)
        if not kimutatott and self.folyo is not None and \
                self.folyo[0].p.sema.azon == "ASZTALFORDITAS":
            return adu_l[0]
        mi_max = max(l.rang for u in self._mi_kezek() for l in j.szin(u, self.adu))
        kint = [l.rang for l in j.kint(self.adu) if l.rang < mi_max]
        if not kint:
            return adu_l[0]
        hatar = max(kint)
        jo = [l for l in adu_l if l.rang > hatar]
        if jo and SZABALY["MAGAS_LOPAS_LEGNAGYOBB"]:
            # „magasan” = a lehető legnagyobb adu, amely még nem ad a védőknek plusz adu
            # ütést (a szerkesztő, 2026-12-09, a 96. tábla)
            mieink = [l.rang for x in self._mi_kezek() for l in j.szin(x, self.adu)]
            kint_r = [l.rang for l in j.kint(self.adu)]
            elotte = _adu_vesztok(mieink, kint_r)
            biztos = [l for l in jo if _adu_vesztok([r for r in mieink if r != l.rang], kint_r) <= elotte]
            if biztos:
                return biztos[-1]
        return jo[0] if jo else adu_l[0]

    def _adu_atmenet_lopo(self, adu_l: list[Lap], utes: list, pr) -> Lap | None:
        """ADU_ATMENET, a lopó adu (a szerkesztő, 2026-12-14): a párokon kívüli aduval
        lopunk. „Elég nagy” az az adu, amely minden kint lévő adunál nagyobb (nem lopható
        felül). Ha az elég nagyokból legalább annyi van, ahány lopás még hátravan, a
        legkisebb elég naggyal; ha nincs elég, előbb a legnagyobb nem elég naggyal — a
        későbbi lopásnál nagyobb a felüllopás kockázata, a kicsivel mielőbb lopjunk.
        Ha utánunk már nem jön védő, a legkisebb páron kívüli aduval."""
        parban = {l for par in pr[2] for l in par}
        jelolt = [l for l in adu_l if l not in parban]
        if not jelolt:
            return None
        if len(utes) >= 3:
            return jelolt[0]
        kint = max((l.rang for l in self.j.kint(self.adu)), default=0)
        eleg = [l for l in jelolt if l.rang > kint]
        kevés = [l for l in jelolt if l.rang <= kint]
        hivott = utes[0][1].szin
        hatra = [x for x in self._hatra(utes) if not self.j.mi(x) and not self._mutatott_hiany(x, self.adu)]
        veszely = any(self._mutatott_hiany(x, hivott) for x in hatra) or \
            max((self._ures_esely(x, hivott) for x in hatra), default=0.0) >= FELULLOPAS_KUSZOB
        if eleg and (veszely or len(eleg) >= pr[3] or not kevés):
            return eleg[0]
        return kevés[-1] if kevés else None

    def _ures_esely(self, v: str, sz: str) -> float:
        """Annak esélye, hogy a `v` védő most üres a `sz` színben. A lépéskérésnél a licit
        és az indulás szerint sorsolt világokból (azok aránya, ahol v-nél már nincs a
        színből); egyébként (és ha kevés a világ) a lapszámolásból (_rovid_esely)."""
        if self._mutatott_hiany(v, sz) or not self.j.kint(sz):
            return 1.0
        vl = self.vilag_fv(len(self.j.lapok)) if self.vilag_fv is not None else None
        if vl and len(vl) >= 10:
            jatszott = {l for u, l in self.j.lapok if u == v}
            ures = sum(1 for w in vl
                       if not any(l.szin == sz and l not in jatszott for l in w.kezek[v].lapok))
            return ures / len(vl)
        return self._rovid_esely(v, sz, 1)

    def _lejatszott_kovetesek(self):
        """(ki, mit tett, az ütés első lapja) a lement lapokra — a kimutatások ebből."""
        L = self.j.lapok
        ki = []
        for i in range(0, len(L), 4):
            ut = L[i:i + 4]
            for u_, l_ in ut[1:]:
                ki.append((u_, l_, ut[0]))
        return ki

    def _dobhato_veszto(self, u: str, fogl: set[Lap]) -> Lap | None:
        """Egy vesztő, amelyet dobhatunk: nem foglalt, nem nyerő, nem adu, és olyan
        színből, amelyben a partnernek sincs nyerője, ami fedné."""
        j = self.j

        def veszto_szin(sz):
            # valódi vesztő csak ott van, ahol a kéz lapjai többen vannak, mint a két
            # kezünk nyerői (♣A32 / ♣KQ4: a kis treffek nem vesztők — azok az asztal
            # átmenetei; BM A-2 #5)
            ny = sum(1 for k_ in (j.felvevo, j.asztal) for l in j.szin(k_, sz) if self._nyero(l))
            return len(j.szin(u, sz)) > ny
        jelolt = [l for l in j.kezek[u] if l not in fogl and not self._nyero(l) and l.szin != self.adu
                  and veszto_szin(l.szin)]
        if not jelolt:
            return None
        return self._dobas(u, fogl) if self._dobas(u, fogl) in jelolt else jelolt[0]

    def _hatra(self, utes) -> list[str]:
        """Akik még tesznek ebbe az ütésbe (a sorrendben)."""
        utolso = utes[-1][0]
        return [kovetkezo_ules(utolso, i) for i in range(1, 4 - len(utes) + 1)]

    def _legkisebb(self, lapok: list[Lap], fogl: set[Lap]) -> Lap:
        szabad = [l for l in lapok if l not in fogl]
        return (szabad or lapok)[0]

    def _kiengedes(self, u: str, sz: str, van: list[Lap], utes: list):
        """KIENGEDES (a szerkesztő, 2026-11-24, 3NT ♠D indul): a védő hívására kicsit
        teszünk, „addig engedhetjük ki, ameddig a veszélyes színben van megfelelő
        fogásunk” — és amíg a kiadás belefér a keretbe (a többi szín biztos kiadásaival
        együtt), legfeljebb annyiszor, ahányszor a hetes szabály mondja (7 − a két kezünk
        lapjai a színben). Szanban; ha a színben egyetlen fogásunk van (a kint lévő lapok
        fölötti lapunk), és a partnerünk lapja (ha utánunk jön) sem üt. Visszaad: (lap,
        indok) vagy None."""
        if not SZABALY["KIENGEDES"] or self.adu or self.cel is None:
            return None
        j = self.j
        P = j.partner(u)
        kint = j.kint(sz)
        kmax = max((l.rang for l in kint), default=0)
        # a már tett védőlapok is: a hívott lap a legnagyobb kint lévő lap lehet
        vmax = max([kmax] + [l.rang for x, l in utes if not j.mi(x) and l.szin == sz])
        mi = list(van) + list(j.szin(P, sz))
        fogas = [l for l in mi if l.rang > vmax]
        if len(fogas) != 1:
            return None
        # Bath-helyzet (a szerkesztő, 2026-11-24): az indított figura fölötti lap és a kint lévő
        # párja (a közvetlenül alatta lévő lap) alatti lap is nálunk van (ÁB4 a K-ra) — a
        # kihagyás a színt is blokkolja; ez a BATH séma (és a terv neve) dolga, nem a kiengedésé
        hivott_lap = utes[0][1]
        el = sorted({l.rang for l in kint} | {l.rang for l in mi} | {hivott_lap.rang}, reverse=True)
        mi_r, kint_r = {l.rang for l in mi}, {l.rang for l in kint}
        i = el.index(hivott_lap.rang)
        if i > 0 and el[i - 1] in mi_r and i + 2 < len(el) and el[i + 1] in kint_r and el[i + 2] in mi_r:
            return None
        # a hetes szabály: a két kezünk eredeti lapjai a színben
        eredeti = len(mi) + sum(1 for x, l in j.lapok if j.mi(x) and l.szin == sz)
        kiengedve = 0
        for i in range(0, len(j.lapok) - len(utes), 4):
            t = j.lapok[i:i + 4]
            if t and t[0][1].szin == sz and not j.mi(t[0][0]) and not j.mi(j.nyertes(t)[0]):
                kiengedve += 1
        if kiengedve >= max(0, 7 - eredeti):
            return None
        # a keret: a hátralévő megengedett kiadás, mínusz a többi szín biztos kiadása
        biztos_mas = 0
        for s_ in "SHDC":
            if s_ == sz:
                continue
            km = max((l.rang for l in j.kint(s_)), default=0)
            mm = max((l.rang for k_ in (j.felvevo, j.asztal) for l in j.szin(k_, s_)), default=0)
            if km > mm and (j.szin(j.felvevo, s_) or j.szin(j.asztal, s_)):
                biztos_mas += 1
        if self._tartalek() - biztos_mas < 1:
            return None
        # a partner utánunk jön, és ő tartja a fogást: ő dönt (mi kicsit teszünk)
        l = min(van, key=lambda x: x.rang)
        if l in fogas:
            return None
        return l, (f"kiengedés: {l} — a fogás ({fogas[0]}) megmarad, a kiadás belefér a keretbe "
                   f"({kiengedve + 1}. kiengedés a színben)")

    def _sorrend_lap(self, u: str, sz: str, alap: Lap) -> Lap | None:
        """LEHIVAS_SORREND: a szín begyűjtésekor (mindkét kezünkben van a színből) az a lap,
        amelyikkel a legnagyobb eséllyel visszük a szín minden ütését megszakítás nélkül —
        ha jobb az `alap` lapnál. ♣ÁK87 / ♣D65432, 2–1: Á, K, 8, és a 7-est a D üti át."""
        if not SZABALY["LEHIVAS_SORREND"]:
            return None
        from .tervfogas import lehivas_lap
        j = self.j
        P = j.partner(u)
        utes = j.aktualis()
        sajat = j.szin(u, sz)
        if not sajat or (not j.szin(P, sz) and not any(x == P and l.szin == sz for x, l in utes)):
            return None
        X = frozenset(l.rang for l in j.szin(j.felvevo, sz))
        Y = frozenset(l.rang for l in j.szin(j.asztal, sz))
        kint = frozenset(l.rang for l in j.kint(sz))
        hivo_u = utes[0][0] if utes else u
        hivo = "X" if hivo_u == j.felvevo else ("Y" if hivo_u == j.asztal else None)
        if hivo is None:
            return None
        tett = tuple(l.rang if l.szin == sz else None for _, l in utes)
        tett_mi = sum(1 for x, l in utes if j.mi(x) and l.szin == sz)
        k = max(len(X) + sum(1 for x, l in utes if x == j.felvevo and l.szin == sz),
                len(Y) + sum(1 for x, l in utes if x == j.asztal and l.szin == sz))
        v1, v2 = kovetkezo_ules(j.felvevo, 1), kovetkezo_ules(j.felvevo, 3)
        ures = szabad_helyek(j.lapok, v1, v2)
        try:
            c, p, ert = lehivas_lap(X, Y, kint, ures[0], ures[1], hivo, tett, k)
        except Exception:                                        # noqa: BLE001
            return None
        if c is None or p <= ert.get(alap.rang, 0.0) + 1e-9 or p < 0.5:
            return None
        return next(l for l in sajat if l.rang == c)

    def _blokkolo(self, u: str) -> Lap | None:
        """DEBLOKK_DOBAS (a szerkesztő, 2026-11-24): „ha a rövidebb kéz valamelyik színe
        BLOKKOLÓ LAPOT tartalmaz, ami a szín lehívását megakadályozza, mivel a hosszú kéz
        lapjai beragadnak, akkor a blokkoló lapot el kell dobni.” 3NT, ♣ÁK87 / ♣D65432: a
        ♣8 / ♣7 a kéz kis treffjei fölött van — a ♠Á-ra (az asztal pikkhiánya után) eldobjuk."""
        if not SZABALY["DEBLOKK_DOBAS"]:
            return None
        from .tervfogas import blokkolo_lap
        j = self.j
        P = j.partner(u)
        v1, v2 = kovetkezo_ules(j.felvevo, 1), kovetkezo_ules(j.felvevo, 3)
        ures = szabad_helyek(j.lapok, v1, v2)
        for sz in "SHDC":
            if sz == self.adu:
                continue
            sajat, part = j.szin(u, sz), j.szin(P, sz)
            if not sajat or len(part) <= len(sajat):
                continue
            X = frozenset(l.rang for l in j.szin(j.felvevo, sz))
            Y = frozenset(l.rang for l in j.szin(j.asztal, sz))
            kint = frozenset(l.rang for l in j.kint(sz))
            r = blokkolo_lap(X, Y, kint, ures[0], ures[1], "X" if u == j.felvevo else "Y")
            if r is not None:
                return next(l for l in sajat if l.rang == r)
        return None

    def _dobas(self, u: str, fogl: set[Lap]) -> Lap:
        """Dobás: az elvlista szerint (DOBAS_KIZAROLAGOS, DOBAS_SZEMPONTOK; az audit 4.2,
        2026-12-11 — a 40 partis mérésen 6 döntésben tért el a régi ágaktól, mind
        DD-egyenlő; a régi ágak törölve)."""
        return self._dobas_elvlista(u, fogl)

    # --- DOBAS_ELVLISTA ---------------------------------------------------------------

    def _dobas_elvlista(self, u: str, fogl: set[Lap]) -> Lap:
        """DOBAS_ELVLISTA: a dobás a DOBAS_KIZAROLAGOS és a DOBAS_SZEMPONTOK sorrendjében.
        Az ok (a döntő elv szövege) a `_utolso_dobas_szoveg`-be kerül."""
        j = self.j
        kez = list(j.kezek[u])
        self._utolso_dobas_ok = None
        self._utolso_dobas_szoveg = None
        ctx = {"u": u, "fogl": fogl, "koltseg": self._dobas_koltseg(u)}
        for nev, kapcsolo, szoveg in DOBAS_KIZAROLAGOS:
            if kapcsolo and not SZABALY[kapcsolo]:
                continue
            l = getattr(self, "_dk_" + nev.lower())(ctx)
            if l is not None:
                self._utolso_dobas_ok = nev.lower() if nev == "DEBLOKK" else nev
                self._utolso_dobas_szoveg = szoveg
                return l
        fvek = []
        for nev, kapcsolo, szoveg in DOBAS_SZEMPONTOK:
            if kapcsolo and not SZABALY[kapcsolo]:
                continue
            f = getattr(self, "_ds_" + nev.lower())(ctx)
            if f is not None:
                fvek.append((nev, szoveg, f))
        kulcs = {l: tuple(f(l) for _, _, f in fvek) for l in kez}
        # (ÁLLÁSBANK, 2026-12-13, a 4V01 #1 23. lapja) teljes egyenlőségnél (♦3 / ♣3) a döntés
        # eddig a halmaz bejárási sorrendjén múlt, az pedig folyamatonként más (PYTHONHASHSEED):
        # rögzített színsorrend dönt
        rend = sorted(kez, key=lambda l: kulcs[l] + ("SHDC".index(l.szin),))
        l = rend[0]
        if len(rend) > 1:
            # az ok a legjobb más színű lappal szemben (ha van): miért nem abból a színből
            m = next((x for x in rend[1:] if x.szin != l.szin), rend[1])
            k1, k2 = kulcs[l], kulcs[m]
            i = next((i for i in range(len(k1)) if k1[i] != k2[i]), None)
            if i is not None:
                self._utolso_dobas_ok = fvek[i][0]
                szoveg = fvek[i][1]
                if fvek[i][0] == "SEMA_AR" and k1[i] > 0:
                    # (a 115. tábla) a lap is feladott sémát — csak a legkevesebbet
                    szoveg = f"a legkevesebb sémát adja fel (ára {k1[i]:.2f}; a {m}: {k2[i]:.2f})"
                    self._utolso_dobas_szoveg = szoveg
                else:
                    self._utolso_dobas_szoveg = f"{szoveg} (a {m} helyett)"
        return l

    # kizárólagos elvek: lap vagy None

    def _dk_deblokk(self, ctx) -> Lap | None:
        return self._blokkolo(ctx["u"])

    def _dk_figurapar_fed(self, ctx) -> Lap | None:
        j, u = self.j, ctx["u"]
        fp = next((e for e in self.egysegek if e.el and e.p.sema.azon == "FIGURAPAR_IMPASSZ_LOPIMPASSZ"
                   and e.ag == "fed" and e.p.szerepek.get("VK") == u and j.szin(u, e.p.szin)), None)
        return min(j.szin(u, fp.p.szin), key=lambda l: l.rang) if fp is not None else None

    def _dk_terv_dobasszin(self, ctx) -> Lap | None:
        j, u, fogl = self.j, ctx["u"], ctx["fogl"]
        cel = next((e.p.szerepek.get("CELSZIN") for e in self.egysegek
                    if e.el and e.kor() is not None and e.p.szerepek.get("CELSZIN")
                    and e.p.szerepek.get("DK") == u), None)
        if not cel:
            P_ = j.partner(u)
            cel = next((e.p.szin for e in self.egysegek
                        if e.el and e.p.sema.azon == "BEDOBAS"
                        and len(j.szin(u, e.p.szin)) > len(j.szin(P_, e.p.szin))), None)
        if not cel:
            return None
        return min(j.kezek[u], key=lambda l: (self._nyero(l), l in fogl, l.szin != cel,
                                              l.szin == self.adu, l.rang))

    def _dk_lophato_nyero(self, ctx) -> Lap | None:
        j, u, fogl, koltseg = self.j, ctx["u"], ctx["fogl"], ctx["koltseg"]
        lophato = self._lophato_lapok() & set(j.kezek[u])
        if lophato and SZABALY["SEMA_LAP_VEDES"]:
            vedett = {l for l in lophato & fogl if self._elerheto(u, l)}
            if vedett and any(self._dobas_ar(x, koltseg, lophato) <= 1
                              for x in j.kezek[u] if x not in vedett):
                lophato -= vedett
        return min(lophato, key=lambda l: l.rang) if lophato else None

    # pontozó szempontok: lap → érték (kisebb = előbb dobjuk), vagy None (itt nem él)

    def _ds_nyero(self, ctx):
        return self._nyero

    def _ds_adu(self, ctx):
        return (lambda l: l.szin == self.adu) if self.adu else None

    def _ds_sema_ar(self, ctx):
        if not getattr(self, "semak_vedes", None):
            return None
        ar = self._sema_ar(ctx["u"], ctx["koltseg"])
        return lambda l: ar(l)[0]

    def _ds_jelolt_ertek(self, ctx):
        if SZABALY["SEMA_MEGORZES"] and getattr(self, "semak_vedes", None):
            return None                       # a SEMA_MEGORZES váltja fel
        if not getattr(self, "jeloltek_vedes", None):
            return None
        jv = self._jelolt_ertek(ctx["u"], ctx["koltseg"])
        return lambda l: -jv(l)

    def _ds_veszto_csokkentes(self, ctx):
        if not self.adu:
            return None
        u = ctx["u"]
        igeny = {sz: self._veszto_csokkentes_igeny(u, sz) for sz in "SHDC"}
        # a terv foglalt lapjai (pl. a vetkőztető beszorítás ♦K52-je) nem a vesztőcsökkentés
        # szerint mennek: azokat a FOGLALT szempont kíméli (a 91. tábla teszt: 9 → 8)
        fogl = self._foglalt()
        return lambda l: 99 if l in fogl else igeny[l.szin]

    def _veszto_csokkentes_igeny(self, u: str, sz: str) -> int:
        """VESZTO_CSOKKENTO_DOBAS (a szerkesztő, 2026-12-16, 4E01 #12): hány dobás kell még
        `u` kezéből `sz`-ből, hogy a szín vesztője (a két kezünk együtt, a lopással
        számolva) eggyel csökkenjen: 1 — ez a dobás csökkent; 2 — az első lépés; 99 —
        dobással nem csökken; 100 — a dobás növeli. Vesztők: t a felső lapjaink (minden
        kint lévő fölött), r / h a rövidebb / hosszabb kéz hossza: max(0, r - t), és ha a
        rövidebb kéz üres, a hosszabb kéz további körei, amelyeket a felső lapok nem
        visznek — kivéve, ha a rövidebb kézben van adu (lopja). A ♦7654 a ♦ÁK2 ellen: 1
        vesztő, két dobás után 0 (2); a ♣B654 a ♣Á ellen: 0 vesztő, amíg van adu (99)."""
        j = self.j
        if sz == self.adu:
            return 99
        P = j.partner(u)
        kint = j.kint(sz)
        km = max((l.rang for l in kint), default=0)
        t = sum(1 for k_ in (u, P) for l in j.szin(k_, sz) if l.rang > km)
        x, y = len(j.szin(u, sz)), len(j.szin(P, sz))
        lop = {k_: bool(self.adu and j.szin(k_, self.adu)) for k_ in (u, P)}

        def v(x_, y_):
            r, h = min(x_, y_), max(x_, y_)
            n = max(0, r - t)
            if r < h:
                rovid = u if x_ < y_ else P
                if not lop[rovid]:
                    n += max(0, h - max(r, t))
            return n

        alap = v(x, y)
        if x and v(x - 1, y) > alap:
            return 100
        for n in range(1, x + 1):
            if v(x - n, y) < alap:
                return n
        return 99

    def _ds_koltseg(self, ctx):
        # (csak színfelvételben: szanban a hosszúsági ütéshez beütés is kell)
        return ctx["koltseg"] if self.adu else None

    def _ds_kemeny(self, ctx):
        if not self.adu:
            return None
        kemeny = self._foglalt_kemeny()
        return lambda l: l in kemeny

    def _ds_foglalt(self, ctx):
        fogl = ctx["fogl"]
        return lambda l: l in fogl

    def _ds_vesztok(self, ctx):
        j, u = self.j, ctx["u"]
        v = {}
        for sz in "SHDC":
            ny = sum(1 for k_ in (j.felvevo, j.asztal) for l in j.szin(k_, sz) if self._nyero(l))
            v[sz] = -max(0, len(j.szin(u, sz)) - ny)
        return lambda l: v[l.szin]

    def _ds_hossz(self, ctx):
        j, u = self.j, ctx["u"]
        h = {sz: -len(j.szin(u, sz)) for sz in "SHDC"}
        return lambda l: h[l.szin]

    def _ds_rang(self, ctx):
        return lambda l: l.rang

    def _sema_ar(self, u: str, koltseg):
        """SEMA_MEGORZES (a szerkesztő, 2026-12-11, a 110. tábla): a dobás ára az, amit
        feladunk — előbb az a dobás, amely egyik sémát sem adja fel, közülük a legkisebb
        színveszteségű; ha nincs ilyen, a legkisebb ár.
        - Séma elvesztése: a lap a séma szerepének lapja (a kvázi nagy lap és kísérője, a
          szöktetés figurája és kísérője), vagy a séma színében a kéz kevesebb lappal
          maradna, mint ahány köre még van (pl. a ♣ ejtés: ♣Á, D, K, 10 — a 4. treff is kell).
          Ára: a legjobb erre a sémára épülő jelölt terv esélye.
        - Elemzős színkezelés: nem vész el, csak gyengül — ára a szín várható
          ütésvesztesége (DOBAS_POTENCIAL); ez a második szempont.
        Vissza: lap → (a feladott sémák ára, a szín várható vesztesége)."""
        j = self.j
        semak = self.semak_vedes
        elemzo_szinek = {s["szin"] for s in semak if s["elemzo"]}
        tar: dict = {}

        def ar(l):
            if l in tar:
                return tar[l]
            vesz = 0.0
            kez = j.szin(u, l.szin)
            jatszott_u = {x for uu, x in j.lapok if uu == u}
            for s in semak:
                if s["elemzo"] or l.szin != s["szin"]:
                    continue
                # SEMA_KISERO (a 111. tábla): a séma a kéz lapjaiból a színben ennyit igényel:
                # a szerepei lapjait (a már lejátszottakat is — a kísérő bármelyik kis lap
                # lehet: a ♦6 a ♦K alá ment, a ♦8 lett a kísérő), és a köreihez követő lapot
                szerep = {x for x in s["lapok"] if x.szin == l.szin and (x in kez or x in jatszott_u)}
                kell = min(len(kez), max(len(szerep), s["korok"]))
                if len(kez) - 1 < kell:
                    vesz += s["esely"]
                    continue
                # a pótolhatatlan szereplap: nagyobb a kéz minden nem-szereplapjánál (a
                # figura, a kvázi nagy lap; a kísérő kis lap pótolható)
                mas = [x for x in kez if x not in szerep and x != l]
                if l in szerep and all(l.rang > x.rang for x in mas):
                    vesz += s["esely"]
            tar[l] = (round(vesz, 3), round(koltseg(l), 3) if l.szin in elemzo_szinek else 0.0)
            return tar[l]
        return ar

    def _jelolt_ertek(self, u: str, koltseg):
        """JELOLT_VEDES (a szerkesztő, 2026-12-11, a 107/108. tábla): a dobás értéke a
        legjobb olyan jelölt terv esélye, amely a dobás után is ép marad — a tervek csak az
        esélyük szerint rangsorolódnak, a választott sem elsőbbségi. Egy jelölt (esély,
        lapok, színek): a lapok a sémaegységei szerepeinek lapjai (pl. a kvázi nagy lap és a
        kísérője, a szöktetés figurája és kísérője); a színek az elemzős színkezeléseié —
        ott a lap akkor kell, ha a szín ütést veszít nélküle (DOBAS_POTENCIAL). Ha nincs
        jelöltlista: minden lap értéke 0 (a régi sorrend)."""
        jl = getattr(self, "jeloltek_vedes", None)
        if not SZABALY["JELOLT_VEDES"] or not jl:
            return lambda l: 0.0
        tar: dict = {}

        def kell_a_szinnek(l):
            if l not in tar:
                tar[l] = koltseg(l) > 0
            return tar[l]

        def ertek(l):
            return round(max((e for e, lapok, szinek in jl
                              if l not in lapok and not (l.szin in szinek and kell_a_szinnek(l))),
                             default=0.0), 3)
        return ertek

    def _kvazi_kovetes(self, u: str, utes, hivott: str, van: list) -> tuple[Lap, str] | None:
        """KVAZI_NAGY_LAP, 2. lépés (a szerkesztő, 2026-12-10): a védők a kvázi nagy lap (KN)
        színét hívják.
        - A kint lévő nagyobb lap (MAGAS) az ütésben van: KN keze a kísérőt (a legkisebbet)
          teszi; a színből üres, adus partner lopás helyett vesztőt dob (vesztőre vesztő) —
          KN kimagaslik.
        - Kis lapot hívtak, és KN keze a második: ha MAGAS a hívónál feltételezhető, KN üt
          (a másik kézből dobunk); ha a másik védőnél, kicsit teszünk (a partner, ha MAGAS
          lejön, vesztőt dob rá)."""
        j = self.j
        for e in self._aktiv():
            if e.p.sema.azon != "KVAZI_NAGY_LAP" or e.p.szin != hivott or not e.p.korok:
                continue
            KN = e.p.korok[0].lap
            X = j_keze(j, KN) if KN is not None else None
            if X is None:
                continue
            magas = [l for l in j.kint(hivott) if l.rang > KN.rang]
            lent = [l for _, l in utes]
            magas_lent = [l for l in lent if l.szin == hivott and l.rang > KN.rang and l not in j.kezek[X]]
            if len(magas) + len(magas_lent) != 1:
                continue
            if u == X and van:
                kicsik = sorted((l for l in van if l != KN), key=lambda l: l.rang)
                if magas_lent:
                    return (kicsik[0] if kicsik else KN), f"kvázi nagy lap: a {magas_lent[0]} alá kicsi, a {KN} kimagaslik"
                if len(utes) == 1:
                    p = self._lap_helye(magas[0], utes[0][0])
                    if p >= 0.5 or not kicsik:
                        return KN, f"kvázi nagy lap: a {magas[0]} a hívónál ({p:.0%}): {KN} üt"
                    return kicsik[0], f"kvázi nagy lap: a {magas[0]} a másik védőnél ({1 - p:.0%}): kicsi"
                return None
            if u == j.partner(X) and not van and self.adu and magas_lent:
                nyu, nyl = j.nyertes(utes)
                if not j.mi(nyu) and nyl in magas_lent:
                    d = self._vesztore_dob(u)
                    if d is not None and not self._nyero(d):
                        return d, f"vesztőre vesztő: a {magas_lent[0]} üt, a {KN} kimagaslik: {d}"
        return None

    def _lap_helye(self, lap: Lap, v: str) -> float:
        """Annak esélye, hogy a kint lévő `lap` a `v` védőnél van: a sorsolt világokból (a
        licit és az indulás szerint); ha nincs elég világ, 0,5."""
        vl = self.vilag_fv(len(self.j.lapok)) if self.vilag_fv is not None else None
        if vl and len(vl) >= 10:
            return sum(1 for w in vl if lap in w.kezek[v].lapok) / len(vl)
        return 0.5

    def _vk_el(self, u: str, sz: str) -> bool:
        """Van-e a tervben élő VESZTOCSERES_KIMAGASITAS / DOBOHELY_VARAS egység az `sz`
        színben, amelyben `u` a dobó kéz, és a partner dobóhelye még megvan."""
        j = self.j
        for e in self.egysegek:
            if not e.el or e.p.szin != sz or e.p.sema.azon not in ("VESZTOCSERES_KIMAGASITAS",
                                                                      "DOBOHELY_VARAS"):
                continue
            if e.p.szerepek.get("H") != u:
                continue
            P = j.partner(u)
            if any(l in j.kezek[P] for l in e.p.hasznal):
                return True
        return False

    def _vesztore_dob(self, u: str) -> Lap | None:
        """VESZTORE_ADU: a védő hívására (amelyből a kéz üres) lopás helyett dobott lap —
        nem adu; a legkevésbé értékes: nem nyerő, a színe ütéseit nem csökkenti, és a
        terv foglalásait kíméli. Ha a kéz követni tud, vagy csak adut tart: None (a
        szokásos döntés)."""
        j = self.j
        utes = j.aktualis()
        if not utes or j.szin(u, utes[0][1].szin):
            return None
        jelolt = [l for l in j.kezek[u] if l.szin != self.adu]
        if not jelolt:
            return None
        fogl = self._foglalt()
        kemeny = self._foglalt_kemeny()
        koltseg = self._dobas_koltseg(u)
        hossz = {sz: len(j.szin(u, sz)) for sz in "SHDC"}
        vcs = {sz: (self._veszto_csokkentes_igeny(u, sz) if SZABALY["VESZTO_CSOKKENTO_DOBAS"] else 0)
               for sz in "SHDC"}
        return min(jelolt, key=lambda l: (self._nyero(l), l in kemeny, 99 if l in fogl else vcs[l.szin],
                                          koltseg(l), l in fogl,
                                          -hossz[l.szin], l.rang))

    def _dobas_ar(self, l: Lap, koltseg, lophato: set) -> float:
        """SEMA_LAP_VEDES: hány ütésbe kerül `l` eldobása — az adu és a (nem ellopható) nyerő
        egy ütés, a többi a színe várható vesztesége (DOBAS_POTENCIAL)."""
        if l.szin == self.adu or (self._nyero(l) and l not in lophato):
            return max(1.0, koltseg(l))
        return koltseg(l)

    def _elerheto(self, u: str, l: Lap) -> bool:
        """SEMA_LAP_VEDES: `l` (az `u` kézben) lehívható-e még — a partner hívhatja a színét,
        vagy `u`-nak van beütése: nyerő egy olyan színben, amelyben a partnernek van lapja,
        vagy adu, és a partner olyan színt hívhat, amelyből `u` üres."""
        j, adu = self.j, self.adu
        P = j.partner(u)
        if j.szin(P, l.szin):
            return True
        for sz in "SHDC":
            if sz == l.szin or not j.szin(P, sz):
                continue
            if sz != adu and any(self._nyero(x) for x in j.szin(u, sz)):
                return True
            if adu and sz != adu and j.szin(u, adu) and not j.szin(u, sz):
                return True
        return False

    def _dobas_koltseg(self, u: str):
        """DOBAS_POTENCIAL: lapról lapra, hány ütést veszít a színe, ha eldobjuk
        (tervfogas.dobas_koltseg; kikapcsolva mindig 0)."""
        if not SZABALY["DOBAS_POTENCIAL"]:
            return lambda l: 0
        from .tervfogas import dobas_koltseg
        j = self.j
        P = j.partner(u)
        tar: dict = {}
        # a védők ismeretlen lapjainak száma (a felvevő ennyit lát: 13 − a tett lapjaik)
        v1, v2 = kovetkezo_ules(j.felvevo, 1), kovetkezo_ules(j.felvevo, 3)
        n = tuple(13 - sum(1 for x, _ in j.lapok if x == v) for v in (v1, v2))

        def f(l: Lap) -> int:
            if l.szin == self.adu:
                return 0                         # az adu értéke a lopás, nem a potenciál
            if l not in tar:
                tar[l] = round(dobas_koltseg(j.szin(u, l.szin), j.szin(P, l.szin), j.kint(l.szin), l,
                                             *n), 2)
            return tar[l]
        return f


@dataclass
class Jelolt:
    """Egy lehetséges körünk: a hívott lap, az ára (az alapsorrend), a partner
    teendője, és ha egy egység köre, akkor melyiké."""
    lap: Lap
    ar: float
    leiras: str
    szandek: dict = field(default_factory=dict)
    folyo: tuple | None = None


# a dobóhely / kimagasodó lap köre addig vár, amíg a lap magas nem lesz
VARO_SEMAK = ("DOBOHELY_VARAS", "KVAZI_NAGY_LAP")


def _adu_vesztok(mieink: list, kint: list) -> int:
    """A védők adu ütései (becslés a rangokból): a kint lévő lap ütés, ha a nála nagyobb
    lapjaink kevesebben vannak, mint a kint lévő, nála nem kisebb lapok (Kx / Á2: 1)."""
    return sum(1 for c in kint if sum(1 for r in mieink if r > c) < sum(1 for x in kint if x >= c))


def _egyszeru_vedo(j: tj.Jatek, u: str) -> Lap:
    """Egyszerű védő az előrenézéshez: színre ad, a partnerét nem üti felül, ha tud,
    üt a legolcsóbbal; hívásnál a leghosszabb színéből a legkisebbet."""
    utes = j.aktualis()
    lapok = j.kezek[u]
    if not utes:
        hossz = {sz: len(j.szin(u, sz)) for sz in "SHDC"}
        return min(lapok, key=lambda l: (-hossz[l.szin], l.rang))
    hivott = utes[0][1].szin
    nyu, nyl = j.nyertes(utes)
    van = j.szin(u, hivott)
    partner_nyer = not j.mi(nyu)
    if van:
        if partner_nyer:
            return van[0]
        fole = [l for l in van if _ut(l, nyl, j.adu)]
        return fole[0] if fole else van[0]
    if not partner_nyer and j.adu:
        adu_l = [l for l in j.szin(u, j.adu) if _ut(l, nyl, j.adu)]
        if adu_l:
            return adu_l[0]
    hossz = {sz: len(j.szin(u, sz)) for sz in "SHDC"}
    return min(lapok, key=lambda l: (l.szin == j.adu, -hossz[l.szin], l.rang))


def _megtart(l: Lap, van: list[Lap], fogl: set[Lap]) -> str:
    if l in fogl:
        return " (minden lapja foglalt; a legkisebbet adja)"
    if any(x in fogl for x in van):
        return " (a foglalt lapokat megtartja)"
    return ""


def j_keze(j: tj.Jatek, l: Lap) -> str | None:
    for u in (j.felvevo, j.asztal):
        if l in j.kezek[u]:
            return u
    return None


def _ut(l: Lap, nyl: Lap, adu: str | None) -> bool:
    if l.szin == nyl.szin:
        return l.rang > nyl.rang
    return bool(adu) and l.szin == adu and nyl.szin != adu


# --- 3. Lejátszás és értékelés ------------------------------------------------------

@dataclass
class Eredmeny:
    terv: KTerv
    teljesult: int = 0
    n: int = 0
    utesek: int = 0
    naplok: list = field(default_factory=list)
    vilag_siker: dict = field(default_factory=dict)   # világ sorszáma -> teljesült-e (párosításhoz)
    vilag_utes: dict = field(default_factory=dict)    # világ sorszáma -> ütésszám (a várható pontértékhez)
    # TERV_FA: világ sorszáma -> a lapok a tervezés ütésének elejétől (a fa építéséhez)
    vilag_lapok: dict = field(default_factory=dict)

    @property
    def esely(self) -> float:
        return self.teljesult / self.n if self.n else 0.0


def lejatszik(terv: KTerv, vilag, felvevo: str, adu: str | None, lejatszott: list,
              dd_vedo, naplo: list | None = None, cel: int | None = None,
              jatek_ki: list | None = None, kenyszer: list | None = None,
              utes_dontes: dict | None = None, megtart: set | None = None) -> int:
    """Egy világ végigjátszása: mi a terv szerint, a védők a `dd_vedo` szerint.
    `kenyszer`: a terv óta valóban lement lapok — ezek mennek le előbb (a végrehajtó a
    saját lapjait közben meghozza, hogy az egységei a megfigyelés szerint haladjanak).
    `utes_dontes`: a terv döntése a védő hívására tett lapjainkról
    ({index: (kéz, lap vagy KICSI, ok)}, HIVASRA_TETT_LAP)."""
    j = tj.Jatek({u: set(vilag.kezek[u].lapok) for u in "NESW"}, felvevo, adu, lejatszott, tj.Terv(()))
    v = Vegrehajto(terv, j, naplo)
    v.cel = cel
    if utes_dontes:
        v.kenyszer = dict(utes_dontes)
    if megtart:
        v.megtart = set(megtart)
    for u, l in kenyszer or []:
        if j.mi(u):
            if v.lap(u) != l:
                if v.folyo is not None and v.folyo[2] == len(j.lapok):
                    v.folyo = None
                v.szandek = {}
        j.tesz(u, l)
    while len(j.lapok) < 52:
        u = j.soron()
        lap = v.lap(u) if j.mi(u) else dd_vedo(j)
        utes = j.aktualis()
        if lap not in j.kezek[u]:
            lap = min(j.kezek[u], key=lambda l: l.rang)
        if utes:
            van = [l for l in j.kezek[u] if l.szin == utes[0][1].szin]
            if van and lap.szin != utes[0][1].szin:
                if naplo is not None:
                    naplo.append(f"!! szabálytalan lap: {u} {lap}")
                lap = van[0]
        j.tesz(u, lap)
    if jatek_ki is not None:
        jatek_ki.append(j)
    return j.felvevo_utesek()


def ertekel(tervek: list[KTerv], vilagok: list, felvevo: str, kontraktus, lejatszott: list,
            dd_tar: "tj.DDTar") -> list[Eredmeny]:
    adu = None if kontraktus.szin == "NT" else kontraktus.szin
    cel = 6 + kontraktus.szint
    ki = []
    for t in tervek:
        r = Eredmeny(t)
        for i, lo in enumerate(vilagok):
            def dd_vedo(j, i=i, lo=lo):
                return tj._vedo_lap(dd_tar(i, lo, j.lapok))
            n = lejatszik(t, lo, felvevo, adu, lejatszott, dd_vedo, cel=cel)
            r.n += 1
            r.utesek += n
            r.teljesult += n >= cel
        ki.append(r)
    return ki


# PARHUZAMOS_TERV (2026-12-02): a tervek értékelése a világokon több folyamatban.
# `KIBIC_TERV_FOLYAMATOK` (alap: a magok fele, legfeljebb 16; 1 = ki). A folyamatok a
# kérés szálából forkolódnak; a hívás végén (vagy megálláskor) mindig leállnak.
_PAR_TAR: dict = {}
PAR_GYEREK = False
# a többszálú folyamat forkjára a Python figyelmeztet: a gyerekben a szülő zárait
# újakra cseréljük (_par_init), a DDS-zárat ott nem használjuk
import warnings as _warnings
_warnings.filterwarnings("ignore", message=r".*use of fork\(\) may lead to deadlocks.*",
                         category=DeprecationWarning)


def _par_folyamatok(vilag_db: int, terv_db: int) -> int:
    n = os.getenv("KIBIC_TERV_FOLYAMATOK")
    alap = max(1, min(16, (os.cpu_count() or 2) // 2))
    p = max(1, int(n)) if n else alap
    if vilag_db < 2 or vilag_db * terv_db < 4:
        return 1
    # PAR_MEMORIA: egy értékelő folyamat a színkezelő elemzőkkel több GB-ot is elérhet;
    # annyi folyamat indul, amennyi a szabad memóriába belefér (KIBIC_TERV_FOLYAMAT_GB)
    try:
        from . import tervparhuzam as _tp
        gb = float(os.getenv("KIBIC_TERV_FOLYAMAT_GB", "3"))
        p = min(p, max(1, int(_tp.szabad_memoria_gb() // gb)))
    except Exception:                            # noqa: BLE001
        pass
    return min(p, vilag_db)


def _par_init():
    """A forkolt folyamatban a szülő zárai lehetnek foglaltak (más szál tartotta őket a
    fork pillanatában): újakat kapnak."""
    import threading
    from ..solver import dds
    global PAR_GYEREK
    PAR_GYEREK = True                            # a gyerek egyszálú: a szülő DDS-zára nem kell
    from .tervparhuzam import fork_utan
    fork_utan()                                  # ARVA_PORT, FORK_KIMENET (saját stdout/stderr)
    dds.ZAR = threading.RLock()
    if hasattr(dds, "_KESZLET_ZAR"):
        dds._KESZLET_ZAR = threading.Lock()


def _par_vilag(kulcs: int, i: int):
    ts, vilagok, felvevo, adu, lejatszott, dd_tar, cel, utes_dontes, megtart = _PAR_TAR[kulcs]
    w = vilagok[i]

    def dd_vedo(j):
        return tj._vedo_lap(dd_tar(i, w, j.lapok))
    ki = []
    for t in ts:
        jk: list = []
        n = lejatszik(t, w, felvevo, adu, lejatszott, dd_vedo, cel=cel, utes_dontes=utes_dontes,
                      megtart=megtart, jatek_ki=jk)
        ki.append((n, tuple(jk[0].lapok[(len(lejatszott) // 4) * 4:]) if SZABALY["TERV_FA"] and jk else None))
    return i, ki


# KONTROLL_MEGTARTAS (a szerkesztő, 2026-12-03, a 38. tábla): az egyszerű szöktetés (a D
# felé, az Á megmarad) a „felső előbb” (Á, aztán a D felé) és az ejtés (Á a szingli K-ért)
# helyett, ha legfeljebb KONTROLL_TUR-rel gyengébb. A szingli K ejtése kevés (6 kint lévő
# lapnál ~2%), az ára a szín kontrollja és az átmenet; a megtartott Á-val a kudarc után még
# egy másik szín is kipróbálható (kombináció). Feltétel (első közelítés): az Á melletti
# kézben, vagy a partnerében van még lap a színből, hogy az Á később lehívható legyen.
KONTROLL_TUR = float(os.getenv("KIBIC_KONTROLL_TUR", "0.03"))
ELVAGAS_KUSZOB = float(os.getenv("KIBIC_ELVAGAS_KUSZOB", "0.10"))
# MAGAS_LOPAS (finomítva, a szerkesztő, 2026-12-06): a felüllopás veszélye „nagy
# valószínűség”, ha a mögöttünk jövő védő legalább ennyi eséllyel üres a színben
FELULLOPAS_KUSZOB = float(os.getenv("KIBIC_FELULLOPAS_KUSZOB", "0.50"))
# SZOKTETES_ELOKESZITVE: az adukör a lopás előtt már kisebb felülopási eséllyel is (az adu
# a lopó kéz felső adujához megy át, ütést nem ad ki)
ELOK_FELULLOPAS_KUSZOB = float(os.getenv("KIBIC_ELOK_FELULLOPAS_KUSZOB", "0.20"))
# (a kotta már az utolsó lopás elé teszi a felső adukat — alapból ki)
SZABALY_ELOK_ADUKOR = os.getenv("KIBIC_K_ELOK_ADUKOR", "0") != "0"
_KONTROLL_PAR = {"SZOKTETES_FELSO_ELOBB": "SZOKTETES", "EJTES": "SZOKTETES"}


def _kontroll_par(r0, mind: list, vilagok, felvevo: str, lejatszott):
    """Az r0 terv kontrollt megtartó párja (ugyanazok az egységek, a „felső előbb” / az Á-s
    ejtés helyett az egyszerű szöktetés ugyanabban a színben), ha van ilyen jelölt, és az
    Á később lehívható (a két kezünkben együtt legalább két lap a színből)."""
    for i, p in enumerate(r0.terv.lepesek):
        par = _KONTROLL_PAR.get(p.sema.azon)
        if par is None:
            continue
        if p.sema.azon == "EJTES" and not any(l.ertek == "A" for l in p.szerepek.get("FELSO", [])):
            continue
        lement = {l for _, l in lejatszott}
        w = vilagok[0] if vilagok else None
        if w is not None:
            asztal = kovetkezo_ules(felvevo, 2)
            db = sum(1 for u in (felvevo, asztal) for l in w.kezek[u].lapok
                     if l.szin == p.szin and l not in lement)
            if db < 2:
                continue
        for r in mind:
            if r is r0:
                continue
            q = r.terv.lepesek
            if len(q) != len(r0.terv.lepesek) or (q[i].sema.azon, q[i].szin) != (par, p.szin):
                continue
            if all((a.sema.azon, a.szin) == (b.sema.azon, b.szin)
                   for k, (a, b) in enumerate(zip(q, r0.terv.lepesek)) if k != i) \
                    and r.terv.nev.replace(q[i].rovid, "") == r0.terv.nev.replace(p.rovid, ""):
                return r
    return None


# DONTO_SZAKASZ (a szerkesztő, 2026-12-03): a legjobb jelöltek több világot kapnak, és a
# sorrendet párosított összevetés dönti el (ugyanazokon a világokon csak az eltérő világok
# számítanak). Megáll, ha az első elkülönült (nyert − vesztett ≥ 2·√(eltérő) + 1), ha elérte
# a DONTO_MAX világot, vagy ha lejárt az idő. Elkülönülés nélkül döntetlen: a döntetlen-
# szabályok (kontrollmegtartás) döntenek.
DONTO_DB = int(os.getenv("KIBIC_DONTO_DB", "4"))
DONTO_MIN = int(os.getenv("KIBIC_DONTO_MIN", "100"))
DONTO_MAX = int(os.getenv("KIBIC_DONTO_MAX", "300"))
DONTO_BLOKK = int(os.getenv("KIBIC_DONTO_BLOKK", "40"))


def paros(a, b) -> tuple[int, int]:
    """A és B párosítva: (ahol csak A teljesít, ahol csak B) a közös világokon."""
    kozos = a.vilag_siker.keys() & b.vilag_siker.keys()
    ny = sum(1 for i in kozos if a.vilag_siker[i] and not b.vilag_siker[i])
    ve = sum(1 for i in kozos if b.vilag_siker[i] and not a.vilag_siker[i])
    return ny, ve


def elkulonult(a, b) -> bool:
    ny, ve = paros(a, b)
    return ny - ve >= 2 * (ny + ve) ** 0.5 + 1


def _donto_szakasz(vegso: list, vilagok: list, tobblet: list, futtat, lejart, kulcs, keret_lejart) -> list:
    dont = vegso[:DONTO_DB]
    for w in tobblet:
        vilagok.append(w)
    while True:
        n = min(r.n for r in dont)
        lider = max(dont, key=lambda r: (r.esely, -len(r.terv.lepesek)))
        if n >= DONTO_MIN and all(elkulonult(lider, r) for r in dont if r is not lider):
            break
        if n >= min(DONTO_MAX, len(vilagok)) or lejart() or keret_lejart():
            break
        futtat([r.terv for r in dont], range(n, min(n + DONTO_BLOKK, DONTO_MAX, len(vilagok))),
               megall=lambda: lejart() or keret_lejart())
        if min(r.n for r in dont) == n:
            break
    # (a futtatás világonként minden jelöltet lejátszik: a világszám mindegyiknél azonos)
    dont = sorted(dont, key=kulcs)
    return dont + [r for r in vegso if r not in dont]


def ertekel_lepcsos(tervek: list[KTerv], vilagok: list, felvevo: str, adu: str | None,
                    lejatszott: list, dd_tar, cel: int, keret_s: float | None = None,
                    elso: int = 20, legjobb: int = 3, vege: int = 4, t0: float | None = None,
                    utana=None, utes_dontes: dict | None = None,
                    megtart: set | None = None, hatar: float | None = None,
                    min_vilag: int = 4, allj=None, tobblet: list | None = None) -> list[Eredmeny]:
    """Lépcsős értékelés (a sorrendtervező):
      1. minden jelölt az első `elso` világon;
      2. a `legjobb` tervek sorrendváltozatai (az egységek a kiaduzás előtt / után)
         ugyanezeken a világokon;
      3. a `vege` legjobb a többi világon is, amíg az időkeret engedi.
    A DD-tár a világ sorszámával gyorsítótáraz, ezért a lépcsők közös elejei egyszer
    számolódnak. `utana(i, w)`: világonként egyszer hívódik (pl. a DD-felső határhoz).

    HATARIDO_OR: `hatar` (abszolút időpont, time.time()) — utána nem kezdünk új világot;
    az első lépcső legalább `min_vilag` világig fut (minden jelölt ugyanazokon), a
    második lépcső csak az első lépcső kész világain, a harmadik elmarad. Az eddig
    értékelt jelöltek közül a legjobb a válasz."""
    import time
    t0 = t0 or time.time()
    ered: dict[int, Eredmeny] = {}
    sorrend: list[KTerv] = []

    def regisztral(t):
        if id(t) not in ered:
            ered[id(t)] = Eredmeny(t)
            sorrend.append(t)

    def lejart():
        # `allj()`: külső megállító (az MB sürgetése, /urge expedite) — mint a határidő
        return (hatar is not None and time.time() > hatar) or (allj is not None and allj())

    def futtat(ts, idx, also: int = 0, megall=None):
        idx = list(idx)
        if _par_folyamatok(len(idx), len(ts)) > 1:
            return _futtat_parhuzamos(ts, idx, also, megall)
        return futtat_soros(ts, idx, also, megall)

    def futtat_soros(ts, idx, also: int = 0, megall=None):
        kesz = 0
        for i in idx:
            if megall is not None and megall():
                break
            if kesz >= also and lejart():
                break
            kesz += 1
            w = vilagok[i]
            if utana is not None:
                utana(i, w)

            def dd_vedo(j, i=i, w=w):
                return tj._vedo_lap(dd_tar(i, w, j.lapok))
            for t in ts:
                r = ered[id(t)]
                jk: list = []
                n = lejatszik(t, w, felvevo, adu, lejatszott, dd_vedo, cel=cel, utes_dontes=utes_dontes,
                              megtart=megtart, jatek_ki=jk)
                if SZABALY["TERV_FA"] and jk:
                    r.vilag_lapok[i] = tuple(jk[0].lapok[(len(lejatszott) // 4) * 4:])
                r.n += 1
                r.utesek += n
                r.teljesult += n >= cel
                r.vilag_siker[i] = n >= cel
                r.vilag_utes[i] = n
        return kesz

    def _futtat_parhuzamos(ts, idx, also, megall):
        """PARHUZAMOS_TERV: a világok több folyamatban (fork); minden feladat egy világ az
        összes jelölttel, ezért bármely kész világhalmaz egységes minta. A határidő, a
        sürgetés és az időkeret a szülőben figyelt: megálláskor a folyamatok kilőve."""
        from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
        import multiprocessing as mp
        from . import tervparhuzam as tp
        kulcs_ = object()
        _PAR_TAR[id(kulcs_)] = (ts, vilagok, felvevo, adu, lejatszott, dd_tar, cel, utes_dontes, megtart)
        pool = ProcessPoolExecutor(_par_folyamatok(len(idx), len(ts)), mp_context=mp.get_context("fork"),
                                   initializer=_par_init)
        kesz, leallitva = 0, False
        try:
            jovok = {pool.submit(_par_vilag, id(kulcs_), i): i for i in idx}
            fut = set(jovok)
            while fut:
                if (kesz >= also and lejart()) or (megall is not None and megall()):
                    leallitva = True
                    break
                vege_, fut = wait(fut, timeout=0.5, return_when=FIRST_COMPLETED)
                for j in vege_:
                    i, eredmenyek = j.result()
                    if utana is not None:
                        utana(i, vilagok[i])
                    for t, (n, lapok_) in zip(ts, eredmenyek):
                        r = ered[id(t)]
                        if lapok_ is not None:
                            r.vilag_lapok[i] = lapok_
                        r.n += 1
                        r.utesek += n
                        r.teljesult += n >= cel
                        r.vilag_siker[i] = n >= cel
                        r.vilag_utes[i] = n
                    kesz += 1
        finally:
            _PAR_TAR.pop(id(kulcs_), None)
            # FORK_KIMENET (a 101. tábla): az eredmények megvannak — a munkásokra nem
            # várunk (`shutdown(wait=True)` egy beragadt munkáson örökre megállt)
            tp._leallit([pool])
        return kesz

    def kulcs(r):
        return (-r.esely, -(r.utesek / r.n if r.n else 0), len(r.terv.lepesek))

    for t in tervek:
        regisztral(t)
    n1 = min(elso, len(vilagok))
    n1 = futtat(tervek, range(n1), also=min(min_vilag, n1))
    rang = sorted(ered.values(), key=kulcs)
    uj = []
    for r in (rang[:legjobb] if SZABALY["SZAKASZ"] and not lejart() else []):
        for v in szakasz_valtozatok(r.terv)[1:]:
            if all(v.fazis != x.fazis or v.lepesek != x.lepesek for x in sorrend):
                regisztral(v)
                uj.append(v)
    futtat_uj = [t for t in uj]
    if futtat_uj:
        # az utana-hívás csak egyszer világonként: itt már nem kell
        mentett, utana = utana, None
        k_ = futtat(futtat_uj, range(n1))
        utana = mentett
        if k_ < n1:
            # (a határidő a változatok közben járt le: a csonka mintájú változat nem
            # vethető össze a többivel)
            for t in futtat_uj:
                if ered[id(t)].n < n1:
                    del ered[id(t)]
    rang = sorted(ered.values(), key=kulcs)
    elol = [r.terv for r in rang[:vege]]
    futtat(elol, range(n1, len(vilagok)),
           megall=lambda: (keret_s is not None and time.time() - t0 > keret_s) or lejart())
    vegso = sorted((ered[id(t)] for t in elol), key=kulcs)
    if SZABALY["DONTO_SZAKASZ"] and tobblet and len(vegso) >= 2 and not lejart():
        vegso = _donto_szakasz(vegso, vilagok, tobblet, futtat, lejart, kulcs,
                               lambda: keret_s is not None and time.time() - t0 > keret_s)
    if SZABALY["KONTROLL_MEGTARTAS"] and vegso:
        par = _kontroll_par(vegso[0], list(ered.values()), vilagok, felvevo, lejatszott)
        if par is not None:
            if par.n < vegso[0].n and not lejart():
                # a pár eddig kevesebb világon futott: ugyanazokon a világokon pótoljuk
                futtat([par.terv], range(par.n, vegso[0].n))
            if par.n == vegso[0].n and (par.esely >= vegso[0].esely - KONTROLL_TUR - 1e-9
                                        or (SZABALY["DONTO_SZAKASZ"] and par.n >= DONTO_MIN
                                            and not elkulonult(vegso[0], par))):
                # (a „nem különül el” csak elég világon döntetlen: kevés világon semmit sem jelent)
                vegso = [par] + [x for x in vegso if x is not par]
    elol_id = {id(r.terv) for r in vegso}
    tobbi = [r for r in rang if id(r.terv) not in elol_id]
    return vegso + tobbi
