"""KIADASI_KERET (a szerkesztő, 2026-12-20, 4T01 #1 — színcserélt leosztás).

    Észak ♠DB1053 ♥B10 ♦ÁK92 ♣K9          (Észak 1♠-vel nyitott)
    Nyugat ♠87 ♥543 ♦765 ♣Á6542      Kelet ♠ÁK64 ♥ÁKD72 ♦4 ♣D73
    Dél ♠92 ♥986 ♦DB1083 ♣B108 — 4♥ Keletről, Dél ♠9-cel indul.

♠K, ♥Á, ♦4 (Észak üt), Észak ♦-et hív, Kelet lop. Még 2 ütés adható ki: 1 treff vesztő
és 1 elé-lopás (Nyugat aduja kisebb a kint lévőknél). A kiengedéses lopás (egy kis pikk
kiadása) a harmadik volna — nem fér a keretbe."""
from kibic.domain import Lap
from kibic.motor import tervkonyvelo as tk
from kibic.motor.tervsema import Allas, technikak_betoltese


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, lapok in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + r) for r in lapok}
    return ki


K = {"E": "AK64.AKQ72.4.Q73", "W": "87.543.765.A6542",
     "N": "QJT53.JT.AK92.K9", "S": "92.986.QJT83.JT8"}
L = [(u, Lap.parse(c)) for u, c in [("S", "S9"), ("W", "S7"), ("N", "S3"), ("E", "SK"),
                                     ("E", "HA"), ("S", "H6"), ("W", "H4"), ("N", "HJ"),
                                     ("E", "D4"), ("S", "D3"), ("W", "D5"), ("N", "D9"), ("N", "D2")]]


def _allas():
    jat = {l for _, l in L}
    return Allas(felvevo="E", adu="H", kezek={"E": _kez(K["E"]) - jat, "W": _kez(K["W"]) - jat},
                 kint=(_kez(K["N"]) | _kez(K["S"])) - jat, cel=8, hatra=10, soron="E",
                 kovetes={"E": "D"}, utes=[L[-1]])


def _nevek(be: bool) -> list[str]:
    regi = tk.SZABALY["KIADASI_KERET"]
    dict.__setitem__(tk.SZABALY, "KIADASI_KERET", be)
    try:
        return [t.nev for t in tk.tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=2,
                                                ures=(10, 10))]
    finally:
        dict.__setitem__(tk.SZABALY, "KIADASI_KERET", regi)


def test_a_kiengedeses_lopas_nem_fer_a_keretbe():
    assert any("kiengedéssel" in n for n in _nevek(False))
    be = _nevek(True)
    assert be and not any("kiengedéssel" in n for n in be)
    assert any(n.startswith("♠ lopás a rövid kézben →") for n in be)
