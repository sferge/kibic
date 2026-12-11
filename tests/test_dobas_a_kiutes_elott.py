"""DOBAS_A_KIUTES_ELOTT (a 41. tábla, 2026-12-03): a kint lévő felső adu kiütése kiadja a
hívást, és a védő lehívja a nyerőjét. Ha a terv következő köre egy magas lap, amelyre a
másik kezünk vesztőt dob, a dobás jön előbb.

Saját leosztás: a 41. tábla színcserével (a vesztőcserés kimagasítás tesztjének
leosztása: ♠ adu, 3♠ Dél). Hét ütés után Dél: ♠96 ♥3 ♦ÁD6, Észak: ♥D ♣B ♦K1097; kint
Keleten a ♠10 (felső adu) és a ♥K. A ♠9 hívása (kiütés) után Kelet ♠10-zel üt, és
lehívja a ♥K-t: 8 ütés. Előbb a ♣B-re a ♥3 megy: 9 ütés (DD is 9)."""
from kibic.domain import Lap, Leosztas
from kibic.domain.kartya import Kez
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor import tervkonyvelo as tk
from kibic.motor.tervsema import Allas, technikak_betoltese
from kibic.solver.dds import lap_elemzes

from test_vesztocseres_kimagasitas import PELDA

LEPES = ("W CA N C3 E C2 S C5 W CK N C6 E C4 S S4 S SA W S5 N S3 E S2 S SQ W S8 N H5 E S7 "
         "S SJ W HT N H4 E SK E CT S H2 W CQ N C8 W H6 N H9 E HJ S HA").split()


def _vegig(monkeypatch, kapcsolo: bool, veszto: bool = False, leallas: bool = True) -> list:
    monkeypatch.setitem(tk.SZABALY, "DOBAS_A_KIUTES_ELOTT", kapcsolo)
    monkeypatch.setitem(tk.SZABALY, "VESZTO_A_KIUTES_ELOTT", veszto)
    monkeypatch.setitem(tk.SZABALY, "ADU_LEALLAS", leallas)
    lep = list(zip(LEPES[0::2], LEPES[1::2]))
    lement = {Lap.parse(l) for _, l in lep}
    mieink = PELDA["N"] | PELDA["S"]
    kint = {Lap.parse(s + r) for s in "SHDC" for r in "23456789TJQKA"} - mieink - lement
    al = Allas(felvevo="S", adu="S", kezek={u: set(PELDA[u]) - lement for u in "NS"}, kint=kint,
               cel=9, hatra=6, soron="S", utes=[])
    tervek = [t for t in tk.tervjeloltek(al, technikak_betoltese(), max_db=60, igeny=1, ures=(11, 11),
                                         max_szim=400)
              if any(p.sema.azon == "VESZTOCSERE" for p in t.lepesek)
              and t.nev.startswith("kiaduzás")]
    assert tervek
    lo = Leosztas({u: Kez(frozenset(PELDA[u])) for u in "NESW"})
    k = Kontraktus(3, "S", "", "S")
    ki = []
    for t in tervek[:2]:
        jk: list = []
        tk.lejatszik(t, lo, "S", "S", [(u, Lap.parse(l)) for u, l in lep],
                     lambda jj: tj._vedo_lap(lap_elemzes(lo, [str(l) for _, l in jj.lapok], k)), [],
                     cel=9, jatek_ki=jk)
        j = jk[0]
        utes = sum(1 for i in range(0, 52, 4) if j.nyertes(j.lapok[i:i + 4])[0] in "NS")
        ki.append((j.lapok[28][1], utes))
    return ki


def test_a_dobas_a_kiutes_elott_jon(monkeypatch):
    for lap, utes in _vegig(monkeypatch, True):
        assert lap.szin != "S" and utes == 9


def test_vesztok_a_kiutes_elott(monkeypatch):
    """VESZTO_A_KIUTES_ELOTT (a szerkesztő, 2026-12-04): kint csak magas adu (♠10), de
    vele és a ♥ vesztővel két vesztő, a keretben egy: az aduzás vár, előbb a ♥3 megy el."""
    for lap, utes in _vegig(monkeypatch, False, veszto=True, leallas=False):
        assert lap.szin != "S" and utes == 9


def test_kapcsolo_nelkul_a_regi_sorrend(monkeypatch):
    for lap, utes in _vegig(monkeypatch, False, leallas=False):
        assert lap == Lap.parse("S9") and utes == 8


def test_adu_leallas_egyedul(monkeypatch):
    """ADU_LEALLAS (pontosítva 2026-12-04): kint csak magas adu (♠10), és nincs olyan
    kezünk, amelyet a védő rosszkor lopva elvághatna (nincs sok magas lap egy hosszú
    színben kevés külső átmenettel): nem aduzunk tovább — a másik két szabály nélkül is.
    (Az ADU_LEALLAS_FELTETEL előtti változat.)"""
    monkeypatch.setitem(tk.SZABALY, "ADU_LEALLAS_FELTETEL", False)
    for lap, utes in _vegig(monkeypatch, False, veszto=False, leallas=True):
        assert lap.szin != "S" and utes == 9


def test_adu_leallas_feltetel_itt_nem_all_meg(monkeypatch):
    """ADU_LEALLAS_FELTETEL (a szerkesztő, 2026-12-11): itt nem minden ütésünk magas (a
    meglévő 4 és a mellékszínek felső lapjai nem adják ki a 9-et), és a terv nem lopásra
    tartja az adukat — az ADU_LEALLAS nem állít meg. A ♥3-at a kiütés előtt a
    VESZTO_A_KIUTES_ELOTT és a DOBAS_A_KIUTES_ELOTT viszi el (a fenti tesztek)."""
    for lap, utes in _vegig(monkeypatch, False, veszto=False, leallas=True):
        assert lap == Lap.parse("S9") and utes == 8
