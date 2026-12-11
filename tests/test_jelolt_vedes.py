"""JELOLT_VEDES és JELOLT_EGYSEG (a szerkesztő, 2026-12-11, a 107/108. tábla): a dobásnál a
jelölt tervek csak az esélyük szerint rangsorolódnak — az a lap megy, amelynek eldobása
után a legjobb ép terv esélye a legnagyobb; és minden sémaegység legjobb terve a
szimulációba is bejut."""
import pytest

from kibic.domain import Lap
from kibic.motor import tervkonyvelo as tk

L = Lap.parse


class _V:
    pass


def _ertek(jl, kell):
    v = _V()
    v.jeloltek_vedes = jl
    return tk.Vegrehajto._jelolt_ertek(v, "W", lambda l: 1 if l in kell else 0)


# Nyugat ♠D95 ♦B6 ♣K1097: a ♠ színkezelés (elemzős) a ♠5-öt is igényli (nélküle a szín
# ütést veszít), a kvázi nagy lap a ♦B6-ot
SPADE_KELL = {L("S5"), L("S9"), L("SQ")}


def test_a_jobb_terv_lapjai_maradnak():
    jl = [(0.69, frozenset(), frozenset("S")), (0.62, frozenset({L("DJ"), L("D6")}), frozenset())]
    e = _ertek(jl, SPADE_KELL)
    assert e(L("D6")) == pytest.approx(0.69)       # a ♠-os terv ép marad
    assert e(L("S5")) == pytest.approx(0.62)       # csak a kvázi nagy lapos marad
    assert e(L("D6")) > e(L("S5"))                 # → a ♦6 megy


def test_ha_a_kvazi_nagy_lap_a_jobb():
    jl = [(0.69, frozenset(), frozenset("S")), (0.75, frozenset({L("DJ"), L("D6")}), frozenset())]
    e = _ertek(jl, SPADE_KELL)
    assert e(L("S5")) > e(L("D6"))                 # → a ♠5 megy, a ♦B6 marad


def test_jeloltlista_nelkul_semleges(monkeypatch):
    assert _ertek(None, SPADE_KELL)(L("D6")) == 0.0
    monkeypatch.setitem(tk.SZABALY, "JELOLT_VEDES", False)
    jl = [(0.69, frozenset(), frozenset("S"))]
    assert _ertek(jl, SPADE_KELL)(L("D6")) == 0.0


def test_minden_sema_egyseg_a_szimulacioba(monkeypatch):
    """JELOLT_EGYSEG: kis szimulációs kerettel is bejut a kvázi nagy lap legjobb terve
    (a 101. tábla színcserével, a ♦K lopása után — tests/test_adu_osztaly.py)."""
    import sys
    sys.path.insert(0, "tests")
    from test_adu_osztaly import CS, E, W, S, N, ELEJE, L as Lc  # noqa: F401
    from kibic.motor import tervjatszo as tj
    from kibic.motor.tervsema import Allas, technikak_betoltese
    kezek = {u: {Lc(c) for c in x.split()} for u, x in zip("EWSN", (E, W, S, N))}
    j = tj.Jatek({u: set(k) for u, k in kezek.items()}, "E", "S", [], tj.Terv(()))
    for u, c in ELEJE:
        j.tesz(u, Lc(c))
    lent = {l for _, l in j.lapok}
    a = Allas(felvevo="E", adu="S", kezek={u: kezek[u] - lent for u in "EW"},
              kint=(kezek["N"] | kezek["S"]) - lent, cel=8, hatra=11, soron="E")
    van = lambda tt: any(p.sema.azon == "KVAZI_NAGY_LAP" for t in tt for p in t.lepesek)  # noqa: E731
    monkeypatch.setitem(tk.SZABALY, "JELOLT_EGYSEG", False)
    ki = tk.tervjeloltek(a, technikak_betoltese(), max_db=200, igeny=1, ures=(11, 11), max_szim=2)
    assert len(ki) == 2 and not van(ki)
    monkeypatch.setitem(tk.SZABALY, "JELOLT_EGYSEG", True)
    ki = tk.tervjeloltek(a, technikak_betoltese(), max_db=200, igeny=1, ures=(11, 11), max_szim=2)
    assert 2 < len(ki) <= 2 + tk.JELOLT_EGYSEG_MAX and van(ki)
