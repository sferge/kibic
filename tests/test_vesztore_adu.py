"""Vesztőre vesztő az adukontrollért (VESZTORE_ADU) és a dobás ütéspotenciálja
(DOBAS_POTENCIAL) — a szerkesztő, 2026-12-02 (a 30. parti, 3♥).

A példák saját leosztások (claude/sematar-naplo-cselek.md, 12.)."""
from kibic.domain import Lap
from kibic.motor import tervjatszo as tj
from kibic.motor.tervfogas import dobas_koltseg, szin_potencial
from kibic.motor.tervkonyvelo import DOB
from kibic.motor.tervsema import Allas, hozzatetelek, technikak_betoltese

R = dict(zip("23456789TJQKA", range(2, 15)))


def _r(s):
    return tuple(R[c] for c in s)


def _L(sz, s):
    return [Lap.parse(sz + c) for c in s]


def _kez(s):
    ki = set()
    for sz, r in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + c) for c in r}
    return ki


def test_potencial_hosszusagi_utes():
    """K1097 / ÁD6 a B852 ellen: a negyedik lap hosszúsági ütés — a 7-es nem vesztő."""
    assert szin_potencial(_r("KT97"), _r("AQ6"), _r("J852")) == 4
    assert szin_potencial(_r("KT9"), _r("AQ6"), _r("J852")) == 3
    assert dobas_koltseg(_L("C", "KT97"), _L("C", "AQ6"), _L("C", "J852"), Lap.parse("C7"), 6, 6) > 0.5


def test_potencial_elobb_kienged():
    """D95 / Á32 a K-val szemben (a 30. parti ismétlése, 5. ütés): előbb kiengedünk, így a D
    megmarad (a ♠5 alig ér valamit, a ♣7 sokat). A mohó „előbb az Á” a D-t a K alá ejtette, és a kis pikket
    értékesebbnek látta a ♣K1097 negyedik lapjánál."""
    c = dobas_koltseg(_L("C", "KT97"), _L("C", "AQ6"), _L("C", "J852"), Lap.parse("C7"), 9, 9)
    s = dobas_koltseg(_L("S", "Q95"), _L("S", "A32"), _L("S", "KJT876"), Lap.parse("S5"), 9, 9)
    assert s < c


def test_potencial_valodi_veszto():
    """D9 / Á7 a KB108 ellen: a 9-es valódi vesztő (az eldobása nem csökkenti a szín ütéseit)."""
    assert dobas_koltseg(_L("S", "Q9"), _L("S", "A7"), _L("S", "KJT8"), Lap.parse("S9")) == 0


# 4♠ Dél, Nyugat ♥Á, ♥K. A ♥K-ra a ♦2 (vesztőre vesztő): 10 ütés; lopás: 9 (DD).
PELDA = {"S": _kez("AQ962.6.K72.AK92"), "N": _kez("K54.932.A43.T874"),
         "W": _kez("J873.AK875.QJ8.6"), "E": _kez("T.QJT4.T965.QJ53")}
LEPES = [("W", "HA"), ("N", "H2"), ("E", "H4"), ("S", "H6"), ("W", "HK"), ("N", "H3"), ("E", "HT")]


def _allas(kint_adu=True) -> Allas:
    lement = {Lap.parse(l) for _, l in LEPES}
    mieink = PELDA["N"] | PELDA["S"]
    kint = {Lap.parse(s + r) for s in "SHDC" for r in "23456789TJQKA"} - mieink - lement
    if not kint_adu:
        kint = {l for l in kint if l.szin != "S"}
    return Allas(felvevo="S", adu="S", kezek={u: set(PELDA[u]) - lement for u in "NS"}, kint=kint,
                 cel=8, hatra=12, soron="S", utes=[(u, Lap.parse(l)) for u, l in LEPES[4:]])


def test_dd_a_pelda():
    from kibic.domain import Leosztas
    from kibic.domain.kartya import Kez
    from kibic.domain.pontozas import Kontraktus
    from kibic.solver.dds import lap_elemzes
    lo = Leosztas({u: Kez(frozenset(PELDA[u])) for u in "NESW"})
    d = {x.lap: x.felvevo_osszesen for x in lap_elemzes(lo, [l for _, l in LEPES], Kontraktus(4, "S", "", "S"))}
    assert d["D2"] == 10 and d["S2"] == 9


def test_sema_alkalmazhato():
    hz = [h for h in hozzatetelek(_allas(), technikak_betoltese()) if h.sema.azon == "VESZTORE_ADU"]
    assert len(hz) == 1 and hz[0].szerepek["H"] == "S" and hz[0].teendo == "dob"
    assert hz[0].rovid == "♥ vesztőre vesztő (adukontroll)"


def test_sema_nem_kell_ha_nincs_kint_adu():
    assert not [h for h in hozzatetelek(_allas(kint_adu=False), technikak_betoltese())
                if h.sema.azon == "VESZTORE_ADU"]


def test_vegrehajto_dob_valodi_vesztot(monkeypatch):
    """A terv döntése (DOB): a ♥K-ra Dél nem lop, hanem a ♦ vesztőt dobja (nem a ♣-ot:
    a ♣ÁK92 / ♣10874 negyedik lapja hosszúsági ütés lehet). (A végrehajtó próbája a
    ♠ + ♣ színkezelés tervével: az aduvesztő-osztályok — ADU_OSZTALY — itt az üres
    tervet tennék előre, mert a példa állásának célja kisebb a valódinál.)"""
    from kibic.motor import tervkonyvelo as _tk
    monkeypatch.setitem(_tk.SZABALY, "ADU_OSZTALY", False)
    from kibic.domain import Leosztas
    from kibic.domain.kartya import Kez
    from kibic.domain.pontozas import Kontraktus
    from kibic.motor.tervkonyvelo import lejatszik, tervjeloltek
    from kibic.solver.dds import lap_elemzes
    t = tervjeloltek(_allas(), technikak_betoltese(), max_db=20, igeny=1, ures=(11, 11), max_szim=200)
    assert t
    lo = Leosztas({u: Kez(frozenset(PELDA[u])) for u in "NESW"})
    k = Kontraktus(4, "S", "", "S")
    jk: list = []
    lejatszik(t[0], lo, "S", "S", [(u, Lap.parse(l)) for u, l in LEPES],
              lambda jj: tj._vedo_lap(lap_elemzes(lo, [str(l) for _, l in jj.lapok], k)), [], cel=10,
              jatek_ki=jk, utes_dontes={7: ("S", DOB, "vesztőre vesztő")})
    u, l = jk[0].lapok[7]
    assert u == "S" and l.szin == "D" and l.rang < 13
