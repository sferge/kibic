"""
Egyszínű elemző — a színkezelés taktikai szintje (2026-10-31, Felvevő tervjáték).

Egy színben a két kezünk lapjai és a kint lévő lapok alapján minden k-ra
kiszámolja: melyik kezelés hozza a legnagyobb eséllyel legalább k ütést (a szín
lapjaival), legfeljebb m vesztett ütéssel és legfeljebb R lopással; és a
választott kezelés mellett, hogy a védők mely lehetséges lapjaival sikerül (ez a
tervező `siker` feltétele, osztályonként arányos súllyal).

A modell (a szokásos egyszínű elemzés):
  - a felvevő oldal minden ütés elején bármelyik kezéből hívhat, amelyikben van
    lap a színből (korlátlan átmenet — az átmeneteket a tervező könyveli);
  - a színhiányos kezünk lophat (ha van még lopása): a lopott ütés nem a szín
    ütése és nem vesztés (pl. a lopásos kimagasítás köre); a védők nem lopnak
    (az ELLOPÁS a tervező általános szabálya);
  - a felvevő döntései CSAK a látott lapokon múlnak: a lehetséges védőlapok
    halmazán (információs halmaz) választ, a megfigyelt lapok szerint ágazva;
  - a védők a felvevő célja ellen játszanak, mindent látva; az egyformán jó lapjaik
    közül azt teszik, amelyet a lehetséges tartások közül a legtöbben (súly szerint)
    tehetnek — nem adnak ingyen információt (REJTOZKODO_VEDO, 2026-11-21);
  - a védők lapjainak súlya a szabad helyekből (alapból 13–13, a priori).

A lapok rangszámok (A=14 … 2=2); a lopás lapja LOP.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from itertools import combinations
from math import comb

RANG = {c: 14 - i for i, c in enumerate("AKQJT98765432")}
JEL = {v: k for k, v in RANG.items()}
LOP = 100                     # a lopás „lapja”: minden színlapot üt
MI = ("X", "Y")


def rangok(s: str) -> frozenset[int]:
    return frozenset(RANG[c] for c in s.upper() if c in RANG)


def jel(lapok) -> str:
    return "".join(JEL[r] for r in sorted(lapok, reverse=True)) or "–"


def _lapjel(c) -> str:
    return "lop" if c == LOP else ("–" if c is None else JEL[c])


# Ülésrend: X, V1 (X bal keze), Y, V2 (Y bal keze).
SORREND = {"X": ("X", "V1", "Y", "V2"), "Y": ("Y", "V2", "X", "V1")}


def _gyoztes(utes) -> str:
    return max((u for u in utes if u[1] is not None), key=lambda u: u[1])[0]


def _kepviselok(lapok, ellen) -> list[int]:
    """Egyenértékű lapok közül a legkisebb (két lap egyenértékű, ha az ellenfél
    egyetlen lapja sincs köztük)."""
    ki, elozo = [], None
    for r in sorted(lapok):
        if elozo is not None and not any(elozo < e < r for e in ellen):
            elozo = r
            continue
        ki.append(r)
        elozo = r
    return ki


def _lehetosegek(kezek: dict, u: str, lop: dict, hivo_szin: bool = True) -> list:
    """A soron lévő kéz választható lapjai (követés; a mi színhiányos kezünk lophat)."""
    lapok = kezek[u]
    if lapok:
        ellen = (kezek["V1"] | kezek["V2"]) if u in MI else (kezek["X"] | kezek["Y"])
        return _kepviselok(lapok, ellen)
    if u in MI and lop.get(u, 0) > 0:
        return [None, LOP]
    return [None]


def _utes_vege(kezek: dict, lop: dict, utes) -> tuple[dict, dict, bool, bool]:
    """(új kezek, új lopások, a mi ütésünk-e, szín-ütés-e)."""
    uj = {k: v - {l for u, l in utes if u == k and l not in (None, LOP)} for k, v in kezek.items()}
    uj_lop = dict(lop)
    for u, l in utes:
        if l == LOP:
            uj_lop[u] -= 1
    gy = _gyoztes(utes)
    mienk = gy in MI
    lopott = any(l == LOP for _, l in utes)
    return uj, uj_lop, mienk, mienk and not lopott


# --- 1. A mindent látó játék (a védők döntéseihez) -----------------------------------

@lru_cache(maxsize=None)
def dd_cel(X, Y, V1, V2, rx: int, ry: int, k: int, m: int) -> int:
    """1, ha a mindent látó felvevő legalább k szín-ütést visz legfeljebb m
    vesztéssel (a cél elérése után a színt nem kell tovább játszani)."""
    if m < 0:
        return 0
    if k <= 0:
        return 1
    if max(len(X), len(Y)) < k:
        return 0
    if not V1 and not V2:
        return 1
    for hivo in MI:
        if not (X if hivo == "X" else Y):
            continue
        for c in _kepviselok(X if hivo == "X" else Y, V1 | V2):
            if _cel_rek(X, Y, V1, V2, rx, ry, SORREND[hivo], ((hivo, c),), k, m):
                return 1
    return 0


@lru_cache(maxsize=None)
def _cel_rek(X, Y, V1, V2, rx, ry, sorrend, utes, k, m) -> int:
    kezek = {"X": X, "Y": Y, "V1": V1, "V2": V2}
    lop = {"X": rx, "Y": ry}
    if len(utes) == 4:
        uj, ul, mienk, szin = _utes_vege(kezek, lop, utes)
        return dd_cel(uj["X"], uj["Y"], uj["V1"], uj["V2"], ul["X"], ul["Y"],
                      k - (1 if szin else 0), m - (0 if mienk else 1))
    u = sorrend[len(utes)]
    vals = [_cel_rek(X, Y, V1, V2, rx, ry, sorrend, utes + ((u, c),), k, m)
            for c in _lehetosegek(kezek, u, lop)]
    return max(vals) if u in MI else min(vals)


@lru_cache(maxsize=None)
def dd(X, Y, V1, V2, rx: int, ry: int) -> int:
    """A mindent látó felvevő szín-ütései (a védők döntéseinek másodlagos mércéje)."""
    if not X and not Y:
        return 0
    if not V1 and not V2:
        return max(len(X), len(Y))
    legjobb = 0
    for hivo in MI:
        h = X if hivo == "X" else Y
        for c in (_kepviselok(h, V1 | V2) if h else []):
            legjobb = max(legjobb, _dd_rek(X, Y, V1, V2, rx, ry, SORREND[hivo], ((hivo, c),)))
    return legjobb


@lru_cache(maxsize=None)
def _dd_rek(X, Y, V1, V2, rx, ry, sorrend, utes) -> int:
    kezek = {"X": X, "Y": Y, "V1": V1, "V2": V2}
    lop = {"X": rx, "Y": ry}
    if len(utes) == 4:
        uj, ul, mienk, szin = _utes_vege(kezek, lop, utes)
        return (1 if szin else 0) + dd(uj["X"], uj["Y"], uj["V1"], uj["V2"], ul["X"], ul["Y"])
    u = sorrend[len(utes)]
    vals = [_dd_rek(X, Y, V1, V2, rx, ry, sorrend, utes + ((u, c),))
            for c in _lehetosegek(kezek, u, lop)]
    return max(vals) if u in MI else min(vals)


def vedo_lapok(kezek: dict, lop: dict, sorrend, utes, k: int, m: int) -> tuple:
    """A soron lévő védő célszerű lapjai: a felvevő célja ellen egyformán jók (a
    mindent látó felvevő elleni cél és vesztésszám szerint). Az első a modell
    választása (egyenlőségnél a DD-ütés ellen, aztán a legkisebb lap)."""
    u = sorrend[len(utes)]
    if not kezek[u]:
        return (None,)
    X, Y, V1, V2 = kezek["X"], kezek["Y"], kezek["V1"], kezek["V2"]
    ertek = []
    for c in sorted(kezek[u]):
        uj = tuple(utes) + ((u, c),)
        cel = _cel_rek(X, Y, V1, V2, lop["X"], lop["Y"], tuple(sorrend), uj, k, m)
        # ha a cél szempontjából mindegy: a mindent látó felvevőt minél több vesztésre kényszeríti
        min_veszt = next((mm for mm in range(0, min(m, 13) + 1)
                          if _cel_rek(X, Y, V1, V2, lop["X"], lop["Y"], tuple(sorrend), uj, k, mm)), 99) \
            if cel else 99
        v = (cel, -min_veszt,
             # a negyedik kéz elviszi az ütést, ha teheti (és a fentiek szerint mindegy)
             0 if len(uj) == 4 and _biztos_viszi(kezek, lop, sorrend, uj) else 1,
             _dd_rek(X, Y, V1, V2, lop["X"], lop["Y"], tuple(sorrend), uj))
        ertek.append((v, c))
    legjobb = min(ertek)
    egyenlo = [c for v, c in ertek if v[:2] == legjobb[0][:2] and c != legjobb[1]]
    return (legjobb[1],) + tuple(egyenlo)


def vedo_lap(kezek: dict, lop: dict, sorrend, utes, k: int, m: int):
    """A soron lévő védő lapja: a felvevő célja ellen; egyenlőségnél a DD-ütés
    ellen; aztán a legkisebb lap."""
    return vedo_lapok(kezek, lop, sorrend, utes, k, m)[0]


# REJTOZKODO_VEDO (a szerkesztő, 2026-11-21, BM A-11): a védő az egyformán jó lapjai
# közül nem ad ingyen információt. A determinisztikus választás (mindig a legkisebb)
# elárulná a tartást: ♦DB2 / ♦K9876 mellett a ♦B-re Nyugat ♦Á10-ből a 10-est, szingli
# ászból az ászt tenné — a valódi védő ♦Á10-ből is az ászt teszi. A védő azt a lapot
# választja, amelyet a lehetséges tartások közül a legtöbben (súly szerint) tehetnek:
# így a felvevő információs halmazai nem esnek szét a modell kedvéért.
REJTOZKODO_VEDO = True


# RELEVANS_LAPOK (a szerkesztő, 2026-11-22, BM A-11): csak a releváns lapokat
# különböztetjük meg. A védő két lapja egyforma, ha nincs köztük saját lapunk (♦DB2 /
# ♦K9876 mellett a ♦5, ♦4, ♦3 egyaránt „x”: csak a darabszámuk számít). A felvevő a
# védők lapjaiból csak az osztályt látja: egy lement x csak annyit mond, hogy annál a
# védőnél volt egy x — a címletből nem következtethet (eddig a gépi védő szabályszerű
# kislap-választásából a felvevő „kiolvasta” a többi lap helyét). Az osztályok a mi
# lapjainkhoz mérten játék közben összeolvadnak (ha a köztük lévő lapunk lement).
RELEVANS_LAPOK = True

# MINDEN_VEDOLAP (a szerkesztő, 2026-11-22): a védőkről nem teszünk fel semmit — nincs
# ütéskényszer, nincs „logikus” vagy következetes lapválasztás. A védő bármelyik lapját
# teheti (osztályonként egy ágat számolunk); egy elosztás csak akkor siker, ha a vonal a
# védők minden lehetséges játéka ellen teljesít. A felvevő minden ágban külön dönt.
MINDEN_VEDOLAP = True

# HALOTT_TARTAS (2026-11-23, MB 49): a MINDEN_VEDOLAP mellett egy tartás csak akkor siker,
# ha a védők minden játéka ellen az; ha egy ágban már elbukott (♠AKJ109 / ♠32, Nyugat
# ♠Dxx-ból üt a 9-re), a testvérágban (Nyugat kiengedte a 9-et) a döntés nem áldozhat érte
# egy élő tartást (Kelet ♠D876: a második impassz). Az ágakat méret szerint számoljuk (a
# kisebb előbb: ott a tartás sorsa kényszerűbb), és a már elbukott tartások a további
# ágakban nem számítanak.
HALOTT_TARTAS = __import__("os").getenv("KIBIC_K_HALOTT_TARTAS", "1") != "0"

# A döntők (a szerkesztő, 2026-11-24): egyenlő esélynél előbb az a vonal, amelyik kudarc
# esetén a veszélytelen kéz felé ad ki (KERULENDO_KEZ), aztán a takarékos (TAKAREKOS: kevesebb
# átmenet; a deblokk ilyenkor nem kérdés — ha egy magas lapot el kell tüntetni, az esély
# különbözik).
KERULENDO_KEZ = __import__("os").getenv("KIBIC_K_KERULENDO_KEZ", "1") != "0"
# ELZARAS (a szerkesztő, 2026-12-19, 4B01 #11): ha van elzárandó védő, a „közel azonos”
# esélyű vonalak közül is az megy, amelyiknél ő nem kerül ütésbe — a sáv a teljes súly
# ELZARAS_SAV része (alapból 10 százalékpont). 0: csak a pontosan egyenlők közül.
ELZARAS = __import__("os").getenv("KIBIC_K_ELZARAS", "1") != "0"
ELZARAS_SAV = float(__import__("os").getenv("KIBIC_ELZARAS_SAV", "0.10"))
# OLCSO_KUDARC (a szerkesztő, 2026-11-24, BM A-11, a valódi lapokkal): egyenlő esélynél az a
# vonal, amelyben kudarc esetén nem adunk ki ütést — „a nagy lap felé hívás (szöktetés) több
# esélyt ad a spórolásra, mint a lehívása (áldozat): szöktetésnél nem az ellenfél dönt a
# beütésről”. ♦DB2 / ♦K9876, a ♦B már ütött: a ♦D lehívását Kelet ♦ÁT5-ből üti (egy kiadás,
# a keret elfogy); kis káró a D felé: ha Kelet kicsit tesz, a D üt, és nem adtunk ki semmit —
# a második esély (a treff a veszélytelen kéz felé) megmarad.
OLCSO_KUDARC = __import__("os").getenv("KIBIC_K_OLCSO_KUDARC", "1") != "0"
TAKAREKOS = __import__("os").getenv("KIBIC_K_TAKAREKOS", "1") != "0"


# VESZELYES_KEZ (a szerkesztő, 2026-11-24, BM A-11): a vesztéskeret védőnként más. Egy
# védő veszélyes, ha ütésbe kerülve olyan hívása van, ami az ellenvonalnak plusz ütést hoz
# (a kereten túl lehív, átimpasszolja a figuránkat …): neki a színben kevesebbet (akár
# semmit) adhatunk ki, a veszélytelen védőnek a teljes keretet. A keret ekkor egy hármas:
# (összes, V1, V2) — mindhárom a még megengedett vesztések száma; a régi egész szám az
# „egyforma” keret. A ♦Á Keletnél (Nyugat kimutatott): 4 treffütés legfeljebb 1
# vesztéssel, de csak Nyugat felé — kis treff a ♣10-re, 100%.

def keret_negativ(m) -> bool:
    return m < 0 if isinstance(m, int) else min(m) < 0


def keret_ossz(m) -> int:
    return m if isinstance(m, int) else m[0]


def keret_vesztes(m, gy: str):
    """A keret egy vesztés után; `gy` az ütést vivő védő ("V1"/"V2")."""
    if isinstance(m, int):
        return m - 1
    return (m[0] - 1, m[1] - (1 if gy == "V1" else 0), m[2] - (1 if gy == "V2" else 0))


def keret_szukit(m, vedo: str, n: int):
    """A keret, ha `vedo` felé legfeljebb n vesztés mehet."""
    t, a, b = (m, m, m) if isinstance(m, int) else m
    return (t, min(a, n), b) if vedo == "V1" else (t, a, min(b, n))


def _halottak(idx, agak) -> set:
    """Az ágakban elbukott tartások (az `idx` elemei)."""
    ki = set()
    for js, siker in agak:
        for j in js:
            if idx[j] not in siker:
                ki.add(idx[j])
    return ki


def _agak(kez: frozenset, mi: frozenset) -> dict:
    """A védő lehetséges lapjai osztályonként (osztály → a legkisebb ilyen lap);
    színhiánynál {None: None}."""
    if not kez:
        return {None: None}
    ki: dict = {}
    for l in sorted(kez):
        ki.setdefault(osztaly(l, mi), l)
    return ki


def osztaly(c, mi: frozenset):
    """A védőlap osztálya: hány saját lapunk nagyobb nála (None, lopás: önmaga)."""
    if not RELEVANS_LAPOK or c is None or c == LOP:
        return c
    return ("x", sum(1 for l in mi if l > c))


def vedo_csoportok(opciok: list, sulyok: list, kulcs=lambda c: c) -> list:
    """`opciok[j]`: a j. tartás célszerű lapjai (az első a modell választása);
    visszaadja tartásonként a választott lapot. A népszerűség a lap osztálya szerint
    (`kulcs`) számít."""
    if not REJTOZKODO_VEDO:
        return [o[0] for o in opciok]
    nep: dict = {}
    for o, w in zip(opciok, sulyok):
        for q in {kulcs(c) for c in o}:
            nep[q] = nep.get(q, 0.0) + w
    return [o[0] if len(o) == 1 else max(o, key=lambda c: (nep[kulcs(c)], c == o[0])) for o in opciok]


def _biztos_viszi(kezek: dict, lop: dict, sorrend, utes) -> bool:
    """A védők viszik-e biztosan ezt az ütést (a még hátralévő kezünk sem üti)?"""
    gy = _gyoztes(list(utes))
    if gy in MI:
        return False
    legn = max(l for _, l in utes if l is not None)
    for u in sorrend[len(utes):]:
        if u in MI:
            if any(l > legn for l in kezek[u]) or (not kezek[u] and lop.get(u, 0) > 0):
                return False
    return True


# --- 2. A felvevő a látott lapokon (információs halmaz) ------------------------------

@dataclass(frozen=True)
class Feladat:
    X: frozenset            # az egyik kezünk (a felvevő) lapjai a színben
    Y: frozenset            # a másik kezünk (az asztal) lapjai
    kint: frozenset         # a kint lévő lapok
    ures1: int = 13         # V1 (X bal keze) szabad helyei
    ures2: int = 13         # V2 (Y bal keze) szabad helyei
    lop_x: int = 0          # ennyiszer lophat X (ha színhiányos)
    lop_y: int = 0
    atm_x: int | None = None   # átmenetek X-be más színekben (None: korlátlan)
    atm_y: int | None = None
    hivas: str | None = None   # ki van hívásban az elején ("X"/"Y"; None: mindegy)
    adu: bool = False          # aduszín: a maradékot végigjátsszuk (a kis adu is üt)
    kerul: str | None = None   # KERULENDO_KEZ: egyenlő esélynél e védő („V1”/„V2”) felé ne adjunk ki

    def tartasok(self) -> list[tuple[frozenset, frozenset, int]]:
        """(V1 lapjai, V2 lapjai, súly) minden lehetséges elosztásra."""
        n = len(self.kint)
        egyeb = self.ures1 + self.ures2 - n
        ki = []
        for k in range(n + 1):
            w = comb(egyeb, self.ures1 - k) if 0 <= self.ures1 - k <= egyeb else 0
            if not w:
                continue
            for v1 in combinations(sorted(self.kint), k):
                v1 = frozenset(v1)
                ki.append((v1, self.kint - v1, w))
        return ki


@dataclass(frozen=True)
class Kimenet:
    """Egy tartásra a választott kezelés eredménye (a szín végéig)."""
    utes: int               # szín-ütések
    vesztes: int            # vesztett ütések
    lopas: int              # felhasznált lopások
    atm_x: int              # felhasznált átmenetek X-be
    atm_y: int
    vesztes1: int = 0       # ebből V1 vitte
    vesztes2: int = 0


# egy elemző legfeljebb ennyi állapotot jegyez meg (memóriakeret); fölötte az új állapot kudarc
MEMO_MAX = int(__import__("os").getenv("KIBIC_ELEMZO_MEMO_MAX", "1000000"))


class Elemzo:
    """Az információs halmazokon számoló felvevő. Állapot: a két kezünk lapjai,
    a lopások, az átmenetek, ki van hívásban; a még lehetséges tartások és a
    védők eddig lejátszott lapjai. Átmenetkorlát mellett ha a védő viszi az
    ütést, ő hív: a következő hívásunk bármelyik kezünkből egy átmenetet visz."""

    def __init__(self, f: Feladat):
        self.f = f
        self.tart = f.tartasok()
        self.W = sum(w for _, _, w in self.tart)
        self._memo: dict = {}
        self.dontes: dict = {}
        self.harmadik: dict = {}
        self.korlatos = f.atm_x is not None or f.atm_y is not None
        self.tullepes = False

    def _kezdo(self):
        idx = tuple(range(len(self.tart)))
        ures = tuple(frozenset() for _ in idx)
        bx = self.f.atm_x if self.f.atm_x is not None else 99
        by = self.f.atm_y if self.f.atm_y is not None else 99
        return idx, ures, bx, by, (self.f.hivas if self.korlatos else None)

    def megold(self, k: int, m: int = 99) -> tuple[float, frozenset, str]:
        """(P(legalább k szín-ütés, legfeljebb m vesztés), a sikeres tartások
        indexei, az első lépés leírása)."""
        idx, ures, bx, by, h0 = self._kezdo()
        legjobb = None
        # a felvevő kevesebb lopással is beérheti (a védők modellje a lopásszámtól
        # függ, ezért az eredmény nem magától monoton): a legjobb lopásszám
        for rx in range(self.f.lop_x + 1):
            for ry in range(self.f.lop_y + 1):
                allapot = (self.f.X, self.f.Y, rx, ry, bx, by, h0)
                w, sikeres = self._ertek(allapot, idx, ures, ures, k, m)
                if legjobb is None or w > legjobb[0] + 1e-9:
                    legjobb = (w, sikeres, allapot)
        w, sikeres, allapot = legjobb
        self.legjobb_allapot = allapot
        kulcs = (allapot, idx, ures, ures, k, m)
        leiras = self._leiras(kulcs) + (f" (lopás: {allapot[2] + allapot[3]})" if allapot[2] + allapot[3] else "")
        return w / self.W, sikeres, leiras

    def esely(self, k: int, m: int = 99) -> tuple[float, str]:
        p, _, l = self.megold(k, m)
        return p, l

    def _leiras(self, kulcs) -> str:
        akc = self.dontes.get(kulcs)
        if akc is None:
            return "—"
        hivo, c = akc
        s = f"{'felvevő' if hivo == 'X' else 'asztal'} hív: {_lapjel(c)}"
        jel2 = [(l2, c3) for (kk, h, cc, l2), c3 in self.harmadik.items() if kk == kulcs and (h, cc) == akc]
        if jel2:
            l2, c3 = min(jel2, key=lambda x: (x[0] is None, str(x[0])))
            if c3 is not None:
                s += f", ha a 2. kéz kicsit tesz: {_lapjel(c3)}"
        return s

    # -- a lehetséges hívások egy állapotban --
    def _hivasok(self, allapot, kint_most):
        X, Y, rx, ry, bx, by, hol = allapot
        ki = []
        for hivo in MI:
            h = X if hivo == "X" else Y
            if not h:
                continue
            nbx, nby = bx, by
            if hol is not None and hol != hivo:
                if hivo == "X":
                    if bx <= 0:
                        continue
                    nbx -= 1
                else:
                    if by <= 0:
                        continue
                    nby -= 1
            for c in _kepviselok(h, kint_most):
                ki.append((hivo, c, nbx, nby))
        return ki

    def _ertek(self, allapot, idx, lej1, lej2, k, m) -> tuple[float, frozenset]:
        X, Y = allapot[0], allapot[1]
        if keret_negativ(m):
            return 0.0, frozenset()
        if k <= 0:
            return float(sum(self.tart[i][2] for i in idx)), frozenset(idx)
        if max(len(X), len(Y)) < k:
            return 0.0, frozenset()
        kulcs = (allapot, idx, lej1, lej2, k, m)
        if kulcs in self._memo:
            return self._memo[kulcs]
        if len(self._memo) >= MEMO_MAX:
            # memóriakeret (2026-11-22): a túl nagy feladatban az új állapot kudarc —
            # alulbecslés, de nem fogy el a memória (4R01 #1: ♥ 3 ütés, 4+ GB)
            self.tullepes = True
            return 0.0, frozenset()
        maradek = [(self.tart[i][0] - lej1[j], self.tart[i][1] - lej2[j]) for j, i in enumerate(idx)]
        if all(not a and not b for a, b in maradek):
            # nincs több kint lap: a maradék nyerő — de átmenetkorlát mellett csak akkor
            # vihető haza, ha a hosszú kézbe el lehet jutni (BM A-2 #3: AK5432 / 76, két
            # lopás után a ♣54 az asztalon, és az asztalra nincs több átmenet)
            ok = True
            if self.korlatos and allapot[6] is not None:
                bx, by, hol = allapot[4], allapot[5], allapot[6]
                ok = (len(X) >= k and (hol == "X" or bx > 0)) or (len(Y) >= k and (hol == "Y" or by > 0))
            v = (float(sum(self.tart[i][2] for i in idx)), frozenset(idx)) if ok else (0.0, frozenset())
            self._memo[kulcs] = v
            return v
        kint_most = frozenset().union(*[a | b for a, b in maradek])
        legjobb, akc = (-1.0, frozenset()), None
        jeloltek = []
        for hivo, c, nbx, nby in self._hivasok(allapot, kint_most):
            v = self._utes(allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek, kulcs)
            jeloltek.append((v, hivo, c, nbx, nby))
            if v[0] > legjobb[0]:
                legjobb, akc = v, (hivo, c)
        if akc is not None and legjobb[0] > 0:
            legjobb, akc = self._donto(allapot, idx, lej1, lej2, k, m, maradek, jeloltek, legjobb, akc)
        if akc is None or legjobb[0] <= 0:
            # 2026-11-03: ha a látott lapokkal egyetlen még lehetséges tartáson sem érhető
            # el a cél, a felvevő abbahagyja a színt (nincs döntés: a kimenet itt véget ér,
            # a maradékból csak a biztos nyerők) — eddig az első (tetszőleges) hívást
            # játszotta tovább, és a próba-színek kudarca fölösleges vesztést hozott (a
            # tervező így nem folytathatta a következő technikával)
            legjobb, akc = (0.0, frozenset()), None
        self._memo[kulcs] = legjobb
        self.dontes[kulcs] = akc
        return legjobb

    def _donto(self, allapot, idx, lej1, lej2, k, m, maradek, jeloltek, legjobb, akc):
        """Egyenlő esélyű hívások közül (a szerkesztő, 2026-11-24): (2) KERULENDO_KEZ — amelyik
        akkor is teljesít, ha a kerülendő védő felé nem adunk ki (kudarc esetén a veszélytelen
        kéz kerül ütésbe; kétirányú impassz); (3) TAKAREKOS — amelyik kevesebb átmenetet
        fogyaszt (BM A-11: kicsi az asztalról a ♦B felé, nem a ♥Á-val a kézbe). Egyébként a
        régi sorrend (az első legjobb)."""
        kerul = self.f.kerul if KERULENDO_KEZ else None
        sav = ELZARAS_SAV * self.W if (ELZARAS and kerul) else 0.0
        egyenlo = [x for x in jeloltek if x[0][0] >= legjobb[0] - sav - 1e-9]
        if len(egyenlo) < 2:
            return legjobb, akc
        alt, olcso = {}, {}
        kulcs0 = (allapot, idx, lej1, lej2, k, m)

        def nyer(v, hivo, c, nbx, nby, D):
            d = frozenset()
            for q2, jl in self._utes_lapjai(allapot, idx, maradek, hivo, c, k, m).items():
                c3 = self.harmadik.get((kulcs0, hivo, c, q2))
                d |= self._c3_kerul(allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek,
                                    [j for j, _ in jl], dict(jl), c3, D)
            return d
        for v, hivo, c, nbx, nby in egyenlo:
            if OLCSO_KUDARC:
                # a kudarcos tartások, amelyekben ütést adunk ki
                d = nyer(v, hivo, c, nbx, nby, "*") - v[1]
                olcso[(hivo, c)] = sum(self.tart[i][2] for i in d)
            if kerul:
                d = nyer(v, hivo, c, nbx, nby, kerul)
                alt[(hivo, c)] = sum(self.tart[i][2] for i in d)
        takarekos = TAKAREKOS and self.korlatos
        sorszam = {(h, c): n for n, (_, h, c, _, _) in enumerate(jeloltek)}

        def kulcs(x):
            v, hivo, c, nbx, nby = x
            if sav > 0:
                # ELZARAS: a sávon belül előbb az elzárás, aztán az esély
                return (-alt.get((hivo, c), 0.0), v[0], -olcso.get((hivo, c), 0.0),
                        (nbx + nby) if takarekos else 0, -sorszam[(hivo, c)])
            return (-olcso.get((hivo, c), 0.0), -alt.get((hivo, c), 0.0), (nbx + nby) if takarekos else 0,
                    -sorszam[(hivo, c)])
        v, hivo, c, _, _ = max(egyenlo, key=kulcs)
        return v, (hivo, c)

    def olcso_valasztas(self, node, teljes) -> tuple | None:
        """OLCSO_KUDARC a végrehajtóban: a `node` (a tervezett tartásokon) egyenlő esélyű hívásai
        közül az, amelyikben a `teljes` csomópont (minden még lehetséges tartás) kudarcos
        tartásai közül a legkevesebbnél adunk ki ütést. None, ha nincs mit választani."""
        allapot, idx, lej1, lej2, k, m = node
        if not OLCSO_KUDARC or keret_negativ(m) or k <= 0 or not idx:
            return None
        self._ertek(*node)
        maradek = [(self.tart[i][0] - lej1[j], self.tart[i][1] - lej2[j]) for j, i in enumerate(idx)]
        kint_most = frozenset().union(*[a | b for a, b in maradek])
        jel = [(self._utes(allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek, node)[0], hivo, c, nbx, nby)
               for hivo, c, nbx, nby in self._hivasok(allapot, kint_most)]
        if not jel:
            return None
        best = max(w for w, *_ in jel)
        egyenlo = [x for x in jel if x[0] >= best - 1e-9 and best > 0]
        if len(egyenlo) < 2:
            return None
        allapot_t, idx_t, l1_t, l2_t, k_t, m_t = teljes
        _, sik_t = self._ertek(*teljes)
        maradek_t = [(self.tart[i][0] - l1_t[j], self.tart[i][1] - l2_t[j]) for j, i in enumerate(idx_t)]
        ert = []
        for n, (w, hivo, c, nbx, nby) in enumerate(egyenlo):
            v_t = self._utes(allapot_t, nbx, nby, idx_t, l1_t, l2_t, k_t, m_t, hivo, c, maradek_t, teljes)
            d = frozenset()
            for q2, jl in self._utes_lapjai(allapot_t, idx_t, maradek_t, hivo, c, k_t, m_t).items():
                c3 = self.harmadik.get((teljes, hivo, c, q2))
                d |= self._c3_kerul(allapot_t, nbx, nby, idx_t, l1_t, l2_t, k_t, m_t, hivo, c, maradek_t,
                                    [j for j, _ in jl], dict(jl), c3, "*")
            ert.append((-sum(self.tart[i][2] for i in d - v_t[1]), -n, (hivo, c)))
        if len({e_[0] for e_ in ert}) < 2:
            return None
        return max(ert)[2]

    def _utes_lapjai(self, allapot, idx, maradek, hivo, c, k, m):
        """A 2. kéz lapja tartásonként → csoportok."""
        X, Y, rx, ry = allapot[:4]
        sorrend = SORREND[hivo]
        lop = {"X": rx, "Y": ry}
        opc = []
        for j, i in enumerate(idx):
            if MINDEN_VEDOLAP:
                break
            v1, v2 = maradek[j]
            kezek = {"X": X, "Y": Y, "V1": v1, "V2": v2}
            opc.append(vedo_lapok(kezek, lop, sorrend, [(hivo, c)], k, keret_ossz(m)))
        mi = X | Y
        csop2: dict = {}
        if MINDEN_VEDOLAP:
            masodik = sorrend[1]
            for j in range(len(idx)):
                kez = maradek[j][0] if masodik == "V1" else maradek[j][1]
                for q, l in _agak(kez, mi).items():
                    csop2.setdefault(q, []).append((j, l))
            return csop2
        kul = lambda c: osztaly(c, mi)              # noqa: E731
        for j, l2 in enumerate(vedo_csoportok(opc, [self.tart[i][2] for i in idx], kul)):
            csop2.setdefault(kul(l2), []).append((j, l2))
        return csop2

    def _utes(self, allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek, kulcs):
        X, Y, rx, ry, bx, by, hol = allapot
        sorrend = SORREND[hivo]
        lop = {"X": rx, "Y": ry}
        harmadik = sorrend[2]
        csop2 = list(self._utes_lapjai(allapot, idx, maradek, hivo, c, k, m).items())
        if HALOTT_TARTAS:
            csop2.sort(key=lambda x: len(x[1]))       # a kisebb ágak előbb (lásd HALOTT_TARTAS)
        halott: set = set()
        agak, c3k = [], {}
        for q2, jl in csop2:
            js = [j for j, _ in jl if idx[j] not in halott]
            if not js:
                agak.append(([j for j, _ in jl], frozenset()))
                continue
            legjobb, c3_best = self._harmadik_csoport(allapot, nbx, nby, idx, lej1, lej2, k, m,
                                                      hivo, c, maradek, js, dict(jl))
            c3k[q2] = c3_best
            agak.append(([j for j, _ in jl], legjobb[1]))
            if HALOTT_TARTAS:
                halott |= _halottak(idx, agak[-1:])
        for q2, c3_best in c3k.items():
            self.harmadik[(kulcs, hivo, c, q2)] = c3_best
        return self._metszet(idx, agak)

    def _metszet(self, idx, agak) -> tuple[float, frozenset]:
        """Ágak (tartások, sikeres tartások) → a tartás sikeres, ha minden ágában az
        (MINDEN_VEDOLAP); a régi modellben az ágak diszjunktak, ez az unió."""
        bukott: set = set()
        volt: set = set()
        for js, siker in agak:
            for j in js:
                volt.add(j)
                if idx[j] not in siker:
                    bukott.add(j)
        s_ = frozenset(idx[j] for j in volt - bukott)
        return float(sum(self.tart[i][2] for i in s_)), s_

    def harmadik_megfigyelt(self, node, hivo, c, l2):
        """A harmadik kéz lapja a ténylegesen látott második lapra, minden olyan tartáson,
        amelyből a védő ezt a lapot tehette. A döntési fa a védők lapját egy modellel
        (`vedo_lap`) jósolja; ha a védő egy ugyanolyan jó, de más lapot tesz (BM A-2 #2:
        Kelet ♣B9543-ból a 9-est), a fában ehhez a laphoz csak a modell szerinti
        tartások tartoznak, és a válasz rossz lehet (ott: kiengedés az ász helyett)."""
        allapot, idx, lej1, lej2, k, m = node
        X, Y, rx, ry, bx, by, hol = allapot
        nbx, nby = bx, by
        if hol is not None and hol != hivo:
            if hivo == "X":
                nbx -= 1
            else:
                nby -= 1
        maradek = [(self.tart[i][0] - lej1[j], self.tart[i][1] - lej2[j]) for j, i in enumerate(idx)]
        masodik = SORREND[hivo][1]
        h = 0 if masodik == "V1" else 1
        mi = X | Y
        q = osztaly(l2, mi)
        l2map: dict = {}
        for j, mr in enumerate(maradek):
            if l2 is None or l2 == LOP:
                if not mr[h]:
                    l2map[j] = l2
            elif l2 in mr[h]:
                l2map[j] = l2
            else:
                # (RELEVANS_LAPOK) ugyanannak az osztálynak egy másik lapja: ugyanaz az eset
                tars = sorted(l for l in mr[h] if osztaly(l, mi) == q)
                if tars:
                    l2map[j] = tars[0]
        js = list(l2map)
        if not js:
            return None
        return self._harmadik_csoport(allapot, nbx, nby, idx, lej1, lej2, k, m,
                                      hivo, c, maradek, js, l2map)[1]

    def _negyedik(self, X, Y, lop, sorrend, hivo, c, harmadik, c3, maradek, js, l2map, idx, k, m):
        """A negyedik kéz lapja tartásonként → (osztály → tartások, tartás → az ütés lapjai)."""
        mi = X | Y
        kul = lambda q: osztaly(q, mi)              # noqa: E731
        opc = []
        for j in js:
            if MINDEN_VEDOLAP:
                break
            v1, v2 = maradek[j]
            kezek = {"X": X, "Y": Y, "V1": v1, "V2": v2}
            opc.append(vedo_lapok(kezek, lop, sorrend, [(hivo, c), (sorrend[1], l2map[j]), (harmadik, c3)], k,
                                  keret_ossz(m)))
        csop4: dict = {}
        utesek: dict = {}
        if MINDEN_VEDOLAP:
            negyedik = sorrend[3]
            for j in js:
                kez = maradek[j][0] if negyedik == "V1" else maradek[j][1]
                for q, l4 in _agak(kez, mi).items():
                    csop4.setdefault(q, []).append(j)
                    utesek[(j, q)] = ((hivo, c), (sorrend[1], l2map[j]), (harmadik, c3), (negyedik, l4))
            return csop4, utesek
        for j, l4 in zip(js, vedo_csoportok(opc, [self.tart[idx[j]][2] for j in js], kul)):
            csop4.setdefault(kul(l4), []).append(j)
            utesek[(j, kul(l4))] = ((hivo, c), (sorrend[1], l2map[j]), (harmadik, c3), (sorrend[3], l4))
        return csop4, utesek

    def _harmadik_csoport(self, allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek, js, l2map):
        """A harmadik kéz legjobb lapja a `js` tartásokon, a második kéz lapja
        (tartásonként `l2map[j]`; egy osztályba tartoznak) után."""
        X, Y, rx, ry, bx, by, hol = allapot
        sorrend = SORREND[hivo]
        lop = {"X": rx, "Y": ry}
        harmadik = sorrend[2]
        kezek0 = {"X": X, "Y": Y,
                  "V1": frozenset().union(*[maradek[j][0] for j in js]),
                  "V2": frozenset().union(*[maradek[j][1] for j in js])}
        legjobb, c3_best, volt = (0.0, frozenset()), None, False
        ertekek = []
        kesz: dict = {}                          # c3 → (súly, sikeres tartások): egyszer számoljuk
        for c3 in _lehetosegek(kezek0, harmadik, lop):
            w, s = kesz[c3] = self._c3_ertek(allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek,
                                             js, l2map, c3)
            ertekek.append((w, c3))
            if w > legjobb[0] or not volt:      # (a „dob” lehetőség lapja None)
                legjobb, c3_best, volt = (w, s), c3, True
        kerul = self.f.kerul if KERULENDO_KEZ else None
        egyenlo = [c3 for w, c3 in ertekek if w >= legjobb[0] - 1e-9]
        if OLCSO_KUDARC and legjobb[0] > 0 and len(egyenlo) > 1:
            # OLCSO_KUDARC a harmadik kéz lapjára: kudarc esetén kevesebb kiadás
            ert = []
            for n, c3 in enumerate(egyenlo):
                w, s_ = kesz[c3]
                d = self._c3_kerul(allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek, js, l2map,
                                   c3, "*") - s_
                ert.append((-sum(self.tart[i][2] for i in d), -n, c3))
            legk = max(e_[0] for e_ in ert)
            if len({e_[0] for e_ in ert}) > 1:
                egyenlo = [e_[2] for e_ in ert if e_[0] == legk]
                if c3_best not in egyenlo:
                    c3_best = egyenlo[0]
                    legjobb = kesz[c3_best]
        if kerul and ELZARAS and ELZARAS_SAV > 0 and legjobb[0] > 0:
            # ELZARAS: a sávon belüli lapok is jelöltek (a kerülendő védő elzárására)
            sav = ELZARAS_SAV * self.W
            egyenlo = egyenlo + [c3 for w, c3 in ertekek if legjobb[0] - sav - 1e-9 <= w < legjobb[0] - 1e-9]
        if kerul and legjobb[0] > 0 and len(egyenlo) > 1:
            # KERULENDO_KEZ a harmadik kéz lapjára (kétirányú impassz: az ász vagy a 10-es):
            # amelyiknél a kerülendő védő kevesebb tartásban kerül ütésbe a színben
            alt = []
            for n, c3 in enumerate(egyenlo):
                d = self._c3_kerul(allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek, js, l2map,
                                   c3, kerul)
                alt.append((-sum(self.tart[i][2] for i in d), -n, c3))
            c3 = max(alt)[2] if len({a[0] for a in alt}) > 1 else c3_best
            if c3 != c3_best:
                c3_best = c3
                legjobb = kesz[c3]
        return legjobb, c3_best

    def _c3_kerul(self, allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek, js, l2map, c3, D):
        """A tartások (indexek), amelyekben a `D` védő ütést visz a színben, ha a harmadik kéz
        `c3`-at teszi, és utána a tárolt döntések szerint játszunk."""
        tar = self.__dict__.setdefault("_c3k", {})
        kulcs = (allapot, idx, lej1, lej2, k, m, hivo, c, tuple(js), tuple(l2map[j] for j in js), c3, D)
        if kulcs in tar:
            return tar[kulcs]
        ki = self._c3_kerul_szamol(allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek, js, l2map,
                                   c3, D)
        if len(tar) < MEMO_MAX:
            tar[kulcs] = ki
        return ki

    def _c3_kerul_szamol(self, allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek, js, l2map, c3, D):
        X, Y, rx, ry, bx, by, hol = allapot
        sorrend = SORREND[hivo]
        lop = {"X": rx, "Y": ry}
        csop4, utesek = self._negyedik(X, Y, lop, sorrend, hivo, c, sorrend[2], c3, maradek, js,
                                       l2map, idx, k, m)
        ki: set = set()
        for q4, js4 in csop4.items():
            utes = utesek[(js4[0], q4)]
            uj, ul, mienk, szin = _utes_vege({"X": X, "Y": Y, "V1": frozenset(), "V2": frozenset()}, lop, utes)
            gy = _gyoztes(utes)
            idx2 = tuple(idx[j] for j in js4)
            l1 = tuple(lej1[j] | {l for u, l in utesek[(j, q4)] if u == "V1" and l is not None} for j in js4)
            l2_ = tuple(lej2[j] | {l for u, l in utesek[(j, q4)] if u == "V2" and l is not None} for j in js4)
            k2, m2 = k - (1 if szin else 0), (m if mienk else keret_vesztes(m, gy))
            uj_hol = (gy if mienk else "-") if hol is not None else None
            if gy == D:
                ki |= set(idx2)
                continue
            if D == "*" and gy not in MI:
                # OLCSO_KUDARC: a kiadás csak ott számít, ahol a tartás ebben az ágban el is bukik
                _, sik = self._ertek((uj["X"], uj["Y"], ul["X"], ul["Y"], nbx, nby, uj_hol), idx2, l1, l2_, k2, m2)
                ki |= set(idx2) - set(sik)
                continue
            ki |= self._d_nyer((uj["X"], uj["Y"], ul["X"], ul["Y"], nbx, nby, uj_hol), idx2, l1, l2_, k2, m2, D)
        return frozenset(ki)

    def _d_nyer(self, allapot, idx, lej1, lej2, k, m, D) -> frozenset:
        """A tárolt döntések szerint: a tartások, amelyekben `D` ütést visz a színben."""
        kulcs = (allapot, idx, lej1, lej2, k, m)
        tar = self.__dict__.setdefault("_dny", {})
        if (kulcs, D) in tar:
            return tar[(kulcs, D)]
        akc = self.dontes.get(kulcs)
        ki: frozenset = frozenset()
        if akc is not None and idx:
            X, Y, rx, ry, bx, by, hol = allapot
            hivo, c = akc
            nbx, nby = bx, by
            if hol is not None and hol != hivo:
                nbx, nby = (bx - 1, by) if hivo == "X" else (bx, by - 1)
            maradek = [(self.tart[i][0] - lej1[j], self.tart[i][1] - lej2[j]) for j, i in enumerate(idx)]
            for q2, jl in self._utes_lapjai(allapot, idx, maradek, hivo, c, k, m).items():
                c3 = self.harmadik.get((kulcs, hivo, c, q2))
                ki |= self._c3_kerul(allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek,
                                     [j for j, _ in jl], dict(jl), c3, D)
        tar[(kulcs, D)] = ki
        return ki

    def _c3_ertek(self, allapot, nbx, nby, idx, lej1, lej2, k, m, hivo, c, maradek, js, l2map, c3):
        """A harmadik kéz `c3` lapjának értéke (súly, sikeres tartások) a `js` tartásokon."""
        X, Y, rx, ry, bx, by, hol = allapot
        sorrend = SORREND[hivo]
        lop = {"X": rx, "Y": ry}
        harmadik = sorrend[2]
        csop4, utesek = self._negyedik(X, Y, lop, sorrend, hivo, c, harmadik, c3, maradek, js,
                                       l2map, idx, k, m)
        halott: set = set()
        agak = []
        ag4 = sorted(csop4.items(), key=lambda x: len(x[1])) if HALOTT_TARTAS else list(csop4.items())
        for q4, js4_ in ag4:
            # HALOTT_TARTAS: a kisebb testvérágban már elbukott tartás itt nem számít
            js4 = [j for j in js4_ if idx[j] not in halott]
            if not js4:
                agak.append((js4_, frozenset()))
                continue
            utes = utesek[(js4[0], q4)]
            uj, ul, mienk, szin = _utes_vege({"X": X, "Y": Y, "V1": frozenset(), "V2": frozenset()},
                                             lop, utes)
            idx2 = tuple(idx[j] for j in js4)
            l1 = tuple(lej1[j] | {l for u, l in utesek[(j, q4)] if u == "V1" and l is not None} for j in js4)
            l2_ = tuple(lej2[j] | {l for u, l in utesek[(j, q4)] if u == "V2" and l is not None} for j in js4)
            k2, m2 = k - (1 if szin else 0), (m if mienk else keret_vesztes(m, _gyoztes(utes)))
            if mienk or hol is None:
                uj_hol = _gyoztes(utes) if hol is not None else None
                vw, vs = self._ertek((uj["X"], uj["Y"], ul["X"], ul["Y"], nbx, nby, uj_hol),
                                     idx2, l1, l2_, k2, m2)
            else:
                # a védő viszi, és ő hív: a következő hívásunk bármelyik kezünkből egy
                # átmenetbe kerül (a védő hívása a mi nyerőnket viszi el)
                vw, vs = self._ertek((uj["X"], uj["Y"], ul["X"], ul["Y"], nbx, nby, "-"),
                                     idx2, l1, l2_, k2, m2)
            agak.append((js4_, vs))
            if HALOTT_TARTAS:
                halott |= _halottak(idx, agak[-1:])
        return self._metszet(idx, agak)

    # -- a védő hívása (VEDOHIVAS, a szerkesztő, 2026-12-12, a 116. tábla) --
    def vedo_hivas(self, hivo: str, l1: int, k: int, m=99, node=None) -> tuple[dict, float]:
        """A színkezelés akkor is él, ha a védő hív: a kör a védő lapjával indul (`hivo`:
        "V1"/"V2", `l1` a hívott lap — megfigyelés, mint a mi hívásunknál a második kéz
        lapja), a második kezünk lapja a még lehetséges tartásokon választott döntés, a
        harmadik kéz a mindent látó védő (minden lapjával számolunk: MINDEN_VEDOLAP), a
        negyedik kezünk lapja a látott lapok szerint választott döntés, a folytatás a
        szokásos fa (a következő kört mi hívjuk). Visszaadja: {a második kezünk lapja:
        (súly, sikeres tartások)}, és a hívott lappal összeférő tartások súlya.
        A 116. táblán: Dél kicsit hív, Nyugat ♠D95, Kelet ♠Á2 — 2 ütés vesztés nélkül: a
        ♠D-vel, ha a ♠K Délnél van; kicsivel soha (a ♠K később üt)."""
        if node is None:
            idx, ures, bx, by, h0 = self._kezdo()
            node = ((self.f.X, self.f.Y, self.f.lop_x, self.f.lop_y, bx, by, h0), idx, ures, ures, k, m)
        allapot, idx, lej1, lej2, k, m = node
        X, Y, rx, ry, bx, by, hol = allapot
        sorrend = (hivo,) + {"V1": ("Y", "V2", "X"), "V2": ("X", "V1", "Y")}[hivo]
        masodik, harmadik, negyedik = sorrend[1:]
        lop = {"X": rx, "Y": ry}
        mi = X | Y
        h = 0 if hivo == "V1" else 1
        maradek = [(self.tart[i][0] - lej1[j], self.tart[i][1] - lej2[j]) for j, i in enumerate(idx)]
        q1 = osztaly(l1, mi)
        l1map: dict = {}
        for j, mr in enumerate(maradek):
            if l1 in mr[h]:
                l1map[j] = l1
            else:
                tars = sorted(l for l in mr[h] if osztaly(l, mi) == q1)
                if tars:
                    l1map[j] = tars[0]
        js = list(l1map)
        W = float(sum(self.tart[idx[j]][2] for j in js))
        if not js:
            return {}, 0.0
        kint_most = frozenset().union(*[a | b for a, b in maradek])

        def opciok(u):
            lapok = X if u == "X" else Y
            if lapok:
                return _kepviselok(lapok, kint_most)
            return [None, LOP] if lop.get(u, 0) > 0 else [None]

        ki = {}
        for c2 in opciok(masodik):
            csop3: dict = {}
            for j in js:
                kez3 = maradek[j][1 - h]
                for q3, l3 in _agak(kez3, mi).items():
                    csop3.setdefault(q3, []).append((j, l3))
            agak = []
            for q3, jl in csop3.items():
                js3 = [j for j, _ in jl]
                l3map = dict(jl)
                legjobb = None
                for c4 in opciok(negyedik):
                    if c2 == LOP and c4 == LOP:
                        continue
                    j0 = js3[0]
                    utes = ((hivo, l1map[j0]), (masodik, c2), (harmadik, l3map[j0]), (negyedik, c4))
                    uj, ul, mienk, szin = _utes_vege({"X": X, "Y": Y, "V1": frozenset(), "V2": frozenset()},
                                                     lop, utes)
                    gy = _gyoztes(utes)
                    idx2 = tuple(idx[j] for j in js3)
                    v1 = {j: {l for u, l in ((hivo, l1map[j]), (harmadik, l3map[j])) if u == "V1" and l is not None}
                          for j in js3}
                    v2 = {j: {l for u, l in ((hivo, l1map[j]), (harmadik, l3map[j])) if u == "V2" and l is not None}
                          for j in js3}
                    l1n = tuple(lej1[j] | v1[j] for j in js3)
                    l2n = tuple(lej2[j] | v2[j] for j in js3)
                    k2, m2 = k - (1 if szin else 0), (m if mienk else keret_vesztes(m, gy))
                    hol2 = None if hol is None else (gy if mienk else "-")
                    v = self._ertek((uj["X"], uj["Y"], ul["X"], ul["Y"], bx, by, hol2), idx2, l1n, l2n, k2, m2)
                    if legjobb is None or v[0] > legjobb[0] + 1e-9:
                        legjobb = v
                agak.append((js3, legjobb[1] if legjobb else frozenset()))
            ki[c2] = self._metszet(idx, agak)
        return ki, W

    # -- a választott kezelés tartásonként (a szín végéig) --
    def kimenetek(self, k: int, m: int = 99) -> dict[int, Kimenet]:
        """Minden tartásra: a (k, m) célra választott kezelés eredménye. A cél
        elérése (vagy kudarca) után a maradékot a mindent látó játék adja (ez már
        csak lehívás); a felhasznált átmenetek a hívások számából."""
        self.megold(k, m)
        allapot = self.legjobb_allapot
        idx, ures, *_ = self._kezdo()
        ki: dict[int, Kimenet] = {}
        self._lejatszik(allapot, idx, ures, ures, k, m, (0, 0, 0, 0, 0, 0, 0), ki)
        return ki

    def _lejatszik(self, allapot, idx, lej1, lej2, k, m, szamlalo, ki):
        X, Y, rx, ry, bx, by, hol = allapot
        kulcs = (allapot, idx, lej1, lej2, k, m)
        akc = self.dontes.get(kulcs)
        if akc is None:
            # vége (vagy cél elérve / elbukott): a maradék a mindent látó játékkal
            # a cél után (vagy ha elbukott): a maradékból csak a biztos nyerők számítanak
            # (a többi kis lap eldobható, lopható — nem kell vesztésre hívni)
            ut, ve, lo, ax, ay, v1n, v2n = szamlalo
            for j, i in enumerate(idx):
                v1, v2 = self.tart[i][0] - lej1[j], self.tart[i][1] - lej2[j]
                if not (v1 or v2):
                    km = Kimenet(ut + max(len(X), len(Y)), ve, lo, ax, ay, v1n, v2n)
                elif self.f.adu:
                    # aduban végigjátsszuk: a mindent látó folytatás ütései és vesztései
                    plusz = dd(X, Y, v1, v2, rx, ry)
                    km = Kimenet(ut + plusz, ve + max(0, max(len(X), len(Y)) - plusz), lo, ax, ay, v1n, v2n)
                else:
                    vedo_max = max(v1 | v2)
                    felso = sum(1 for l in X | Y if l > vedo_max)
                    km = Kimenet(ut + min(felso, max(len(X), len(Y))), ve, lo, ax, ay, v1n, v2n)
                # (MINDEN_VEDOLAP) egy tartás több ágba is juthat: a legrosszabb kimenet
                if i not in ki or (km.utes, -km.vesztes) < (ki[i].utes, -ki[i].vesztes):
                    ki[i] = km
            return
        hivo, c = akc
        maradek = [(self.tart[i][0] - lej1[j], self.tart[i][1] - lej2[j]) for j, i in enumerate(idx)]
        nbx, nby = bx, by
        ut, ve, lo, ax, ay, v1n, v2n = szamlalo
        if hol is not None and hol != hivo:
            if hivo == "X":
                nbx -= 1
                ax += 1
            else:
                nby -= 1
                ay += 1
        sorrend = SORREND[hivo]
        lop = {"X": rx, "Y": ry}
        harmadik = sorrend[2]
        for q2, jl in self._utes_lapjai(allapot, idx, maradek, hivo, c, k, m).items():
            c3 = self.harmadik.get((kulcs, hivo, c, q2))
            js = [j for j, _ in jl]
            csop4, utesek = self._negyedik(X, Y, lop, sorrend, hivo, c, harmadik, c3, maradek, js,
                                           dict(jl), idx, k, m)
            for q4, js4 in csop4.items():
                utes = utesek[(js4[0], q4)]
                uj, ul, mienk, szin = _utes_vege({"X": X, "Y": Y, "V1": frozenset(), "V2": frozenset()},
                                                 lop, utes)
                idx2 = tuple(idx[j] for j in js4)
                l1 = tuple(lej1[j] | {l for u, l in utesek[(j, q4)] if u == "V1" and l is not None} for j in js4)
                l2_ = tuple(lej2[j] | {l for u, l in utesek[(j, q4)] if u == "V2" and l is not None} for j in js4)
                gy = _gyoztes(utes)
                k2, m2 = k - (1 if szin else 0), (m if mienk else keret_vesztes(m, gy))
                lopott = sum(1 for _, l in utes if l == LOP)
                sz2 = (ut + (1 if szin else 0), ve + (0 if mienk else 1), lo + lopott, ax, ay,
                       v1n + (gy == "V1"), v2n + (gy == "V2"))
                if mienk or hol is None:
                    uj_hol = _gyoztes(utes) if hol is not None else None
                    self._lejatszik((uj["X"], uj["Y"], ul["X"], ul["Y"], nbx, nby, uj_hol),
                                    idx2, l1, l2_, k2, m2, sz2, ki)
                else:
                    self._lejatszik((uj["X"], uj["Y"], ul["X"], ul["Y"], nbx, nby, "-"),
                                    idx2, l1, l2_, k2, m2, sz2, ki)


@dataclass
class Kinalat:
    """A szín kezelési kínálata: k → (esély, az első lépés)."""
    feladat: Feladat
    eselyek: dict = field(default_factory=dict)

    @property
    def biztos(self) -> int:
        return max((k for k, (p, _) in self.eselyek.items() if p >= 1 - 1e-12), default=0)


def kinalat(f: Feladat, m: int = 99) -> Kinalat:
    """k → (P, első lépés), legfeljebb m vesztett ütéssel a színben."""
    e = Elemzo(f)
    ki = Kinalat(f)
    for k in range(1, max(len(f.X), len(f.Y)) + 1):
        p, leiras = e.esely(k, m)
        ki.eselyek[k] = (p, leiras)
        if p <= 0:
            break
    return ki
