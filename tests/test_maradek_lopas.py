"""MARADEK_LOPAS és ELEMZO_HIVO (a szerkesztő, 2026-12-17, 4A01 #19 — színcserélt leosztás).

A színkezelés a rövid kéz hosszáig szól: ♦ÁD95 / ♦642 — az első három kör egy kiadóval
(az asztalról hívva, fedéssel), a negyedik kárót az asztal lopja (3-3-nál magas). Az
aduindulást az asztalon ütjük, mert a káró az asztalról indul.

    Észak ♥T53 ♠K32 ♣KJ32 ♦642
    Nyugat ♥D764 ♠DJT ♣T876 ♦K3      Kelet ♥ÁKJ8 ♠54 ♣D94 ♦JT87
    Dél ♥92 ♠Á9876 ♣Á5 ♦ÁD95 — 3♠ Délről, Nyugat ♠D-vel indul."""
from kibic.domain import Lap, Leosztas
from kibic.domain.kartya import Kez
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor.tervkonyvelo import lejatszik, szakasz_valtozatok, szinkezeles_peldanyok, tervjeloltek
from kibic.motor.tervsema import Allas, technikak_betoltese
from kibic.solver.dds import lap_elemzes


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, lapok in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + r) for r in lapok}
    return ki


K = {"N": "K32.T53.642.KJ32", "E": "54.AKJ8.JT87.Q94",
     "S": "A9876.92.AQ95.A5", "W": "QJT.Q764.K3.T876"}
LEAD = Lap.parse("SQ")


def _allas():
    return Allas(felvevo="S", adu="S", kezek={"S": _kez(K["S"]), "N": _kez(K["N"])},
                 kint=(_kez(K["E"]) | _kez(K["W"])) - {LEAD}, cel=9, hatra=13, soron="N")


def _nev(p):
    return p.rovid


def test_a_maradek_lopasa_egyseg():
    T = technikak_betoltese()
    P = [p for p in szinkezeles_peldanyok(_allas(), T, 2, (12, 12)) if p.szerepek.get("maradek")]
    p = next(p for p in P if p.szin == "D")
    assert _nev(p) == "♦ színkezelés (2 ütés 3 körben, ≤1 vesztés) + a maradék lopása"
    assert [k.fajta for k in p.korok] == ["elemzo", "lop"]
    assert p.korok[1].lopo == "N" and p.korok[1].hivo == "S" and p.korok[1].amig == "kint_tobb"
    assert p.hozam == 2


def test_az_aduindulast_az_asztalon_utjuk_es_a_negyedik_karot_lopjuk():
    w = Leosztas({u: Kez(frozenset(_kez(s))) for u, s in K.items()})
    k = Kontraktus(3, "S", "", "S")
    dd = lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k))
    nev = "♦ színkezelés (2 ütés 3 körben, ≤1 vesztés) + a maradék lopása → kiaduzás"
    for t in tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=2, ures=(12, 12)):
        for v in szakasz_valtozatok(t):
            if v.nev == nev:
                naplo: list[str] = []
                jk: list = []
                n = lejatszik(v, w, "S", "S", [("W", LEAD)], dd, naplo, 9, jk)
                szoveg = " | ".join(naplo)
                assert str(jk[0].lapok[1][1]) == "SK", szoveg
                # a második ütés: káró az asztalról
                assert jk[0].lapok[4][0] == "N" and str(jk[0].lapok[4][1])[0] == "D", szoveg
                # a harmadik káró előtt adukör (Nyugat ♦K3 mellett ne lophasson kis aduval),
                # a negyedik kárót az asztal lopja
                assert "adukör a harmadik kör előtt" in szoveg, szoveg
                assert ("N", Lap.parse("S3")) in jk[0].lapok[20:24], szoveg
                assert n == 9, szoveg
                return
    raise AssertionError("nincs ilyen jelölt")
