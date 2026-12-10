"""KVAZI_NAGY_LAP (a szerkesztő, 2026-12-10, a 101/102. tábla — itt színcserével: ♠↔♥,
♦↔♣; adu ♠). 3♠ Kelettől; Kelet ♠ÁDB964 ♥Á73 ♣5 ♦ÁD6, Nyugat (asztal) ♠3 ♥D954 ♣B863
♦K1097. Dél ♣Á, ♣K-ja után (Kelet a ♣K-ra ♥3-at dob) az asztal ♣B8-a a kint lévő ♣D
ellen kvázi nagy lap: 1. a ♣B és a ♣8 foglalt; 2. a ♣D-re a ♣8 megy, Kelet nem lop,
hanem vesztőt dob; kis treffre a ♣D feltételezett helye szerint a ♣B üt, vagy kicsi
megy; 3. a kimagasodott ♣B-re vesztő megy."""
from types import SimpleNamespace

from kibic.domain import Lap
from kibic.motor import tervjatszo as tj
from kibic.motor import tervkonyvelo as tk
from kibic.motor.tervkonyvelo import KTerv, Vegrehajto
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese

CS = {"S": "H", "H": "S", "D": "C", "C": "D"}


def L(c):
    return Lap.parse(CS[c[0]] + c[1:])


E = "SA S7 S3 HA HQ HJ H9 H6 H4 D5 CA CQ C6"
W = "SQ S9 S5 S4 H3 DJ D8 D6 D3 CK CT C9 C7"
D_S = "ST S8 S6 H8 H5 DA DK DQ D7 CJ C8 C5 C2"        # a ♦D (színcserével ♣D) Délnél
D_N = "SK SJ S2 HK HT H7 H2 DT D9 D4 D2 C4 C3"
M_S = "ST S8 S6 H8 H5 DA DK DT D7 CJ C8 C5 C2"        # a ♦D Északnál
M_N = "SK SJ S2 HK HT H7 H2 DQ D9 D4 D2 C4 C3"
ELEJE = [("S", "DA"), ("W", "D3"), ("N", "D2"), ("E", "D5"),
         ("S", "DK"), ("W", "D6"), ("N", "D4"), ("E", "S3")]


def _v(s_kez, n_kez, tovabb):
    kezek = {"E": {L(c) for c in E.split()}, "W": {L(c) for c in W.split()},
             "S": {L(c) for c in s_kez.split()}, "N": {L(c) for c in n_kez.split()}}
    j = tj.Jatek({u: set(k) for u, k in kezek.items()}, "E", "S", [], tj.Terv(()))
    for u, c in ELEJE:
        j.tesz(u, L(c))
    lent = {l for _, l in j.lapok}
    a = Allas(felvevo="E", adu="S", kezek={u: kezek[u] - lent for u in "EW"},
              kint=(kezek["N"] | kezek["S"]) - lent, cel=9, hatra=11, soron="S")
    p = [x for x in peldanyok(a, technikak_betoltese()) if x.sema.azon == "KVAZI_NAGY_LAP"]
    assert len(p) == 1 and p[0].szin == "C"
    v = Vegrehajto(KTerv(p), j, naplo=[])
    v.cel = 9
    w = SimpleNamespace(kezek={u: SimpleNamespace(lapok=frozenset(k)) for u, k in kezek.items()})
    v.vilag_fv = lambda n: [w] * 12
    for u, c in tovabb:
        j.tesz(u, L(c))
    return v, j


def test_a_lapok_foglaltak():
    v, _ = _v(D_S, D_N, [])
    assert {L("DJ"), L("D8")} <= v._foglalt()


def test_a_nagy_lapra_a_kisero_megy_es_kelet_dob():
    v, j = _v(D_S, D_N, [("S", "DQ")])
    assert v.lap("W") == L("D8")
    j.tesz("W", L("D8"))
    j.tesz("N", L("D9"))
    l = v.lap("E")
    assert l.szin != "S" and l.szin != "C"            # nem lop: vesztőt dob
    j.tesz("E", l)
    assert v._nyero(L("DJ"))                          # a ♣B (színcserével) kimagaslott


def test_kis_lapra_a_d_a_hivonal_kvazi_nagy_ut():
    v, _ = _v(D_S, D_N, [("S", "D7")])
    assert v.lap("W") == L("DJ")


def test_kis_lapra_a_d_a_masik_vedonel_kicsi():
    v, j = _v(M_S, M_N, [("S", "D7")])
    assert v.lap("W") == L("D8")
    j.tesz("W", L("D8"))
    j.tesz("N", L("DQ"))
    l = v.lap("E")
    assert l.szin != "S"                              # vesztőre vesztő, a ♣B kimagaslik


def test_kikapcsolva(monkeypatch):
    v, _ = _v(D_S, D_N, [("S", "D7")])
    assert "kvázi nagy lap" in v._kovetes_ok("W")[1]
    monkeypatch.setitem(tk.SZABALY, "KVAZI_NAGY_LAP", False)
    v, _ = _v(D_S, D_N, [("S", "D7")])
    assert "kvázi nagy lap" not in v._kovetes_ok("W")[1]
