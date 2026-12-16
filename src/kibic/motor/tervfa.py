"""TERV_FA — a játékterv mint fa, első lépés (a szerkesztő, 2026-12-13/16; a leírás:
claude/terv-jatekterv-fa-2026-12-13.md, 9. pont).

A jelölt vonalakból (tervekből) előtagfát építünk a sorsolt világokon lejátszott
lapsorrendjeik szerint: amíg több terv körei (lapjai) megegyeznek, egy közös szakaszon
futnak; ahol először eltérnek, ott a fa ágazik. Az elágazás előtt a védők játszottak — ez a
megfigyelés. A világokat a megfigyelés durva jegyei szerint csoportosítjuk (ütésenként: ki
hívott, milyen színt, ki vitte, ki nem követett), és csoportonként az az ág nyer, amelyik
ott többször teljesít (a döntés csak a látottakon múlik — nem a DD „összeolvadás”). A fa
értéke a csoportok értékének összege.

A végrehajtás: az ágak közül azok élnek, amelyeknek a javaslata minden eddigi lapunkkal
egyezett. Ha az élő ágak javaslata eltér, a mostani megfigyelés csoportjának döntése
választ (ha nincs ilyen csoport, a legjobb ág). Az átugrás (egy már elhagyott ágra) a
tervműhelyben: a megfigyelési csomópontokon a fa többi ága a mostani állásból is
kipróbálható."""
from __future__ import annotations

import math
import os
from collections import defaultdict
from dataclasses import dataclass, field

FA_MAX_AG = int(os.getenv("KIBIC_FA_MAX_AG", "3"))
FA_MIN_OSZTALY = int(os.getenv("KIBIC_FA_MIN_OSZTALY", "3"))
FA_MIN_NYERES = float(os.getenv("KIBIC_FA_MIN_NYERES", "0.10"))   # a világok hányada (legalább 2)

KOVETKEZO = {"N": "E", "E": "S", "S": "W", "W": "N"}


def _nyertes(utes: list, adu: str | None) -> str:
    hivott = utes[0][1].szin

    def er(x):
        l = x[1]
        if adu and l.szin == adu:
            return 100 + l.rang
        return l.rang if l.szin == hivott else -1
    return max(utes, key=er)[0]


def megfigyeles(lapok: list, start: int, adu: str | None) -> tuple:
    """A megfigyelés durva jegyei a lapokból (ütésenként, a `start`-ot tartalmazó ütés
    elejétől; a `lapok` egy ütés elején kezdődik): (hívó, a hívott szín, ki vitte — ha kész az ütés —, kik nem
    követtek). A lapok rangja nem része: a csoport így elég nagy marad."""
    ki = []
    eleje = (start // 4) * 4
    for u0 in range(eleje, len(lapok), 4):
        utes = lapok[u0:u0 + 4]
        if not utes:
            break
        sz = utes[0][1].szin
        nem = tuple(sorted(x[0] for x in utes[1:] if x[1].szin != sz))
        nyer = _nyertes(utes, adu) if len(utes) == 4 else None
        ki.append((utes[0][0], sz, nyer, nem))
    return tuple(ki)


def _elteres(seqs: dict, S: list, w) -> int | None:
    """Az első index, ahol az S tervek lapjai a `w` világban eltérnek (None: azonosak)."""
    sorok = [seqs[p][w] for p in S]
    n = min(len(s) for s in sorok)
    for k in range(n):
        x = sorok[0][k]
        if any(s[k] != x for s in sorok[1:]):
            return k
    return None


def _ertek(S: list, W: list, seqs: dict, siker: dict, kezd: int, adu, min_osztaly: int) -> tuple[int, dict]:
    """A fa értéke (teljesült világok száma) az S tervekből a W világokon, és a döntések:
    {(frozenset(S), megfigyelés vagy None): a választott terv}."""
    if len(S) == 1 or not W:
        return sum(1 for w in W if siker[S[0]][w]), {}
    osztaly: dict = defaultdict(list)
    d: dict = {}
    azonos = []
    for w in W:
        k = _elteres(seqs, S, w)
        if k is None:
            azonos.append(w)
            continue
        d[w] = k
        osztaly[megfigyeles(list(seqs[S[0]][w][:k]), 0, adu)].append(w)
    # a kis csoportok egy közös (None) csoportba: ott egy döntés minden világra
    kicsi = [kk for kk, ws in osztaly.items() if len(ws) < min_osztaly]
    if kicsi:
        maradek = [w for kk in kicsi for w in osztaly.pop(kk)]
        osztaly[None] = osztaly.get(None, []) + maradek
    ossz = sum(1 for w in azonos if siker[S[0]][w])
    dontes: dict = {}
    for kulcs, Wc in osztaly.items():
        legjobb = None
        for p in S:
            csop: dict = defaultdict(list)
            for w in Wc:
                lap = seqs[p][w][d[w]]
                T = tuple(q for q in S if seqs[q][w][d[w]] == lap)
                csop[T].append(w)
            v, dd = 0, {}
            for T, Ws in csop.items():
                v_, d_ = _ertek(list(T), Ws, seqs, siker, kezd, adu, min_osztaly)
                v += v_
                dd.update(d_)
            if legjobb is None or v > legjobb[0]:
                legjobb = (v, p, dd)
        ossz += legjobb[0]
        dontes[(frozenset(S), kulcs)] = legjobb[1]
        dontes.update(legjobb[2])
    return ossz, dontes


@dataclass
class Fa:
    tervek: list                                  # az ágak tervei (KTerv); az első a legjobb vonal
    dontes: dict = field(default_factory=dict)    # {(frozenset(indexek), megfigyelés): index}
    ertek: float = 0.0                            # a fa esélye a világokon
    egyes: float = 0.0                            # a legjobb egyetlen vonal esélye ugyanott
    n: int = 0
    siker: list = field(default_factory=list)     # áganként a teljesült világok száma

    def valaszt(self, aktiv: list[int], kulcs: tuple) -> int:
        """Az élő ágak (indexek) közül a választott a mostani megfigyelés szerint."""
        a = frozenset(aktiv)
        for k in (kulcs, None):
            i = self.dontes.get((a, k))
            if i is not None and i in aktiv:
                return i
        return max(aktiv, key=lambda i: (self.siker[i] if i < len(self.siker) else 0, -i))


def fa_epit(eredmenyek: list, kezd: int, adu: str | None, max_ag: int = FA_MAX_AG,
            min_osztaly: int = FA_MIN_OSZTALY, min_nyeres: float = FA_MIN_NYERES) -> Fa | None:
    """A fa a lejátszott lapsorrendekből (`Eredmeny.vilag_lapok`: világ → a lapok a
    tervezés pillanatának ütése elejétől — az ütéshatárok így a sorozat 4-es indexeire
    esnek). A legjobb vonalhoz mohón vesszük hozzá azt a tervet, amelyik a fa
    értékét a legtöbbel növeli, amíg a nyereség legalább max(2, min_nyeres × világ)."""
    jo = [r for r in eredmenyek if getattr(r, "vilag_lapok", None)]
    if len(jo) < 2:
        return None
    W = sorted(set.intersection(*(set(r.vilag_lapok) for r in jo[:1])))
    jo = [r for r in jo if all(w in r.vilag_lapok and w in r.vilag_siker for w in W)]
    if len(jo) < 2 or not W:
        return None
    seqs = {id(r): r.vilag_lapok for r in jo}
    siker = {id(r): r.vilag_siker for r in jo}
    sorrend = {id(r): i for i, r in enumerate(jo)}
    p0 = max(jo, key=lambda r: (sum(1 for w in W if r.vilag_siker[w]), -sorrend[id(r)]))
    S = [id(p0)]
    v0 = sum(1 for w in W if siker[S[0]][w])
    v, dontes = v0, {}
    kuszob = max(2, math.ceil(min_nyeres * len(W)))
    while len(S) < max_ag:
        legjobb = None
        for r in jo:
            if id(r) in S:
                continue
            v_, d_ = _ertek(S + [id(r)], W, seqs, siker, kezd, adu, min_osztaly)
            if legjobb is None or v_ > legjobb[0]:
                legjobb = (v_, id(r), d_)
        if legjobb is None or legjobb[0] - v < (kuszob if len(S) == 1 else max(1, kuszob // 2)):
            break
        v, dontes = legjobb[0], legjobb[2]
        S.append(legjobb[1])
    if len(S) < 2:
        return None
    ix = {p: i for i, p in enumerate(S)}
    reszvevo = {id(r): r for r in jo}
    dont = {(frozenset(ix[p] for p in a), k): ix[p] for (a, k), p in dontes.items()
            if all(x in ix for x in a) and p in ix}
    return Fa([reszvevo[p].terv for p in S], dont, v / len(W), v0 / len(W), len(W),
              [sum(1 for w in W if siker[p][w]) for p in S])
