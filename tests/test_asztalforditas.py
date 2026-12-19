"""ASZTALFORDITAS: a hosszú adus kéz saját nyerői is kiürítik a színt (a szerkesztő,
2026-12-19, 4D01 #26 — színcserélt leosztás).

    Észak ♠532 ♥T982 ♦JT9 ♣T94
    Nyugat ♠KJT7 ♥54 ♦763 ♣Á653      Kelet ♠ÁD986 ♥KB3 ♦ÁD2 ♣K2
    Dél ♠4 ♥ÁD76 ♦K854 ♣DB87 — 4♠ Keletről, Dél ♣D-vel indul.

Kelet ♣K2-je a ♣K-ra és a ♣Á-ra fogy el; Nyugat két kis treffjét Kelet lopja."""
from kibic.domain import Lap
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, lapok in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + r) for r in lapok}
    return ki


K = {"N": "532.T982.JT9.T94", "E": "AQ986.KJ3.AQ2.K2",
     "S": "4.AQ76.K854.QJ87", "W": "KJT7.54.763.A653"}
LEAD = Lap.parse("CQ")


def test_a_lopo_kez_sajat_nyeroje_is_kiurit():
    a = Allas(felvevo="E", adu="S", kezek={"E": _kez(K["E"]), "W": _kez(K["W"])},
              kint=(_kez(K["N"]) | _kez(K["S"])) - {LEAD}, cel=10, hatra=13, soron="W")
    P = [p for p in peldanyok(a, technikak_betoltese())
         if p.sema.azon == "ASZTALFORDITAS" and p.szin == "C"]
    assert P, "nincs ♣ asztalfordítás"
    p = P[0]
    assert p.hozam == 2
    assert [k.fajta for k in p.korok] == ["lehiv", "lehiv", "lop", "lop"]
