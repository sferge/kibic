"""HATTER_LEALLITAS (2026-12-02): a háttértervezés leállítható, a folyamatai kilőve;
a terhelésmérés a naplóhoz (TERHELES_NAPLO)."""
import time

import pytest

from kibic.motor import tervparhuzam as tp


def _lassu(_e):
    time.sleep(30)
    return ("k", 1)


class E:
    fajta = "egy"
    kulcs = ("teszt-hatter",)


def test_megallito_kiloi_a_folyamatokat(monkeypatch):
    monkeypatch.setattr(tp, "_munkas", _lassu)
    monkeypatch.setattr(tp, "tarbol", lambda k: None)
    monkeypatch.setattr(tp, "szalak_szama", lambda: 2)
    monkeypatch.setenv("KIBIC_MP", "fork")
    t0 = time.time()
    tp.megallitoval(lambda: time.time() - t0 > 1.0)
    try:
        with pytest.raises(tp.Megallitva):
            tp.szamol_mind([E()])
    finally:
        tp.megallitoval(None)
    assert time.time() - t0 < 10


def test_terheles_adat():
    from kibic.szolgaltatas import terheles
    assert terheles.adat() is None

    def munka():
        sum(i * i for i in range(200000))
        return terheles.adat()
    a = terheles.mert("bid", munka)
    assert a["inflight_start"] == {"bid": 1} and a["cpu_ms"] >= 0 and a["wall_ms"] >= a["cpu_ms"] - 50
    assert terheles.allapot()["inflight"] == {}


def test_uj_allasnal_a_regi_hattertervezes_leall(monkeypatch):
    from types import SimpleNamespace
    from kibic.motor import tervdontes as td

    def dontes(ja, kulcs, megallito=None):
        while not megallito():
            time.sleep(0.05)
        return None
    monkeypatch.setattr(td, "dontes", dontes)
    monkeypatch.setattr(td, "HATTER_S", 30.0)
    ja1 = SimpleNamespace(lejatszott=[1] * 4, ules="S")
    ja2 = SimpleNamespace(lejatszott=[1] * 5, ules="N")
    d, kesz = td.dontes_hataridovel(ja1, "parti", 0.1)
    assert not kesz and td.hatterben() == 1
    regi = next(iter(td._FUTO.values()))
    td.dontes_hataridovel(ja2, "parti", 0.1)
    regi[1].wait(2)
    assert regi[1].is_set()                       # a régi állás tervezése leállt
    # a határ: egyszerre legfeljebb HATTER_MAX fut
    monkeypatch.setattr(td, "HATTER_MAX", 1)
    ja3 = SimpleNamespace(lejatszott=[1] * 6, ules="S")
    assert td.dontes_hataridovel(ja3, "masik", 0.1) == (None, False)
    assert all(p[0] != "masik" for p in td._FUTO)
    for f in list(td._FUTO.values()):
        f[3].set()
