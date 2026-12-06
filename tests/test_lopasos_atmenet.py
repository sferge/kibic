"""LOPASOS_ATMENET (a szerkesztő, 2026-12-06, az 54. tábla): a színenkénti elemzőben egy
kezünknek lopásos átmenete van, ha egy mellékszínből üres, van adója, és a védőknél még
van abból a színből (kezenként legfeljebb egy).

Saját leosztás (4♥ Dél, Észak hív; csak a rövidebb adus kéz lopása átmenet): Dél ♠KD ♥B109 ♦6, Észak ♥8 ♦KD1094, kint ♠Á10954
♦ÁB87532 közül 12 lap. A ♦ 1 ütése (≤1 vesztés) biztos: az ♦Á után a védő pikkjére
Észak lop, és a ♦D-re Dél pikket dob. Eddig az elemző Északra 0 átmenetet számolt (0%)."""
from kibic.domain import Lap
from kibic.motor import tervkonyvelo as tk
from kibic.motor.tervsema import Allas, technikak_betoltese


def _kez(s: str) -> set[Lap]:
    return {Lap(sz, r) for sz, rr in zip("SHDC", s.split(".")) for r in rr}


def _allas() -> Allas:
    S, N = _kez("KQ.JT9.6."), _kez(".8.KQT94.")
    kint = _kez("AT954..AJ87532.") - {Lap("D", "2")}
    return Allas(felvevo="S", adu="H", kezek={"S": S, "N": N}, kint=kint, cel=10, hatra=6,
                 soron="N", kovetes={})


def test_lopasos_atmenet_szamol():
    a = _allas()
    assert tk.lopasos_atmenet(a.kezek["N"], list(a.kint), "H", "D") == 1
    assert tk.lopasos_atmenet(a.kezek["S"], list(a.kint), "H", "D") == 0   # nem üres mellékszínből


def test_kimagasitas_lopasos_atmenettel(monkeypatch):
    T = technikak_betoltese()
    p = tk.szinkezeles_peldany(_allas(), T, "D", 1, 1, None, esely_min=-1)
    assert p is not None and float(p.szerepek["esely"]) == 1.0
    monkeypatch.setitem(tk.SZABALY, "LOPASOS_ATMENET", False)
    p = tk.szinkezeles_peldany(_allas(), T, "D", 1, 1, None, esely_min=-1)
    assert p is None or float(p.szerepek["esely"]) == 0.0
