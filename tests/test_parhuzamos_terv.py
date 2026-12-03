"""PARHUZAMOS_TERV (2026-12-02): a világok értékelése több folyamatban ugyanazt adja, mint
egy szálon, és a folyamatok a hívás végén (megálláskor is) leállnak."""
import json
import os
import pathlib
import time

from kibic.szolgaltatas import atjaro, tervmuhely as tm

KERES = json.loads((pathlib.Path(__file__).parent / "adat_play_tervmuhely.json").read_text())


def _gyerekek() -> int:
    try:
        return len(pathlib.Path(f"/proc/{os.getpid()}/task/{os.getpid()}/children").read_text().split())
    except OSError:
        return 0


def _terv(monkeypatch, tmp_path, folyamatok: str):
    monkeypatch.setattr(tm, "TAR", tmp_path / folyamatok)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    monkeypatch.setattr(tm, "VILAG", 12)
    monkeypatch.setenv("KIBIC_TERV_FOLYAMATOK", folyamatok)
    # a döntő szakasz az időkeretig fut: terhelt gépen a két futás más világszámnál állhat
    # meg, ezért itt rögzített (DONTO_MAX = VILAG + 2 blokk, időkorlát nélkül is elfér)
    from kibic.motor import tervkonyvelo as tk
    monkeypatch.setattr(tk, "DONTO_MAX", 36)
    monkeypatch.setattr(tk, "DONTO_MIN", 36)
    monkeypatch.setattr(tk, "DONTO_BLOKK", 12)
    v = tm.plan_valasz(dict(KERES))
    r = json.loads(next((tmp_path / folyamatok).glob("*.json")).read_text())
    return v["plan"]["name"], [(c["nev"], c["n"], c["utesek"]) for c in r["jeloltek"]]


def test_parhuzamos_ugyanaz_mint_egy_szalon(monkeypatch, tmp_path):
    egy = _terv(monkeypatch, tmp_path, "1")
    ketto = _terv(monkeypatch, tmp_path, "2")
    assert egy == ketto
    assert _gyerekek() == 0, "a folyamatok leálltak"


def test_parhuzamos_surgetesre_megall(monkeypatch, tmp_path):
    from kibic.szolgaltatas.surgetes import Feladat
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    monkeypatch.setenv("KIBIC_TERV_FOLYAMATOK", "2")
    monkeypatch.setenv("KIBIC_PLAY_TERVMUHELY", "1")
    monkeypatch.setenv("KIBIC_TERVEZO", "0")
    f = Feladat("teszt-par:1", "play")
    f.siess.set()
    t = time.time()
    v = atjaro._play_dontes(dict(KERES), feladat=f)
    assert v["meta"]["pipeline"] == "kibic_tervmuhely" and v["meta"]["kibic"]["stopped"] == "SURGETES"
    assert time.time() - t < 30
    time.sleep(0.5)
    assert _gyerekek() == 0


def test_foglalt_dds_zar_mellett_sem_akad_el(monkeypatch, tmp_path):
    """Ha egy másik szál a fork pillanatában a DDS-zárat tartja, a gyerek nem várhat rá."""
    import threading
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    monkeypatch.setattr(tm, "VILAG", 8)
    monkeypatch.setenv("KIBIC_TERV_FOLYAMATOK", "2")
    zar = threading.RLock()
    allj = threading.Event()

    def foglal():
        while not allj.is_set():
            with zar:
                time.sleep(0.05)
            time.sleep(0.001)
    sz = threading.Thread(target=foglal, daemon=True)
    sz.start()
    try:
        t = time.time()
        v = tm.plan_valasz(dict(KERES), zar)
        assert v["plan"]["name"]
        assert time.time() - t < 120
    finally:
        allj.set()
        sz.join()
