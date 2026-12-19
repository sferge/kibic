"""A tervtár importja az adatbázisba (schema/060_tervtar.sql) — 1. lépés.

A felvevő tervjátékának tudása a táblákban LÁTHATÓ (HeidiSQL, a szerkesztő Tervtár
lapja); a kanonikus alak továbbra is:

  * a sémák: rendszerek/tervek/sema/technikak.yaml (a megjegyzéseikkel együtt),
  * a végrehajtási szabályok kapcsolói (KIBIC_K_*) és leírásuk (doc/kibic-beallitasok.md),
  * a paraméterek (a modulok számkonstansai),
  * az elvlisták (a dobás elvlistája: DOBAS_KIZAROLAGOS, DOBAS_SZEMPONTOK),
  * a fogalmak (a sémák kifejezéseinek nyelve).

A motor egyelőre nem innen olvas. Az import a táblák tartalmát teljesen felülírja.

    python -m kibic.cli.tervtarimport [--probafutas]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

GYOKER = Path(__file__).resolve().parents[3]
SEMA_FAJL = GYOKER / "rendszerek" / "tervek" / "sema" / "technikak.yaml"
BEALLITASOK = GYOKER / "doc" / "kibic-beallitasok.md"
PARAMETER_MODULOK = ("motor/tervkonyvelo.py", "motor/tervsema.py", "motor/tervfa.py",
                     "szolgaltatas/tervmuhely.py")
KAPCSOLO_MODULOK = PARAMETER_MODULOK + ("szolgaltatas/atjaro.py",)
FELTETEL_KULCSOK = (("alkalmazhato", "ALKALMAZHATO"), ("siker", "SIKER"), ("hozam", "HOZAM"),
                    ("kudarc_koltseg", "KUDARC_KOLTSEG"), ("hasznal", "HASZNAL"),
                    ("elfogyaszt", "ELFOGYASZT"))
KOR_OSZLOPOK = ("fajta", "ismetles", "hivo", "lopo", "szin", "lap")


def _str(x) -> str | None:
    if x is None:
        return None
    return x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)


def sema_megjegyzesek(szoveg: str) -> dict[str, str]:
    """A sémák saját megjegyzései: a `- technika:` / `- valtozat:` blokkon belüli
    `#` sorok (a szerkesztő leírása, a minta partik)."""
    ki: dict[str, list[str]] = {}
    azon = None
    for sor in szoveg.splitlines():
        m = re.match(r"^- (?:technika|valtozat):\s*(\S+)", sor)
        if m:
            azon = m.group(1)
            ki[azon] = []
            continue
        if azon and re.match(r"^\s+#", sor):
            ki[azon].append(sor.strip().lstrip("#").strip())
        elif azon and sor and not sor.startswith(" "):
            azon = None                          # a blokk vége (fájlszintű megjegyzés)
    return {k: "\n".join(v) for k, v in ki.items() if v}


def semak() -> list[dict]:
    import yaml
    from ..motor.tervsema import sema_feloldas
    szoveg = SEMA_FAJL.read_text(encoding="utf-8")
    megj = sema_megjegyzesek(szoveg)
    feloldva = sema_feloldas(SEMA_FAJL.parent)
    ki = []
    for i, nyers in enumerate(yaml.safe_load(szoveg) or []):
        azon = nyers.get("technika") or nyers.get("valtozat")
        s = feloldva[azon]                       # a változat is teljes alakjában (öröklés után)
        szerepek = [{"nev": n, "kifejezes": _str(k)} for n, k in (s.get("szerepek") or {}).items()]
        felt = []
        for kulcs, fajta in FELTETEL_KULCSOK:
            v = s.get(kulcs)
            if v is None:
                continue
            for j, k in enumerate(v if isinstance(v, list) else [v]):
                felt.append({"fajta": fajta, "sorrend": j, "kifejezes": _str(k), "hatas": None, "szoveg": None})
        for j, k in enumerate(s.get("kockazat") or []):
            felt.append({"fajta": "KOCKAZAT", "sorrend": j, "kifejezes": _str(k.get("feltetel")),
                         "hatas": _str(k.get("hatas")), "szoveg": k.get("szoveg") or k.get("nev")})
        korok = []
        for j, k in enumerate(s.get("korok") or []):
            egyeb = {x: y for x, y in k.items() if x not in KOR_OSZLOPOK}
            korok.append({"sorrend": j, **{x: _str(k.get(x)) for x in KOR_OSZLOPOK},
                          "egyeb": egyeb or None})
        elteres = None
        if nyers.get("alap"):
            elteres = ", ".join(list((nyers.get("felulir") or {}).keys()) + [k for k in nyers if k not in (
                "valtozat", "alap", "csalad", "nev", "rovid", "felulir")])
        ki.append({"azon": azon, "sorrend": i, "nev": s.get("nev"), "rovid": s.get("rovid"),
                   "csalad": nyers.get("csalad"), "alap": nyers.get("alap"), "elteres": elteres,
                   "leiras": megj.get(azon), "definicio": nyers, "szerepek": szerepek,
                   "feltetelek": felt, "korok": korok})
    return ki


def kapcsolo_leirasok() -> dict[str, str]:
    ki = {}
    if not BEALLITASOK.exists():
        return ki
    for sor in BEALLITASOK.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*`KIBIC_K_(\w+)`\s*\|[^|]*\|\s*(.*?)\s*\|\s*$", sor)
        if m:
            ki[m.group(1)] = m.group(2)
    return ki


def szabalyok() -> list[dict]:
    from ..motor import tervkonyvelo as tk
    leir = kapcsolo_leirasok()
    ki = {}
    forras = (GYOKER / "src" / "kibic" / "motor" / "tervkonyvelo.py").read_text(encoding="utf-8")
    for nev in tk.SZABALY:
        m = re.search(rf'getenv\("KIBIC_K_{nev}", "(\d)"\)', forras)
        ki[nev] = {"nev": nev, "modul": "tervkonyvelo", "alapertek": int(m.group(1)) if m else 1,
                   "leiras": leir.get(nev)}
    for mod in KAPCSOLO_MODULOK:
        szoveg = (GYOKER / "src" / "kibic" / mod).read_text(encoding="utf-8")
        for m in re.finditer(r'getenv\(\s*"KIBIC_K_(\w+)",\s*"(\d)"\)\s*!=', szoveg):
            ki.setdefault(m.group(1), {"nev": m.group(1), "modul": Path(mod).stem,
                                       "alapertek": int(m.group(2)), "leiras": leir.get(m.group(1))})
    return sorted(ki.values(), key=lambda x: (x["modul"], x["nev"]))


def parameterek() -> list[dict]:
    """A modulok számkonstansai: `NEV = 0.6`, ill. `NEV = float(os.getenv("KIBIC_...", "0.6"))`."""
    ki = []
    minta = re.compile(r'^([A-Z][A-Z0-9_]+)\s*=\s*(?:(?:int|float)\((?:_?os|__import__\("os"\))\.getenv\('
                       r'"(\w+)",\s*"(-?[\d.]+)"\)\)|(-?\d+(?:\.\d+)?))\s*(?:#\s*(.*))?$')
    for mod in PARAMETER_MODULOK:
        sorok = (GYOKER / "src" / "kibic" / mod).read_text(encoding="utf-8").splitlines()
        for i, sor in enumerate(sorok):
            m = minta.match(sor)
            if not m:
                continue
            leiras = m.group(5)
            if not leiras and i and sorok[i - 1].lstrip().startswith("#"):
                leiras = sorok[i - 1].strip().lstrip("#").strip()
            ki.append({"nev": m.group(1), "modul": Path(mod).stem, "ertek": m.group(3) or m.group(4),
                       "kornyezet": m.group(2), "leiras": leiras})
    return ki


def elvlistak() -> list[dict]:
    from ..motor import tervkonyvelo as tk
    ki = []
    for lista in ("DOBAS_KIZAROLAGOS", "DOBAS_SZEMPONTOK"):
        for i, (nev, kapcsolo, szoveg) in enumerate(getattr(tk, lista)):
            ki.append({"lista": lista, "sorrend": i, "nev": nev, "kapcsolo": kapcsolo, "szoveg": szoveg})
    return ki


def fogalmak() -> list[dict]:
    from ..motor.tervsema import Allas, fogalmak as fv
    a = Allas(felvevo="S", adu="S", kezek={"S": set(), "N": set()}, kint=set(), cel=10, hatra=13, soron="S")
    ki = []
    for nev, f in fv(a).items():
        d = getattr(f, "__doc__", None) if getattr(f, "__name__", "") != "<lambda>" else None
        ki.append({"nev": nev, "leiras": " ".join((d or "").split()) or None})
    return sorted(ki, key=lambda x: x["nev"])


def adatok() -> dict:
    return {"semak": semak(), "szabalyok": szabalyok(), "parameterek": parameterek(),
            "elvlistak": elvlistak(), "fogalmak": fogalmak()}


TABLAK = ("terv_sema_kor", "terv_sema_feltetel", "terv_sema_szerep", "terv_sema",
          "terv_szabaly", "terv_parameter", "terv_elvlista", "terv_fogalom")


def ir(cur, d: dict) -> dict:
    """A táblák teljes felülírása; vissza: soronkénti darabszám."""
    for t in TABLAK:
        cur.execute(f"DELETE FROM {t}")
    n = dict.fromkeys(TABLAK, 0)
    for s in d["semak"]:
        cur.execute("INSERT INTO terv_sema (azon, csalad, alap, elteres, sorrend, nev, rovid, leiras, definicio)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (s["azon"], s["csalad"], s["alap"], s["elteres"], s["sorrend"], s["nev"], s["rovid"], s["leiras"],
                     json.dumps(s["definicio"], ensure_ascii=False)))
        n["terv_sema"] += 1
        for i, r in enumerate(s["szerepek"]):
            cur.execute("INSERT INTO terv_sema_szerep (sema_azon, sorrend, nev, kifejezes) VALUES (%s, %s, %s, %s)",
                        (s["azon"], i, r["nev"], r["kifejezes"]))
            n["terv_sema_szerep"] += 1
        for f in s["feltetelek"]:
            cur.execute("INSERT INTO terv_sema_feltetel (sema_azon, fajta, sorrend, kifejezes, hatas, szoveg)"
                        " VALUES (%s, %s, %s, %s, %s, %s)",
                        (s["azon"], f["fajta"], f["sorrend"], f["kifejezes"], f["hatas"], f["szoveg"]))
            n["terv_sema_feltetel"] += 1
        for k in s["korok"]:
            cur.execute("INSERT INTO terv_sema_kor (sema_azon, sorrend, fajta, ismetles, hivo, lopo, szin, lap, egyeb)"
                        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                        (s["azon"], k["sorrend"], k["fajta"], k["ismetles"], k["hivo"], k["lopo"], k["szin"],
                         k["lap"], json.dumps(k["egyeb"], ensure_ascii=False) if k["egyeb"] else None))
            n["terv_sema_kor"] += 1
    for r in d["szabalyok"]:
        cur.execute("INSERT INTO terv_szabaly (nev, modul, alapertek, leiras) VALUES (%s, %s, %s, %s)",
                    (r["nev"], r["modul"], r["alapertek"], r["leiras"]))
        n["terv_szabaly"] += 1
    for p in d["parameterek"]:
        cur.execute("INSERT INTO terv_parameter (nev, modul, ertek, kornyezet, leiras) VALUES (%s, %s, %s, %s, %s)",
                    (p["nev"], p["modul"], p["ertek"], p["kornyezet"], p["leiras"]))
        n["terv_parameter"] += 1
    for e in d["elvlistak"]:
        cur.execute("INSERT INTO terv_elvlista (lista, sorrend, nev, kapcsolo, szoveg) VALUES (%s, %s, %s, %s, %s)",
                    (e["lista"], e["sorrend"], e["nev"], e["kapcsolo"], e["szoveg"]))
        n["terv_elvlista"] += 1
    for f in d["fogalmak"]:
        cur.execute("INSERT INTO terv_fogalom (nev, leiras) VALUES (%s, %s)", (f["nev"], f["leiras"]))
        n["terv_fogalom"] += 1
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="A tervtár importja (sémák, szabályok, paraméterek)")
    ap.add_argument("--probafutas", action="store_true", help="Mindent lefuttat, de a végén visszagörget")
    ap.add_argument("--adatbazis", default=os.getenv("KIBIC_DB", "kibic"))
    ap.add_argument("--host", default=os.getenv("KIBIC_HOST", "localhost"))
    ap.add_argument("--user", default=os.getenv("KIBIC_USER", "kibic"))
    ap.add_argument("--jelszo", default=os.getenv("KIBIC_PASS", ""))
    a = ap.parse_args(argv)
    from .rendszerimport import _kapcsolat
    d = adatok()
    conn = _kapcsolat(a)
    try:
        n = ir(conn.cursor(), d)
        if a.probafutas:
            conn.rollback()
        else:
            conn.commit()
    finally:
        conn.close()
    print(("PRÓBAFUTÁS — visszagörgetve. " if a.probafutas else "") +
          ", ".join(f"{t}: {db}" for t, db in n.items()), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
