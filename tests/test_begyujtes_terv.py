"""BEGYUJTES_TERV (a szerkesztő, 2026-12-09, a 95. tábla — színcserével: ♠↔♥, ♦↔♣):
ha a terítés biztos sora a felvételt teljesíti, a lapokat abban a sorrendben hívjuk és
tesszük; más szabály nem szól bele. Keleten ♠D ♦D, Nyugaton ♦K5, Délnél ♦76 (a ♠K már
lement): ♠D, Nyugat ♦5-öt dob, aztán ♦D → ♦K. (Régen: ♦D, Nyugat a ♦K-val átütött, és
a ♦5-tel kiadta az utolsó ütést.)"""
import copy
import json
import pathlib
import tempfile

from kibic.szolgaltatas import tervmuhely as tm

KERES = json.loads((pathlib.Path(__file__).parent / "adat_begyujtes_95.json").read_text())


def test_a_terites_sora_szerint(monkeypatch):
    monkeypatch.setattr(tm, "TAR", pathlib.Path(tempfile.mkdtemp()))
    tm._BEGYUJTES_UT.clear()
    tm._BEGYUJTOTT.clear()
    tm._ATADVA.clear()
    v = tm.step_valasz(copy.deepcopy(KERES))
    assert v["action"]["card"] == "SQ" and "terítés sora" in v["summary"]
    # a terítés a kijátszott lappal kezdődik, a /play alakjában
    kb = v["meta"]["kibic"]
    assert kb["rule"] == "TERITES" and v["confidence"] == 1.0
    assert kb["claim"]["statement"].split("Sorban:")[1].split()[1] == "♠D"
    k = copy.deepcopy(KERES)
    k["history"]["play"] += [{"seat": "E", "card": "SQ"}, {"seat": "S", "card": "D6"}]
    k["actor"]["acting_for_seat"] = "W"
    k["state"]["current_seat"] = "W"
    k["state"]["visible_hands"]["E"] = ["DQ"]
    k["state"]["current_trick"] = [{"seat": "E", "card": "SQ"}, {"seat": "S", "card": "D6"}]
    k["legal_actions"] = {"cards": ["DK", "D5"]}
    v = tm.step_valasz(k)
    assert v["action"]["card"] == "D5"


def test_kikapcsolva_nincs_sor(monkeypatch):
    monkeypatch.setattr(tm, "SZABALY_BEGYUJTES", False)
    assert tm._begyujtes_lap(("x",), tm.helyzet(copy.deepcopy(KERES))) is None
