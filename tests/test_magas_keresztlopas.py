"""MAGAS_KERESZTLOPAS (a szerkesztő, 2026-12-17, 4E01 #2): keresztlopás kvázi magas adukkal.

Ha az aduink — a védők legfeljebb két magas aduja (biztos kiadók) kivételével — mind
nagyobbak a védők többi adujánál, mindegy, hogy aduzásra vagy lopásra használjuk őket. A
kiadók és a kiürítés után felváltva, magasan lopunk; a partner nyerőjére (♥K) valódi
vesztőt dobunk. Saját példa (nem könyvből): 4♠ Nyugattól, Észak ♣K-val indul.

    Nyugat ♠KDB10 ♥7 ♦ÁK432 ♣732      Kelet ♠9876 ♥ÁK654 ♦5 ♣Á54
    kint ♠Á5432 — az Á biztos kiadó, a ♠6 is nagyobb az ötösnél: minden adunk magas.
    ♣Á, ♥Á, ♦Á, ♥K (rá treff), ♦K (rá treff) és magas lopások: 11 ütés (aduzással 8)."""
from kibic.domain import Lap, Leosztas
from kibic.domain.kartya import Kez
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor.tervkonyvelo import lejatszik, szakasz_valtozatok, tervjeloltek
from kibic.motor.tervsema import Allas, magas_kereszt, peldanyok, technikak_betoltese
from kibic.solver.dds import lap_elemzes


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, lapok in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + r) for r in lapok}
    return ki


K = {"W": "KQJT.7.AK432.732", "E": "9876.AK654.5.A54",
     "N": "A54.QJT9.QJT.KQJ", "S": "32.832.9876.T986"}
LEAD = Lap.parse("CK")


def _allas(k=K):
    return Allas(felvevo="W", adu="S", kezek={"W": _kez(k["W"]), "E": _kez(k["E"])},
                 kint=(_kez(k["N"]) | _kez(k["S"])) - {LEAD}, cel=10, hatra=13, soron="E")


def test_a_szerepek_es_a_korok():
    m = magas_kereszt(_allas())
    # Nyugat a ♥-t lopja, Kelet a ♦-t; a kiürítés: a ♥Á és a ♦Á (a partner nyerői)
    assert (m["A"], m["B"]) == ("W", "E")
    assert [str(l) for l in m["KIURIT"]] == ["HA", "DA"]
    assert m["KIAD"] == 0 and m["D"] == 0
    assert set(m["SOR"]["W"]) == {"H"} and set(m["SOR"]["E"]) == {"D"}
    p = next(p for p in peldanyok(_allas(), technikak_betoltese()) if p.sema.azon == "MAGAS_KERESZTLOPAS")
    assert p.szin == "S"
    lop = [(k.hivo, k.lopo, k.szin) for k in p.korok if k.fajta == "lop"]
    assert lop[:2] == [("E", "W", "H"), ("W", "E", "D")]


def test_a_kis_adu_nem_magas():
    """A küszöb a védők legnagyobb nem-kiadó aduja: ♠6 kint — a ♠2 nem lop."""
    k = {"W": "KQJ2.7.AK432.732", "E": "T987.AK654.5.A54",
         "N": "A65.QJT9.QJT.KQJ", "S": "43.832.9876.T986"}
    m = magas_kereszt(_allas(k))
    assert Lap.parse("S2") not in m["MAGAS"]
    assert {str(l) for l in m["MAGAS"]} == {"SK", "SQ", "SJ", "ST", "S9", "S8", "S7"}


def test_harom_magas_adu_kint_nincs_sema():
    k = {"W": "QJT9.7.AK432.732", "E": "8765.AK654.5.A54",
         "N": "AK4.QJT9.QJT.KQJ", "S": "32.832.9876.T986"}
    assert magas_kereszt(_allas(k)) is not None          # ÁK kint: két magas adu még jó
    k2 = {"W": "JT98.7.AK432.732", "E": "7654.AK654.5.A54",
          "N": "AKQ.QJT9.QJT.KQJ", "S": "32.832.9876.T986"}
    assert magas_kereszt(_allas(k2)) is None


def test_tizenegy_utes_a_magas_keresztlopassal():
    w = Leosztas({u: Kez(frozenset(_kez(s))) for u, s in K.items()})
    k = Kontraktus(4, "S", "", "W")
    dd = lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k))
    for t in tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=3, ures=(12, 12)):
        for v in szakasz_valtozatok(t):
            if v.nev == "♠ magas keresztlopás → kiaduzás":
                naplo: list[str] = []
                n = lejatszik(v, w, "W", "S", [("N", LEAD)], dd, naplo, 10, [])
                szoveg = " | ".join(naplo)
                assert n == 11, szoveg
                assert "dobás nyerőre" in szoveg, szoveg
                assert "a lopáskörök sorrendje a hívás szerint" in szoveg, szoveg
                return
    raise AssertionError("nincs ilyen jelölt")


def test_dobas_nyerore_csak_ha_kell():
    """(a szerkesztő, 2026-12-17) a dobás nyerőre csak akkor, ha muszáj (nincs elég magas
    adu a lopásokra), vagy ha a dobott lap valódi vesztő (a sikeres dobás ütést hoz)."""
    w = Leosztas({u: Kez(frozenset(_kez(s))) for u, s in K.items()})
    k = Kontraktus(4, "S", "", "W")
    dd = lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k))
    for t in tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=3, ures=(12, 12)):
        for v in szakasz_valtozatok(t):
            if v.nev == "♠ magas keresztlopás → kiaduzás":
                naplo: list[str] = []
                lejatszik(v, w, "W", "S", [("N", LEAD)], dd, naplo, 10, [])
                dobasok = [x for x in naplo if "dobás nyerőre" in x]
                # csak a valódi vesztők (a treffek) mennek a nyerőkre — Kelet ♣54-e mellett
                # Nyugat treffjeit senki nem lopja
                assert dobasok and all("vesztőt dob (C" in x for x in dobasok), dobasok
                return
    raise AssertionError("nincs ilyen jelölt")
