"""MAGAS_ADU_ELOBB (a szerkesztő, 2026-12-11, a 113. tábla, színcserével: ♠↔♥, ♦↔♣; adu ♠).
„A nyerők begyűjtése előtt aduzni kell (különben ellopják)” — a szakaszos tervben is, és az
aduszín élő elemzős kezelése mellett is. A terv: „♣ dobóhely → ♠ színkezelés → kiaduzás → ♥
ejtés”; a dobóhely sikerült (a ♣B magas), a következő köre a ♣B lehívása (♦6 → ♦K). Kint a
♠10 7, a ♠B magas: előbb az megy — Észak, ha üres treffben (a ♣10 lehetett az utolsó lapja),
a ♠7-tel lopná a ♣B-t."""
import json
from pathlib import Path

from kibic.motor import tervkonyvelo as tk
from kibic.szolgaltatas import tervmuhely as tm

CS = {"S": "H", "H": "S", "D": "C", "C": "D"}
ADAT = Path(__file__).with_name("adat_113_magas_adu.json")


def _l(x):
    return CS[x[0]] + x[1:]


def _keres():
    E = [_l(x) for x in "SA S3 S2 HA HQ HJ H9 H6 H4 D5 CA CQ C6".split()]
    W = [_l(x) for x in "SQ S9 S5 S4 H3 DJ D8 D6 D3 CK CT C9 C7".split()]
    seq = [("S", "DA"), ("W", "D3"), ("N", "D2"), ("E", "D5"), ("S", "DK"), ("W", "D6"), ("N", "D4"),
           ("E", "H4"), ("E", "HA"), ("S", "H5"), ("W", "H3"), ("N", "H2"), ("E", "HQ"), ("S", "H8"),
           ("W", "S4"), ("N", "HK"), ("N", "DT"), ("E", "S3"), ("S", "DQ"), ("W", "D8"), ("S", "S8"),
           ("W", "S9"), ("N", "SJ"), ("E", "SA")]
    return {"protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-113",
            "decision": "play", "deadline_ms": 60000,
            "game": {"match_id": "teszt-113", "table_index": 0, "board_number": 113, "vulnerability": "none"},
            "actor": {"seat": "E", "acting_for_seat": "E"},
            "state": {"phase": "play", "dealer": "S", "contract": {"level": 3, "strain": "S", "multiplier": 1},
                      "declarer": "E", "dummy": "W", "visible_hands": {"E": E, "W": W}},
            "history": {"auction": [], "play": [{"seat": s, "card": _l(c)} for s, c in seq]},
            "legal_actions": {"cards": [_l(x) for x in ("S2", "HJ", "H9", "H6", "CA", "CQ", "C6")]}}


def _lep(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    kulcs = ("teszt-113", 0, 113, "E")
    (tmp_path / (tm._fajlnev(kulcs) + ".json")).write_text(ADAT.read_text(encoding="utf-8"), encoding="utf-8")
    return tm.step_valasz(_keres())


def test_a_magas_adu_a_lehivas_elott(monkeypatch, tmp_path):
    v = _lep(monkeypatch, tmp_path)
    assert v["action"]["card"] == "SJ"


def test_kikapcsolva_a_regi(monkeypatch, tmp_path):
    monkeypatch.setitem(tk.SZABALY, "MAGAS_ADU_ELOBB", False)
    # (2026-12-12) a rögzített lejátszásban a 22. lapon Nyugat a ♥9-et tette Dél kis kőrjére;
    # a színkezelés a védő hívására most a ♥D-t tenné (a 116. tábla) — az eltérés
    # újratervezést indítana, ezért itt a régi viselkedéssel
    monkeypatch.setitem(tk.SZABALY, "SZINKEZELES_VEDOHIVASRA", False)
    v = _lep(monkeypatch, tmp_path)
    assert v["action"]["card"] == "D6"
