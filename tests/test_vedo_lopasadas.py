"""Lopásadás és Lavinthal (Védekezés és jelzések szál, 2026-12-09).

Tesztparti: MB 2026-12-09, board 96. Kelet 3♠, Dél indul.
    É: ♠T65 ♥5 ♦KT9876 ♣973
    Ny (asztal): ♠J42 ♥K84 ♦Q43 ♣AJT6        K (felvevő): ♠AKQ87 ♥T763 ♦J2 ♣Q2
    D: ♠93 ♥AQJ92 ♦A5 ♣K854
1♠ – 2♥ – 3♥ – passz – 3♠ – passz – passz – passz.
♦A, ♦5 (dubló) → É a ♦K-val üt, és a szingli ♥5-öt hívja (Kelet is renonsz
káróban, a káró-lopás nem érne semmit). Dél az ♥A-val üt, és lopást ad: a
♥D Lavinthal — nagy lap, a magasabb nem-adu színt (a kárót) kéri vissza.
"""
from pathlib import Path

import pytest

from kibic.domain import Lap
from kibic.motor import lejatszas as lj
from kibic.motor.jelzes import jelzesek, rendszerek_betolt

JELZESEK = Path(__file__).resolve().parents[1] / "rendszerek" / "jelzesek"

LICIT = [{"seat": "E", "call": "1S"}, {"seat": "S", "call": "2H"}, {"seat": "W", "call": "3H"},
         {"seat": "N", "call": "P"}, {"seat": "E", "call": "3S"}, {"seat": "S", "call": "P"},
         {"seat": "W", "call": "P"}, {"seat": "N", "call": "P"}]
HAROM_UTES = [("S", "DA"), ("W", "D3"), ("N", "D6"), ("E", "D2"),
              ("S", "D5"), ("W", "D4"), ("N", "DK"), ("E", "DJ"),
              ("N", "H5"), ("E", "H6"), ("S", "HA"), ("W", "H8")]


@pytest.fixture(scope="module")
def moha():
    return jelzesek("MOHA_STAND", rendszerek_betolt([JELZESEK]), "ELES")


def _keres(ules, lathato: dict, play, legalis):
    return {"request_id": "r", "decision": "play", "deadline_ms": 20000,
            "game": {"scoring": "IMP", "vulnerability": "ew"},
            "actor": {"seat": ules, "acting_for_seat": ules},
            "state": {"dealer": "E", "contract": {"level": 3, "strain": "S", "multiplier": 1},
                      "declarer": "E", "dummy": "W", "visible_hands": lathato},
            "history": {"auction": LICIT, "play": [{"seat": u, "card": c} for u, c in play]},
            "legal_actions": {"cards": legalis}}


ASZTAL_4 = ["SJ", "S4", "S2", "HK", "H4", "DQ", "CA", "CJ", "CT", "C6"]


def _stat(a, ertekek, alap=5.0):
    legjobb = max([ertekek.get(str(l), alap) for l in a.legalis])
    ki = {}
    for l in a.legalis:
        u = ertekek.get(str(l), alap)
        ki[l] = lj.LapStat(l, n=1, utes=u, veszt=legjobb - u, rossz=float(u < legjobb),
                           legjobb=float(u == legjobb),
                           osztaly="JO" if u >= legjobb - lj.JO_TURES else "BIZTOSAN_ROSSZ")
    return ki


def test_racs_es_modszer(moha):
    assert moha.racs["LOPASADAS"]["SZIN"][0]["jel"] == "LAVINTHAL"
    assert moha.modszer["LAVINTHAL"] == "NAGY_FELSO"
    assert not moha.racs["LOPASADAS"].get("SZAN")          # szan ellen nincs lopás


def test_kuldo_nagy_lap_a_karot_keri(moha):
    """Dél a 4. ütésben kőrt hív lopásra: ♦-renonsz + adu = átmenet → nagy lap."""
    del_ = ["S9", "S3", "HQ", "HJ", "H9", "H2", "CK", "C8", "C5", "C4"]
    a = lj.allas_keresbol(_keres("S", {"S": del_, "W": ASZTAL_4}, HAROM_UTES, del_))
    a.partner_lop = {"H": 0.9, "D": 0.2, "C": 0.0}
    # a kőr a legjobb szín, a kőrlapok egyenértékűek
    d = lj.dontes(a, moha, _stat(a, {"HQ": 6, "HJ": 6, "H9": 6, "H2": 6}))
    assert d.lap == Lap("H", "Q") and d.szabaly == "RACS/LOPASADAS"
    assert "Lavinthal" in d.indok


def test_kuldo_kis_lap_a_treffet_keri(moha):
    """Ha a treff az átmenet (♣A), és nincs káró-lopásunk: kis lap."""
    del_ = ["HQ", "HJ", "H9", "H2", "D8", "CA", "C8", "C5", "C4", "S3"]
    a = lj.allas_keresbol(_keres("S", {"S": del_, "W": ASZTAL_4}, HAROM_UTES, del_))
    a.partner_lop = {"H": 0.9, "D": 0.0, "C": 0.0}
    d = lj.dontes(a, moha, _stat(a, {"HQ": 6, "HJ": 6, "H9": 6, "H2": 6}))
    assert d.lap == Lap("H", "2") and d.szabaly == "RACS/LOPASADAS"


def test_nincs_lopas_nincs_lavinthal(moha):
    del_ = ["S9", "S3", "HQ", "HJ", "H9", "H2", "CK", "C8", "C5", "C4"]
    a = lj.allas_keresbol(_keres("S", {"S": del_, "W": ASZTAL_4}, HAROM_UTES, del_))
    a.partner_lop = {"H": 0.1, "D": 0.2, "C": 0.0}
    d = lj.dontes(a, moha, _stat(a, {"HQ": 6, "HJ": 6, "H9": 6, "H2": 6}))
    assert d.szabaly != "RACS/LOPASADAS"


NEGY_UTES_Q = HAROM_UTES + [("S", "HQ"), ("W", "H4"), ("N", "S5"), ("E", "H3")]
ESZAK_5 = ["ST", "S6", "DT", "D9", "D8", "D7", "C9", "C7", "C3"]
ASZTAL_5 = ["SJ", "S4", "S2", "HK", "DQ", "CA", "CJ", "CT", "C6"]


def test_fogado_a_kert_karot_hivja(moha):
    """Észak lopott, és ő hív: a ♥D nagy lap → kárót hív vissza, akkor is, ha
    az elemzés a treffet egy hajszállal jobbnak látja."""
    a = lj.allas_keresbol(_keres("N", {"N": ESZAK_5, "W": ASZTAL_5}, NEGY_UTES_Q, ESZAK_5))
    assert lj.partner_lavinthal_szine(a, moha) == "D"
    d = lj.dontes(a, moha, _stat(a, {"C9": 5.1, "C7": 5.1, "C3": 5.1}))
    assert d.lap.szin == "D" and "Lavinthal" in d.indok


def test_fogado_kis_lap_treffet_ker(moha):
    play = HAROM_UTES + [("S", "H2"), ("W", "H4"), ("N", "S5"), ("E", "H3")]
    a = lj.allas_keresbol(_keres("N", {"N": ESZAK_5, "W": ASZTAL_5}, play, ESZAK_5))
    assert lj.partner_lavinthal_szine(a, moha) == "C"


def test_partner_lopasa_a_mintakbol():
    from kibic.domain import Leosztas
    del_ = ["S9", "S3", "HQ", "HJ", "H9", "H2", "CK", "C8", "C5", "C4"]
    a = lj.allas_keresbol(_keres("S", {"S": del_, "W": ASZTAL_4}, HAROM_UTES, del_))
    valodi = Leosztas.pbn_bol("N:T65.5.KT9876.973 AKQ87.T763.J2.Q2 93.AQJ92.A5.K854 "
                              "J42.K84.Q43.AJT6")
    # N: kőr-renonsz (a ♥5 lement), van adu → lop; a másik mintában két kőr
    masik = Leosztas.pbn_bol("N:T6.75.KT9876.973 AKQ875.T63.J2.Q2 93.AQJ92.A5.K854 "
                             "J42.K84.Q43.AJT6")
    p = lj.partner_lopasa(a, [valodi, masik], [3.0, 1.0])
    assert p["H"] == pytest.approx(0.75) and p["D"] == pytest.approx(0.0)


def _vilag(pbn):
    from kibic.domain import Leosztas
    lo = Leosztas.pbn_bol(pbn)
    return {u: set(lo.kezek[u].lapok) for u in "NESW"}


DEL_4 = ["S9", "S3", "HQ", "HJ", "H9", "H2", "CK", "C8", "C5", "C4"]
DEL_W = " 93.AQJ92.A5.K854 J42.K84.Q43.AJT6"


def test_partner_valtasa(moha):
    """A ♦A, ♦5 (dubló) után É nem kárót hív, hanem kőrt: jó oka van."""
    a = lj.allas_keresbol(_keres("S", {"S": DEL_4, "W": ASZTAL_4}, HAROM_UTES, DEL_4))
    assert lj.valtas_helyzet(a) == (2, "H", "D")
    kov = lj.kovetkeztetes_beallitas(a, moha, ["N", "E"])
    assert kov.van("N", "PARTNER_VALTASA")
    vh = lj.valtas_helyzet(a)
    # a valódi: É-nél szingli kőr (lopni akar)
    assert lj._valtas_suly(a, _vilag("N:T65.5.KT9876.973 AKQ87.T763.J2.Q2" + DEL_W), kov, vh) == 1.0
    # két kőr, és Keletnél még van káró: a váltásnak nincs oka
    assert lj._valtas_suly(a, _vilag("N:T65.75.KT986.973 AKQ87.T63.J72.Q2" + DEL_W), kov, vh) == 0.25
    # két kőr, de Kelet is renonsz káróban (felüllopná): a folytatás értelmetlen
    assert lj._valtas_suly(a, _vilag("N:T6.75.KT9876.973 AKQ875.T63.J2.Q2" + DEL_W), kov, vh) == 1.0
