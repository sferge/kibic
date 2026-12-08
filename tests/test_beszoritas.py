"""BESZORITAS (a szerkesztő, 2026-12-08, a 90. tábla mintájára; saját 7 lapos végállás).

Kelet ♠5432 ♥ÁD ♣D, Nyugat ♥32 ♦32 ♣K54, Dél ♥KB54 ♦4 ♣76, Észak ♥T9876 ♦ÁK (treffből
üres). Adu: ♠, mind a 7 ütés kell. A ♥Á, aztán az aduk: Dél a záró adura a ♥K-t vagy a
treffjét adja fel — a ♥D vagy Nyugat ♣5-öse lesz ütés."""
from types import SimpleNamespace

from kibic.domain.kartya import Lap
from kibic.domain.pontozas import Kontraktus
from kibic.motor import tervjatszo as tj
from kibic.motor.tervkonyvelo import KTerv, lejatszik
from kibic.motor.tervsema import Allas, _beszoritas, peldanyok, technikak_betoltese
from kibic.szolgaltatas import tervmuhely as tm

L = Lap.parse
H = {"E": "S5 S4 S3 S2 HA HQ CQ", "W": "H3 H2 D3 D2 CK C5 C4",
     "S": "HK HJ H5 H4 D4 C7 C6", "N": "HT H9 H8 H7 H6 DA DK"}


def _kez(u):
    return {L(x) for x in H[u].split()}


def _allas(cel=7):
    return Allas(felvevo="E", adu="S", kezek={"E": _kez("E"), "W": _kez("W")},
                 kint=_kez("N") | _kez("S"), cel=cel, hatra=7, soron="E")


def test_szerepek():
    r = _beszoritas(_allas(), "H")
    assert r["V"] == L("HQ") and r["F"] == L("HK") and r["A1"] == [L("HA")]
    assert r["SZ2"] == "C" and set(r["SZABAD"]) == {L("S5"), L("S4"), L("S3"), L("S2")}
    assert _beszoritas(_allas(cel=5), "H") is None          # van kiadható ütés: nem kell


def test_vegigjatszva_mind_a_het_utes():
    p = next(x for x in peldanyok(_allas(), technikak_betoltese()) if x.sema.azon == "BESZORITAS")
    assert [k.lap for k in p.korok][:1] == [L("HA")]
    from kibic.domain.kartya import Kez, Leosztas
    # a végállás előtti 6 ütés (saját kitöltés): Kelet hívja a pikkeket, a többiek
    # az első körben követnek, aztán dobnak
    elotte = {"E": "SA SK SQ SJ ST S9", "S": "S8 CA CJ CT C9 C8", "W": "S7 D7 D6 D5 C3 C2",
              "N": "S6 DQ DJ DT D9 D8"}
    teljes = {u: H[u] + " " + elotte[u] for u in "NESW"}
    lo = Leosztas({u: Kez(frozenset(L(x) for x in s.split())) for u, s in teljes.items()})
    # az indulás Délé (a felvevő bal keze): ♠8, aztán Kelet hív
    lejatszott = [(u, L(elotte[u].split()[0])) for u in ("S", "W", "N", "E")] + \
        [(u, L(elotte[u].split()[i])) for i in range(1, 6) for u in ("E", "S", "W", "N")]
    vedo = tj.vedo_dd(tm._dd_fv(None), lo, Kontraktus.parse("7S", "E"))
    vil = SimpleNamespace(kezek={u: SimpleNamespace(lapok=frozenset(L(x) for x in teljes[u].split()))
                                 for u in "NESW"})
    jk = []
    lejatszik(KTerv([p]), vil, "E", "S", lejatszott, lambda j: vedo(j, j.soron()), cel=13, jatek_ki=jk)
    j = jk[0]
    nyert = sum(1 for i in range(24, 52, 4) if j.mi(j.nyertes(j.lapok[i:i + 4])[0]))
    assert nyert == 7
