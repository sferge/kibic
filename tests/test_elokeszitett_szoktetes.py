"""SZOKTETES_ELOKESZITVE (a szerkesztő, 2026-12-16, 4E01 #3): a szöktetés előtt elimináció
lopással (adukiadás nélkül), a felső aduk az utolsó lopás előtt, egy adu kontrollnak.

4E01 #3 színcserével (♠↔♥, ♦↔♣): 4♥ Déltől, Nyugat a ♠K-val indul. Az asztalon ♣K43, a
kézben ♣9865, kint az ♣Á (Keletnél)."""
from kibic.domain import Lap, Leosztas
from kibic.domain.kartya import Kez
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor import tervbedobas as bd
from kibic.motor.tervkonyvelo import lejatszik, szakasz_valtozatok, tervjeloltek
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese
from kibic.solver.dds import lap_elemzes


def _kez(s):
    ki = set()
    for sz, r in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + c) for c in r}
    return ki


K = {"N": "AT93.K3.AKQ4.K43", "E": "J8654.JT2.65.AJ2", "S": "2.A98765.T3.9865", "W": "KQ7.Q4.J9872.QT7"}
LEAD = Lap.parse("SK")


def _allas():
    return Allas(felvevo="S", adu="H", kezek={"S": _kez(K["S"]), "N": _kez(K["N"])},
                 kint=(_kez(K["E"]) | _kez(K["W"])) - {LEAD}, cel=10, hatra=13, soron="N")


def test_a_lopaskeret_harom_kor_lopas():
    """6 adu − 2 (a ♥Á, ♥K köre) − 1 kontroll = 3 lopás: mind a pikké; a káró átmenet és
    lehívás (nem lopjuk)."""
    el = bd.elok_elim(_allas(), "C")
    assert [(s, R, M, n) for s, R, M, _, n in el] == [("S", "S", "N", 3), ("D", "S", "N", 0)]
    p = next(p for p in peldanyok(_allas(), technikak_betoltese()) if p.sema.azon == "SZOKTETES_ELOKESZITVE")
    assert [k.fajta for k in p.korok][:5] == ["lop", "lop", "lehiv", "lehiv", "lop"]
    assert not any(k.fajta == "kiad" for k in p.korok)


def test_a_valodi_leosztason_tiz_utes():
    w = Leosztas({u: Kez(frozenset(_kez(s))) for u, s in K.items()})
    k = Kontraktus(4, "H", "", "S")
    dd = lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k))
    for t in tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=2, ures=(12, 12)):
        for v in szakasz_valtozatok(t):
            if v.nev == "♣ szöktetés (előkészítve: elimináció) → kiaduzás":
                nap: list = []
                assert lejatszik(v, w, "S", "H", [("W", LEAD)], dd, nap, 10) == 10, " | ".join(nap)
                return
    raise AssertionError("nincs ilyen jelölt")
