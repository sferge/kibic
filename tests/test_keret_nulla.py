"""KERET_NULLA (a szerkesztő, 2026-12-21, 4B01 #20 — színcserélt leosztás).

    Észak ♠K10853 ♥D76 ♦1097 ♣92
    Nyugat ♠D2 ♥Á95 ♦B6542 ♣1043      Kelet ♠B64 ♥K108432 ♦ÁK ♣Á6
    Dél ♠Á97 ♥B ♦D83 ♣KDB875 — 4♥ Keletről, Dél ♣K-val indul.

A keret betelt: 2 pikk + 1 treff vesztő = 3. A harmadik pikket Nyugat lopja (a két pikk
kiengedése a két felmért vesztő), az adu 0 vesztéssel: ♥Á — Dél a ♥B-t teszi —, aztán
impassz (a ♥10). 10 ütés."""
from kibic.domain import Lap, Leosztas
from kibic.domain.kartya import Kez
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor.tervkonyvelo import _keret_betelt, lejatszik, szakasz_valtozatok, tervjeloltek
from kibic.motor.tervsema import Allas, technikak_betoltese
from kibic.solver.dds import lap_elemzes


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, lapok in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + r) for r in lapok}
    return ki


K = {"N": "KT853.Q76.T97.92", "E": "J64.KT8432.AK.A6",
     "S": "A97.J.Q83.KQJ875", "W": "Q2.A95.J6542.T43"}
L = [(u, Lap.parse(c)) for u, c in [("S", "CK"), ("W", "C3"), ("N", "C2"), ("E", "CA")]]


def _allas():
    jat = {l for _, l in L}
    return Allas(felvevo="E", adu="H", kezek={"E": _kez(K["E"]) - jat, "W": _kez(K["W"]) - jat},
                 kint=(_kez(K["N"]) | _kez(K["S"])) - jat, cel=9, hatra=12, soron="E")


def test_a_keret_betelt():
    assert _keret_betelt(_allas(), (12, 12))


def test_lopas_utan_adu_nulla_vesztessel():
    w = Leosztas({u: Kez(frozenset(_kez(s))) for u, s in K.items()})
    k = Kontraktus(4, "H", "", "E")
    dd = lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k))
    nev = "♠ lopás a rövid kézben (kiadás után) → ♥ színkezelés (6 ütés, ≤0 vesztés) → kiaduzás → ♦ ejtés"
    for t in tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=2, ures=(12, 12)):
        for v in szakasz_valtozatok(t):
            if v.nev == nev:
                naplo: list[str] = []
                jk: list = []
                n = lejatszik(v, w, "E", "H", list(L), dd, naplo, 10, jk)
                szoveg = " | ".join(naplo)
                assert "a színkezelés szerint: HT" in szoveg, szoveg      # az impassz
                assert n == 10, szoveg
                return
    raise AssertionError("nincs ilyen jelölt")
