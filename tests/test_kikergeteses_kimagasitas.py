"""Kikergetéses kimagasítás vesztőcserével — a VESZTOCSERES_KIMAGASITAS általánosítása
(a szerkesztő, 2026-12-15, 4E01 #12).

A két kéz lapjai együtt, csökkenő sorrendben: k a legkisebb szám (legfeljebb 3), amelyre
c(k+1) fölött pontosan k kint lévő lap van. A dobó kéz saját lapjai is lehetnek
kikergetők (ezek mennek először); a partner kis lapjai a kikergető és a magas körök után
hosszú lapok (N = 0..)."""
from kibic.domain import Lap
from kibic.motor.tervsema import Allas, fogalmak, peldanyok, technikak_betoltese


def _kez(s):
    ki = set()
    for sz, r in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + c) for c in r}
    return ki


def _allas(kezek, felvevo, adu, lepes=()):
    lement = {Lap.parse(l) for _, l in lepes}
    asztal = {"N": "S", "S": "N", "E": "W", "W": "E"}[felvevo]
    mieink = kezek[felvevo] | kezek[asztal]
    kint = {Lap.parse(s + r) for s in "SHDC" for r in "23456789TJQKA"} - mieink - lement
    return Allas(felvevo=felvevo, adu=adu, kezek={u: set(kezek[u]) - lement for u in (felvevo, asztal)},
                 kint=kint, cel=10, hatra=13 - len(lepes) // 4, soron=felvevo, utes=[])


def _vk(allas, sz):
    return [p for p in peldanyok(allas, technikak_betoltese())
            if p.sema.azon == "VESZTOCSERES_KIMAGASITAS" and p.szin == sz]


def _l(xs):
    return [str(l) for l in xs]


# 4E01 #12 színcserével (♠↔♥, ♦↔♣): 4♥ Kelettől, Dél ♥6-tal indul, az első ütés aduval
# (♥Q). Kelet ♠K szingli, Nyugat ♠10 9 8 3 2; kint ♠Á D B 7 6 5 4.
CSERE = {"N": _kez("654.JT.Q983.JT98"), "E": _kez("K.AKQ2.J654.7654"),
         "S": _kez("AQJ7.965.KT72.Q3"), "W": _kez("T9832.8743.A.AK2")}
CSERE_LEPES = [("S", "H6"), ("W", "H7"), ("N", "HJ"), ("E", "HQ")]


def test_a_dobo_kez_szinglije_is_kikergeto():
    """k = 3: a ♠K-t az Á, a 10-et a B, a 9-et a D üti; a ♠8 magas, a ♠3 hosszú (4-3)."""
    a = _allas(CSERE, "E", "H", CSERE_LEPES)
    f = fogalmak(a)
    assert f["vk_kez"]("S") == "E" and f["vk_szam"]("S") == 3
    assert _l(f["vk_kikergeto"]("S")) == ["SK", "ST", "S9"]
    assert _l(f["vk_magas"]("S")) == ["S8"]
    assert _l(f["vk_hosszu"]("S")) == ["S3"]
    p = {x.szerepek["N"]: x for x in _vk(a, "S")}
    assert set(p) == {0, 1}
    # az első kőrt (itt pikket) kézből: a ♠K előbb, utána a 10, a 9; a magas és a hosszú
    # lapok a kiaduzás után (begyujtes)
    assert _l(k.lap for k in p[1].korok) == ["SK", "ST", "S9", "S8", "S3"]
    assert [k.begyujtes for k in p[1].korok] == [False, False, False, True, True]
    assert p[0].hozam == 1 and p[1].hozam == 2
    # két kikergetőt hív Nyugat, és még egy átmenet a magas lapokhoz: ♣Á, ♦Á, ♦K
    assert p[1].szerepek["ATM_IGENY"] == 3 and p[1].szerepek["ATM_VAN"] >= 3


def test_atmenet_nelkul_nincs_kikergeto_a_dobo_kezbol():
    """Ha Nyugatnak csak két átmenete van (a ♦K helyett kis káró), a három kikergető körhöz
    és a magas lapokhoz nem elég: a séma nem alkalmazható."""
    kezek = dict(CSERE, W=_kez("T9832.8743.A.A32"), S=_kez("AQJ7.965.KT72.KQ"),
                 E=_kez("K.AKQ2.J654.J654"), N=_kez("654.JT.Q983.T987"))
    assert not _vk(_allas(kezek, "E", "H", CSERE_LEPES), "S")


# Saját példa: 4♠ Déltől. Dél ♦D szingli, Észak ♦B 10 9 4 3 2; kint ♦Á K 8 7 6 5. Átmenet
# Északra: ♥Á, ♣Á. Dél vesztői: a harmadik kőr és a kis treffek.
SAJAT = {"S": _kez("AKQJ5.K43.Q.8432"), "N": _kez("T43.A2.JT9432.A6"),
         "W": _kez("98.QJT9.AK8.KQJT"), "E": _kez("762.8765.765.975")}


def test_sajat_pelda_ket_kikergeto_ket_magas_ket_hosszu():
    """k = 2: a ♦D és a ♦B kikergeti az Á-t és a K-t; a ♦10, 9 magas, a ♦4, 3 hosszú."""
    a = _allas(SAJAT, "S", "S")
    f = fogalmak(a)
    assert f["vk_kez"]("D") == "S" and f["vk_szam"]("D") == 2
    assert _l(f["vk_kikergeto"]("D")) == ["DQ", "DJ"]
    assert _l(f["vk_magas"]("D")) == ["DT", "D9"]
    # Észak a ♦D alá a ♦2-t teszi: a ♦4, 3 marad hosszúnak
    assert _l(f["vk_hosszu"]("D")) == ["D4", "D3"]
    p = {x.szerepek["N"]: x for x in _vk(a, "D")}
    assert set(p) == {0, 1, 2} and p[2].hozam == 4
    assert _l(k.lap for k in p[2].korok)[:2] == ["DQ", "DJ"]


def test_nyero_felso_lappal_nem_kikergetes():
    """Ha a legfelső lapunk nyerő (♦Á a kezünkben), az nem kikergetés: nincs példány."""
    kezek = dict(SAJAT, S=_kez("AKQJ5.K43.A.8432"), W=_kez("98.QJT9.KQ8.KQJT"))
    assert not _vk(_allas(kezek, "S", "S"), "D")


# --- VESZTO_CSOKKENTO_DOBAS (a szerkesztő, 2026-12-16) ----------------------------------

def _vegrehajto(kezek, felvevo, adu):
    from kibic.motor import tervjatszo as tj
    from kibic.motor import tervkonyvelo as tk
    j = tj.Jatek({u: set(k) for u, k in kezek.items()}, felvevo, adu, [], tj.Terv(()))
    return tk.Vegrehajto(tk.KTerv([]), j)


def test_vesztocsokkento_dobas_a_szerkeszto_peldaja():
    """Színcserével: Kelet ♣7654 a ♣ÁK2 ellen 1 vesztő, két dobás után 0 (2); ♦B654 a ♦Á
    ellen 0 vesztő, amíg Nyugatnak van adója — dobással nem csökken (99)."""
    v = _vegrehajto(CSERE, "E", "H")
    assert v._veszto_csokkentes_igeny("E", "C") == 2
    assert v._veszto_csokkentes_igeny("E", "D") == 99
    # Nyugat ♣ÁK2-jéből a ♣2 eldobása azonnal csökkent (az ÁK alól)
    assert v._veszto_csokkentes_igeny("W", "C") == 1


def test_vesztocsokkento_dobas_sajat_pelda():
    """Dél ♥K43 az asztal ♥Á65-e ellen: 1 vesztő, a ♥3 eldobása után 0 (1); ♣98432 az
    asztal ♣Á-ja ellen: 0 vesztő (99). A dobás a kőr."""
    kezek = {"S": _kez("AKQJ5.K43..98432"), "N": _kez("T43.A65.JT9432.A"),
             "W": _kez("98.QJT9.AK87.KQJ"), "E": _kez("762.872.Q65.T765")}
    assert all(len(k) == 13 for k in kezek.values())
    v = _vegrehajto(kezek, "S", "S")
    assert v._veszto_csokkentes_igeny("S", "H") == 1
    assert v._veszto_csokkentes_igeny("S", "C") == 99
    assert v._dobas("S", set()).szin == "H"
