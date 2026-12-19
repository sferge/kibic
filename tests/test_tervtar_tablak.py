"""A tervtár táblái (schema/060_tervtar.sql) — sqlite-tal utánzott adatbázison, a valódi
YAML-lal és kóddal (cli/tervtarimport.py), és a szerkesztő Tervtár lapjának olvasói."""
import sqlite3

import pytest

from kibic.cli import tervtarimport as ti
from kibic.motor import tervkonyvelo as tk
from kibic.motor.tervsema import technikak_betoltese
from kibic.szolgaltatas import tervtar_szerk as ts
from kibic.szolgaltatas.szerkeszto import SzerkesztoHiba


class _Conn:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")

    def cursor(self):
        c = self.db.cursor()

        class K:
            def execute(self, sql, arg=()):
                return c.execute(sql.replace("%s", "?"), list(arg))

            def fetchall(self):
                return c.fetchall()

            def fetchone(self):
                return c.fetchone()
        return K()


def adatbazis() -> _Conn:
    k = _Conn()
    c = k.db
    c.execute("CREATE TABLE terv_sema (id INTEGER PRIMARY KEY, azon TEXT UNIQUE, sorrend INT, nev TEXT,"
              " rovid TEXT, leiras TEXT, definicio TEXT, aktiv INT DEFAULT 1)")
    c.execute("CREATE TABLE terv_sema_szerep (id INTEGER PRIMARY KEY, sema_azon TEXT, sorrend INT, nev TEXT,"
              " kifejezes TEXT)")
    c.execute("CREATE TABLE terv_sema_feltetel (id INTEGER PRIMARY KEY, sema_azon TEXT, fajta TEXT, sorrend INT,"
              " kifejezes TEXT, hatas TEXT, szoveg TEXT)")
    c.execute("CREATE TABLE terv_sema_kor (id INTEGER PRIMARY KEY, sema_azon TEXT, sorrend INT, fajta TEXT,"
              " ismetles TEXT, hivo TEXT, lopo TEXT, szin TEXT, lap TEXT, egyeb TEXT)")
    c.execute("CREATE TABLE terv_szabaly (id INTEGER PRIMARY KEY, nev TEXT UNIQUE, modul TEXT, alapertek INT,"
              " leiras TEXT)")
    c.execute("CREATE TABLE terv_parameter (id INTEGER PRIMARY KEY, nev TEXT, modul TEXT, ertek TEXT,"
              " kornyezet TEXT, leiras TEXT)")
    c.execute("CREATE TABLE terv_elvlista (id INTEGER PRIMARY KEY, lista TEXT, sorrend INT, nev TEXT,"
              " kapcsolo TEXT, szoveg TEXT)")
    c.execute("CREATE TABLE terv_fogalom (id INTEGER PRIMARY KEY, nev TEXT UNIQUE, leiras TEXT)")
    ti.ir(k.cursor(), ti.adatok())
    c.commit()
    return k


@pytest.fixture(scope="module")
def conn():
    return adatbazis()


def test_minden_sema_bekerul(conn):
    semak = ts.tervtar_semak(conn)
    # a YAML minden bejegyzése (technika és változat)
    assert {s["id"] for s in semak} >= set(technikak_betoltese())
    m = next(s for s in semak if s["id"] == "MAGAS_KERESZTLOPAS")
    assert m["short"] == "magas keresztlopás" and m["rounds"] == 11
    assert m["summary"].startswith("A szerkesztő (2026-12-17, 4E01 #2)")


def test_egy_sema_reszletei(conn):
    s = ts.tervtar_sema(conn, "MAGAS_KERESZTLOPAS")
    assert [r["name"] for r in s["roles"]] == ["A", "B", "RX", "RY", "KIAD", "KIURIT"]
    assert {"kind": "SIKER", "expr": "RX + RY >= 1", "effect": None, "text": None} in s["conditions"]
    assert s["rounds"][0] == {"kind": "lehiv", "repeat": "hossz(KIURIT)", "leader": None, "ruffer": None,
                              "suit": None, "card": "KIURIT", "other": None}
    assert s["rounds"][1]["suit"] == "mk_szin(A, 0)" and s["rounds"][1]["ruffer"] == "A"
    assert s["definition"]["technika"] == "MAGAS_KERESZTLOPAS"
    with pytest.raises(SzerkesztoHiba):
        ts.tervtar_sema(conn, "NINCS_ILYEN")


def test_szabalyok_parameterek_elvlistak_fogalmak(conn):
    sz = {x["name"]: x for x in ts.tervtar_szabalyok(conn)}
    assert set(tk.SZABALY) <= set(sz)
    assert sz["MAGAS_KERESZT_LOPO"]["description"].startswith("A szerkesztő, 2026-12-17")
    assert sz["ADU_LEALLAS_KERET"]["default"] is False            # alapból ki
    assert "NYERO_OSSZEVETES" in sz and sz["NYERO_OSSZEVETES"]["module"] == "tervmuhely"
    p = {x["name"]: x for x in ts.tervtar_parameterek(conn)}
    assert p["ELOK_FELULLOPAS_KUSZOB"]["value"] == "0.20"
    assert p["ELOK_FELULLOPAS_KUSZOB"]["env"] == "KIBIC_ELOK_FELULLOPAS_KUSZOB"
    e = ts.tervtar_elvlistak(conn)
    assert [x["name"] for x in e["DOBAS_SZEMPONTOK"]] == [n for n, _, _ in tk.DOBAS_SZEMPONTOK]
    f = {x["name"] for x in ts.tervtar_fogalmak(conn)}
    assert {"hossz", "felettunk", "mk", "mk_szin"} <= f


def test_az_import_megismetelheto(conn):
    """A második import ugyanazt adja (a táblák teljes felülírása)."""
    elotte = len(ts.tervtar_semak(conn))
    ti.ir(conn.cursor(), ti.adatok())
    assert len(ts.tervtar_semak(conn)) == elotte
