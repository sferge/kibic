"""PLAY_TERVMUHELY (2026-12-02): a /play felvevői lapja a tervműhely tervéből.

Saját lapok (tests/adat_play_tervmuhely.json): 4♠ Délről, Nyugat szingli kárót indul,
az asztalon ♦K6. A régi tervező itt kiengedett (♦6, aztán Dél ♦2); a tervműhely terve
szerint a ♦K üt, vagy a ♦6 után Dél a ♦Á-val.
"""
import json
import pathlib

from kibic.szolgaltatas import atjaro, tervmuhely as tm

KERES = json.loads((pathlib.Path(__file__).parent / "adat_play_tervmuhely.json").read_text())


def test_play_a_tervmuhelybol(monkeypatch, tmp_path):
    # (2026-12-12) a lépésőr nélkül: itt a terv elkészültét nézzük, nem a határidőt
    monkeypatch.setattr(atjaro, "PLAY_LEPESOR", False)
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    monkeypatch.setenv("KIBIC_PLAY_TERVMUHELY", "1")
    monkeypatch.setenv("KIBIC_TERVEZO", "0")
    v = atjaro._play_dontes(dict(KERES))
    assert v["meta"]["pipeline"] == "kibic_tervmuhely", v
    assert v["action"]["card"] in ("DK", "D6"), v
    if v["action"]["card"] == "D6":
        k = json.loads(json.dumps(KERES))
        k["request_id"] = "teszt-play-terv:2"
        k["history"]["play"] += [{"seat": "N", "card": "D6"}, {"seat": "E", "card": "D8"}]
        k["state"]["current_trick"] = list(k["history"]["play"])
        k["state"]["current_seat"] = "S"
        k["actor"]["acting_for_seat"] = "S"
        k["state"]["visible_hands"]["N"].remove("D6")
        k["legal_actions"]["cards"] = ["DA", "D5", "D4", "D3", "D2"]
        v2 = atjaro._play_dontes(k)
        assert v2["meta"]["pipeline"] == "kibic_tervmuhely" and v2["action"]["card"] == "DA", v2
    assert v["meta"]["kibic"]["plan"]
    assert list(tmp_path.glob("*.json")), "a terv a tervműhely tárába kerül"


def test_kikapcsolva_a_regi_ut(monkeypatch):
    monkeypatch.setenv("KIBIC_PLAY_TERVMUHELY", "0")
    assert not atjaro.play_tervmuhely_be()
    monkeypatch.setenv("KIBIC_PLAY_TERVMUHELY", "be")
    assert atjaro.play_tervmuhely_be()


def test_elso_terv_hosszabb_ido():
    k = {"deadline_ms": 60000}
    assert tm._hatarido_s(k, elso=True) > tm._hatarido_s(k) * 1.8


def test_surgetes_megallitja_a_tervezest(monkeypatch, tmp_path):
    """/urge expedite: a tervezés a következő világ előtt megáll, és van lap."""
    import time
    from kibic.szolgaltatas.surgetes import Feladat
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    monkeypatch.setenv("KIBIC_PLAY_TERVMUHELY", "1")
    monkeypatch.setenv("KIBIC_TERVEZO", "0")
    f = Feladat("teszt-play-terv:1", "play")
    f.siess.set()                                # a sürgetés már megjött
    t, c = time.time(), time.process_time()
    v = atjaro._play_dontes(dict(KERES), feladat=f)
    assert v["meta"]["pipeline"] == "kibic_tervmuhely", v
    assert v["meta"]["kibic"].get("stopped") == "SURGETES"
    assert v["action"]["card"] in ("DK", "D6")
    # (2026-12-11) a mérce a CPU-idő: a sürgetéssel is lefut az első lépcső minimuma
    # (min_vilag világ), egyedül kb. 4 s, sürgetés nélkül kb. 50 s; a teljes tesztsor
    # párhuzamos terhelése alatt a falióra-idő ennek többszöröse is lehet (22 s mérve)
    assert time.process_time() - c < 15
    assert time.time() - t < 120
    assert tm._megallito() is None


def test_hosszu_elso_terv_tobb_vilagon(monkeypatch, tmp_path):
    """ELSO_TERV_HOSSZU: a /play első tervénél több idő és több világ (az MB türelmi ideje)."""
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "ELSO_MAX_S", 150.0)
    monkeypatch.setattr(tm, "ELSO_VILAG", 30)
    monkeypatch.setattr(tm, "VILAG", 10)
    monkeypatch.setenv("KIBIC_PLAY_TERVMUHELY", "1")
    monkeypatch.setenv("KIBIC_TERVEZO", "0")
    hivasok = []
    eredeti = tm.tervez

    def figyelt(h, dd_fv, hatarido_s, **kw):
        hivasok.append((hatarido_s, kw.get("vilag_db")))
        return eredeti(h, dd_fv, hatarido_s, **kw)
    monkeypatch.setattr(tm, "tervez", figyelt)
    v = atjaro._play_dontes(dict(KERES))
    assert v["meta"]["pipeline"] == "kibic_tervmuhely"
    assert hivasok[0] == (150.0, 30)


def test_play_lepesor_a_hataridon_belul(monkeypatch, tmp_path):
    """PLAY_LEPESOR (2026-12-12, a 2. tábla ♦K-ja): a /play útján is él a lépésőr — a
    tervezés a határidő 80%-ánál a háttérbe megy, a régi lejátszó dönt, és a válasz a
    határidőn belül megjön (eddig 184 s a 180 s-os határidőn túl: a platform a legkisebb
    lapot tette le)."""
    import time
    monkeypatch.setattr(tm, "TAR", tmp_path)
    monkeypatch.setattr(tm, "SZABALY_HATARIDO", False)
    monkeypatch.setenv("KIBIC_PLAY_TERVMUHELY", "1")
    monkeypatch.setenv("KIBIC_TERVEZO", "0")
    k = json.loads(json.dumps(KERES))
    k["request_id"] = "teszt-play-lepesor:1"
    k["deadline_ms"] = 6000
    t = time.time()
    v = atjaro._play_dontes(k)
    assert time.time() - t < 6.0, time.time() - t
    assert v["action"]["card"] in k["legal_actions"]["cards"]
