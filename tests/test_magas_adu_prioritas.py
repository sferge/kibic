"""MAGAS_ADU_PRIORITAS (a szerkesztő, 2026-12-05, a 46. tábla): ha kint csak magas adu van,
és a magas aduk + a BIZTOSAN kiadó ütések (vesztők, amelyekkel szemben nincs kontrollunk)
száma nagyobb a keretnél, a vesztőktől akkor is meg kell próbálni megszabadulni, ha a
védő rosszkor lopva elvághatná a két kezet.

Saját leosztás: a 46. tábla színcserével (♠→♦, ♦→♣, ♣→♠; ♥ adu, 4♥ Dél). Két ütés után
Dél: ♦KD8 ♥B1093 ♣6 ♠ÁDB, Észak: ♦B6 ♥876 ♣KD1094 ♠6. Kint a ♥KD (magas aduk), a ♦Á és
a ♣Á biztos kiadó: 2 + 2 > 3 (keret). A ♠ÁDB miatt az elvágás veszélye is fenn áll, a
prioritás szerint mégis a ♠ vesztőcsere (♠Á) jön a ♥B kiütése előtt."""
from kibic.motor import tervkonyvelo as tk
from kibic.szolgaltatas import tervmuhely as tm

CSERE = {"S": "D", "D": "C", "C": "S", "H": "H"}


def _l(x: str) -> str:
    return CSERE[x[0]] + x[1:]


def _keres() -> dict:
    lapok = [("W", "CT"), ("N", "CK"), ("E", "C2"), ("S", "C5"),
             ("N", "H4"), ("E", "H2"), ("S", "HA"), ("W", "H5")]
    play = [{"seat": u, "card": _l(c)} for u, c in lapok]
    N = "SJ S6 H8 H7 H6 DK DQ DT D9 D4 C6".split()
    S = "SK SQ S8 HJ HT H9 H3 D6 CA CQ CJ".split()
    return {
        "protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-46",
        "decision": "play", "deadline_ms": 60000,
        "game": {"scoring": "IMP", "match_id": "teszt", "state_version": 1, "round_number": 1,
                 "board_number": 1, "table_index": 0, "vulnerability": "none",
                 "systems": {"NS": "MOHA_STAND_ELV", "EW": "MOHA_STAND_ELV"}},
        "actor": {"player_index": 1, "seat": "S", "acting_for_seat": "S", "is_declarer": True,
                  "controls_dummy": False},
        "state": {"phase": "play", "dealer": "S", "current_seat": "S",
                  "contract": {"level": 4, "strain": "H", "multiplier": 1},
                  "declarer": "S", "dummy": "N",
                  "visible_hands": {"N": [_l(x) for x in N], "S": [_l(x) for x in S]},
                  "current_trick": [],
                  "completed_tricks": [{"cards": play[:4], "winner": "N"},
                                       {"cards": play[4:], "winner": "S"}],
                  "ns_tricks": 2},
        "history": {"auction": [{"seat": "S", "call": "1H"}, {"seat": "W", "call": "P"},
                                {"seat": "N", "call": "3C"}, {"seat": "E", "call": "P"},
                                {"seat": "S", "call": "4H"}, {"seat": "W", "call": "P"},
                                {"seat": "N", "call": "P"}, {"seat": "E", "call": "P"}],
                    "play": play},
        "legal_actions": {"cards": [_l(x) for x in S]},
    }


def test_vesztok_elobb_az_elvagas_ellenere(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    lap = tm.step_valasz(_keres())["action"]["card"]
    assert lap[0] != "H"


# (A „prioritás nélkül kiaduz” ellenpróba 2026-12-07 óta nem érvényes: a KIUTES_DONTES
# és a végrehajtó javításai — harmadik kéz a szöktetésben, ingyen lopás — után a tervező
# sorrendváltozata a szabály nélkül is a halasztást választja ezen a leosztáson.)
