"""TERV_FA (a szerkesztő, 2026-12-16): a jelölt vonalak fája — közös szakasz, a megfigyelés
szerinti elágazás (ki vitte az ütést, mit hívtak vissza), a csoportonkénti döntés.

Saját, kitalált lapsorrendek (a 4E01 #12 szerkezete): mindkét vonal a ♥K-val kezd. Ha a
védő megüti, és adut hív vissza, az A vonal (kimagasítás) teljesít; ha nem üti meg, a B
vonal (keresztlopás)."""
from types import SimpleNamespace

from kibic.domain import Lap
from kibic.motor.tervfa import fa_epit, megfigyeles


def L(x):
    return Lap.parse(x)


def _sorok():
    A, B = {}, {}
    for w in range(10):
        if w < 5:   # a védő üti a ♥K-t, adut hív vissza; a felvevő viszi
            elej = [("E", L("HK")), ("S", L("HA")), ("W", L("H2")), ("N", L("H4")),
                    ("S", L("S5")), ("W", L("S3")), ("N", L("S6")), ("E", L("SK"))]
        else:       # nem üti meg: Kelet viszi
            elej = [("E", L("HK")), ("S", L("H5")), ("W", L("H2")), ("N", L("H4"))]
        A[w] = tuple(elej + [("E", L("D4")), ("S", L("D2")), ("W", L("DA")), ("N", L("D3"))])
        B[w] = tuple(elej + [("E", L("C4")), ("S", L("C2")), ("W", L("CA")), ("N", L("C3"))])
    ra = SimpleNamespace(terv=SimpleNamespace(nev="A kimagasítás"), vilag_lapok=A,
                         vilag_siker={w: w < 5 for w in range(10)})
    rb = SimpleNamespace(terv=SimpleNamespace(nev="B keresztlopás"), vilag_lapok=B,
                         vilag_siker={w: w >= 5 for w in range(10)})
    return ra, rb


def test_megfigyeles_durva_jegyek():
    ra, _ = _sorok()
    m = megfigyeles(list(ra.vilag_lapok[0][:8]), 0, "S")
    assert m == (("E", "H", "S", ()), ("S", "S", "E", ()))
    assert megfigyeles(list(ra.vilag_lapok[7][:4]), 0, "S") == (("E", "H", "E", ()),)


def test_a_fa_a_ket_vonal_legjobbja():
    ra, rb = _sorok()
    fa = fa_epit([ra, rb], 0, "S")
    assert fa is not None
    assert [t.nev for t in fa.tervek] == ["A kimagasítás", "B keresztlopás"]
    assert fa.egyes == 0.5 and fa.ertek == 1.0
    # nem ütötték a ♥K-t: keresztlopás; megütötték és adu jött vissza: kimagasítás
    assert fa.valaszt([0, 1], megfigyeles(list(rb.vilag_lapok[7][:4]), 0, "S")) == 1
    assert fa.valaszt([0, 1], megfigyeles(list(ra.vilag_lapok[0][:8]), 0, "S")) == 0
    # ismeretlen megfigyelés: a jobb ág (egyenlőségnél az első)
    assert fa.valaszt([0, 1], (("E", "H", "N", ()),)) == 0


def test_nincs_fa_ha_nem_nyer_eleget():
    ra, rb = _sorok()
    rb.vilag_siker = {w: w < 5 or w == 9 for w in range(10)}   # B csak egy világban jobb
    assert fa_epit([ra, rb], 0, "S") is None


def test_a_fa_mentheto_es_betoltheto():
    from kibic.szolgaltatas import tervmuhely as tm
    ra, rb = _sorok()
    fa = fa_epit([ra, rb], 0, "S")
    fa.tervek = [SimpleNamespace(nev="A", lepesek=[], fazis=None), SimpleNamespace(nev="B", lepesek=[], fazis=None)]
    adat = tm._fa_json(fa)
    import json
    adat = json.loads(json.dumps(adat))
    fa2 = tm._fa_betolt(adat, lambda egysegek: SimpleNamespace(nev="x"))
    assert fa2.dontes == fa.dontes and fa2.ertek == fa.ertek
