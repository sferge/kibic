"""A RENDSZERSZERKESZTŐ Tervtár lapja (GET /szerkeszto, Tervtár) — 1. lépés: csak olvas.

A felvevő tervjátékának tudása a schema/060_tervtar.sql tábláiból (az import:
python -m kibic.cli.tervtarimport):

  * a sémák listája (azonosító, rövid név, leírás), és egy séma részletei: szerepek,
    feltételek (alkalmazható, siker, hozam, kockázat …), körök, a teljes definíció;
  * a végrehajtási szabályok kapcsolói (KIBIC_K_*) a leírásukkal;
  * a paraméterek (küszöbök, számok) és a környezeti változójuk;
  * az elvlisták (a dobás elvlistája) sorrendben;
  * a fogalmak (a sémák kifejezéseinek nyelve).

A tartalom itt nem szerkeszthető: a kanonikus alak a YAML és a kód.
"""
from __future__ import annotations

import json

from .szerkeszto import SzerkesztoHiba


def _sorok(cur, sql: str, arg=()) -> list[tuple]:
    cur.execute(sql, arg)
    return list(cur.fetchall())


def _json(x):
    if x is None or isinstance(x, (dict, list)):
        return x
    try:
        return json.loads(x)
    except (TypeError, ValueError):
        return x


def tervtar_semak(conn) -> list[dict]:
    cur = conn.cursor()
    db = {}
    for azon, fajta, n in _sorok(cur, "SELECT sema_azon, fajta, COUNT(*) FROM terv_sema_feltetel"
                                      " GROUP BY sema_azon, fajta"):
        db.setdefault(azon, {})[fajta] = n
    korok = dict(_sorok(cur, "SELECT sema_azon, COUNT(*) FROM terv_sema_kor GROUP BY sema_azon"))
    ki = []
    for azon, rovid, nev, leiras, csalad, alap, elteres in _sorok(
            cur, "SELECT azon, rovid, nev, leiras, csalad, alap, elteres FROM terv_sema ORDER BY sorrend"):
        ki.append({"id": azon, "short": rovid, "name": nev, "family": csalad, "base": alap, "differs": elteres,
                   "summary": (leiras or "").split("\n")[0] or None,
                   "rounds": korok.get(azon, 0), "conditions": db.get(azon, {}),
                   "risk": db.get(azon, {}).get("KOCKAZAT", 0)})
    return ki


def tervtar_sema(conn, azon: str) -> dict:
    cur = conn.cursor()
    r = _sorok(cur, "SELECT azon, rovid, nev, leiras, definicio, csalad, alap, elteres FROM terv_sema"
                    " WHERE azon=%s", (azon,))
    if not r:
        raise SzerkesztoHiba(f"nincs ilyen séma: {azon}")
    azon, rovid, nev, leiras, definicio, csalad, alap, elteres = r[0]
    szerepek = [{"name": n, "expr": k} for n, k in _sorok(
        cur, "SELECT nev, kifejezes FROM terv_sema_szerep WHERE sema_azon=%s ORDER BY sorrend", (azon,))]
    felt = [{"kind": f, "expr": k, "effect": h, "text": s} for f, k, h, s in _sorok(
        cur, "SELECT fajta, kifejezes, hatas, szoveg FROM terv_sema_feltetel WHERE sema_azon=%s"
             " ORDER BY fajta, sorrend", (azon,))]
    korok = [{"kind": f, "repeat": i, "leader": h, "ruffer": l, "suit": s, "card": lap, "other": _json(e)}
             for f, i, h, l, s, lap, e in _sorok(
                 cur, "SELECT fajta, ismetles, hivo, lopo, szin, lap, egyeb FROM terv_sema_kor"
                      " WHERE sema_azon=%s ORDER BY sorrend", (azon,))]
    return {"id": azon, "short": rovid, "name": nev, "family": csalad, "base": alap, "differs": elteres,
            "description": leiras, "roles": szerepek,
            "conditions": felt, "rounds": korok, "definition": _json(definicio)}


def tervtar_szabalyok(conn) -> list[dict]:
    return [{"name": n, "module": m, "default": bool(a), "env": f"KIBIC_K_{n}", "description": l}
            for n, m, a, l in _sorok(conn.cursor(), "SELECT nev, modul, alapertek, leiras FROM terv_szabaly"
                                                    " ORDER BY modul, nev")]


def tervtar_parameterek(conn) -> list[dict]:
    return [{"name": n, "module": m, "value": e, "env": k, "description": l}
            for n, m, e, k, l in _sorok(conn.cursor(), "SELECT nev, modul, ertek, kornyezet, leiras"
                                                       " FROM terv_parameter ORDER BY modul, nev")]


def tervtar_elvlistak(conn) -> dict:
    ki: dict[str, list] = {}
    for lista, n, k, s in _sorok(conn.cursor(), "SELECT lista, nev, kapcsolo, szoveg FROM terv_elvlista"
                                                " ORDER BY lista, sorrend"):
        ki.setdefault(lista, []).append({"name": n, "switch": k, "text": s})
    return ki


def tervtar_fogalmak(conn) -> list[dict]:
    return [{"name": n, "description": l}
            for n, l in _sorok(conn.cursor(), "SELECT nev, leiras FROM terv_fogalom ORDER BY nev")]
