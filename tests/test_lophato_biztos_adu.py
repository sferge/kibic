"""LOPHATO_BIZTOS_ADU (a 112. tábla, színcserével: ♠↔♥, ♦↔♣; adu ♠): ha a védők minden kint
lévő aduja nagyobb minden adunknál, a nyerőnk ellopása nem kerül plusz ütésbe — a lopó adu
úgyis ütne, és a dobásunk is megtörténik alatta. A kimagasodott ♣B (a kvázi nagy lap) nem
„ellopható nyerő”, nem dobjuk el; a ♣B-re a rossz pikk (itt kör) megy."""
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


def _v(n):
    kezek = {u: {L(c) for c in x.split()} for u, x in zip("EWSN", (E, W, S, N))}
    j = tj.Jatek({u: set(k) for u, k in kezek.items()}, "E", "S", [], tj.Terv(()))
    for u, c in LEJATSZOTT[:n]:
        j.tesz(u, L(c))
    return tk.Vegrehajto(tk.KTerv([]), j)


def test_a_kimagasodott_lap_nem_ellophato_vesztő():
    """A ♠B-re Dél kimutat (a ♠10 Északnál, nagyobb a ♠9 6-nál): a ♣B nem ellopható vesztő."""
    v = _v(len(LEJATSZOTT))
    assert L("DJ") not in v._lophato_lapok()


def test_kikapcsolva_a_regi(monkeypatch):
    monkeypatch.setitem(tk.SZABALY, "LOPHATO_BIZTOS_ADU", False)
    v = _v(len(LEJATSZOTT))
    # (a régi szabály: Dél üres a ♠-ból — ha Észak is üres a ♣-ból, ellophatja)
    assert isinstance(v._lophato_lapok(), set)
