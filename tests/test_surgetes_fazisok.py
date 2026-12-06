"""
Életjel: mit csinál éppen a kibic (2026-12-06).

Az MB a hosszú döntésnél életjelet kér (`/v1/bridge/urge`). Eddig a tervműhely
kérései (`/plan`, `/step`) és a terítés (`/claim`) nem voltak a nyilvántartásban
(„Nem találom ezt a kérést…”), a licit végig „Sorra várok” volt, és több
uvicorn-folyamatnál az életjel egy másik folyamatba eshetett. Most minden döntés
benne van, a szöveg a szerepet és a fázist mondja, és a folyamatok egy közös
könyvtárból látják egymás feladatait.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

import pytest

from kibic.szolgaltatas import surgetes as surg


def _urge(eredeti, parancs="status", rid="u1"):
    return {"protocol": "mohabridzs-ai/1.1", "request_id": rid,
            "original_request_id": eredeti, "command": parancs, "deadline_ms": 3000}


def _feladat(dontes="play", rid="m:1:play:3", tar=None):
    tar = tar or surg.Feladattar()
    f, uj = tar.indul({"request_id": rid, "deadline_ms": 20000}, dontes)
    assert uj
    return f, tar


# --- a szöveg: szerep és fázis ------------------------------------------------

def test_licit_fazis_es_szimulacio_a_dds_horogbol():
    f, tar = _feladat("bid", "m:1:bid:4")
    with surg.aktiv(f):
        f.jelent("licit")
        assert "licitemet választom" in f.uzenet()
        surg.dd_tabla_jelzes(1)                  # a solver/dds.py táblás bejárata hívja
        surg.dd_tabla_jelzes(31)
    assert f.szakasz == "licit_szimulacio"
    t = f.uzenet()
    assert "licitmenetet tervezem" in t and "32 lehetséges leosztás" in t
    assert surg.valasz(_urge("m:1:bid:4"), f, tar=tar)["progress"]["simulated_deals"] == 32
    # a szálhoz kötés a kontextus után megszűnik: más szálon / később nem hat
    surg.dd_tabla_jelzes(5)
    assert f.reszlet["szimulalt"] == 32


def test_a_dds_horog_lejatszasnal_nem_hat():
    f, _ = _feladat("play")
    with surg.aktiv(f):
        f.jelent("kovetkeztetes", szerep="vedo")
        surg.dd_tabla_jelzes(10)
    assert f.szakasz == "kovetkeztetes"


@pytest.mark.parametrize("szerep, vart", [
    ("vedo", "ellenjátékot tervezem"),
    ("felvevo", "Felvevőként lapot választok"),
])
def test_mintavetel_szerep_szerint(szerep, vart):
    f, _ = _feladat("play")
    f.jelent(szerep=szerep)
    f.keret(10.0, 3000)
    for _ in range(8):
        f.dd_eredmeny([], 0.0)
    t = f.uzenet()
    assert vart in t and "8 lehetséges leosztást" in t


def test_felvevojatek_terv_szovege_vilagokkal():
    f, tar = _feladat("step", "m:1:step:5")
    with surg.aktiv(f):
        surg.jelez("tervezes", keret_s=30.0, elso=True)
        surg.jelez(tervek=12, vilag=0, vilag_cel=60)
        surg.jelez(vilag=17)
    t = f.uzenet()
    assert "felvevőjáték-terven" in t and "12 jelölt tervet" in t and "17/60" in t
    assert "első terve" in t
    p = surg.valasz(_urge("m:1:step:5"), f, tar=tar)["progress"]
    assert p["role"] == "felvevo" and p["plans"] == 12 and p["worlds"] == 17
    assert p["worlds_target"] == 60 and 0 < p["eta_ms"] <= 30500


def test_ujratervezes_oka_lapot_nem_nevez_meg():
    from kibic.szolgaltatas.tervmuhely import ujratervezes_oka
    assert ujratervezes_oka("kimutatás: Nyugat ♥ — a terv esélye 60% → 20%") == "egy védő kimutatott"
    assert ujratervezes_oka("eltérés a tervtől: ♠K helyett ♠2") == "a játék eltért a tervemtől"
    assert ujratervezes_oka("valami egészen más") is None
    f, _ = _feladat("step")
    f.jelent("ujratervezes", ok=ujratervezes_oka("eltérés a tervtől: ♠K helyett ♠2"))
    t = f.uzenet()
    assert t.startswith("Újratervezek (a játék eltért a tervemtől)")
    assert "♠" not in t


def test_unknown_szoveg_es_a_tobbi_munka():
    tar = surg.Feladattar()
    v = surg.valasz(_urge("nincs"), None, None, tar)
    assert v["status"] == "unknown" and "nem ismerem" in v["message"]
    _feladat("play", "m:9", tar)
    v = surg.valasz(_urge("nincs"), None, None, tar)
    assert "1 más döntésen" in v["message"]


# --- több folyamat: a közös könyvtár ---------------------------------------------

@pytest.fixture
def kozos(tmp_path):
    return surg.KozosTar(tmp_path / "urge")


def test_kozos_pillanatkep_masik_folyamatnak(kozos):
    """Az A folyamat feladatát a B folyamat (más pid) a közös könyvtárból látja."""
    a = surg.Feladattar(kozos=kozos)
    f, _ = a.indul({"request_id": "m:2:play:7"}, "play")
    f.jelent("kovetkeztetes", szerep="vedo")
    # B folyamat: ugyanaz a könyvtár, de a pillanatképben más pid él
    d = kozos.olvas("m:2:play:7")
    d["pid"] = os.getppid()
    kozos.ir(d)
    b = surg.Feladattar(kozos=kozos)
    assert b.keres("m:2:play:7") is None
    tf = b.kozos_keres("m:2:play:7")
    assert tf is not None and tf.tavoli_pid == os.getppid()
    v = surg.valasz(_urge("m:2:play:7"), tf, tar=b)
    assert v["status"] == "working" and v["message"].startswith("Védőként")


def test_kozos_surgetes_eljut_a_dolgozo_folyamathoz(kozos, monkeypatch):
    monkeypatch.setattr(surg, "JELZO_NEZES_S", 0.0)
    a = surg.Feladattar(kozos=kozos)
    f, _ = a.indul({"request_id": "m:3:play:2"}, "play")
    assert not f.megallito()
    d = kozos.olvas("m:3:play:2")
    d["pid"] = os.getppid()
    tavoli = surg.Feladat.adatbol(d, kozos)
    surg.parancs_vegrehajt(tavoli, "cancel")
    assert f.megallito() and f.megszakitva       # a dolgozó folyamat a jelzőfájlból látja
    # a kész válasz is átjut
    f.kesz({"request_id": "m:3:play:2", "action": {"type": "play", "card": "S2"}})
    d = kozos.olvas("m:3:play:2")
    d["pid"] = os.getppid()
    kozos.ir(d)
    v = surg.valasz(_urge("m:3:play:2"), surg.Feladattar(kozos=kozos).kozos_keres("m:3:play:2"))
    assert v["status"] == "ready" and v["response"]["action"]["card"] == "S2"


def test_kozos_halott_folyamat_feladata_nem_dolgozik(kozos):
    a = surg.Feladattar(kozos=kozos)
    a.indul({"request_id": "m:4:play:1"}, "play")
    p = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"],
                       capture_output=True, text=True)
    d = kozos.olvas("m:4:play:1")
    d["pid"] = int(p.stdout)                      # ez a folyamat már nem él
    kozos.ir(d)
    assert surg.Feladattar(kozos=kozos).kozos_keres("m:4:play:1") is None


def test_uj_kereskor_a_regi_jelzofajl_torlodik(kozos):
    kozos.jelez("m:5", "expedite")
    f, _ = surg.Feladattar(kozos=kozos).indul({"request_id": "m:5"}, "bid")
    assert kozos.jelzes("m:5") is None and not f.megallito()


# --- HTTP: a tervműhely kérése is a nyilvántartásban ------------------------------

@pytest.fixture
def kliens(monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from kibic.szolgaltatas import api
    monkeypatch.setattr(api, "ATJARO_TITOK", "")
    return TestClient(api.app)


def test_http_step_futas_kozben_working_es_expedite(kliens, monkeypatch):
    """A /step alatt az életjel a felvevőjáték-tervet mondja (nem „nem találom”),
    és az expedite a tervműhely megállítóján át megállítja."""
    from kibic.szolgaltatas import tervmuhely as tm
    elindult = threading.Event()

    def lassu_step(keres, dd_zar=None, tartalek_fv=None):
        tm._eletjel("tervezes", keret_s=20.0, elso=True)
        tm._eletjel(tervek=9, vilag=0, vilag_cel=60)
        elindult.set()
        for i in range(200):
            if tm._megallito() is not None and tm._megallito()():
                break
            tm._eletjel(vilag=i)
            time.sleep(0.02)
        return {"request_id": keres["request_id"], "status": "ok", "action": {"type": "play", "card": "S2"}}
    monkeypatch.setattr(tm, "step_valasz", lassu_step)
    rid = "m:http:step:1"
    ki: dict = {}
    t = threading.Thread(target=lambda: ki.setdefault(
        "r", kliens.post("/v1/bridge/step", json={"request_id": rid, "deadline_ms": 20000},
                         headers={"Idempotency-Key": rid})))
    t.start()
    assert elindult.wait(10)
    v = kliens.post("/v1/bridge/urge", json=_urge(rid)).json()
    assert v["status"] == "working", v
    assert "felvevőjáték-terven" in v["message"] and "9 jelölt tervet" in v["message"]
    v = kliens.post("/v1/bridge/urge", json=_urge(rid, "expedite")).json()
    t.join(10)
    assert not t.is_alive() and ki["r"].status_code == 200
    v = kliens.post("/v1/bridge/urge", json=_urge(rid)).json()
    assert v["status"] == "ready" and v["response"]["action"]["card"] == "S2"


def test_http_bid_a_licit_fazisat_mondja(kliens, monkeypatch):
    from kibic.szolgaltatas import api
    elindult, tovabb = threading.Event(), threading.Event()

    def lassu_bid(keres, betolto):
        elindult.set()
        tovabb.wait(10)
        return {"request_id": keres["request_id"], "action": {"type": "bid", "call": "P"}}
    monkeypatch.setattr(api, "bid_dontes", lassu_bid)
    rid = "m:http:bid:1"
    t = threading.Thread(target=lambda: kliens.post(
        "/v1/bridge/bid", json={"request_id": rid}, headers={"Idempotency-Key": rid}))
    t.start()
    assert elindult.wait(10)
    v = kliens.post("/v1/bridge/urge", json=_urge(rid)).json()
    tovabb.set()
    t.join(10)
    assert v["status"] == "working" and "licitemet választom" in v["message"]
    assert v["progress"]["role"] == "licit"
