"""
Tervsémák (2026-10-31, Felvevő tervjáték): a technika- és stratégiasémák
betöltése, a sémák kifejezéseinek értelmezése, és a technikák hozzárendelése
a látott lapokhoz.

A bridzstudás az adatban van (`rendszerek/tervek/sema/*.yaml`); ez a modul a
nyelv: a LÁTOTT fogalmak (a szerepek és az alkalmazhatóság számolásához) és a
REJTETT predikátumok (a `siker` feltételhez — ezeket csak a valószínűség-számoló
értékeli, egy elosztás-osztályon; lásd `tervszamolo.py`).

A kifejezésnyelv a Python kifejezések szűk részhalmaza (nevek, számok, listák,
függvényhívás, összehasonlítás, and/or/not, + és −). Nincs attribútum-elérés,
nincs indexelés, nincs lambda — csak a megnevezett fogalmak hívhatók.
"""
from __future__ import annotations

import ast
import copy
from dataclasses import dataclass, field
from pathlib import Path

from ..domain import SZINEK, Lap, kovetkezo_ules, vonal

SEMA_KONYVTAR = Path(__file__).resolve().parents[3] / "rendszerek" / "tervek" / "sema"


# --- 1. A kifejezésnyelv ---------------------------------------------------------

class KifejezesHiba(ValueError):
    pass


_OSSZEHASONLITAS = {
    ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b,
    ast.Lt: lambda a, b: a < b, ast.LtE: lambda a, b: a <= b,
    ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b,
    ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b,
}


def _ertekel(csomopont, kornyezet: dict):
    if isinstance(csomopont, ast.Expression):
        return _ertekel(csomopont.body, kornyezet)
    if isinstance(csomopont, ast.Constant):
        return csomopont.value
    if isinstance(csomopont, ast.Name):
        if csomopont.id not in kornyezet:
            raise KifejezesHiba(f"ismeretlen név: {csomopont.id}")
        return kornyezet[csomopont.id]
    if isinstance(csomopont, ast.List):
        return [_ertekel(e, kornyezet) for e in csomopont.elts]
    if isinstance(csomopont, ast.BoolOp):
        if isinstance(csomopont.op, ast.And):
            v = True
            for e in csomopont.values:
                v = _ertekel(e, kornyezet)
                if not v:
                    return v
            return v
        v = False
        for e in csomopont.values:
            v = _ertekel(e, kornyezet)
            if v:
                return v
        return v
    if isinstance(csomopont, ast.UnaryOp) and isinstance(csomopont.op, ast.Not):
        return not _ertekel(csomopont.operand, kornyezet)
    if isinstance(csomopont, ast.UnaryOp) and isinstance(csomopont.op, ast.USub):
        return -_ertekel(csomopont.operand, kornyezet)
    if isinstance(csomopont, ast.BinOp) and isinstance(csomopont.op, (ast.Add, ast.Sub)):
        a, b = _ertekel(csomopont.left, kornyezet), _ertekel(csomopont.right, kornyezet)
        return a + b if isinstance(csomopont.op, ast.Add) else a - b
    if isinstance(csomopont, ast.Compare):
        bal = _ertekel(csomopont.left, kornyezet)
        for op, jobb_ in zip(csomopont.ops, csomopont.comparators):
            jobb = _ertekel(jobb_, kornyezet)
            if bal is None or jobb is None:
                return False
            if not _OSSZEHASONLITAS[type(op)](bal, jobb):
                return False
            bal = jobb
        return True
    if isinstance(csomopont, ast.Call) and isinstance(csomopont.func, ast.Name):
        fv = kornyezet.get(csomopont.func.id)
        if not callable(fv):
            raise KifejezesHiba(f"ismeretlen fogalom: {csomopont.func.id}")
        return fv(*[_ertekel(a, kornyezet) for a in csomopont.args])
    raise KifejezesHiba(f"nem megengedett kifejezés: {ast.dump(csomopont)[:80]}")


_FORDITOTT: dict[str, ast.Expression] = {}


def kifejezes(szoveg, kornyezet: dict):
    """Egy séma-kifejezés értéke a környezetben (szerepek + fogalmak)."""
    if not isinstance(szoveg, str):
        return szoveg
    fa = _FORDITOTT.get(szoveg)
    if fa is None:
        try:
            fa = ast.parse(szoveg, mode="eval")
        except SyntaxError as e:
            raise KifejezesHiba(f"{szoveg!r}: {e}") from e
        _FORDITOTT[szoveg] = fa
    return _ertekel(fa, kornyezet)


# --- 2. A látott állás és a fogalmak ------------------------------------------------

@dataclass
class Allas:
    """Amit a felvevő lát: a két kéz mostani lapjai, a kint lévő (nem látott) lapok,
    a felvétel és a kívánt ütésszám."""
    felvevo: str
    adu: str | None
    kezek: dict[str, set[Lap]]           # a felvevő és az asztal mostani lapjai
    kint: set[Lap]                       # a védők még le nem játszott lapjai
    cel: int                             # a hátralévő ütésekből ennyi kell
    hatra: int                           # hátralévő ütések
    soron: str                           # ki hív most (a mi oldalunk)
    # a folyó ütésben még tenni kell: kezünk -> a hívott szín (a követés elvesz egy
    # lapot abból a színből, pl. az aduindulásra a rövid adus kéz egy aduja)
    kovetes: dict = field(default_factory=dict)
    # a folyó ütés eddigi lapjai [(kéz, lap)] — a hozzátevési sémák (pl. Bath-csel) ebből
    # látják, mit hívott a védő
    utes: list = field(default_factory=list)
    # BIZTOS_ADUVESZTO (a szerkesztő, 2026-12-07): a védők megfigyelt színhiányai (kimutatás):
    # ülés -> a színek, amelyekből már nem követtek
    hiany: dict = field(default_factory=dict)

    @property
    def asztal(self) -> str:
        return kovetkezo_ules(self.felvevo, 2)

    @property
    def vedok(self) -> tuple[str, str]:
        return (kovetkezo_ules(self.felvevo, 1), kovetkezo_ules(self.felvevo, 3))

    def szin(self, kez: str, sz: str) -> list[Lap]:
        return sorted((l for l in self.kezek[kez] if l.szin == sz), key=lambda l: -l.rang)

    def mi_szin(self, sz: str) -> list[Lap]:
        return sorted((l for k in self.kezek.values() for l in k if l.szin == sz), key=lambda l: -l.rang)

    def kint_szin(self, sz: str) -> list[Lap]:
        return sorted((l for l in self.kint if l.szin == sz), key=lambda l: -l.rang)

    def keze(self, lap: Lap) -> str | None:
        for k, lapok in self.kezek.items():
            if lap in lapok:
                return k
        return None

    def biztos_utesek(self, sz: str) -> int:
        """A felső lapokból biztos ütések egy színben: a kint lévő legnagyobbnál
        nagyobb lapjaink száma, legfeljebb a hosszabb kéz hossza."""
        kint = self.kint_szin(sz)
        felso = [l for l in self.mi_szin(sz) if not kint or l.rang > kint[0].rang]
        hosszabb = max(len(self.szin(k, sz)) for k in self.kezek)
        return min(len(felso), hosszabb)


def _dobo_szin(a: Allas, VK: str, HK: str, kihagy: set) -> tuple | None:
    """Dobóhely: egy mellékszín, amelyben VK rövidebb, és HK többletnyerőire VK dobhat:
    (szín, a lehívandó nyerők — a rövidebb kéz előbb —, a dobások száma)."""
    for d in "SHDC":
        if d in kihagy or d == a.adu:
            continue
        v, h = a.szin(VK, d), a.szin(HK, d)
        kint = a.kint_szin(d)
        kmax = max((l.rang for l in kint), default=0)
        nyv = [l for l in v if l.rang > kmax]
        nyh = [l for l in h if l.rang > kmax]
        if len(h) <= len(v) or not nyh:
            continue
        tobblet = min(len(nyv) + len(nyh), len(h)) - len(v)
        if tobblet >= 1 and len(nyh) >= tobblet:
            # a lehívások: a rövidebb kéz nyerői előbb, aztán a hosszabbé — a hosszabb kéz
            # hosszáig (VK a kis lapjait adja, aztán dob)
            lap = sorted(nyv, key=lambda l: -l.rang) + sorted(nyh, key=lambda l: -l.rang)
            return d, lap[:len(h)], tobblet
    return None


def _figurapar(a: Allas, sz: str) -> dict | None:
    """FIGURAPAR_IMPASSZ_LOPIMPASSZ: a színben két szomszédos kint lévő figura (F1 > F2); a
    VK kezünkben az ász (F1 fölött) és egy kis lap (T, a többi lapunk F2 alatt), a HK
    kézben legalább két lap F2 alatt (a lopimpassz sorozata: a T-vel együtt sorozat F2
    alatt); VK-ban van adu; van dobóhely VK-nak egy másik színben."""
    if not a.adu or sz == a.adu:
        return None
    kint = sorted((l for l in a.kint_szin(sz)), key=lambda l: -l.rang)
    if len(kint) < 2:
        return None
    F1, F2 = kint[0], kint[1]
    mi = a.mi_szin(sz)
    if any(F2.rang < l.rang < F1.rang for l in mi) or any(F2.rang < x.rang < F1.rang for x in kint[2:]):
        return None
    for VK in a.kezek:
        HK = next(k for k in a.kezek if k != VK)
        v, h = a.szin(VK, sz), a.szin(HK, sz)
        if len(v) != 2 or len(h) < 2:
            continue
        A_, T_ = max(v, key=lambda l: l.rang), min(v, key=lambda l: l.rang)
        if A_.rang < F1.rang or T_.rang > F2.rang or not a.szin(VK, a.adu):
            continue
        # a sorozat F2 alatt: a kint lévő lapok a T fölött nem lehetnek (a T a finessz lapja)
        if any(T_.rang < x.rang < F2.rang for x in kint):
            continue
        sor = sorted((l for l in h if l.rang < F2.rang), key=lambda l: -l.rang)
        # a lopimpassz lapjai: a HK legfelső lapjai, amelyek fölött (F2-ig) csak a mi lapunk van
        lop = []
        for l in sor:
            if any(l.rang < x.rang < F2.rang for x in kint):
                break
            lop.append(l)
        if not lop:
            continue
        dobo = _dobo_szin(a, VK, HK, {sz})
        if dobo is None:
            continue
        return {"VK": VK, "HK": HK, "A": A_, "T": T_, "F1": F1, "F2": F2, "LOP": lop[:1],
                "D": dobo[0], "DNY": dobo[1], "DT": dobo[2]}
    return None


def _lopimpassz(a: Allas, sz: str) -> dict | None:
    """LOPIMPASSZ: L kezünk a színből üres (vagy egyetlen lapja a „nagy” lap: a sorozat
    teteje fölött kettővel, nyerő), és van adója; a H kézben a hiányzó figura (F) alatti
    sorozat (fölötte H-ban lehet a nagy lap is: ÁDBT a K ellen, KBT98 a D ellen)."""
    if not a.adu or sz == a.adu:
        return None
    kint = sorted(a.kint_szin(sz), key=lambda l: -l.rang)
    if not kint:
        return None
    for L in a.kezek:
        H = next(k for k in a.kezek if k != L)
        if not a.szin(L, a.adu):
            continue
        lsz, hsz = a.szin(L, sz), a.szin(H, sz)
        kmax = kint[0].rang
        nagy = [l for l in lsz + hsz if l.rang > kmax]
        # a hiányzó figura: a legnagyobb kint lévő lap, amely alatt H sorozata kezdődik
        F = kint[0]
        sor = sorted((l for l in hsz if l.rang < F.rang), key=lambda l: -l.rang)
        lop = []
        for l in sor:
            if any(l.rang < x.rang < F.rang for x in kint):
                break
            lop.append(l)
        if not lop or not any(x.rang == F.rang - 1 for x in kint) and lop[0].rang != F.rang - 1:
            pass
        if not lop or lop[0].rang != max(r for r in range(F.rang - 1, 1, -1)
                                         if not any(x.rang == r for x in kint)):
            continue
        # L: üres, vagy egyetlen lapja nyerő („nagy” lap); H-ban a nagy lap(ok) is lehívhatók
        if len(lsz) > 1 or (lsz and lsz[0].rang < kmax):
            continue
        return {"L": L, "H": H, "F": F, "NAGY": sorted(nagy, key=lambda l: -l.rang), "LOP": lop[:1]}
    return None


def _beszoritas(a: Allas, sz: str) -> dict | None:
    """BESZORITAS (a szerkesztő, 2026-12-08, a 90. tábla, 3♠): egyszerű beszorítás.
    SZ: az egylapos fenyegetés színe — V a lapunk közvetlenül a legnagyobb kint lévő lap
    (F) alatt (pontosan egy kint lévő lap nagyobb nála); A1: F fölötti lapjaink (előbb
    lehívjuk, hogy V elszigetelt fenyegetés legyen). SZ2: a hosszú fenyegetés színe (nem
    adu): a hosszabb kezünk hosszabb, mint a kint lévő lapok száma; G a legnagyobb kint lévő
    lap ott (a fogás). SZABAD: a többi szín biztos nyerői (a záró lapok, tipikusan az aduk),
    a hosszabb kéz szerint. Feltétel: a hátralévő ütések (majdnem) mind kellenek."""
    if a.cel < a.hatra - 1:
        return None
    kint = a.kint_szin(sz)
    if not kint:
        return None
    F = kint[0]
    mi = a.mi_szin(sz)
    alatta = [l for l in mi if l.rang < F.rang]
    if not alatta:
        return None
    V = alatta[0]
    if sum(1 for l in kint if l.rang > V.rang) != 1:
        return None
    A1 = [l for l in mi if l.rang > F.rang]
    sz2 = None
    for x in SZINEK:
        if x in (sz, a.adu):
            continue
        k2 = a.kint_szin(x)
        if k2 and max(len(a.szin(k, x)) for k in a.kezek) > len(k2):
            if sz2 is None or len(k2) < len(a.kint_szin(sz2)):
                sz2 = x
    if sz2 is None:
        return None
    szabad = []
    for x in SZINEK:
        if x in (sz, sz2):
            continue
        kx = a.kint_szin(x)
        felso = [l for l in a.mi_szin(x) if not kx or l.rang > kx[0].rang]
        hosszu = max(a.kezek, key=lambda k: len(a.szin(k, x)))
        felso_h = [l for l in a.szin(hosszu, x) if l in felso]
        db = min(len(felso), len(a.szin(hosszu, x)))
        # a hosszabb kéz lapjai, felülről (a rövid kéz felső lapjai előbb, ha vannak)
        rovid = [l for l in felso if l not in felso_h]
        szabad += (rovid + felso_h)[:db]
    if not szabad:
        return None
    # BESZORITAS_KIADASSAL (a számolás helyreállítása): ha egy ütést kiadhatunk, a kiadás
    # színe egy harmadik (nem adu, nem fenyegetés) szín, amelyben minden lapunk vesztő
    ksz = khivo = None
    if a.cel == a.hatra - 1:
        for x in SZINEK:
            if x in (sz, sz2, a.adu):
                continue
            kx, mx = a.kint_szin(x), a.mi_szin(x)
            if kx and mx and all(l.rang < kx[0].rang for l in mx):
                ksz, khivo = x, a.keze(mx[-1])
                break
    return {"F": F, "V": V, "A1": A1, "SZ2": sz2, "G": a.kint_szin(sz2)[0],
            "M2": a.mi_szin(sz2), "SZABAD": szabad, "KSZ": ksz, "KHIVO": khivo}


def _vetkozteto(a: Allas, sz: str) -> dict | None:
    """VETKOZTETO_BESZORITAS (a szerkesztő, 2026-12-08, a 91. tábla, 3♠): kétszínű
    beszorítás kényszerhívásba. SZ: egylapos fenyegetés (V; F a fogás fölötte, A1 a mi F
    fölötti lapjaink). SZ2 (nem adu): a rövid kéz lapjai (R) mind nagyobbak a kint
    lévőknél (♣D); a hosszú kéz (L) legnagyobb lapja (K2) is, alatta kis lapok (♣52); a
    kint lévő lapok száma = L hossza (a védő mind fogja). SZABAD: a többi szín biztos
    nyerői (a záró lapok). Két vesztőnk van, egyiket sem adhatjuk ki veszély nélkül: a
    beszorítás után a védő dobásai szerint (az ág: hány lapot dobott SZ2-ből) V lehívása,
    R lehívása és V kiadása (bedobás), vagy R átütése K2-vel."""
    if a.cel < a.hatra - 1:
        return None
    kint = a.kint_szin(sz)
    if not kint:
        return None
    F = kint[0]
    mi = a.mi_szin(sz)
    alatta = [l for l in mi if l.rang < F.rang]
    if not alatta or sum(1 for l in kint if l.rang > alatta[0].rang) != 1:
        return None
    V = alatta[0]
    A1 = [l for l in mi if l.rang > F.rang]
    for x in SZINEK:
        if x in (sz, a.adu):
            continue
        k2 = a.kint_szin(x)
        if len(k2) < 2:
            continue
        kezek = sorted(a.kezek, key=lambda k: len(a.szin(k, x)))
        R, L = (a.szin(k, x) for k in kezek)
        if not R or len(L) != len(k2) or len(R) >= len(L):
            continue
        if not all(l.rang > k2[0].rang for l in R) or L[0].rang < k2[0].rang \
                or any(l.rang > k2[0].rang for l in L[1:]):
            continue
        szabad = []
        for y in SZINEK:
            if y in (sz, x):
                continue
            ky = a.kint_szin(y)
            felso = [l for l in a.mi_szin(y) if not ky or l.rang > ky[0].rang]
            hosszu = max(a.kezek, key=lambda k: len(a.szin(k, y)))
            db = min(len(felso), len(a.szin(hosszu, y)))
            felso_h = [l for l in a.szin(hosszu, y) if l in felso]
            szabad += ([l for l in felso if l not in felso_h] + felso_h)[:db]
        if not szabad:
            return None
        return {"F": F, "V": V, "A1": A1, "SZ2": x, "G": k2[0], "R": R[:1], "K2": L[:1], "KIS": L[-1:],
                "M2": a.mi_szin(x), "N2": len(L), "SZABAD": szabad, "VK": a.keze(V)}
    return None


def _kontroll_hiany(a: Allas, sz: str, adu: str | None) -> str | None:
    for x in SZINEK:
        if x in (sz, adu) or not a.kint_szin(x):
            continue
        felso = max(l.rang for l in a.kint_szin(x))
        if any(l.rang > felso for k in a.kezek for l in a.szin(k, x)):
            continue
        if adu and any(not a.szin(k, x) and a.szin(k, adu) for k in a.kezek):
            continue
        return x
    return None


def magas_kereszt(a: Allas) -> dict | None:
    """MAGAS_KERESZTLOPAS (a szerkesztő, 2026-12-17, 4E01 #2): keresztlopás kvázi magas
    adukkal. A védők legfeljebb két adója lehet a mi legnagyobb adunk fölött (ezek biztos
    kiadók); a többi védőadu legnagyobbika a küszöb: a nála nagyobb aduink a magasak —
    ezekkel lopunk, felüllopás és magas elé-lopás nem fenyeget. Színenként a rövidebb
    kezünk lop; előbb kiürül: a partner nyerőire követ, ill. a saját lapjait kijátssza
    (a vesztőt kiadva). A védők minden beütésnél (a kiadások és a magas aduik) adut
    hívhatnak: kezenként egy adu. Vissza: a szerepek szótára, vagy None."""
    adu = a.adu
    if not adu:
        return None
    from .tervbedobas import _szin as _sz       # a kéz lapjai a folyó ütés követése után
    F, A = a.felvevo, a.asztal
    mi = {k: sorted(_sz(a, k, adu), key=lambda l: -l.rang) for k in (F, A)}
    if not mi[F] or not mi[A]:
        return None
    kint = a.kint_szin(adu)
    csucs = max(l.rang for k in mi for l in mi[k])
    felso = [l for l in kint if l.rang > csucs]
    if len(felso) > 2:
        return None
    alatta = [l.rang for l in kint if l.rang < csucs]
    kuszob = max(alatta) if alatta else 0
    magas = {k: [l for l in mi[k] if l.rang > kuszob] for k in mi}
    szinek = {F: [], A: []}          # a kéz lopásai: [(szín, db)]
    kiurit: list[tuple[int, Lap]] = []
    kiad = 0
    for sz in SZINEK:
        if sz == adu:
            continue
        nf, na = len(_sz(a, F, sz)), len(_sz(a, A, sz))
        if nf == na:
            continue
        R, P = (F, A) if nf < na else (A, F)
        rl, pl = _sz(a, R, sz), _sz(a, P, sz)
        f = a.kint_szin(sz)
        nyero_p = [l for l in pl if not f or l.rang > f[0].rang]
        # a kiürítés körei: a partner nyerői (felülről), aztán a lopó kéz saját lapjai
        korok = sorted(nyero_p, key=lambda l: -l.rang)[:len(rl)]
        if len(korok) < len(rl):
            sajat = sorted(rl, key=lambda l: l.rang)[:len(rl) - len(korok)]
            v = sum(1 for x in f if x.rang > max(l.rang for k in (F, A) for l in _sz(a, k, sz)))
            v = min(v, len(sajat))
            kiad += v
            korok = sajat + korok
        else:
            v = 0
        # a kiadós színek előbb (a kiadók hamar)
        kiurit += [(0 if v else 1, l) for l in korok]
        db = len(pl) - len(rl)
        if db > 0:
            szinek[R].append((sz, db))
    if not szinek[F] or not szinek[A]:
        return None
    # a védők adukörei a lopások előtt/közben: a kiürítés kiadásainál egy-egy, és ha már
    # ütésben vannak, a magas aduikkal is (♦Á után ♠Á, majd újabb adu: 4E01 #2); a
    # később kiadott vesztők (a lopások után) nem számítanak
    d = kiad + (len(felso) if kiad else 0)
    eff = {k: max(0, min(len(magas[k]), len(mi[k]) - d)) for k in mi}
    rx = {k: min(sum(n for _, n in szinek[k]), eff[k]) for k in mi}
    sor = {k: [s for s, n in sorted(szinek[k], key=lambda x: -x[1]) for _ in range(n)][:rx[k]] for k in mi}
    return {"A": F, "B": A, "RX": rx[F], "RY": rx[A], "KIAD": kiad, "D": d,
            "KIURIT": [l for _, l in sorted(kiurit, key=lambda x: x[0])],
            "MAGAS": magas[F] + magas[A], "SOR": sor}


def _atmenetek(a: Allas, k: str | None, sz: str) -> int:
    if not k or k not in a.kezek:
        return 0
    from .tervkonyvelo import atmenet_szam
    F, A = a.felvevo, a.asztal
    ax, ay = atmenet_szam(a.kezek, F, A, list(a.kint), sz)
    return ax if k == F else ay


def fogalmak(allas: Allas) -> dict:
    """A látott lapokból számolt fogalmak (a szerepek és az alkalmazhatóság nyelve)."""
    a = allas

    def legnagyobb_kint(sz):
        k = a.kint_szin(sz)
        return k[0] if k else None

    def felettunk(sz, f):
        if f is None:
            return []
        return [l for l in a.mi_szin(sz) if l.rang > f.rang]

    def felettunk_kezben(kez, sz, f):
        if f is None or kez is None:
            return []
        return [l for l in a.szin(kez, sz) if l.rang > f.rang]

    def kozvetlen_alatta(sz, f):
        """A lapunk közvetlenül F alatt (köztük nincs kint lévő lap)."""
        if f is None:
            return None
        alatta = [l for l in a.mi_szin(sz) if l.rang < f.rang]
        if not alatta:
            return None
        m = alatta[0]
        if any(m.rang < l.rang < f.rang for l in a.kint_szin(sz)):
            return None
        return m

    def legnagyobb_alatta_kezben(kez, sz, f):
        if f is None or kez is None:
            return None
        alatta = [l for l in a.szin(kez, sz) if l.rang < f.rang]
        if not alatta:
            return None
        m = alatta[0]
        if any(m.rang < l.rang < f.rang for l in a.kint_szin(sz)):
            return None
        return m

    def sorozat_lefele(v):
        """V és alatta ugyanabban a kézben a lapjaink, amíg nincs köztük kint lévő lap."""
        if v is None:
            return []
        sor = [v]
        for l in a.szin(a.keze(v), v.szin):
            if l.rang >= sor[-1].rang:
                continue
            if any(l.rang < x.rang < sor[-1].rang for x in a.kint_szin(v.szin)):
                break
            sor.append(l)
        return sor

    def rovidebb_adus_kez(sz):
        if not a.adu:
            return None
        jelolt = [k for k in a.kezek if a.szin(k, a.adu)]
        if len(jelolt) < 2:
            return jelolt[0] if jelolt else None
        k1, k2 = jelolt
        h1, h2 = len(a.szin(k1, sz)), len(a.szin(k2, sz))
        if h1 == h2:
            return None
        return k1 if h1 < h2 else k2

    def rovid_adu_lopo(sz):
        """A színben rövidebb kezünk, ha lophat, és legfeljebb annyi adója van, mint a
        partnerének: a lopása plusz aduütés (a hosszú adus kéz aduit a felső ütések
        már számolják)."""
        if not a.adu or sz == a.adu:
            return None
        k1, k2 = a.kezek
        h1, h2 = len(a.szin(k1, sz)), len(a.szin(k2, sz))
        if h1 == h2:
            return None
        L, M = (k1, k2) if h1 < h2 else (k2, k1)
        aL, aM = len(a.szin(L, a.adu)), len(a.szin(M, a.adu))
        return L if 0 < aL <= aM else None

    def _kereszt(sz):
        """KERESZTLOPAS: (A, Y) — A kezünk a `sz` színből üres, van adója, a partnere (B)
        hívhat belőle; és van egy másik mellékszín (Y), amelyből B üres, B-nek van adója, és
        A hívhat belőle. Y-ból a legtöbb lopást adó."""
        if not a.adu or sz == a.adu:
            return None, None
        for A in a.kezek:
            B = kovetkezo_ules(A, 2)
            if a.szin(A, sz) or not a.szin(A, a.adu) or not a.szin(B, sz) or not a.szin(B, a.adu):
                continue
            ys = [y for y in SZINEK if y not in (sz, a.adu) and not a.szin(B, y) and a.szin(A, y)]
            if ys:
                y = max(ys, key=lambda y: min(len(a.szin(A, y)), len(a.szin(B, a.adu))))
                if SZINEK.index(y) < SZINEK.index(sz) and not a.szin(A, sz) and not a.szin(B, y):
                    # ugyanaz a keresztlopás a másik színről nézve is: egyszer (a kisebb
                    # sorszámú SZ-nél) vesszük fel
                    return None, None
                return A, y
        return None, None

    def _kereszt_kiurit(sz):
        """KERESZTLOPAS_KIURITESSEL (a szerkesztő, 2026-12-15/16, 4E01 #12): mint a
        keresztlopás, de a lopó kezek egyikében (vagy mindkettőben) még egy szingli van a
        lopandó színben — ezt előbb kijátsszuk: a vesztőt kiadjuk (♥K), a nyerőt lehívjuk
        (♣Á). Vissza: (A, Y, KIURIT) — KIURIT a két szingli, előbb a vesztő, aztán a nyerő
        (a kiadás kontroll mellett); vagy (None, None, [])."""
        if not a.adu or sz == a.adu:
            return None, None, []
        for A in a.kezek:
            B = kovetkezo_ules(A, 2)
            sa = a.szin(A, sz)
            if len(sa) > 1 or not a.szin(A, a.adu) or len(a.szin(B, sz)) <= len(sa) \
                    or not a.szin(B, a.adu):
                continue
            ys = [y for y in SZINEK if y not in (sz, a.adu) and len(a.szin(B, y)) <= 1
                  and len(a.szin(A, y)) > len(a.szin(B, y)) and (sa or a.szin(B, y))]
            if not ys:
                continue
            y = max(ys, key=lambda y: min(len(a.szin(A, y)) - len(a.szin(B, y)), len(a.szin(B, a.adu))))
            if SZINEK.index(y) < SZINEK.index(sz):
                return None, None, []         # ugyanaz a másik színről: egyszer vesszük fel
            lapok = list(sa) + list(a.szin(B, y))

            def nyero(l):
                f = legnagyobb_kint(l.szin)
                return f is None or l.rang > f.rang
            return A, y, sorted(lapok, key=lambda l: nyero(l))
        return None, None, []

    _mk_tar: list = []

    def _mk():
        if not _mk_tar:
            _mk_tar.append(magas_kereszt(a))
        return _mk_tar[0]

    def nyerok_kezben(kez, sz):
        """A kéz lapjai a színben, amelyek minden kint lévő lapnál nagyobbak."""
        if kez is None:
            return []
        f = legnagyobb_kint(sz)
        return [l for l in a.szin(kez, sz) if f is None or l.rang > f.rang]

    def tobbletnyero_kez(sz):
        """Az a kezünk, amelynek a színben több nyerője van, mint ahány lapja a
        partnerének: a többletre a partner (a másik színekből) vesztőt dobhat."""
        for k in a.kezek:
            p = kovetkezo_ules(k, 2)
            if len(nyerok_kezben(k, sz)) > len(a.szin(p, sz)):
                return k
        return None

    def rovidebb_kez(sz):
        """A kezünk, amelyben a színből kevesebb lap van (egyenlőnél nincs)."""
        k1, k2 = list(a.kezek)
        n1, n2 = len(a.szin(k1, sz)), len(a.szin(k2, sz))
        return k1 if n1 < n2 else k2 if n2 < n1 else None

    def nyerok_rovid_elobb(sz):
        """A két kezünk nyerői a színben: előbb a rövidebb kézé (deblokk), aztán a másiké."""
        dk = rovidebb_kez(sz)
        if dk is None:
            return []
        nyk = kovetkezo_ules(dk, 2)
        return sorted(nyerok_kezben(dk, sz), key=lambda l: -l.rang) + \
            sorted(nyerok_kezben(nyk, sz), key=lambda l: -l.rang)

    def hivott_lap(sz):
        """A folyó ütés hívott lapja, ha az ütést VÉDŐ hívta ebben a színben, és még
        van kezünk, amely nem tett rá (a hozzátevési sémák helyzete)."""
        if not a.utes or a.utes[0][0] not in a.vedok or a.utes[0][1].szin != sz:
            return None
        tett = {u for u, _ in a.utes}
        if all(u in tett for u in a.kezek):
            return None
        return a.utes[0][1]

    def kint_kozvetlen_alatta(sz, f):
        """A legnagyobb kint lévő lap F alatt, ha köztük nincs a mi lapunk (a hívott
        figura sorozatának feltételezett párja: K-hívásnál a D)."""
        if f is None:
            return None
        alatta = [l for l in a.kint_szin(sz) if l.rang < f.rang]
        if not alatta:
            return None
        m = alatta[0]
        if any(m.rang < l.rang < f.rang for l in a.mi_szin(sz)):
            return None
        return m

    def kozvetlen_felette(sz, f):
        """A legkisebb lapunk F fölött, ha köztük nincs kint lévő lap."""
        if f is None:
            return None
        felette = [l for l in a.mi_szin(sz) if l.rang > f.rang]
        if not felette:
            return None
        m = felette[-1]
        if any(f.rang < l.rang < m.rang for l in a.kint_szin(sz)):
            return None
        return m

    def vesztore_szin(sz):
        """VESZTORE_VESZTO (BM A-13): a szín (X), amelynek a vesztőjére a lopó kéz (a
        kevesebb adus kezünk) SZ-ből dob. X-ben a lopó kéz rövidebb a partnerénél, és a
        partner X-többlete vesztő; SZ-ben a két kéz egyforma hosszú (különben a sima
        rövid kezes lopás is megy). A legtöbb vesztőt adó X."""
        if not a.adu or sz == a.adu:
            return None
        k1, k2 = list(a.kezek)
        a1, a2 = len(a.szin(k1, a.adu)), len(a.szin(k2, a.adu))
        if a1 == a2 or not min(a1, a2):
            return None
        L, H = (k1, k2) if a1 < a2 else (k2, k1)
        if len(a.szin(L, sz)) != len(a.szin(H, sz)) or len(a.szin(L, sz)) < 2:
            return None
        legjobb, db = None, 0
        for x in SZINEK:
            if x in (sz, a.adu):
                continue
            tobblet = len(a.szin(H, x)) - len(a.szin(L, x))
            if tobblet < 1:
                continue
            kint = a.kint_szin(x)
            vesztok = [l for l in a.szin(H, x)[len(a.szin(L, x)):] if kint and l.rang < kint[0].rang]
            if len(vesztok) > db:
                legjobb, db = x, len(vesztok)
        return legjobb

    def _vk(sz):
        """VESZTOCSERES_KIMAGASITAS (a szerkesztő, 2026-12-03, a 30./36. parti 3♥;
        általánosítva 2026-12-15, 4E01 #12): kikergetéses kimagasítás vesztőcserével.
        A két kéz lapjai együtt, csökkenő sorrendben: c1, c2, … k a legkisebb szám (1–3),
        amelyre c(k+1) fölött pontosan k kint lévő lap van; az első k lapunk a kikergető
        (bármelyik kézben lehet), c(k+1) és a kint lévő legnagyobb alatta lévő lap fölötti
        többi lapunk magas lesz. c1 nem lehet nyerő. A dobó kéz (H, adus) lapjai a színben
        mind kikergetők (a ♥K szingli a ♥10 9 8 3 2 mellett, kint ♥Á D B 7 6 5 4): ezeket
        hívjuk először, utána H üres, és a partner (P) kikergetőire valódi vesztőt dob
        (vesztőre vesztő) — ahány ilyen kör van, annyi vesztő kell. Hosszú lapok: P kis
        lapjai, amelyek a kikergető és a magas körök után maradnak (H kikergetőire P a
        legkisebbjeit teszi). Vissza: (H, P, k, M, KIK, MAGAS, KISERO, HOSSZU) vagy None."""
        from .tervfogas import dobas_koltseg
        if not a.adu or sz == a.adu:
            return None
        kint = sorted(a.kint_szin(sz), key=lambda l: -l.rang)
        mi = sorted(a.mi_szin(sz), key=lambda l: -l.rang)
        if not kint or not mi or mi[0].rang > kint[0].rang:
            return None
        k = next((kk for kk in range(1, min(3, len(mi) - 1) + 1)
                  if sum(1 for l in kint if l.rang > mi[kk].rang) == kk), None)
        if k is None:
            return None
        kik = mi[:k]
        masik = [l for l in kint if l.rang < mi[k].rang]
        hatar = masik[0].rang if masik else 0
        for H in a.kezek:
            P = next(u for u in a.kezek if u != H)
            hs = a.szin(H, sz)
            if not a.szin(H, a.adu) or any(l not in kik for l in hs):
                continue
            ps = sorted(a.szin(P, sz), key=lambda l: -l.rang)
            magas = [l for l in ps if l.rang > hatar and l not in kik]
            if not magas:
                continue
            kis = [l for l in ps if l not in kik and l not in magas]
            hosszu = kis[:len(kis) - len(hs)]
            # valódi vesztő H-ban: nem adu, nem nyerő, az eldobása nem csökkenti a színét
            veszto = 0
            for l in a.kezek[H]:
                if l.szin in (a.adu, sz) or not a.kint_szin(l.szin) or l.rang > a.kint_szin(l.szin)[0].rang:
                    continue
                if dobas_koltseg(a.szin(H, l.szin), a.szin(P, l.szin), a.kint_szin(l.szin), l) <= 1e-9:
                    veszto += 1
            if veszto < max(1, k - len(hs)):
                continue
            return H, P, k, magas[0], kik, magas, ps[-k:], hosszu
        return None

    def kiseroje(kez, sz, v):
        """A `v` figura kísérője a kézben: a legkisebb másik lap a színből (a szöktetéshez
        kell — a 38. tábla: az asztal ♠D954-éből a dobások elvitték a kis lapokat, és a ♠D
        a ♠K alá esett)."""
        if kez is None or v is None:
            return []
        masik = [l for l in a.szin(kez, sz) if l != v]
        return [masik[-1]] if masik else []

    def _valodi_vesztok(H, P, kihagy=None):
        """H valódi vesztői (a klasszikus vesztőszámolás): nem adu színenként H lapjainak
        száma, mínusz a két kéz felső lapjai (a kint lévők fölött), H hosszáig."""
        n = 0
        for t in "SHDC":
            if t in (a.adu, kihagy) or not a.szin(H, t):
                continue
            km = max((l.rang for l in a.kint_szin(t)), default=0)
            felso = sum(1 for l in a.szin(H, t) + a.szin(P, t) if l.rang > km)
            n += max(0, len(a.szin(H, t)) - felso)
        return n

    def _dh(sz):
        """DOBOHELY_VARAS (a szerkesztő, 2026-12-05): a védő hívja az `sz` színt, a még nem
        tett, a színből üres, adus kezünk (H) lopás helyett valódi vesztőt dob. Biztos
        forrást (a partner M lapját, a dobóhelyet) akkor teremt, ha az ütés után M fölött
        nem marad kint lap:
        C) az ütés eddigi legnagyobb lapja M fölött van, és rajta kívül nincs kint M-nél
           nagyobb (a ♦D lehívása vagy üttetése az Á, K után);
        B) a hívott lap M alatt van, M fölött egy lap van még kint, és a partner a
           negyedik kéz: vagy az a lap esik le, vagy M üt (a ♦10-re pikk, a ♦D üt).
        Feltétel: legalább két valódi vesztő (egy most, egy M-re) — egy vesztővel a
        dobás nem jobb a lopásnál (C), vagy találgatás (B). Ha M fölött az ütés után is
        marad kint lap (a ♦K-ra, a ♦D még kint), a dobás csak vesztőcsere, forrás nélkül:
        a séma nem alkalmazható. Vissza: (H, P, M, KISERO) vagy None."""
        if not a.adu or sz == a.adu or hivott_lap(sz) is None:
            return None
        tett = [u for u, _ in a.utes]
        for H in a.kezek:
            P = next(u for u in a.kezek if u != H)
            if H in tett or a.szin(H, sz) or not a.szin(H, a.adu) or not a.szin(P, sz):
                continue
            M = a.szin(P, sz)[0]                          # P legnagyobb még meglévő lapja
            ut_max = max((l.rang for _, l in a.utes if l.szin == sz), default=0)
            felett = [l for l in a.kint_szin(sz) if l.rang > M.rang]
            if ut_max > M.rang:
                if felett:
                    continue                              # D) csak vesztőcsere
            else:
                # B) a partner a negyedik kéz: H után a másik védő, aztán P. Csak ha P-nek
                # van kísérője: a magányos M a harmadik kéz nagyobb lapja alá esik (a 108.
                # tábla: ♦B egyedül, a ♦10-re pikk, Dél ♦D-je viszi a ♦B-t is)
                if len(felett) != 1 or len(tett) != 1 or P in tett or len(a.szin(P, sz)) < 2:
                    continue
            if _valodi_vesztok(H, P, sz) < 2:
                continue
            kisero = [l for l in a.szin(P, sz) if l != M]
            return H, P, M, ([kisero[-1]] if kisero else [])
        return None

    def _kvn(sz):
        """KVAZI_NAGY_LAP (a szerkesztő, 2026-12-10, a 101/102. tábla): nem adu színben egy
        lapunk (KN), amely fölött az ellenfeleknél pontosan egy lap van, mi nem tartunk
        nála nagyobbat, és ugyanabban a kézben mellette egy kísérő (KIS), amely nem vele
        egyenértékű (köztük kint lévő lap van — nem sorozat: a sorozat a kikergetés és a
        lopimpassz sémáié). Ha a kint lévő nagyobb lap kijön, a kísérőt tesszük alá, és KN
        kimagaslik: dobóhely egy vesztőnek. A 102. táblán az ♦Á, K után a ♦B8 a ♦D ellen.
        Vissza: (X, KN, KIS) vagy None."""
        if sz == a.adu:
            return None
        kint = a.kint_szin(sz)
        mi = a.mi_szin(sz)
        for X in a.kezek:
            for KN in a.szin(X, sz):
                felette = [l for l in kint if l.rang > KN.rang]
                if len(felette) != 1 or any(l.rang > KN.rang for l in mi):
                    continue
                kis = [l for l in a.szin(X, sz) if l.rang < KN.rang
                       and any(KN.rang > k.rang > l.rang for k in kint)]
                if kis:
                    return X, KN, kis[-1]
        return None

    def kvn_kez(sz):
        v = _kvn(sz)
        return v[0] if v else None

    def kvn_lap(sz):
        v = _kvn(sz)
        return [v[1]] if v else []

    def kvn_kisero(sz):
        v = _kvn(sz)
        return [v[2]] if v else []

    def dh_kez(sz):
        v = _dh(sz)
        return v[0] if v else None

    def dh_dobohely(sz):
        v = _dh(sz)
        return [v[2]] if v else []

    def dh_kiserok(sz):
        v = _dh(sz)
        return list(v[3]) if v else []

    def vk_kez(sz):
        v = _vk(sz)
        return v[0] if v else None

    def vk_szam(sz):
        v = _vk(sz)
        return v[2] if v else 0

    def vk_dobohely(sz):
        v = _vk(sz)
        return [v[3]] if v else []

    def vk_kiserok(sz):
        v = _vk(sz)
        return list(v[6]) if v else []

    def vk_kikergeto(sz):
        v = _vk(sz)
        return list(v[4]) if v else []

    def vk_magas(sz):
        v = _vk(sz)
        return list(v[5]) if v else []

    def vk_hosszu(sz):
        v = _vk(sz)
        return list(v[7]) if v else []

    def vesztore_adu_kez(sz):
        """VESZTORE_ADU (a szerkesztő, 2026-12-02, a 30. parti 3♥): a védő `sz`-t hív, és
        a még nem tett kezünk (H) ebből a színből üres, adus. Lopás helyett vesztőt dob, ha
        (1) a lopás után elveszhet az adukontroll: H adui a lopás után legfeljebb annyian
        vannak, mint a kint lévő aduk (rosszabb esetben egy kézben), és a védők a színt
        újra hívhatják; (2) van H-ban valódi vesztő: nem adu, nem nyerő, és az eldobása a
        színe ütéseit nem csökkenti (DOBAS_POTENCIAL). Hogy jobb-e, a szimuláció dönti el
        (HIVASRA_TETT_LAP); a dobóhely ellopása a védőknek akkor sem ér pluszütést, ha az
        adujuk amúgy is ütne — ezt is a szimuláció méri. Vissza: H vagy None."""
        from .tervfogas import dobas_koltseg
        from .tervkonyvelo import SZABALY as _SZ
        if not _SZ["VESZTORE_ADU"] or not a.adu or sz == a.adu or hivott_lap(sz) is None:
            return None
        kint_adu = a.kint_szin(a.adu)
        if not kint_adu or not [l for l in a.kint_szin(sz) if l not in {x for _, x in a.utes}]:
            return None
        tett = {u for u, _ in a.utes}
        hatra = [u for u in a.kezek if u not in tett]
        jelolt = [u for u in hatra if not a.szin(u, sz) and a.szin(u, a.adu)]
        if not jelolt:
            return None
        H = max(jelolt, key=lambda u: len(a.szin(u, a.adu)))
        if len(a.szin(H, a.adu)) - 1 > len(kint_adu):
            return None
        P = next(u for u in a.kezek if u != H)
        for l in a.kezek[H]:
            if l.szin in (a.adu, sz) or not a.kint_szin(l.szin) or l.rang > a.kint_szin(l.szin)[0].rang:
                continue
            if dobas_koltseg(a.szin(H, l.szin), a.szin(P, l.szin), a.kint_szin(l.szin), l) <= 1e-9:
                return H
        return None

    def lopo_kez():
        """A kevesebb adus kezünk (egyenlőnél nincs)."""
        if not a.adu:
            return None
        k1, k2 = list(a.kezek)
        a1, a2 = len(a.szin(k1, a.adu)), len(a.szin(k2, a.adu))
        return None if a1 == a2 else (k1 if a1 < a2 else k2)

    from . import tervbedobas as _bd

    return {
        # a védő hívására tett lapjaink (hozzátevési sémák, pl. Bath-csel)
        "hivott_lap": hivott_lap,
        # vesztőre vesztő (BM A-13)
        "vesztore_szin": vesztore_szin,
        "lopo_kez": lopo_kez,
        "vesztore_adu_kez": vesztore_adu_kez,
        "kiseroje": kiseroje,
        "dh_kez": dh_kez, "dh_dobohely": dh_dobohely, "dh_kiserok": dh_kiserok,
        "kvn_kez": kvn_kez, "kvn_lap": kvn_lap, "kvn_kisero": kvn_kisero,
        "vk_kez": vk_kez, "vk_szam": vk_szam, "vk_dobohely": vk_dobohely, "vk_kiserok": vk_kiserok,
        "vk_kikergeto": vk_kikergeto, "vk_magas": vk_magas, "vk_hosszu": vk_hosszu,
        "figura": lambda l: l is not None and l.rang >= 11,
        "szin_kezben": lambda kez, sz: a.szin(kez, sz) if (kez and sz) else [],
        "kint_kozvetlen_alatta": kint_kozvetlen_alatta,
        "kozvetlen_felette": kozvetlen_felette,
        # elimináció és bedobás (a szerkesztő 2026-11-21, BM A-6 #1)
        "eliminalhato": lambda sz: _bd.eliminalhato(a, sz),
        "eliminalo_lapok": lambda sz: _bd.eliminalo_lapok(a, sz),
        "kenyszer_szinek": lambda sz: _bd.kenyszer_szinek(a, sz),
        "bedobo_kiad": lambda sz: _bd.bedobo_kiad(a, sz),
        "villa_felol": lambda sz: _bd.villa_felol(a, sz),
        "lopva_eliminalando": lambda sz: _bd.lopva_eliminalando(a, sz),
        "tartalek_szinek": lambda sz: _bd.tartalek_szinek(a, sz),
        # FIGURAPAR_IMPASSZ_LOPIMPASSZ, LOPIMPASSZ (a szerkesztő, 2026-12-08)
        "fp_szerep": lambda sz, n: (_figurapar(a, sz) or {}).get(n),
        "li_szerep": lambda sz, n: (_lopimpassz(a, sz) or {}).get(n),
        # BESZORITAS (a szerkesztő, 2026-12-08)
        "bsz_szerep": lambda sz, n: (_beszoritas(a, sz) or {}).get(n),
        "vb_szerep": lambda sz, n: (_vetkozteto(a, sz) or {}).get(n),
        "elok_szin": lambda sz, i: (_bd.elok_elim(a, sz)[i:i + 1] or [(None,) * 5])[0][0],
        "elok_lopo": lambda sz, i: (_bd.elok_elim(a, sz)[i:i + 1] or [(None,) * 5])[0][1],
        "elok_hivo": lambda sz, i: (_bd.elok_elim(a, sz)[i:i + 1] or [(None,) * 5])[0][2],
        "elok_nyerok": lambda sz, i: list((_bd.elok_elim(a, sz)[i:i + 1] or [(None, None, None, [], 0)])[0][3]),
        "elok_db": lambda sz, i: (_bd.elok_elim(a, sz)[i:i + 1] or [(None, None, None, [], 0)])[0][4],
        "elok_szinek": lambda sz: len(_bd.elok_elim(a, sz)),
        "sajat_lopva_szin": lambda sz: (_bd.sajat_lopva(a, sz) or (None,) * 5)[0],
        "sajat_lopva_lopo": lambda sz: (_bd.sajat_lopva(a, sz) or (None,) * 5)[1],
        "sajat_lopva_hivo": lambda sz: (_bd.sajat_lopva(a, sz) or (None,) * 5)[2],
        "sajat_lopva_nyerok": lambda sz: (_bd.sajat_lopva(a, sz) or (None, None, None, [], 0))[3],
        "sajat_lopva_db": lambda sz: (_bd.sajat_lopva(a, sz) or (None, None, None, [], 0))[4],
        # a kéz hossza a színben a folyó ütés követése után
        "kezhossz_k": lambda k, sz: len(_bd._szin(a, k, sz)) if k else 0,
        "kihagy": lambda xs, n: list(xs)[max(0, n):],
        "hosszu_adus_kez": lambda: (max(a.kezek, key=lambda k: len(a.szin(k, a.adu)))
                                    if a.adu and len({len(a.szin(k, a.adu)) for k in a.kezek}) == 2 else None),
        "adu_marad": lambda: _bd.adu_marad(a),
        "rovidebb_kez": rovidebb_kez,
        "nyerok_rovid_elobb": nyerok_rovid_elobb,
        # feltételes érték: ha(feltétel, akkor, különben)
        "ha": lambda f, x, y: x if f else y,
        "nyerok_kezben": nyerok_kezben,
        "tobbletnyero_kez": tobbletnyero_kez,
        "legnagyobb_kint": legnagyobb_kint,
        "rovid_adu_lopo": rovid_adu_lopo,
        "kereszt_lopo": lambda sz: _kereszt(sz)[0],
        "kereszt_szin": lambda sz: _kereszt(sz)[1],
        "kereszt_kiurit_lopo": lambda sz: _kereszt_kiurit(sz)[0],
        "kereszt_kiurit_szin": lambda sz: _kereszt_kiurit(sz)[1],
        "kereszt_kiurit_lapok": lambda sz: _kereszt_kiurit(sz)[2],
        # MAGAS_KERESZTLOPAS: a szerepek (mk("RX") stb.), és a kéz i-edik lopásának színe
        "mk": lambda nev: (_mk() or {}).get(nev),
        "mk_szin": lambda k, i: (lambda s: s[i] if i < len(s) else None)(
            (((_mk() or {}).get("SOR")) or {}).get(k) or []),
        "kint_db": lambda sz: len(a.kint_szin(sz)) if sz else 0,
        "adu": lambda: a.adu,
        # LOPAS_ROVID_ELELOPASSAL (a szerkesztő, 2026-12-15): az első mellékszín (nem SZ és
        # nem adu), amelyben nincs kontrollunk — sem a legnagyobb kint lévő lap fölötti
        # lapunk, sem adus kezünk, amely üres a színben —, vagy None
        "kontroll_hiany": lambda sz, adu: _kontroll_hiany(a, sz, adu),
        "min_adu": lambda: min(len(a.szin(k, a.adu)) for k in a.kezek) if a.adu else 0,
        "fele_felfele": lambda n: -(-n // 2),
        # a kéz lapjai a színben F alatt, felülről
        "kicsik_kezben": lambda kez, sz, f: [l for l in a.szin(kez, sz) if f is None or l.rang < f.rang] if kez else [],
        "elejen": lambda xs, n: list(xs)[:max(0, n)],
        # a hiányzó ütések száma (a cél a felső ütéseken felül)
        "hiany": lambda: max(0, a.cel - sum(a.biztos_utesek(sz) for sz in SZINEK)),
        "min": min,
        "max": max,
        "felettunk": felettunk,
        "felettunk_kezben": felettunk_kezben,
        "kozvetlen_alatta": kozvetlen_alatta,
        "legnagyobb_alatta_kezben": legnagyobb_alatta_kezben,
        "sorozat_lefele": sorozat_lefele,
        "rovidebb_adus_kez": rovidebb_adus_kez,
        "keze": lambda l: a.keze(l) if l is not None else None,
        "partner": lambda k: kovetkezo_ules(k, 2) if k else None,
        "bal": lambda k: kovetkezo_ules(k, 1) if k else None,
        "jobb": lambda k: kovetkezo_ules(k, 3) if k else None,
        "hossz": lambda x: len(x) if x is not None else 0,
        "kezhossz": lambda k, sz: len(a.szin(k, sz)) if k else 0,
        "adu_kezben": lambda k: len(a.szin(k, a.adu)) if (k and a.adu) else 0,
        # a kéz átmenetei a színen kívül (durva becslés, lásd tervkonyvelo.atmenet_szam)
        "atmenetek": lambda k, sz: _atmenetek(a, k, sz),
        # a kéz lopásra használható aduja: ha a folyó ütés aduhívás, és a kéz még nem
        # tett, egy aduja a követésre megy (BM A-2 #3: ♥9 indul, az asztal ♥432-jéből
        # egy már nem lop)
        "adu_szabad": lambda k: max(0, (len(a.szin(k, a.adu)) if (k and a.adu) else 0)
                                    - (1 if k and a.adu and a.kovetes.get(k) == a.adu
                                       and a.szin(k, a.adu) else 0)),
        # a kiadások után a védő aduval válaszolhat (az optimális védő megteszi, ha a
        # lopó kéz aduit ez fogyasztja): ennyi aduval kevesebb marad a lopásra
        "aduvisszahivas": lambda n: n if (a.adu and a.kint_szin(a.adu)) else 0,
        "nem_adu": lambda sz: sz != a.adu,
        # a rövidebb kezünk (a színben) lophat: van adója
        "lophat": lambda sz: bool(a.adu) and sz != a.adu and any(
            len(a.szin(k, sz)) < len(a.szin(kovetkezo_ules(k, 2), sz)) and a.szin(k, a.adu)
            for k in a.kezek),
        "van": lambda x: x is not None and x != [],
        "elso": lambda xs: xs[:1],
        "tobbi": lambda xs: xs[1:],
    }


def jellemzok(allas: Allas) -> dict[str, dict]:
    """A felismerés jellemzői színenként (olcsó, a látott lapokból): a hosszak, a
    biztos ütések, a szín legfeljebb hány ütést adhat, lophat-e a rövid kéz."""
    fog = fogalmak(allas)
    ki = {}
    for sz in SZINEK:
        hx = len(allas.szin(allas.felvevo, sz))
        hy = len(allas.szin(allas.asztal, sz))
        if not hx and not hy:
            continue
        ki[sz] = {"hossz": (hx, hy), "biztos": allas.biztos_utesek(sz),
                  "legfeljebb": max(hx, hy), "lophat": fog["lophat"](sz),
                  "adu": sz == allas.adu}
    return ki


def problemakep(allas: Allas, hiany: int, tartalek: int) -> str:
    """Egy sor: a hiány és a színek, ahonnan a hiányzó ütés jöhet."""
    jel = jellemzok(allas)
    forras = [f"{'♠♥♦♣'['SHDC'.index(sz)]}" + (" (adu)" if j["adu"] else "")
              + (" lophat" if j["lophat"] else "")
              + f" +{j['legfeljebb'] - j['biztos']}"
              for sz, j in jel.items() if j["legfeljebb"] > j["biztos"]]
    return (f"hiány {hiany}, tartalék {tartalek}; ahonnan jöhet: "
            + (", ".join(forras) if forras else "sehonnan"))


# --- 3. A sémák betöltése -------------------------------------------------------------

@dataclass
class TechnikaSema:
    azon: str
    nev: str
    szerepek: dict
    alkalmazhato: list
    korok: list
    siker: str
    kudarc_koltseg: int
    hozam: int | str             # állandó, vagy kifejezés (a példány szerepeiből)
    hasznal: list
    elfogyaszt: list
    fajta: str = "kotta"        # kotta: a körök a sémában; elemzo: az egyszínű elemző kezelése
    celok: dict = field(default_factory=dict)
    # felismerés: a helyzetben érdemes-e egyáltalán számolni vele (az alkalmazhatóság
    # azt mondja meg, hogy a lapokon lehetséges-e)
    felismeres: list = field(default_factory=list)
    # hozzátevési séma (fajta: hozzatevesi): a még nem tett kezünk lapja a védő hívására
    hozzatetel: str | None = None
    rovid: str | None = None
    megtart: list = field(default_factory=list)
    # ELOZETES (a szerkesztő, 2026-12-10, a 101. tábla): a feltételes forrás becsült esélye
    # a terv előzetes esélyében (a végrehajtásban a `siker` marad) — pl. a kvázi nagy lap
    # csak akkor üt, ha a védők hívják a színt, és a nagy lap helyét eltaláljuk
    elozetes: float | None = None
    # PARAMETERES_SEMA (a szerkesztő, 2026-12-14, 4U01 #2): a séma egy paramétere a tervből jön
    # (pl. N: a kimagasítandó lapok száma) — a példányok 1..max értékkel készülnek; a max
    # kifejezés a fogalmak nyelvén (a szerepek előtt számoljuk)
    parameter: dict = field(default_factory=dict)
    # a paraméter legkisebb értéke (alapból 1; a kikergetéses kimagasításnál 0: a hosszú
    # lapok nélküli változat is jelölt)
    parameter_tol: int = 1
    # BIZTOS_HA (2026-12-19, a LOPAS_ROVID összevonása): a példány biztos egység, ha ez a
    # kifejezés a szerepein igaz (pl. "KIAD == 0": kiadás nélkül nincs rejtett feltétel)
    biztos_ha: str | None = None


ELOZETES = __import__("os").getenv("KIBIC_K_ELOZETES", "1") != "0"


def _yaml(ut: Path):
    import yaml
    return yaml.safe_load(ut.read_text(encoding="utf-8")) or []


def _fuggoseg_szerint(szerepek: dict) -> dict:
    """A szerepek sorrendje úgy, hogy mindegyik a hivatkozott szerepei után álljon (a
    szerepek sorban értékelődnek); egyébként a megadott sorrend marad."""
    import re as _re
    nevek = set(szerepek)
    fugg = {n: {x for x in _re.findall(r"[A-Za-z_][A-Za-z0-9_]*", str(k)) if x in nevek and x != n}
            for n, k in szerepek.items()}
    ki: dict = {}
    while len(ki) < len(szerepek):
        n = next((n for n in szerepek if n not in ki and fugg[n] <= set(ki)), None)
        if n is None:                         # körkörös hivatkozás: a maradék eredeti sorrendben
            ki.update({n: szerepek[n] for n in szerepek if n not in ki})
            break
        ki[n] = szerepek[n]
    return ki


def technikak_betoltese(konyvtar: Path = SEMA_KONYVTAR) -> dict[str, TechnikaSema]:
    """A technikasémák (öröklés: `valtozat` + `alap` + `felulir`)."""
    ki = {}
    for azon, d in sema_feloldas(konyvtar).items():
        ki[azon] = TechnikaSema(azon, d.get("nev", azon), d.get("szerepek") or {},
                                d.get("alkalmazhato") or [], d.get("korok") or [],
                                d.get("siker") or "False", int(d.get("kudarc_koltseg", 0)),
                                d.get("hozam", 1), d.get("hasznal") or [],
                                d.get("elfogyaszt") or [], d.get("fajta", "kotta"),
                                d.get("celok") or {}, d.get("felismeres") or [],
                                d.get("hozzatetel"), d.get("rovid"), d.get("megtart") or [],
                                None if d.get("elozetes") is None or not ELOZETES else float(d["elozetes"]),
                                d.get("parameter") or {}, int(d.get("parameter_tol", 1)),
                                d.get("biztos_ha"))
    return ki


def sema_feloldas(konyvtar: Path = SEMA_KONYVTAR) -> dict[str, dict]:
    """A sémák feloldott alakja (az öröklés után) — a technikak_betoltese és a tervtár
    importja (a változat szerepei, feltételei, körei is teljesen) közös forrása."""
    nyers: dict[str, dict] = {}
    for sor in _yaml(konyvtar / "technikak.yaml"):
        azon = sor.get("technika") or sor.get("valtozat")
        nyers[azon] = sor

    def kesz(azon: str) -> dict:
        s = nyers[azon]
        if "alap" not in s:
            return dict(s)
        d = copy.deepcopy(kesz(s["alap"]))
        for kulcs, ertek in s.items():
            if kulcs in ("alap", "valtozat", "felulir"):
                continue
            d[kulcs] = ertek
        # A felülírás (2026-12-19, a sémacsaládok): a `szerepek` az alapéval összefésül (a
        # felülírt a helyén, az új a végén; aztán függőségi sorrend); `<kulcs>_elotte`: lista az alapé
        # elé (pl. `korok_elotte`: előkészítő körök), `<kulcs>_plusz`: lista az alapé
        # után; minden más kulcs cserél.
        for kulcs, ertek in copy.deepcopy(s.get("felulir") or {}).items():
            if kulcs == "szerepek" and isinstance(ertek, dict):
                d["szerepek"] = _fuggoseg_szerint({**(d.get("szerepek") or {}), **ertek})
            elif kulcs.endswith("_elotte"):
                d[kulcs[:-7]] = list(ertek) + list(d.get(kulcs[:-7]) or [])
            elif kulcs.endswith("_plusz"):
                d[kulcs[:-6]] = list(d.get(kulcs[:-6]) or []) + list(ertek)
            else:
                d[kulcs] = ertek
        return d

    return {azon: kesz(azon) for azon in nyers}


def biztos_siker(p) -> bool:
    """A példány sikere nem függ a rejtett lapoktól: `siker: "True"`, vagy a séma
    `biztos_ha` feltétele igaz a példány szerepein."""
    if str(p.sema.siker).strip() == "True":
        return True
    bh = getattr(p.sema, "biztos_ha", None)
    if not bh:
        return False
    try:
        return bool(kifejezes(bh, dict(p.szerepek)))
    except Exception:                        # noqa: BLE001 — értelmezhetetlen: nem biztos
        return False


def mod_technikak(modok, konyvtar: Path = SEMA_KONYVTAR) -> set[str]:
    """A játékmódok (jatekmodok.yaml `taktika`) technikái, a változataikkal együtt."""
    sorok = {s["jatekmod"]: s for s in _yaml(konyvtar / "jatekmodok.yaml") if "jatekmod" in s}
    ki = set()
    for m in modok:
        ki |= set(sorok.get(m, {}).get("taktika") or [])
    nyers = _yaml(konyvtar / "technikak.yaml")
    valt = True
    while valt:
        valt = False
        for s in nyers:
            if s.get("valtozat") and s.get("alap") in ki and s["valtozat"] not in ki:
                ki.add(s["valtozat"])
                valt = True
    return ki


def strategiak_betoltese(konyvtar: Path = SEMA_KONYVTAR) -> tuple[dict, list]:
    sorok = _yaml(konyvtar / "strategiak.yaml")
    strat, szab = {}, []
    if isinstance(sorok, dict):
        sorok = [sorok]
    for sor in sorok:
        if "strategia" in sor:
            strat[sor["strategia"]] = sor
        elif "szabalyok" in sor:
            szab += sor["szabalyok"]
    return strat, szab


# --- 4. Példányok: a technika a konkrét lapokon ---------------------------------------

@dataclass
class Kor:
    """A kotta egy köre, a konkrét lapokkal."""
    fajta: str                 # lehiv / impassz / lop
    szin: str
    lap: Lap | None = None     # lehiv / impassz: a mi lapunk
    hivo: str | None = None    # impassz / lop: a hívó kéz
    lopo: str | None = None    # lop: a lopó kéz
    csak_ha_siker: bool = False
    begyujtes: bool = False    # a biztos nyerők lehívása (halasztható)
    dob: str | None = None     # kiad: a partner, ha a színből üres, ebből a színből dob
                               # (vesztőre vesztő, BM A-13)
    # ÁGAS KÖRÖK (a szerkesztő, 2026-12-08, a 73. tábla): a kör csak akkor fut, ha az
    # egység ága ez („fed”: a védő figurát tett, az ász ütött; „nem”: a kis lap ütött)
    ag: str | None = None
    # az ágat eldöntő kör (impassz): ha ez a lapunk ütött, az ág „fed”, különben „nem”
    ag_lap: Lap | None = None
    # VETKOZTETO_BESZORITAS: „parlap” — a hívó kéz a `lap`-ot hívja, a partner a `fole`
    # lapot teszi (átütés vagy kicsi); „szamol” — az ágat a kint maradt lapok száma dönti el a színben
    # (az egység létrehozásakor a hosszú kéz hossza: `ag_n`)
    fole: "Lap | None" = None
    ag_n: int | None = None
    # FELTETELES_LOPAS (a szerkesztő, 2026-12-14): „kint_tobb” — a lopás köre csak akkor fut,
    # ha a védőknél a színben több lap maradt, mint ahány nyerőnk még van benne (a
    # megfigyelés dönti el, hány lopás kell: 3-3-nál egy és egy biztonsági, 4-2-nél kettő)
    amig: str | None = None
    # BEDOBAS_SZAKASZOK (a szerkesztő, 2026-12-19, 4D01 #26): a kör a kiaduzás után jön
    # (az elimináció és a kiadás között a kiaduzás)
    kiaduzas_utan: bool = False
    # BEDOBAS_FEDES: a kiadás a villa felé, a partner a második kéz lapját fedi
    fedes: bool = False


@dataclass
class Peldany:
    sema: TechnikaSema
    szin: str
    szerepek: dict
    korok: list[Kor]
    hasznal: set[Lap]
    elfogyaszt: set[Lap]
    relevans: set[Lap] = field(default_factory=set)   # a `siker`-ben szereplő kint lévő lapok
    hozam: int = 1                                     # a séma hozama ezen a példányon

    @property
    def nev(self) -> str:
        return f"{self.sema.azon} {self.szin}"

    @property
    def rovid(self) -> str:
        if self.sema.fajta == "elemzo" and self.szerepek.get("aduval"):
            sz = self.szerepek
            return (f"♥♠♦♣ adu + {'♠♥♦♣'['SHDC'.index(self.szin)]} együtt "
                    f"({sz['k']} ütés, ≤{sz['m']} vesztés)").replace("♥♠♦♣ ", "")
        if self.sema.fajta == "elemzo":
            sz = self.szerepek
            lop = sz.get("lop_x", 0) + sz.get("lop_y", 0)
            if sz.get("maradek"):
                return (f"{'♠♥♦♣'['SHDC'.index(self.szin)]} színkezelés ({sz['k']} ütés {sz['n']} körben, "
                        f"≤{sz['m']} vesztés) + a maradék lopása")
            return (f"{'♠♥♦♣'['SHDC'.index(self.szin)]} színkezelés ({sz['k']} ütés, ≤{sz['m']} vesztés"
                    + (f", {lop} lopás" if lop else "") + ")")
        r = {"EJTES": "ejtés", "IMPASSZ_VILLA": "impassz", "IMPASSZ_ATENGEDES": "impassz",
             "IMPASSZ_RAHIVAS": "impassz ráhívással",
             "IMPASSZ_ATENGEDES_FELSO_ELOBB": "impassz (felső előbb)",
             "LOPASOS_KIMAGASITAS": "lopásos kimagasítás",
             "LOPAS_ROVID_KEZBEN": "lopás a rövid kézben",
             "KERESZTLOPAS": "keresztlopás",
             "LOPASOS_KIMAGASITAS_HOSSZ": "lopásos kimagasítás (hosszú lap)",
             "SZOKTETES": "szöktetés", "SZOKTETES_FELSO_ELOBB": "szöktetés (felső előbb)",
             "VESZTOCSERE": "vesztőcsere (dobás)",
             "VESZTOCSERES_KIMAGASITAS": "kimagasítás vesztőcserével",
             "DOBOHELY_VARAS": "dobóhely (vesztőre vesztő)",
             "KVAZI_NAGY_LAP": "kvázi nagy lap",
             "LOPAS_ROVID_KIENGEDESSEL": "lopás a rövid kézben (kiengedéssel, a felső lap a végén)",
             "BEDOBAS": "bedobás", "BEDOBAS_IMPASSZ": "impassz bedobással", "ASZTALFORDITAS": "asztalfordítás (lopás a hosszú adus kézben)"}.get(self.sema.azon, self.sema.rovid or self.sema.azon)
        if self.sema.azon == "LOPAS_ROVID_KEZBEN" and self.szerepek.get("KIAD"):
            r = "lopás a rövid kézben (kiadás után)"
        if self.sema.azon in ("BEDOBAS", "BEDOBAS_IMPASSZ"):
            el = sorted({l.szin for l in self.szerepek.get("ELIM", [])}, key="SHDC".index)
            k = self.szerepek.get("K", [])
            resz = ([f"elimináció: {''.join('♠♥♦♣'['SHDC'.index(x)] for x in el)}"] if el else []) + \
                   ([f"kényszer: {''.join('♠♥♦♣'['SHDC'.index(x)] for x in k)}"] if k else [])
            if resz:
                r += f" ({'; '.join(resz)})"
        if self.sema.parameter:
            (pn, _), = self.sema.parameter.items()
            r = r[:-1] + f", {pn}={self.szerepek.get(pn)})" if r.endswith(")") else r + f" ({pn}={self.szerepek.get(pn)})"
        cel = self.szerepek.get("CELSZIN")
        if cel:
            r = r.replace("(dobás)", f"(dobás: {'♠♥♦♣'['SHDC'.index(cel)]})")
        return f"{'♠♥♦♣'['SHDC'.index(self.szin)]} {r}"

    def siker_kornyezet(self) -> dict:
        return dict(self.szerepek, SZ=self.szin)


def _lapok(ertek) -> list[Lap]:
    if ertek is None:
        return []
    if isinstance(ertek, Lap):
        return [ertek]
    return [l for l in ertek if isinstance(l, Lap)]


def _parameteres(sema: TechnikaSema, fog: dict):
    """A színek, és a paraméteres sémánál a paraméter értékei (1..max): (szín, környezet)."""
    for sz in SZINEK:
        if not sema.parameter:
            yield sz, dict(fog, SZ=sz)
            continue
        (nev, kif), = sema.parameter.items()
        try:
            felso = int(kifejezes(str(kif), dict(fog, SZ=sz)))
        except (TypeError, AttributeError, ValueError):
            continue
        for n in range(getattr(sema, "parameter_tol", 1), felso + 1):
            yield sz, dict(fog, SZ=sz, **{nev: n})


def parameter_ertek(p: "Peldany"):
    """A paraméteres séma példányának paramétere (más sémánál None)."""
    if not getattr(p.sema, "parameter", None):
        return None
    (nev, _), = p.sema.parameter.items()
    return p.szerepek.get(nev)


def peldanyok(allas: Allas, technikak: dict[str, TechnikaSema]) -> list[Peldany]:
    """Minden technika minden színre, ahol az alkalmazhatósága igaz."""
    fog = fogalmak(allas)
    ki = []
    for sema in technikak.values():
        if sema.fajta != "kotta":
            continue                           # az elemzős technikák példányait a tervező állítja
        for sz, kor in _parameteres(sema, fog):
            try:
                for nev, kif in sema.szerepek.items():
                    kor[nev] = kifejezes(kif, kor)
                if not all(kifejezes(f, kor) for f in sema.alkalmazhato):
                    continue
                if not all(kifejezes(f, kor) for f in sema.felismeres):
                    continue
                korok = []
                for k in sema.korok:
                    db = int(kifejezes(str(k.get("ismetles", 1)), kor))
                    lapok = _lapok(kifejezes(k.get("lap"), kor)) if k.get("lap") else []
                    if k["fajta"] == "lehiv" and len(lapok) > 1:
                        # a rövidebb kéz lapjai előbb (deblokkolás)
                        # színenként (a lista sorrendjében), azon belül a rövidebb kéz előbb
                        elso = {}
                        for l in lapok:
                            elso.setdefault(l.szin, len(elso))
                        lapok.sort(key=lambda l: (elso[l.szin], len(allas.szin(allas.keze(l), l.szin)), -l.rang))
                    for i in range(db):
                        lap_i = lapok[i] if i < len(lapok) else None
                        kor_szin = lap_i.szin if lap_i is not None else \
                            (kifejezes(k["szin"], kor) if k.get("szin") else sz)
                        korok.append(Kor(k["fajta"], kor_szin, lap=lap_i,
                                         hivo=kifejezes(k.get("hivo"), kor) if k.get("hivo") else None,
                                         lopo=kifejezes(k.get("lopo"), kor) if k.get("lopo") else None,
                                         csak_ha_siker=k.get("csak_ha") == "siker",
                                         begyujtes=bool(k.get("begyujtes")),
                                         dob=kifejezes(k.get("dob"), kor) if k.get("dob") else None,
                                         ag=k.get("ag"),
                                         ag_lap=kifejezes(k.get("ag_lap"), kor) if k.get("ag_lap") else None,
                                         fole=(_lapok(kifejezes(k.get("fole"), kor)) or [None])[0]
                                         if k.get("fole") else None,
                                         ag_n=int(kifejezes(str(k.get("ag_n")), kor)) if k.get("ag_n") else None,
                                         amig=k.get("amig"),
                                         kiaduzas_utan=k.get("utan") == "kiaduzas",
                                         fedes=bool(kifejezes(k.get("fedes"), kor)) if k.get("fedes") else False))
                hasznal = {l for x in sema.hasznal for l in _lapok(kifejezes(x, kor))}
                elfogy = {l for x in sema.elfogyaszt for l in _lapok(kifejezes(x, kor))}
            except KifejezesHiba:
                raise
            except (TypeError, AttributeError):
                continue                       # a szerep nem értelmezhető ebben a színben
            szerepek = {n: kor[n] for n in (*sema.parameter, *sema.szerepek)}
            relevans = {l for v in szerepek.values() for l in _lapok(v if isinstance(v, list) else [v])
                        if l in allas.kint}
            hozam = int(kifejezes(str(sema.hozam), kor))
            if hozam <= 0:
                continue
            ki.append(Peldany(sema, sz, szerepek, korok, hasznal, elfogy, relevans, hozam))
    return ki


# --- 5. Hozzátevési sémák: a védő hívására tett lapjaink --------------------------------

@dataclass
class Hozzatetel:
    """Egy hozzátevési séma a folyó ütésre: a még nem tett kezeink teendője."""
    sema: TechnikaSema
    szin: str
    szerepek: dict
    teendo: str                       # kicsi
    megtart: set = field(default_factory=set)   # a lapjaink, amelyeket a terv megtart (fogás)

    @property
    def nev(self) -> str:
        return f"{self.sema.azon} {self.szin}"

    @property
    def rovid(self) -> str:
        return f"{'♠♥♦♣'['SHDC'.index(self.szin)]} {self.sema.rovid or self.sema.azon}"


def hozzatetelek(allas: Allas, technikak: dict[str, TechnikaSema]) -> list[Hozzatetel]:
    """A hozzátevési sémák, amelyek a folyó ütésben alkalmazhatók."""
    if not allas.utes:
        return []
    fog = fogalmak(allas)
    ki = []
    for sema in technikak.values():
        if sema.fajta != "hozzatevesi":
            continue
        for sz, kor in _parameteres(sema, fog):
            try:
                for nev, kif in sema.szerepek.items():
                    kor[nev] = kifejezes(kif, kor)
                if not all(kifejezes(f, kor) for f in sema.alkalmazhato):
                    continue
            except KifejezesHiba:
                raise
            except (TypeError, AttributeError):
                continue
            megtart = {l for x in sema.megtart for l in _lapok(kifejezes(x, kor))}
            ki.append(Hozzatetel(sema, sz, {n: kor[n] for n in sema.szerepek}, sema.hozzatetel or "kicsi",
                                 megtart))
    return ki
