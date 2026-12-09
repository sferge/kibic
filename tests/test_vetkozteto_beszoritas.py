"""VETKOZTETO_BESZORITAS (a szerkesztő, 2026-12-08, a 91. tábla mintájára — színcserével:
♠↔♥, ♦↔♣). Adu ♥; a 7. ütéstől Kelet ♥9542 ♠D ♣7 ♦D, Nyugat ♠96 ♣85 ♦K52, Dél ♠KB104
♦1076 (Észak káróból üres); 7-ből 6 kell. A 4 adu után Dél káródobásai szerint: 0 — a ♠D
magas; 1 — ♦D (Nyugat kicsit tesz), ♠D ki, Dél kénytelen kárót hívni; 2 — a ♦D-t a ♦K
átüti."""
from types import SimpleNamespace

import pytest

from kibic.domain.kartya import Kez, Lap, Leosztas
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor.tervkonyvelo import KTerv, lejatszik
from kibic.motor.tervsema import Allas, _vetkozteto, peldanyok, technikak_betoltese
from kibic.szolgaltatas import tervmuhely as tm

CSERE = {"S": "H", "H": "S", "D": "C", "C": "D"}


def L(x):
    return Lap.parse(CSERE[x[0]] + x[1:])


H = {"E": "SA SJ S9 S5 S4 S2 HA HQ DA D7 CQ C9 C8", "W": "S7 S3 H9 H6 H3 D8 D5 D4 CK C5 C4 C3 C2",
     "S": "SK ST HK HJ HT H4 H2 DT CA CJ CT C7 C6", "N": "D2 D3 D6 D9 DJ DK DQ H5 H7 H8 S6 S8 SQ"}
PLAY = "DT D4 DJ DA SA ST S3 S6 SJ SK S7 S8 CA C3 D2 C8 CJ C4 SQ C9 H5 HA H2 H3".split()
KEZ = {u: {L(x) for x in s.split()} for u, s in H.items()}
ULES = {l: u for u, ls in KEZ.items() for l in ls}
LEJATSZOTT = [(ULES[L(c)], L(c)) for c in PLAY]
LENT = {l for _, l in LEJATSZOTT}


def _allas():
    k = {u: KEZ[u] - LENT for u in KEZ}
    return Allas(felvevo="E", adu="H", kezek={"E": k["E"], "W": k["W"]}, kint=k["N"] | k["S"],
                 cel=6, hatra=7, soron="E")


def _peldany():
    return next(x for x in peldanyok(_allas(), technikak_betoltese())
                if x.sema.azon == "VETKOZTETO_BESZORITAS")


def test_szerepek():
    r = _vetkozteto(_allas(), "S")
    assert r["V"] == L("HQ") and r["F"] == L("HK") and r["SZ2"] == "D"
    assert r["R"] == [L("CQ")] and r["K2"] == [L("CK")] and r["KIS"] == [L("C2")] and r["N2"] == 3


@pytest.mark.parametrize("ag,dob", [("0", ["H4", "HT", "HJ", "HK"]), ("1", ["H4", "C6", "HT", "HJ"]),
                                    ("2", ["H4", "C6", "C7", "HT"])])
def test_harom_ag(ag, dob):
    p = _peldany()
    lo = Leosztas({u: Kez(frozenset(KEZ[u])) for u in KEZ})
    vedo = tj.vedo_dd(tm._dd_fv(None), lo, Kontraktus.parse("3H", "E"))
    it = iter(L(x) for x in dob)

    def vf(j):
        u = j.soron()
        if u == "S" and 24 <= len(j.lapok) < 40:
            return next(it)                       # Dél dobásai a záró adukra (az ág)
        return vedo(j, u)
    vil = SimpleNamespace(kezek={u: SimpleNamespace(lapok=frozenset(KEZ[u])) for u in KEZ})
    naplo = []
    n = lejatszik(KTerv([p]), vil, "E", "H", LEJATSZOTT, vf, cel=9, naplo=naplo)
    assert n >= 9
    assert any(f"az ág: {ag}" in x for x in naplo)


def test_szandekos_kiadas_nem_felulvizsgalando():
    """A 93. tábla: a beszorítás ágának kiadása (♥D, bedobás) szándékos — a kiadás előtti
    felülvizsgálat nem indul (az új terv a félig lejátszott sémát már nem ismerné fel)."""
    from kibic.motor.tervsema import Kor
    p = _peldany()
    kiad = next(k for k in p.korok if k.fajta == "kiad")
    v = SimpleNamespace(folyo=(SimpleNamespace(p=p), kiad, 40))
    assert tm._szandekos_kiadas(v)
    v2 = SimpleNamespace(folyo=(SimpleNamespace(p=SimpleNamespace(sema=SimpleNamespace(azon="KIENGEDES"))),
                                Kor("kiad", "C"), 40))
    assert not tm._szandekos_kiadas(v2)
    assert not tm._szandekos_kiadas(SimpleNamespace(folyo=None))


# ATUTES_ELAKASZT (a 95. tábla, színcserével): a 12. ütésben Kelet ♠D-t hív (♣↔♦ csere után
# ♦D), Nyugat ♦K5 — az átütés után Nyugat a kis lappal kiadná az utolsó ütést, Kelet magas
# ♠D-je (eredetiben ♥D) elakadna. Nyugat kicsit tesz.
PLAY95 = ("DT D4 DJ DA SA ST S3 S6 SJ SK S7 S8 CA C2 D2 C8 CJ C3 SQ C9 DK D7 CT D5 DQ S2 H2 D8 "
          "S9 H4 H6 H5 S5 HT H9 H7 S4 HJ H3 D3 HA HK C4 H8 CQ C6").split()


@pytest.mark.parametrize("be,vart", [(True, "C5"), (False, "CK")])
def test_atutes_nem_akasztja_el_a_partner_nyerojet(monkeypatch, be, vart):
    from kibic.motor import tervkonyvelo as tk
    from kibic.motor.tervkonyvelo import Vegrehajto
    monkeypatch.setitem(tk.SZABALY, "ATUTES_ELAKASZT", be)
    lap = [(ULES[L(c)], L(c)) for c in PLAY95]
    j = tj.Jatek({u: set(KEZ[u]) for u in KEZ}, "E", "H", lap, tj.Terv(()))
    v = Vegrehajto(KTerv([]), j)
    v.cel = 9
    assert v.lap("W") == L(vart)
