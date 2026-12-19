"""BEDOBAS_SZAKASZOK, BEDOBAS_FEDES, LOPO_KIURITES (a szerkesztő, 2026-12-19, 4D01 #26 —
színcserélt leosztás).

    Észak ♠532 ♥T982 ♦JT9 ♣T94
    Nyugat ♠KJT7 ♥54 ♦763 ♣Á653      Kelet ♠ÁD986 ♥KB3 ♦ÁD2 ♣K2
    Dél ♠4 ♥ÁD76 ♦K854 ♣DB87 — 4♠ Keletről, Dél ♣D-vel indul.

Az asztal üti a ♣Á-val (Kelet ♣2-je kiürül), ♣K, aztán két treff lopás Keletnél (aduval
az asztalra) — elimináció; kiaduzás az asztalon befejezve; kőr az asztalról a ♥KB3 felé,
Észak lapját fedjük: Dél üt, és kényszerhívásban van (kőr a K/B-be, káró az ÁD-be, treff
dob-lop)."""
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


K = {"N": "532.T982.JT9.T94", "E": "AQ986.KJ3.AQ2.K2",
     "S": "4.AQ76.K854.QJ87", "W": "KJT7.54.763.A653"}
LEAD = Lap.parse("CQ")


def _allas():
    return Allas(felvevo="E", adu="S", kezek={"E": _kez(K["E"]), "W": _kez(K["W"])},
                 kint=(_kez(K["N"]) | _kez(K["S"])) - {LEAD}, cel=10, hatra=13, soron="W",
                 kovetes={"W": "C", "E": "C"}, utes=[("S", LEAD)])


def test_a_bedobas_kiadasa_a_villa_fele_a_kiaduzas_utan():
    p = next(p for p in peldanyok(_allas(), technikak_betoltese())
             if p.sema.azon == "BEDOBAS" and p.szin == "H")
    assert p.szerepek["VF"] == "W"
    assert p.hozam == 2                      # az elimináció lopásai asztalfordítás is
    kiad = [k for k in p.korok if k.fajta == "kiad"]
    assert kiad and all(k.fedes and k.kiaduzas_utan and k.hivo == "W" for k in kiad)


def test_eliminacio_kiaduzas_kiadas_fedessel():
    w = Leosztas({u: Kez(frozenset(_kez(s))) for u, s in K.items()})
    k = Kontraktus(4, "S", "", "E")
    dd = lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k))
    nev = "♥ bedobás → kiaduzás"
    for t in tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=2, ures=(12, 12)):
        for v in szakasz_valtozatok(t):
            if v.nev == nev:
                naplo: list[str] = []
                jk: list = []
                n = lejatszik(v, w, "E", "S", [("S", LEAD)], dd, naplo, 10, jk)
                szoveg = " | ".join(naplo)
                assert str(jk[0].lapok[1][1]) == "CA", szoveg          # az asztal üt
                assert "kiadás a villa felé" in szoveg, szoveg
                assert n == 10, szoveg
                return
    raise AssertionError("nincs ilyen jelölt")
