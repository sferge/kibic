"""ÁLLÁSBANK és hatásjelentés (a szerkesztő, 2026-12-13): a bank állásaiban a mostani kód."""
import json
import sys
from pathlib import Path

from kibic.cli import allasbank as ab
from kibic.motor import tervkonyvelo as tk

sys.path.insert(0, str(Path(__file__).parent))
import test_szinkezeles_vedohivasra as b3            # noqa: E402

# A 3. tábla 18. lapja (színcserével, ld. test_szinkezeles_vedohivasra): Nyugat ♦3-at hív,
# Észak ♦ÁD6. A DD-értékek a valódi lapokon (a ♦6, a ♦D és a ♦Á egyformán 9 ütés).
ERTEK = {"DA": 9, "DQ": 9, "D6": 9}


def _bank(tmp_path) -> Path:
    keres = b3._keres_b3()
    terv = json.loads(b3.ADAT_B3.read_text(encoding="utf-8"))
    mappa = tmp_path / "bank"
    p = ab.BankParti("teszt-b3#1", "3S N")
    p.tervek["t1"] = terv
    p.allasok.append({"n": 17, "u": "N", "lap": "DQ", "ok": "", "vegrehajto": "DQ",
                      "indok": "a színkezelés szerint (a védő hívására): ♦D", "erintett": [],
                      "dontok": ["VEDOHIVAS_ATMENET"], "ertek": ERTEK, "terv": "t1", "keres": keres})
    p.ment(mappa)
    return mappa


def test_valtozatlan_kod(tmp_path):
    ki = ab.ellenoriz(_bank(tmp_path))
    assert ki["allas"] == 1 and not ki["hiba"], ki["hiba"]
    assert ki["valtozott"] == []


def test_a_valtozas_latszik(tmp_path, monkeypatch, capsys):
    """Ha egy szabályt kikapcsolunk (itt: VEDOHIVAS_ATMENET), a jelentés mutatja a régi és
    az új lapot, a DD-értékeket és az indoklást."""
    mappa = _bank(tmp_path)
    monkeypatch.setitem(tk.SZABALY, "VEDOHIVAS_ATMENET", False)
    ki = ab.ellenoriz(mappa)
    assert len(ki["valtozott"]) == 1, ki
    x = ki["valtozott"][0]
    assert (x["regi"], x["uj"]) == ("DQ", "D6")
    assert (x["dd_regi"], x["dd_uj"]) == (9, 9)
    ab.jelentes(mappa, ki)
    out = capsys.readouterr().out
    assert "változott: 1 döntés" in out and "DQ → D6" in out


def test_bank_mentes_es_betoltes(tmp_path):
    mappa = _bank(tmp_path)
    f = next(mappa.glob("*.json"))
    b = json.loads(f.read_text(encoding="utf-8"))
    assert b["verzio"] == ab.VERZIO and b["parti"] == "teszt-b3#1"
    assert b["allasok"][0]["terv"] in b["tervek"]
