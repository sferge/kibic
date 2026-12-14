"""
KALIBRÁCIÓ (a szerkesztő, 2026-12-14): a sémák becsült és szimulált esélye.

A tervező a jelölteket előbb a sémák becsült esélyéből rangsorolja (`elozetes_esely`: az
egységek `egyseg_esely`-e — a rejtett sikerfeltétel valószínűsége az elosztásosztályokon,
az elemzős színkezelésnél az elemző esélye, a biztos egységnél 1 —, az egységeket
függetlennek véve), aztán a legjobbakat sorsolt világokon szimulálja. Ez a mérés az
állásbank minden tervezésénél újraszámolja a becslést, és összeveti a terv elmentett
szimulált esélyével.

Ha a becslés felső határ volna (a végrehajtás csak ronthat), a szimulált esély soha nem
lenne nagyobb nála, és ha szoros volna, nem lenne sokkal kisebb sem. A sémánkénti eltérés
megmutatja, mely sémák feltételei pontatlanok.

    PYTHONPATH=src python -m kibic.cli.kalibracio MAPPA [--szal 4] [--kimenet kalibracio.json]

A MAPPA a szabálymérés `--bank` kimenete. Partinként külön folyamat fut (a színelemző
memóriája miatt).
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile


def _tervezesek(b: dict):
    """A bank állásai közül azok, ahol tervezés történt (a terv a döntés előtti lapsorral)."""
    lattam = set()
    for a in b["allasok"]:
        t = b["tervek"][a["terv"]]
        if len(t["lejatszott"]) != a["n"] or (t.get("tortenet") or [{}])[-1].get("lap") != a["n"] + 1:
            continue
        k = (t.get("plan_id"), t.get("revizio"))
        if k not in lattam:
            lattam.add(k)
            yield a, t


def _kulcs(egysegek) -> tuple:
    # technika, szín, dobásszín, k, m — a szakasz (E/U) nélkül: a sorrendváltozatok egy kulcs
    return tuple(sorted((e[0], e[1], e[3], e[4], e[5]) for e in egysegek))


def parti(f) -> list:
    from ..domain import kovetkezo_ules
    from ..motor import tervkonyvelo as tk
    from ..motor.tervsema import technikak_betoltese
    from ..szolgaltatas import tervmuhely as tm
    b = json.load(open(f, encoding="utf-8"))
    ki = []
    for a, t in _tervezesek(b):
        h = tm.helyzet(a["keres"])
        lent = t.get("cel_lent") or 0
        allas, _ = tm._allas(h, h.lejatszott, lent)
        ures = tm.szabad_helyek(h.lejatszott, kovetkezo_ules(h.felvevo, 1), kovetkezo_ules(h.felvevo, 3))
        ig = tm.igeny(h, h.lejatszott, lent)
        becs = {}
        for igy in (ig, ig + 1):                     # IGENY_TOBBLET: eggyel több forrás is jelölt
            for x in tk.tervjeloltek(allas, technikak_betoltese(), max_db=400, igeny=igy, ures=ures,
                                     max_szim=10 ** 6):
                becs.setdefault(_kulcs(tm._egysegek_lista(x)), (x.elozetes, [
                    [p.sema.azon, p.szin, tk.biztos_egyseg(p), round(tk.egyseg_esely(p, allas, ures), 3)]
                    for p in x.lepesek]))
        for j in t["jeloltek"]:
            e = becs.get(_kulcs(j["egysegek"]))
            if e is None or not j.get("n"):
                continue
            ki.append({"parti": b["parti"], "n": a["n"], "nev": j["nev"], "becsles": e[0],
                       "szim": j["esely"], "vilag": j["n"], "egysegek": e[1],
                       "valasztott": j["nev"] == t["terv"]["nev"]})
    return ki


def _se(x) -> float:
    p = x["szim"]
    return math.sqrt(max(p * (1 - p), 0.0025) / x["vilag"])


def jelentes(R: list, out=None) -> None:
    out = out or sys.stdout
    p = lambda *s: print(*s, file=out)           # noqa: E731
    R = [x for x in R if x["vilag"] >= 20]
    if not R:
        p("nincs összevethető jelölt")
        return
    fol = lambda x: x["szim"] > x["becsles"] + 2 * _se(x) + 1e-9     # noqa: E731
    ala = lambda x: x["szim"] < x["becsles"] - 0.2                  # noqa: E731
    p(f"jelölt-értékelés: {len(R)} ({len({(x['parti'], x['n']) for x in R})} tervezésben, legalább 20 világon)")
    p(f"becslés átlag {sum(x['becsles'] for x in R) / len(R):.2f}, szimulált átlag "
      f"{sum(x['szim'] for x in R) / len(R):.2f}; a szimulált a becslés fölött (2 szórásnál többel): "
      f"{sum(map(fol, R))} ({100 * sum(map(fol, R)) / len(R):.0f}%); 20 pontnál többel alatta: "
      f"{sum(map(ala, R))} ({100 * sum(map(ala, R)) / len(R):.0f}%)")
    p("\nsávonként (a becslés sávja: db, szimulált átlag, fölötte, 20+ ponttal alatta):")
    for lo in (0, 0.2, 0.4, 0.6, 0.8, 0.999):
        hi = 1.01 if lo > 0.99 else lo + 0.2
        S = [x for x in R if lo <= x["becsles"] < hi]
        if S:
            cim = "1.0" if lo > 0.99 else f"{lo:.1f}–{lo + 0.2:.1f}"
            p(f"  {cim:8} {len(S):5}  {sum(x['szim'] for x in S) / len(S):.2f}  {sum(map(fol, S)):4}  "
              f"{sum(map(ala, S)):4}")
    p("\nsémánként (a tervben egyetlen nem biztos egység, mellette csak biztos egységek):")
    p(f"  {'séma':30} {'db':>5} {'becslés':>8} {'szim.':>7} {'fölötte':>8} {'20+ alatta':>11}")
    G = collections.defaultdict(list)
    for x in R:
        nb = [e for e in x["egysegek"] if not e[2]]
        if len(nb) == 1:
            G[nb[0][0]].append(x)
        elif not nb:
            G["(csak biztos egységek)"].append(x)
    for k, S in sorted(G.items(), key=lambda t: -len(t[1])):
        p(f"  {k:30} {len(S):5} {sum(x['becsles'] for x in S) / len(S):8.2f} "
          f"{sum(x['szim'] for x in S) / len(S):7.2f} {sum(map(fol, S)):8} {sum(map(ala, S)):11}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="KALIBRÁCIÓ: a sémák becsült és szimulált esélye")
    ap.add_argument("mappa", nargs="?")
    ap.add_argument("--szal", type=int, default=1)
    ap.add_argument("--kimenet", help="a jelöltek JSON-ban")
    ap.add_argument("--parti", help=argparse.SUPPRESS)          # egy partifájl (a gyerekfolyamat)
    ap.add_argument("--osszesit", metavar="JSON", help="csak egy meglévő kimenet összesítése")
    a = ap.parse_args(argv)
    if a.parti:
        json.dump(parti(a.parti), open(a.kimenet, "w", encoding="utf-8"), ensure_ascii=False)
        return 0
    if a.osszesit:
        jelentes(json.load(open(a.osszesit, encoding="utf-8")))
        return 0
    if not a.mappa:
        ap.error("MAPPA kell (vagy --osszesit)")
    from concurrent.futures import ThreadPoolExecutor
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kalibracio-"))

    def egy(i_f):
        i, f = i_f
        ki = tmp / f"{i:03}.json"
        r = subprocess.run([sys.executable, "-m", "kibic.cli.kalibracio", "--parti", str(f),
                            "--kimenet", str(ki)], capture_output=True, text=True, env=dict(os.environ))
        if not ki.exists():
            print(f"{f.name}: HIBA {(r.stderr.strip().splitlines() or ['?'])[-1][:200]}", flush=True)
            return []
        d = json.load(open(ki, encoding="utf-8"))
        print(f"{f.name}: {len(d)} jelölt", flush=True)
        return d

    R: list = []
    with ThreadPoolExecutor(max(1, a.szal)) as pool:
        for d in pool.map(egy, enumerate(sorted(pathlib.Path(a.mappa).glob("*.json")))):
            R += d
    if a.kimenet:
        json.dump(R, open(a.kimenet, "w", encoding="utf-8"), ensure_ascii=False)
    print()
    jelentes(R)
    return 0


if __name__ == "__main__":
    sys.exit(main())
