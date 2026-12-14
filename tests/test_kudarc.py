"""KUDARCELEMZÉS: a bukott világ okának besorolása."""
from types import SimpleNamespace as NS

from kibic.cli import kudarc
from kibic.domain import Lap


def _e(azon, biztos, allapot, lop=False):
    korok = [NS(fajta="lop")] if lop else [NS(fajta="lehiv")]
    return NS(biztos=biztos, allapot=allapot, p=NS(sema=NS(azon=azon), korok=korok))


class _J:
    def __init__(self, lapok, mi="NS", adu="S"):
        self.lapok = [(u, Lap.parse(l)) for u, l in lapok]
        self._mi, self.adu = mi, adu

    def mi(self, u):
        return u in self._mi

    def nyertes(self, utes):
        best = utes[0]
        for u, l in utes[1:]:
            b = best[1]
            if (l.szin == b.szin and l.rang > b.rang) or (l.szin == self.adu and b.szin != self.adu):
                best = (u, l)
        return best


def test_lehetetlen():
    v = NS(egysegek=[_e("EJTES", False, "kudarc")])
    assert kudarc._ok(v, _J([]), 10, "S", [], dd_max=9) == "lehetetlen: a DD szerint sem teljesíthető"


def test_egyseg_kudarc_a_naplobol():
    v = NS(egysegek=[_e("EJTES", False, "kudarc")])
    assert kudarc._ok(v, _J([]), 10, "S", ["5. ütés: EJTES: nem sikerült (DQ nem ütött)"], 10) \
        == "egység kudarc: EJTES — a védők lapjai (nem ütött)"
    assert kudarc._ok(v, _J([]), 10, "S", ["10. ütés: EJTES: nem játszható (nincs átmenet)"], 10) \
        == "egység kudarc: EJTES — nincs átmenet"


def test_elakadt():
    lop = _J([("N", "HA"), ("E", "S2"), ("S", "H3"), ("W", "H4")])            # Kelet ellopja a ♥Á-t
    v = NS(egysegek=[_e("LOPAS_ROVID_KIADASSAL", True, "var", lop=True)])
    assert kudarc._ok(v, lop, 10, "S") == "elakadt: LOPAS_ROVID_KIADASSAL (a védők közben lopták)"


def test_keves():
    v = NS(egysegek=[_e("VESZTOCSERE", True, "siker")])
    assert kudarc._ok(v, _J([]), 10, "S") == "kevés: igény / védői ütések"
