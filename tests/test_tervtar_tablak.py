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
    c.execute("CREATE TABLE terv_sema (id INTEGER PRIMARY KEY, azon TEXT UNIQUE, csalad TEXT, alap TEXT, elteres TEXT, sorrend INT, nev TEXT,"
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


def test_csaladok_es_valtozatok(conn):
    semak = {s["id"]: s for s in ts.tervtar_semak(conn)}
    assert all(s["family"] for s in semak.values())                 # minden séma családban
    e = semak["SZOKTETES_ELOKESZITVE"]
    assert (e["family"], e["base"]) == ("SZOKTETES", "SZOKTETES")
    assert "korok_elotte" in e["differs"] and "szerepek" in e["differs"]
    for v, a in (("BEDOBAS_IMPASSZ", "IMPASSZ_VILLA"), ("KERESZTLOPAS_KIURITESSEL", "KERESZTLOPAS"),
                 ("LOPAS_ROVID_KIENGEDESSEL", "LOPAS_ROVID_KEZBEN")):
        assert semak[v]["base"] == a and semak[v]["family"] == semak[a]["family"]
    # a változat részletei a feloldott (teljes) alakban: az alap szerepei és körei is
    r = ts.tervtar_sema(conn, "SZOKTETES_ELOKESZITVE")
    nevek = [x["name"] for x in r["roles"]]
    assert {"F", "V", "VK", "HK", "FELETTE", "KISERO", "EM1", "NYADU"} <= set(nevek)
    assert [k["kind"] for k in r["rounds"]] == ["lop", "lehiv", "lop", "lop", "lehiv", "lehiv", "impassz", "lehiv"]
    assert r["definition"]["alap"] == "SZOKTETES"


def test_oroklodes_osszefesules(tmp_path):
    """A felülírás: szerepek összefésülése (függőségi sorrendben), `_elotte`, `_plusz`."""
    from kibic.motor.tervsema import sema_feloldas
    (tmp_path / "technikak.yaml").write_text(
        "- technika: ALAP\n"
        "  szerepek: {F: 'f()', R: 'g(F)'}\n"
        "  alkalmazhato: ['van(F)']\n"
        "  korok: [{fajta: lehiv, lap: F}]\n"
        "- valtozat: VALT\n"
        "  alap: ALAP\n"
        "  felulir:\n"
        "    szerepek: {R: 'h(F, U)', U: 'u()'}\n"
        "    alkalmazhato_plusz: ['van(U)']\n"
        "    korok_elotte: [{fajta: lop, hivo: U}]\n", encoding="utf-8")
    d = sema_feloldas(tmp_path)["VALT"]
    assert list(d["szerepek"]) == ["F", "U", "R"]                   # R az U után (hivatkozik rá)
    assert d["szerepek"]["R"] == "h(F, U)"
    assert d["alkalmazhato"] == ["van(F)", "van(U)"]
    assert [k["fajta"] for k in d["korok"]] == ["lop", "lehiv"]


def test_lopas_rovid_egy_sema_kiadassal():
    """A LOPAS_ROVID_KEZBEN és a volt LOPAS_ROVID_KIADASSAL egy séma (KIAD = 0 / 1): kiadás
    nélkül biztos egység, kiadással a siker a védők hosszán múlik (♣ÁKB2 / ♣543)."""
    from kibic.domain import Lap
    from kibic.motor.tervkonyvelo import biztos_egyseg
    from kibic.motor.tervsema import Allas, peldanyok

    def kez(s):
        return {Lap.parse(sz + r) for sz, l in zip("SHDC", s.split(".")) for r in l}
    T = technikak_betoltese()
    assert "LOPAS_ROVID_KIADASSAL" not in T
    for nyugat, kiad in (("AK2.KQJ.AKQ.AKJ2", 1), ("AK2.KQJ.AKQ.AKQ2", 0)):
        W, E = kez(nyugat), kez("QJT9.A32.432.543")
        kint = {Lap.parse(sz + r) for sz in "SHDC" for r in "23456789TJQKA"} - W - E
        a = Allas(felvevo="W", adu="H", kezek={"W": W, "E": E}, kint=kint, cel=10, hatra=13, soron="W")
        p = next(p for p in peldanyok(a, T) if p.sema.azon == "LOPAS_ROVID_KEZBEN" and p.szin == "C")
        assert p.szerepek["KIAD"] == kiad
        assert [k.fajta for k in p.korok].count("kiad") == kiad
        assert biztos_egyseg(p) is (kiad == 0)
        assert p.rovid == ("♣ lopás a rövid kézben (kiadás után)" if kiad else "♣ lopás a rövid kézben")
