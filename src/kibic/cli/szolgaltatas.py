"""A kibic szolgáltatás indítása kapcsolókkal (2026-12-02).

    python -m kibic.cli.szolgaltatas --port 9050 --play-terv be

Ugyanaz, mint az `uvicorn kibic.szolgaltatas.api:app --host 0.0.0.0 --port 9050`, de a
kapcsolókat parancssorból is meg lehet adni. Ami nincs megadva, az a környezeti
változóból jön (az .env-ből vagy a shellből).

    --play-terv be|ki   KIBIC_PLAY_TERVMUHELY: a /play felvevői lapja a tervműhely terve
                        szerint (mint a /step; a terv a tervműhely tárába kerül)
    --regi-tervezo be|ki
                        KIBIC_TERVEZO: a régi felvevő tervező (tervdontes) minden
                        profilnál; „ki” esetén a KIBIC_TERVEZO_PROFILOK is üres lesz
    --elso-terv-s N     KIBIC_TERV_ELSO_MAX_S: az indulás utáni első felvevői döntésnél a
                        terv legfeljebb N mp-ig tarthat (az MB „még dolgozom” türelmi ideje
                        mellett, 3 perces felső határig; 0 = ki)
    --reload            fejlesztéshez (éles játékhoz nem ajánlott)
"""
from __future__ import annotations

import argparse
import os


def _be(x: str) -> bool:
    return x.strip().lower() in ("1", "be", "igen", "on", "true")


def main(argv=None) -> None:
    a = argparse.ArgumentParser(description="A kibic szolgáltatás indítása")
    a.add_argument("--host", default="0.0.0.0")
    a.add_argument("--port", type=int, default=9050)
    a.add_argument("--play-terv", choices=["be", "ki"], default=None)
    a.add_argument("--regi-tervezo", choices=["be", "ki"], default=None)
    a.add_argument("--elso-terv-s", type=float, default=None)
    a.add_argument("--reload", action="store_true")
    m = a.parse_args(argv)
    os.environ["KIBIC_PORT"] = str(m.port)      # TAR_PORT: a {port} az útvonalakban
    if m.play_terv is not None:
        os.environ["KIBIC_PLAY_TERVMUHELY"] = "1" if _be(m.play_terv) else "0"
    if m.regi_tervezo is not None:
        os.environ["KIBIC_TERVEZO"] = "1" if _be(m.regi_tervezo) else "0"
        if not _be(m.regi_tervezo):
            os.environ["KIBIC_TERVEZO_PROFILOK"] = ""
    if m.elso_terv_s is not None:
        os.environ["KIBIC_TERV_ELSO_MAX_S"] = str(m.elso_terv_s)
    print(f"kibic: első terv legfeljebb {os.getenv('KIBIC_TERV_ELSO_MAX_S', '0')} mp", flush=True)
    print(f"kibic: port {m.port}; /play tervműhely: "
          f"{'BE' if _be(os.getenv('KIBIC_PLAY_TERVMUHELY', '0')) else 'ki'}; régi tervező: "
          f"{'BE' if _be(os.getenv('KIBIC_TERVEZO', '0')) else 'ki'}"
          f" (profilok: {os.getenv('KIBIC_TERVEZO_PROFILOK', '') or '—'})", flush=True)
    from .. import env as _env
    print(f"kibic: tervtár {_env.ut(os.getenv('KIBIC_TERVMUHELY_TAR')) or '~/.cache/kibic/tervmuhely'}; "
          f"átjáró napló {_env.ut(os.getenv('KIBIC_ATJARO_NAPLO')) or '—'}", flush=True)
    import uvicorn
    uvicorn.run("kibic.szolgaltatas.api:app", host=m.host, port=m.port, reload=m.reload)


if __name__ == "__main__":
    main()
