"""
A végrehajtó szabályainak mérése (SZABALYTERKEP, 2026-12-10, a szerkesztő kérése: térkép —
mérés — javaslat).

    PYTHONPATH=src python -m kibic.cli.szabalymeres --pbn tanpartik/web/Pavlicek/Pavlicsek_felvevo \\
        --fajlonkent 2 --szal 20 [--kimenet szabalymeres.json] [--hatarido 180000]

A „40 partis mérés” partijai: a mappa 20 PBN-je, fájlonként az első 2 (`--fajlonkent 2`, mint
az `eszkozok/konyvelo/meres.py`). `--pbn` lehet egy fájl is (`--tablak 1-6`). `--szal N`: N
parti fut egyszerre, partinként külön folyamat (egy parti legfeljebb néhány GB memória);
`--csak FAJL.pbn#N`: csak ez a parti (a párhuzamos futás ezzel hívja magát).

Partinként a felvevő oldalát a tervműhely játssza (ugyanaz a lépéskérés, mint az MB
/step-je), a védőket a DD; az indulás a PBN valódi indulása. Minden saját döntésnél:

- a lap, az oka (summary), és hogy a végrehajtó (a terv lapja) ugyanezt adná-e;
- az ÉRINTETT szabályok: amelyek kapcsolóját a végrehajtó a döntés közben bekapcsolva
  olvasta (KIBIC_K_*, tervkonyvelo.SZABALY);
- a DÖNTŐ szabályok: amelyek kikapcsolásával a végrehajtó más lapot adna (egyenként,
  ugyanazzal a tervvel);
- DD-ben: a szabállyal és a nélküle adott lap értéke (a mindent látó felvevő ütései).

A végén szabályonként: érintett, döntő, és a döntő esetekből DD-ben jobb / egyenlő /
rosszabb. A tervműhely szintű szabályok (újratervezés, időkeret…) a summary-ból
látszanak (a kimenetben döntésenként).

MERES_OKOK (a szerkesztő, 2026-12-12: „kezdjük a méréssel”): a DD-vesztő lapok
csoportosítva is — az ok szerint (a summary első indoklása: „dobás”, „a színkezelés szerint
(a védő hívására)”, „begyűjtés”, egy séma neve…; a tartalék lejátszó és a „nincs lap” külön),
a hely szerint (hívás / 2. / 3. / 4. kéz; követ / dob / lop), és hogy az ok új tervből jött-e;
melyik szabály kikapcsolása adna DD-ben jobb lapot; és az idő: hány döntés lépte túl a
határidő 80%-át, illetve a határidőt. Egy meglévő kimenet újra összesíthető:

    PYTHONPATH=src python -m kibic.cli.szabalymeres --osszesit szabalymeres.json

MERES_LISTA (2026-12-14): `--lista FAJL` — csak a felsorolt partik, soronként egy
(`4D01.pbn#7`), utána szóközzel a csoport neve (`fo`, `kontroll`…; alapból „-”); az üres és a
`%`-kal kezdődő sorok kimaradnak. A jelentés a teljesítést csoportonként is mutatja. A lista
a `--fajlonkent`-et kiváltja (a kettő együtt nem kell).

MERES_KORLATLAN (a szerkesztő, 2026-12-13): `--korlatlan` — a tervezés nem kap időkorlátot (a
lépéskérés határideje gyakorlatilag végtelen, a lépésőr nem lép közbe), a tartalék lejátszó
rögzített mintaszámmal dolgozik (KIBIC_MERES_TARTALEK_MINTA, alapból 300), és a
folyamat rögzített hash-maggal fut (PYTHONHASHSEED=0, MERES_HASH). Így ugyanaz a kód
ugyanazt a partit játssza le, a gép terhelésétől függetlenül: két mérés különbsége csak a
kódból jöhet. A sebesség a mérés eredménye: döntésenként az idő, és hogy hány döntés lépte
volna túl a valódi határidőt (`--hatarido`, alapból 180 s) vagy annak 80%-át.

ÁLLÁSBANK (a szerkesztő, 2026-12-13): `--bank MAPPA` a többlapos döntések állását, a tervet,
amellyel a döntés született, és minden szabályos lap DD-értékét is elmenti; a
`kibic.cli.allasbank ellenoriz MAPPA` ezekben az állásokban a mostani kóddal kérdezi újra a
végrehajtót (hatásjelentés).
"""
from __future__ import annotations

import argparse
import os
import collections
import json
import pathlib
import sys
import tempfile
import time


class _Kovetett(dict):
    """A SZABALY szótár, amely feljegyzi a bekapcsolva olvasott kulcsokat."""
    naplo: set | None = None

    def __getitem__(self, k):
        v = super().__getitem__(k)
        if v and _Kovetett.naplo is not None:
            _Kovetett.naplo.add(k)
        return v

    def get(self, k, d=None):
        v = super().get(k, d)
        if v and _Kovetett.naplo is not None and k in self:
            _Kovetett.naplo.add(k)
        return v


def _keres(p, lapok, seats, hatarido):
    from ..domain import kovetkezo_ules
    k = p.kontraktus
    F = k.felvevo
    A = kovetkezo_ules(F, 2)
    adu = None if k.szin == "NT" else k.szin
    kesz = [list(zip(seats[i:i + 4], lapok[i:i + 4])) for i in range(0, len(lapok) - len(lapok) % 4, 4)]
    akt = list(zip(seats[len(kesz) * 4:], lapok[len(kesz) * 4:]))
    u = _kovetkezo(kesz, akt, F, adu)
    lent = set(lapok)
    kezek = {x: [str(l) for l in sorted(p.leosztas.kezek[x].lapok, key=lambda l: (l.szin, -l.rang))
                 if str(l) not in lent] for x in (F, A)}
    van = [c for c in kezek[u] if akt and c[0] == akt[0][1][0]] or kezek[u]
    return u, {
        "protocol": "mohabridzs-ai/1.0", "request_id": f"{p.azonosito}:{len(lapok)}", "decision": "play",
        "deadline_ms": hatarido, "test_mode": True,
        "game": {"scoring": p.pontozas, "match_id": "szabalymeres:" + p.azonosito, "round_number": 1,
                 "board_number": 0, "table_index": 0, "vulnerability": "none", "systems": {}},
        "actor": {"seat": F, "acting_for_seat": u, "is_declarer": True, "controls_dummy": u == A},
        "state": {"phase": "play", "dealer": p.leosztas.oszto, "current_seat": u,
                  "contract": {"level": k.szint, "strain": k.szin if k.szin != "NT" else "NT",
                               "multiplier": 1},
                  "declarer": F, "dummy": A, "visible_hands": kezek,
                  "current_trick": [{"seat": s, "card": c} for s, c in akt],
                  "completed_tricks": [{"cards": [{"seat": s, "card": c} for s, c in t],
                                        "winner": _nyero(t, adu)} for t in kesz]},
        "history": {"auction": [{"seat": x.get("ules"), "call": str(x.get("licit")).replace("PASS", "P")}
                                for x in p.licit],
                    "play": [{"seat": s, "card": c} for s, c in zip(seats, lapok)]},
        "legal_actions": {"cards": van},
    }


RANG = "23456789TJQKA"
KORLATLAN_MS = 10 ** 9          # MERES_KORLATLAN: a lépéskérés határideje (kb. 11 nap)


def _nyero(t, adu):
    hiv = t[0][1][0]
    jo = [x for x in t if adu and x[1][0] == adu] or [x for x in t if x[1][0] == hiv]
    return max(jo, key=lambda x: RANG.index(x[1][1]))[0]


def _kovetkezo(kesz, akt, F, adu):
    from ..domain import kovetkezo_ules
    if akt:
        return kovetkezo_ules(akt[-1][0])
    if kesz:
        return _nyero(kesz[-1], adu)
    return kovetkezo_ules(F)


def _abl(tm, tk, keres, u, dontok_is=True):
    """A végrehajtó lapja a mostani tervvel, az érintett és a döntő szabályok, és a
    végrehajtó indoklása (a naplójába írt sorok)."""
    h = tm.helyzet(keres)
    rek = tm.betolt(tm._kulcs(keres, h.felvevo), h)
    if rek is None or h.lejatszott[:len(rek.lejatszott)] != rek.lejatszott:
        return None
    _Kovetett.naplo = set()
    try:
        v, j, _ = tm.vegrehajto(rek, h)
        elotte = len(v.naplo)
        lap0 = v.lap(u)
        indok = "; ".join(tm._szep(x) for x in v.naplo[elotte:])
    finally:
        erintett, _Kovetett.naplo = _Kovetett.naplo, None
    dontok = {}
    for r in (sorted(erintett) if dontok_is else ()):
        tk.SZABALY[r] = False
        try:
            v, j, _ = tm.vegrehajto(rek, h)
            lr = v.lap(u)
        except Exception as e:                   # noqa: BLE001
            lr = f"hiba: {e}"
        finally:
            dict.__setitem__(tk.SZABALY, r, True)
        if lr != lap0:
            dontok[r] = str(lr)
    return str(lap0), sorted(erintett), dontok, indok


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="A végrehajtó szabályainak mérése")
    ap.add_argument("--pbn")
    ap.add_argument("--osszesit", metavar="JSON", help="csak egy meglévő kimenet összesítése (nem játszik)")
    ap.add_argument("--tablak", help="pl. 1-40 vagy 1,2,5 (alapból mind)")
    ap.add_argument("--kimenet", default="szabalymeres.json")
    ap.add_argument("--hatarido", type=int, default=180000)
    ap.add_argument("--fajlonkent", type=int, help="fájlonként legfeljebb ennyi parti (a 40 partis mérés: 2)")
    ap.add_argument("--szal", type=int, default=1, help="ennyi parti fut egyszerre (külön folyamatokban)")
    ap.add_argument("--csak", help="csak ez a parti (FAJL.pbn#N)")
    ap.add_argument("--lista", metavar="FAJL",
                    help="csak a felsorolt partik: soronként „FAJL.pbn#N [csoport]” (MERES_LISTA)")
    ap.add_argument("--korlatlan", action="store_true",
                    help="MERES_KORLATLAN: a tervezés időkorlát nélkül, a tartalék lejátszó rögzített "
                         "mintaszámmal — determinisztikus mérés; a --hatarido csak a sebesség értékeléséhez")
    ap.add_argument("--bank", metavar="MAPPA",
                    help="ÁLLÁSBANK: a többlapos döntések állása, terve és DD-értékei ide (partinként egy "
                         "fájl); a hatásjelentés: python -m kibic.cli.allasbank ellenoriz MAPPA")
    ap.add_argument("--atjaro-naplo", action="store_true",
                    help="a tartalék lejátszó döntései az átjáró naplójába is (alapból nem: a mérés "
                         "ne keveredjen a játék naplójába)")
    a = ap.parse_args(argv)
    if a.korlatlan:
        # a modulok betöltése előtt (a konstansaik importkor olvassák), és a párhuzamos
        # folyamatok is öröklik
        os.environ["KIBIC_MERES_KORLATLAN"] = "1"
        if not a.osszesit and os.environ.get("PYTHONHASHSEED") != "0":
            # MERES_HASH (2026-12-15): a tartalék lejátszó mintái a halmazok bejárási
            # sorrendjétől (a hash-magtól) függtek — két futás ugyanarra a kódra két partin
            # mást adott (6B01 #1, 4T01 #1). Rögzített hash-maggal indulunk újra; a
            # párhuzamos folyamatok öröklik.
            os.execve(sys.executable, [sys.executable, "-m", "kibic.cli.szabalymeres",
                                       *(sys.argv[1:] if argv is None else argv)],
                      dict(os.environ, PYTHONHASHSEED="0"))
    if a.osszesit:
        _osszesit(json.load(open(a.osszesit, encoding="utf-8")))
        return 0
    if not a.pbn:
        ap.error("--pbn kell (vagy --osszesit)")
    if not a.atjaro_naplo:
        os.environ.pop("KIBIC_ATJARO_NAPLO", None)          # a párhuzamos folyamatok is öröklik
        from ..szolgaltatas import atjaro as _aj
        _aj.NAPLO_UT = None
    if a.szal > 1 and not a.csak:
        return _parhuzamos(a)

    from ..domain import kovetkezo_ules
    from ..motor import tervkonyvelo as tk
    from ..szolgaltatas import tervmuhely as tm
    from .tervjatszo import tabla_szam
    from .tervmeres import _tablak
    from .allasbank import BankParti

    tk.SZABALY = _Kovetett(tk.SZABALY)
    # a tartalék lejátszó, mint az MB /step-jénél: ha a tervnek nincs lapja (SEMAHIANY), vagy
    # nem végez időben, a kibic általános lejátszója dönt (eddig a mérés az első szabályos
    # lapot tette — a 40 partis mérés DD-vesztőinek fele ebből jött)
    from ..szolgaltatas import api
    from ..szolgaltatas.atjaro import _play_dontes

    def tartalek(kk):
        return _play_dontes(kk, api._rendszer_betolto, api._jelzesek_rendszerhez, api._DDS_ZAR, None)
    tm.TAR = pathlib.Path(tempfile.mkdtemp(prefix="szabalymeres-"))
    dd = tm._dd_fv(None)
    kell = _tablak(a.tablak)
    eredmeny = []
    for p in _partik(a):
        if kell and tabla_szam(p.azonosito) not in kell:
            continue
        k = p.kontraktus
        adu = None if k.szin == "NT" else k.szin
        F = k.felvevo
        mi = {F, kovetkezo_ules(F, 2)}
        lapok = [str(p.lapok[0])]
        seats = [kovetkezo_ules(F)]
        dontesek = []
        t_parti = time.time()
        bank = BankParti(p.azonosito, f"{k.szint}{k.szin} {F}") if a.bank else None
        while len(lapok) < 52:
            kesz = [list(zip(seats[i:i + 4], lapok[i:i + 4])) for i in range(0, len(lapok) - len(lapok) % 4, 4)]
            akt = list(zip(seats[len(kesz) * 4:], lapok[len(kesz) * 4:]))
            u = _kovetkezo(kesz, akt, F, adu)
            res = dd(p.leosztas, lapok, k)
            ertek = {str(e.lap): e.felvevo_osszesen for e in res}
            if u in mi:
                _, keres = _keres(p, lapok, seats, KORLATLAN_MS if a.korlatlan else a.hatarido)
                t0 = time.time()
                v = tm.step_valasz(keres, api._DDS_ZAR, tartalek)
                c = (v.get("action") or {}).get("card")
                if not c:                        # a lépéskérés nem adott lapot (a státusz a naplóban)
                    v["summary"] = f"NINCS LAP ({v.get('status')}): {v.get('summary', '')}"
                    c = keres["legal_actions"]["cards"][0]
                rec = {"n": len(lapok), "u": u, "lap": c, "ido": round(time.time() - t0, 1),
                       "forras": (v.get("meta") or {}).get("source"),
                       "ok": v.get("summary", ""), "dd": ertek.get(c), "dd_max": max(ertek.values()),
                       "hely": len(akt), "mod": _mod(akt, c, adu)}
                if len(keres["legal_actions"]["cards"]) > 1:
                    try:
                        ab = _abl(tm, tk, keres, u)
                    except Exception as e:       # noqa: BLE001
                        ab = None
                        rec["abl_hiba"] = str(e)
                    if ab is not None:
                        lap0, erintett, dontok, indok = ab
                        rec.update(vegrehajto=lap0, erintett=erintett,
                                   dontok={r: {"lap": lr, "dd": ertek.get(lr)} for r, lr in dontok.items()})
                        if bank is not None:
                            bank.allas(rec, keres, ertek, indok, tm.TAR / (tm._fajlnev(tm._kulcs(keres, F)) + ".json"))
                dontesek.append(rec)
                print(f"{p.azonosito} {rec['n']:2} {u} {c} {rec['dd']}/{rec['dd_max']} {rec['ido']}s "
                      f"{sorted(rec.get('dontok', {}))} | {rec['ok'][:90]}", flush=True)
            else:
                b = min(ertek.values())
                c = next(x for x, e in ertek.items() if e == b)
            lapok.append(c)
            seats.append(u)
        utesek = sum(_nyero(list(zip(seats[i:i + 4], lapok[i:i + 4])), adu) in mi for i in range(0, 52, 4))
        eredmeny.append({"parti": p.azonosito, "kontraktus": f"{k.szint}{k.szin} {F}",
                         "utes": utesek, "cel": 6 + k.szint, "dd_inditas_utan": dontesek[0]["dd_max"] if dontesek else None,
                         "ido": round(time.time() - t_parti), "hatarido_s": a.hatarido / 1000,
                         "korlatlan": bool(a.korlatlan),
                         "csoport": _lista(a).get(p.azonosito, "-") if a.lista else None,
                         "dontesek": dontesek})
        json.dump(eredmeny, open(a.kimenet, "w"), ensure_ascii=False, indent=1)
        if bank is not None:
            bank.ment(a.bank)
    _osszesit(eredmeny)
    return 0


def _mod(akt, c, adu) -> str:
    """A lap módja: hív / követ / dob / lop."""
    if not akt:
        return "hív"
    hiv = akt[0][1][0]
    if c[0] == hiv:
        return "követ"
    return "lop" if adu and c[0] == adu else "dob"


HELY = {0: "hívás", 1: "2. kéz", 2: "3. kéz", 3: "4. kéz"}


def _kategoria(d) -> str:
    """A döntés oka röviden: a summary első indoklása, a lapok nélkül."""
    import re
    ok = d.get("ok") or ""
    if ok.startswith("NINCS LAP"):
        return "nincs lap"
    if d.get("forras") not in (None, "model"):
        return f"tartalék lejátszó ({d.get('forras')})"
    reszek = ok.split(" — ")
    # „♠3 — ok…”: az első rész a lap; ha nem lap („SEMAHIANY: …”, „a terv lépése … nem végzett”), az az ok
    x = reszek[1] if len(reszek) > 1 and re.fullmatch(r"[♠♥♦♣](10|[2-9TJQKABDÁ])", reszek[0].strip()) else reszek[0]
    x = re.sub(r"\(dobás[^)]*\)", "", x)
    x = re.sub(r"\[[^\]]*\]?", "", x)                         # [cél: 11 ütés, 1 szűrrel]
    x = re.sub(r"\((kényszer|együtt)[^)]*\)?", "", x)          # (kényszer: ♥♣), (együtt 36%, …)
    x = re.sub(r"\d+(\.\d+)? s alatt", "N s alatt", x)
    x = re.sub(r"\(új terv[^)]*\)?", "", x)
    x = re.sub(r"[♠♥♦♣](10|[2-9TJQKABDÁ])", "", x)
    x = re.sub(r"\((\d+/\d+|\d+ ütés[^)]*|)\)", "", x)      # (1/4), (3 ütés, ≤1 vesztés), ()
    x = re.sub(r"^[♠♥♦♣]\s*", "", x.strip()).lstrip(": ")
    x = re.split(r"[:;]", x)[0]
    x = re.sub(r"\s+", " ", x).strip(" ,.-—")
    return (x or "?")[:50]


def _osszesit_okok(eredmeny) -> None:
    """MERES_OKOK: a DD-vesztők csoportjai és az idő."""
    veszt = [(e, d) for e in eredmeny for d in e["dontesek"]
             if d.get("dd") is not None and d["dd"] < d["dd_max"]]
    print(f"\nDD-vesztők az ok szerint (döntés / DD-vesztő / elveszett ütés):")
    kat_mind = collections.Counter(_kategoria(d) for e in eredmeny for d in e["dontesek"])
    kat_v = collections.Counter()
    kat_u = collections.Counter()
    for _, d in veszt:
        kat_v[_kategoria(d)] += 1
        kat_u[_kategoria(d)] += d["dd_max"] - d["dd"]
    for k, n in kat_v.most_common():
        print(f"  {k:52} {kat_mind[k]:5} {n:4} {kat_u[k]:4}")
    print("\nDD-vesztők a hely szerint:")
    hely = collections.Counter((HELY.get(d.get("hely", d["n"] % 4), "?"), d.get("mod", "")) for _, d in veszt)
    for (h, m), n in sorted(hely.items(), key=lambda t: -t[1]):
        print(f"  {h:7} {m:6} {n:4}")
    uj = sum("új terv" in (d.get("ok") or "") for _, d in veszt)
    print(f"\nDD-vesztők új tervből: {uj}/{len(veszt)}")
    javit = collections.Counter()
    for _, d in veszt:
        for r, x in d.get("dontok", {}).items():
            if x.get("dd") is not None and x["dd"] > d["dd"]:
                javit[r] += 1
    if javit:
        print("a szabály kikapcsolása DD-ben jobb lapot adna (DD-vesztők közül):")
        for r, n in javit.most_common():
            print(f"  {r:30} {n:4}")
    hat = [(e["parti"], d["n"], d["ido"], e.get("hatarido_s") or 180) for e in eredmeny for d in e["dontesek"]]
    tul = [x for x in hat if x[2] > x[3]]
    kozel = [x for x in hat if 0.8 * x[3] < x[2] <= x[3]]
    ido = sorted(x[2] for x in hat)
    if ido:
        korl = any(e.get("korlatlan") for e in eredmeny)
        print(f"\nidő{' (korlátlan tervezés; a határidő a valódi játéké)' if korl else ''}: "
              f"{len(ido)} döntés, összesen {sum(ido) / 60:.0f} perc, medián {ido[len(ido) // 2]} s, "
              f"90%: {ido[int(len(ido) * 0.9)]} s, max {ido[-1]} s; "
              f"a határidő 80%-a fölött: {len(kozel)}, a határidő fölött: {len(tul)}")
        for p, n, t, h in tul + kozel:
            print(f"   {p} {n:2} {t} s (határidő {h:.0f} s)")


def _lista(a) -> dict:
    """MERES_LISTA: {parti: csoport} a `--lista` fájlból (a sorrend a fájlé)."""
    ki: dict = {}
    for sor in open(a.lista, encoding="utf-8"):
        sor = sor.strip()
        if not sor or sor.startswith("%"):
            continue
        r = sor.split()
        ki[r[0]] = r[1] if len(r) > 1 else "-"
    return ki


def _partik(a):
    from .jatekmeres import fajlok_kibontasa, partik_fajlbol
    db: dict = collections.Counter()
    lista = _lista(a) if a.lista else None
    for p in partik_fajlbol(fajlok_kibontasa([a.pbn], ".pbn"), "IMP", 1):
        fajl = p.azonosito.split("#")[0]
        if lista is not None:
            if p.azonosito not in lista:
                continue
        elif a.fajlonkent and db[fajl] >= a.fajlonkent:
            continue
        db[fajl] += 1
        if a.csak and p.azonosito != a.csak:
            continue
        yield p


def _parhuzamos(a) -> int:
    import os
    import subprocess
    from concurrent.futures import ThreadPoolExecutor
    azonok = [p.azonosito for p in _partik(a)]
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="szabalymeres-reszek-"))

    def egy(i_azon):
        i, azon = i_azon
        ki = tmp / f"{i:03}.json"
        t0 = time.time()
        r = subprocess.run([sys.executable, "-m", "kibic.cli.szabalymeres", "--pbn", a.pbn, "--csak", azon,
                            "--kimenet", str(ki), "--hatarido", str(a.hatarido)]
                           + (["--korlatlan"] if a.korlatlan else [])
                           + (["--fajlonkent", str(a.fajlonkent)] if a.fajlonkent else [])
                           + (["--lista", a.lista] if a.lista else [])
                           + (["--atjaro-naplo"] if a.atjaro_naplo else [])
                           + (["--bank", a.bank] if a.bank else []),
                           env=dict(os.environ, KIBIC_SZALAK="1"), capture_output=True, text=True)
        print(f"{azon}: {'kész' if ki.exists() else 'HIBA ' + (r.stderr.strip().splitlines() or ['?'])[-1][:150]}"
              f" ({time.time() - t0:.0f} s)", flush=True)
        return json.load(open(ki)) if ki.exists() else []

    with ThreadPoolExecutor(a.szal) as pool:
        eredmeny = [e for resz in pool.map(egy, enumerate(azonok)) for e in resz]
    json.dump(eredmeny, open(a.kimenet, "w"), ensure_ascii=False, indent=1)
    _osszesit(eredmeny)
    return 0


def _osszesit(eredmeny) -> None:
    sz = collections.defaultdict(lambda: collections.Counter())
    for e in eredmeny:
        for d in e["dontesek"]:
            for r in d.get("erintett", []):
                sz[r]["erintett"] += 1
            for r, x in d.get("dontok", {}).items():
                sz[r]["donto"] += 1
                if x["dd"] is None or d["dd"] is None:
                    continue
                sz[r]["jobb" if d["dd"] > x["dd"] else "rosszabb" if d["dd"] < x["dd"] else "egyenlo"] += 1
    print("\nszabály                     érintett  döntő  jobb  egyenlő  rosszabb")
    for r, c in sorted(sz.items(), key=lambda t: -t[1]["donto"]):
        print(f"{r:28} {c['erintett']:8} {c['donto']:6} {c['jobb']:5} {c['egyenlo']:8} {c['rosszabb']:9}")
    print("\npartik:", " ".join(f"{e['parti']}:{e['utes']}/{e['cel']}" for e in eredmeny))
    telj = sum(e["utes"] >= e["cel"] for e in eredmeny)
    dd = sum((e["dd_inditas_utan"] or 0) >= e["cel"] for e in eredmeny)
    print(f"teljesít: {telj}/{len(eredmeny)} (a DD az indulás után: {dd}/{len(eredmeny)})")
    csop = sorted({e.get("csoport") for e in eredmeny if e.get("csoport")})
    for c in csop:
        es = [e for e in eredmeny if e.get("csoport") == c]
        print(f"   {c:10} {sum(e['utes'] >= e['cel'] for e in es)}/{len(es)}"
              f"  (a DD az indulás után: {sum((e['dd_inditas_utan'] or 0) >= e['cel'] for e in es)}/{len(es)})")
    veszt = [(e["parti"], d["n"], d["lap"], d["dd"], d["dd_max"], d["ok"][:70])
             for e in eredmeny for d in e["dontesek"] if d["dd"] is not None and d["dd"] < d["dd_max"]]
    print(f"DD-vesztő lapok: {len(veszt)}")
    for v in veszt:
        print("  ", *v)
    _osszesit_okok(eredmeny)


if __name__ == "__main__":
    sys.exit(main())
