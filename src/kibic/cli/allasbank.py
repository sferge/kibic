"""
ÁLLÁSBANK és hatásjelentés (a szerkesztő, 2026-12-13: „A legjobb volna valamilyen ellenőrző
mechanizmus, hogy egy-egy új séma / szabály / elv beillesztésénél rögtön lássuk a problémát.”
Leírás: claude/terv-allasbank-2026-12-13.md).

A bank a szabálymérés (`kibic.cli.szabalymeres --bank MAPPA`) egy futása, elmentve: partinként
egy fájl, benne minden többlapos saját döntés

- az állása (a lépéskérés, ahogy a tervműhely kapta),
- a terv, amellyel a döntés született (a tervfájl; partin belül a változatlan tervek egyszer),
- a végrehajtó lapja és indoklása, az érintett és a döntő szabályok,
- minden szabályos lap DD-értéke (a mindent látó felvevő ütései).

A hatásjelentés a bank minden állásában a MOSTANI kóddal kérdezi újra a végrehajtót, ugyanazzal
a tervvel (tervezés nincs, DD nincs — a DD-értékek a bankban vannak):

    PYTHONPATH=src python -m kibic.cli.allasbank ellenoriz MAPPA [--szal 10] [--kimenet jelentes.json]

Partinként külön folyamat fut (`--szal` egyszerre): a színelemző gyorsítótárai partinként több
GB-ot is elérhetnek. A 40 partis bank egy szálon kb. egy óra (a 4R01 #1 egymaga 4 perc), mert a
terv visszatöltése a színelemzőt is újraszámolja.

Kiírja, mely döntések változtak, a régi és az új lapot, ki döntött előtte és utána (a döntő
szabályok: amelyek egyenkénti kikapcsolásával más lap menne — ezt csak a változott döntésekre
számolja újra), és a két lap DD-értékét. Amit nem lát: a parti további menetét (egy változott
döntés után a valódi parti másképp menne), a tervműhely szintű szabályokat (újratervezés,
kiaduzás-döntés, terítés) és a tervező változását (akkor új bank kell).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import re
import sys
import tempfile

VERZIO = 1


def _fajl(mappa, azon: str) -> pathlib.Path:
    return pathlib.Path(mappa) / (re.sub(r"[^A-Za-z0-9_.-]+", "-", azon).strip("-") + ".json")


class BankParti:
    """Egy parti állásai a bankba (a szabálymérés tölti)."""

    def __init__(self, azon: str, kontraktus: str):
        self.azon, self.kontraktus = azon, kontraktus
        self.allasok: list = []
        self.tervek: dict = {}

    def allas(self, rec: dict, keres: dict, ertek: dict, indok: str, terv_ut) -> None:
        try:
            szoveg = pathlib.Path(terv_ut).read_text(encoding="utf-8")
        except OSError:
            return
        azon = hashlib.sha1(szoveg.encode("utf-8")).hexdigest()[:16]
        self.tervek.setdefault(azon, json.loads(szoveg))
        self.allasok.append({
            "n": rec["n"], "u": rec["u"], "lap": rec["lap"], "ok": rec.get("ok", ""),
            "vegrehajto": rec.get("vegrehajto"), "indok": indok,
            "erintett": rec.get("erintett", []),
            "dontok": sorted(rec.get("dontok", {})),
            "ertek": ertek, "terv": azon, "keres": keres})

    def ment(self, mappa) -> pathlib.Path:
        ut = _fajl(mappa, self.azon)
        ut.parent.mkdir(parents=True, exist_ok=True)
        json.dump({"verzio": VERZIO, "parti": self.azon, "kontraktus": self.kontraktus,
                   "allasok": self.allasok, "tervek": self.tervek},
                  open(ut, "w", encoding="utf-8"), ensure_ascii=False)
        return ut


def _hely(keres: dict) -> str:
    n = len((keres.get("history") or {}).get("play") or [])
    return {0: "hívás", 1: "2. kéz", 2: "3. kéz", 3: "4. kéz"}[n % 4]


def ellenoriz(mappa, csak: str | None = None) -> dict:
    """A bank állásai a mostani kóddal. Vissza: {"allas": n, "hiba": [...], "valtozott": [...]}."""
    from ..motor import tervkonyvelo as tk
    from ..szolgaltatas import tervmuhely as tm
    from .szabalymeres import _Kovetett, _abl

    if not isinstance(tk.SZABALY, _Kovetett):
        tk.SZABALY = _Kovetett(tk.SZABALY)
    regi_tar = tm.TAR
    tm.TAR = pathlib.Path(tempfile.mkdtemp(prefix="allasbank-"))
    ki = {"allas": 0, "parti": 0, "hiba": [], "valtozott": []}
    try:
        for f in sorted(pathlib.Path(mappa).glob("*.json")):
            b = json.load(open(f, encoding="utf-8"))
            if csak and b.get("parti") != csak:
                continue
            ki["parti"] += 1
            for a in b["allasok"]:
                ki["allas"] += 1
                keres = a["keres"]
                try:
                    h = tm.helyzet(keres)
                    ut = tm.TAR / (tm._fajlnev(tm._kulcs(keres, h.felvevo)) + ".json")
                    ut.write_text(json.dumps(b["tervek"][a["terv"]], ensure_ascii=False), encoding="utf-8")
                    ab = _abl(tm, tk, keres, a["u"], dontok_is=False)
                    if ab is None:
                        raise ValueError("a terv nem töltődik be ehhez az álláshoz")
                    lap, _, _, indok = ab
                    if lap != a["vegrehajto"]:
                        _, _, dontok, _ = _abl(tm, tk, keres, a["u"])
                        ki["valtozott"].append({
                            "parti": b["parti"], "n": a["n"], "u": a["u"], "hely": _hely(keres),
                            "regi": a["vegrehajto"], "uj": lap,
                            "regi_dontok": a.get("dontok", []), "uj_dontok": sorted(dontok),
                            "regi_indok": a.get("indok", ""), "uj_indok": indok,
                            "dd_regi": a["ertek"].get(a["vegrehajto"]), "dd_uj": a["ertek"].get(lap),
                            "dd_max": max(a["ertek"].values()) if a["ertek"] else None})
                except Exception as e:                   # noqa: BLE001
                    ki["hiba"].append({"parti": b.get("parti"), "n": a.get("n"), "hiba": str(e)[:200]})
    finally:
        tm.TAR = regi_tar
    return ki


def ellenoriz_partinkent(mappa, szal: int = 1) -> dict:
    """Mint az `ellenoriz`, de partinként külön folyamatban (`szal` egyszerre): a színelemző
    gyorsítótárai partinként több GB-ot is elérhetnek (a 4R01 #1: 5 GB), egy folyamatban a 40
    parti nem fér el."""
    import os
    import subprocess
    from concurrent.futures import ThreadPoolExecutor
    fajlok = sorted(pathlib.Path(mappa).glob("*.json"))
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="allasbank-reszek-"))

    def egy(i_f):
        i, f = i_f
        azon = json.load(open(f, encoding="utf-8")).get("parti")
        ki = tmp / f"{i:03}.json"
        r = subprocess.run([sys.executable, "-m", "kibic.cli.allasbank", "ellenoriz", str(mappa),
                            "--csak", azon, "--kimenet", str(ki), "--csendes"],
                           env=dict(os.environ, KIBIC_SZALAK="1"), capture_output=True, text=True)
        if not ki.exists():
            hiba = (r.stderr.strip().splitlines() or ["?"])[-1][:200]
            print(f"{azon}: HIBA {hiba}", flush=True)
            return {"allas": 0, "parti": 1, "hiba": [{"parti": azon, "n": None, "hiba": hiba}], "valtozott": []}
        d = json.load(open(ki, encoding="utf-8"))
        print(f"{azon}: {d['allas']} állás, {len(d['valtozott'])} változott", flush=True)
        return d

    ossz = {"allas": 0, "parti": 0, "hiba": [], "valtozott": []}
    with ThreadPoolExecutor(max(1, szal)) as pool:
        for d in pool.map(egy, enumerate(fajlok)):
            for k in ("allas", "parti"):
                ossz[k] += d[k]
            ossz["hiba"] += d["hiba"]
            ossz["valtozott"] += d["valtozott"]
    return ossz


def _cimke(dontok: list) -> str:
    return ", ".join(dontok) if dontok else "(a terv lapja)"


def jelentes(mappa, ki: dict, out=None) -> None:
    v = ki["valtozott"]
    jobb = [x for x in v if x["dd_uj"] is not None and x["dd_regi"] is not None and x["dd_uj"] > x["dd_regi"]]
    rosszabb = [x for x in v if x["dd_uj"] is not None and x["dd_regi"] is not None and x["dd_uj"] < x["dd_regi"]]
    egyenlo = len(v) - len(jobb) - len(rosszabb)
    out = out or sys.stdout
    p = lambda *s: print(*s, file=out)          # noqa: E731
    p(f"állásbank: {mappa} ({ki['parti']} parti, {ki['allas']} állás)")
    p(f"változott: {len(v)} döntés")
    p(f"  DD jobb:     {len(jobb):3}   (+{sum(x['dd_uj'] - x['dd_regi'] for x in jobb)} ütés)")
    p(f"  DD egyenlő:  {egyenlo:3}")
    p(f"  DD rosszabb: {len(rosszabb):3}   (−{sum(x['dd_regi'] - x['dd_uj'] for x in rosszabb)} ütés)")
    if ki["hiba"]:
        p(f"nem ellenőrizhető: {len(ki['hiba'])} állás (pl. {ki['hiba'][0]['parti']} "
          f"{ki['hiba'][0]['n']}: {ki['hiba'][0]['hiba'][:100]})")
    if not v:
        return
    p("\nki vette át kitől (a döntő szabályok: előtte → most):")
    par = collections.defaultdict(list)
    for x in v:
        par[(_cimke(x["uj_dontok"]), _cimke(x["regi_dontok"]))].append(x)
    for (uj, regi), xs in sorted(par.items(), key=lambda t: -len(t[1])):
        j = sum(1 for x in xs if x in jobb)
        r = sum(1 for x in xs if x in rosszabb)
        p(f"  {uj} ← {regi}   {len(xs)}   (jobb {j}, egyenlő {len(xs) - j - r}, rosszabb {r})")
    p("\nrészletek:")
    for x in sorted(v, key=lambda x: (x in rosszabb and -1 or 0, x["parti"], x["n"])):
        jel = "   ROSSZABB" if x in rosszabb else ("   jobb" if x in jobb else "")
        p(f"  {x['parti']}  {x['n'] + 1}. lap  {x['u']}, {x['hely']}   {x['regi']} → {x['uj']}   "
          f"{_cimke(x['regi_dontok'])} → {_cimke(x['uj_dontok'])}   DD {x['dd_regi']} → {x['dd_uj']}"
          f" (max {x['dd_max']}){jel}")
        p(f"      régi ok: {x['regi_indok'][:160]}")
        p(f"      új ok:   {x['uj_indok'][:160]}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ÁLLÁSBANK: a hatásjelentés")
    al = ap.add_subparsers(dest="parancs", required=True)
    e = al.add_parser("ellenoriz", help="a bank állásai a mostani kóddal")
    e.add_argument("mappa")
    e.add_argument("--kimenet", help="a változott döntések JSON-ban is")
    e.add_argument("--csak", help="csak ez a parti (azonosító, pl. FAJL.pbn#1)")
    e.add_argument("--szal", type=int, default=1,
                   help="partinként külön folyamat, ennyi egyszerre (a memória miatt; alapból 1)")
    e.add_argument("--csendes", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    ki = ellenoriz(a.mappa, a.csak) if a.csak else ellenoriz_partinkent(a.mappa, a.szal)
    if not a.csendes:
        jelentes(a.mappa, ki)
    if a.kimenet:
        json.dump(ki, open(a.kimenet, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
