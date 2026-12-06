"""CELCSOKKENTES és a finomított MAGAS_LOPAS (a szerkesztő, 2026-12-06, a 47. tábla).

Saját leosztás: a 47. tábla színcserével (♠→♥, ♥→♠, ♦→♣, ♣→♦; ♥ adu, 4♥ Nyugat). Észak
♣6-tal indul, Dél ♣Á-val üt, a ♣5-öt Észak a ♥2-vel ellopja (Nyugat ♣D); ♦3-ra ♦D, ♦Á.
Dél a ♣7-et hívja: Észak már kimutatott a treffből, a kint lévő aduk ♥Á 10 3.
- A 2. ütés után egyik terv sem teljesít: a terv csökkentett céllal számol (a várható
  pontérték szerint), és nem a régi lejátszó dönt.
- Nyugat (második kéz) nem dob (a ♣K a partneré, de Észak ellopná), hanem magasan lop: a
  ♥D-vel, hogy csak az ász üthessen felül. DD (kitalált Észak ♥Á1032): ♥D 9 ütés, minden
  más lap 8."""
from kibic.motor import tervkonyvelo as tk
from kibic.szolgaltatas import tervmuhely as tm

CSERE = {"S": "H", "H": "S", "D": "C", "C": "D"}


def _l(x: str) -> str:
    return CSERE[x[0]] + x[1:]


def _keres() -> dict:
    lapok = [("N", "D6"), ("E", "D2"), ("S", "DA"), ("W", "DJ"),
             ("S", "D5"), ("W", "DQ"), ("N", "S2"), ("E", "D3"),
             ("N", "C3"), ("E", "CQ"), ("S", "CA"), ("W", "C2"),
             ("S", "D7")]
    play = [{"seat": u, "card": _l(c)} for u, c in lapok]
    E = "SK SJ S9 S7 HA HK HT DK D4 CT".split()
    W = "SQ S8 S6 S5 S4 HQ HJ H4 CK C4".split()
    return {
        "protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-47",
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
                  "current_trick": play[12:],
                  "completed_tricks": [{"cards": play[0:4], "winner": "S"},
                                       {"cards": play[4:8], "winner": "N"},
                                       {"cards": play[8:12], "winner": "S"}],
                  "ns_tricks": 3},
        "history": {"auction": [{"seat": "E", "call": "1N"}, {"seat": "S", "call": "2C"},
                                {"seat": "W", "call": "3H"}, {"seat": "N", "call": "P"},
                                {"seat": "E", "call": "4H"}, {"seat": "S", "call": "P"},
                                {"seat": "W", "call": "P"}, {"seat": "N", "call": "P"}],
                    "play": play},
        "legal_actions": {"cards": [_l(x) for x in W]},
    }


def test_egy_bukassal_tervez_es_magasan_lop(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    v = tm.step_valasz(_keres())
    assert v["meta"]["source"] != "fallback"
    # VISSZALEPES_MERES: a csökkentett célt a várható pontérték választja (a sorsolt
    # világokon a 2 bukásra tervezett „♦ lopás” átlaga 8,45 ütés, a 9-esé 8,09)
    assert v["plan"]["target_tricks"] in (8, 9)
    assert v["action"]["card"] == "HQ"


def test_celcsokkentes_nelkul_a_regi_lejatszo(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_CELCSOKKENTES", False)
    v = tm.step_valasz(_keres())
    assert v["status"] == "unsupported_continuation"     # nincs tartalék: nincs terv


def test_magas_lopas_nelkul_kicsivel(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setitem(tk.SZABALY, "MAGAS_LOPAS", False)
    v = tm.step_valasz(_keres())
    assert v["action"]["card"] != "HQ"
