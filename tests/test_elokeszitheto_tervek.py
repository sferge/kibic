"""ELOKESZITHETO_TERVEK (a szerkesztő, 2026-12-07): nagy résnél (a mindent látó felvevő
jóval jobb a legjobb tervünknél) a hívható lapok csoportjaira (színenként a legmagasabb és
a legkisebb) a maradék helyzetre tervezünk, és a legjobb csoport lapja megy.

Saját leosztás: az 54. tábla színcserével (♠↔♣; ♥ adu, 4♥ Dél). Hét ütés után Észak hív:
Észak ♥8 ♦KD1094, Dél ♣KD ♥B109 ♦6; kint az ♦Á. A ♦K (vagy ♦D) kiadása után a védő
visszahívására Észak lop vagy üt, és a ♦D-re Dél treffet dob: 10 ütés. A ♥8 (a régi terv
átmenete) 9."""
from kibic.szolgaltatas import tervmuhely as tm

PLAY = ("WST NSK ES7 SS5 NH4 EH2 SHA WH5 SSA WS8 NS6 ES4 SSQ WS9 NC6 ES2 SSJ WHQ NCJ ES3 "
        "WHK NH6 EC2 SH3 WC3 NH7 EC7 SC8").split()


def _keres() -> dict:
    play = [{"seat": x[0], "card": x[1:]} for x in PLAY]
    return {
        "protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-54",
        "decision": "play", "deadline_ms": 60000,
        "game": {"scoring": "IMP", "match_id": "teszt", "state_version": 1, "round_number": 1,
                 "board_number": 1, "table_index": 0, "vulnerability": "none",
                 "systems": {"NS": "MOHA_STAND_ELV", "EW": "MOHA_STAND_ELV"}},
        "actor": {"player_index": 1, "seat": "S", "acting_for_seat": "N", "is_declarer": True,
                  "controls_dummy": True},
        "state": {"phase": "play", "dealer": "S", "current_seat": "N",
                  "contract": {"level": 4, "strain": "H", "multiplier": 1},
                  "declarer": "S", "dummy": "N",
                  "visible_hands": {"N": ["H8", "DK", "DQ", "DT", "D9", "D4"],
                                    "S": ["CK", "CQ", "HJ", "HT", "H9", "D6"]},
                  "current_trick": [],
                  "completed_tricks": [{"cards": play[i:i + 4], "winner": w}
                                       for i, w in zip(range(0, 28, 4), "NSSSWWN")],
                  "ns_tricks": 5},
        "history": {"auction": [{"seat": s, "call": c} for s, c in
                                zip("SWNESWNE", ["1H", "P", "3D", "P", "4H", "P", "P", "P"])],
                    "play": play},
        "legal_actions": {"cards": ["H8", "DK", "DQ", "DT", "D9", "D4"]},
    }


def test_kiadas_kiraly_a_maradek_tervvel(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    v = tm.step_valasz(_keres())
    assert v["action"]["card"] in ("DK", "DQ"), v["summary"]
    # a döntés a terv történetében: nagy rés volt (a terv 25%, a DD 100% körül), és az
    # előkészíthető tervek közül a ♦K/♦D csoport ment
    import json
    tort = [x["ok"] for f in tmp_path.rglob("*.json") for x in json.loads(f.read_text())["tortenet"]]
    assert any(t and t.startswith("előkészíthető tervek") for t in tort), tort
