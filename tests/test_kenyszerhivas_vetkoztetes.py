"""KENYSZERHIVAS_VETKOZTETESSEL, DOB_LOP_KERESZT (a szerkesztő, 2026-12-19, 4R01 #2 —
színcserélt leosztás).

    Észak ♠KD982 ♥B9 ♦2 ♣ÁB752
    Nyugat ♠75 ♥8642 ♦9874 ♣D109      Kelet ♠64 ♥ÁK1073 ♦DB106 ♣K6
    Dél ♠ÁB103 ♥D5 ♦ÁK53 ♣843 — 4♠ Északtól; Kelet ♥1-gyel nyitott.

♥ÁK, a ♦D-t az asztal üti; ♦Á és két káró lopás Északnál (aduval az asztalra),
kiaduzás. A ♣Á a vetkőztetés (Kelet ♣6-ja leesik), a ♣ kiadást Kelet a ♣K-val üti, és
csak kőrt hívhat: Dél a ♣8-at dobja, Észak lop, a ♣7-et Dél lopja."""
from kibic.domain import Lap, Leosztas
from kibic.domain.kartya import Kez
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor.tervkonyvelo import lejatszik, szakasz_valtozatok, tervjeloltek
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese
from kibic.solver.dds import lap_elemzes


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, lapok in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + r) for r in lapok}
    return ki


K = {"N": "KQ982.J9.2.AJ752", "E": "64.AKT73.QJT6.K6",
     "S": "AJT3.Q5.AK53.843", "W": "75.8642.9874.QT9"}
L = [(u, Lap.parse(c)) for u, c in [("E", "HK"), ("S", "H5"), ("W", "H2"), ("N", "H9"),
                                     ("E", "HA"), ("S", "HQ"), ("W", "H4"), ("N", "HJ"), ("E", "DQ")]]


def _allas():
    jat = {l for _, l in L}
    return Allas(felvevo="N", adu="S", kezek={"N": _kez(K["N"]) - jat, "S": _kez(K["S"]) - jat},
                 kint=(_kez(K["E"]) | _kez(K["W"])) - jat, cel=10, hatra=11, soron="S",
                 kovetes={"S": "D", "N": "D"}, utes=[L[-1]])


def test_a_kenyszerhivas_egysege():
    p = next(p for p in peldanyok(_allas(), technikak_betoltese())
             if p.sema.azon == "KENYSZERHIVAS_VETKOZTETESSEL" and p.szin == "C")
    assert [k.fajta for k in p.korok] == ["lehiv", "kiad", "kiad"]
    assert str(p.korok[0].lap) == "CA" and p.korok[0].kiaduzas_utan


def test_vetkoztetes_kiadas_es_dob_lop():
    w = Leosztas({u: Kez(frozenset(_kez(s))) for u, s in K.items()})
    k = Kontraktus(4, "S", "", "N")
    dd = lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k))
    nev = "♦ asztalfordítás (lopás a hosszú adus kézben) → kiaduzás → ♣ kényszerhívás vetkőztetéssel"
    for t in tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=1, ures=(11, 11)):
        for v in szakasz_valtozatok(t):
            if v.nev == nev:
                naplo: list[str] = []
                jk: list = []
                n = lejatszik(v, w, "N", "S", list(L), dd, naplo, 10, jk)
                szoveg = " | ".join(naplo)
                assert "kényszerhívás vetkőztetéssel: lehiv CA" in szoveg, szoveg
                assert "dob-lop: C8" in szoveg, szoveg
                assert n == 10, szoveg
                return
    raise AssertionError("nincs ilyen jelölt")
