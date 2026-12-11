"""SEMA_LAP_VEDES (a szerkesztő, 2026-12-11, a 112. tábla, színcserével: ♠↔♥, ♦↔♣; adu ♠).
A terv („kiaduzás → ♣ vesztőcsere (dobás: ♥) → ♦ ejtés”) élő egységének lapja, a kimagasodott
♣B, a ♠B ütésébe nem dobható el, pedig a LOPHATO_NYERO szerint ellopható nyerő (Dél kimutatott,
kint a ♠10 7): a dobás a lopás alatt is megtörténik. Védett, amíg elérhető (Nyugat ♦K-ja, Kelet
♦-t hívhat), és van másik dobás, amely legfeljebb egy ütésbe kerül."""
from kibic.domain import Lap
from kibic.motor import tervjatszo as tj
from kibic.motor import tervkonyvelo as tk

CS = {"S": "H", "H": "S", "D": "C", "C": "D"}


def L(c):
    return Lap.parse(CS[c[0]] + c[1:])


E = "SA S3 S2 HA HQ HJ H9 H6 H4 D5 CA CQ C6"
W = "SQ S9 S5 S4 H3 DJ D8 D6 D3 CK CT C9 C7"
S = "ST S8 S6 H8 H5 DA DK DQ D7 CJ C8 C5 C2"
N = "SK SJ S7 HK HT H7 H2 DT D9 D4 D2 C4 C3"
LEJATSZOTT = [("S", "DA"), ("W", "D3"), ("N", "D2"), ("E", "D5"), ("S", "DK"), ("W", "D6"), ("N", "D4"),
              ("E", "H4"), ("E", "HA"), ("S", "H5"), ("W", "H3"), ("N", "H2"), ("E", "HQ"), ("S", "H8"),
              ("W", "S4"), ("N", "HK"), ("N", "D9"), ("E", "S3"), ("S", "DQ"), ("W", "D8"), ("S", "ST"),
              ("W", "S5"), ("N", "S7"), ("E", "SA"), ("E", "HJ"), ("S", "D7")]
FOGL = {L(c) for c in ("DJ", "CA", "CK", "CQ", "CT")}


def _v():
    kezek = {u: {L(c) for c in x.split()} for u, x in zip("EWSN", (E, W, S, N))}
    j = tj.Jatek({u: set(k) for u, k in kezek.items()}, "E", "S", [], tj.Terv(()))
    for u, c in LEJATSZOTT:
        j.tesz(u, L(c))
    return tk.Vegrehajto(tk.KTerv([]), j)


def test_a_terv_lapja_vedett():
    v = _v()
    assert L("DJ") in v._lophato_lapok()
    assert v._dobas("W", FOGL) != L("DJ")


def test_kikapcsolva_a_regi(monkeypatch):
    monkeypatch.setitem(tk.SZABALY, "SEMA_LAP_VEDES", False)
    assert _v()._dobas("W", FOGL) == L("DJ")


def test_nem_foglalt_lap_nem_vedett():
    assert _v()._dobas("W", FOGL - {L("DJ")}) == L("DJ")


def test_elerhetetlen_lap_nem_vedett(monkeypatch):
    monkeypatch.setattr(tk.Vegrehajto, "_elerheto", lambda self, u, l: False)
    assert _v()._dobas("W", FOGL) == L("DJ")


def test_ha_minden_mas_dobas_dragabb(monkeypatch):
    monkeypatch.setattr(tk.Vegrehajto, "_dobas_ar", lambda self, l, k, lo: 2)
    assert _v()._dobas("W", FOGL) == L("DJ")


def test_elerheto_a_k_beutessel():
    v = _v()
    assert v._elerheto("W", L("DJ"))
