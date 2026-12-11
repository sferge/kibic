"""DOBAS_ELVLISTA (az audit 4.2, a szerkesztő 2026-12-11): a dobás egy elvlistából, kimondott
sorrendben — előbb a kizárólagos elvek, aztán a pontozó szempontok; az ok a döntő elv
szövege. A 112. tábla színcserével (lásd test_sema_lap_vedes)."""
from kibic.motor import tervkonyvelo as tk

from test_sema_lap_vedes import FOGL, L, _v


def test_minden_elvnek_van_fuggvenye():
    for nev, kapcsolo, szoveg in tk.DOBAS_KIZAROLAGOS:
        assert hasattr(tk.Vegrehajto, "_dk_" + nev.lower()) and szoveg
        assert kapcsolo is None or kapcsolo in tk.SZABALY
    for nev, kapcsolo, szoveg in tk.DOBAS_SZEMPONTOK:
        assert hasattr(tk.Vegrehajto, "_ds_" + nev.lower()) and szoveg
        assert kapcsolo is None or kapcsolo in tk.SZABALY


def test_ugyanaz_mint_a_regi(monkeypatch):
    for fogl in (FOGL, FOGL - {L("DJ")}, set()):
        monkeypatch.setitem(tk.SZABALY, "DOBAS_ELVLISTA", False)
        regi = _v()._dobas("W", fogl)
        monkeypatch.setitem(tk.SZABALY, "DOBAS_ELVLISTA", True)
        assert _v()._dobas("W", fogl) == regi


def test_az_ok_a_dontő_elv(monkeypatch):
    monkeypatch.setitem(tk.SZABALY, "DOBAS_ELVLISTA", True)
    v = _v()
    v._dobas("W", FOGL - {L("DJ")})
    assert v._utolso_dobas_ok == "LOPHATO_NYERO"
    v._dobas("W", FOGL)
    assert v._utolso_dobas_ok in {n for n, _, _ in tk.DOBAS_SZEMPONTOK}
    assert "helyett" in v._utolso_dobas_szoveg
