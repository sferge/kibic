"""IMPASSZ_OKAFOGYOTT (a szerkesztő, 2026-12-08, a 89. tábla mintájára, saját leosztás):
a szöktetés köre elmarad, ha a figura, amely mellett játszanánk, már lement."""
import pytest

from kibic.domain import Lap
from kibic.motor import tervjatszo as tj
from kibic.motor import tervkonyvelo as tk
from kibic.motor.tervkonyvelo import KTerv, Vegrehajto
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, r in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + c) for c in r}
    return ki


KEZEK = {"N": _kez("AK2.AKQJ.AK2.Q98"), "S": _kez("543.432.543.K432"),
         "E": _kez("QJT.T9.QJ.AJT765"), "W": _kez("9876.8765.T9876.")}
L = Lap.parse


def _szoktetes():
    a = Allas(felvevo="N", adu="H", kezek={"N": set(KEZEK["N"]), "S": set(KEZEK["S"])},
              kint=KEZEK["E"] | KEZEK["W"], cel=10, hatra=13, soron="E")
    return next(p for p in peldanyok(a, technikak_betoltese())
                if p.sema.azon == "SZOKTETES" and p.szin == "C")


def _vegrehajto():
    # Kelet lehívja a ♣Á-t (♣2, Nyugat dob, ♣9), aztán ♣5, az asztal ♣3, Nyugat lop
    lapok = [("E", L("CA")), ("S", L("C2")), ("W", L("D6")), ("N", L("C9")),
             ("E", L("C5")), ("S", L("C3")), ("W", L("H5"))]
    j = tj.Jatek({u: set(KEZEK[u]) for u in "NESW"}, "N", "H", lapok, tj.Terv(()))
    return Vegrehajto(KTerv([_szoktetes()]), j)


def test_a_sema_a_k_fele_szoktet():
    p = _szoktetes()
    assert p.korok[0].fajta == "impassz" and p.korok[0].lap == L("CK") and p.korok[0].hivo == "N"


def test_az_asz_lement_a_d_marad(monkeypatch):
    monkeypatch.setitem(tk.SZABALY, "IMPASSZ_OKAFOGYOTT", True)
    v = _vegrehajto()
    assert v.lap("N") == L("C8")                 # a ♣D a ♣K mellett ütés
    assert v.egysegek[0].allapot == "siker"


def test_kikapcsolva_a_regi_viselkedes(monkeypatch):
    monkeypatch.setitem(tk.SZABALY, "IMPASSZ_OKAFOGYOTT", False)
    assert _vegrehajto().lap("N") == L("CQ")
