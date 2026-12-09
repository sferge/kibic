"""DOBAS_SORREND (a szerkesztő, 2026-12-09, FS01 8. tábla 6♠ — itt színcserével: ♠↔♥,
♦↔♣; adu ♥). Nyugat ♥ÁB7652 ♠D5 ♣DB2 ♦K2, Kelet ♥K83 ♠K10 ♣ÁK64 ♦ÁD74; a ♣10 indulás
és két adukör után Északnál a ♥D (Dél kimutatott). A két pikket a treffekre (a 4. treff)
és a kárókra (a 3. káró) dobjuk: a lopható dobás marad utoljára — az Északé úgyis (a ♥D),
a dobás megvan. Előbb a közös mag (3 treff, 2 káró), aztán ha a treff 4-2 (a 4. Északnál),
a 4. treff; ha 3-3, a 3. káró."""
from types import SimpleNamespace

import pytest

from kibic.domain.kartya import Kez, Lap, Leosztas
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor import tervkonyvelo as tk
from kibic.motor.tervkonyvelo import KTerv, lejatszik
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese
from kibic.szolgaltatas import tervmuhely as tm

CSERE = {"S": "H", "H": "S", "D": "C", "C": "D"}


def _kez(s):
    return {Lap.parse(CSERE[x[0]] + x[1:]) for x in s.split()}


W = "SA SJ S7 S6 S5 S2 HQ H5 DQ DJ D2 CK C2"
E = "SK S8 S3 HK HT DA DK D6 D4 CA CQ C7 C4"
VILAG = {   # (Észak, Dél) — eredeti színekben; a név a (színcsere utáni) treff elosztása
    "4-2": ("SQ ST S9 HJ H9 H7 H3 DT D9 D8 D3 C8 C6", "S4 HA H8 H6 H4 H2 D7 D5 CJ CT C9 C5 C3"),
    "3-3": ("SQ ST S9 HJ H9 H7 H3 DT D9 D8 C8 C6 C3", "S4 HA H8 H6 H4 H2 D7 D5 D3 CJ CT C9 C5"),
}
ELEJE = [("N", "DT"), ("E", "D4"), ("S", "D5"), ("W", "DQ"), ("W", "SA"), ("N", "S9"), ("E", "S3"),
         ("S", "S4"), ("W", "S2"), ("N", "ST"), ("E", "SK"), ("S", "D7")]


def _vilag(nev):
    n, s = VILAG[nev]
    kez = {"W": _kez(W), "E": _kez(E), "N": _kez(n), "S": _kez(s)}
    lej = [(u, Lap.parse(CSERE[c[0]] + c[1:])) for u, c in ELEJE]
    return kez, lej


def _tervek(kez, lej):
    lent = {l for _, l in lej}
    k = {u: kez[u] - lent for u in kez}
    a = Allas(felvevo="W", adu="H", kezek={"W": k["W"], "E": k["E"]}, kint=k["N"] | k["S"],
              cel=9, hatra=10, soron="E")
    vc = {p.szin: p for p in peldanyok(a, technikak_betoltese()) if p.sema.azon == "VESZTOCSERE"}
    return KTerv([vc["D"], vc["C"]]), KTerv([vc["C"], vc["D"]])


def _jatek(nev, terv_i):
    kez, lej = _vilag(nev)
    lo = Leosztas({u: Kez(frozenset(kez[u])) for u in kez})
    vedo = tj.vedo_dd(tm._dd_fv(None), lo, Kontraktus.parse("6H", "W"))
    vil = SimpleNamespace(kezek={u: SimpleNamespace(lapok=frozenset(kez[u])) for u in kez})
    return lejatszik(_tervek(kez, lej)[terv_i], vil, "W", "H", lej, lambda j: vedo(j, j.soron()), cel=12)


@pytest.mark.parametrize("nev", ["4-2", "3-3"])
@pytest.mark.parametrize("terv_i", [0, 1])
def test_a_lophato_dobas_marad_utoljara(nev, terv_i):
    """Mindkét elosztásban, a terv egységeinek bármely sorrendjében: 12 ütés."""
    assert _jatek(nev, terv_i) >= 12


def test_kikapcsolva_a_terv_sorrendje(monkeypatch):
    """Kikapcsolva a terv sorrendje dönt: a „káró előbb” (♦ vesztőcsere elöl) a 4-2-es
    treffnél bukik (Észak a 3. kárót lopja, a ♠D még bent van), a „treff előbb” a 3-3-as
    treffnél (a 4. treffet lopja)."""
    monkeypatch.setitem(tk.SZABALY, "DOBAS_SORREND", False)
    assert _jatek("4-2", 0) == 11 and _jatek("3-3", 1) == 11
