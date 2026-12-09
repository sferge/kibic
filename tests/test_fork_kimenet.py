"""FORK_KIMENET (2026-12-09, a 101. tábla): a forkolt munkás saját stdout/stderr-t kap
(a szülőtől örökölt zár foglalt lehet), és a pool lezárása nem vár a munkásokra."""
import multiprocessing as mp
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor

from kibic.motor import tervparhuzam as tp


def _kimenet_azonositok():
    return id(sys.stdout), id(sys.stderr)


def test_a_munkas_uj_kimenetet_kap():
    szulo = _kimenet_azonositok()
    pool = ProcessPoolExecutor(1, mp_context=mp.get_context("fork"), initializer=tp.fork_utan)
    try:
        gyerek = pool.submit(_kimenet_azonositok).result(timeout=30)
    finally:
        tp.lezar(pool)
    assert gyerek[0] != szulo[0] and gyerek[1] != szulo[1]


def _alszik(_):
    return 1


def test_fogott_stdout_zar_mellett_sem_akad_el():
    """A szülő egy szála a fork alatt fogja a stdout zárját: a munkás mégis lefut és
    kilép, a lezárás nem akad el."""
    zar = getattr(sys.stdout, "buffer", None)
    allj = threading.Event()

    def iro():
        while not allj.is_set():
            try:
                sys.stdout.write("")
                sys.stdout.flush()
            except Exception:              # noqa: BLE001
                pass

    t = threading.Thread(target=iro, daemon=True)
    t.start()
    try:
        t0 = time.time()
        for _ in range(5):
            pool = ProcessPoolExecutor(4, mp_context=mp.get_context("fork"), initializer=tp.fork_utan)
            try:
                assert sum(pool.map(_alszik, range(8))) == 8
            finally:
                tp.lezar(pool)
        assert time.time() - t0 < 60
    finally:
        allj.set()
        t.join(timeout=5)
    assert zar is None or zar is getattr(sys.stdout, "buffer", None)
