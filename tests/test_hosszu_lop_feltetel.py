"""HOSSZU_LOP pontosítva és a magas elé-lopás (a szerkesztő, 2026-12-09, a 96. tábla).
Második kézben a hosszú adus kéz csak akkor dob lopás helyett, ha a lopás rövidít (utána
A − K < F), van még keretünk, és van valódi vesztőnk (azt dobja). Különben lop — ha a
mögöttünk ülő védő felüllophat, a lehető legnagyobb aduval, amely még nem ad adu ütést."""
from types import SimpleNamespace

from kibic.domain import Lap
from kibic.motor import tervjatszo as tj
from kibic.motor import tervkonyvelo as tk
from kibic.motor.tervkonyvelo import KTerv, Vegrehajto

CSERE = {"S": "H", "H": "S", "D": "C", "C": "D"}


def _kez(s, csere=False):
    return {Lap.parse((CSERE[x[0]] if csere else x[0]) + x[1:]) for x in s.split()}


def _vegrehajto(kezek, felvevo, adu, lapok, cel, ures_vilag=False):
    j = tj.Jatek({u: set(k) for u, k in kezek.items()}, felvevo, adu, [], tj.Terv(()))
    for u, l in lapok:
        j.tesz(u, l)
    v = Vegrehajto(KTerv([]), j, naplo=[])
    v.cel = cel
    if ures_vilag:     # a sorsolt világok: a valódi leosztás (a lapszámolás helyett)
        w = SimpleNamespace(kezek={u: SimpleNamespace(lapok=frozenset(k)) for u, k in kezek.items()})
        v.vilag_fv = lambda n: [w] * 12
    return v


# A 96. tábla színcserével (♠↔♥, ♦↔♣): 3♥ Kelettől; a védők 4 ütést vittek, Észak ♣10-et
# hív, Dél a ♣Á, ♣5 után üres treffből, és van két kis adója.
K96 = {"E": "SA SK SQ S8 S7 HT H7 H6 H3 DJ D2 CQ C2", "W": "SJ S4 S2 HK H8 H4 DQ D4 D3 CA CJ CT C6",
       "S": "S9 S3 HA HQ HJ H9 H2 D5 CK C8 C5 C4 DA", "N": "C3 C7 C9 D6 D7 D8 D9 DK DT H5 S5 S6 ST"}
P96 = [("S", "DA"), ("W", "D3"), ("N", "D6"), ("E", "D2"), ("S", "D5"), ("W", "D4"), ("N", "DK"), ("E", "DJ"),
       ("N", "H5"), ("E", "H6"), ("S", "HA"), ("W", "H8"), ("S", "HQ"), ("W", "H4"), ("N", "S5"), ("E", "H3"),
       ("N", "DT")]


def _v96():
    kezek = {u: _kez(s, True) for u, s in K96.items()}
    lapok = [(u, Lap.parse(CSERE[c[0]] + c[1:])) for u, c in P96]
    return _vegrehajto(kezek, "E", "H", lapok, 9, ures_vilag=True)


def test_96_magasan_lop():
    v = _v96()
    assert v.lap("E") == Lap.parse("HA")


def test_96_regi_szabaly_dob(monkeypatch):
    monkeypatch.setitem(tk.SZABALY, "HOSSZU_LOP_FELTETEL", False)
    assert _v96().lap("E").szin != "H"        # a régi szabály dob (vesztő a vesztőre)


# A dobás esete: 4♥ Kelettől, Kelet ♥ÁKD83 ♠K73 ♦Á52 ♣96, Nyugat ♥765 ♠Á82 ♦KD43 ♣853.
# Észak ♣Á, ♣K után ♣D-t hív: Kelet lopva 4 adura rövidülne az 5 kint lévő ellen, a keret
# még enged egy ütést, és a ♠3 valódi vesztő (Nyugatnál is három pikk) — ezt dobja.
KD = {"E": "HA HK HQ H8 H3 SK S7 S3 DA D5 D2 C9 C6", "W": "H7 H6 H5 SA S8 S2 DK DQ D4 D3 C8 C5 C3",
      "N": "CA CK CQ CJ SQ SJ ST DJ DT D9 HJ H9 H4", "S": "CT C7 C4 C2 S9 S6 S5 S4 D8 D7 D6 HT H2"}
PD = [("N", "CA"), ("E", "C6"), ("S", "C2"), ("W", "C3"), ("N", "CK"), ("E", "C9"), ("S", "C4"), ("W", "C5"),
      ("N", "CQ")]


def test_rovidulne_dob_valodi_vesztot():
    v = _vegrehajto({u: _kez(s) for u, s in KD.items()}, "E", "H",
                    [(u, Lap.parse(c)) for u, c in PD], 10)
    assert v.lap("E") == Lap.parse("S3")
