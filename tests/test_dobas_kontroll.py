"""DOBAS_KONTROLL, ELIM_DOBASSAL, ADU_KERET_TERV, DEBLOKK_ALA, TERV_LAP_NULLAN és
ATMENET_MEGORZES (a szerkesztő, 2026-12-07, a 69. tábla).

Saját leosztás: a 69. tábla színcserével (♥↔♠; ♠ adu, 6♠ Dél). Észak ♥ÁDB ♠ÁK53 ♦B94
♣642, Dél ♥K8 ♠B97642 ♦Á10 ♣ÁK5. Az 1. ütésben ♣D-re ♣Á; ♠2-re Nyugat ♠8, Észak ♠K,
Kelet kimutat (♥2) — a ♠D108 Nyugatnál, a ♠D biztos vesztő. ♦4: ♦K, ♦Á; ♠6: ♠10, ♠Á.
Az 5. ütésben Észak hív (Észak ♥ÁDB ♠53 ♦B9 ♣64, Dél ♥K8 ♠B974 ♦10 ♣K5):
- nem adu (a ♠D kiadása a dobások után jön), és nem a tartalék lejátszó dönt;
- a terv a magas kőrökre a ♦10-et dobja (abban nincs kontrollunk), a ♣ (♣K) várhat;
- a ♥Á-t Észak hívja, Dél a ♥K-t teszi alá (deblokk) — a ♣K nem átmenet.
DD (a valódi lapokon): a kőrhívás 12 ütés, a ♣4 és az adu 11."""
from kibic.domain.kartya import Lap
from kibic.motor import tervjatszo as tj
from kibic.motor import tervkonyvelo as tk
from kibic.szolgaltatas import tervmuhely as tm

CSERE = {"S": "H", "H": "S", "D": "D", "C": "C"}


def _l(x: str) -> str:
    return CSERE[x[0]] + x[1:]


def _keres() -> dict:
    lapok = [("W", "CQ"), ("N", "C2"), ("E", "C7"), ("S", "CA"), ("S", "H2"), ("W", "H8"),
             ("N", "HK"), ("E", "S2"), ("N", "D4"), ("E", "DK"), ("S", "DA"), ("W", "D3"),
             ("S", "H6"), ("W", "HT"), ("N", "HA"), ("E", "S3")]
    play = [{"seat": u, "card": _l(c)} for u, c in lapok]
    N = "SA SQ SJ H5 H3 DJ D9 C6 C4".split()
    S = "SK S8 HJ H9 H7 H4 DT CK C5".split()
    nyero = ["S", "N", "S", "N"]
    return {
        "protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-69",
        "decision": "play", "deadline_ms": 120000,
        "game": {"scoring": "IMP", "match_id": "teszt", "state_version": 1, "round_number": 1,
                 "board_number": 1, "table_index": 0, "vulnerability": "none",
                 "systems": {"NS": "MOHA_STAND_ELV", "EW": "MOHA_STAND_ELV"}},
        "actor": {"player_index": 1, "seat": "S", "acting_for_seat": "N", "is_declarer": True,
                  "controls_dummy": True},
        "state": {"phase": "play", "dealer": "S", "current_seat": "N",
                  "contract": {"level": 6, "strain": "S", "multiplier": 1},
                  "declarer": "S", "dummy": "N",
                  "visible_hands": {"N": [_l(x) for x in N], "S": [_l(x) for x in S]},
                  "current_trick": [],
                  "completed_tricks": [{"cards": play[4 * i:4 * i + 4], "winner": w}
                                       for i, w in enumerate(nyero)],
                  "ns_tricks": 4},
        "history": {"auction": [], "play": play},
        "legal_actions": {"cards": [_l(x) for x in N]},
    }


def test_dobas_a_kontroll_nelkuli_szinbol_es_deblokk(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    v = tm.step_valasz(_keres())
    assert v["meta"]["source"] != "fallback"
    assert "dobás: ♦" in v["plan"]["name"]
    assert v["action"]["card"] == "HA"                   # deblokk: a ♥K alá, nem ♣ átmenet


def test_semahiany_jelzes(monkeypatch, tmp_path):
    # a jó terv nélkül (régi jelöltgyártás) minden terv 0%, a mindent látó felvevő viszont
    # teljesít: a válasz jelzi a sémahiányt; alapból a tartalék dönt
    monkeypatch.setattr(tm, "TAR", tmp_path)
    for n in ("ELIM_DOBASSAL", "ADU_KERET_TERV", "DEBLOKK_ALA"):
        monkeypatch.setitem(tk.SZABALY, n, False)
    v = tm.step_valasz(_keres())
    assert v["plan"]["coverage_gap"] is True
    assert v["meta"]["kibic"]["coverage_gap"]["dd_upper_bound"] > 0
    assert "SEMAHIANY:" in v["summary"]            # tartalék nélkül: „A tervnek nincs lapja: …”


def test_nullas_tervnel_a_terv_lapja_ha_bekapcsolva(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_TERV_LAP_NULLAN", True)
    for n in ("ELIM_DOBASSAL", "ADU_KERET_TERV", "DEBLOKK_ALA"):
        monkeypatch.setitem(tk.SZABALY, n, False)
    v = tm.step_valasz(_keres())
    assert v["meta"]["source"] != "fallback"
    assert v["action"]["card"][0] != "S"


def test_kontrollos():
    from kibic.motor.tervsema import Allas
    p = lambda s: {Lap.parse(x) for x in s.split()}
    a = Allas(felvevo="S", adu="S", kezek={"S": p("CK C5 DT"), "N": p("C6 C4 DJ D9")},
              kint=p("CJ C9 C8 DQ D8 D7"), cel=2, hatra=3, soron="S")
    assert tk.kontrollos(a, "C") and not tk.kontrollos(a, "D")


def _vegrehajto(kezek: dict, adu="S"):
    p = lambda s: {Lap.parse(x) for x in s.split()}
    j = tj.Jatek({u: p(x) for u, x in kezek.items()}, "S", adu, [], tj.Terv(()))
    return tk.Vegrehajto(tk.KTerv([], 0, None, True), j)


def test_atmenet_megorzes():
    # Dél ♠B9764, Észak ♠Á53, kint a ♠D10: a ♠6 a ♠4 helyett (a ♠4 a híd az asztal ♠5-éhez)
    v = _vegrehajto({"S": "SJ S9 S7 S6 S4 HK", "N": "SA S5 S3 HA HQ HJ",
                     "W": "SQ ST H9 H8 H7 H6", "E": "H5 H4 H3 H2 D2 D3"})
    assert v._hid_megorzes("S", Lap.parse("S4")) == Lap.parse("S6")
    assert v._hid_megorzes("S", Lap.parse("SJ")) == Lap.parse("SJ")   # nincs egyenértékű
