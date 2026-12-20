"""VESZTO_LEGJOBB_VEDES (a szerkesztő, 2026-12-20, 4E01 #2 — színcserélt leosztás, adu ♥).

    Nyugat (felvevő) ♠B9 ♥B94 ♦ÁK8 ♣DB   Kelet ♠Á8 ♥Á83 ♦9 ♣K (a 24. lapnál)
    kint ♠D 10 7 6 5, ♥Á 6 4 (Északnál az ♥Á)

A ♠-ben a felső lap nálunk van, de a második kört a ♠D viszi: 1 vesztő. A „legnagyobbat
hívják” számolás 0-t adott (a ♠D-t az Á, a ♠10-et a B ütötte volna) — a kiaduzás ezért
„belefért a keretbe”, Észak beütött az ♥Á-val és lehívta a pikket."""
from kibic.domain import Lap
from kibic.motor import tervjatszo as tj
from kibic.motor import tervkonyvelo as tk

K = {"N": "D9 D7 D2 CA C7 SQ ST S6 S2 HA H6 H4 H2", "E": "D4 D3 CK C9 C4 C2 SA S8 S3 HK HQ H8 H7",
     "S": "DQ DT D6 D5 CT C8 C6 C5 C3 SK S7 S5 H3", "W": "DA DK DJ D8 CQ CJ SJ S9 S4 HJ HT H9 H5"}
LEJATSZOTT = [("N", "S2"), ("E", "S3"), ("S", "SK"), ("W", "S4"), ("S", "D5"), ("W", "DK"), ("N", "D2"),
              ("E", "D4"), ("W", "H5"), ("N", "H2"), ("E", "HK"), ("S", "H3"), ("E", "C2"), ("S", "C3"),
              ("W", "CQ"), ("N", "C7"), ("W", "CJ"), ("N", "CA"), ("E", "C4"), ("S", "C5"), ("N", "D7"),
              ("E", "D3"), ("S", "D6"), ("W", "D8")]


def _v():
    kezek = {u: {Lap.parse(c) for c in x.split()} for u, x in K.items()}
    j = tj.Jatek({u: set(k) for u, k in kezek.items()}, "W", "H", [], tj.Terv(()))
    for u, c in LEJATSZOTT:
        j.tesz(u, Lap.parse(c))
    return tk.Vegrehajto(tk.KTerv([]), j)


def test_hosszvesztő_a_felso_lap_mogott():
    assert _v()._vedo_legjobb("S") == 1
    assert _v()._egyeb_vesztok() == 1


def test_kikapcsolva_a_ket_kezes_szamolas(monkeypatch):
    monkeypatch.setitem(tk.SZABALY, "VESZTO_LEGJOBB_VEDES", False)
    assert _v()._egyeb_vesztok() == 0
