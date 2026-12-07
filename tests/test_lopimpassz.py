"""LOPIMPASSZ és FIGURAPAR_IMPASSZ_LOPIMPASSZ (a szerkesztő, 2026-12-08, a 73. tábla).

Saját leosztás: a 73. tábla színcserével (♥↔♠; ♠ adu, 6♠ Dél). Észak ♥ÁDB ♠ÁK53 ♦B94
♣642, Dél ♥K8 ♠B97642 ♦Á10 ♣ÁK5, Kelet ♦KD752. A 2. ütésben Kelet nem ad adut: a ♠D
biztos vesztő, a káróban nem lehet kiadónk — kicsi a ♦Á10 felé: ha nem jön figura, a ♦10
üt (a pikkre... itt a kőrre a treff megy); ha jön, az ♦Á üti, a kőrre a ♦10 megy, és
lopimpassz a ♦B-vel. Mindhárom ágon (kis lap; figura, nem fed; figura, fed) 12 ütés."""
import pathlib
import tempfile

import pytest

from kibic.domain.kartya import Kez, Lap, Leosztas
from kibic.domain.pontozas import Kontraktus
from kibic.motor.tervsema import Allas, _lopimpassz, peldanyok, technikak_betoltese
from kibic.szolgaltatas import tervmuhely as tm

from test_dobas_kontroll import _keres_n

KEZEK = {"N": "HA HQ HJ SA SK S5 S3 DJ D9 D4 C6 C4 C2", "S": "HK H8 SJ S9 S7 S6 S4 S2 DA DT CA CK C5",
         "W": "HT H7 H4 SQ ST S8 D8 D6 D3 CQ CJ CT C3", "E": "H9 H6 H5 H3 H2 DK DQ D7 D5 D2 C9 C8 C7"}
ELEJE = "CQ C2 C7 CK S2 S8 SK H2".split()


def _p(s):
    return {Lap.parse(x) for x in s.split()}


def test_figurapar_peldany():
    h = tm.helyzet(_keres_n(8))
    allas, _ = tm._allas(h, h.lejatszott)
    fp = [p for p in peldanyok(allas, technikak_betoltese()) if p.sema.azon == "FIGURAPAR_IMPASSZ_LOPIMPASSZ"]
    assert fp and fp[0].szin == "D"
    korok = [(k.fajta, str(k.lap), k.ag) for k in fp[0].korok]
    assert korok[0] == ("impassz", "DT", None) and ("lehiv", "DA", "nem") in korok
    assert ("lopimpassz", "DJ", "fed") in korok


def _nyertes(utes):
    adu = [x for x in utes if x[1][0] == "S"]
    pool = adu or [x for x in utes if x[1][0] == utes[0][1][0]]
    return max(pool, key=lambda x: "23456789TJQKA".index(x[1][1]))[0]


def _jatszma(kenyszer: dict, monkeypatch) -> int:
    """A 3. ütéstől: a felvevő lapjai a lépéskérésből, a védőké DD (`kenyszer`: lapindex ->
    a védő lapja). Vissza: a felvevő ütései."""
    monkeypatch.setattr(tm, "TAR", pathlib.Path(tempfile.mkdtemp()))
    lo = Leosztas({u: Kez(frozenset(_p(s))) for u, s in KEZEK.items()})
    kon, dd = Kontraktus.parse("6S", "S"), tm._dd_fv(None)
    keze = lambda c: next(u for u, s in KEZEK.items() if c in s.split())
    play = list(ELEJE)
    while len(play) < 52:
        n = len(play)
        kezd = n - n % 4
        soron = _nyertes([(keze(c), c) for c in play[kezd - 4:kezd]]) if n % 4 == 0 else \
            "NESW"[("NESW".index(keze(play[-1])) + 1) % 4]
        if soron in "NS":
            k = _keres_n(8)
            lement = set(play)
            vh = {u: [c for c in KEZEK[u].split() if c not in lement] for u in "NS"}
            tr = [{"seat": keze(c), "card": c} for c in play]
            hiv = tr[kezd:]
            k["state"].update(current_seat=soron, visible_hands=vh, current_trick=hiv,
                              completed_tricks=[{"cards": tr[i:i + 4], "winner": _nyertes(
                                  [(x["seat"], x["card"]) for x in tr[i:i + 4]])} for i in range(0, kezd, 4)],
                              ns_tricks=0)
            k["actor"]["acting_for_seat"] = soron
            k["history"]["play"] = tr
            k["legal_actions"] = {"cards": [c for c in vh[soron] if not hiv or c[0] == hiv[0]["card"][0]]
                                  or vh[soron]}
            c = tm.step_valasz(k)["action"]["card"]
        elif n in kenyszer and kenyszer[n] not in play:
            c = kenyszer[n]
        else:
            res = dd(lo, play, kon)
            m = min(e.felvevo_osszesen for e in res)
            c = sorted(str(e.lap) for e in res if e.felvevo_osszesen == m)[0]
        play.append(c)
    return sum(1 for i in range(0, 52, 4) if _nyertes([(keze(c), c) for c in play[i:i + 4]]) in "NS")


@pytest.mark.parametrize("kenyszer", [{}, {9: "DK"}, {9: "DK", 25: "DQ"}], ids=["kis-lap", "figura", "figura-fed"])
def test_figurapar_agai(kenyszer, monkeypatch):
    assert _jatszma(kenyszer, monkeypatch) == 12


def _allas(kezek, kint, adu="S"):
    return Allas(felvevo="S", adu=adu, kezek={u: _p(x) for u, x in kezek.items()}, kint=_p(kint),
                 cel=4, hatra=13, soron="S")


def test_lopimpassz_ures_kezzel():
    # Észak ♦DB10, Dél üres káróból (van adója), kint a ♦K: Észak a ♦D-t hívja
    a = _allas({"S": "SA SK SQ HA HK", "N": "DQ DJ DT S2 H2"}, "DK D9 D8 D7 D6 D5 D4 D3 D2 SJ ST HQ HJ")
    li = _lopimpassz(a, "D")
    assert li and li["H"] == "N" and li["L"] == "S" and str(li["F"]) == "DK" and [str(x) for x in li["LOP"]] == ["DQ"]


def test_lopimpassz_nagy_lappal():
    # Dél ♦Á (szingli), Észak ♦DBT9, kint a ♦K: előbb az ♦Á, aztán a ♦D
    a = _allas({"S": "DA SA SK SQ HA", "N": "DQ DJ DT D9 S2"}, "DK D8 D7 D6 D5 D4 D3 D2 SJ ST HQ HJ HK")
    li = _lopimpassz(a, "D")
    assert li and [str(x) for x in li["NAGY"]] == ["DA"] and [str(x) for x in li["LOP"]] == ["DQ"]
    # Észak ♦KBT98 (az ♦Á már lement), Dél üres: a ♦K, aztán a ♦B a ♦D ellen
    a = _allas({"S": "SA SK SQ HA HK", "N": "DK DJ DT D9 D8"}, "DQ D7 D6 D5 D4 D3 D2 SJ ST HQ HJ H9 H8")
    li = _lopimpassz(a, "D")
    assert li and [str(x) for x in li["NAGY"]] == ["DK"] and [str(x) for x in li["LOP"]] == ["DJ"]
