"""
KUDARCELEMZÉS (a szerkesztő, 2026-12-14): miért bukik el a terv a világokban?

A kalibráció szerint a jelöltek becsült esélye átlagosan 0,79, a szimulált 0,41; a csak biztos
egységekből álló tervek is csak 56%-ban teljesítenek. Ez az eszköz az állásbank tervezéseinél
a terveket újra végigjátssza a tervező világain (ugyanazokkal a sorsolt világokkal, DD-védők
ellen), és minden bukott világban megállapítja a kudarc okát:

- **feltétel**: egy esélyes egység (impassz, ejtés…) rejtett feltétele nem teljesült;
- **elakadt**: egy biztos egység nem jutott a végére, és közben
  - **ellopták**: egy védő ellopta egy nyerőnket,
  - **adukihívás**: a védők adut hívtak, és a lopó kéz adui elfogytak,
  - **nem jutott el**: egyik sem — időzítés, átmenet, tempó;
- **kevés**: minden egység sikerült (vagy elmaradt, mert már nem kellett), mégis kevés az
  ütés — az igény becslése, vagy a védők ütései (ellopással vagy anélkül).

    PYTHONPATH=src python -m kibic.cli.kudarc MAPPA [--vilag 60] [--mind] [--sema AZON] [--szal N]

Alapból partinként az első tervezés választott tervét elemzi; `--mind`: minden tervezését;
`--sema AZON`: azokat a jelölteket is, amelyekben ez a séma szerepel.

A világok a tervezőéi (ugyanaz a sorsolás), ehhez a licit kényszertára is kell (a rendszer
adatbázisa): nélküle a világok mások, és az eszköz figyelmeztet.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import pathlib
import subprocess
import sys
import tempfile

from .kalibracio import _tervezesek


def _ok(v, j, cel: int, adu) -> str:
    """A bukott világ kudarcának oka (az első, amelyik illik)."""
    E = list(v.egysegek)
    for e in E:
        if not e.biztos and e.allapot == "kudarc":
            return f"feltétel: {e.p.sema.azon}"
    utesek = [j.lapok[i:i + 4] for i in range(0, len(j.lapok) - len(j.lapok) % 4, 4)]
    ellopas = adukihivas = 0
    for u in utesek:
        nyu, nyl = j.nyertes(u)
        if adu and not j.mi(nyu) and nyl.szin == adu and u[0][1].szin != adu:
            ellopas += 1
        if adu and not j.mi(u[0][0]) and u[0][1].szin == adu:
            adukihivas += 1
    for e in E:
        if e.biztos and e.allapot in ("var", "kudarc"):
            lopo = any(k.fajta == "lop" for k in e.p.korok)
            if ellopas:
                return f"elakadt: {e.p.sema.azon} — ellopták"
            if lopo and adukihivas:
                return f"elakadt: {e.p.sema.azon} — adukihívás"
            return f"elakadt: {e.p.sema.azon} — nem jutott el"
    return "kevés: ellopással" if ellopas else "kevés: igény / védői ütések"


def _jatszik(terv, vilag, h, cel, dd_vedo, kenyszer=None, megtart=None):
    from ..motor import tervjatszo as tj
    from ..motor.tervkonyvelo import Vegrehajto
    j = tj.Jatek({u: set(vilag.kezek[u].lapok) for u in "NESW"}, h.felvevo, h.adu, list(h.lejatszott),
                 tj.Terv(()))
    v = Vegrehajto(terv, j, None)
    v.cel = cel
    if kenyszer:
        v.kenyszer = dict(kenyszer)
    if megtart:
        v.megtart = set(megtart)
    while len(j.lapok) < 52:
        u = j.soron()
        lap = v.lap(u) if j.mi(u) else dd_vedo(j)
        akt = j.aktualis()
        if lap not in j.kezek[u]:
            lap = min(j.kezek[u], key=lambda l: l.rang)
        if akt:
            van = [l for l in j.kezek[u] if l.szin == akt[0][1].szin]
            if van and lap.szin != akt[0][1].szin:
                lap = van[0]
        j.tesz(u, lap)
    return v, j


def parti(f, vilag_db: int, mind: bool, sema: str | None) -> list:
    from ..motor import tervjatszo as tj
    from ..motor import tervkonyvelo as tk
    from ..szolgaltatas import api  # noqa: F401 — beállítja a licit kényszertárát (LICIT_FV)
    from ..szolgaltatas import tervmuhely as tm
    b = json.load(open(f, encoding="utf-8"))
    ki = []
    regi_tar = tm.TAR
    tm.TAR = pathlib.Path(tempfile.mkdtemp(prefix="kudarc-tar-"))
    for a, t in _tervezesek(b):
        h = tm.helyzet(a["keres"])
        if not h.kenyszertar and (a["keres"].get("history") or {}).get("auction"):
            # a világok a licit nélkül mások, mint a tervezőéi (a rendszer adatbázisa kell)
            print(f"FIGYELEM: {b['parti']}: a licit nem szűri a világokat (nincs kényszertár)",
                  file=sys.stderr, flush=True)
        lent = t.get("cel_lent") or 0
        cel = tm._cel(h.kontraktus, lent)
        _, kint = tm._allas(h, h.lejatszott, lent)
        # a terv pontosan úgy, ahogy a tervműhely visszatölti (a sorrenddel, a szakaszokkal)
        kulcs = tm._kulcs(a["keres"], h.felvevo)
        (tm.TAR / (tm._fajlnev(kulcs) + ".json")).write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
        rek = tm.betolt(kulcs, h)
        if rek is None:
            continue
        tervek = [rek.terv] + [r.terv for r in rek.eredmenyek
                               if r.terv is not rek.terv and sema and any(p.sema.azon == sema for p in r.terv.lepesek)]
        kenyszer = tm._kenyszer(rek)
        megtart = set(rek.utes_megtart) if getattr(rek, "utes_megtart", None) else None
        vl, tar = tm._vilag_keszlet(h, kint, min(vilag_db, t.get("vilag") or vilag_db), tm._dd_fv(None))
        for terv in tervek:
            okok = collections.Counter()
            jo = 0
            for i, w in enumerate(vl):
                v, j = _jatszik(terv, w, h, cel, lambda jj, i=i, w=w: tj._vedo_lap(tar(i, w, jj.lapok)),
                                kenyszer, megtart)
                if j.felvevo_utesek() >= cel:
                    jo += 1
                else:
                    okok[_ok(v, j, cel, h.adu)] += 1
            ki.append({"parti": b["parti"], "n": a["n"], "nev": terv.nev, "valasztott": terv is rek.terv,
                       "egysegek": [[p.sema.azon, tk.biztos_egyseg(p)] for p in terv.lepesek],
                       "vilag": len(vl), "teljesit": jo, "okok": dict(okok)})
        if not mind:
            break
    tm.TAR = regi_tar
    return ki


def jelentes(R: list, out=None) -> None:
    out = out or sys.stdout
    p = lambda *s: print(*s, file=out)           # noqa: E731
    n = sum(x["vilag"] for x in R)
    bukott = sum(x["vilag"] - x["teljesit"] for x in R)
    p(f"{len(R)} terv, {n} világ, ebből bukott {bukott} ({100 * bukott / max(1, n):.0f}%)")
    fo = collections.Counter()
    al = collections.Counter()
    for x in R:
        for ok, db in x["okok"].items():
            fo[ok.split(":")[0]] += db
            al[ok] += db
    p("\na kudarc oka (a bukott világok):")
    for k, db in fo.most_common():
        p(f"  {k:12} {db:6}  ({100 * db / max(1, bukott):.0f}%)")
    p("\nrészletesen:")
    for k, db in al.most_common(25):
        p(f"  {k:55} {db:6}")
    p("\ntervenként (a legtöbb bukás):")
    for x in sorted(R, key=lambda x: -(x["vilag"] - x["teljesit"]))[:20]:
        fo_ok = max(x["okok"].items(), key=lambda t: t[1])[0] if x["okok"] else "-"
        p(f"  {x['parti']:12} {x['n'] + 1:2}. lap  {x['teljesit']:3}/{x['vilag']:<3}  {x['nev'][:60]:60}  fő ok: {fo_ok}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="KUDARCELEMZÉS: miért bukik el a terv a világokban")
    ap.add_argument("mappa", nargs="?")
    ap.add_argument("--vilag", type=int, default=60)
    ap.add_argument("--mind", action="store_true", help="minden tervezés, nem csak a parti első tervezése")
    ap.add_argument("--sema", help="az ezt a sémát tartalmazó jelöltek is")
    ap.add_argument("--szal", type=int, default=1)
    ap.add_argument("--kimenet")
    ap.add_argument("--parti", help=argparse.SUPPRESS)
    ap.add_argument("--osszesit", metavar="JSON")
    a = ap.parse_args(argv)
    if a.parti:
        json.dump(parti(a.parti, a.vilag, a.mind, a.sema), open(a.kimenet, "w", encoding="utf-8"),
                  ensure_ascii=False)
        return 0
    if a.osszesit:
        jelentes(json.load(open(a.osszesit, encoding="utf-8")))
        return 0
    if not a.mappa:
        ap.error("MAPPA kell (vagy --osszesit)")
    from concurrent.futures import ThreadPoolExecutor
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="kudarc-"))

    def egy(i_f):
        i, f = i_f
        ki = tmp / f"{i:03}.json"
        cmd = [sys.executable, "-m", "kibic.cli.kudarc", "--parti", str(f), "--kimenet", str(ki),
               "--vilag", str(a.vilag)] + (["--mind"] if a.mind else []) + (["--sema", a.sema] if a.sema else [])
        r = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ))
        if not ki.exists():
            print(f"{f.name}: HIBA {(r.stderr.strip().splitlines() or ['?'])[-1][:200]}", flush=True)
            return []
        d = json.load(open(ki, encoding="utf-8"))
        figy = [x for x in r.stderr.splitlines() if x.startswith("FIGYELEM")]
        print(f"{f.name}: {len(d)} terv" + (f" — {figy[0]}" if figy else ""), flush=True)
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
