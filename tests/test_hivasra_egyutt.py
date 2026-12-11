"""HIVASRA_EGYUTT (a szerkesztő, 2026-12-11, a 108. tábla): a védő hívására a két kezünk
lapjáról egyszerre dönt a terv — a döntés a folyó ütés minden még nem tett kezünkre szól,
a második kezünknél nem számol újra."""
from types import SimpleNamespace

from kibic.domain import Lap
from kibic.szolgaltatas import tervmuhely as tm


def _h(lejatszott):
    return SimpleNamespace(felvevo="E", asztal="W",
                           lejatszott=[(u, Lap.parse(l)) for u, l in lejatszott])


ELSO = [("S", "DA"), ("W", "D3"), ("N", "D2"), ("E", "D5"), ("S", "DK")]


def test_nincs_dontes_mindket_kezunkre_szol():
    """Dél ♦K-jára Nyugat (5.) és Kelet (7.) is a szokásos lapot teszi: mindkettő rögzítve."""
    assert tm._egyutt(_h(ELSO), None) == [[5, "W", None, None], [7, "E", None, None]]


def test_a_dontes_kiegeszul():
    """A változat csak Keletre szól (pl. vesztőre vesztő): Nyugat a szokásos lapot teszi."""
    d = [[7, "E", "DOB", "vesztőre vesztő"]]
    assert tm._egyutt(_h(ELSO), d) == [[5, "W", None, None], [7, "E", "DOB", "vesztőre vesztő"]]


def test_masodik_kezunknel_mar_nem_kell(monkeypatch):
    """A második kezünknél (Kelet, 7.) a lapdöntés már nem fut újra."""
    rek = SimpleNamespace(utes_dontes=tm._egyutt(_h(ELSO), None), lejatszott=[x for x in _h(ELSO).lejatszott])
    h7 = _h(ELSO + [("W", "D8"), ("N", "D4")])
    monkeypatch.setattr(tm, "_lepesnel_hozzatetel", lambda h: True)
    assert not tm._utes_dontes_kell(rek, h7, None)


def test_kikapcsolva_csak_a_soron_levo(monkeypatch):
    monkeypatch.setattr(tm, "SZABALY_HIVASRA_EGYUTT", False)
    assert tm._egyutt(_h(ELSO), None) is None
