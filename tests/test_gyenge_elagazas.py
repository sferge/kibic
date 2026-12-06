"""GYENGE_ELAGAZAS (a szerkesztő, 2026-12-06): a gyenge terv sem tervez újra minden ütésben;
amíg a terv „fonalasan” megy (a saját hívásaink követik egymást), marad — újratervezés csak
elágazási ponton, ha a terv készülte óta egy ütést a védők vittek."""
from types import SimpleNamespace as NS

from kibic.szolgaltatas import tervmuhely as tm
from test_kimagasitas_kikergetessel import _keres


def test_vedo_vitte():
    h = tm.helyzet(_keres())            # 6 ütés: É, D, D, D, Ny, É
    lap = h.lejatszott
    assert tm._vedo_vitte(h, NS(lejatszott=lap[:4]))     # a 2–6. ütés közül az 5.-et Nyugat vitte
    assert tm._vedo_vitte(h, NS(lejatszott=lap[:16]))        # az 5. ütést Nyugat vitte
    assert not tm._vedo_vitte(h, NS(lejatszott=lap[:20]))    # a 6. ütést mi vittük
