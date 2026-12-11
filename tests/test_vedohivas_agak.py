"""VEDOHIVAS_AGAK (a szerkesztő, 2026-12-11, a 108. tábla — itt színcserével: ♠↔♥, ♦↔♣;
adu ♠). 3♠ Kelettől; Kelet ♠ÁDB964 ♥Á73 ♣5 ♦ÁD6, Nyugat (asztal) ♠3 ♥D954 ♣B863 ♦K1097.
Dél ♣Á, ♣K (Kelet lop), aztán ♠Á, ♠D; a ♠B-re Dél nem ad ♠-t: a ♠K10 Északnál — Észak
üt, és hív. Nyugatnak most dobnia kell: a ♥5 (a ♥D9 marad a ♥K ellen) egyik visszahívást
sem rontja; a ♣6 a ♣B kísérője (kvázi nagy lap, vesztőre vesztő), a ♦7 a ♦ ejtés lapja."""
import pytest

from kibic.domain import Lap
from kibic.motor import tervjatszo as tj
from kibic.szolgaltatas import tervmuhely as tm

CS = {"S": "H", "H": "S", "D": "C", "C": "D"}


def L(c):
    return Lap.parse(CS[c[0]] + c[1:])


E = "SA S7 S3 HA HQ HJ H9 H6 H4 D5 CA CQ C6"
W = "SQ S9 S5 S4 H3 DJ D8 D6 D3 CK CT C9 C7"
S = "ST S8 S6 H8 H5 DA DK DQ D7 CJ C8 C5 C2"
N = "SK SJ S2 HK HT H7 H2 DT D9 D4 D2 C4 C3"
ELEJE = [("S", "DA"), ("W", "D3"), ("N", "D2"), ("E", "D5"), ("S", "DK"), ("W", "D8"), ("N", "D4"),
         ("E", "H4"), ("E", "HA"), ("S", "H5"), ("W", "H3"), ("N", "H2"), ("E", "HQ"), ("S", "H8"),
         ("W", "S4"), ("N", "H7"), ("E", "HJ"), ("S", "S6")]


def _keres():
    kezek = {u: {L(c) for c in x.split()} for u, x in zip("EWSN", (E, W, S, N))}
    j = tj.Jatek({u: set(k) for u, k in kezek.items()}, "E", "S", [], tj.Terv(()))
    for u, c in ELEJE:
        j.tesz(u, L(c))
    return {"protocol": "mohabridzs-ai/1.0", "request_id": "r1", "decision": "play", "deadline_ms": 60000,
            "game": {"match_id": "agak", "table_index": 0, "board_number": 1, "vulnerability": "none"},
            "actor": {"seat": "E", "acting_for_seat": "W"},
            "state": {"phase": "play", "dealer": "S", "contract": {"level": 3, "strain": "S", "multiplier": 1},
                      "declarer": "E", "dummy": "W",
                      "visible_hands": {x: sorted(str(l) for l in kezek[x]) for x in "EW"}},
            "history": {"auction": [], "play": [{"seat": s, "card": str(L(c))} for s, c in ELEJE]},
            "legal_actions": {"cards": sorted(str(l) for l in j.kezek["W"])}}


@pytest.fixture(scope="module")
def h():
    return tm.helyzet(_keres())


def test_kiado_vedo(h):
    D, sz, legjobb = tm.kiado_vedo(h)
    assert (D, sz, str(legjobb)) == ("N", "S", "SJ")


def test_a_kis_kor_dobasa_ingyenes(h):
    ag = tm.vedohivas_agak(h, "W", tm._dd_fv(None))
    assert ag is not None and ag["vedo"] == "N"
    assert any(c.szin == "H" and c.rang < L("SQ").rang for c in ag["ingyenes"])
    # a ♥D eldobása a ♥-visszahívást rontja; a ♦K-é mindent
    assert ag["lapok"][L("SQ")]["H"] < ag["lapok"][L("S5")]["H"]
    assert L("CJ") not in ag["ingyenes"] and L("C6") not in ag["ingyenes"]
    assert abs(sum(ag["hivas"].values()) - 1) < 1e-9


def test_nem_kiadas_nem_fut():
    """Ha a folyó ütést nem biztosan a soron következő védő viszi, nincs elágazás."""
    k = _keres()
    k["history"]["play"] = k["history"]["play"][:-2]          # a ♠B még nincs kint
    k["legal_actions"]["cards"] = ["SJ"]
    k["actor"]["acting_for_seat"] = "E"
    assert tm.kiado_vedo(tm.helyzet(k)) is None


def test_a_valasztas_a_kis_kor(h):
    """Az ingyenes dobások közül az a lap megy, amelynek a színe a legkevesebbet veszít
    nélküle: a ♥5 (a ♦7 a ♦ ejtés negyedik lapja — a DD ezt nem látja, mert tudja, hol a ♦B)."""
    ag = tm.vedohivas_agak(h, "W", tm._dd_fv(None))
    koltseg = {"H5": 0.14, "H9": 0.28, "D7": 0.56, "D9": 0.56, "C6": 0.12}
    c = tm.agak_valaszt(ag, L("D6"), lambda l: koltseg.get(str(l), 1.0))
    assert c == L("S5")
