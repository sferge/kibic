"""KENYSZER_LAP (a szerkesztő, 2026-12-10): az első terv az első valódi döntésnél készül.
A 101/102. tábla színcserével (♠↔♥, ♦↔♣): 3♠ Kelettől, Dél ♣Á-val indul; az asztal
♣B863-ból kicsit tesz, Kelet szinglije — kényszer, nincs terv. A ♣K-ra Kelet lophat vagy
dobhat: itt már valódi döntés."""
import copy

from kibic.domain import Lap
from kibic.szolgaltatas import tervmuhely as tm

CS = {"S": "H", "H": "S", "D": "C", "C": "D"}


def cs(c):
    return CS[c[0]] + c[1:]


E = [cs(c) for c in "SA S7 S3 HA HQ HJ H9 H6 H4 D5 CA CQ C6".split()]
W = [cs(c) for c in "SQ S9 S5 S4 H3 DJ D8 D6 D3 CK CT C9 C7".split()]
SEAT = {cs(c): u for u, cc in (("S", "ST S8 S6 H8 H5 DA DK DQ D7 CJ C8 C5 C2"),
                              ("N", "SK SJ S2 HK HT H7 H2 DT D9 D4 D2 C4 C3"),
                              ("E", " ".join(c for c in "SA S7 S3 HA HQ HJ H9 H6 H4 D5 CA CQ C6".split())),
                              ("W", "SQ S9 S5 S4 H3 DJ D8 D6 D3 CK CT C9 C7")) for c in cc.split()}


def keres(lapok, u):
    lent = set(lapok)
    kesz = [lapok[i:i + 4] for i in range(0, len(lapok) - len(lapok) % 4, 4)]
    akt = lapok[len(kesz) * 4:]
    kez = {"E": [c for c in E if c not in lent], "W": [c for c in W if c not in lent]}
    van = [c for c in kez[u] if akt and c[0] == akt[0][0]] or kez[u]
    return {"protocol": "mohabridzs-ai/1.0", "request_id": f"k{len(lapok)}", "decision": "play",
            "deadline_ms": 180000, "test_mode": True,
            "game": {"scoring": "IMP", "match_id": "kenyszer", "round_number": 1, "board_number": 1,
                     "table_index": 0, "vulnerability": "none", "systems": {}},
            "actor": {"seat": "E", "acting_for_seat": u, "is_declarer": True, "controls_dummy": u == "W"},
            "state": {"phase": "play", "dealer": "E", "current_seat": u,
                      "contract": {"level": 3, "strain": "S", "multiplier": 1}, "declarer": "E", "dummy": "W",
                      "visible_hands": kez,
                      "current_trick": [{"seat": SEAT[c], "card": c} for c in akt],
                      "completed_tricks": [{"cards": [{"seat": SEAT[c], "card": c} for c in t], "winner": "S"}
                                           for t in kesz], "ns_tricks": len(kesz)},
            "history": {"auction": [], "play": [{"seat": SEAT[c], "card": c} for c in lapok]},
            "legal_actions": {"cards": van}}


def test_az_elso_lap_kenyszer():
    h = tm.helyzet(keres([cs("DA")], "W"))
    assert tm.kenyszer_lap(h) == (Lap.parse(cs("D3")), "kényszer: nem ütünk, kicsi")


def test_a_szingli_kenyszer():
    h = tm.helyzet(keres([cs(c) for c in ("DA", "D3", "D2")], "E"))
    assert tm.kenyszer_lap(h)[0] == Lap.parse(cs("D5"))


def test_a_k_ra_dontes():
    """A ♣K-ra (színcserével) Kelet üres: lop vagy dob — az asztal lapja sem kényszer."""
    h = tm.helyzet(keres([cs(c) for c in ("DA", "D3", "D2", "D5", "DK")], "W"))
    assert tm.kenyszer_lap(h) is None


def test_step_terv_nelkul(tmp_path, monkeypatch):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    v = tm.step_valasz(keres([cs("DA")], "W"))
    assert v["action"]["card"] == cs("D3") and "első valódi döntésnél" in v["summary"]
    assert not list(tmp_path.iterdir())          # terv nem készült


def test_plan_kenyszerben_nem_tervez(tmp_path, monkeypatch):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    v = tm.plan_valasz(keres([cs("DA")], "W"))
    assert v["status"] == "no_plan" and "első valódi" in v["summary"]


def test_ujrajatszott_parti_regi_tervvel(monkeypatch):
    """Az újrajátszott partinál a tárolt terv egy korábbi lejátszásé: a lapok nem
    folytatják — a kényszerlap akkor is terv nélkül megy."""
    regi = type("R", (), {"lejatszott": [("S", Lap.parse(cs("DA"))), ("W", Lap.parse(cs("D8")))]})()
    monkeypatch.setattr(tm, "betolt", lambda kulcs, h: regi)
    monkeypatch.setattr(tm, "_uj_terv", lambda *a, **k: (_ for _ in ()).throw(AssertionError("tervezett")))
    v = tm.step_valasz(keres([cs("DA")], "W"))
    assert v["action"]["card"] == cs("D3") and "első valódi döntésnél" in v["summary"]
