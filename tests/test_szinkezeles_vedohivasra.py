"""SZINKEZELES_VEDOHIVASRA (a szerkesztő, 2026-12-11, a 115. tábla, színcserével: ♠↔♥,
♦↔♣; adu ♠). A terv: „kiaduzás → ♦ ejtés → ♥ színkezelés (2 ütés, ≤2 vesztés)”. Észak a
♥7-et hívja; Kelet ♥Á32, Nyugat ♥D95: a második kéz lapját a ♥ színkezelés dönti el — a
♥2 (Nyugat negyedik kézen üt, vagy a ♥K leesik: két kőrütés), nem az ♥Á („üt a nyerővel:
a terv innen folytatódik”; a ♥D csak a ♥K Délnél ér ütést)."""
from pathlib import Path

from kibic.motor import tervkonyvelo as tk
from kibic.szolgaltatas import tervmuhely as tm

CS = {"S": "H", "H": "S", "D": "C", "C": "D"}
ADAT = Path(__file__).with_name("adat_115_szinkezeles.json")


def _l(x):
    return CS[x[0]] + x[1:]


def _keres():
    E = [_l(x) for x in "SA S3 S2 HA HQ HJ H9 H6 H4 D5 CA CQ C6".split()]
    W = [_l(x) for x in "SQ S9 S5 S4 H3 DJ D8 D6 D3 CK CT C9 C7".split()]
    seq = [("S", "DA"), ("W", "D3"), ("N", "D2"), ("E", "D5"), ("S", "DK"), ("W", "D6"), ("N", "D4"),
           ("E", "H4"), ("E", "HA"), ("S", "H5"), ("W", "H3"), ("N", "H2"), ("E", "HQ"), ("S", "H8"),
           ("W", "S4"), ("N", "HK"), ("N", "S7")]
    jatszott = {_l(c) for _, c in seq}
    return {"protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-115",
            "decision": "play", "deadline_ms": 60000,
            "game": {"match_id": "teszt-115", "table_index": 0, "board_number": 115, "vulnerability": "none"},
            "actor": {"seat": "E", "acting_for_seat": "E"},
            "state": {"phase": "play", "dealer": "S", "contract": {"level": 3, "strain": "S", "multiplier": 1},
                      "declarer": "E", "dummy": "W", "visible_hands": {"E": E, "W": W}},
            "history": {"auction": [], "play": [{"seat": s, "card": _l(c)} for s, c in seq]},
            "legal_actions": {"cards": [x for x in E if x[0] == "H" and x not in jatszott]}}


def _lep(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    kulcs = ("teszt-115", 0, 115, "E")
    (tmp_path / (tm._fajlnev(kulcs) + ".json")).write_text(ADAT.read_text(encoding="utf-8"), encoding="utf-8")
    return tm.step_valasz(_keres())


def test_a_szinkezeles_kienged(monkeypatch, tmp_path):
    v = _lep(monkeypatch, tmp_path)
    assert v["action"]["card"] == "H2", v.get("summary")


def test_kikapcsolva_a_regi(monkeypatch, tmp_path):
    monkeypatch.setitem(tk.SZABALY, "SZINKEZELES_VEDOHIVASRA", False)
    v = _lep(monkeypatch, tmp_path)
    assert v["action"]["card"] == "HA"


def test_ha_a_kiengedes_bukashoz_vezethet_ut_a_nyerovel(monkeypatch, tmp_path):
    """A szerkesztő: „Akkor kell ütni a nyerővel, ha a kiengedés bukáshoz vezet (további
    biztos ütéseket hívhat le az ellenvonal)” — a keret 0: nincs hely egy kiadott ütésnek."""
    monkeypatch.setattr(tk.Vegrehajto, "_tartalek", lambda self: 0)
    v = _lep(monkeypatch, tmp_path)
    assert v["action"]["card"] == "HA"


ADAT_116 = Path(__file__).with_name("adat_116_vedohivas.json")


def _keres_116():
    E = [_l(x) for x in "SA S3 S2 HA HQ HJ H9 H6 H4 D5 CA CQ C6".split()]
    W = [_l(x) for x in "SQ S9 S5 S4 H3 DJ D8 D6 D3 CK CT C9 C7".split()]
    seq = [("S", "DA"), ("W", "D3"), ("N", "D2"), ("E", "D5"), ("S", "DK"), ("W", "D6"), ("N", "D4"),
           ("E", "H4"), ("E", "HA"), ("S", "H5"), ("W", "H3"), ("N", "H2"), ("E", "HQ"), ("S", "H8"),
           ("W", "S4"), ("N", "HK"), ("N", "D9"), ("E", "S3"), ("S", "DQ"), ("W", "D8"), ("S", "S8")]
    return {"protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-116",
            "decision": "play", "deadline_ms": 60000,
            "game": {"match_id": "teszt-116", "table_index": 0, "board_number": 116, "vulnerability": "none"},
            "actor": {"seat": "E", "acting_for_seat": "W"},
            "state": {"phase": "play", "dealer": "S", "contract": {"level": 3, "strain": "S", "multiplier": 1},
                      "declarer": "E", "dummy": "W", "visible_hands": {"E": E, "W": W}},
            "history": {"auction": [], "play": [{"seat": s, "card": _l(c)} for s, c in seq]},
            "legal_actions": {"cards": ["HQ", "H9", "H5"]}}


def test_a_116_tabla_a_dama(monkeypatch, tmp_path):
    """A szerkesztő (2026-12-12, a 116. tábla, színcserével): Dél kis kőrjére Nyugat ♥D95,
    Kelet ♥Á2 — a ♥D: ha a ♥K Délnél van, üt, és utána az ♥Á is (nem adunk ki kőrt); a
    kicsi után a ♥K mindig üt, a kimagasodó ♥D-re nincs vesztőnk. A tervben a kőr egysége
    ejtés (nem színkezelés): a színelemző akkor is dönt."""
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    kulcs = ("teszt-116", 0, 116, "E")
    (tmp_path / (tm._fajlnev(kulcs) + ".json")).write_text(ADAT_116.read_text(encoding="utf-8"), encoding="utf-8")
    v = tm.step_valasz(_keres_116())
    assert v["action"]["card"] == "HQ", v.get("summary")


# VEDOHIVAS_ATMENET (a szerkesztő, 2026-12-12, a 3. tábla, színcserével; adu ♠): Észak a
# felvevő ♦ÁD6, az asztal (Dél) ♦K1097, Délnek a ♦K-n kívül nincs átmenete. Nyugat ♦3-at
# hív: a ♦6 után a ♦K üt, és a ♦ÁD elzárja az asztal ♦10-esét — „nem lehet leközlekedni”
# (a ♣-kezeléshez az egyetlen híd is elfogyna). A ♦D-vel a ♦K az asztal átmenete marad.
ADAT_B3 = Path(__file__).with_name("adat_b3_kozlekedes.json")


def _keres_b3():
    N = [_l(x) for x in "C6 CA CQ D5 H4 H6 H9 HA HJ HQ S3 S7 SA".split()]
    S = [_l(x) for x in "C7 C9 CK CT D3 D6 D8 DJ H3 S4 S5 S9 SQ".split()]
    seq = [(x[0], _l(x[1:])) for x in
           "EDA SD3 WDT ND5 EDK SD6 WD4 NH4 NHA EH5 SH3 WH2 NHQ EH8 SS4 WHK WC3".split()]
    jatszott = {c for _, c in seq}
    return {"protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-b3",
            "decision": "play", "deadline_ms": 60000,
            "game": {"match_id": "teszt-b3", "table_index": 0, "board_number": 3, "vulnerability": "none"},
            "actor": {"seat": "N", "acting_for_seat": "N"},
            "state": {"phase": "play", "dealer": "N", "contract": {"level": 3, "strain": "S", "multiplier": 1},
                      "declarer": "N", "dummy": "S",
                      "visible_hands": {"N": [x for x in N if x not in jatszott], "S": [x for x in S if x not in jatszott]}},
            "history": {"auction": [], "play": [{"seat": s, "card": c} for s, c in seq]},
            "legal_actions": {"cards": [x for x in N if x[0] == "D" and x not in jatszott]}}


def _lep_b3(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    kulcs = ("teszt-b3", 0, 3, "N")
    if ADAT_B3.exists():
        (tmp_path / (tm._fajlnev(kulcs) + ".json")).write_text(ADAT_B3.read_text(encoding="utf-8"), encoding="utf-8")
    return tm.step_valasz(_keres_b3())


def test_a_kozlekedes_a_dama(monkeypatch, tmp_path):
    v = _lep_b3(monkeypatch, tmp_path)
    assert v["action"]["card"] == "DQ", v.get("summary")


def test_a_kozlekedes_kikapcsolva_a_regi(monkeypatch, tmp_path):
    monkeypatch.setitem(tk.SZABALY, "VEDOHIVAS_ATMENET", False)
    # (a NYERO_OSSZEVETES a terv szimulációjával ugyanide jut — a régi viselkedéshez ki)
    from kibic.szolgaltatas import tervmuhely as tm
    monkeypatch.setattr(tm, "SZABALY_NYERO_OSSZEVETES", False)
    v = _lep_b3(monkeypatch, tmp_path)
    assert v["action"]["card"] == "D6", v.get("summary")


def test_a_nyero_osszevetes_a_kozlekedesi_szabaly_nelkul_is_a_damat_adja(monkeypatch, tmp_path):
    """NYERO_OSSZEVETES (a szerkesztő, 2026-12-16): a színelemző csábító lapja (♦6) helyett a
    terv szimulációja az „üt a nyerővel”-t is lefuttatja — a 3. tábla közlekedési hibáját a
    VEDOHIVAS_ATMENET nélkül is elkerüli (♦D)."""
    monkeypatch.setitem(tk.SZABALY, "VEDOHIVAS_ATMENET", False)
    v = _lep_b3(monkeypatch, tmp_path)
    assert v["action"]["card"] == "DQ", v.get("summary")
    assert "a teljes terv szerint" in v.get("summary", "")
