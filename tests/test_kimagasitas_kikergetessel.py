"""KIMAGASITAS_KIKERGETESSEL (a szerkesztő, 2026-12-06, az 56. tábla): ha egy színben ütést adunk
ki, és a védőknél a legfelső lapunk fölött van lap, a kiadás a kikergető lappal megy, nem
kicsivel — a kicsi egy olcsó ütést ad, a felső lapjuk is kint marad, és a kint lévő magas
aduval a védő a magas lapunk előtt lehívhatja.

Saját leosztás: az 56. tábla színcserével (♠↔♣; ♥ adu, 4♥ Dél). Hat ütés után Észak hív:
Észak ♥87 ♦KD1094, Dél ♣K8 ♥B1093 ♦6; kint a ♥K (magas adu) és az ♦Á, ♦B. A ♦4-gyel
(eddig) 9 ütés, a ♦D-vel (vagy ♦K, ♦10, ♦9) 10 (DD)."""
from kibic.motor import tervkonyvelo as tk
from kibic.szolgaltatas import tervmuhely as tm

CSERE = {"S": "C", "C": "S", "H": "H", "D": "D"}


def _l(x: str) -> str:
    return CSERE[x[0]] + x[1:]


def _keres() -> dict:
    lapok = "WCT NCK EC7 SC5 NH4 EH2 SHA WH5 SCA WC8 NC6 EC4 SCQ WC9 NS6 EC2 " \
            "SCJ WHQ NSJ EC3 WS3 NH6 ES2 SSQ".split()
    play = [{"seat": x[0], "card": _l(x[1:])} for x in lapok]
    gyoztes = "NSSSWNx"
    N = "H8 H7 DK DQ DT D9 D4".split()
    S = "SK S8 HJ HT H9 H3 D6".split()
    return {
        "protocol": "mohabridzs-ai/1.0", "test_mode": True, "request_id": "teszt-56",
        "decision": "play", "deadline_ms": 60000,
        "game": {"scoring": "IMP", "match_id": "teszt", "state_version": 1, "round_number": 1,
                 "board_number": 1, "table_index": 0, "vulnerability": "none",
                 "systems": {"NS": "MOHA_STAND_ELV", "EW": "MOHA_STAND_ELV"}},
        "actor": {"player_index": 1, "seat": "S", "acting_for_seat": "N", "is_declarer": True,
                  "controls_dummy": True},
        "state": {"phase": "play", "dealer": "S", "current_seat": "N",
                  "contract": {"level": 4, "strain": "H", "multiplier": 1},
                  "declarer": "S", "dummy": "N",
                  "visible_hands": {"N": [_l(x) for x in N], "S": [_l(x) for x in S]},
                  "current_trick": [],
                  "completed_tricks": [{"cards": play[i:i + 4], "winner": gyoztes[i // 4]}
                                       for i in range(0, 24, 4)],
                  "ns_tricks": 5},
        "history": {"auction": [], "play": play},
        "legal_actions": {"cards": [_l(x) for x in N]},
    }


def test_kiadas_a_kikergeto_lappal(monkeypatch, tmp_path):
    monkeypatch.setattr(tm, "TAR", tmp_path)
    v = tm.step_valasz(_keres())
    assert v["action"]["card"] in ("DK", "DQ", "DT", "D9"), v["summary"]


def test_kikergeto_lap():
    """A segédfüggvény: ♦KD1094 / ♦6, kint ♦ÁB8753 — a ♦D; ♦K4 / ♦6, kint az ♦Á: nincs
    (a kikergetés után nem marad nyerő)."""
    from kibic.domain import Lap
    from kibic.motor import tervjatszo as tj

    def lapok(s):
        return {Lap.parse(x) for x in s.split()}
    kint = "DA DJ D8 D7 D5 D3 D2 SA S9 S7 S5 S4 ST HK"
    j = tj.Jatek({"N": lapok("DK DQ DT D9 D4 H8 H7"), "S": lapok("D6 HJ HT H9 H3 CK C8"),
                  "E": lapok("DA DJ D8 D7 D5 D3 D2"), "W": lapok("SA S9 S7 S5 S4 ST HK")},
                 "S", "H", [], tj.Terv(()))
    v = tk.Vegrehajto.__new__(tk.Vegrehajto)
    v.j, v.adu = j, "H"
    assert str(v._kikergeto("N", "D")) == "DQ"
    # ha a terv a színből több ütést vár, mint amennyi nyerő a kikergetés után marad
    # (♦KD: az ♦Á után egy), nincs kikergetés
    from types import SimpleNamespace as NS
    v.egysegek = [NS(el=True, p=NS(szin="D", szerepek={"k": 3}))]
    assert v._kikergeto("N", "D") is None
    v.egysegek = [NS(el=True, p=NS(szin="D", szerepek={"k": 1}))]
    assert str(v._kikergeto("N", "D")) == "DQ"
    v.egysegek = []
    j2 = tj.Jatek({"N": lapok("DK D4 H8 H7 C2 C3 C4"), "S": lapok("D6 HJ HT H9 H3 CK C8"),
                   "E": lapok("DA DJ D8 D7 D5 D3 D2"), "W": lapok("SA S9 S7 S5 S4 ST HK")},
                  "S", "H", [], tj.Terv(()))
    v.j = j2
    assert v._kikergeto("N", "D") is None
