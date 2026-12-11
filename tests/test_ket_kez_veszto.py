"""KET_KEZ_VESZTO (a szerkesztő, 2026-12-11, a 115. tábla, színcserével: ♠↔♥, ♦↔♣; adu ♠):
„a terv a két kézre együtt értendő — ütésenként, amibe mindkét kéz ad”. A 41. lapnál Kelet
♥32 ♠9, Nyugat ♥D9 ♦10; kint a ♥K B 10, a ♠10 (Északnál). A mellékszín-vesztők: egy (a ♥K;
a második kört Nyugat ♥D-je megfogja), nem kettő (Kelet két kis kőrje) — így a
VESZTO_A_KIUTES_ELOTT nem várakoztat (1 kiadandó adu + 1 vesztő a 2-es keretben)."""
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
              ("W", "S4"), ("N", "HK"), ("N", "S7"), ("E", "SA"), ("S", "S8"), ("W", "S5"), ("E", "HJ"),
              ("S", "S6"), ("W", "D8"), ("N", "H7"), ("E", "CA"), ("S", "C2"), ("W", "C9"), ("N", "C3"),
              ("E", "CQ"), ("S", "C8"), ("W", "C7"), ("N", "C4"), ("E", "C6"), ("S", "C5"), ("W", "CK"),
              ("N", "D9"), ("W", "DJ"), ("N", "DT"), ("E", "H6"), ("S", "D7")]


def _v():
    kezek = {u: {L(c) for c in x.split()} for u, x in zip("EWSN", (E, W, S, N))}
    j = tj.Jatek({u: set(k) for u, k in kezek.items()}, "E", "S", [], tj.Terv(()))
    for u, c in LEJATSZOTT:
        j.tesz(u, L(c))
    return tk.Vegrehajto(tk.KTerv([]), j)


def test_ket_kez_egy_veszto():
    assert _v()._egyeb_vesztok() == 1


def test_kikapcsolva_a_regi(monkeypatch):
    monkeypatch.setitem(tk.SZABALY, "KET_KEZ_VESZTO", False)
    assert _v()._egyeb_vesztok() == 2


def test_adu_leallas_feltetel_bedobas(monkeypatch):
    """ADU_LEALLAS_FELTETEL (a szerkesztő, 2026-12-11): a kint lévő ♠10 magasabb a ♠9-nél,
    de nem minden ütésünk magas (8 ütésünk van, a mellékszínekben nincs felső lap) — az
    adukör nem áll le: a ♠9-re Észak üt, és a ♥K B-ből kell hívnia a ♥D 9 felé (bedobás)."""
    v = _v()
    v.cel = 9
    assert v._csak_magas_adu_kint()
    assert not v._adu_leallas()
    monkeypatch.setitem(tk.SZABALY, "ADU_LEALLAS_FELTETEL", False)
    assert v._adu_leallas()
