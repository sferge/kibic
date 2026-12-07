"""KERESZTLOPAS (a szerkesztő, 2026-12-07): mindkét kéz lop — A az SZ színt, B az Y színt.

Saját példa (a 46. tábla az ♦Á kiütése után): Dél ♠KD ♥B1093, kárója nincs; Észak ♥876
♦D1094, pikkje nincs; kint a ♥KD (mindkettő a mieink fölött). Dél lopja a kárót, Észak a
pikket — a hosszú adus kéz (Dél) is lop: a kint lévő aduk úgyis ütnek."""
from kibic.domain import Lap
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese


def _kez(s: str) -> set:
    return {Lap(sz, r) for sz, rr in zip("SHDC", s.split(".")) for r in rr}


def test_keresztlopas_peldany():
    a = Allas(felvevo="S", adu="H", kezek={"S": _kez("KQ.JT93.."), "N": _kez(".876.QT94.")},
              kint=_kez("AT95.KQ.J875."), cel=10, hatra=7, soron="N", kovetes={})
    kl = [p for p in peldanyok(a, technikak_betoltese()) if p.sema.azon == "KERESZTLOPAS"]
    assert len(kl) == 1                                   # egyszer, nem mindkét színről
    p = kl[0]
    assert {p.szin, p.szerepek["Y"]} == {"S", "D"}
    lopok = {(k.szin, k.lopo) for k in p.korok}
    assert lopok == {("S", "N"), ("D", "S")}              # Észak a pikket, Dél a kárót lopja
    assert p.rovid.endswith("keresztlopás")


def test_nincs_keresztlopas_egyiranyu_lopasnal():
    # Észak üres pikkben, de Dél nem üres semmiből: ez csak „lopás a rövid kézben”
    a = Allas(felvevo="S", adu="H", kezek={"S": _kez("KQ.JT93.6."), "N": _kez(".876.QT94.")},
              kint=_kez("AT9.KQ.J875.2"), cel=10, hatra=7, soron="N", kovetes={})
    assert not [p for p in peldanyok(a, technikak_betoltese()) if p.sema.azon == "KERESZTLOPAS"]
