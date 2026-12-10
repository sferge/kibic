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


def test_veszlap_lop_ha_a_vedok_viszik():
    """Színhiány, a védők viszik az ütést: a vészlap a legkisebb ütő adu (a 104. táblán a
    ♦K-ra dobott)."""
    k = dict(KERES, legal_actions={"cards": ["S3", "S7", "H4", "H9", "CA"]},
             state={"contract": {"strain": "H"}, "current_seat": "E",
                    "current_trick": [{"seat": "S", "card": "DK"}, {"seat": "W", "card": "D6"},
                                      {"seat": "N", "card": "D4"}]})
    assert tm._veszlap(k, "próba")["action"]["card"] == "H4"
    k["state"]["current_trick"][2] = {"seat": "N", "card": "H2"}       # Észak lopott: felül
    assert tm._veszlap(k, "próba")["action"]["card"] == "H4"
    k["state"]["current_trick"] = [{"seat": "N", "card": "DK"}, {"seat": "E", "card": "DA"}]
    k["state"]["current_seat"] = "W"                                     # a partner viszi: dob
    assert tm._veszlap(dict(k, legal_actions={"cards": ["S3", "H4"]}), "próba")["action"]["card"] == "S3"


def test_egy_terv_partinkent(monkeypatch):
    """Ha a parti előző lépése a háttérben még tervez, nem indul mellette második."""
    vege = threading.Event()
    hivas = []

    def lassu(keres, dd_zar=None, tartalek_fv=None):
        hivas.append(1)
        vege.wait(10)
        return {"action": {"type": "play", "card": "SA"}}
    monkeypatch.setattr(tm, "_step_idokerettel", lassu)
    monkeypatch.setattr(tm, "helyzet", lambda k: type("H", (), {"felvevo": "S"})())
    monkeypatch.setattr(tm, "_kulcs", lambda k, f: "parti-1")
    tart = lambda k: {"action": {"type": "play", "card": "C2"}}       # noqa: E731
    tm.step_valasz(dict(KERES), None, tart)
    v = tm.step_valasz(dict(KERES, request_id="r2"), None, tart)
    vege.set()
    assert len(hivas) == 1 and v["action"]["card"] == "C2"


def test_tervezes_folyik_a_play_nem_tervez_mellette(monkeypatch, tmp_path):
    """TERVEZES_FOLYIK (a 107. tábla): amíg a parti tervezése fut, a tervműhely más úton
    (a /play tervműhelyes útja, a /step tartalékaként) nem indít egy másodikat."""
    import threading
    kulcs = ("m", 0, 1, "E")
    monkeypatch.setattr(tm, "_kulcs", lambda keres, f: kulcs)
    monkeypatch.setattr(tm, "helyzet", lambda keres: type("H", (), {"felvevo": "E"})())
    kesz = threading.Event()
    sz = threading.Thread(target=kesz.wait, daemon=True)
    sz.start()
    tm._TERVEZES[kulcs] = sz
    try:
        assert tm.tervezes_folyik({}) is sz
    finally:
        kesz.set()
        sz.join()
        tm._TERVEZES.pop(kulcs, None)
    assert tm.tervezes_folyik({}) is None


def test_idomeres_reszek():
    """IDOMERES: a mért részek ideje összeadódik a lépés idejébe."""
    tm._meres_kezd()
    f = tm._mert("proba", lambda: time.sleep(0.1))
    f()
    f()
    d = tm._idok()
    assert d["reszek"]["proba"] >= 0.2 and d["lepes_s"] >= 0.2


def test_plan_nem_tervez_a_futo_mellett(monkeypatch):
    """TERVEZES_FOLYIK: ha a parti tervezése fut, a /plan a határidő 80%-áig vár, és ha
    addig nincs kész terv, nem tervez mellette (no_plan), hanem válaszol."""
    import threading
    kulcs = ("m", 0, 1, "E")
    kesz = threading.Event()
    sz = threading.Thread(target=kesz.wait, daemon=True)
    sz.start()
    h = type("H", (), {"felvevo": "E"})()
    monkeypatch.setattr(tm, "helyzet", lambda keres: h)
    monkeypatch.setattr(tm, "_kulcs", lambda keres, f: kulcs)
    monkeypatch.setattr(tm, "kenyszer_lap", lambda h: None)
    monkeypatch.setattr(tm, "betolt", lambda k, h: None)
    monkeypatch.setattr(tm, "_uj_terv", lambda *a, **k: (_ for _ in ()).throw(AssertionError("tervezett")))
    monkeypatch.setattr(tm, "_alap_valasz", lambda keres, tipus, status, szoveg: {"status": status})
    tm._TERVEZES[kulcs] = sz
    try:
        t = time.time()
        v = tm.plan_valasz({"deadline_ms": 1000})
        assert v["status"] == "no_plan" and time.time() - t < 1.0
    finally:
        kesz.set()
        sz.join()
        tm._TERVEZES.pop(kulcs, None)
