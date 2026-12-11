"""KIUTES_DONTES (a szerkesztő, 2026-12-11, a 114. tábla):
1. a KIUTES ág a szakaszos tervben is adut hív (eddig a kiaduzás előtti egységek mellett nem
   volt adukör-jelölt, és a KIUTES ág ugyanazt játszotta, mint a HALASZT);
2. KIUTES_DONTETLEN: ha a szimuláció nem lát érdemi különbséget, az adu elsőbbsége dönt —
   a kiaduzás megy, ha a végrehajtó keretei (VESZTO_A_KIUTES_ELOTT) nem várakoztatnak.
A helyzet: a 113-as tervfájl (színcserével, adu ♠), lásd test_magas_adu_elobb."""
from types import SimpleNamespace

from kibic.motor import tervkonyvelo as tk
from kibic.szolgaltatas import tervmuhely as tm

from test_magas_adu_elobb import ADAT, _keres

KULCS = ("teszt-113", 0, 113, "E")


def _v(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    (tmp_path / (tm._fajlnev(KULCS) + ".json")).write_text(ADAT.read_text(encoding="utf-8"), encoding="utf-8")
    h = tm.helyzet(_keres())
    rek = tm.betolt(KULCS, h)
    v, j, _ = tm.vegrehajto(rek, h)
    return h, rek, v, j


def test_a_kiutes_ag_adut_hiv_a_szakaszos_tervben(monkeypatch, tmp_path):
    monkeypatch.setitem(tk.SZABALY, "MAGAS_ADU_ELOBB", False)
    _, _, v, j = _v(monkeypatch, tmp_path)
    v.kiutes_kenyszer = (len(j.lapok), tk.KIUTES)
    assert v.lap("E").szin == "S"


def test_a_halaszt_ag_nem(monkeypatch, tmp_path):
    monkeypatch.setitem(tk.SZABALY, "MAGAS_ADU_ELOBB", False)
    _, _, v, j = _v(monkeypatch, tmp_path)
    v.kiutes_kenyszer = (len(j.lapok), tk.HALASZT)
    assert v.lap("E").szin != "S"


def _dontes(monkeypatch, tmp_path, most, kesobb, varjon):
    h, rek, _, _ = _v(monkeypatch, tmp_path)
    monkeypatch.setattr(tm, "_vilag_keszlet", lambda *a, **k: (list(range(60)), {}))
    hivas = iter((most, kesobb))

    def ertekel(*a, **k):
        db = next(hivas)
        return [SimpleNamespace(n=60, vilag_utes={i: (9 if i < db else 8) for i in range(60)})]
    monkeypatch.setattr(tm, "ertekel_lepcsos", ertekel)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    v = SimpleNamespace(_kiutes_varjon=lambda: varjon)
    return tm._lepes_kiutes_dontes(_keres(), h, rek, None, v)


def test_dontetlennel_a_kiaduzas(monkeypatch, tmp_path):
    d, mod, (most, kesobb), n = _dontes(monkeypatch, tmp_path, 49, 50, False)
    assert mod == tk.KIUTES and "elsőbbsége" in d[0][3]


def test_dontetlennel_var_ha_a_keret_nem_engedi(monkeypatch, tmp_path):
    assert _dontes(monkeypatch, tmp_path, 49, 50, True)[1] is None


def test_dontetlen_kikapcsolva(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "SZABALY_KIUTES_DONTETLEN", False)
    assert _dontes(monkeypatch, tmp_path, 49, 50, False)[1] is None


def test_erdemi_kulonbsegnel_a_szimulacio(monkeypatch, tmp_path):
    assert _dontes(monkeypatch, tmp_path, 40, 50, False)[1] == tk.HALASZT
