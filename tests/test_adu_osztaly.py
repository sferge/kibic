"""ADU_OSZTALY és ELOZETES (a szerkesztő, 2026-12-10, a 101. tábla — itt színcserével:
♠↔♥, ♦↔♣; adu ♠). 3♠ Kelettől; Kelet ♠ÁDB964 ♥Á73 ♣5 ♦ÁD6, Nyugat (asztal) ♠3 ♥D954
♣B863 ♦K1097. Dél ♣Á, ♣K-jára Kelet lop.

- ELOZETES: a kvázi nagy lap (az asztal ♣B8-a a kint lévő ♣D ellen) feltételes forrás —
  a védőknek kell hívniuk a színt, és a ♣D helyét el kell találnunk —, nem biztos egység.
- ADU_OSZTALY: a kiaduzás aduvesztői (j) szerint ágazik el a terv. Kell még 8 ütés a
  11-ből: a megengedett kiadás 3; a ♥-ban várhatóan ~2 vesztő. 1 aduvesztőnél nem kell
  több forrás, 2-nél egy, 3-nál kettő.
"""
import pytest

from kibic.domain import Lap
from kibic.motor import tervjatszo as tj
from kibic.motor import tervkonyvelo as tk
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese

CS = {"S": "H", "H": "S", "D": "C", "C": "D"}


def L(c):
    return Lap.parse(CS[c[0]] + c[1:])


E = "SA S7 S3 HA HQ HJ H9 H6 H4 D5 CA CQ C6"
W = "SQ S9 S5 S4 H3 DJ D8 D6 D3 CK CT C9 C7"
S = "ST S8 S6 H8 H5 DA DK DQ D7 CJ C8 C5 C2"
N = "SK SJ S2 HK HT H7 H2 DT D9 D4 D2 C4 C3"
ELEJE = [("S", "DA"), ("W", "D3"), ("N", "D2"), ("E", "D5"),
         ("S", "DK"), ("W", "D6"), ("N", "D4"), ("E", "H4")]


@pytest.fixture(scope="module")
def allas():
    kezek = {u: {L(c) for c in x.split()} for u, x in zip("EWSN", (E, W, S, N))}
    j = tj.Jatek({u: set(k) for u, k in kezek.items()}, "E", "S", [], tj.Terv(()))
    for u, c in ELEJE:
        j.tesz(u, L(c))
    lent = {l for _, l in j.lapok}
    return Allas(felvevo="E", adu="S", kezek={u: kezek[u] - lent for u in "EW"},
                 kint=(kezek["N"] | kezek["S"]) - lent, cel=8, hatra=11, soron="E")


@pytest.fixture(scope="module")
def jeloltek(allas):
    return tk.tervjeloltek(allas, technikak_betoltese(), max_db=200, igeny=1, ures=(11, 11), max_szim=12)


def test_a_kvazi_nagy_lap_nem_biztos_forras(allas):
    p = next(x for x in peldanyok(allas, technikak_betoltese()) if x.sema.azon == "KVAZI_NAGY_LAP")
    assert not tk.biztos_egyseg(p)
    assert tk.egyseg_esely(p, allas, (11, 11)) == pytest.approx(0.25)


def test_az_aduvesztok_osztalyai(allas):
    ao = tk.adu_osztalyok(allas, technikak_betoltese(), (11, 11))
    assert ao is not None
    assert sum(ao.eloszlas.values()) == pytest.approx(1.0)
    assert {1, 2, 3} <= set(ao.osztalyok())
    assert ao.megengedett == 3
    assert (ao.igeny(1), ao.igeny(2), ao.igeny(3)) == (0, 1, 2)


def test_a_jeloltek_osztalyonkent(jeloltek):
    # (12 + a JELOLT_EGYSEG plusz jelöltjei: minden sémaegység legjobb terve)
    assert 12 <= len(jeloltek) <= 12 + tk.JELOLT_EGYSEG_MAX
    for t in jeloltek:
        assert t.elozetes < 1.0                       # a kvázi nagy lap nem tesz biztossá
        assert t.osztaly_esely[1] == pytest.approx(1.0)    # 1 aduvesztőnél nem kell több
    # a sorrend az összesített esély szerint
    elso = jeloltek[:12]
    assert [t.elozetes for t in elso] == sorted((t.elozetes for t in elso), reverse=True)
    # a 2 aduvesztős osztályban is van kiegészítés
    assert max(t.osztaly_esely[2] for t in jeloltek) > 0.5
