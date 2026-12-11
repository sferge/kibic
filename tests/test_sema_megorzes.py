"""SEMA_MEGORZES (a szerkesztő, 2026-12-11, a 110. tábla): dobásnál előbb az a lap megy,
amely egyik sémát sem adja fel; közülük a legkisebb színveszteségű.

Saját példa (a 110. tábla mintájára): Nyugat ♠D954 ♦B8 ♣K1097, a sémák: ♣ ejtés (♣Á, D, K,
10 — négy kör, a 4. treff is kell), ♦ kvázi nagy lap (♦B és a kísérője, ♦8), ♠ színkezelés
(elemzős: a ♠4 eldobása átlagosan 0,26 ütést veszít)."""
from types import SimpleNamespace

import pytest

from kibic.domain import Lap
from kibic.motor import tervkonyvelo as tk

L = Lap.parse
NYUGAT = [L(x) for x in "SQ S9 S5 S4 DJ D8 CK CT C9 C7".split()]
SEMAK = [
    {"szin": "C", "elemzo": False, "esely": 0.75, "lapok": frozenset({L("CK"), L("CT")}), "korok": 4},
    {"szin": "D", "elemzo": False, "esely": 0.64, "lapok": frozenset({L("DJ"), L("D8")}), "korok": 1},
    {"szin": "S", "elemzo": True, "esely": 0.75, "lapok": frozenset(), "korok": 0},
]
KOLTSEG = {"S4": 0.26, "S5": 0.26, "S9": 0.40, "SQ": 0.59, "D8": 0.26, "DJ": 0.26,
           "C7": 0.56, "C9": 0.56, "CT": 0.56, "CK": 1.37}


def _ar():
    v = SimpleNamespace(semak_vedes=SEMAK,
                        j=SimpleNamespace(szin=lambda u, sz: [l for l in NYUGAT if l.szin == sz]))
    return tk.Vegrehajto._sema_ar(v, "W", lambda l: KOLTSEG[str(l)])


def test_a_kis_pikk_nem_ad_fel_semat():
    ar = _ar()
    assert ar(L("S4")) == (0.0, 0.26)                # a ♠ színkezelés csak gyengül
    assert ar(L("D8")) == (pytest.approx(0.64), 0.0)  # a kvázi nagy lap elvész
    assert ar(L("C7"))[0] == pytest.approx(0.75)     # a ♣ ejtés 4. lapja
    assert min(NYUGAT, key=lambda l: (ar(l), l.rang)) == L("S4")


def test_ha_minden_dobas_feladna_valamit_a_legkisebb_ar():
    semak = SEMAK + [{"szin": "S", "elemzo": False, "esely": 0.55,
                      "lapok": frozenset({L("SQ"), L("S4"), L("S5"), L("S9")}), "korok": 2}]
    v = SimpleNamespace(semak_vedes=semak,
                        j=SimpleNamespace(szin=lambda u, sz: [l for l in NYUGAT if l.szin == sz]))
    ar = tk.Vegrehajto._sema_ar(v, "W", lambda l: KOLTSEG[str(l)])
    assert min(NYUGAT, key=lambda l: (ar(l), l.rang)) == L("S4")   # 0,55 < 0,64 < 0,75
