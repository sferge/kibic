"""ERTEK_ALAPU_CEL (a szerkesztő, 2026-12-07, a 65. tábla): a terv célját a várható érték
választja, a versenyforma (game.scoring) szerint.

Saját példa: 4♥, nem beliállás (teljesítés 420, szűr 450, egy bukás −50).
- A terv: minden világban pontosan 10 ütés.
- B terv: 60% szűr, 37% pontos teljesítés, 3% bukás.
IMP-ben a szűr +1 IMP, a bukás −10 IMP: B várható értéke +0,30 IMP — jobb. MP-ben a
mérce az ütésszám: B +0,57 ütés — jobb. A kockázati szorzó (KIBIC_ERTEK_KOCKAZAT_IMP)
nagyobbra állítva B rosszabb lesz."""
from types import SimpleNamespace

from kibic.domain.pontozas import Kontraktus
from kibic.szolgaltatas import tervmuhely as tm

K = Kontraktus.parse("4H", "E")


def _rek(utesek: list[int]):
    e = SimpleNamespace(vilag_utes={i: n for i, n in enumerate(utesek)}, esely=1.0)
    return SimpleNamespace(eredmenyek=[e], kontraktus=K)


A = _rek([10] * 100)
B = _rek([11] * 60 + [10] * 37 + [9] * 3)


def test_vilag_ertek_imp_es_mp():
    assert tm._vilag_ertek(K, 10, "NONE", "IMP") == 0
    assert tm._vilag_ertek(K, 11, "NONE", "IMP") == 1
    assert tm._vilag_ertek(K, 9, "NONE", "IMP") == -10
    assert tm._vilag_ertek(K, 9, "ALL", "IMP") == -12        # beliben 620 → −100
    assert tm._vilag_ertek(K, 11, "NONE", "MP") == 1
    assert tm._vilag_ertek(K, 9, "NONE", "MP") == -1


def test_imp_ben_a_kockazatos_szur_jobb():
    kul, kockazatos, n = tm._ertek_osszevetes(A, B, "NONE", "IMP")
    assert n == 100 and kockazatos
    assert abs(kul - 30) < 1e-9                               # 100 világon +0,30 IMP átlag
    assert tm._szur_jobb((kul, kockazatos, n))


def test_mp_ben_is_jobb():
    kul, _, _ = tm._ertek_osszevetes(A, B, "NONE", "MP")
    assert abs(kul - 57) < 1e-9


def test_kockazati_szorzo(monkeypatch):
    monkeypatch.setattr(tm, "ERTEK_KOCKAZAT_IMP", 3.0)        # 3 × −10 IMP a bukás
    kul, _, _ = tm._ertek_osszevetes(A, B, "NONE", "IMP")
    assert kul < 0 and not tm._szur_jobb(tm._ertek_osszevetes(A, B, "NONE", "IMP"))


def test_kockazat_nelkul_eleg_a_kis_elony_kockazattal_nem():
    C = _rek([11] * 1 + [10] * 99)                            # egy világban szűr, kockázat nélkül
    assert tm._szur_jobb(tm._ertek_osszevetes(A, C, "NONE", "IMP"))
    D = _rek([11] * 12 + [9] * 1 + [10] * 87)                 # +12 − 10 = +2 IMP, kockázattal
    assert tm._szur_jobb(tm._ertek_osszevetes(A, D, "NONE", "IMP"))
    E = _rek([11] * 11 + [9] * 1 + [10] * 88)                 # +1 IMP kockázattal: kevés
    assert not tm._szur_jobb(tm._ertek_osszevetes(A, E, "NONE", "IMP"))
