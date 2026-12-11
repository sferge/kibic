"""DOBOHELY_VARAS pontosítva (a szerkesztő, 2026-12-05): a védők hívására a színből üres,
adus kezünk lopás helyett vesztőt dob. Biztos forrás (a partner M lapja magas lesz) csak
akkor, ha az ütés után M fölött nem marad kint lap, és legalább két valódi vesztőnk van.

Saját leosztás (♠ adu, Dél a felvevő; a ♣ a védők színe, az asztalon ♣B8632):
Dél ♠ÁDB964 ♥832 ♦ÁD65 · Észak ♠3 ♥Á54 ♦K1097 ♣B8632 ·
Nyugat ♠85 ♥KB107 ♦B8 ♣ÁKD74 · Kelet ♠K1072 ♥D96 ♦432 ♣1095."""
from kibic.domain import Lap
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese


def _kez(s):
    ki = set()
    for sz, r in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + c) for c in r}
    return ki


KET = {"S": _kez("AQJ964.832.AQ65."), "N": _kez("3.A54.KT97.J8632"),
       "W": _kez("85.KJT7.J8.AKQ74"), "E": _kez("KT72.Q96.432.T95")}
# egy valódi vesztővel: Észak ♥ÁK4 (Dél ♥832-jéből csak a harmadik kör vesztő)
EGY = dict(KET, N=_kez("3.AK4.KT97.J8632"), W=_kez("85.QJT7.J8.AKQ74"), E=_kez("KT72.965.432.T95"))

ELSO = [("W", "CA"), ("N", "C2"), ("E", "C5"), ("S", "D5")]
MASODIK = [("W", "CK"), ("N", "C3"), ("E", "C9"), ("S", "S4")]


def _allas(kezek, lement, utes):
    le = {Lap.parse(l) for _, l in lement + utes}
    mieink = kezek["N"] | kezek["S"]
    kint = {Lap.parse(s + r) for s in "SHDC" for r in "23456789TJQKA"} - mieink - le
    return Allas(felvevo="S", adu="S", kezek={u: set(kezek[u]) - le for u in "NS"}, kint=kint,
                 cel=10, hatra=13 - len(lement) // 4, soron="S", utes=[(u, Lap.parse(l)) for u, l in utes])


def _dh(allas):
    return [p for p in peldanyok(allas, technikak_betoltese()) if p.sema.azon == "DOBOHELY_VARAS"]


def test_a_kiralyra_nem_dobohely():
    """D) ♣K-hívás, a ♣D még kint: a dobás csak vesztőcsere, forrást nem teremt."""
    assert not _dh(_allas(KET, ELSO, [("W", "CK")]))


def test_az_utolso_felso_lapra_dobohely():
    """C) ♣Á, K után a ♣D-t hívják: két vesztővel dobás, a ♣B biztos dobóhely."""
    p = _dh(_allas(KET, ELSO + MASODIK, [("W", "CQ")]))
    assert len(p) == 1 and p[0].szerepek["H"] == "S"
    assert [str(k.lap) for k in p[0].korok] == ["CJ"]


def test_kis_lap_a_dama_alol_negyedik_kez():
    """B) Kelet a ♣10-et hívja, a ♣D kint, Észak a negyedik kéz: vagy a ♣D esik le,
    vagy a ♣B üt — két vesztővel biztos dobóhely."""
    assert len(_dh(_allas(KET, ELSO + MASODIK, [("E", "CT")]))) == 1


def test_egy_vesztovel_nem():
    """Egy valódi vesztővel a ♣D-re dobás nem jobb a lopásnál (a ♣D-t ellopva a ♣B ugyanúgy
    magas, és arra megy az egy vesztő): a séma nem alkalmazható."""
    assert not _dh(_allas(EGY, ELSO + MASODIK, [("W", "CQ")]))
    assert not _dh(_allas(EGY, ELSO + MASODIK, [("E", "CT")]))


# a 108. tábla (2026-12-11): az asztal M lapja magányos — Észak ♣B32, Kelet ♣10 9 8 6 5
MAGANYOS = dict(KET, N=_kez("3.A54.KT9743.J32"), E=_kez("KT72.Q96.2.T9865"))


def test_kis_lap_ala_maganyos_m_nem():
    """B) csak kísérővel: ha Észak ♣B-je magányos, Kelet ♣10-ére a harmadik kéz ♣D-je
    alá a ♣B is leesik — a dobás nem teremt dobóhelyet, lopni kell (a 108. táblán a ♦10-re
    pikk ment, Dél ♦D-je vitte Nyugat magányos ♦B-jét is: egy ütés veszett)."""
    a = _allas(MAGANYOS, ELSO + MASODIK, [("E", "CT")])
    assert a.szin("N", "C") == [Lap.parse("CJ")] or {str(l) for l in a.szin("N", "C")} == {"CJ"}
    assert not _dh(a)
