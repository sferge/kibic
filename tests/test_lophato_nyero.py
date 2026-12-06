"""LOPHATO_NYERO (a szerkesztő, 2026-12-06, a 49. tábla): a nem-adu nyerőnk vesztő,
amíg van kint adu, egy adut tartható védő a színből kimutatott (vagy nagy valószínűséggel
üres benne), és nem tudjuk felüllopni. A VESZTO_A_KIUTES_ELOTT akkor is él, ha a kint
lévő aduk közül csak egy magasabb a mieinknél (a kint maradó alacsonyabb adu is
veszélyes: felüllop, vagy a magas adunkkal elé-lopás kimagasítja).

Saját leosztás: a 49. tábla színcserével (♠↔♥, ♦↔♣; ♥ adu, 4♥ Nyugat). Négy ütés után
(Észak a második ütésben lopott treffet, a negyedikben Nyugat ♥D-vel lopott) kint a ♥Á 10
3, a keret 1 (a cél 9 ütés). Kelet ♣K-ja ellopható nyerő: ♥Á + ♣K = 2 > 1, ezért a
kiaduzás vár. DD (a valódi lapokon): adu 8 ütés; ♦4, ♠4, ♠B, ♠D 9 — és a ♦D után a ♦K-ra
a ♣K megy el."""
from kibic.motor import tervkonyvelo as tk
from kibic.szolgaltatas import tervmuhely as tm

CSERE = {"S": "H", "H": "S", "D": "C", "C": "D"}


def _l(x: str) -> str:
    return CSERE[x[0]] + x[1:]


def _keres() -> dict:
    lapok = [("N", "D6"), ("E", "D2"), ("S", "DA"), ("W", "DJ"),
             ("S", "D5"), ("W", "DQ"), ("N", "S2"), ("E", "D3"),
             ("N", "C3"), ("E", "CT"), ("S", "CA"), ("W", "C2"),
             ("S", "D7"), ("W", "SQ"), ("N", "H5"), ("E", "D4")]
    play = [{"seat": u, "card": _l(c)} for u, c in lapok]
    E = "SK SJ S9 S7 HA HK HT DK CQ".split()
    W = "S8 S6 S5 S4 HQ HJ H4 CK C4".split()
    return {
        "protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-49",
        "decision": "play", "deadline_ms": 60000,
        "game": {"scoring": "IMP", "match_id": "teszt", "state_version": 1, "round_number": 1,
                 "board_number": 1, "table_index": 0, "vulnerability": "none",
                 "systems": {"NS": "MOHA_STAND_ELV", "EW": "MOHA_STAND_ELV"}},
        "actor": {"player_index": 3, "seat": "W", "acting_for_seat": "W", "is_declarer": True,
                  "controls_dummy": False},
        "state": {"phase": "play", "dealer": "E", "current_seat": "W",
                  "contract": {"level": 4, "strain": "H", "multiplier": 1},
                  "declarer": "W", "dummy": "E",
                  "visible_hands": {"E": [_l(x) for x in E], "W": [_l(x) for x in W]},
                  "current_trick": [],
                  "completed_tricks": [{"cards": play[i:i + 4], "winner": w}
                                       for i, w in zip((0, 4, 8, 12), "SNSW")],
                  "ns_tricks": 3},
        "history": {"auction": [{"seat": "E", "call": "1N"}, {"seat": "S", "call": "2C"},
                                {"seat": "W", "call": "3H"}, {"seat": "N", "call": "P"},
                                {"seat": "E", "call": "4H"}, {"seat": "S", "call": "P"},
                                {"seat": "W", "call": "P"}, {"seat": "N", "call": "P"}],
                    "play": play},
        "legal_actions": {"cards": [_l(x) for x in W]},
    }


def test_elobb_a_lophato_nyero(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    v = tm.step_valasz(_keres())
    assert v["action"]["card"][0] != "H"


def test_lophato_nyero_nelkul_aduzik(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setitem(tk.SZABALY, "LOPHATO_NYERO", False)
    v = tm.step_valasz(_keres())
    assert v["action"]["card"][0] == "H"
