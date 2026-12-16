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


# --- a végrehajtás a tervműhelyben (a 4E01 #12 színcserével) ---------------------------

def _kez(s):
    ki = set()
    for sz, r in zip("SHDC", s.split(".")):
        ki |= {Lap.parse(sz + c) for c in r}
    return ki


KEZEK = {"N": _kez("654.JT.Q983.JT98"), "E": _kez("K.AKQ2.J654.7654"),
         "S": _kez("AQJ7.965.KT72.Q3"), "W": _kez("T9832.8743.A.AK2")}


def _keres(j, n):
    u = j.soron()
    utes = j.aktualis()
    van = [l for l in j.kezek[u] if utes and l.szin == utes[0][1].szin]
    return {"protocol": "mohabridzs-ai/1.0", "request_id": f"r{n}", "decision": "play", "deadline_ms": 20000,
            "game": {"match_id": "fa", "table_index": 0, "board_number": 1, "vulnerability": "none"},
            "actor": {"seat": "E", "acting_for_seat": u},
            "state": {"phase": "play", "dealer": "N", "contract": {"level": 4, "strain": "H", "multiplier": 1},
                      "declarer": "E", "dummy": "W",
                      "visible_hands": {x: sorted(str(l) for l in j.kezek[x]) for x in "EW"}},
            "history": {"auction": [], "play": [{"seat": s, "card": str(l)} for s, l in j.lapok]},
            "legal_actions": {"cards": sorted(str(l) for l in (van or j.kezek[u]))}}


def test_a_tervmuhely_a_fa_agat_koveti(monkeypatch, tmp_path):
    """A ♠K kiadása a közös szakasz (a kikergető hívását a felülvizsgálat nem cseréli le);
    Dél nem üti meg (DD-védő). A két ág (kimagasítás, keresztlopás) javaslata az első
    eltérésnél a fa döntése szerint válik el — itt a döntés: keresztlopás. 10 ütés."""
    import dataclasses
    from kibic.domain import Leosztas
    from kibic.domain.kartya import Kez
    from kibic.domain.pontozas import Kontraktus
    from kibic.motor import tervjatszo as tj
    from kibic.motor.tervfa import Fa
    from kibic.solver.dds import lap_elemzes
    from kibic.szolgaltatas import tervmuhely as tm
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    monkeypatch.setattr(tm, "VILAG", 6)
    monkeypatch.setattr(tm, "TAR", tmp_path)
    j = tj.Jatek({u: set(KEZEK[u]) for u in "NESW"}, "E", "H", [], tj.Terv(()))
    j.tesz("S", Lap.parse("H6"))
    tm.plan_valasz(_keres(j, 0))
    h = tm.helyzet(_keres(j, 1))
    kulcs = tm._kulcs(_keres(j, 1), "E")
    rek = tm.betolt(kulcs, h)
    jel = {r.terv.nev: r.terv for r in rek.eredmenyek}
    from kibic.motor.tervkonyvelo import szakasz_valtozatok, tervjeloltek
    from kibic.motor.tervsema import technikak_betoltese
    allas, _ = tm._allas(h, h.lejatszott)
    mind = [v for t in tervjeloltek(allas, technikak_betoltese(), max_db=400, igeny=2, ures=(12, 12))
            for v in szakasz_valtozatok(t)]
    kl = next(t for t in mind if t.nev == "♠ keresztlopás (kiürítés után) → kiaduzás")
    km = next(t for t in mind if t.nev.startswith("♠ kimagasítás vesztőcserével (N=1) → kiaduzás"))
    fa = Fa([km, kl], {(frozenset({0, 1}), None): 1}, 0.6, 0.4, 10, [4, 3])
    tm.ment(kulcs, dataclasses.replace(rek, terv=km, eredmenyek=[tm.Eredmeny(km, teljesult=6, n=10)] + rek.eredmenyek, fa=fa), "teszt")
    w = Leosztas({u: Kez(frozenset(KEZEK[u])) for u in "NESW"})
    k = Kontraktus(4, "H", "", "E")
    n, osszeg = 1, []
    while len(j.lapok) < 52:
        u = j.soron()
        if j.mi(u):
            r = tm.step_valasz(_keres(j, n))
            assert r["status"] == "action_available", r["summary"]
            osszeg.append(r.get("summary") or "")
            lap = Lap.parse(r["action"]["card"])
        else:
            lap = tj._vedo_lap(lap_elemzes(w, [str(l) for _, l in j.lapok], k))
        j.tesz(u, lap)
        n += 1
    assert j.lapok[5][1] != Lap.parse("SA"), j.lapok[:8]       # a DD-védő nem üti a ♠K-t
    assert j.felvevo_utesek() == 10, [str(l) for _, l in j.lapok]
    assert "kimagasítás" in osszeg[2]                    # a közös szakasz: a tárolt vonal
    assert not any("felülvizsgálat" in x for x in osszeg), osszeg
    assert any("keresztlopás" in x for x in osszeg[3:]), osszeg
