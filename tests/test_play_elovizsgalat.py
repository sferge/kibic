"""ELOVIZSGALAT, PLAY_PROFILOK, ARVA_PORT (a szerkesztő, 2026-12-08).

- Egyetlen szabályos lap vagy egyenértékű sorozat: a /play terv nélkül teszi a lapot.
- A /play tervműhelye csak a KIBIC_PLAY_TERVEZO_PROFILOK (ha nincs: KIBIC_TERVEZO_PROFILOK)
  profiljainak jár.
- A forkolt munkás bezárja az örökölt hallgató socketet (a szolgáltatás portját).

Saját lapok."""
import os
import socket
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
from types import SimpleNamespace

from kibic.domain import Lap
from kibic.motor import tervparhuzam as tp
from kibic.szolgaltatas import atjaro


def _allas(legalis, kez, lement=(), ules="W"):
    L = [Lap.parse(x) for x in legalis]
    return SimpleNamespace(legalis={l: str(l) for l in L}, ules=ules,
                           lathato={ules: [Lap.parse(x) for x in kez]},
                           lejatszott=[("N", Lap.parse(x)) for x in lement])


def test_egyetlen_lap(monkeypatch):
    monkeypatch.delenv("KIBIC_PLAY_ELOVIZSGALAT", raising=False)
    lap, ok = atjaro.elovizsgalat_lap(_allas(["H8"], ["H8", "SK", "CQ"]))
    assert lap == "H8" and "egyetlen" in ok


def test_sorozat_also_felso(monkeypatch):
    # ♠KDB a kézben: egyenértékű
    a = _allas(["SK", "SQ", "SJ"], ["SK", "SQ", "SJ", "H2"])
    monkeypatch.delenv("KIBIC_SOROZAT_LAP", raising=False)
    assert atjaro.elovizsgalat_lap(a)[0] == "SJ"
    monkeypatch.setenv("KIBIC_SOROZAT_LAP", "felso")
    assert atjaro.elovizsgalat_lap(a)[0] == "SK"
    monkeypatch.setenv("KIBIC_SOROZAT_LAP", "veletlen")
    assert atjaro.elovizsgalat_lap(a)[0] in ("SK", "SQ", "SJ")


def test_lement_lap_a_resben():
    # ♦K9: a ♦D, ♦B, ♦10 már lement — egyenértékű
    a = _allas(["DK", "D9"], ["DK", "D9", "C5"], lement=["DQ", "DJ", "DT"])
    assert atjaro.elovizsgalat_lap(a)[0] == "D9"


def test_nem_egyenerteku():
    # ♦K9, a ♦D kint: a terv dönt
    assert atjaro.elovizsgalat_lap(_allas(["DK", "D9"], ["DK", "D9"], lement=["DJ", "DT"])) is None
    # különböző színek (dobás): a terv dönt
    assert atjaro.elovizsgalat_lap(_allas(["S2", "H3"], ["S2", "H3"])) is None


def test_kikapcsolhato(monkeypatch):
    monkeypatch.setenv("KIBIC_PLAY_ELOVIZSGALAT", "0")
    assert atjaro.elovizsgalat_lap(_allas(["H8"], ["H8"])) is None


def test_profilszures(monkeypatch):
    monkeypatch.setenv("KIBIC_PLAY_TERVMUHELY", "1")
    k_artany = {"actor": {"profile_code": "Artany"}}
    k_kibic = {"actor": {"profile_code": "Kibic"}}
    monkeypatch.delenv("KIBIC_PLAY_TERVEZO_PROFILOK", raising=False)
    monkeypatch.setenv("KIBIC_TERVEZO_PROFILOK", "Artany,Ernő")
    assert atjaro.play_tervmuhely_be(k_artany) and not atjaro.play_tervmuhely_be(k_kibic)
    monkeypatch.setenv("KIBIC_PLAY_TERVEZO_PROFILOK", "Kibic")
    assert atjaro.play_tervmuhely_be(k_kibic) and not atjaro.play_tervmuhely_be(k_artany)
    monkeypatch.setenv("KIBIC_PLAY_TERVEZO_PROFILOK", "*")
    assert atjaro.play_tervmuhely_be(k_kibic)
    monkeypatch.setenv("KIBIC_PLAY_TERVEZO_PROFILOK", "")
    monkeypatch.setenv("KIBIC_TERVEZO_PROFILOK", "")
    assert atjaro.play_tervmuhely_be(k_kibic)
    monkeypatch.setenv("KIBIC_PLAY_TERVMUHELY", "0")
    assert not atjaro.play_tervmuhely_be(k_artany)


def _gyerek(fd: int) -> bool:
    """A munkásban: nyitva van-e még az fd."""
    try:
        os.fstat(fd)
        return True
    except OSError:
        return False


def test_munkas_bezarja_a_hallgato_socketet():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    c = socket.socket()                          # nem hallgató socket: marad
    try:
        with ProcessPoolExecutor(1, mp_context=mp.get_context("fork"), initializer=tp._munkas_init) as p:
            assert p.submit(_gyerek, s.fileno()).result() is False
            assert p.submit(_gyerek, c.fileno()).result() is True
        assert _gyerek(s.fileno())               # a szülőben nyitva marad
    finally:
        s.close()
        c.close()
