"""MERES_OKOK: a mérés DD-vesztőinek csoportosítása (az ok, a hely, az idő)."""
from kibic.cli import szabalymeres as sm


def _d(ok, forras="model", n=4):
    return {"ok": ok, "forras": forras, "n": n}


def test_kategoria():
    assert sm._kategoria(_d("♠3 — ♠ színkezelés (4 ütés, ≤1 vesztés): hívás ♠3")) == "színkezelés"
    assert sm._kategoria(_d("♣5 — begyűjtés a terítés sora szerint (1/4)")) == "begyűjtés a terítés sora szerint"
    assert sm._kategoria(_d("♥A — ♥ vesztőcsere (dobás: ♦): lehiv ♥A")) == "vesztőcsere"
    assert sm._kategoria(_d("♥3 — ♥3: előkészíthető tervek: ♥3 → ♠ vesztőcsere")) == "előkészíthető tervek"
    assert sm._kategoria(_d("♦J — a színkezelés szerint (a védő hívására): ♦J — 4 ütés")) == \
        "a színkezelés szerint (a védő hívására)"
    assert sm._kategoria(_d("♦A — begyűjtés ♦A [cél: 11 ütés, 1 szűrrel]")) == "begyűjtés"
    assert sm._kategoria(_d("♦A — ♦ bedobás (kényszer: ♥♣): lehiv ♦A")) == "bedobás"
    assert sm._kategoria(_d("SEMAHIANY: egyik terv sem teljesít")) == "SEMAHIANY"
    assert sm._kategoria(_d("x", forras="fallback")) == "tartalék lejátszó (fallback)"
    assert sm._kategoria(_d("NINCS LAP (unsupported_continuation): …")) == "nincs lap"


def test_mod():
    assert sm._mod([], "SA", "H") == "hív"
    assert sm._mod([("N", "S2")], "SA", "H") == "követ"
    assert sm._mod([("N", "S2")], "H2", "H") == "lop"
    assert sm._mod([("N", "S2")], "D2", "H") == "dob"
    assert sm._mod([("N", "S2")], "D2", None) == "dob"


def test_osszesites_fut(capsys):
    e = [{"parti": "x#1", "utes": 9, "cel": 10, "dd_inditas_utan": 10, "hatarido_s": 180, "dontesek": [
        {"n": 4, "u": "S", "lap": "S3", "ido": 170.0, "forras": "model", "dd": 9, "dd_max": 10,
         "ok": "♠3 — ♠ színkezelés (4 ütés, ≤1 vesztés): hívás ♠3", "hely": 0, "mod": "hív",
         "erintett": ["ELEMZO_ATM"], "dontok": {"ELEMZO_ATM": {"lap": "SA", "dd": 10}}},
        {"n": 5, "u": "N", "lap": "S2", "ido": 200.0, "forras": "fallback", "dd": 10, "dd_max": 10, "ok": "x"}]}]
    sm._osszesit(e)
    ki = capsys.readouterr().out
    assert "színkezelés" in ki and "ELEMZO_ATM" in ki
    assert "a határidő 80%-a fölött: 1, a határidő fölött: 1" in ki


def test_lista_es_csoportok(tmp_path, capsys):
    """MERES_LISTA: a lista soronként egy parti és a csoportja; a jelentés csoportonként."""
    from types import SimpleNamespace as NS
    f = tmp_path / "lista.txt"
    f.write_text("% megjegyzés\n4D01.pbn#7 fo\n\n6B01.pbn#1 kontroll\n4A01.pbn#2\n", encoding="utf-8")
    assert sm._lista(NS(lista=str(f))) == {"4D01.pbn#7": "fo", "6B01.pbn#1": "kontroll", "4A01.pbn#2": "-"}
    e = [{"parti": p, "utes": u, "cel": 10, "dd_inditas_utan": 10, "hatarido_s": 180, "csoport": c, "dontesek": []}
         for p, u, c in (("a#1", 10, "fo"), ("b#1", 9, "fo"), ("c#1", 10, "kontroll"))]
    sm._osszesit(e)
    ki = capsys.readouterr().out
    assert "fo         1/2" in ki and "kontroll   1/1" in ki


def test_korlatlan_rogzitett_hash_maggal_indul_ujra(monkeypatch):
    """MERES_HASH: a --korlatlan mérés PYTHONHASHSEED=0-val indul újra (a tartalék lejátszó
    mintái a halmazok bejárási sorrendjétől függtek)."""
    import os
    hivas = {}

    def execve(prog, args, env):
        hivas.update(args=args, env=env)
        raise SystemExit(0)
    monkeypatch.setattr(os, "execve", execve)
    monkeypatch.delenv("PYTHONHASHSEED", raising=False)
    monkeypatch.delenv("KIBIC_MERES_KORLATLAN", raising=False)
    try:
        sm.main(["--korlatlan", "--pbn", "x"])
    except SystemExit:
        pass
    assert hivas["env"]["PYTHONHASHSEED"] == "0" and "--korlatlan" in hivas["args"]
    os.environ.pop("KIBIC_MERES_KORLATLAN", None)
