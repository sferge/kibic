"""Az elemző a védő hívására (VEDOHIVAS, a szerkesztő, 2026-12-12): a színkezelés nem függ
attól, ki hívott. A kör a védő lapjával indul (megfigyelés), a második és a negyedik
kezünk lapja a látott lapokon választott döntés, a cél „k ütés legfeljebb m vesztéssel”."""
from kibic.motor import tervszinkezeles as ts


def _p(X, Y, kint, hivo, l1, k, m):
    e = ts.Elemzo(ts.Feladat(ts.rangok(X), ts.rangok(Y), ts.rangok(kint)))
    ert, W = e.vedo_hivas(hivo, ts.RANG[l1], k, m)
    return {ts._lapjel(c): v[0] / W for c, v in ert.items()}


def test_a_116_tabla_a_dama():
    """Dél (V1) kis pikket hív, Nyugat (Y, második kéz) ♠D95, Kelet ♠Á2: 2 ütés vesztés
    nélkül a ♠D-vel, ha a ♠K Délnél van; kicsivel szinte soha (a ♠K később üt)."""
    p = _p("A2", "Q95", "KJT876", "V1", "8", 2, 0)
    assert p["Q"] > 0.45 and p["Q"] > p["9"] > p["5"]


def test_a_115_tabla_kienged():
    """Észak (V2) ♠7-et hív, Kelet (X, második kéz) ♠Á32, Nyugat ♠D95: 2 ütés vesztés nélkül
    a kicsivel (Nyugat negyedik kézen üt, ha a ♠K Északnál van), az ásszal szinte soha."""
    p = _p("A32", "Q95", "KJT876", "V2", "7", 2, 0)
    assert p["2"] > 0.45 > 0.05 > p["A"]


def test_mi_hivasunkkal_ugyanez_nem_megy():
    """Ha mi hívjuk a színt, a ♠K-t Dél egyszerűen ráteszi: 2 ütés vesztés nélkül csak a
    szingli ♠K ellen."""
    e = ts.Elemzo(ts.Feladat(ts.rangok("A2"), ts.rangok("Q95"), ts.rangok("KJT876")))
    assert e.esely(2, 0)[0] < 0.05
