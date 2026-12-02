"""Terhelésmérés a naplóhoz (2026-12-02: „nagyon lassú, már a licit is”).

Minden döntéskérés (bid, play, plan, step) a saját szálán fut. Itt mérjük, mennyi
ideig dolgozott valóban (a szál CPU-ideje), és mennyit várt (a falióra mínusz a CPU) —
például a Python GIL-re, amíg más kérés (pl. egy tervezés) számol. A naplósorba kerül
„load” néven:

- `wall_ms`, `cpu_ms`: a kérés falióra- és saját CPU-ideje eddig;
- `inflight_start`, `inflight_max`: hány kérés futott típusonként a kezdetkor, és
  legfeljebb egyszerre a kérés alatt (ő maga is benne van);
- `loadavg1`, `cpus`: a gép terhelése (1 perces átlag) és a processzormagok száma —
  ha a gépen más is fut (pl. a MohaBridzs szerver vagy az adatbázis), ez mutatja.

Ha a `wall_ms` sokkal nagyobb, mint a `cpu_ms`, a kérés várt, nem számolt.
"""
from __future__ import annotations

import os
import threading
import time
from collections import Counter

_ZAR = threading.Lock()
_FUT: Counter = Counter()
_HELYI = threading.local()
_MERESEK: list = []            # a futó kérések mérései (az inflight_max frissítéséhez)


def kezd(tipus: str) -> None:
    with _ZAR:
        _FUT[tipus] += 1
        m = {"tipus": tipus, "t0": time.time(), "c0": time.thread_time(),
             "start": dict(_FUT), "max": sum(_FUT.values())}
        for x in _MERESEK:
            x["max"] = max(x["max"], sum(_FUT.values()))
        _MERESEK.append(m)
    _HELYI.m = m


def vege() -> None:
    m = getattr(_HELYI, "m", None)
    if m is None:
        return
    with _ZAR:
        _FUT[m["tipus"]] -= 1
        if _FUT[m["tipus"]] <= 0:
            del _FUT[m["tipus"]]
        try:
            _MERESEK.remove(m)
        except ValueError:
            pass
    _HELYI.m = None


def adat() -> dict | None:
    """A folyó kérés terhelési adatai (a naplóhoz); None, ha nincs mérés."""
    m = getattr(_HELYI, "m", None)
    if m is None:
        return None
    try:
        la = round(os.getloadavg()[0], 2)
    except OSError:
        la = None
    return {"wall_ms": int((time.time() - m["t0"]) * 1000),
            "cpu_ms": int((time.thread_time() - m["c0"]) * 1000),
            "inflight_start": m["start"], "inflight_max": m["max"],
            "loadavg1": la, "cpus": os.cpu_count()}


def mert(tipus: str, fv, *a, **kw):
    """`fv(*a, **kw)` futtatása méréssel (a szálkészletben ezt adjuk át)."""
    kezd(tipus)
    try:
        return fv(*a, **kw)
    finally:
        vege()


def allapot() -> dict:
    with _ZAR:
        return {"inflight": dict(_FUT)}
