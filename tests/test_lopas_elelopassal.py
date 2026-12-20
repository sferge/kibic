"""LOPAS_ROVID_ELELOPASSAL (a szerkesztő, 2026-12-15, 4T01 #1): lopás a rövid adus kézben
elé-lopással — egy adukör, kontroll a védők átmeneti színében, a hosszú kéz vesztőjét a
védő elé-lopja (a rövid kéz dob; ha a védő nem lop, a rövid kéz lop), a második adukör
után a rövid kéz lop; az elé-lopás után a védők hívására azonnal ütünk.

Saját példa: 4♥ Kelet, Dél a ♠5-tel indul. Kelet ♠AK73 ♥AKQ84 ♦5 ♣Q62, az asztal ♠94
♥652 ♦862 ♣A8743. A 4T01 #1 színcserével (♠↔♥, ♦↔♣) is."""
import pytest

from kibic.domain import Lap, Leosztas
from kibic.domain.kartya import Kez
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor.tervkonyvelo import lejatszik, szakasz_valtozatok, tervjeloltek
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese
from kibic.solver.dds import lap_elemzes


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, lapok in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + r) for r in lapok}
    return ki


SAJAT = ({"E": "AK73.AKQ84.5.Q62", "W": "94.652.862.A8743",
          "N": "QJT86.JT.AK74.KT", "S": "52.973.QJT93.J95"}, "S5")
CSERE = ({"E": "AK64.AKQ72.4.Q73", "W": "87.543.765.A6542",
          "N": "QJT53.JT.AK92.K9", "S": "92.986.QJT83.JT8"}, "S9")


def _allas(K, lead):
    L = Lap.parse(lead)
    return Allas(felvevo="E", adu="H", kezek={"E": _kez(K["E"]), "W": _kez(K["W"])},
                 kint=(_kez(K["N"]) | _kez(K["S"])) - {L}, cel=10, hatra=13, soron="W")


def test_a_sema_a_kontroll_szinnel():
    p = next(p for p in peldanyok(_allas(*SAJAT), technikak_betoltese())
             if p.sema.azon == "LOPAS_ROVID_ELELOPASSAL")
    assert (p.szin, p.szerepek["L"], p.szerepek["K"]) == ("S", "W", "D")
    # a szerkesztő (2026-12-20): előbb a kontroll (a kiadás az indulás után), aztán egy adukör
    assert [k.fajta for k in p.korok] == ["kiad", "kiad", "lehiv", "lehiv", "lehiv", "kiad", "lehiv", "lop"]
    assert p.korok[2].lap == Lap.parse("HA") and p.korok[6].lap == Lap.parse("HK")
    assert p.korok[0].amig == "nincs_kontroll" and p.korok[0].szin == "D"


@pytest.mark.parametrize("parti", [SAJAT, CSERE], ids=["sajat", "4T01_1_csere"])
def test_tiz_utes_a_dd_vedok_ellen(parti):
    K, lead = parti
    w = Leosztas({u: Kez(frozenset(_kez(s))) for u, s in K.items()})
    k = Kontraktus(4, "H", "", "E")
    nevek = set()
    jo = []
    for t in tervjeloltek(_allas(K, lead), technikak_betoltese(), max_db=400, igeny=2, ures=(12, 12)):
        for v in szakasz_valtozatok(t):
            if not v.nev.startswith("♠ lopás a rövid kézben (elé-lopással) → kiaduzás") or v.nev in nevek \
                    or v.nev.endswith("♣ ejtés"):
                # (a ♣ ejtés folytatás a ♣Q-val a ♣K ellen: a kontroll előrehozása óta 9)
                continue
            nevek.add(v.nev)
            naplo: list[str] = []
            n = lejatszik(v, w, "E", "H", [("S", Lap.parse(lead))],
                          lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k)), naplo, cel=10)
            jo.append(n >= 10)
            # a kontrollszerzés (♦ kiadása) a második adukör előtt
            szoveg = " | ".join(naplo)
            assert szoveg.index("kiengedés (D") < szoveg.index("lehiv HK"), szoveg
    assert nevek and all(jo), nevek


def test_a_kontrollszerzo_kiadas_szandekos():
    """4T01 #1 (a 2026-12-15-i mérés): a ♣4 (kontrollszerzés) előtti felülvizsgálat a
    félig lejátszott elé-lopást sima lopásra cserélte — a séma kiadása szándékos."""
    from types import SimpleNamespace
    from kibic.szolgaltatas import tervmuhely as tm
    p = next(p for p in peldanyok(_allas(*SAJAT), technikak_betoltese())
             if p.sema.azon == "LOPAS_ROVID_ELELOPASSAL")
    kiad = next(k for k in p.korok if k.fajta == "kiad")
    assert tm._szandekos_kiadas(SimpleNamespace(folyo=(SimpleNamespace(p=p), kiad, 4)))
