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


# --- BESZORITAS_KIADASSAL: a számolás helyreállítása (saját 8 lapos végállás) -------------
# Kelet ♠5432 ♥ÁD ♣D ♦9, Nyugat ♥32 ♦532 ♣K54, Dél ♥KB54 ♦T4 ♣76, Észak ♥T9876 ♦ÁKD;
# 8-ból 7 kell. Kiadás nélkül Dél a záró adukra a fölösleges lapjait dobja (6 ütés); a ♦9
# kiadása után beszorul (7 ütés).
H8 = {"E": "S5 S4 S3 S2 HA HQ CQ D9", "W": "H3 H2 D5 D3 D2 CK C5 C4",
      "S": "HK HJ H5 H4 DT D4 C7 C6", "N": "HT H9 H8 H7 H6 DA DK DQ"}
ELOTTE8 = {"E": "SA SK SQ SJ S9", "S": "S8 CA CJ CT C9", "W": "S7 ST C8 C3 C2", "N": "S6 DJ D8 D7 D6"}


def _vegig8(azon):
    kez = lambda u: {L(x) for x in H8[u].split()}
    a = Allas(felvevo="E", adu="S", kezek={"E": kez("E"), "W": kez("W")},
              kint=kez("N") | kez("S"), cel=7, hatra=8, soron="E")
    p = next(x for x in peldanyok(a, technikak_betoltese()) if x.sema.azon == azon)
    from kibic.domain.kartya import Kez, Leosztas
    teljes = {u: H8[u] + " " + ELOTTE8[u] for u in "NESW"}
    lo = Leosztas({u: Kez(frozenset(L(x) for x in s.split())) for u, s in teljes.items()})
    lejatszott = [(u, L(ELOTTE8[u].split()[0])) for u in ("S", "W", "N", "E")] + \
        [(u, L(ELOTTE8[u].split()[i])) for i in range(1, 5) for u in ("E", "S", "W", "N")]
    vedo = tj.vedo_dd(tm._dd_fv(None), lo, Kontraktus.parse("7S", "E"))
    vil = SimpleNamespace(kezek={u: SimpleNamespace(lapok=frozenset(L(x) for x in teljes[u].split()))
                                 for u in "NESW"})
    return p, lejatszik(KTerv([p]), vil, "E", "S", lejatszott, lambda j: vedo(j, j.soron()), cel=12)


def test_kiadassal_helyreallitva():
    p, n = _vegig8("BESZORITAS_KIADASSAL")
    assert p.korok[0].fajta == "kiad" and p.korok[0].szin == "D"
    assert n == 12                                # 5 + 7: a 8-ból 7


def test_kiadas_nelkul_nem_szorul_be():
    _, n = _vegig8("BESZORITAS")
    assert n == 11


def test_kiadas_csak_ha_egy_utes_kiadhato():
    a = _allas()                                  # a 7 lapos végállás: mind kell
    assert _beszoritas(a, "H")["KSZ"] is None
