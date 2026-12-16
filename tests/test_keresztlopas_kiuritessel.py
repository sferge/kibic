"""KERESZTLOPAS_KIURITESSEL és KULSO_NYERO_IDOBEN (a szerkesztő, 2026-12-15/16, 4E01 #12).

A lopó kezek szinglijét előbb kijátsszuk (a vesztőt kiadjuk, a nyerőt lehívjuk), utána
keresztlopás. A külső nyerőket a lopáskörök előtt hívjuk le, amint már nem kellenek sem
átmenetnek, sem kontrollnak.

4E01 #12 színcserével (♠↔♥, ♦↔♣): 4♥ Kelettől, Dél ♥6-tal indul. Kelet ♠K szingli
(Nyugat ♠10 9 8 3 2), Nyugat ♦Á szingli (Kelet ♦B 6 5 4), Nyugat ♣ÁK2."""
from kibic.domain import Lap, Leosztas
from kibic.domain.kartya import Kez
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor.tervkonyvelo import lejatszik, szakasz_valtozatok, tervjeloltek
from kibic.motor.tervsema import Allas, peldanyok, technikak_betoltese
from kibic.solver.dds import lap_elemzes


def _kez(s: str) -> set[Lap]:
    ki = set()
    for sz, lapok in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + r) for r in lapok}
    return ki


K = {"N": "654.JT.Q983.JT98", "E": "K.AKQ2.J654.7654",
     "S": "AQJ7.965.KT72.Q3", "W": "T9832.8743.A.AK2"}
LEAD = Lap.parse("H6")


def _allas():
    return Allas(felvevo="E", adu="H", kezek={"E": _kez(K["E"]), "W": _kez(K["W"])},
                 kint=(_kez(K["N"]) | _kez(K["S"])) - {LEAD}, cel=10, hatra=13, soron="W")


def test_a_sema_szerepei_es_korei():
    p = next(p for p in peldanyok(_allas(), technikak_betoltese())
             if p.sema.azon == "KERESZTLOPAS_KIURITESSEL")
    assert (p.szin, p.szerepek["A"], p.szerepek["Y"]) == ("S", "E", "D")
    # előbb a vesztő szingli (♠K kiadása), aztán a nyerő (♦Á)
    assert [str(k.lap) for k in p.korok[:2]] == ["SK", "DA"]
    # az első ütés előtt Keletnek négy adója van (RX = 4; a hozamot a hiány korlátozza)
    assert (p.szerepek["RX"], p.szerepek["RY"]) == (4, 3)
    lop = [(k.hivo, k.lopo) for k in p.korok if k.fajta == "lop"]
    assert lop == [("W", "E"), ("E", "W")] * 3 + [("W", "E")]


def _lejatszas(vedo):
    w = Leosztas({u: Kez(frozenset(_kez(s))) for u, s in K.items()})
    k = Kontraktus(4, "H", "", "E")
    dd = lambda jj: tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in jj.lapok], k))
    for t in tervjeloltek(_allas(), technikak_betoltese(), max_db=400, igeny=2, ures=(12, 12)):
        for v in szakasz_valtozatok(t):
            if v.nev == "♠ keresztlopás (kiürítés után) → kiaduzás":
                naplo: list[str] = []
                jk: list = []
                n = lejatszik(v, w, "E", "H", [("S", LEAD)], lambda jj: vedo(jj) or dd(jj), naplo, 10, jk)
                return n, " | ".join(naplo), jk[0]
    raise AssertionError("nincs ilyen jelölt")


def test_nem_utik_a_kiralyt_tiz_utes():
    """A DD-védő nem üti a ♠K-t: ♦Á, a ♣ÁK (külső nyerők) a lopások előtt, utána 6 lopás."""
    n, naplo, _ = _lejatszas(lambda jj: None)
    assert n == 10, naplo
    assert naplo.index("külső nyerő") < naplo.index("lopás:"), naplo


def test_utik_a_kiralyt_es_pikket_hivnak_tiz_utes():
    """Dél üti a ♠K-t az Á-val, és pikket hív vissza (nem adut): ugyanaz a keresztlopás. (A ♣3
    visszahívása ellen a DD szerint is csak 9 ütés van; a ♦K után a 10. ütéshez tudni kell,
    hogy a ♥B Északnál van.)"""
    def vedo(jj):
        if len(jj.lapok) == 5 and Lap.parse("SA") in jj.kezek["S"]:
            return Lap.parse("SA")
        if len(jj.lapok) == 8 and jj.lapok[-4:][0][1] == Lap.parse("SK"):
            return Lap.parse("S7")
        return None
    n, naplo, j = _lejatszas(vedo)
    assert j.lapok[5] == ("S", Lap.parse("SA")), j.lapok[:9]
    assert n == 10, naplo
