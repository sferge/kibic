"""HELYES_SORREND / ELIM_TARTALEK és ELIM_LOPASSAL (a szerkesztő, 2026-12-07, a 67. tábla).

1. Saját leosztás: a 67. tábla színcserével (♥↔♦; ♠ adu, 4♠ Kelet). Kelet ♠Á7653 ♦K ♥ÁDB
   ♣10642, Nyugat ♠D10842 ♦3 ♥K76 ♣ÁK53. Dél ♥10-zel indul (♥B üt), aztán ♠Á (a ♠K kint).
   A 3. ütésben a ♣ színkezelés (3-2-es treff) helyett előbb az elimináció (♥) és a
   kiadás (♦K) jön — aki üt, dob-lopot ad vagy a treffet nyitja; a treffkezelés utána
   is megvan (fordítva nem). A régi feltétellel (minden maradó szín kényszerszín) a
   bedobás nem volt jelölt.
2. Elimináció lopással: Dél ♠ÁKD104 ♥5 ♦Á ♣B1032 ..., Észak ♦852: a ♦Á után a két kis
   kárót Dél lopja (marad adója a dob-lophoz) — a bedobás saját körei."""
from kibic.domain.kartya import Lap
from kibic.motor import tervbedobas as bd
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese
from kibic.szolgaltatas import tervmuhely as tm

CSERE = {"S": "S", "H": "D", "D": "H", "C": "C"}


def _l(x: str) -> str:
    return CSERE[x[0]] + x[1:]


def _keres() -> dict:
    lapok = [("S", "DT"), ("W", "D6"), ("N", "D2"), ("E", "DJ"),
             ("E", "SA"), ("S", "S9"), ("W", "S2"), ("N", "SJ")]
    play = [{"seat": u, "card": _l(c)} for u, c in lapok]
    E = "S7 S6 S5 S3 HK DA DQ CT C6 C4 C2".split()
    W = "SQ ST S8 S4 H3 DK D7 CA CK C5 C3".split()
    return {
        "protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-67",
        "decision": "play", "deadline_ms": 120000,
        "game": {"scoring": "IMP", "match_id": "teszt", "state_version": 1, "round_number": 1,
                 "board_number": 1, "table_index": 0, "vulnerability": "none",
                 "systems": {"NS": "MOHA_STAND_ELV", "EW": "MOHA_STAND_ELV"}},
        "actor": {"player_index": 2, "seat": "E", "acting_for_seat": "E", "is_declarer": True,
                  "controls_dummy": False},
        "state": {"phase": "play", "dealer": "E", "current_seat": "E",
                  "contract": {"level": 4, "strain": "S", "multiplier": 1},
                  "declarer": "E", "dummy": "W",
                  "visible_hands": {"E": [_l(x) for x in E], "W": [_l(x) for x in W]},
                  "current_trick": [],
                  "completed_tricks": [{"cards": play[0:4], "winner": "E"},
                                       {"cards": play[4:8], "winner": "E"}],
                  "ns_tricks": 0},
        "history": {"auction": [], "play": play},
        "legal_actions": {"cards": [_l(x) for x in E]},
    }


def _bedobasok(monkeypatch=None):
    h = tm.helyzet(_keres())
    allas, _ = tm._allas(h, h.lejatszott)
    return [p for p in peldanyok(allas, technikak_betoltese()) if p.sema.azon == "BEDOBAS"]


def test_bedobas_jelolt_tartalekszinnel():
    b = [p for p in _bedobasok() if p.szin == "D"]
    assert b and b[0].szerepek["TK"] == ["C"]
    assert [k.fajta for k in b[0].korok] == ["lehiv", "lehiv", "kiad"]


def test_regi_feltetellel_nincs_bedobas(monkeypatch):
    monkeypatch.setattr(bd, "ELIM_TARTALEK", False)
    assert not [p for p in _bedobasok() if p.szin == "D"]


def test_eliminacio_elobb_a_treff_utana(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    v = tm.step_valasz(_keres())
    assert v["meta"]["source"] != "fallback"
    assert "bedobás" in v["plan"]["name"]
    assert v["action"]["card"][0] == "H"           # elimináció (♥), nem ♣K


def _allas(kezek: dict, kint: str, adu="S") -> Allas:
    p = lambda s: {Lap.parse(x) for x in s.split()}
    return Allas(felvevo="S", adu=adu, kezek={u: p(x) for u, x in kezek.items()}, kint=p(kint),
                 cel=4, hatra=13, soron="S")


def test_eliminacio_lopassal():
    a = _allas({"S": "SA SK SQ ST S4 H5 DA CJ CT C3 C2 H4 H3",
                "N": "SJ S9 S8 S7 S6 HK D8 D5 D2 CA CK C5 C4"},
               "S5 S3 S2 HA HQ HJ HT H9 H8 H7 H6 H2 DK DQ DJ DT D9 D7 D6 D4 D3 CQ C9 C8 C7 C6")
    assert bd.sajat_lopva(a, "H") == ("D", "S", "N", [Lap.parse("DA")], 2)
    assert "D" not in bd.lopva_eliminalando(a, "H")
