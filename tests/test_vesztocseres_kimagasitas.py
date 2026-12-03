"""Kimagasítás vesztőcserével (VESZTOCSERES_KIMAGASITAS) és dobóhely a védők hívására
(DOBOHELY_VARAS) — a szerkesztő, 2026-12-03 (a 30./36. parti 3♥).

Saját leosztás: a 36. tábla szerkezete színcserével (♠ adu, ♣-ból rövidítenek, ♥ a
vesztőszín). 3♠ Dél; Nyugat ♣Á, ♣K."""
from kibic.domain import Lap
from kibic.motor import tervjatszo as tj
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese


def _kez(s):
    ki = set()
    for sz, r in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + c) for c in r}
    return ki


PELDA = {"S": _kez("AQJ964.A32.AQ6.5"), "N": _kez("3.Q954.KT97.J863"),
         "W": _kez("85.T86.J852.AKQ7"), "E": _kez("KT72.KJ7.43.T942")}
LEPES = [("W", "CA"), ("N", "C3"), ("E", "C2"), ("S", "C5"), ("W", "CK"), ("N", "C6"), ("E", "C4")]


def _allas(kezek=PELDA, lepes=LEPES) -> Allas:
    lement = {Lap.parse(l) for _, l in lepes}
    mieink = kezek["N"] | kezek["S"]
    kint = {Lap.parse(s + r) for s in "SHDC" for r in "23456789TJQKA"} - mieink - lement
    return Allas(felvevo="S", adu="S", kezek={u: set(kezek[u]) - lement for u in "NS"}, kint=kint,
                 cel=9, hatra=12, soron="S", utes=[(u, Lap.parse(l)) for u, l in lepes[4:]])


def _p(allas, azon):
    return [p for p in peldanyok(allas, technikak_betoltese()) if p.sema.azon == azon]


def test_dobohely_a_vedok_hivasara():
    """♣B8 az asztalon, a ♣Á, K után csak a ♣D van fölötte: dobóhely, a dobó kéz Dél."""
    p = _p(_allas(), "DOBOHELY_VARAS")
    assert len(p) == 1 and p[0].szin == "C" and p[0].szerepek["H"] == "S"
    assert [str(k.lap) for k in p[0].korok] == ["CJ"]
    # a B8-ból saját hívással nem megy: a B kikergeti a D-t, de a 8 fölött kint a 10, 9
    assert not _p(_allas(), "VESZTOCSERES_KIMAGASITAS")


def test_kikergetes_sajat_hivassal():
    """♣B10 a ♣D ellen: a B kikergeti a D-t, a 10 magas lesz."""
    kezek = dict(PELDA, N=_kez("3.Q954.K97.JT63"), E=_kez("KT72.KJ7.T43.942"))
    p = _p(_allas(kezek), "VESZTOCSERES_KIMAGASITAS")
    assert len(p) == 1 and p[0].hozam == 1
    assert [str(k.lap) for k in p[0].korok] == ["CJ", "CT"]


def test_nincs_valodi_veszto_nincs_sema():
    """Ha Délnek nincs valódi vesztője (minden lapja nyerő vagy ütést ér), nem dobhat."""
    kezek = dict(PELDA, S=_kez("AQJ9643.AKQ.AK.5"), N=_kez("2.J954.QT97.J863"),
                 W=_kez("85.T86.J852.AKQ7"), E=_kez("KT7.732.643.T942"))
    assert not _p(_allas(kezek), "DOBOHELY_VARAS")


def test_vegrehajto_dob_a_dobohely_mellett():
    """A dobóhelyes tervben a ♣K-ra Dél nem lop, hanem kőrvesztőt dob."""
    from kibic.domain import Leosztas
    from kibic.domain.kartya import Kez
    from kibic.domain.pontozas import Kontraktus
    from kibic.motor.tervkonyvelo import lejatszik, tervjeloltek
    from kibic.solver.dds import lap_elemzes
    t = [x for x in tervjeloltek(_allas(), technikak_betoltese(), max_db=60, igeny=1, ures=(11, 11),
                                 max_szim=400)
         if any(p.sema.azon == "DOBOHELY_VARAS" for p in x.lepesek)]
    assert t
    lo = Leosztas({u: Kez(frozenset(PELDA[u])) for u in "NESW"})
    k = Kontraktus(3, "S", "", "S")
    jk: list = []
    lejatszik(t[0], lo, "S", "S", [(u, Lap.parse(l)) for u, l in LEPES],
              lambda jj: tj._vedo_lap(lap_elemzes(lo, [str(l) for _, l in jj.lapok], k)), [], cel=9,
              jatek_ki=jk)
    u, l = jk[0].lapok[7]
    assert u == "S" and l.szin == "H"


def test_szinhianynal_a_dobast_nem_a_szimulacio_valasztja(monkeypatch, tmp_path):
    """DOBAS_ELEMZES (a 38. tábla színcserével: ♠ adu, ♣-ból rövidítenek): az asztal a
    ♠J-re üres, dobnia kell. 20 világon a ♦7 (a ♦K1097 negyedik lapja) két világgal
    „jobbnak” tűnt a ♥4-nél — zaj. A dobás szabálya dönt: ♥4 (DD: ♥4 9 ütés, ♦7 8)."""
    import json
    import pathlib
    from kibic.szolgaltatas import tervmuhely as tm
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    q = json.loads((pathlib.Path(__file__).parent / "adat_dobas_elemzes.json").read_text())
    v = tm.step_valasz(q)
    assert v["action"]["card"] == "H4", v.get("summary")
