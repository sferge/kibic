"""LEPES_OR / LEPES_IDOKERET (2026-12-09, a 101. tábla): a lépéskérés a határidőn belül
válaszol — ha a terv lépése nem végez, a kibic általános lejátszója ad lapot."""
import threading
import time

from kibic.szolgaltatas import tervmuhely as tm

KERES = {"protocol": "mohabridzs-ai/1.0", "request_id": "r1", "decision": "play", "deadline_ms": 2000}


def test_lassu_terv_helyett_a_tartalek(monkeypatch):
    vege = threading.Event()

    def lassu(keres, dd_zar=None, tartalek_fv=None):
        vege.wait(10)
        return {"action": {"type": "play", "card": "SA"}}
    monkeypatch.setattr(tm, "_step_idokerettel", lassu)
    hivott = {}

    def tartalek(k):
        hivott["deadline_ms"] = k["deadline_ms"]
        return {"action": {"type": "play", "card": "C2"}, "explanation": "tartalék"}
    t0 = time.time()
    v = tm.step_valasz(dict(KERES), None, tartalek)
    vege.set()
    assert time.time() - t0 < 2.0
    assert v["action"]["card"] == "C2" and v["meta"]["source"] == "fallback"
    assert v["request_id"] == "r1" and hivott["deadline_ms"] <= 2000


def test_gyors_terv_valasza_megy(monkeypatch):
    monkeypatch.setattr(tm, "_step_idokerettel",
                        lambda keres, dd_zar=None, tartalek_fv=None: {"action": {"type": "play", "card": "SA"}})
    v = tm.step_valasz(dict(KERES), None, lambda k: {"action": {"card": "C2"}})
    assert v["action"]["card"] == "SA"


def test_a_szal_latja_a_megallitot(monkeypatch):
    latott = {}

    def nez(keres, dd_zar=None, tartalek_fv=None):
        latott["m"] = tm._megallito()
        return {"action": {"type": "play", "card": "SA"}}
    monkeypatch.setattr(tm, "_step_idokerettel", nez)
    allj = object()
    tm.megallitoval(allj)
    try:
        tm.step_valasz(dict(KERES), None, lambda k: None)
    finally:
        tm.megallitoval(None)
    assert latott["m"] is allj


def test_kozos_keret_a_reszeknek():
    """A lépés közös keretéből a részek legfeljebb a maradékot kapják."""
    tm._SZAL.lepes_vege = time.time() + 5
    try:
        assert tm._hatarido_s({"deadline_ms": 180000}) <= 5
        assert not tm._van_ido_opcionalisra({"deadline_ms": 180000})
    finally:
        tm._SZAL.lepes_vege = None
    assert tm._hatarido_s({"deadline_ms": 180000}) == 180 * tm.ARANY


def test_lassu_tartalek_helyett_veszlap(monkeypatch):
    vege = threading.Event()
    monkeypatch.setattr(tm, "_step_idokerettel", lambda *a, **k: vege.wait(10))
    k = dict(KERES, legal_actions={"cards": ["S2", "H5", "HA"]},
             state={"contract": {"strain": "S"}, "current_trick": [{"seat": "W", "card": "H3"}]})

    def lassu_tartalek(kk):
        vege.wait(10)
        return {"action": {"card": "HA"}}
    t0 = time.time()
    v = tm.step_valasz(k, None, lassu_tartalek)
    vege.set()
    assert time.time() - t0 < 2.0 * tm.VESZ_ARANY + 0.3
    assert v["action"]["card"] == "H5" and "vészlap" in v["summary"]
