"""LOPASOS_KIMAGASITAS_HOSSZ és ADU_ATMENET (a szerkesztő, 2026-12-14, 4U01 #2, 6♦ —
itt színcserével: ♠↔♥, ♦↔♣, 6♣ Kelet, a ♠K indulás után).

W ♠A3 ♥AK7643 ♦KQ ♣KJ3 / E ♠975 ♥2 ♦42 ♣AQT7652. A szerkesztő terve: ♠A, ♥A (a ♥2
lemegy), a kis kőrök lopása a megfigyelés szerint (3-3: egy és egy biztonsági, 4-2: kettő,
5-1: három), az asztalra a treffátmenetekkel (♣J–♣5, ♣K–♣6, ♣3–♣2), a lopás a párokon
kívüli aduval; a ♥K és a kimagasított kőrökre a vesztők."""
from kibic.domain import Lap
from kibic.motor import tervjatszo as tj
from kibic.motor.tervkonyvelo import lejatszik, szakasz_valtozatok, tervjeloltek
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, lapok in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + r) for r in lapok}
    return ki


K = {"N": _kez("JT86.Q9.AJT8753."), "E": _kez("975.2.42.AQT7652"),
     "S": _kez("KQ42.JT85.96.984"), "W": _kez("A3.AK7643.KQ.KJ3")}
LEAD = Lap.parse("SK")


def _allas() -> Allas:
    return Allas(felvevo="E", adu="C", kezek={"E": set(K["E"]), "W": set(K["W"])},
                 kint=(K["N"] | K["S"]) - {LEAD}, cel=12, hatra=13, soron="W")


def test_a_sema_a_rovid_kez_kiuritesevel():
    P = [p for p in peldanyok(_allas(), technikak_betoltese())
         if p.sema.azon == "LOPASOS_KIMAGASITAS_HOSSZ" and p.szin == "H"]
    assert sorted(p.szerepek["N"] for p in P) == [1, 2, 3]          # N=4: nem marad lopás
    p = next(p for p in P if p.szerepek["N"] == 1)
    sz = p.szerepek
    assert (sz["RH"], sz["MAG"], sz["KIS"], sz["A"], sz["LMIN"]) == (1, 2, 4, 3, 1)
    assert (sz["ATM_IGENY"], sz["ATM_VAN"]) == (2, 3)                 # ♠A, ♣K, ♣J
    assert [k.fajta for k in p.korok] == ["lehiv", "lop", "lop", "lop", "lehiv", "lehiv", "lehiv"]
    assert all(k.amig == "kint_tobb" for k in p.korok if k.fajta == "lop")
    assert p.korok[0].lap == Lap.parse("HA") and p.hozam == 1


def test_a_lopasok_a_parokon_kivuli_aduval_es_aduatmenettel():
    """4-2 (Dél ♥JT85): ♥A, lopás a ♣10-zel (a legkisebb elég nagy), ♣5 a ♣J-hez, lopás a
    ♣Q-val; a magas adu a kézből nem viszi el az asztal treffjeit."""
    from kibic.domain import Leosztas
    from kibic.domain.kartya import Kez
    from kibic.domain.pontozas import Kontraktus
    from kibic.solver.dds import lap_elemzes
    nev = "♥ lopásos kimagasítás (hosszú lap, N=2) → kiaduzás"
    T = next(v for igeny in (2, 3)
             for t in tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=igeny, ures=(12, 12))
             for v in szakasz_valtozatok(t) if v.nev == nev)
    w = Leosztas({u: Kez(frozenset(K[u])) for u in "NESW"})
    k = Kontraktus(6, "C", "", "E")
    naplo: list[str] = []
    n = lejatszik(T, w, "E", "C", [("S", LEAD)],
                  lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k)), naplo, cel=12)
    assert n >= 12, "\n".join(naplo)
    lopasok = [s.split("lopás: ")[1] for s in naplo if "lopás: C" in s]
    assert lopasok[:2] == ["CT", "CQ"], "\n".join(naplo)
    assert any("aduátmenet" in s for s in naplo)
