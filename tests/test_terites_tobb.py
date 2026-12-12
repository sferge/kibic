"""TERITES_TOBB (a szerkesztő, 2026-12-12, a 117. tábla, színcserével: ♠↔♥, ♦↔♣; adu ♠).
Terítés (és a terítés sorának begyűjtése) csak akkor, ha a továbbjátszás nem hozhat többet.
A 37. lapon Kelet ♥3 ♠6 ♦D6, Nyugat ♣B ♦K 10 9; Délnél ♣D és ♦B-xx, Északnál ♥B ♣10 9 ♦4.
A terítés eddig 9-et mondott („a hátralévő 4 ütésből 3”), pedig a ♠6 beszorítja Délt: 10."""
from pathlib import Path

from kibic.szolgaltatas import tervmuhely as tm

CS = {"S": "H", "H": "S", "D": "C", "C": "D"}
ADAT = Path(__file__).with_name("adat_117_terites.json")
E = "SA S3 S2 HA HQ HJ H9 H6 H4 D5 CA CQ C6"
W = "SQ S9 S5 S4 H3 DJ D8 D6 D3 CK CT C9 C7"
SEQ = ("SDA WD3 ND2 ED5 SDK WD6 ND4 EH4 EHA SH5 WH3 NH2 EHQ SH8 WS4 NH7 EHJ SS6 WS5 NHK NS7 ES2 SST WSQ "
       "WC7 NC3 ECA SC2 EH9 SS8 WS9 NHT NSK ESA SD7 WD8").split()


def _l(x):
    return CS[x[0]] + x[1:]


def _keres():
    seq = [(x[0], _l(x[1:])) for x in SEQ]
    ki = {c for _, c in seq}
    kez = {u: [_l(c) for c in h.split() if _l(c) not in ki] for u, h in (("E", E), ("W", W))}
    return {"protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-117",
            "decision": "play", "deadline_ms": 60000,
            "game": {"match_id": "teszt-117", "table_index": 0, "board_number": 117, "vulnerability": "none"},
            "actor": {"seat": "E", "acting_for_seat": "E"},
            "state": {"phase": "play", "dealer": "S", "contract": {"level": 3, "strain": "S", "multiplier": 1},
                      "declarer": "E", "dummy": "W", "visible_hands": kez},
            "history": {"auction": [], "play": [{"seat": s, "card": c} for s, c in seq]},
            "legal_actions": {"cards": kez["E"]}}


def _lep(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    for tar in (tm._BEGYUJTES_UT, tm._BEGYUJTOTT, tm._ATADVA, tm._TOBB_TAR):
        tar.clear()
    kulcs = ("teszt-117", 0, 117, "E")
    (tmp_path / (tm._fajlnev(kulcs) + ".json")).write_text(ADAT.read_text(encoding="utf-8"), encoding="utf-8")
    return tm.step_valasz(_keres())


def test_nem_terit_ha_tobb_lehet(monkeypatch, tmp_path):
    v = _lep(monkeypatch, tmp_path)
    assert not (v.get("meta") or {}).get("kibic", {}).get("claim"), v.get("summary")


def test_kikapcsolva_a_regi(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "SZABALY_TERITES_TOBB", False)
    v = _lep(monkeypatch, tmp_path)
    claim = v["meta"]["kibic"]["claim"]
    assert claim["total_tricks"] == 9 and v["action"]["card"] == "S6"
