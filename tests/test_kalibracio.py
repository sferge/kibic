"""KALIBRÁCIÓ: a sémák becsült és szimulált esélyének összevetése (a jelentés)."""
from kibic.cli import kalibracio as kal


def test_kulcs_a_sorrendtol_fuggetlen():
    a = [["EJTES", "D", "E", None, None, None], ["BEDOBAS_IMPASSZ", "H", "U", None, None, None]]
    b = [["BEDOBAS_IMPASSZ", "H", "E", None, None, None], ["EJTES", "D", "U", None, None, None]]
    assert kal._kulcs(a) == kal._kulcs(b)


def test_jelentes(capsys):
    R = [{"parti": "x#1", "n": 1, "nev": "t", "becsles": 1.0, "szim": 0.15, "vilag": 100,
          "egysegek": [["LOPAS_ROVID_KIADASSAL", "C", True, 1.0]], "valasztott": True},
         {"parti": "x#1", "n": 1, "nev": "u", "becsles": 0.5, "szim": 0.9, "vilag": 100,
          "egysegek": [["EJTES", "D", False, 0.5]], "valasztott": False}]
    kal.jelentes(R)
    ki = capsys.readouterr().out
    assert "becslés átlag 0.75, szimulált átlag 0.53" in ki
    assert "(csak biztos egységek)" in ki and "EJTES" in ki
    assert "fölött (2 szórásnál többel): 1" in ki
