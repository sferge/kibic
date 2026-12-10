"""TAR_PORT (2026-12-10): a {port} az útvonal-beállításokban."""
import os
import sys

from kibic import env


def test_port_a_kibic_portbol(monkeypatch):
    monkeypatch.setenv("KIBIC_PORT", "9051")
    assert env.ut("~/x/{port}/terv") == os.path.expanduser("~/x/9051/terv")


def test_port_a_parancssorbol(monkeypatch):
    monkeypatch.delenv("KIBIC_PORT", raising=False)
    monkeypatch.setattr(sys, "argv", ["uvicorn", "kibic.szolgaltatas.api:app", "--port", "9050"])
    assert env.ut("/t/{port}") == "/t/9050"
    monkeypatch.setattr(sys, "argv", ["uvicorn", "--port=9052"])
    assert env.ut("/t/{port}") == "/t/9052"


def test_port_nelkul_alap(monkeypatch):
    monkeypatch.delenv("KIBIC_PORT", raising=False)
    monkeypatch.setattr(sys, "argv", ["pytest"])
    assert env.ut("/t/{port}") == "/t/alap"
    assert env.ut(None) is None and env.ut("") == ""


def test_valtozo_es_tilde(monkeypatch):
    monkeypatch.setenv("KIBIC_PORT", "1")
    monkeypatch.setenv("VALAMI", "v")
    assert env.ut("$VALAMI/{port}") == "v/1"
