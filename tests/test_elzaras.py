"""ELZARAS, KOZOS_LAP_ATMENET (a szerkesztő, 2026-12-19, 4B01 #11 — színcserélt leosztás).

    Észak ♠852 ♥ÁKB5 ♦952 ♣K53
    Nyugat ♠B ♥10963 ♦Á1076 ♣10876      Kelet ♠D97 ♥D87 ♦DB8 ♣DB92
    Dél ♠ÁK10643 ♥42 ♦K43 ♣Á4 — 4♠ Délről, Nyugat ♣6-tal indul.

Az elzárandó védő Kelet: a hívása átmegy a ♦K-n (a ♦Á kint). Az adu ezért színkezelés,
az elzárásra: ha az impassz nem ül, Nyugat üt. Átmenet az asztalra a ♥Á-val (a lopásos
kimagasítás köre), a ♣K a ♥B-hez marad. 11 ütés."""
from kibic.domain import Lap, Leosztas
from kibic.domain.kartya import Kez
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor.tervfogas import elzarando
from kibic.motor.tervkonyvelo import lejatszik, szakasz_valtozatok, tervjeloltek
from kibic.motor.tervsema import Allas, technikak_betoltese
from kibic.solver.dds import lap_elemzes


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, lapok in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + r) for r in lapok}
    return ki


K = {"N": "852.AKJ5.952.K53", "E": "Q97.Q87.QJ8.QJ92",
     "S": "AKT643.42.K43.A4", "W": "J.T963.AT76.T876"}
L = [(u, Lap.parse(c)) for u, c in [("W", "C6"), ("N", "C3"), ("E", "CJ"), ("S", "CA")]]


def _allas(k=None):
    k = k or K
    jat = {l for _, l in L}
    return Allas(felvevo="S", adu="S", kezek={"N": _kez(k["N"]) - jat, "S": _kez(k["S"]) - jat},
                 kint=(_kez(k["E"]) | _kez(k["W"])) - jat, cel=10, hatra=12, soron="S")


def test_az_elzarando_vedo_kelet():
    assert elzarando(_allas()) == ("V2", "E", "D")


def test_veszelyes_vedo_nelkul_nincs_elzaras():
    # a ♦K helyett ♦Á Délnél (a ♦K Nyugatnál): egyik védő hívása sem megy át figurán
    k = dict(K, S="AKT643.42.A43.A4", W="J.T963.KT76.T876")
    assert elzarando(_allas(k)) is None


def test_adu_elzarassal_es_kozos_lap_atmenet():
    w = Leosztas({u: Kez(frozenset(_kez(s))) for u, s in K.items()})
    k = Kontraktus(4, "S", "", "S")
    dd = lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k))
    nev = "♠ színkezelés (6 ütés, ≤1 vesztés) → ♥ lopásos kimagasítás → kiaduzás → ♦ szöktetés"
    for t in tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=1, ures=(12, 12)):
        for v in szakasz_valtozatok(t):
            if v.nev == nev:
                naplo: list[str] = []
                jk: list = []
                n = lejatszik(v, w, "S", "S", list(L), dd, naplo, 10, jk)
                szoveg = " | ".join(naplo)
                assert "átmenet HA — egyben ♥ lopásos kimagasítás köre" in szoveg, szoveg
                assert "a színkezelés szerint: ST" in szoveg, szoveg        # az impassz
                assert n == 11, szoveg
                return
    raise AssertionError("nincs ilyen jelölt")
