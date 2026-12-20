"""
A kibic tervműhelye: `POST /v1/bridge/plan` és `POST /v1/bridge/step` (2026-11-18).

Az MB tanári asztalához, lépésenkénti vizsgálatra — a BridzsRobot tervműhelyének
szerződése szerint (docs/TERVMUHELY_API.md), hogy az MB ugyanúgy hívhassa:

  * a kérés a `/play` borítéka (látható kezek, lejátszás, legális lapok);
  * `/plan`: a felvevő játékterve (a tervkönyvelő, `motor/tervkonyvelo.py`) — a
    jelölt tervek esélye sorsolt világokon, DD-védők ellen, a választott terv
    egységei és körei; lapot nem ad (`action: null`);
  * `/step`: a terv következő lapja és az indoka (melyik egység melyik köre,
    átmenet, adukör, megfigyelés). Ha az aktív terv hiányzik, vagy a
    lejátszás nem a folytatása, előbb újratervez (mint Robi „combined” módja).

A terv a parti felvevőjéhez tartozik (az asztal lapjai is az övé): kulcsa a
mérkőzés, az asztal, a parti és a felvevő — az MB-nek nem kell azonosítót
tárolnia. A terv fájlban van (`KIBIC_TERVMUHELY_TAR`, partinként egy JSON és egy
olvasható HTML), így a kibic újraindítás után is folytatja.

A lépéskérés menete (a szerkesztő, 2026-11-18):
  1. azonosítás; ha nincs terv (vagy más a leosztás, vagy a lejátszás nem a
     folytatása): új terv, és a fájlba kerül;
  2. ha a parti a terv szerint halad: a terv lapja;
  3. eltérés — egy védő kimutat (új színhiány), a mi oldalunkon nem a javasolt
     lap ment le, vagy a terv egysége elakad (nincs átmenet): újratervezés;
  4. ha a terv minden világban teljesít, és a biztos terítés is megvan: terít
     (`meta.kibic.claim`, mint a /play-nél);
  5. ha nincs megoldás (egyik terv sem teljesít egyik világban sem, vagy a terv
     lapja nem szabályos): a kibic általános lejátszója ad lapot (tartalék).

Csak a felvevő oldalán (felvevő vagy asztal) tervez; védőként `unsupported_position`.
"""
from __future__ import annotations

import html
import json
import os

from .. import env as _env
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from ..domain import Lap, Leosztas, kovetkezo_ules, vonal
from ..domain.kartya import LAPOK, Kez
from ..motor import lejatszas as lj
from ..motor import tervjatszo as tj
from ..motor.tervellenorzo import vilagok
from ..motor.tervkonyvelo import Eredmeny, KTerv, Vegrehajto, ertekel_lepcsos, lejatszik, szabad_helyek, tervjeloltek
from ..motor.tervsema import Allas, parameter_ertek, technikak_betoltese
from ..motor.tervszamolo import Korlat
from .surgetes import jelez as _eletjel

PROTOKOLL = "bridzsrobot.workbench/1.0"       # a tervműhely-válasz alakja (Robiéval azonos)
VILAG = int(os.getenv("KIBIC_TERVMUHELY_VILAG", "60"))
ARANY = float(os.getenv("KIBIC_TERVMUHELY_ARANY", "0.45"))
# ELSO_TERV (2026-12-02, a szerkesztő): a parti első tervére (az indulás után) a játékosok
# türelmesebbek — a határidő nagyobb része jut rá (a többi lapnál a terv már kész).
ELSO_ARANY = float(os.getenv("KIBIC_TERV_ELSO_ARANY", "0.85"))
# A sürgetés (/urge expedite) megállítója a folyó kérés szálán: a tervezés a következő
# világ előtt megáll, az eddig értékelt jelöltek legjobbja a terv.
_SZAL = threading.local()


# IDOMERES (2026-12-10, a szerkesztő kérése): a lépés részeinek ideje a tervfájlba — a
# `tortenet` bejegyzéseibe és a `lepesek` naplóba (lépésenként: ki jön, mennyi idő, mi
# futott). A részek egymásba ágyazódhatnak: a „tervezes” a „jeloltek”-et, a
# „szimulacio”-t stb. is tartalmazza.
def _meres_kezd() -> None:
    _SZAL.idok = {}
    _SZAL.lepes_t0 = time.time()


def _mert(nev: str, fv):
    def burok(*a, **k):
        t = time.time()
        try:
            return fv(*a, **k)
        finally:
            d = getattr(_SZAL, "idok", None)
            if d is not None:
                d[nev] = d.get(nev, 0.0) + time.time() - t
    burok.__wrapped__ = fv
    burok.__name__ = getattr(fv, "__name__", nev)
    return burok


def _idok() -> dict:
    d = getattr(_SZAL, "idok", None)
    t0 = getattr(_SZAL, "lepes_t0", None)
    ki = {}
    if t0 is not None:
        ki["lepes_s"] = round(time.time() - t0, 1)
    if d:
        ki["reszek"] = {k: round(v, 1) for k, v in d.items() if v >= 0.05}
    return ki
# ELSO_TERV_HOSSZU (2026-12-02, MB): az indulás utáni első AI-felvevői döntésnél az MB a
# sürgetésre adott „még dolgozom” válaszra 30 s-ot ad, a kérés kezdetétől legfeljebb 3
# percig — akkor is, ha az eredeti HTTP-kérés közben lejárt. Ilyenkor (csak a /play
# tervműhelyes útján) az első terv legfeljebb ennyi ideig tarthat (0 = ki), több világon.
ELSO_MAX_S = float(os.getenv("KIBIC_TERV_ELSO_MAX_S", "0"))
ELSO_VILAG = int(os.getenv("KIBIC_TERV_ELSO_VILAG", "120"))


def megallitoval(megallito, hosszu_elso: bool = False) -> None:
    _SZAL.megallito = megallito
    _SZAL.hosszu_elso = hosszu_elso


def _megallito():
    return getattr(_SZAL, "megallito", None)
# HATARIDO_OR (általános szabály): a tervezés kemény határideje — a határidő után nem
# kezdünk új világot vagy változatot, az eddig értékelt jelöltek legjobbja a terv.
SZABALY_HATARIDO = os.getenv("KIBIC_K_HATARIDO", "1") != "0"
UTES_IDO_ARANY = 0.6
# újratervezéskor a régi terv marad, ha az új legjobb ennél kevesebbel jobb (ugyanazokon a
# világokon): a mintavétel zaja ne ugráltassa a tervet
TURES = float(os.getenv("KIBIC_TERVMUHELY_TURES", "0.05"))
# hibrid döntés: ha a legjobb terv esélye ennyivel elmarad a DD-felső határtól (a mindent
# látó felvevő aránya ugyanazokon a világokon), a kibic általános lejátszója dönt. A
# tanári asztalon alapból KI (1): ott a tervet vizsgáljuk; tartalék csak akkor, ha nincs
# megoldás (a szerkesztő menete, 2026-11-18). Éles játékhoz a mérés dönt majd a küszöbről.
HIBRID = float(os.getenv("KIBIC_TERVMUHELY_HIBRID", "1"))
# a szimulációba ennyi terv megy (az előzetes, keresés nélküli esély szerint a legjobbak)
SZIM_TERV = int(os.getenv("KIBIC_TERVMUHELY_SZIM", "12"))
# TERV_MEGTARTAS (strategiak.yaml): kimutatásnál csak akkor új terv, ha a terv esélye csökkent
SZABALY_MEGTARTAS = os.getenv("KIBIC_K_TERV_MEGTARTAS", "1") != "0"
# TERV_FA (a szerkesztő, 2026-12-16, 4E01 #12): a jelölt vonalakból fa (közös szakasz, a
# megfigyelés szerinti elágazás, átugrás egy másik ágra) — tervkonyvelo.SZABALY["TERV_FA"]
FA_UGRAS_VILAG = int(os.getenv("KIBIC_FA_UGRAS_VILAG", "16"))
FA_UGRAS_KUSZOB = float(os.getenv("KIBIC_FA_UGRAS_KUSZOB", "0.15"))
# FELBE_TERV (2026-11-24, BM A-11): ha az újratervezés egy ütés közepén történt (egy kimutatás
# vagy eltérés miatt, a hátralévő védő lapja előtt), az ütés végén újra tervezünk — a terv
# hiányos tudással készült (Nyugat kimutatott a ♦Q-ra; Kelet még ütheti a ♦Á-val, vagy
# kiengedi: a két helyzet terve más)
SZABALY_FELBE = os.getenv("KIBIC_K_FELBE_TERV", "1") != "0"
# HIVASRA_TETT_LAP (a szerkesztő, 2026-11-22, BM A-12): a védő hívására tett lapunk is a
# terv része — ha a választás a terv szempontjából számít, a tervek szimulációja dönt
SZABALY_HIVASRA = os.getenv("KIBIC_K_HIVASRA_TETT_LAP", "1") != "0"
# NYERO_OSSZEVETES (a szerkesztő, 2026-12-16, 4P01 #1): a védő hívására a színelemző
# „csábító” impassza / kiengedése helyett az „üt a nyerővel” is lefut a terv szimulációjában
# (ugyanazokon a világokon) — az impassz csak akkor marad, ha a teljes terv szerint sem
# rosszabb (egy későbbi átmenet, a védő visszahívása, a sorrend is benne van)
SZABALY_NYERO_OSSZEVETES = os.getenv("KIBIC_K_NYERO_OSSZEVETES", "1") != "0"
# VESZTORE_ADU: a lépéskérésnél is mérlegeljük a lopás helyetti vesztődobást
SZABALY_VESZTORE_ADU = os.getenv("KIBIC_K_VESZTORE_ADU", "1") != "0"
# GYENGE_TERV: új ütés elején újratervezés, ha a terv esélye GYENGE_ESELY alatt van, vagy
# legalább GYENGE_RES-sel elmarad a mindent látó felvevő esélyétől
SZABALY_GYENGE = os.getenv("KIBIC_K_GYENGE_TERV", "1") != "0"
# TERV_ELFOGYOTT (a szerkesztő, 2026-12-08, a 91. tábla): ha a terv minden egysége lezárult,
# de még több ütés kell, mint ahány biztos nyerőnk van, az új ütés elején újratervezés (a
# végállás sémái — pl. a beszorítás — csak így kerülnek szóba)
SZABALY_ELFOGYOTT = os.getenv("KIBIC_K_TERV_ELFOGYOTT", "1") != "0"
# DOBAS_ELEMZES: színhiánynál a dobás lapját a dobás szabálya adja, nem a lapok szimulációja
SZABALY_DOBAS_ELEMZES = os.getenv("KIBIC_K_DOBAS_ELEMZES", "1") != "0"
# HIVASRA_EGYUTT (a szerkesztő, 2026-12-11, a 108. tábla): a védő hívására a két kezünk
# lapjáról egyszerre dönt a terv — az ütés első lapunknál (vagy a tervezéskor) a döntés a
# folyó ütés minden még nem tett kezünkre szól; a második kezünknél nem fut újra (eddig a
# ♦K-ra Nyugatnál 47 s, Keletnél még 40 s, és a tervkérés is számolt 15 s-ot)
SZABALY_HIVASRA_EGYUTT = os.getenv("KIBIC_K_HIVASRA_EGYUTT", "1") != "0"
# KIUTES_DONTETLEN (a szerkesztő, 2026-12-11, a 114. tábla): ha a kiaduzás-döntés
# szimulációja nem lát érdemi különbséget, az adu elsőbbsége dönt — a kiaduzás megy előbb,
# ha belefér az ésszerű keretekbe (a végrehajtó VESZTO_A_KIUTES_ELOTT feltétele nem
# várakoztat: a védők a kiütött adu után nem hívhatják le a bukó ütést)
SZABALY_KIUTES_DONTETLEN = os.getenv("KIBIC_K_KIUTES_DONTETLEN", "1") != "0"
SZABALY_DOBOHELY = os.getenv("KIBIC_K_DOBOHELY_UJRATERV", "1") != "0"
# CELCSOKKENTES (a szerkesztő, 2026-12-06, a 47. tábla): ha egyik terv sem teljesít, a
# terv eggyel kisebb céllal készül (a bukások száma a legkevesebb), legfeljebb CEL_LENT_MAX
# lépcsőig; a régi lejátszó csak akkor dönt, ha így sincs terv
SZABALY_CELCSOKKENTES = os.getenv("KIBIC_K_CELCSOKKENTES", "1") != "0"
CEL_LENT_MAX = int(os.getenv("KIBIC_CEL_LENT_MAX", "3"))
CEL_LENT_MIN_S = float(os.getenv("KIBIC_CEL_LENT_MIN_S", "4"))
# VISSZALEPES_MERES (a szerkesztő, 2026-12-06): a visszalépést a szimuláció igazolja —
# mindig az eredeti céllal tervezünk; ha a legjobb terv esélye VISSZALEPES_KUSZOB alatt
# van, a csökkentett célú tervek is értékelődnek ugyanazokon a világokon, és a várható
# pontérték (a világonkénti ütésszámból) dönt. 0: a régi szabály (csak 0%-nál, és a
# visszalépés öröklődik).
SZABALY_VISSZALEPES_MERES = os.getenv("KIBIC_K_VISSZALEPES_MERES", "1") != "0"
VISSZALEPES_KUSZOB = float(os.getenv("KIBIC_VISSZALEPES_KUSZOB", "0.5"))
# BIZONYTALAN_ALLAPOT (a szerkesztő, 2026-12-07): a bizonytalan helyzet közös definíciója —
#   lehetetlen: a DD-felső határ (a mindent látó felvevő esélye) ≤ LEHETETLEN_KUSZOB →
#               célcsökkentés (a várható pontérték dönt);
#   nagy rés:   DD-felső határ − a legjobb terv esélye ≥ GYENGE_RES → újratervezés
#               (később: előkészíthető tervek);
#   egyébként a terv megy. A régi 50% (visszalépés) és 70% (gyenge terv) küszöb helyett.
SZABALY_BIZONYTALAN = os.getenv("KIBIC_K_BIZONYTALAN_ALLAPOT", "1") != "0"
# ELOKESZITHETO_TERVEK (a szerkesztő, 2026-12-07): nagy résnél (lenne terv, de nem
# találjuk) a hívható lapok csoportjaira (színenként a legmagasabb: saját ütés, ha nyerő;
# a legkisebb: kiadás) a maradék helyzetre tervezünk; az ugyanazzal a lappal kezdődő tervek
# egy csoport. A csoport értéke a legjobb terve (mellette az unió: ahány világban a
# csoport valamelyik terve teljesít). A legjobb csoport lapja és terve megy, ha a mostani
# tervnél legalább UTES_MIN_VILAG világgal jobb.
SZABALY_ELOKESZITES = os.getenv("KIBIC_K_ELOKESZITHETO_TERVEK", "1") != "0"
ELOKESZITES_VILAG = int(os.getenv("KIBIC_ELOKESZITES_VILAG", "40"))
ELOKESZITES_TERV = int(os.getenv("KIBIC_ELOKESZITES_TERV", "4"))
LEHETETLEN_KUSZOB = float(os.getenv("KIBIC_LEHETETLEN_KUSZOB", "0.05"))
# ELOKESZITES_PAROS: az előkészíthető csoport csak párosítottan elkülönülve győz (lásd _elokeszitheto)
ELOKESZITES_PAROS = os.getenv("KIBIC_K_ELOKESZITES_PAROS", "1") != "0"
# a lapok egyenkénti kipróbálása a hívásra tett lapnál (régi működés); alapból ki
SZABALY_LAPOK_PROBAJA = os.getenv("KIBIC_K_LAPOK_PROBAJA", "0") != "0"
GYENGE_ESELY = float(os.getenv("KIBIC_GYENGE_TERV_ESELY", "0.70"))
# GYENGE_ELAGAZAS (a szerkesztő, 2026-12-06): a gyenge terv sem tervez újra minden ütésben —
# amíg a terv „fonalasan” megy (a saját hívásaink követik egymást, váratlan esemény nélkül),
# marad; újratervezés csak elágazási ponton: ha a terv készülte óta egy ütést a védők vittek
# (ők választanak hívást). A váratlan események (kimutatás, eltérés, dobóhely…) ettől
# függetlenül újraterveznek.
SZABALY_GYENGE_ELAGAZAS = os.getenv("KIBIC_K_GYENGE_ELAGAZAS", "1") != "0"
# KIUTES_DONTES (a szerkesztő, 2026-12-07): a kiaduzás döntési pont, nem szabály —
# valahányszor mi hívunk, és a kiaduzás kiadná az ütést (kint van a mieinknél magasabb adu),
# a lépéskérés a sorsolt világokon összeveti: kiaduzás most, vagy előbb a terv más hívása
# (és mindkettő után a terv folytatása). A jobb nyer (legalább UTES_MIN_VILAG világgal);
# különben a terv szabályai döntenek.
SZABALY_KIUTES_DONTES = os.getenv("KIBIC_K_KIUTES_DONTES", "1") != "0"
GYENGE_RES = float(os.getenv("KIBIC_GYENGE_TERV_RES", "0.25"))
# NAGY_RES_ELLENORZES (2026-12-09, a 101. tábla): a „nagy rés” (és a gyenge terv) az
# elágazási pontokon eddig teljes újratervezést indított — a 101. táblán az 5. lapnál 175–200 s,
# és az új terv csak 4 világon készült (a régi 19-en). Most előbb csak a mostani terv esélye a
# látott lapokkal (legfeljebb a lépés keretének NAGY_RES_ARANY részéig, legalább
# NAGY_RES_MIN_VILAG világon); újratervezés csak, ha a terv érezhetően romlott (terv_borult).
SZABALY_NAGY_RES_ELLENORZES = os.getenv("KIBIC_K_NAGY_RES_ELLENORZES", "1") != "0"
NAGY_RES_ARANY = float(os.getenv("KIBIC_NAGY_RES_ARANY", "0.35"))
NAGY_RES_MIN_VILAG = int(os.getenv("KIBIC_NAGY_RES_MIN_VILAG", "1"))
# ERTEK_ALAPU_CEL (a szerkesztő, 2026-12-07, a 65. tábla): a terv célját a várható érték
# választja, a versenyforma (game.scoring) szerint. A mérce világonként a felvétel pontos
# teljesítéséhez viszonyított eredmény: IMP-ben (alapból) imp(pontszám − a pontos teljesítés
# pontszáma), MP-ben a többlet / hiányzó ütések száma. A viszonyítás alatti eredmény
# ERTEK_KOCKAZAT_* szorzóval számít (1: semleges; nagyobb: óvatosabb). Ha a legjobb terv
# esélye legalább SZUR_KUSZOB_* (IMP / MP), a tervező eggyel nagyobb céllal is tervez
# (legfeljebb SZUR_MAX lépcső, ha legalább SZUR_MIN_S idő maradt); az új cél akkor megy, ha
# ugyanazokon a világokon a várható értéke nagyobb — és ha valamelyik világban kevesebb
# ütést hoz, legalább ERTEK_MIN_TOBBLET egységgel (IMP, ill. ütés) nagyobb. A célcsökkentés
# (VISSZALEPES_MERES) ugyanezzel a mércével dönt.
SZABALY_ERTEK_CEL = os.getenv("KIBIC_K_ERTEK_ALAPU_CEL", "1") != "0"
SZUR_KUSZOB_IMP = float(os.getenv("KIBIC_SZUR_KUSZOB_IMP", "0.90"))
SZUR_KUSZOB_MP = float(os.getenv("KIBIC_SZUR_KUSZOB_MP", "0.50"))
SZUR_MAX = int(os.getenv("KIBIC_SZUR_MAX", "2"))
SZUR_MIN_S = float(os.getenv("KIBIC_SZUR_MIN_S", "3"))
ERTEK_KOCKAZAT_IMP = float(os.getenv("KIBIC_ERTEK_KOCKAZAT_IMP", "1.0"))
ERTEK_KOCKAZAT_MP = float(os.getenv("KIBIC_ERTEK_KOCKAZAT_MP", "1.0"))
ERTEK_MIN_TOBBLET = float(os.getenv("KIBIC_ERTEK_MIN_TOBBLET", "2"))
# TERV_LAP_NULLAN (a szerkesztő, 2026-12-07, a 69. tábla): ha egyik terv sem teljesít a
# sorsolt világokon, de a felvétel nem lehetetlen (a DD-felső határ > LEHETETLEN_KUSZOB), a
# legtöbb ütést hozó (átlag) terv lapja megy, a terv szabályaival (pl. a kiaduzás
# halasztása) — nem a tartalék lejátszóé. A tartalék csak akkor dönt, ha nincs jelölt
# terv, vagy a terv lapja nem szabályos. 0: a régi működés (0%-nál a tartalék).
SZABALY_TERV_LAP_NULLAN = os.getenv("KIBIC_K_TERV_LAP_NULLAN", "0") != "0"
# SEMAHIANY (a szerkesztő, 2026-12-07): ha egyik terv sem teljesít, de a mindent látó
# felvevő a világok legalább SEMAHIANY_KUSZOB részében teljesít, a válasz jelzi: a
# technikáink (sémák, szabályok) nem fedik a partit — a plan.coverage_gap és a
# meta.kibic.coverage_gap mezőben, a summary-ban és a naplóban („SEMAHIANY”)
# KIADAS_ELOTTI_FELULVIZSGALAT (a szerkesztő, 2026-12-07): ha a terv lapja biztosan kiadja
# az ütést (kiadás, kikergetés, a kint lévő magas adu üt), előtte terv-felülvizsgálat
SZABALY_KIADAS_ELOTTI = os.getenv("KIBIC_K_KIADAS_ELOTTI_FELULVIZSGALAT", "1") != "0"
SEMAHIANY_KUSZOB = float(os.getenv("KIBIC_SEMAHIANY_KUSZOB", "0.05"))
# HIVASRA_TETT_LAP: a változatokat (a séma döntése, egy-egy lapunk, és a döntés nélküli
# alap) UGYANAZOKON a világokon, ugyanannyin vetjük össze (2026-11-22: eltérő világszámú
# becslések összevetése fantom-nyereséget adott), és legalább ennyi világ nyereség kell
UTES_VILAG = int(os.getenv("KIBIC_TERVMUHELY_UTES_VILAG", "20"))
# ... és a tervezéskor a legjobb ennyi jelölt terv (az előzetes értékelés szerint) fut velük
UTES_TERV = int(os.getenv("KIBIC_TERVMUHELY_UTES_TERV", "6"))
UTES_MIN_VILAG = int(os.getenv("KIBIC_TERVMUHELY_UTES_MIN_VILAG", "2"))
# IGENY_TOBBLET (strategiak.yaml; BM A-12): a jelöltek az igényre ÉS eggyel több forrásra
# is — a felmérés igénye becslés (A-12: igény 1, de a ♣-ból 2 ütés kell a ♦ eldobásához)
SZABALY_IGENY_TOBBLET = os.getenv("KIBIC_K_IGENY_TOBBLET", "1") != "0"
# LICIT_KENYSZER (strategiak.yaml; BM A-13, 2026-11-23): a világok a licit kényszertára
# szerint (amit a védők licitjei ígértek: hossz, pontsáv) — az ellentmondó világ csak
# LICIT_SULY eséllyel. A kényszertárat a szolgáltatás adja (LICIT_FV: a licitmotor és a
# rendszerek kellenek hozzá); ha nincs, a licit nem szűr.
SZABALY_LICIT = os.getenv("KIBIC_K_LICIT_KENYSZER", "1") != "0"
LICIT_SULY = float(os.getenv("KIBIC_LICIT_KENYSZER_SULY", "0.02"))
LICIT_FV = None          # (kérés, felvevő ülés) → {ülés: Igeret}; az api.py állítja be

# ELLENFEL_INDITASA (strategiak.yaml; a szerkesztő, 2026-11-22): az ellenvonal HÍVÁSAI a
# megállapodásuk szerintiek (a konvenciókártyájukon; ha nincs, rá lehet kérdezni) — ezekből
# olvasni kell. (A felvevő hívására adott lapjaikból nem: ott nincs következtetés.) Az
# indító lap: a sorozat teteje, a dubló felső lapja, háromból kicsi… (INDITAS_SULY), és
# színfelvétel ellen ász alól nem indulnak — ez szinte általános (ASZ_ALOL_SULY). Az
# ellentmondó világ csak ekkora eséllyel marad a mintában. A rendszer: az ellenfél
# `game.systems` szerinti rendszerének jelzésrendszere, ha nincs: KIBIC_ELLENFEL_JELZES.
SZABALY_INDITAS = os.getenv("KIBIC_K_ELLENFEL_INDITASA", "1") != "0"
INDITAS_SULY = float(os.getenv("KIBIC_ELLENFEL_INDITAS_SULY", "0.05"))
ASZ_ALOL_SULY = float(os.getenv("KIBIC_ELLENFEL_ASZ_ALOL_SULY", "0.01"))
ELLENFEL_JELZES = os.getenv("KIBIC_ELLENFEL_JELZES", "MOHA_STAND")
TAR = Path(_env.ut(os.getenv("KIBIC_TERVMUHELY_TAR")) or str(Path.home() / ".cache" / "kibic" / "tervmuhely"))
SZIN = dict(zip("SHDC", "♠♥♦♣"))
KEZ_NEV = {"N": "Észak", "E": "Kelet", "S": "Dél", "W": "Nyugat"}


class MuhelyHiba(ValueError):
    def __init__(self, status: str, uzenet: str):
        super().__init__(uzenet)
        self.status = status


@dataclass
class Rekord:
    plan_id: str
    revizio: int
    terv: KTerv
    eredmenyek: list[Eredmeny]
    lejatszott: list[tuple[str, Lap]]         # a tervezés pillanatáig
    kezek: dict[str, set[Lap]]                # a felvevő és az asztal teljes keze
    felvevo: str
    kontraktus: object
    vilag: int
    ido_s: float
    naplo: list[str] = field(default_factory=list)
    dd_felso: float | None = None             # a mindent látó felvevő teljesítése ugyanott
    # TERV_MEGTARTAS: a terv esélye a legutóbbi ellenőrzéskor (a látott lapokkal), és a
    # már ellenőrzött kimutatások (kéz, szín)
    esely_most: float | None = None
    ellenorzott: list = field(default_factory=list)
    # HIVASRA_TETT_LAP: a terv döntése a védő hívására tett lapjainkról a folyó ütésben —
    # [[index a lejátszásban, kéz, lap vagy KICSI, ok], ...] — és a döntés neve (pl. a
    # hozzátevési séma: „♠ Bath-csel”)
    utes_dontes: list | None = None
    utes_dontes_nev: str | None = None
    utes_megtart: list | None = None          # a séma megtartott lapjai (fogás), szövegként
    felbe: bool = False                       # FELBE_TERV: ütés közben, kimutatás / eltérés miatt készült
    cel_lent: int = 0                         # CELCSOKKENTES: ennyi bukással számoló terv
    fa: object | None = None                  # TERV_FA: a terv fája (motor/tervfa.Fa), ha van


def _varhato_pont(rek: "Rekord", beli: str) -> float | None:
    """VISSZALEPES_MERES: a terv (a rekord legjobbja) várható pontértéke a világonkénti
    ütésszámokból (teljesítés: + a felvétel értéke, bukás: − bukásonként)."""
    from ..domain.pontozas import pontszam
    if not rek.eredmenyek:
        return None
    r = rek.eredmenyek[0]
    ut = getattr(r, "vilag_utes", None) or {}
    if not ut:
        return None
    return sum(pontszam(rek.kontraktus, n, beli) for n in ut.values()) / len(ut)


def _pontozas(h: "Helyzet") -> str:
    """A versenyforma (IMP / MP) a kérés game.scoring-jából; ha nincs, IMP."""
    return getattr(h.allas_mb, "pontozas", None) or "IMP"


def _vilag_ertek(kontraktus, n: int, beli: str, pontozas: str) -> float:
    """ERTEK_ALAPU_CEL: egy világ értéke (n ütés) a pontos teljesítéshez viszonyítva —
    IMP-ben IMP, MP-ben ütés; a viszonyítás alatti rész a kockázati szorzóval."""
    from ..domain.pontozas import imp, pontszam
    ref = 6 + kontraktus.szint
    if pontozas == "MP":
        d, sz = float(n - ref), ERTEK_KOCKAZAT_MP
    else:
        d, sz = float(imp(pontszam(kontraktus, n, beli) - pontszam(kontraktus, ref, beli))), ERTEK_KOCKAZAT_IMP
    return d if d >= 0 else d * sz


def _varhato_ertek(rek: "Rekord", beli: str, pontozas: str) -> float | None:
    """A terv (a rekord legjobbja) várható értéke a világonkénti ütésszámokból."""
    if not rek.eredmenyek:
        return None
    ut = getattr(rek.eredmenyek[0], "vilag_utes", None) or {}
    if not ut:
        return None
    return sum(_vilag_ertek(rek.kontraktus, n, beli, pontozas) for n in ut.values()) / len(ut)


def _ertek_osszevetes(regi: "Rekord", uj: "Rekord", beli: str, pontozas: str):
    """ERTEK_ALAPU_CEL: a két terv ugyanazokon a világokon — (értékkülönbség összege az új
    javára, kockázatos-e az új: van-e világ, ahol kevesebb ütést hoz, közös világok) vagy None."""
    if not regi.eredmenyek or not uj.eredmenyek:
        return None
    a = getattr(regi.eredmenyek[0], "vilag_utes", None) or {}
    b = getattr(uj.eredmenyek[0], "vilag_utes", None) or {}
    kozos = a.keys() & b.keys()
    if not kozos:
        return None
    k = regi.kontraktus
    kul = sum(_vilag_ertek(k, b[i], beli, pontozas) - _vilag_ertek(k, a[i], beli, pontozas) for i in kozos)
    return kul, any(b[i] < a[i] for i in kozos), len(kozos)


def _szur_jobb(osszevetes) -> bool:
    if osszevetes is None:
        return False
    kul, kockazatos, _ = osszevetes
    return kul > 1e-9 and (not kockazatos or kul >= ERTEK_MIN_TOBBLET)


def _vedo_vitte(h: "Helyzet", rek: "Rekord") -> bool:
    """GYENGE_ELAGAZAS: a terv készülte óta befejezett ütések közül vitt-e egyet a védő."""
    j = _jatek(h, h.lejatszott)
    tol = (len(rek.lejatszott) // 4) * 4
    ig = (len(h.lejatszott) // 4) * 4
    for i in range(tol, ig, 4):
        gy, _ = j.nyertes(j.lapok[i:i + 4])
        if not j.mi(gy):
            return True
    return False


def _cel(kontraktus, lent: int = 0) -> int:
    """A terv célja: a felvétel ütésszáma, CELCSOKKENTES-nél `lent` bukással kevesebb."""
    return 6 + kontraktus.szint - lent


_ZAR = threading.Lock()


# --- a terv fájlja ------------------------------------------------------------------------

def _fajlnev(kulcs: tuple) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", "_".join(str(x) for x in kulcs)).strip("-") or "terv"


def _lapok(xs) -> list[str]:
    return [str(l) for l in sorted(xs, key=str)]


def _egysegek_lista(t: KTerv) -> list:
    """Egységenként: technika, szín, szakasz, a dobás színe; az elemzős színkezelésnél a
    cél (k ütés, legfeljebb m vesztés) is — ebből építjük újra a fájlból."""
    ki = [[p.sema.azon, p.szin, t.fazis[i] if t.fazis else None, p.szerepek.get("CELSZIN"),
           p.szerepek.get("k") if p.sema.fajta == "elemzo" else parameter_ertek(p),
           p.szerepek.get("m") if p.sema.fajta == "elemzo" else None]
          for i, p in enumerate(t.lepesek)]
    if getattr(t, "adu_kint", 0):
        ki.append(["ADU_KINT", None, None, None, t.adu_kint, None])   # RESZLEGES_KIADUZAS
    return ki


def ment(kulcs: tuple, rek: Rekord, ok: str, html_nezet: str | None = None, uj: bool = False) -> None:
    """A terv a fájlba (atomi írással); a korábbi tervek okai a `tortenet`-ben maradnak."""
    TAR.mkdir(parents=True, exist_ok=True)
    ut = TAR / (_fajlnev(kulcs) + ".json")
    tortenet, lepesek = [], []
    try:
        regi = json.loads(ut.read_text(encoding="utf-8"))
        tortenet, lepesek = regi.get("tortenet", []), regi.get("lepesek", [])
    except (OSError, ValueError):
        pass
    tortenet.append({"revizio": rek.revizio, "ok": ok, "ido": time.strftime("%Y-%m-%d %H:%M:%S"),
                     "utes": len(rek.lejatszott) // 4 + 1, "lap": len(rek.lejatszott) + 1,
                     "terv": _terv_nev(rek),
                     "esely": round(rek.eredmenyek[0].esely, 3) if rek.eredmenyek else None,
                     "dd_felso": None if rek.dd_felso is None else round(rek.dd_felso, 3),
                     # IDOMERES: (új tervnél) a tervezés ideje és a világok száma; a lépés
                     # eddigi ideje és részeinek ideje (s)
                     **({"tervezes_s": round(rek.ido_s, 1), "vilag": rek.vilag} if uj else {}),
                     **_idok()})
    adat = {"kulcs": list(kulcs), "plan_id": rek.plan_id, "revizio": rek.revizio,
            "felvevo": rek.felvevo,
            "kontraktus": {"szint": rek.kontraktus.szint, "szin": rek.kontraktus.szin,
                           "kontra": rek.kontraktus.kontra},
            "kezek": {u: _lapok(x) for u, x in rek.kezek.items()},
            "lejatszott": [[u, str(l)] for u, l in rek.lejatszott],
            "terv": {"nev": rek.terv.nev, "egysegek": _egysegek_lista(rek.terv),
                     "igeny": rek.terv.igeny},
            "jeloltek": [{"nev": r.terv.nev, "egysegek": _egysegek_lista(r.terv),
                          "esely": round(r.esely, 4), "n": r.n, "utesek": r.utesek}
                         for r in rek.eredmenyek],
            "vilag": rek.vilag, "ido_s": round(rek.ido_s, 2), "dd_felso": rek.dd_felso,
            "esely_most": rek.esely_most, "ellenorzott": [list(x) for x in rek.ellenorzott],
            "utes_dontes": rek.utes_dontes, "utes_dontes_nev": rek.utes_dontes_nev,
            "utes_megtart": rek.utes_megtart, "felbe": rek.felbe, "cel_lent": rek.cel_lent,
            "fa": _fa_json(rek.fa),
            "tortenet": tortenet, "lepesek": lepesek}
    tmp = ut.with_suffix(".tmp")
    tmp.write_text(json.dumps(adat, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ut)
    if html_nezet:
        (TAR / (_fajlnev(kulcs) + ".html")).write_text(html_nezet, encoding="utf-8")


def _fa_json(fa) -> dict | None:
    if fa is None:
        return None
    return {"agak": [{"nev": t.nev, "egysegek": _egysegek_lista(t)} for t in fa.tervek],
            "dontes": [[sorted(a), None if k is None else [list(x[:3]) + [list(x[3])] for x in k], i]
                       for (a, k), i in fa.dontes.items()],
            "ertek": fa.ertek, "egyes": fa.egyes, "n": fa.n, "siker": fa.siker}


def _fa_betolt(adat: dict | None, terv_fv):
    if not adat:
        return None
    from ..motor.tervfa import Fa
    tervek = [terv_fv(x["egysegek"]) for x in adat.get("agak", [])]
    if len(tervek) < 2 or any(t is None for t in tervek):
        return None
    dontes = {}
    for a, k, i in adat.get("dontes", []):
        kulcs = None if k is None else tuple((x[0], x[1], x[2], tuple(x[3])) for x in k)
        dontes[(frozenset(a), kulcs)] = i
    return Fa(tervek, dontes, adat.get("ertek", 0.0), adat.get("egyes", 0.0), adat.get("n", 0),
              adat.get("siker", []))


_ELEMZO_TAR: dict = {}
ELEMZO_TAR_MAX = int(os.getenv("KIBIC_ELEMZO_TAR_MAX", "512"))


def _fajl_fej(kulcs: tuple, h: "Helyzet") -> dict | None:
    """A tervfájl adatai (a példányok újraszámolása nélkül), ha ehhez a partihoz (ugyanaz
    a felvevő, ugyanazok a kezek) tartozik — olcsó: a zár alatt is mehet."""
    try:
        adat = json.loads((TAR / (_fajlnev(kulcs) + ".json")).read_text(encoding="utf-8"))
        kezek = {u: {Lap.parse(x) for x in xs} for u, xs in adat["kezek"].items()}
    except (OSError, ValueError, KeyError):
        return None
    if adat.get("felvevo") != h.felvevo or kezek != {u: h.kezek[u] for u in (h.felvevo, h.asztal)}:
        return None
    return adat


# Összevont sémák régi neve → az új (a mentett tervek és az állásbankok betöltéséhez).
# #207: a LOPAS_ROVID_KIADASSAL beolvadt a LOPAS_ROVID_KEZBEN-be.
SEMA_ALNEV = {"LOPAS_ROVID_KIADASSAL": "LOPAS_ROVID_KEZBEN"}


def betolt(kulcs: tuple, h: "Helyzet") -> Rekord | None:
    """A fájlból a terv; a technikák példányait a tervezés pillanatának lapjain
    újra előállítja (a sémák adatok: a fájlban csak a nevük van)."""
    ut = TAR / (_fajlnev(kulcs) + ".json")
    try:
        adat = json.loads(ut.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    try:
        kezek = {u: {Lap.parse(x) for x in xs} for u, xs in adat["kezek"].items()}
        lejatszott = [(u, Lap.parse(x)) for u, x in adat["lejatszott"]]
    except (KeyError, ValueError):
        return None
    if adat.get("felvevo") != h.felvevo or kezek != {u: h.kezek[u] for u in (h.felvevo, h.asztal)}:
        return None
    pld = {(p.sema.azon, p.szin, parameter_ertek(p)): p for p in _peldanyok(h, lejatszott)}
    from ..motor.tervkonyvelo import szinkezeles_peldany
    allas0, _ = _allas(h, lejatszott)
    b1, b2 = kovetkezo_ules(h.felvevo, 1), kovetkezo_ules(h.felvevo, 3)
    ures0 = szabad_helyek(lejatszott, b1, b2)
    alap = (tuple(kulcs), h.felvevo, str(h.kontraktus), tuple((u, str(l)) for u, l in lejatszott),
            tuple(sorted((u, tuple(sorted(map(str, xs)))) for u, xs in kezek.items())))

    def elemzo_egyseg(sz, k, m):
        # BETOLT_TAR: a színkezelés-elemző (SzinPolitika) eredménye a tervezés pillanatának
        # lapjain mindig ugyanaz — a folyamat memóriájában marad, nem számoljuk minden
        # kérésnél újra (a 3♥-es táblán kérésenként ~35 s volt)
        tk = alap + (sz, k, m)
        if tk not in _ELEMZO_TAR:
            _ELEMZO_TAR[tk] = szinkezeles_peldany(allas0, technikak_betoltese(), sz, k, m, ures0,
                                                  esely_min=-1) \
                or szinkezeles_peldany(allas0, technikak_betoltese(), sz, k, m, ures0,
                                       esely_min=-1, biztonsagi=True)   # a biztonsági kezelés
            while len(_ELEMZO_TAR) > ELEMZO_TAR_MAX:
                _ELEMZO_TAR.pop(next(iter(_ELEMZO_TAR)))
        return _ELEMZO_TAR[tk]

    ig = adat["terv"].get("igeny", 1)

    import dataclasses

    def terv(egysegek):
        lep = []
        adu_kint = next((int(x[4] or 0) for x in egysegek if x and x[0] == "ADU_KINT"), 0)
        egysegek = [x for x in egysegek if not x or x[0] != "ADU_KINT"]
        for x in egysegek:
            if x[0] == "SZINKEZELES" and len(x) > 5:
                p = elemzo_egyseg(x[1], x[4], x[5])
            else:
                p = pld.get((x[0], x[1], x[4] if len(x) > 4 else None))
                if p is None and x[0] in SEMA_ALNEV:
                    # összevont séma (a régi név a mentett tervben, pl. az állásbankban)
                    p = pld.get((SEMA_ALNEV[x[0]], x[1], x[4] if len(x) > 4 else None))
            if p is None:
                return None
            lep.append(p)
        lep = [dataclasses.replace(p, szerepek=dict(p.szerepek, CELSZIN=x[3]))
               if len(x) > 3 and x[3] else p for p, x in zip(lep, egysegek)]
        fazis = tuple(x[2] for x in egysegek) if egysegek and all(len(x) > 2 and x[2] for x in egysegek) else None
        return KTerv(lep, ig, fazis, h.adu is not None, adu_kint=adu_kint)
    fo = terv(adat["terv"]["egysegek"])
    if fo is None:
        return None
    ered = []
    for x in adat.get("jeloltek", []):
        t = terv(x["egysegek"])
        if t is None:
            continue
        if t.nev == fo.nev and t.fazis == fo.fazis and _egysegek_lista(t) == _egysegek_lista(fo):
            t = fo
        r = Eredmeny(t, teljesult=round(x["esely"] * x["n"]), n=x["n"], utesek=x["utesek"])
        ered.append(r)
    if not ered or ered[0].terv is not fo:
        ered.insert(0, Eredmeny(fo))
    return Rekord(adat["plan_id"], adat["revizio"], fo, ered, lejatszott, kezek, h.felvevo,
                  h.kontraktus, adat.get("vilag", 0), adat.get("ido_s", 0.0),
                  dd_felso=adat.get("dd_felso"), esely_most=adat.get("esely_most"),
                  ellenorzott=[tuple(x) for x in adat.get("ellenorzott", [])],
                  utes_dontes=adat.get("utes_dontes") or ([list(adat["elso_lap"]) + [None]]
                                                          if adat.get("elso_lap") else None),
                  utes_dontes_nev=adat.get("utes_dontes_nev"), utes_megtart=adat.get("utes_megtart"),
                  felbe=bool(adat.get("felbe")), cel_lent=int(adat.get("cel_lent") or 0),
                  fa=_fa_betolt(adat.get("fa"), terv))


def _lap(l: Lap) -> str:
    return f"{SZIN[l.szin]}{'10' if l.ertek == 'T' else l.ertek}"


_LAPMINTA = re.compile(r"\b([SHDC])([2-9TJQKA])\b")


def _szep(s: str) -> str:
    """A naplóban a lapok (HJ, DT) jelekkel: ♥J, ♦10."""
    return _LAPMINTA.sub(lambda m: SZIN[m.group(1)] + ("10" if m.group(2) == "T" else m.group(2)), s)


def _kulcs(keres: dict, felvevo: str) -> tuple:
    g = keres.get("game") or {}
    return (str(g.get("match_id")), g.get("table_index"), g.get("board_number"), felvevo)


# --- a kérésből: a látott helyzet -------------------------------------------------------

@dataclass
class Helyzet:
    allas_mb: object                       # lj.JatekAllas
    felvevo: str
    asztal: str
    kontraktus: object
    adu: str | None
    lejatszott: list[tuple[str, Lap]]
    kezek: dict[str, set[Lap]]             # a felvevő és az asztal TELJES keze (13 lap)
    vedok: tuple[str, str]
    ellenfel_jelzes: str | None = None     # a védők jelzésrendszere (ELLENFEL_INDITASA)
    kenyszertar: dict | None = None        # a licit kényszertára (LICIT_KENYSZER): ülés → ígéret


def helyzet(keres: dict) -> Helyzet:
    try:
        a = lj.allas_keresbol(keres)
    except lj.LejatszasHiba as e:
        raise MuhelyHiba("invalid_request", str(e)) from e
    F = a.felvevo
    A = a.asztal
    if vonal(a.ules) != vonal(F):
        raise MuhelyHiba("unsupported_position",
                         "A kibic tervműhelye a felvevő oldalán tervez; védőként nincs terve.")
    if F not in a.lathato or A not in a.lathato:
        raise MuhelyHiba("no_plan", "A terv az indulás után készül, amikor az asztal már látszik.")
    kezek = {}
    for u in (F, A):
        kezek[u] = set(a.lathato[u]) | {l for uu, l in a.lejatszott if uu == u}
        if len(kezek[u]) != 13:
            raise MuhelyHiba("invalid_request", f"{KEZ_NEV[u]} keze nem 13 lap ({len(kezek[u])})")
    vedok = (kovetkezo_ules(F, 1), kovetkezo_ules(F, 3))
    tar = None
    if SZABALY_LICIT and LICIT_FV is not None:
        try:
            tar = LICIT_FV(keres, F) or None
        except Exception:                        # noqa: BLE001 — nélküle a licit nem szűr
            tar = None
    return Helyzet(a, F, A, a.kontraktus, a.adu, list(a.lejatszott), kezek, vedok,
                   ellenfel_jelzes_kod(keres, F), tar)


def _jatek(h: Helyzet, lejatszott: list) -> tj.Jatek:
    kezek = {u: set(h.kezek[u]) for u in (h.felvevo, h.asztal)}
    kezek.update({u: set() for u in h.vedok})
    return tj.Jatek(kezek, h.felvevo, h.adu, list(lejatszott), tj.Terv(()))


_JELZ: dict = {}
GYOKER = Path(__file__).resolve().parents[3]


def ellenfel_jelzes_kod(keres: dict | None, felvevo: str) -> str:
    """Az ellenfél (a védők) jelzésrendszerének kódja: a `game.systems` szerinti
    rendszerük `jelzesek:` sora (rendszerek/yaml); ha nem ismert, KIBIC_ELLENFEL_JELZES."""
    try:
        from .profil import vonal_feloldas
        kod = vonal_feloldas(keres, felvevo).get("opponents_system")
    except Exception:                            # noqa: BLE001
        kod = None
    if kod:
        if "rsz" not in _JELZ:
            import yaml
            m = {}
            for f in sorted((GYOKER / "rendszerek" / "yaml").glob("*.yaml")):
                try:
                    d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
                    if isinstance(d, dict) and d.get("jelzesek") and isinstance(d.get("rendszer"), dict):
                        m[d["rendszer"].get("kod")] = d["jelzesek"]
                except Exception:                # noqa: BLE001
                    continue
            _JELZ["rsz"] = m
        if kod in _JELZ["rsz"]:
            return _JELZ["rsz"][kod]
    return ELLENFEL_JELZES


def _ellenfel_jelzesei(kod: str | None = None):
    """Egy jelzésrendszer (YAML), egyszer betöltve; None, ha nem érhető el."""
    kod = kod or ELLENFEL_JELZES
    if kod not in _JELZ:
        try:
            from ..motor import jelzes as jz
            if "osszes" not in _JELZ:
                _JELZ["osszes"] = jz.rendszerek_betolt([GYOKER / "rendszerek" / "jelzesek"])
            _JELZ[kod] = jz.jelzesek(kod, _JELZ["osszes"])
        except Exception:                        # noqa: BLE001 — nélküle egyenletes a minta
            _JELZ[kod] = None
    return _JELZ[kod]


def inditas_osszhang(w: Leosztas, lejatszott: list, adu: str | None, cache: dict | None = None,
                     kod: str | None = None) -> str | None:
    """ELLENFEL_INDITASA: az indító lap a megállapodás szerinti lap-e ebben a világban.
    "OK"; "ASZ_ALOL" (színfelvétel ellen az ász alól indult); "LAP" (a színből más lap
    jönne); None: nincs mit nézni (nincs rendszer, nincs rá sor)."""
    j = _ellenfel_jelzesei(kod)
    if not j or not lejatszott:
        return None
    u0, l0 = lejatszott[0]
    sor = tuple(l.ertek for l in sorted((l for l in w.kezek[u0].lapok if l.szin == l0.szin),
                                        key=lambda l: -l.rang))
    if adu is not None and "A" in sor and l0.szin != adu:
        # ász alól: kisebb lap, amely nem az ásszal kezdődő zárt sorozat tagja (ÁK-ból a K
        # nem ász alóli indulás)
        sorozat = set()
        for r, lr in zip("AKQJT98765432", sor):
            if r != lr:
                break
            sorozat.add(r)
        if l0.ertek not in sorozat:
            return "ASZ_ALOL"
    cache = {} if cache is None else cache
    kulcs = (sor, adu is None)
    if kulcs not in cache:
        try:
            cache[kulcs] = j.indito_lap(list(sor), "SZAN" if adu is None else "SZIN")[0]
        except Exception:                        # noqa: BLE001
            cache[kulcs] = None
    if cache[kulcs] is None:
        return None
    return "OK" if cache[kulcs] == l0.ertek else "LAP"


def _vilagok(lo: Leosztas, h: "Helyzet", kint: set, db: int, vedok: tuple) -> list:
    """A világok: a kint lévő lapok a két védő között, a megfigyelt színhiányokkal —
    és (ELLENFEL_INDITASA) az indító lappal ellentmondó világ csak kis eséllyel."""
    kor = _szinhianyok(h.lejatszott, h.vedok)
    mag = len(h.lejatszott) + 1
    kod = getattr(h, "ellenfel_jelzes", None)
    inditas = SZABALY_INDITAS and h.lejatszott and _ellenfel_jelzesei(kod)
    tar = getattr(h, "kenyszertar", None) if SZABALY_LICIT else None
    tar = {u: tar[u] for u in vedok if tar and tar.get(u) is not None} if tar else None
    if not (inditas or tar):
        return vilagok(lo, h.lejatszott, kint, db, kor, mag=mag, vedok=vedok)
    import random
    rnd = random.Random(mag * 7919)
    suly = {"ASZ_ALOL": ASZ_ALOL_SULY, "LAP": INDITAS_SULY}
    cache: dict = {}
    ki: list = []
    tartalek: list = []                          # a licitnek ellentmondó világok
    for w in vilagok(lo, h.lejatszott, kint, db * 60, kor, mag=mag, vedok=vedok):
        if inditas:
            o = inditas_osszhang(w, h.lejatszott, h.adu, cache, kod)
            if o in suly and rnd.random() >= suly[o]:
                continue
        if tar and not all(lj._megfelel(set(w.kezek[u].lapok), ig) for u, ig in tar.items()):
            # LICIT_KENYSZER: a licitnek ellentmondó világ csak LICIT_SULY eséllyel
            if rnd.random() >= LICIT_SULY:
                if len(tartalek) < db:
                    tartalek.append(w)
                continue
        ki.append(w)
        if len(ki) >= db:
            break
    if len(ki) < db // 2:
        # a licit túl szűk (vagy ellentmondásos): a hiányt az ellentmondó világok pótolják
        ki += tartalek[:db - len(ki)]
    return ki


def _szinhianyok(lejatszott: list, vedok) -> list[Korlat]:
    ki = set()
    for i in range(0, len(lejatszott), 4):
        utes = lejatszott[i:i + 4]
        hivott = utes[0][1].szin
        for u, l in utes[1:]:
            if u in vedok and l.szin != hivott:
                ki.add((u, hivott))
    return [Korlat(u, sz, 0, 0, "megfigyelt") for u, sz in sorted(ki)]


# --- tervezés -------------------------------------------------------------------------

def _allas(h: Helyzet, lejatszott: list, lent: int = 0) -> tuple[Allas, set[Lap]]:
    j = _jatek(h, lejatszott)
    cel = _cel(h.kontraktus, lent)
    lement = {l for _, l in lejatszott}
    mieink = h.kezek[h.felvevo] | h.kezek[h.asztal]
    kint = {Lap.parse(s + r) for s in "SHDC" for r in "23456789TJQKA"} - mieink - lement
    ut = j.aktualis()
    kovetes = {}
    if ut:
        tett = {u for u, _ in ut}
        kovetes = {u: ut[0][1].szin for u in (h.felvevo, h.asztal) if u not in tett}
    allas = Allas(felvevo=h.felvevo, adu=h.adu,
                  kezek={u: set(j.kezek[u]) for u in (h.felvevo, h.asztal)}, kint=kint,
                  cel=max(0, cel - j.felvevo_utesek()), hatra=13 - len(lejatszott) // 4,
                  soron=j.soron(), kovetes=kovetes, utes=list(ut),
                  hiany=_hiany_szotar(lejatszott, h.vedok))
    return allas, kint


def _hiany_szotar(lejatszott: list, vedok) -> dict:
    """BIZTOS_ADUVESZTO: a védők megfigyelt színhiányai (ülés -> színek)."""
    ki: dict = {}
    for k in _szinhianyok(lejatszott, vedok):
        ki.setdefault(k.kez, set()).add(k.szin)
    return ki


def igeny(h: Helyzet, lejatszott: list, lent: int = 0) -> int:
    """Hány ütést (szanban) / vesztőt (színjátékban) kell a forrásoknak hozniuk: a
    helyzetfelmérés hiánya, illetve vesztőtöbblete."""
    import math
    from ..motor.tervfelmeres import felmeres_jatekbol
    f = felmeres_jatekbol(_jatek(h, lejatszott), _cel(h.kontraktus, lent))
    if f.adu:
        return max(0, math.ceil(f.vesztotobblet - 0.25))
    return f.hiany


def _peldanyok(h: Helyzet, lejatszott: list):
    from ..motor.tervsema import peldanyok
    return peldanyok(_allas(h, lejatszott)[0], technikak_betoltese())


def tervez(h: Helyzet, dd_fv, hatarido_s: float, vilag_db: int | None = None,
           elozo: list | None = None, lent: int = 0) -> Rekord:
    t0 = time.time()
    from ..motor.tervszinpolitika import urites
    urites()                                     # az elemzők memóriája: tervenként tiszta lap
    vilag_db = vilag_db or VILAG
    cel = _cel(h.kontraktus, lent)
    allas, kint = _allas(h, h.lejatszott, lent)
    v1_, v2_ = kovetkezo_ules(h.felvevo, 1), kovetkezo_ules(h.felvevo, 3)
    ures = szabad_helyek(h.lejatszott, v1_, v2_)
    ig = igeny(h, h.lejatszott, lent)
    tervek = tervjeloltek(allas, technikak_betoltese(), max_db=200, igeny=ig, ures=ures, max_szim=SZIM_TERV)
    if SZABALY_IGENY_TOBBLET:
        # IGENY_TOBBLET: a felmérés igénye becslés — eggyel több forrás is jelölt; a szimuláció dönt
        # (csak ha az előzetes esélye nem rosszabb az igény szerinti legjobbnál: a
        # gyengébb, nagyobb célú színkezelés csak drága — 4R01 #1: ♥ 3 ütés, 24%, 4+ GB)
        nevek = {t.nev for t in tervek}
        also = max(((getattr(t, "elozetes", None) or 0.0) for t in tervek), default=0.0) - 1e-9
        tobb = [t for t in tervjeloltek(allas, technikak_betoltese(), max_db=200, igeny=ig + 1, ures=ures,
                                        max_szim=SZIM_TERV)
                if t.nev not in nevek and (getattr(t, "elozetes", None) or 0.0) >= also]
        # (JELOLT_EGYSEG: a tervjeloltek plusz jelöltjei — minden sémaegység legjobb terve —
        # a vágás után is maradnak)
        plusz = tervek[SZIM_TERV:]
        tervek = sorted(tervek[:SZIM_TERV] + tobb, key=lambda t: (not getattr(t, "fogas_ok", True),
                                                                  -round(getattr(t, "elozetes", None) or 0.0, 3),
                                                                  len(t.lepesek)))[:SZIM_TERV]
        tervek += [t for t in plusz if all(t is not x for x in tervek)]
    k = h.kontraktus
    # életjel (/urge): hány jelölt tervet próbálunk ki, hány világon
    _eletjel(tervek=len(tervek), vilag=0, vilag_cel=vilag_db)
    from ..motor import tervkonyvelo as _tk
    donto = _tk.SZABALY["DONTO_SZAKASZ"] and _tk.DONTO_MAX > vilag_db
    vl, tar = _vilag_keszlet(h, kint, max(vilag_db, _tk.DONTO_MAX) if donto else vilag_db, dd_fv)
    vl, tobblet = vl[:vilag_db], vl[vilag_db:]
    keret = max(1.0, hatarido_s - (time.time() - t0))
    jatek0 = _jatek(h, h.lejatszott)
    mi_jon = jatek0.mi(jatek0.soron())
    dd = {"tel": 0, "n": 0}

    def dd_felso(i, w):
        ossz = [e.felvevo_osszesen for e in tar(i, w, h.lejatszott)]
        dd["n"] += 1
        _eletjel(vilag=min(dd["n"], vilag_db))
        dd["tel"] += (max(ossz) if mi_jon else min(ossz)) >= cel

    # HATARIDO_OR: a teljes tervezés kemény határa t0 + hatarido_s. Ha utána még a
    # hívásra tett lapunkról is dönteni kell (HIVASRA_TETT_LAP), a fő értékelés az idő
    # 60%-áig tart, a maradék a lapdöntésé.
    vege = t0 + hatarido_s
    lapdontes = SZABALY_HIVASRA and len(h.lejatszott) % 4 != 0
    hatar = t0 + hatarido_s * (UTES_IDO_ARANY if lapdontes else 1.0) if SZABALY_HATARIDO else None
    ered = ertekel_lepcsos(tervek, vl, h.felvevo, h.adu, h.lejatszott, tar, cel, keret_s=keret,
                           t0=t0, utana=dd_felso, hatar=hatar, allj=_megallito(), tobblet=tobblet)
    hasznalt = max((r.n for r in ered), default=0)
    if SZABALY_TERV_LAP_NULLAN and ered and ered[0].esely <= 0:
        # TERV_LAP_NULLAN: ha egyik sem teljesít, a legtöbb ütést hozó terv az első
        ered.sort(key=lambda r: -(r.utesek / r.n if r.n else 0))
    dd_tel = dd["tel"]
    if elozo is not None:
        # a régi terv (az egységei szerint) marad, ha nem érezhetően rosszabb
        for i, r in enumerate(ered):
            if [[p.sema.azon, p.szin] for p in r.terv.lepesek] == elozo:
                if i and r.esely >= ered[0].esely - TURES:
                    ered.insert(0, ered.pop(i))
                break
    dontes, dontes_nev, megtart = None, None, None
    if SZABALY_HIVASRA:
        valaszt = utes_dontes(h, vl, tar, cel, max(1.0, hatarido_s - (time.time() - t0)) / 2,
                              jeloltek=[r.terv for r in ered[:UTES_TERV]],
                              hatar=vege if SZABALY_HATARIDO else None)
        if valaszt is not None:
            dontes, dontes_nev, ered, megtart = valaszt
            hasznalt = max((r.n for r in ered), default=0)
        dontes = _egyutt(h, dontes)
    fa = None
    if _tk.SZABALY["TERV_FA"] and dontes is None:
        from ..motor.tervfa import fa_epit
        fa = fa_epit(ered, (len(h.lejatszott) // 4) * 4, h.adu)
        if fa is not None and all(t is not ered[0].terv for t in fa.tervek):
            fa = None                            # a fa a választott vonalból indul
    return Rekord(uuid.uuid4().hex, 1, ered[0].terv, ered, list(h.lejatszott),
                  {u: set(h.kezek[u]) for u in (h.felvevo, h.asztal)}, h.felvevo, k, hasznalt,
                  time.time() - t0, dd_felso=dd_tel / dd['n'] if dd['n'] else None,
                  utes_dontes=dontes, utes_dontes_nev=dontes_nev, utes_megtart=megtart, cel_lent=lent,
                  fa=fa)


def _vilag_keszlet(h: Helyzet, kint: set, vilag_db: int, dd_fv):
    """A világok (a kint lévő lapok a két védő között, a megfigyelt színhiányokkal és az
    indítási megállapodással) és a DD-tár."""
    v1, v2 = sorted(h.vedok)
    jatszott_v = {u: {l for uu, l in h.lejatszott if uu == u} for u in (v1, v2)}
    kint_l = sorted(kint, key=str)
    n1 = 13 - len(jatszott_v[v1])
    alap = {h.felvevo: Kez(frozenset(h.kezek[h.felvevo])), h.asztal: Kez(frozenset(h.kezek[h.asztal])),
            v1: Kez(frozenset(set(kint_l[:n1]) | jatszott_v[v1])),
            v2: Kez(frozenset(set(kint_l[n1:]) | jatszott_v[v2]))}
    vl = _vilagok(Leosztas(alap), h, kint, vilag_db, (v1, v2))
    return vl, tj.DDTar(dd_fv, h.kontraktus)


def _egyutt(h: Helyzet, dontes: list | None) -> list | None:
    """HIVASRA_EGYUTT: a döntés kiegészítve a folyó ütés többi még nem tett kezünkre
    („szokásos lap”, None) — így a második kezünknél nem számol újra."""
    if not SZABALY_HIVASRA_EGYUTT:
        return dontes
    d = list(dontes or [])
    van = {int(x[0]) for x in d}
    for i, k in _hatralevo_helyeink(h):
        if i not in van:
            d.append([i, k, None, None])
    return sorted(d, key=lambda x: int(x[0])) or dontes


# --- VEDOHIVAS_AGAK (a szerkesztő, 2026-12-11, a 108. tábla) ------------------------------
# Ha tudjuk, hogy kiadjuk az ütést, és tudjuk, melyik védő üti, minden általa visszahívható
# színre legyen válaszunk. Ha előtte még dobnunk kell, a dobást „beárazzuk”: sorok a dobásaink,
# oszlopok a védő visszahívásai (az adu is, ha van még neki); egy cella: ha a védő ezt a
# színt hívja (a színből a nekünk legrosszabb lapot), a sorsolt világok hány százalékában
# teljesíthető még a szerződés (DD). A hívás valószínűsége: a világok hány százalékában ez
# a védő legjobb hívása. Dobás: ha van olyan, amely egyik visszahívás esélyét sem rontja
# (ingyenes — a szerkesztő: „olyan dobást választanék, amely nem jár séma-feladással”), az
# megy; ha nincs, a legkisebb rossz: a legnagyobb Σ P(hívás) · cella.
SZABALY_VEDOHIVAS_AGAK = os.getenv("KIBIC_K_VEDOHIVAS_AGAK", "1") != "0"
AGAK_VILAG = int(os.getenv("KIBIC_AGAK_VILAG", "40"))
AGAK_TURES = float(os.getenv("KIBIC_AGAK_TURES", "0.03"))   # ennyi eltérés a cellában még „ugyanannyi”


def _ures_szinek(h: Helyzet) -> dict[str, set[str]]:
    """A megfigyelt színhiányok: kéz → az üres színek (nem követte a hívott színt)."""
    ki: dict[str, set[str]] = {}
    for i in range(0, len(h.lejatszott), 4):
        utes = h.lejatszott[i:i + 4]
        sz = utes[0][1].szin
        for u, l in utes[1:]:
            if l.szin != sz:
                ki.setdefault(u, set()).add(sz)
    return ki


def kiado_vedo(h: Helyzet) -> tuple[str, str, Lap] | None:
    """A folyó ütésben a soron lévő kezünk után már csak egy védő (D) jön, és biztosan
    ütni tud: a hívott szín minden kint lévő lapja nála van (a másik védő üres a színben),
    és a legnagyobb közülük az ütés eddigi legjobb lapjánál és a mi lapjainknál is
    nagyobb. Vissza: (D, a hívott szín, az ütés eddigi legjobb lapja) vagy None."""
    n = len(h.lejatszott) % 4
    if not n:
        return None
    utes = h.lejatszott[-n:]
    kezdo, sz = utes[0][0], utes[0][1].szin
    u = kovetkezo_ules(kezdo, n)
    mieink = (h.felvevo, h.asztal)
    hatra = [kovetkezo_ules(kezdo, i) for i in range(n + 1, 4)]
    if u not in mieink or len(hatra) != 1 or hatra[0] in mieink:
        return None
    D = hatra[0]
    masik = next(x for x in h.vedok if x != D)
    if sz not in _ures_szinek(h).get(masik, set()):
        return None
    if any(l.szin != sz for _, l in utes if h.adu and l.szin == h.adu and sz != h.adu):
        return None                                  # (valaki lopott: a védő túlloplhat — nem ez az eset)
    j = _jatek(h, h.lejatszott)
    kint = j.kint(sz)
    if not kint:
        return None
    legjobb = max((l for _, l in utes if l.szin == sz), key=lambda l: l.rang)
    sajat = [l for l in j.kezek[u] if l.szin == sz]
    if max(l.rang for l in kint) <= max([legjobb.rang] + [l.rang for l in sajat]):
        return None
    return D, sz, legjobb


def _dobas_osztalyok(h: Helyzet, lapok: list[Lap]) -> list[Lap]:
    """Az egyenértékű dobások egy-egy képviselője (egy színben, köztük nincs kint lévő lap)."""
    lathato = set(h.kezek[h.felvevo]) | set(h.kezek[h.asztal]) | {l for _, l in h.lejatszott}
    kepv: list = []
    for l in sorted(lapok, key=lambda x: (x.szin, x.rang)):
        if kepv and kepv[-1].szin == l.szin and all(
                any(x.szin == l.szin and x.rang == r for x in lathato) for r in range(kepv[-1].rang + 1, l.rang)):
            continue
        kepv.append(l)
    return kepv


def vedohivas_agak(h: Helyzet, u: str, dd_fv, hatar: float | None = None) -> dict | None:
    """A dobás beárazása a védő visszahívásai szerint (VEDOHIVAS_AGAK). Vissza:
    {"vedo", "lapok": {lap: {szín: cella}}, "hivas": {szín: P}, "ertek": {lap: Σ}, "ingyenes": [lapok]}."""
    kv = kiado_vedo(h)
    if kv is None:
        return None
    D, sz, legjobb = kv
    j = _jatek(h, h.lejatszott)
    if any(l.szin == sz for l in j.kezek[u]):
        return None                                  # csak a dobás (a színt követő lap nem ez)
    lapok = _dobas_osztalyok(h, [l for l in j.kezek[u]])
    if len(lapok) < 2:
        return None
    _, kint = _allas(h, h.lejatszott)
    vl, _ = _vilag_keszlet(h, kint, AGAK_VILAG, dd_fv)
    k = h.kontraktus
    cel = _cel(k, 0)
    jatszott = [str(l) for _, l in h.lejatszott]
    sikerek: dict = {l: {} for l in lapok}
    hivas: dict = {}
    nv = 0
    for w in vl:
        if hatar is not None and time.time() > hatar:
            break
        dkez = [l for l in w.kezek[D].lapok if l.szin == sz] if hasattr(w.kezek[D], "lapok") else \
            [l for l in w.kezek[D] if l.szin == sz]
        lement = {l for _, l in h.lejatszott}
        utok = sorted((l for l in dkez if l not in lement and l.rang > legjobb.rang), key=lambda l: l.rang)
        if not utok:
            continue
        nv += 1
        for c in lapok:
            res = dd_fv(w, jatszott + [str(c), str(utok[0])], k)
            szinenkent: dict = {}
            for x in res:
                ll = Lap.parse(str(x.lap)) if not isinstance(x.lap, Lap) else x.lap
                szinenkent[ll.szin] = min(szinenkent.get(ll.szin, 99), x.felvevo_osszesen)
            if not szinenkent:
                continue
            for s_, t in szinenkent.items():
                sikerek[c].setdefault(s_, []).append(t >= cel)
            leg = min(szinenkent.values())
            jok = [s_ for s_, t in szinenkent.items() if t == leg]
            for s_ in jok:
                hivas[s_] = hivas.get(s_, 0.0) + 1.0 / len(jok) / len(lapok)
    if not nv:
        return None
    ossz = sum(hivas.values()) or 1.0
    hivas = {s_: x / ossz for s_, x in hivas.items()}
    cellak = {c: {s_: sum(v) / len(v) for s_, v in d.items()} for c, d in sikerek.items()}
    szinek = sorted({s_ for d in cellak.values() for s_ in d}, key="SHDC".index)
    legjobb_cella = {s_: max(cellak[c].get(s_, 0.0) for c in lapok) for s_ in szinek}
    ingyenes = [c for c in lapok if all(cellak[c].get(s_, 0.0) >= legjobb_cella[s_] - AGAK_TURES for s_ in szinek)]
    ertek = {c: sum(hivas.get(s_, 0.0) * cellak[c].get(s_, 0.0) for s_ in szinek) for c in lapok}
    return {"vedo": D, "lapok": cellak, "hivas": hivas, "ertek": ertek, "ingyenes": ingyenes,
            "szinek": szinek, "vilag": nv}


def agak_valaszt(ag: dict, lap: Lap, koltseg) -> Lap:
    """A dobás: az ingyenesek (egyik visszahívást sem rontják) közül, ha nincs ilyen, a
    legnagyobb Σ P(hívás) · cella szerint; egyenlőségnél az a lap, amelynek a színe a
    legkevesebbet veszít nélküle (DOBAS_POTENCIAL: a DD mindent lát, a színkezelés — pl. a
    ♣ ejtés negyedik lapja — nem), aztán a szokásos dobás."""
    if ag["ingyenes"]:
        jeloltek = ag["ingyenes"]
    else:
        m = max(ag["ertek"].values())
        jeloltek = [c for c in ag["lapok"] if ag["ertek"][c] >= m - AGAK_TURES / 2]
    k = {c: koltseg(c) for c in jeloltek}
    legkisebb = min(k.values())
    jok = [c for c in jeloltek if k[c] <= legkisebb + 1e-9]
    return lap if lap in jok else jok[0]


def _agak_szoveg(ag: dict, valasztott: Lap) -> str:
    jel = {"S": "♠", "H": "♥", "D": "♦", "C": "♣"}
    nev = {"N": "Észak", "S": "Dél", "E": "Kelet", "W": "Nyugat"}
    fej = "/".join(jel[s_] for s_ in ag["szinek"])
    hiv = " · ".join(f"{jel[s_]} {100 * ag['hivas'].get(s_, 0):.0f}%" for s_ in ag["szinek"])
    sorok = ", ".join(f"{_lap(c)} " + "/".join(f"{100 * d.get(s_, 0):.0f}" for s_ in ag["szinek"])
                      for c, d in ag["lapok"].items())
    mod = "ingyenes, egyik visszahívást sem rontja" if valasztott in ag["ingyenes"] else "a legkisebb rossz"
    return (f"védőhívás-ágak: {nev.get(ag['vedo'], ag['vedo'])} üt, majd hív ({hiv}). A teljesítés "
            f"dobásonként {fej} hívásra ({ag['vilag']} világ): {sorok} → {_lap(valasztott)} ({mod})")


def _hatralevo_helyeink(h: Helyzet) -> list[tuple[int, str]]:
    """A folyó ütésben a még nem tett kezeink: (index a lejátszásban, kéz)."""
    n = len(h.lejatszott) % 4
    if not n:
        return []
    kezdo = h.lejatszott[-n][0]
    eleje = len(h.lejatszott) - n
    return [(eleje + i, kovetkezo_ules(kezdo, i)) for i in range(n, 4)
            if kovetkezo_ules(kezdo, i) in (h.felvevo, h.asztal)]


def utes_dontes(h: Helyzet, vl, tar, cel: int, keret_s: float, jeloltek: list,
                tobblet: float = 0.05, csak_lapok: bool = False, hatar: float | None = None):
    """HIVASRA_TETT_LAP: a védő hívására tett lapjaink a terv részei (a szerkesztő,
    2026-11-22: „a játékterv a két kézre együtt készül”). A változatok:
      1. a hozzátevési sémák (technikak.yaml, `fajta: hozzatevesi`, pl. Bath-csel): a még
         nem tett KÉT kezünk teendője ebben az ütésben;
      2. a soron lévő kezünk minden (nem egyenértékű) szabályos lapja.
    Mindegyik a jelölt tervekkel, UGYANAZOKON az első `UTES_VILAG` világokon fut, és a
    döntés nélküli alappal vetjük össze (azonos minta: nincs fantom-nyereség). A nyertes
    legalább `tobblet` és `UTES_MIN_VILAG` világ nyereség. A sémák változatai mindig
    lefutnak, a lapoké az időkeretig. Vissza: (döntés [[index, kéz, lap|KICSI, ok]], név,
    eredmények, megtartott lapok) vagy None."""
    from ..motor.tervkonyvelo import DOB, KICSI
    from ..motor.tervsema import hozzatetelek
    from ..motor.tervszinpolitika import urites
    if not h.lejatszott or len(h.lejatszott) % 4 == 0 or not jeloltek or not vl:
        return None
    j0 = _jatek(h, h.lejatszott)
    u = j0.soron()
    if not j0.mi(u):
        return None
    i0 = len(h.lejatszott)
    valtozatok: list[tuple[str | None, dict, set]] = []
    allas, _ = _allas(h, h.lejatszott)
    if not csak_lapok:
        helyek = _hatralevo_helyeink(h)
        for hz in hozzatetelek(allas, technikak_betoltese()):
            if hz.teendo == "dob":
                # VESZTORE_ADU: csak a H kéz dob (a partnerünk a szokásos lapját teszi)
                H = hz.szerepek.get("H")
                d = {i: (k, DOB, f"{hz.rovid}: lopás helyett vesztőt dob") for i, k in helyek if k == H}
                if d:
                    valtozatok.append((hz.rovid, d, set(hz.megtart)))
                continue
            ok = f"{hz.rovid}: kiengedés (kicsi)" if hz.teendo == "kicsi" else hz.rovid
            valtozatok.append((hz.rovid, {i: (k, KICSI, ok) for i, k in helyek}, set(hz.megtart)))
    lapok = sorted(h.allas_mb.legalis, key=lambda l: (l.szin, l.rang))
    # egyenértékű lapok (egy színben, köztük csak a mi lapjaink vagy lement lapok): egy
    # képviselő (a legkisebb) elég
    lathato = set(h.kezek[h.felvevo]) | set(h.kezek[h.asztal]) | {l for _, l in h.lejatszott}
    kepv: list = []
    for l in lapok:
        if kepv and kepv[-1].szin == l.szin and all(
                any(x.szin == l.szin and x.rang == r for x in lathato) for r in range(kepv[-1].rang + 1, l.rang)):
            continue
        kepv.append(l)
    utes = h.lejatszott[len(h.lejatszott) - len(h.lejatszott) % 4:]
    min_db = 2
    if SZABALY_DOBAS_ELEMZES and utes and h.adu and not any(l.szin == utes[0][1].szin for l in lapok):
        # DOBAS_ELEMZES (a 38. tábla, 2026-12-03): ha a kéz a hívott színből üres, a dobások
        # közül nem a szimuláció választ — 20 világon két világ különbsége zaj (a ♣7 a
        # ♠4 helyett: 15/20 a 13/20 ellen, a ♦B eldobása is 15/20). A dobás lapját a
        # dobás szabálya (DOBAS_POTENCIAL) adja; a szimuláció csak a lopást veti össze vele.
        kepv = [l for l in kepv if l.szin == h.adu]
        min_db = 1
    if not SZABALY_LAPOK_PROBAJA:
        # TERV_ALAPU_LAP (a szerkesztő, 2026-12-03): a hívásra tett lapot a terv szabályai
        # és a sémák változatai adják; a lapok egyenkénti kipróbálása (20 világ, +2 világ
        # küszöb) nem terv alapú, és zajos — kikapcsolva
        kepv = []
    if len(kepv) >= min_db:
        # a sorrend: a legmagasabb és a legkisebb előbb (a két véglet a legkülönbözőbb)
        for l in dict.fromkeys([kepv[-1], kepv[0]] + kepv[1:-1]):
            valtozatok.append((None, {i0: (u, l, "a terv lapja a hívásra (a tervek szimulációja szerint)")},
                               set()))
    if not valtozatok:
        return None
    vln = vl[:UTES_VILAG]
    n = len(vln)
    t1 = time.time()
    if hatar is not None and t1 > hatar:
        return None                              # HATARIDO_OR: nincs idő a lapdöntésre
    urites()
    if _megallito() is not None and _megallito()():
        return None                              # sürgetés: nincs idő a lapdöntésre
    alap = ertekel_lepcsos(jeloltek, vln, h.felvevo, h.adu, h.lejatszott, tar, cel, elso=n,
                           hatar=hatar, min_vilag=0, allj=_megallito())
    if not alap or not alap[0].n:
        return None
    n = alap[0].n                                # (a határidő az alapot is csonkíthatja)
    legjobb = None
    for nev, d, megtart in valtozatok:
        # (név: a hozzátevési séma rövid neve; egy-egy lapnál nincs — az nem a terv neve)
        if nev is None and time.time() - t1 > keret_s:
            break
        if hatar is not None and time.time() > hatar:
            break                                # HATARIDO_OR: a sémák változatai is
        urites()                                 # az elemzők memóriája változatról változatra tiszta
        if _megallito() is not None and _megallito()():
            break
        er = ertekel_lepcsos(jeloltek, vln[:n], h.felvevo, h.adu, h.lejatszott, tar, cel, elso=n,
                             utes_dontes=d, megtart=megtart, hatar=hatar, min_vilag=0,
                             allj=_megallito())
        if not er or er[0].n < n:
            continue                             # csonka minta: nem vethető össze az alappal
        if legjobb is None or er[0].teljesult > legjobb[2][0].teljesult:
            legjobb = (nev, d, er, megtart)
    if legjobb is None:
        return None
    nev, d, er, megtart = legjobb
    if er[0].teljesult - alap[0].teljesult < max(UTES_MIN_VILAG, tobblet * n):
        return None
    dontes = [[i, k, l if l in (KICSI, DOB) else str(l), ok] for i, (k, l, ok) in sorted(d.items())]
    return dontes, nev, er, sorted(str(l) for l in megtart) or None


def _dd_fv(dd_zar):
    from ..solver import dds

    from ..motor import tervkonyvelo as _tk

    def fv(lo, jatszott, k):
        # (a forkolt értékelő folyamatban a szülő zára foglalt maradhatott: ott nem kell)
        if dd_zar is None or dds.parhuzamos() or _tk.PAR_GYEREK:
            return dds.lap_elemzes(lo, jatszott, k)
        with dd_zar:
            return dds.lap_elemzes(lo, jatszott, k)
    return fv


# LEPES_IDOKERET (2026-12-09, a 101. tábla): egy lépéskérés részei (a kiaduzás döntése,
# újratervezés, felülvizsgálat…) eddig külön-külön kapták a határidő 45%-át — együtt
# túlléphették a `deadline_ms`-t (a 12. lapnál 82 s + 172 s: az MB nem kapott lapot). Most
# a kérésnek közös kerete van (a határidő LEPES_ARANY része): minden rész legfeljebb a
# maradékot kapja, és az elhagyható részek (felülvizsgálat, előkészítés, a kiaduzás és a
# hívásra tett lap döntése) kimaradnak, ha a maradék kevesebb, mint a határidő
# OPCIONALIS_MIN része — ilyenkor a meglévő terv lapja megy.
SZABALY_LEPES_IDOKERET = os.getenv("KIBIC_K_LEPES_IDOKERET", "1") != "0"
LEPES_ARANY = float(os.getenv("KIBIC_LEPES_ARANY", "0.85"))
OPCIONALIS_MIN = float(os.getenv("KIBIC_OPCIONALIS_MIN", "0.30"))


def _lepes_maradek() -> float | None:
    """A folyó lépéskérés közös keretéből hátralévő idő (s), vagy None (nincs keret)."""
    vege = getattr(_SZAL, "lepes_vege", None)
    return None if vege is None else vege - time.time()


def _van_ido_opcionalisra(keres: dict) -> bool:
    m = _lepes_maradek()
    return m is None or m >= OPCIONALIS_MIN * int(keres.get("deadline_ms") or 60000) / 1000


def _hatarido_s(keres: dict, elso: bool = False) -> float:
    alap = int(keres.get("deadline_ms") or 60000) / 1000 * (ELSO_ARANY if elso else ARANY)
    m = _lepes_maradek()
    return alap if m is None else max(1.0, min(alap, m))


# --- a végrehajtó a mostani állásig ----------------------------------------------------

def _kenyszer(rek: Rekord) -> dict:
    """A terv döntése a védő hívására tett lapjainkról, a végrehajtó alakjában (a lap
    nélküli bejegyzés: megvizsgálva, a szokásos hozzátevés marad)."""
    from ..motor.tervkonyvelo import DOB, HALASZT, KICSI, KIUTES
    ki = {}
    for x in rek.utes_dontes or []:
        i_, u_, l_ = x[0], x[1], x[2]
        if l_ is None:
            continue
        ok = x[3] if len(x) > 3 else None
        ki[int(i_)] = (u_, l_ if l_ in (KICSI, DOB, KIUTES, HALASZT) else Lap.parse(l_), ok)
    return ki


def _utes_dontes_kell(rek: Rekord, h: Helyzet, v: Vegrehajto) -> bool:
    """A felvevő oldal lapja a terv folyó ütésében, amelyről a terv még nem döntött (a
    terv ebben az ütésben, egy korábbi lapunknál készült)."""
    if not SZABALY_HIVASRA:
        return False
    i = len(h.lejatszott)
    t = len(rek.lejatszott)
    if any(int(x[0]) == i for x in rek.utes_dontes or []):
        return False
    if i % 4 and t <= i and SZABALY_VESZTORE_ADU and _lepesnel_hozzatetel(h):
        # VESZTORE_ADU: a védő hívására a lopás helyett vesztő dobása — a lépéskérésnél is
        # a szimuláció dönt (a terv korábbi ütésben készült)
        return True
    if not i % 4 or not t % 4 or t >= i or t // 4 != i // 4:
        return False
    return True


def _uj_dobohely(rek: Rekord, h: Helyzet) -> str | None:
    """A folyó ütésben most alkalmazható DOBOHELY_VARAS, amellyel a terv még nem számol:
    a hívott lap neve (pl. „♦D”), vagy None."""
    from ..motor.tervsema import peldanyok
    if not len(h.lejatszott) % 4:
        return None
    try:
        allas, _ = _allas(h, h.lejatszott)
        uj = [p for p in peldanyok(allas, technikak_betoltese()) if p.sema.azon == "DOBOHELY_VARAS"]
    except Exception:                            # noqa: BLE001
        return None
    van = {p.szin for p in rek.terv.lepesek if p.sema.azon == "DOBOHELY_VARAS"}
    for p in uj:
        if p.szin not in van:
            return _szep(str(allas.utes[0][1]))
    return None


def _elokeszites_kell(rek: Rekord, h: Helyzet) -> bool:
    """ELOKESZITHETO_TERVEK: mi hívunk, és nagy a rés (a mindent látó felvevő legalább
    GYENGE_RES-sel jobb a legjobb tervnél); erről az ütésről még nem döntöttünk."""
    if not SZABALY_ELOKESZITES or len(h.lejatszott) % 4 or not rek.eredmenyek:
        return False
    i = len(h.lejatszott)
    if any(int(x[0]) == i for x in rek.utes_dontes or []):
        return False
    j = _jatek(h, h.lejatszott)
    if not j.mi(j.soron()):
        return False
    es = rek.esely_most if rek.esely_most is not None else rek.eredmenyek[0].esely
    return rek.dd_felso is not None and rek.dd_felso - es >= GYENGE_RES


def _elokeszitheto(keres: dict, h: Helyzet, rek: Rekord, dd_zar, mostani: Lap | None = None):
    """ELOKESZITHETO_TERVEK: (kártya, terv, legjobb, unió, alap, n) vagy None. Az alap a
    mostani terv és — ha a terv lapja (`mostani`) ismert — a terv lapjával kezdődő csoport
    legjobbja közül a nagyobb: így a csoportok legjobbjai (több terv maximuma) nem a
    mostani egyetlen tervvel versenyeznek (a válogatás torzítása, a 49. tábla tesztje)."""
    from dataclasses import replace
    from ..motor.tervszinpolitika import urites
    j = _jatek(h, h.lejatszott)
    u = j.soron()
    i0 = len(h.lejatszott)
    allas, kint = _allas(h, h.lejatszott, rek.cel_lent)
    ig = igeny(h, h.lejatszott, rek.cel_lent)
    v1_, v2_ = kovetkezo_ules(h.felvevo, 1), kovetkezo_ules(h.felvevo, 3)
    ures = szabad_helyek(h.lejatszott, v1_, v2_)
    # a jelöltek: színenként a legmagasabb és a legkisebb lap
    jel = []
    for sz in "SHDC":
        lap = sorted((l for l in j.kezek[u] if l.szin == sz), key=lambda l: l.rang)
        for l in ({lap[-1], lap[0]} if lap else set()):
            jel.append(l)
    if mostani is not None and mostani in j.kezek[u] and mostani not in jel:
        jel.append(mostani)
    vl, tar = _vilag_keszlet(h, kint, ELOKESZITES_VILAG, _dd_fv(dd_zar))
    if not vl:
        return None
    n = len(vl)
    cel = _cel(h.kontraktus, rek.cel_lent)
    hatar = time.time() + _hatarido_s(keres) if SZABALY_HATARIDO else None
    urites()
    alap = ertekel_lepcsos([rek.terv], vl, h.felvevo, h.adu, h.lejatszott, tar, cel, elso=n,
                           hatar=hatar, min_vilag=0, allj=_megallito(), legjobb=0)
    if not alap or not alap[0].n:
        return None
    n = min(n, alap[0].n)
    alap_db = sum(1 for i, ok in alap[0].vilag_siker.items() if ok and i < n)
    alap_siker = {i: ok for i, ok in alap[0].vilag_siker.items() if i < n}
    legjobb = None
    for c in jel:
        if _megallito() is not None and _megallito()():
            break
        if hatar is not None and time.time() > hatar:
            break
        kez = {x: set(y) for x, y in allas.kezek.items()}
        kez[u].discard(c)
        # magas lap: saját ütés, ha nincs kint nála nagyobb ugyanabban a színben
        nyero = not any(x.szin == c.szin and x.rang > c.rang for x in kint)
        a2 = replace(allas, kezek=kez, cel=max(0, allas.cel - (1 if nyero else 0)),
                     hatra=allas.hatra - 1, kovetes={}, utes=[])
        tervek = tervjeloltek(a2, technikak_betoltese(), max_db=60, igeny=max(0, ig - (1 if nyero else 0)),
                              ures=ures, max_szim=ELOKESZITES_TERV)[:ELOKESZITES_TERV]
        if not tervek:
            continue
        urites()
        er = ertekel_lepcsos(tervek, vl[:n], h.felvevo, h.adu, h.lejatszott, tar, cel, elso=n,
                             utes_dontes={i0: (u, c, None)}, hatar=hatar, min_vilag=0,
                             allj=_megallito(), legjobb=0)
        er = [r for r in er if r.n >= n]
        if not er:
            continue
        b = max(er, key=lambda r: sum(1 for i, ok in r.vilag_siker.items() if ok and i < n))
        b_db = sum(1 for i, ok in b.vilag_siker.items() if ok and i < n)
        unio = len({i for r in er for i, ok in r.vilag_siker.items() if ok and i < n})
        if c == mostani and b_db > alap_db:
            alap_db = b_db
            alap_siker = {i: ok for i, ok in b.vilag_siker.items() if i < n}
        if legjobb is None or b_db > legjobb[2]:
            legjobb = (c, b.terv, b_db, unio, {i: ok for i, ok in b.vilag_siker.items() if i < n})
    if legjobb is None:
        return None
    # ELOKESZITES_PAROS: a legjobb csoport a párosított összevetésben (ugyanazokon a
    # világokon) elkülönül-e a mostani tervtől: nyert − vesztett ≥ 2·√(nyert + vesztett) + 1
    # (mint a DONTO_SZAKASZ) — a csoportok legjobbja több terv maximuma, a kis különbség zaj
    ny = sum(1 for i, ok in legjobb[4].items() if ok and not alap_siker.get(i, False))
    ve = sum(1 for i, ok in legjobb[4].items() if not ok and alap_siker.get(i, False))
    elkulonul = not ELOKESZITES_PAROS or ny - ve >= 2 * (ny + ve) ** 0.5 + 1
    return legjobb[:4] + (alap_db if elkulonul else max(alap_db, legjobb[2]), n)


def _kiutes_dontes_kell(rek: Rekord, h: Helyzet, v: Vegrehajto) -> bool:
    """KIUTES_DONTES: mi hívunk, a kiaduzás kiadná az ütést (kint van a mieinknél magasabb
    adu), a hívó kézben van adu és más lap is, és erről az ütésről még nem döntöttünk."""
    if not SZABALY_KIUTES_DONTES or not h.adu or len(h.lejatszott) % 4:
        return False
    i = len(h.lejatszott)
    if any(int(x[0]) == i for x in rek.utes_dontes or []):
        return False
    j = v.j
    u = j.soron()
    if not j.mi(u):
        return False
    try:
        if v._kiadando_aduk() == 0:
            return False
    except Exception:                            # noqa: BLE001
        return False
    sajat = j.kezek[u]
    return any(l.szin == h.adu for l in sajat) and any(l.szin != h.adu for l in sajat)


def _lepes_kiutes_dontes(keres: dict, h: Helyzet, rek: Rekord, dd_zar, v: Vegrehajto | None = None):
    """KIUTES_DONTES: a kiaduzás most (KIUTES) és később (HALASZT) a terv folytatásával,
    ugyanazokon a világokon. Vissza: (döntés, KIUTES/HALASZT, teljesült [most, később], n)."""
    from ..motor.tervkonyvelo import HALASZT, KIUTES
    from ..motor.tervszinpolitika import urites
    _, kint = _allas(h, h.lejatszott)
    vl, tar = _vilag_keszlet(h, kint, VILAG, _dd_fv(dd_zar))
    if not vl:
        return None
    i0 = len(h.lejatszott)
    u = _jatek(h, h.lejatszott).soron()
    # a folytatás a felvétel céljával fut (a csökkentett cél a végrehajtó szabályait
    # — keret, halasztás — kikapcsolná, és nem a teljesítést mérnénk)
    cel = _cel(h.kontraktus)
    hatar = time.time() + _hatarido_s(keres) if SZABALY_HATARIDO else None
    eredm = {}
    n = len(vl)
    for mod in (KIUTES, HALASZT):
        urites()
        if _megallito() is not None and _megallito()():
            return None
        er = ertekel_lepcsos([rek.terv], vl[:n], h.felvevo, h.adu, h.lejatszott, tar, cel, elso=n,
                             utes_dontes={i0: (u, mod, None)}, hatar=hatar, min_vilag=0,
                             allj=_megallito(), legjobb=0)
        # (legjobb=0: a terv sorrendváltozatai nélkül — különben mindkét ágon a legjobb
        # változat nyerne, és a döntés a változatok közt veszne el)
        if not er or not er[0].n:
            return None
        n = min(n, er[0].n)
        eredm[mod] = er[0]
    # (a határidő csonkíthatja: csak a közös világokon vethető össze)
    # a mérce a felvétel teljesítése (akkor is, ha a terv csökkentett céllal készült);
    # ha egyik változat sem teljesít sehol, a terv célja
    def db(er, c):
        return sum(1 for i, x in er.vilag_utes.items() if i < n and x >= c)
    teljes = _cel(h.kontraktus)
    most, kesobb = db(eredm[KIUTES], teljes), db(eredm[HALASZT], teljes)
    if most == kesobb == 0:
        c = _cel(h.kontraktus, rek.cel_lent)
        most, kesobb = db(eredm[KIUTES], c), db(eredm[HALASZT], c)
    if abs(most - kesobb) < UTES_MIN_VILAG:
        if SZABALY_KIUTES_DONTETLEN and v is not None and not v._kiutes_varjon():
            ok = (f"kiaduzás most: a szimuláció szerint {most}/{n} – {kesobb}/{n}, nincs érdemi "
                  f"különbség — az adu elsőbbsége (a keretbe belefér)")
            return [[i0, u, KIUTES, ok]], KIUTES, (most, kesobb), n
        return None, None, (most, kesobb), n
    mod = KIUTES if most > kesobb else HALASZT
    ok = (f"{'kiaduzás most' if mod == KIUTES else 'a kiaduzás vár'}: a szimuláció szerint "
          f"{max(most, kesobb)}/{n} a {min(most, kesobb)}/{n} ellen")
    return [[i0, u, mod, ok]], mod, (most, kesobb), n


def _lepesnel_hozzatetel(h: Helyzet) -> bool:
    """Van-e a folyó ütésben lépéskérésnél is mérlegelendő hozzátevési séma (`dob`)."""
    from ..motor.tervsema import hozzatetelek
    try:
        allas, _ = _allas(h, h.lejatszott)
        return any(hz.teendo == "dob" for hz in hozzatetelek(allas, technikak_betoltese()))
    except Exception:                            # noqa: BLE001
        return False


def _lepes_utes_dontes(keres: dict, h: Helyzet, rek: Rekord, dd_zar):
    """A folyó ütés soron lévő lapunk a terv szerint: a mostani terv a mostani
    állásból, a változatok ugyanazokon a világokon (`utes_dontes`)."""
    _, kint = _allas(h, h.lejatszott)
    vl, tar = _vilag_keszlet(h, kint, VILAG, _dd_fv(dd_zar))
    v = utes_dontes(h, vl, tar, _cel(h.kontraktus, rek.cel_lent), max(1.0, _hatarido_s(keres) / 2), [rek.terv],
                    hatar=time.time() + _hatarido_s(keres) if SZABALY_HATARIDO else None)
    return (v[0], v[1], v[3]) if v else None


def _nyero_osszevetes(keres: dict, h: Helyzet, rek: Rekord, dd_zar, v, u: str, lap: Lap):
    """NYERO_OSSZEVETES: a színelemző a védő hívására nem a nyerőt tenné (impassz,
    kiengedés). A terv szimulációja ugyanazokon a világokon: a terv lapja és az „üt a
    nyerővel” (a legolcsóbb nyerő). Ha a nyerő legalább egy világgal jobb, az megy.
    Vissza: (lap, indoklás) vagy None (marad a terv lapja)."""
    utes = h.lejatszott[len(h.lejatszott) - len(h.lejatszott) % 4:]
    if not utes or utes[0][0] in (h.felvevo, h.asztal):
        return None
    hivott = utes[0][1].szin
    nyerok = [l for l in h.allas_mb.legalis if l.szin == hivott and v._nyero(l)]
    if not nyerok or lap in nyerok:
        return None
    w = min(nyerok, key=lambda x: x.rang)
    try:
        _, kint = _allas(h, h.lejatszott)
        vl, tar = _vilag_keszlet(h, kint, VILAG, _dd_fv(dd_zar))
        vln = vl[:UTES_VILAG]
        cel = _cel(h.kontraktus, rek.cel_lent)
        hatar = time.time() + _hatarido_s(keres) / 2 if SZABALY_HATARIDO else None
        alap = ertekel_lepcsos([rek.terv], vln, h.felvevo, h.adu, h.lejatszott, tar, cel, elso=len(vln),
                               hatar=hatar, min_vilag=0, allj=_megallito())
        if not alap or not alap[0].n:
            return None
        n = alap[0].n
        d = {len(h.lejatszott): (u, w, "üt a nyerővel (a terv szimulációja szerint)")}
        er = ertekel_lepcsos([rek.terv], vln[:n], h.felvevo, h.adu, h.lejatszott, tar, cel, elso=n,
                             utes_dontes=d, hatar=hatar, min_vilag=0, allj=_megallito())
    except Exception:                            # noqa: BLE001 — marad a terv lapja
        return None
    if not er or er[0].n < n or er[0].teljesult <= alap[0].teljesult:
        return None
    return w, (f"üt a nyerővel ({_lap(w)}): a teljes terv szerint {er[0].teljesult}/{n}, a színkezelés "
               f"lapja ({_lap(lap)}) {alap[0].teljesult}/{n} — az impassz rontaná a tervet")


def _terv_nev(rek: Rekord) -> str:
    """A terv neve; a hozzátevési séma (pl. „♠ Bath-csel”) az elején."""
    return (f"{rek.utes_dontes_nev} → " if rek.utes_dontes_nev else "") + rek.terv.nev


def _vilag_fv(h: Helyzet):
    """MAGAS_LOPAS (b): a mostani állás sorsolt világai (a licit és az indulás szerint), a
    végrehajtónak lustán — csak a mostani lapszámnál (a régebbi lapok újrajátszásánál a
    mostani világok jövőbeli tudást hordoznának)."""
    tar: dict = {}

    def fv(n: int):
        if n != len(h.lejatszott):
            return None
        if "vl" not in tar:
            try:
                _, kint = _allas(h, h.lejatszott)
                v1, v2 = sorted(h.vedok)
                jatszott_v = {u: {l for uu, l in h.lejatszott if uu == u} for u in (v1, v2)}
                kint_l = sorted(kint, key=str)
                n1 = 13 - len(jatszott_v[v1])
                lo = Leosztas({h.felvevo: Kez(frozenset(h.kezek[h.felvevo])),
                               h.asztal: Kez(frozenset(h.kezek[h.asztal])),
                               v1: Kez(frozenset(set(kint_l[:n1]) | jatszott_v[v1])),
                               v2: Kez(frozenset(set(kint_l[n1:]) | jatszott_v[v2]))})
                tar["vl"] = _vilagok(lo, h, kint, VILAG, (v1, v2))
            except Exception:                    # noqa: BLE001
                tar["vl"] = None
        return tar["vl"]
    return fv


JELOLT_VEDES_MIN_N = int(os.getenv("KIBIC_JELOLT_VEDES_MIN_N", "20"))


def _jeloltek_vedes(rek: Rekord) -> list | None:
    """JELOLT_VEDES: a lejátszott jelöltek (esély, a sémaegységeik szerepeinek lapjai, az
    elemzős színkezeléseik színei) a dobáshoz — legalább JELOLT_VEDES_MIN_N világon."""
    ki = []
    for r in rek.eredmenyek or []:
        if not r.n or r.n < min(JELOLT_VEDES_MIN_N, max(x.n for x in rek.eredmenyek)):
            continue
        lapok, szinek = set(), set()
        for p in r.terv.lepesek:
            if p.sema.fajta == "elemzo":
                szinek.add(p.szin)
            else:
                lapok |= set(p.hasznal) | set(p.elfogyaszt)
        ki.append((r.teljesult / r.n, frozenset(lapok), frozenset(szinek)))
    return ki or None


def _semak_vedes(rek: Rekord) -> list | None:
    """SEMA_MEGORZES: a lejátszott jelöltek sémaegységei (séma + szín szerint egyszer): a
    szerepeik lapjai, a színükben még hátralévő köreik száma, elemzős-e, és a legjobb
    rájuk épülő jelölt terv esélye."""
    ered = [r for r in rek.eredmenyek or [] if r.n]
    if not ered:
        return None
    min_n = min(JELOLT_VEDES_MIN_N, max(r.n for r in ered))
    semak: dict = {}
    for r in ered:
        if r.n < min_n:
            continue
        for p in r.terv.lepesek:
            k = (p.sema.azon, p.szin)
            s = semak.get(k)
            if s is None:
                semak[k] = s = {"szin": p.szin, "elemzo": p.sema.fajta == "elemzo", "esely": 0.0,
                                "lapok": frozenset(p.hasznal) | frozenset(p.elfogyaszt),
                                "korok": sum(1 for kk in p.korok
                                             if kk.szin == p.szin and kk.fajta in ("lehiv", "impassz", "kiad"))}
            s["esely"] = max(s["esely"], r.esely)
    return list(semak.values()) or None


def vegrehajto(rek: Rekord, h: Helyzet, begyujtott=frozenset()) -> tuple[Vegrehajto, tj.Jatek, list[str]]:
    """A terv végrehajtója a tervezés pillanatától a mostani állásig: a lement
    lapokon végigmegy (a saját döntéseit is meghozza, hogy az egységek állapota a
    megfigyelés szerint haladjon). Vissza: a végrehajtó, a játék, és az eltérések
    (a mi oldalunkon nem a javasolt lap ment le)."""
    j = _jatek(h, rek.lejatszott)
    v = Vegrehajto(rek.terv, j, naplo=[])
    v.cel = _cel(rek.kontraktus, rek.cel_lent)
    v.vilag_fv = _vilag_fv(h)
    v.kenyszer = _kenyszer(rek)
    v.megtart = {Lap.parse(x) for x in rek.utes_megtart or []}
    v.jeloltek_vedes = _jeloltek_vedes(rek)
    v.semak_vedes = _semak_vedes(rek)
    elteresek = []
    for u, l in h.lejatszott[len(rek.lejatszott):]:
        if j.mi(u):
            javasolt = v.lap(u)
            if javasolt != l:
                if (len(j.lapok), str(l)) not in begyujtott:     # a begyűjtés lapja nem eltérés
                    elteresek.append(f"{len(j.lapok) // 4 + 1}. ütés: a javaslat {_lap(javasolt)} volt, "
                                     f"{_lap(l)} ment le")
                    v.naplo.append(elteresek[-1])
                if v.folyo is not None and v.folyo[2] == len(j.lapok):
                    v.folyo = None
                v.szandek = {}
        j.tesz(u, l)
    return v, j, elteresek


def kimutatasok(rek: Rekord, h: Helyzet, v=None) -> list[tuple[str, str]]:
    """A terv óta megfigyelt új színhiányok (kéz, szín), amelyeket még nem ellenőriztünk.
    Ha a színben már nincs kint lap, a kimutatás semmit sem mond."""
    regi = {(k.kez, k.szin) for k in _szinhianyok(rek.lejatszott, h.vedok)} | set(rek.ellenorzott)
    _, kint = _allas(h, h.lejatszott)
    ures = {sz for sz in "SHDC" if not any(l.szin == sz for l in kint)}
    return [(k.kez, k.szin) for k in _szinhianyok(h.lejatszott, h.vedok)
            if (k.kez, k.szin) not in regi and k.szin not in ures]


def _kimutatas_szoveg(km) -> str:
    return ", ".join(f"{KEZ_NEV[k]} nem adott {SZIN[sz]}-t" for k, sz in km)


def terv_esely_most(rek: Rekord, h: Helyzet, dd_zar=None, vilag_db: int | None = None,
                    hatar: float | None = None, min_vilag: int = 0) -> tuple[float, int]:
    """TERV_MEGTARTAS: a mostani terv esélye a látott lapokkal összeférő elosztásokon —
    a terv a tervezés pillanatától indul, a valóban lement lapokat lejátssza, aztán a
    védők a mindent látó védő szerint játszanak. Vissza: (esély, világok száma)."""
    vilag_db = vilag_db or VILAG
    _, kint = _allas(h, h.lejatszott)
    v1, v2 = sorted(h.vedok)
    jatszott_v = {u: {l for uu, l in h.lejatszott if uu == u} for u in (v1, v2)}
    kint_l = sorted(kint, key=str)
    n1 = 13 - len(jatszott_v[v1])
    lo = Leosztas({h.felvevo: Kez(frozenset(h.kezek[h.felvevo])), h.asztal: Kez(frozenset(h.kezek[h.asztal])),
                   v1: Kez(frozenset(set(kint_l[:n1]) | jatszott_v[v1])),
                   v2: Kez(frozenset(set(kint_l[n1:]) | jatszott_v[v2]))})
    vl = _vilagok(lo, h, kint, vilag_db, (v1, v2))
    tar = tj.DDTar(_dd_fv(dd_zar), h.kontraktus)
    cel = _cel(h.kontraktus, rek.cel_lent)
    kenyszer = h.lejatszott[len(rek.lejatszott):]
    ok = n = 0
    for i, w in enumerate(vl):
        if hatar is not None and n >= min_vilag and time.time() > hatar:
            break                                  # NAGY_RES_ELLENORZES: időkeret
        def dd_vedo(j, i=i, w=w):
            return tj._vedo_lap(tar(i, w, j.lapok))
        ok += lejatszik(rek.terv, w, rek.felvevo, h.adu, rek.lejatszott, dd_vedo, cel=cel,
                        kenyszer=kenyszer, utes_dontes=_kenyszer(rek),
                        megtart={Lap.parse(x) for x in rek.utes_megtart or []}) >= cel
        n += 1
    return (ok / n if n else 0.0), n


def terv_borult(elotte: float, most: float, n: int) -> bool:
    """A terv borult, ha az esélye érezhetően csökkent (a szerkesztő, 2026-11-21: „a terv
    esélyének csökkenése azt jelenti, hogy valami alapvetően megváltozott”). Érezhető: a
    nullára esés, vagy legalább 10 pont és a mintavétel kétszeres szórása."""
    if most <= 0 < elotte:
        return True
    szoras = (max(elotte * (1 - elotte), 0.0) / max(n, 1)) ** 0.5
    return elotte - most >= max(0.10, 2 * szoras)


# --- a válaszok -------------------------------------------------------------------------

def _alap_valasz(keres: dict, muvelet: str, status: str, summary: str) -> dict:
    return {"protocol": PROTOKOLL, "request_id": keres.get("request_id"), "operation": muvelet,
            "status": status, "summary": summary, "plan_id": None, "plan_revision": None,
            "action": None, "execution": "proposal_only",
            "limitations": KORLATOK, "meta": {"pipeline": "kibic_tervmuhely", "source": "model"}}


KORLATOK = [
    "Első változat (2026-11-18): a terv egy- vagy kételemű esélysor a technikasémákból "
    "(ejtés, impassz, lopásos kimagasítás, lopás a rövid kézben).",
    "Az esély sorsolt világokon, mindent látó (DD) védők ellen; a licitből nem következtet.",
    "Beszorítást, végjátékot, kiengedést még nem tervez; az átmeneteket körről körre "
    "választja (még nincs előrenézés).",
]


def _html(cim: str, reszek: list[tuple[str, str]]) -> dict:
    stilus = ("body{font:16px/1.5 system-ui;margin:1.5rem auto;padding:0 1rem;max-width:900px;"
              "background:#f6f5f0;color:#1d2b26}h1{font-size:1.4rem}h2{font-size:1.1rem;margin:0 0 .5rem}"
              "section{background:#fff;border:1px solid #d5d9d0;border-radius:10px;padding:.8rem 1rem;"
              "margin:.8rem 0}table{border-collapse:collapse}td,th{padding:.2rem .6rem;text-align:left;"
              "border-bottom:1px solid #eee}.lap{font-size:1.8rem;font-weight:700}.halv{color:#667}")
    test = "".join(f"<section><h2>{html.escape(c)}</h2>{t}</section>" for c, t in reszek)
    doc = (f"<!doctype html><html lang=\"hu\"><meta charset=\"utf-8\"><title>{html.escape(cim)}</title>"
           f"<style>{stilus}</style><body><h1>{html.escape(cim)}</h1>{test}</body></html>")
    return {"title": cim, "format": "html", "html": doc}


def _helyzet_html(h: Helyzet, rek: Rekord) -> str:
    j = _jatek(h, rek.lejatszott)
    cel = _cel(rek.kontraktus, rek.cel_lent)
    kesz = len(rek.lejatszott) // 4
    k = rek.kontraktus
    sor = (f"<p>{k.szint}{'NT' if k.szin == 'NT' else SZIN[k.szin]} {KEZ_NEV[rek.felvevo]}ról. "
           f"Kell: {cel} ütés; eddig {kesz} ütés ment le, ebből {j.felvevo_utesek()} a miénk.</p>")
    kezek = "".join(
        f"<p><b>{KEZ_NEV[u]}</b>: " + " ".join(
            SZIN[sz] + "".join(('10' if l.ertek == 'T' else l.ertek)
                               for l in sorted(j.kezek[u], key=lambda x: -x.rang) if l.szin == sz)
            for sz in "SHDC") + "</p>" for u in (rek.felvevo, kovetkezo_ules(rek.felvevo, 2)))
    return sor + kezek


def _hibrid(rek: Rekord) -> bool:
    if rek.dd_felso is None or not rek.eredmenyek or HIBRID >= 1:
        return False
    return rek.eredmenyek[0].esely < rek.dd_felso - HIBRID


def _osztaly_cella(t) -> str:
    """ADU_OSZTALY: a terv esélye aduvesztő-osztályonként (j vesztő: P(siker | j))."""
    oe = getattr(t, "osztaly_esely", None)
    ao = getattr(t, "adu_osztalyok", None)
    if not oe or ao is None:
        return ""
    return " · ".join(f"{j}: {100 * oe[j]:.0f}%" for j in ao.osztalyok() if j in oe)


def _terv_html(rek: Rekord) -> str:
    ao = next((getattr(r.terv, "adu_osztalyok", None) for r in rek.eredmenyek
               if getattr(r.terv, "adu_osztalyok", None) is not None), None)
    sorok = "".join(
        f"<tr><td>{'➜ ' if r.terv is rek.terv else ''}{html.escape(_szep(r.terv.nev))}</td>"
        f"<td>{'' if r.terv.elozetes is None else f'{100 * r.terv.elozetes:.0f}%'}</td>"
        + (f"<td>{_osztaly_cella(r.terv)}</td>" if ao is not None else "")
        + f"<td>{100 * r.esely:.0f}%</td><td>{(r.utesek / r.n if r.n else 0):.2f}</td></tr>"
        for r in rek.eredmenyek[:12])
    fej = ""
    if ao is not None:
        fej = ("<p>Aduvesztők (a kiaduzás alapkezelésével): "
               + ", ".join(f"{j}: {100 * p:.0f}%" for j, p in ao.eloszlas.items())
               + f". A mellékszínek várható vesztői {ao.mellek_vesztok:.1f}, a megengedett kiadás "
               f"{ao.megengedett}; a még szükséges forrás aduvesztőnként: "
               + ", ".join(f"{j}: {ao.igeny(j)}" for j in ao.osztalyok()) + ".</p>")
    return (fej + f"<table><tr><th>Terv (sorrendben)</th><th>Esély a forrásokból</th>"
            + ("<th>Aduvesztő szerint</th>" if ao is not None else "")
            + f"<th>Teljesít a lejátszásban</th><th>Átlag ütés</th></tr>{sorok}</table>"
            f"<p class=\"halv\">{rek.vilag} sorsolt világ, DD-védők ellen; {rek.ido_s:.1f} s. "
            + (f"A mindent látó (DD) felvevő ugyanezeken a világokon {100 * rek.dd_felso:.0f}%-ot teljesít."
               if rek.dd_felso is not None else "") + "</p>"
            + (f"<p><b>A terv messze elmarad a DD-felső határtól</b> (több mint {100 * HIBRID:.0f} pont): "
               "a technikák nem fedik ezt a partit; a lépéskérésre a kibic általános lejátszója ad lapot.</p>"
               if _hibrid(rek) else ""))


def _egysegek_html(terv: KTerv, v: Vegrehajto | None = None) -> str:
    if not terv.lepesek:
        return "<p>Nincs technika: a nyerők begyűjtése (adukör, ha kell).</p>"
    allapot = {"var": "vár", "siker": "sikerült", "kudarc": "nem sikerült", "elmarad": "elmarad",
               "kesz": "kész"}
    ki = "<ol>"
    for i, p in enumerate(terv.lepesek):
        e = v.egysegek[i] if v is not None else None
        korok = []
        for n, k in enumerate(p.korok):
            t = {"lehiv": "lehívás", "impassz": "impassz", "lop": "lopás"}.get(k.fajta, k.fajta)
            if k.lap is not None:
                t += f" {_lap(k.lap)}"
            if k.hivo:
                t += f" ({KEZ_NEV[k.hivo]} hív)"
            if k.csak_ha_siker:
                t += ", ha sikerült"
            if e is not None and n < e.i:
                t = f"<s>{t}</s>"
            korok.append(t)
        siker = html.escape(str(p.sema.siker))
        all_ = f" — <b>{allapot.get(e.allapot, e.allapot)}</b>" if e is not None else ""
        ki += (f"<li><b>{html.escape(p.rovid)}</b>{all_}<br>"
               f"<span class=\"halv\">{html.escape(p.sema.nev)}</span><br>"
               f"körök: {'; '.join(korok)}<br><span class=\"halv\">feltétel (rejtett): {siker}"
               f"{'; kudarca egy ütés' if p.sema.kudarc_koltseg else ''}</span></li>")
    return ki + (f"</ol><p class=\"halv\">Igény: {terv.igeny} (a hiányzó ütések, illetve a vesztőtöbblet). "
                 "A biztos egységek mindig a terv részei; az esélyesek sorban jönnek, amíg a "
                 "megszerzett hozam el nem éri az igényt — ha egy nem sikerül, a következő. "
                 "Az átmeneteket és az aduköröket a végrehajtó körről körre illeszti be.</p>")


def _uj_terv(keres: dict, h: Helyzet, kulcs: tuple, dd_zar, ok: str,
             elozo: Rekord | None = None) -> Rekord:
    # TERVEZES_FOLYIK (2026-12-10, a 107. tábla): a parti tervezése egyszerre egy szálon —
    # a /play tervműhelyes útja (a /step tartalékaként) ne kezdjen mellette egy másodikat
    _TERVEZES[kulcs] = threading.current_thread()
    try:
        return _uj_terv_(keres, h, kulcs, dd_zar, ok, elozo)
    finally:
        if _TERVEZES.get(kulcs) is threading.current_thread():
            _TERVEZES.pop(kulcs, None)


_TERVEZES: dict = {}        # kulcs -> a parti tervezését most futtató szál (TERVEZES_FOLYIK)


def tervezes_folyik(keres: dict) -> threading.Thread | None:
    """A parti tervezése most fut-e egy másik szálon (TERVEZES_FOLYIK)."""
    try:
        kulcs = _kulcs(keres, helyzet(keres).felvevo)
    except Exception:                            # noqa: BLE001
        return None
    sz = _TERVEZES.get(kulcs)
    if sz is not None and sz.is_alive() and sz is not threading.current_thread():
        return sz
    return None


def _uj_terv_(keres: dict, h: Helyzet, kulcs: tuple, dd_zar, ok: str,
              elozo: Rekord | None = None) -> Rekord:
    regi_egysegek = [[p.sema.azon, p.szin] for p in elozo.terv.lepesek] if elozo is not None else None
    elso = _fajl_fej(kulcs, h) is None           # ELSO_TERV: a parti első terve
    hosszu = elso and ELSO_MAX_S > 0 and getattr(_SZAL, "hosszu_elso", False)
    hat = max(_hatarido_s(keres, elso), ELSO_MAX_S) if hosszu else _hatarido_s(keres, elso)
    t_kezd = time.time()
    # életjel (/urge): a parti első terve, vagy újratervezés (az ok a játékosnak is
    # mondható formában — lapot nem nevez meg)
    _eletjel("tervezes" if elso else "ujratervezes", keret_s=hat, elso=elso or None,
             ok=None if elso else ujratervezes_oka(ok))
    lent = elozo.cel_lent if (elozo is not None and not SZABALY_VISSZALEPES_MERES) else 0
    rek = tervez(h, _dd_fv(dd_zar), hat, elozo=regi_egysegek,
                 vilag_db=max(VILAG, ELSO_VILAG) if hosszu else None, lent=lent)
    if SZABALY_CELCSOKKENTES and SZABALY_VISSZALEPES_MERES:
        nyert = _jatek(h, h.lejatszott).felvevo_utesek()
        beli = getattr(h.allas_mb, "beliallas", "NONE")
        pontozas = _pontozas(h)
        ertek = (lambda r: _varhato_ertek(r, beli, pontozas)) if SZABALY_ERTEK_CEL \
            else (lambda r: _varhato_pont(r, beli))
        pont = ertek(rek)
        def gyenge(r):
            if not r.eredmenyek:
                return False
            if SZABALY_BIZONYTALAN:
                # csak ha a felvétel gyakorlatilag lehetetlen: mindent látva is legfeljebb
                # LEHETETLEN_KUSZOB arányban teljesíthető
                return r.dd_felso is not None and r.dd_felso <= LEHETETLEN_KUSZOB
            return r.eredmenyek[0].esely < VISSZALEPES_KUSZOB
        while gyenge(rek) and lent < CEL_LENT_MAX \
                and _cel(h.kontraktus, lent + 1) > nyert:
            marad = hat - (time.time() - t_kezd)
            # BIZONYTALAN_ALLAPOT: ha a felvétel lehetetlen, az első csökkentés kötelező (a
            # teljes célú terv úgysem teljesít) — erre a határidő mellett is jut idő
            kotelezo = SZABALY_BIZONYTALAN and lent == 0
            if marad < CEL_LENT_MIN_S and not kotelezo:
                break
            uj = tervez(h, _dd_fv(dd_zar), max(marad, 2 * CEL_LENT_MIN_S if kotelezo else 0),
                        elozo=regi_egysegek, lent=lent + 1)
            uj_pont = ertek(uj)
            # egyenlőségnél a csökkentett cél nyer, ha az eredeti célra egyik terv sem teljesít
            # (különben a terv helyett a régi lejátszó döntene)
            if uj_pont is None or (not kotelezo and pont is not None and (
                    uj_pont < pont or (uj_pont == pont and rek.eredmenyek[0].esely > 0))):
                break
            ok = f"{ok} — célcsökkentés: {lent + 1} bukással (várható érték: " \
                 f"{'?' if pont is None else round(pont, 2)} → {round(uj_pont, 2)})"
            rek, pont, lent = uj, uj_pont, lent + 1
        if not rek.eredmenyek and lent < CEL_LENT_MAX:
            # nincs jelölt sem: a régi lépcsőzés
            while not rek.eredmenyek and lent < CEL_LENT_MAX and _cel(h.kontraktus, lent + 1) > nyert:
                marad = hat - (time.time() - t_kezd)
                if marad < CEL_LENT_MIN_S:
                    break
                lent += 1
                rek = tervez(h, _dd_fv(dd_zar), marad, elozo=regi_egysegek, lent=lent)
                ok = f"{ok} — célcsökkentés: {lent} bukással"
    elif SZABALY_CELCSOKKENTES:
        # CELCSOKKENTES: ha egyik terv sem teljesít, eggyel kisebb cél (egy bukással több),
        # amíg van rá idő, és a cél több a már megszerzett ütéseinknél
        nyert = _jatek(h, h.lejatszott).felvevo_utesek()
        while (not rek.eredmenyek or rek.eredmenyek[0].esely <= 0) and lent < CEL_LENT_MAX \
                and _cel(h.kontraktus, lent + 1) > nyert:
            marad = hat - (time.time() - t_kezd)
            if marad < CEL_LENT_MIN_S:
                break
            lent += 1
            rek = tervez(h, _dd_fv(dd_zar), marad, elozo=regi_egysegek, lent=lent)
            ok = f"{ok} — célcsökkentés: {lent} bukással"
    if SZABALY_ERTEK_CEL and lent == 0 and rek.eredmenyek:
        # ERTEK_ALAPU_CEL: ha a felvétel elég biztos, a szűrre (eggyel nagyobb célra) is
        # tervezünk; az új cél akkor megy, ha ugyanazokon a világokon többet ér
        beli = getattr(h.allas_mb, "beliallas", "NONE")
        pontozas = _pontozas(h)
        kuszob = SZUR_KUSZOB_MP if pontozas == "MP" else SZUR_KUSZOB_IMP
        if rek.eredmenyek[0].esely >= kuszob:
            nyert = _jatek(h, h.lejatszott).felvevo_utesek()
            hatra = 13 - len(h.lejatszott) // 4
            # a nagyobb cél csak akkor, ha a hátralévő ütésekből még elérhető
            while lent > -SZUR_MAX and _cel(h.kontraktus, lent - 1) - nyert <= hatra:
                marad = hat - (time.time() - t_kezd)
                if marad < SZUR_MIN_S:
                    break
                uj = tervez(h, _dd_fv(dd_zar), marad, elozo=regi_egysegek, lent=lent - 1)
                ov = _ertek_osszevetes(rek, uj, beli, pontozas)
                if not _szur_jobb(ov):
                    break
                kul, kock, n = ov
                ok = f"{ok} — szűr: {_cel(h.kontraktus, lent - 1)} ütés a cél ({pontozas}: " \
                     f"{kul:+.1f} {n} világon{', kockázattal' if kock else ''})"
                rek, lent = uj, lent - 1
    rek.felbe = SZABALY_FELBE and len(h.lejatszott) % 4 != 0 and ok.startswith(("kimutatás", "eltérés"))
    # ZAR_ROVID (2026-12-11, a 108. tábla): a zár alatt csak a fájl írása — a nézet és a
    # régi terv beolvasása (a színkezelések újraszámolása) nem: a háttérben végző tervezés
    # különben percekig tartotta a zárat, és a lépéskérés válasza addig várt (244 s)
    nezet = _terv_nezet(h, rek)["html"]
    with _ZAR:
        regi = _fajl_fej(kulcs, h)
        if regi is not None:
            rek.revizio = int(regi.get("revizio") or 0) + 1
            rek.plan_id = regi.get("plan_id") or rek.plan_id
        ment(kulcs, rek, ok, nezet, uj=True)
    return rek


def ujratervezes_oka(ok: str | None) -> str | None:
    """Az újratervezés oka az életjel szövegébe: rövid, lapot nem nevez meg."""
    ok = (ok or "").lower()
    for eleje, szoveg in (("kimutatás", "egy védő kimutatott"),
                          ("eltérés", "a játék eltért a tervemtől"),
                          ("a terv egysége elakadt", "a tervem elakadt"),
                          ("gyenge terv", "jobb tervet keresek"),
                          ("dobóhely", "új dobóhelyet kaptam"),
                          ("a terv az előző ütés közben", "a védők lapjai után pontosítok")):
        if ok.startswith(eleje):
            return szoveg
    return None


def _felmeres_html(h: Helyzet, rek: Rekord) -> str:
    from ..motor.tervfelmeres import felmeres_jatekbol
    f = felmeres_jatekbol(_jatek(h, rek.lejatszott), _cel(rek.kontraktus, rek.cel_lent))
    sorok = "".join(
        f"<tr><td>{SZIN[s.szin]}</td><td>{s.mi[0]}–{s.mi[1]}</td><td>{s.kint}</td><td>{s.biztos}</td>"
        f"<td>{s.kiado_biztos}</td><td>{s.tempo}</td>"
        + (f"<td>{s.vesztok:.1f} ({s.vesztok_max})</td>" if f.adu else "") + "</tr>"
        for s in f.szinek)
    fej = ("<tr><th>Szín</th><th>Mi (felvevő–asztal)</th><th>Kint</th><th>Biztos ütés</th>"
           "<th>Biztos kiadás</th><th>Tempóvesztő</th>" + ("<th>Vesztő a fő kézből (legrosszabb)</th>" if f.adu else "") + "</tr>")
    return (f"<table>{fej}{sorok}</table>"
            + "".join(f"<p>{html.escape(x.replace(f.fo_kez or '~', KEZ_NEV.get(f.fo_kez, '')) if f.fo_kez else x)}</p>"
                      for x in f.sorok())
            + "<p class=\"halv\">A vesztők elosztásonként, a felső lapokkal lejátszva (impassz és lopás "
              "nélkül); a biztos kiadás: a kint lévő lapok a legnagyobb lapunk fölött; a tempóvesztő: "
              "a szín végigjátszásakor elveszített további körök — csak ha a védők hívják a színt.</p>")


def _forrasok(h: Helyzet, rek: Rekord):
    from ..motor.tervforras import Forras, forrasok
    from ..motor.tervkonyvelo import szinkezeles_peldanyok
    allas, kint = _allas(h, rek.lejatszott)
    v1, v2 = h.vedok
    ures = dict(zip((v1, v2), szabad_helyek(rek.lejatszott, v1, v2)))
    ki = forrasok(allas, technikak_betoltese(), ures, _szinhianyok(rek.lejatszott, h.vedok))
    b1, b2 = kovetkezo_ules(h.felvevo, 1), kovetkezo_ules(h.felvevo, 3)
    for p in szinkezeles_peldanyok(allas, technikak_betoltese(), rek.terv.igeny,
                                   (ures.get(b1, 13), ures.get(b2, 13))):
        ki.append(Forras(p, p.hozam, p.szerepek["esely"], p.szerepek["m"], False))
    ki.sort(key=lambda f: (-f.hozam * f.esely, f.kudarc, f.nev))
    return ki


def _forras_html(h: Helyzet, rek: Rekord) -> str:
    fk = _forrasok(h, rek)
    if not fk:
        return "<p>Nincs alkalmazható technika.</p>"
    sorok = "".join(
        f"<tr><td>{html.escape(f.nev)}</td><td>{f.hozam}</td>"
        f"<td>{'biztos' if f.biztos else f'{100 * f.esely:.0f}%'}</td><td>{f.kudarc}</td>"
        f"<td class=\"halv\">{html.escape(f.p.sema.nev)}</td></tr>" for f in fk)
    return ("<table><tr><th>Forrás</th><th>Hozam</th><th>Esély</th><th>Kudarc költsége</th>"
            f"<th>Technika</th></tr>{sorok}</table>"
            "<p class=\"halv\">Az esély a kint lévő lapok elosztásain, a szabad helyek szerint "
            "súlyozva (keresés nélkül). „Biztos”: nincs rejtett feltétele; a kockázata a "
            "végrehajtásé (ellopás, időzítés).</p>")


def _felmeres_adat(h: Helyzet, rek: Rekord) -> dict:
    from ..motor.tervfelmeres import felmeres_jatekbol
    f = felmeres_jatekbol(_jatek(h, rek.lejatszott), _cel(rek.kontraktus, rek.cel_lent))
    return {"needed": f.cel, "remaining": f.hatra, "sure_tricks": f.biztos, "missing": f.hiany,
            "allowed_losers": f.megengedett, "sure_losers": f.kiado, "balance": f.egyenleg,
            "certain_losers": f.kiado_biztos, "tempo_losers": f.tempo, "certain_balance": f.egyenleg_biztos,
            "expected_losers": round(f.vesztok, 2) if f.adu else None,
            "suits": {s.szin: {"sure_tricks": s.biztos, "sure_losers": s.kiado,
                               "certain_losers": s.kiado_biztos, "tempo_losers": s.tempo,
                               "condition": s.feltetel or None,
                               "expected_losers": round(s.vesztok, 2)} for s in f.szinek}}


def _terv_nezet(h: Helyzet, rek: Rekord) -> dict:
    return _html("kibic — játékterv", [
        ("A helyzet", _helyzet_html(h, rek)),
        ("A helyzetfelmérés", _felmeres_html(h, rek)),
        ("A források (a hiányzó ütések és a vesztők)", _forras_html(h, rek)),
        ("A jelölt tervek", _terv_html(rek)),
        ("A választott terv egységei", _egysegek_html(rek.terv)),
        ("Korlátok", "<ul>" + "".join(f"<li>{html.escape(x)}</li>" for x in KORLATOK) + "</ul>")])


def plan_valasz(keres: dict, dd_zar=None) -> dict:
    _meres_kezd()
    try:
        h = helyzet(keres)
    except MuhelyHiba as e:
        return _alap_valasz(keres, "plan", e.status, str(e))
    kulcs = _kulcs(keres, h.felvevo)
    for tar in (_BEGYUJTES_UT, _BEGYUJTOTT, _ATADVA):   # új (vagy újrajátszott) parti
        tar.pop(kulcs, None)
    if SZABALY_KENYSZER_LAP and kenyszer_lap(h) is not None:
        # KENYSZER_LAP: az első terv az első valódi döntésnél készül
        return _alap_valasz(keres, "plan", "no_plan",
                            "A mostani lap kényszer (nincs választásunk): a terv az első valódi "
                            "döntésnél készül; lapot a lépéskérés ad.")
    rek = None
    fut = tervezes_folyik(keres)
    if fut is not None:
        # TERVEZES_FOLYIK: a parti tervezése már fut (a lépéskérésből) — megvárjuk a
        # határidő LEPES_OR_ARANY részéig; ha ugyanerre az állásra készült, azt adjuk vissza.
        # Mellette nem tervezünk újat (a kettő együtt kifutna a határidőből).
        t0 = getattr(_SZAL, "lepes_t0", None) or time.time()
        hatarido = int(keres.get("deadline_ms") or 60000) / 1000
        fut.join(timeout=max(0.5, hatarido * LEPES_OR_ARANY - (time.time() - t0)))
        regi = betolt(kulcs, h)
        if regi is not None and regi.lejatszott == list(h.lejatszott) and regi.eredmenyek:
            rek = regi
        else:
            return _alap_valasz(keres, "plan", "no_plan",
                                "A parti tervezése még fut (a lépéskérésből); a terv a következő "
                                "tervkérésre kész lesz, lapot a lépéskérés ad.")
    if rek is None:
        rek = _uj_terv(keres, h, kulcs, dd_zar, "tervkérés (/plan)")
    legjobb = rek.eredmenyek[0]
    v = _alap_valasz(keres, "plan", "planned" if legjobb.esely > 0 else "no_plan",
                     _szep(f"Terv: {_terv_nev(rek)} — {100 * legjobb.esely:.0f}% ({rek.vilag} világ"
                           + (f"; a mindent látó felvevő {100 * rek.dd_felso:.0f}%" if rek.dd_felso is not None else "")
                           + "). "
                           + ("A terv messze elmarad ettől: a lépéskérésre a kibic általános lejátszója ad lapot."
                              if _hibrid(rek) else "Lapot a lépéskérés ad.")) if legjobb.esely > 0 else
                     "Egyik terv sem teljesít egyik sorsolt világban sem; a lépéskérésre a kibic "
                     "általános lejátszója ad lapot.")
    v.update(plan_id=rek.plan_id, plan_revision=rek.revizio, analysis_result="new_plan",
             plan=_terv_adat(rek), assessment=dict(
                 _jeloltek_adat(rek), situation=_felmeres_adat(h, rek),
                 sources=[{"name": _szep(f.nev), "yield": f.hozam, "probability": round(f.esely, 3),
                           "failure_cost": f.kudarc, "sure": f.biztos} for f in _forrasok(h, rek)]),
             presentation=_terv_nezet(h, rek))
    v["meta"]["elapsed_ms"] = int(rek.ido_s * 1000)
    return v


def _terv_adat(rek: Rekord) -> dict:
    return {"name": _szep(_terv_nev(rek)), "units": ([rek.utes_dontes_nev] if rek.utes_dontes_nev else []) + [p.nev for p in rek.terv.lepesek],
            "probability": round(rek.eredmenyek[0].esely, 3) if rek.eredmenyek else None,
            "dd_upper_bound": None if rek.dd_felso is None else round(rek.dd_felso, 3),
            "hybrid_fallback": _hibrid(rek), "worlds": rek.vilag,
            "target_tricks": _cel(rek.kontraktus, rek.cel_lent), "undertricks_accepted": max(0, rek.cel_lent),
            "overtricks_sought": max(0, -rek.cel_lent)}


def _jeloltek_adat(rek: Rekord) -> dict:
    return {"candidates": [{"name": _szep(r.terv.nev), "probability": round(r.esely, 3),
                            "mean_tricks": round(r.utesek / r.n, 2) if r.n else None}
                           for r in rek.eredmenyek]}


def _terv_elfogyott(rek: Rekord, v, j, h: "Helyzet | None" = None) -> bool:
    """TERV_ELFOGYOTT: nincs egységnek hátralévő köre, és a kellő ütésszám több, mint a
    biztos nyerőink (színenként a kint lévők fölötti lapjaink, legfeljebb a hosszabb kéz
    hossza), vagy a hátralévők (majdnem) mind kellenek."""
    if any(e.allapot in ("var", "siker") and e.kor() is not None for e in v.egysegek):
        return False
    kell = _cel(rek.kontraktus, rek.cel_lent) - j.felvevo_utesek()
    biztos = 0
    for sz in "SHDC":
        kint = j.kint(sz)
        km = max((l.rang for l in kint), default=0)
        felso = [l for u in (j.felvevo, j.asztal) for l in j.szin(u, sz) if l.rang > km]
        biztos += min(len(felso), max(len(j.szin(u, sz)) for u in (j.felvevo, j.asztal)))
    # a hátralévők (majdnem) mind kellenek: a végállás sémáinak helye (a biztos nyerők
    # számolása a blokkolt színt — ♣D / ♣K52 — nem látja)
    if kell > biztos:
        return True
    hatra = 13 - len(j.lapok) // 4
    if kell < hatra - 1 or h is None:
        return False
    # csak ha van alkalmazható végállás-séma (beszorítás) — különben a begyűjtés elég
    from ..motor.tervsema import _beszoritas, _vetkozteto
    allas, _ = _allas(h, h.lejatszott, rek.cel_lent)
    return any(f(allas, sz) for sz in "SHDC" for f in (_beszoritas, _vetkozteto))


# LEPES_OR (2026-12-09, a 101. tábla): a lépéskérés mindig válaszol a határidőn belül. A
# terv lépése külön szálon fut; ha a határidő LEPES_OR_ARANY részéig nem végez, a kibic
# általános lejátszója (a /play döntése, a maradék idővel) ad lapot, a tervezés a háttérben
# befejeződik, és a következő lépés már az új tervvel megy. A tervező egyes részei (a
# jelöltek színkezelése) nem szakíthatók meg — ez az őr akkor is tartja a határidőt, ha a
# sémák száma nő.
SZABALY_LEPES_OR = os.getenv("KIBIC_K_LEPES_OR", "1") != "0"
LEPES_OR_ARANY = float(os.getenv("KIBIC_LEPES_OR_ARANY", "0.80"))


def _szal_allapot() -> list:
    """A kérés szálának helyi állapotai (a megállító, az életjel feladata, a terhelésmérő),
    hogy a terv lépését futtató szál is lássa őket."""
    from ..motor import tervparhuzam as tp
    from . import surgetes, terheles
    return [(ns, dict(ns.__dict__)) for ns in (_SZAL, tp._SZAL, surgetes._SZAL, terheles._HELYI)]


def fa_ag(rek: Rekord, h: Helyzet, kulcs: tuple | None = None, dd_zar=None) -> Rekord:
    """TERV_FA (a szerkesztő, 2026-12-16): a fa ágai közül az, amelyiken most járunk. Élő az
    ág, amelynek a javaslata minden eddigi lapunkkal egyezett. Ha az élő ágak javaslata
    eltér, a mostani megfigyelés csoportjának döntése választ (tervfa.Fa.valaszt).
    Átugrás: a megfigyelési csomópontban (mi hívunk, és az előző ütést a védők vitték) a
    már elhagyott ágak is kipróbálhatók a mostani állásból; ha valamelyik érezhetően
    jobb (FA_UGRAS_KUSZOB), arra ugrunk — onnan a terv az az ág (a fa nélkül)."""
    import dataclasses
    from ..motor.tervfa import megfigyeles
    fa = rek.fa
    aktiv, vs = [], {}
    for i, t in enumerate(fa.tervek):
        try:
            v, j, elt = vegrehajto(dataclasses.replace(rek, terv=t, fa=None), h)
        except Exception:                        # noqa: BLE001 — a hibás ág nem él
            continue
        vs[i] = (v, j, elt)
        if not elt:
            aktiv.append(i)
    if not aktiv:
        return dataclasses.replace(rek, fa=None)
    eleje = (len(rek.lejatszott) // 4) * 4
    kulcs_m = megfigyeles(list(h.lejatszott[eleje:]), 0, h.adu)
    j = vs[aktiv[0]][1]
    u = j.soron()
    # a közös szakaszon a tárolt (választott) vonal marad a terv, ha él
    fo = next((i for i in aktiv if fa.tervek[i].nev == rek.terv.nev and fa.tervek[i].fazis == rek.terv.fazis
               and _egysegek_lista(fa.tervek[i]) == _egysegek_lista(rek.terv)), aktiv[0])
    valasztott, ok = fo, None
    if len(aktiv) > 1 and j.mi(u):
        jav = {}
        for i in aktiv:
            try:
                jav[i] = vs[i][0].lap(u)
            except Exception:                    # noqa: BLE001
                jav[i] = None
        if len({str(x) for x in jav.values()}) > 1:
            valasztott = fa.valaszt(aktiv, kulcs_m)
            ok = f"a fa elágazása: {fa.tervek[valasztott].nev} (a megfigyelés szerint)"
    elif len(aktiv) == 1:
        valasztott = aktiv[0]
    uj = dataclasses.replace(rek, terv=fa.tervek[valasztott])
    # átugrás egy elhagyott ágra
    elhagyott = [i for i in vs if i not in aktiv]
    utes = j.aktualis() if hasattr(j, "aktualis") else []
    if elhagyott and j.mi(u) and not utes and len(j.lapok) >= 4 and len(h.lejatszott) > len(rek.lejatszott):
        elozo = j.lapok[-4:]
        if not j.mi(j.nyertes(elozo)[0]):
            try:
                most, n = terv_esely_most(dataclasses.replace(uj, fa=None), h, dd_zar, vilag_db=FA_UGRAS_VILAG)
                legjobb = None
                for i in elhagyott:
                    if any(e.allapot == "kudarc" for e in vs[i][0].egysegek):
                        continue
                    e_, n_ = terv_esely_most(dataclasses.replace(rek, terv=fa.tervek[i], fa=None), h, dd_zar,
                                             vilag_db=FA_UGRAS_VILAG)
                    if legjobb is None or e_ > legjobb[0]:
                        legjobb = (e_, i)
                if legjobb is not None and legjobb[0] >= most + FA_UGRAS_KUSZOB:
                    i = legjobb[1]
                    uj = dataclasses.replace(rek, terv=fa.tervek[i], fa=None, revizio=rek.revizio + 1,
                                             eredmenyek=[Eredmeny(fa.tervek[i])] + list(rek.eredmenyek))
                    ok = (f"a fa átugrása: {fa.tervek[i].nev} ({legjobb[0]:.0%} a {most:.0%} helyett, "
                          f"{n} világ)")
                    if kulcs is not None:
                        ment(kulcs, uj, ok)
            except Exception:                    # noqa: BLE001 — az átugrás nem akaszthat meg
                pass
    if ok:
        uj.naplo = list(rek.naplo) + [ok]
    return uj


def step_valasz(keres: dict, dd_zar=None, tartalek_fv=None) -> dict:
    """A lépéskérés (a modul leírásának 1–5. pontja). `tartalek_fv(keres)`: a kibic
    általános lejátszója (a /play döntése), ha a tervnek nincs lapja."""
    _meres_kezd()
    v = _step_valasz_or(keres, dd_zar, tartalek_fv)
    # a napló külön szálon: a válasz nem várhat a zárra (a háttérben végző tervezés írhat)
    b = {"ido": time.strftime("%H:%M:%S"), **_idok()}
    threading.Thread(target=_lepes_naplo_csendes, args=(keres, v, b), daemon=True,
                     name="kibic-lepes-naplo").start()
    return v


def _lepes_naplo_csendes(keres: dict, v: dict, b: dict) -> None:
    try:
        _lepes_naplo(keres, v, b)
    except Exception:                            # noqa: BLE001 — a napló nem akaszthat meg
        pass


LEPES_NAPLO_MAX = int(os.getenv("KIBIC_LEPES_NAPLO_MAX", "120"))


def _lepes_naplo(keres: dict, v: dict, ido: dict | None = None) -> None:
    """IDOMERES: a lépés a tervfájl `lepesek` naplójába (ha már van tervfájl)."""
    h = helyzet(keres)
    kulcs = _kulcs(keres, h.felvevo)
    ut = TAR / (_fajlnev(kulcs) + ".json")
    with _ZAR:
        try:
            adat = json.loads(ut.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        meta = v.get("meta") or {}
        b = {"ido": time.strftime("%H:%M:%S"), "lap": len(h.lejatszott) + 1,
             "utes": len(h.lejatszott) // 4 + 1, "soron": _jatek(h, h.lejatszott).soron(),
             "lapja": (v.get("action") or {}).get("card"), "forras": meta.get("source"),
             "osszegzes": _szep(str(v.get("summary") or v.get("status") or ""))[:160],
             **(ido if ido is not None else _idok())}
        if v.get("replan_reason"):
            b["ujraterv"] = _szep(str(v["replan_reason"]))[:160]
        adat["lepesek"] = (adat.get("lepesek") or [])[-(LEPES_NAPLO_MAX - 1):] + [b]
        tmp = ut.with_suffix(".lepes.tmp")
        tmp.write_text(json.dumps(adat, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(ut)


def _step_valasz_or(keres: dict, dd_zar=None, tartalek_fv=None) -> dict:
    if not SZABALY_LEPES_OR or tartalek_fv is None:
        return _step_idokerettel(keres, dd_zar, tartalek_fv)
    t0 = time.time()
    hatarido = int(keres.get("deadline_ms") or 60000) / 1000
    allapot = _szal_allapot()
    eredmeny: dict = {}
    # EGY_TERV_PARTINKENT (2026-12-10, a 104. tábla): ha a parti előző lépése a háttérben még
    # tervez (az őr átadta a döntést), nem indul mellette egy második tervezés — a kettő
    # egymást lassította (a ♦K-nál 262 s és 171 s egyszerre). Megvárjuk a keret erejéig;
    # ha addig sem végez, a tartalék dönt, újabb tervezés nélkül.
    try:
        kulcs = _kulcs(keres, helyzet(keres).felvevo)
    except Exception:                            # noqa: BLE001
        kulcs = None
    elozo = _HATTER.get(kulcs) if kulcs is not None else None
    if elozo is None or not elozo.is_alive():
        elozo = tervezes_folyik(keres)          # TERVEZES_FOLYIK: más úton indult tervezés
    if elozo is not None and elozo.is_alive():
        elozo.join(timeout=max(0.0, hatarido * LEPES_OR_ARANY - (time.time() - t0)))
        if elozo.is_alive():
            return _tartalek_vagy_vesz(keres, tartalek_fv, allapot, t0, hatarido,
                                       "a parti előző lépésének tervezése még fut (a háttérben)")

    def fut():
        for ns, d in allapot:
            ns.__dict__.update(d)
        try:
            eredmeny["v"] = _step_idokerettel(keres, dd_zar, tartalek_fv)
        except BaseException as e:               # noqa: BLE001 — a hívó szálon dobjuk tovább
            eredmeny["e"] = e

    szal = threading.Thread(target=fut, name="kibic-terv-lepes", daemon=True)
    szal.start()
    if kulcs is not None:
        _HATTER[kulcs] = szal
        for k_ in [k_ for k_, t_ in _HATTER.items() if not t_.is_alive()]:
            _HATTER.pop(k_, None)
    szal.join(timeout=max(1.0, hatarido * LEPES_OR_ARANY - (time.time() - t0)))
    if not szal.is_alive():
        if "e" in eredmeny:
            raise eredmeny["e"]
        return eredmeny["v"]
    return _tartalek_vagy_vesz(keres, tartalek_fv, allapot, t0, hatarido,
                               f"a terv lépése {hatarido * LEPES_OR_ARANY:.0f} s alatt nem végzett "
                               "(a háttérben folytatja)")


_HATTER: dict = {}          # kulcs -> a parti utolsó tervező szála (EGY_TERV_PARTINKENT)


def _tartalek_vagy_vesz(keres, tartalek_fv, allapot, t0, hatarido, miert) -> dict:
    # a terv nem végzett időben: a /play döntése a maradék idővel — ez is külön szálon: a
    # háttérben folyó tervezés (DDS-zár, processzor) lassíthatja; ha a határidő
    # VESZ_ARANY részéig sem végez, a vészlap megy (2026-12-10, a 101. tábla ♦K-ja)
    maradek_ms = max(2000, int((hatarido - (time.time() - t0)) * 1000 * 0.6))
    k2 = dict(keres, deadline_ms=maradek_ms)
    tart: dict = {}

    def tart_fut():
        for ns, d in allapot:
            ns.__dict__.update(d)
        try:
            tart["v"] = _tartalek(k2, tartalek_fv, miert)
        except BaseException as e:               # noqa: BLE001
            tart["e"] = e

    t2 = threading.Thread(target=tart_fut, name="kibic-terv-tartalek", daemon=True)
    t2.start()
    t2.join(timeout=max(0.5, hatarido * VESZ_ARANY - (time.time() - t0)))
    ki = tart.get("v")
    if ki is None or not (ki.get("action") or {}).get("card"):
        ki = _veszlap(keres, miert + "; a tartalék lejátszó sem végzett időben")
    ki["request_id"] = keres.get("request_id")
    return ki


VESZ_ARANY = float(os.getenv("KIBIC_VESZ_ARANY", "0.95"))


def _veszlap(keres: dict, miert: str) -> dict:
    """Vészlap, ha sem a terv, sem a tartalék lejátszó nem végzett: színre a legkisebb,
    különben a legkisebb nem adu (a leghosszabb színből)."""
    lapok = [Lap.parse(c) for c in (keres.get("legal_actions") or {}).get("cards") or []]
    st = keres.get("state") or {}
    adu = ((st.get("contract") or {}).get("strain") or "N")[0]
    akt = st.get("current_trick") or []
    hivott = Lap.parse(akt[0]["card"]).szin if akt else None
    szin = [l for l in lapok if l.szin == hivott]
    adu_lapok = [l for l in lapok if l.szin == adu]
    nyero = None
    if akt and not szin and adu_lapok:
        # színhiány, és a védők viszik az ütést: a legkisebb adu, amely üt (a 104. táblán a
        # vészlap a ♦K-ra dobott — „kiengedte”)
        ff = {"N": "S", "S": "N", "E": "W", "W": "E"}
        en = st.get("current_seat")
        tett = [(x["seat"], Lap.parse(x["card"])) for x in akt]
        def ut(l, m):
            return l.rang > m.rang if l.szin == m.szin else l.szin == adu
        gy = tett[0]
        for x in tett[1:]:
            if ut(x[1], gy[1]):
                gy = x
        if gy[0] != ff.get(en):
            nyero = min((l for l in adu_lapok if ut(l, gy[1])), key=lambda l: l.rang, default=None)
    if szin:
        lap = min(szin, key=lambda l: l.rang)
    elif nyero is not None:
        lap = nyero
    else:
        hossz = {sz: sum(1 for l in lapok if l.szin == sz) for sz in "SHDC"}
        lap = min(lapok, key=lambda l: (l.szin == adu, -hossz[l.szin], l.rang))
    jeloles = next(c for c in keres["legal_actions"]["cards"] if Lap.parse(c) == lap)
    ki = _alap_valasz(keres, "step", "action_available", f"{_lap(lap)} — vészlap: {miert}")
    ki["action"] = {"type": "play", "card": jeloles}
    ki["meta"].update(source="fallback", fallback_reason=miert)
    return ki


def _step_idokerettel(keres: dict, dd_zar=None, tartalek_fv=None) -> dict:
    t0 = time.time()
    elozo_vege = getattr(_SZAL, "lepes_vege", None)
    if SZABALY_LEPES_IDOKERET:
        _SZAL.lepes_vege = t0 + int(keres.get("deadline_ms") or 60000) / 1000 * LEPES_ARANY
    try:
        return _step_valasz(keres, dd_zar, tartalek_fv, t0)
    finally:
        _SZAL.lepes_vege = elozo_vege


def _step_valasz(keres: dict, dd_zar, tartalek_fv, t0: float) -> dict:
    try:
        h = helyzet(keres)
    except MuhelyHiba as e:
        if e.status in ("unsupported_position", "no_plan") and tartalek_fv is not None:
            # ellenvonalon (vagy az indulásnál) nincs terv: a /play döntése megy, nem hiba
            return _tartalek(keres, tartalek_fv, str(e).rstrip("."))
        return _alap_valasz(keres, "step", e.status, str(e))
    kulcs = _kulcs(keres, h.felvevo)
    rek = betolt(kulcs, h)
    if rek is not None and getattr(rek, "fa", None) is not None \
            and h.lejatszott[:len(rek.lejatszott)] == rek.lejatszott:
        rek = fa_ag(rek, h, kulcs, dd_zar)
    bk = _begyujtes_valasz(keres, h, kulcs, rek, t0, dd_zar)
    if bk is not None:
        return bk
    # (a tárolt terv egy korábbi lejátszásé is lehet — az újrajátszott partinál a lapok nem
    # folytatják: az is „nincs terv”)
    if SZABALY_KENYSZER_LAP and (rek is None or h.lejatszott[:len(rek.lejatszott)] != rek.lejatszott):
        kl = kenyszer_lap(h)
        if kl is not None:
            lap, leiras = kl
            ki = _alap_valasz(keres, "step", "action_available",
                              f"{_lap(lap)} — {leiras} (a terv az első valódi döntésnél készül)")
            ki["action"] = {"type": "play", "card": h.allas_mb.legalis[lap]}
            ki.setdefault("meta", {})["elapsed_ms"] = int((time.time() - t0) * 1000)
            return ki
    ok = None
    jegyzet = None
    if rek is None:
        ok = "nincs terv ehhez a partihoz"
    elif h.lejatszott[:len(rek.lejatszott)] != rek.lejatszott:
        ok = "a lejátszás nem a terv folytatása"
    else:
        v, j, elteresek = vegrehajto(rek, h, _BEGYUJTOTT.get(kulcs, frozenset()))
        km = kimutatasok(rek, h, v)
        tartalekban = _hibrid(rek) or not rek.eredmenyek or rek.eredmenyek[0].esely <= 0
        if km and not elteresek and not tartalekban and SZABALY_MEGTARTAS:
            # TERV_MEGTARTAS: a kimutatás nem ok újratervezésre, csak ha a terv esélye
            # érezhetően csökkent (a terv „borult")
            elotte = rek.esely_most if rek.esely_most is not None else rek.eredmenyek[0].esely
            _eletjel("terv_ellenorzes")
            most, n = terv_esely_most(rek, h, dd_zar)
            szoveg = _kimutatas_szoveg(km)
            if terv_borult(elotte, most, n):
                ok = f"kimutatás: {szoveg} — a terv esélye {elotte:.0%} → {most:.0%}"
            else:
                rek.esely_most = most
                rek.ellenorzott = list(rek.ellenorzott) + list(km)
                with _ZAR:
                    ment(kulcs, rek, f"kimutatás: {szoveg} — a terv marad ({elotte:.0%} → {most:.0%})")
                jegyzet = f"kimutatás ({szoveg}): a terv marad, esélye {most:.0%}"
        elif km:
            ok = "kimutatás: " + _kimutatas_szoveg(km)
        elif elteresek and not tartalekban:
            # ha a tartalék játszik, a terv lapjától való eltérés várható: nem ok újratervezésre
            ok = "eltérés a tervtől: " + elteresek[-1]
        elif rek.felbe and not tartalekban and len(h.lejatszott) >= (len(rek.lejatszott) // 4 + 1) * 4:
            ok = "a terv az előző ütés közben készült (a hátralévő védőlapok előtt)"
        elif SZABALY_DOBOHELY and (dh := _uj_dobohely(rek, h)):
            # DOBOHELY_VARAS (a szerkesztő, 2026-12-05): a dobóhely csak a védő hívásánál
            # születik meg (az utolsó M feletti lapra, vagy M alatti hívásra a negyedik
            # kézzel) — ha a terv még nem számol vele, most újratervezünk
            ok = f"dobóhely: a {dh} hívására vesztőre vesztő"
        elif SZABALY_ELFOGYOTT and not tartalekban and len(h.lejatszott) % 4 == 0 \
                and len(h.lejatszott) // 4 > len(rek.lejatszott) // 4 and _terv_elfogyott(rek, v, j, h):
            ok = "a terv elfogyott: több ütés kell, mint ahány biztos nyerőnk van"
        elif SZABALY_GYENGE and not tartalekban and len(h.lejatszott) // 4 > len(rek.lejatszott) // 4 \
                and (not SZABALY_GYENGE_ELAGAZAS or _vedo_vitte(h, rek)):
            # GYENGE_TERV (a szerkesztő, 2026-12-03): ha a terv gyenge (kevés a biztos
            # ütés, kevés a jó esélyű forrás), minden új ütés elején újratervezünk —
            # ütésenként legfeljebb egyszer (az új terv már ebben az ütésben készül)
            es = rek.esely_most if rek.esely_most is not None else rek.eredmenyek[0].esely
            dd = rek.dd_felso
            if (not SZABALY_BIZONYTALAN and es < GYENGE_ESELY) or (dd is not None and dd - es >= GYENGE_RES):
                ok = (f"nagy rés: a terv esélye {es:.0%}" if SZABALY_BIZONYTALAN else f"gyenge terv: esélye {es:.0%}") \
                    + (f", a mindent látó felvevőé {dd:.0%}" if dd is not None else "")
                if SZABALY_NAGY_RES_ELLENORZES and es > 0:
                    # NAGY_RES_ELLENORZES (2026-12-09, a 101. tábla): a rés a terv készültekor is
                    # ismert volt — előbb a mostani terv esélye a látott lapokkal (időkerettel);
                    # teljes újratervezés csak, ha a terv érezhetően romlott
                    _eletjel("terv_ellenorzes")
                    most, n = terv_esely_most(rek, h, dd_zar, hatar=time.time() + _hatarido_s(keres) * NAGY_RES_ARANY,
                                              min_vilag=NAGY_RES_MIN_VILAG)
                    if not terv_borult(es, most, n):
                        rek.esely_most = es if n < NAGY_RES_MIN_VILAG * 2 else most
                        with _ZAR:
                            ment(kulcs, rek, f"{ok} — a terv ellenőrizve ({n} világ: {most:.0%}), marad")
                        jegyzet = f"a terv ellenőrizve ({n} világ, esélye {most:.0%}): marad"
                        ok = None
    if ok is not None:
        folytat = rek is not None and h.lejatszott[:len(rek.lejatszott)] == rek.lejatszott
        rek = _uj_terv(keres, h, kulcs, dd_zar, ok, rek if folytat else None)
        v, j, _ = vegrehajto(rek, h)
    u = j.soron()
    if not j.mi(u):
        return _alap_valasz(keres, "step", "stale_state", "Most nem a felvevő oldala következik.")
    kiutes_futott = False
    if ok is None and _utes_dontes_kell(rek, h, v) and _van_ido_opcionalisra(keres):
        # HIVASRA_TETT_LAP: a terv a folyó ütésben készült (pl. az asztal lapjánál); a
        # felvevő lapja is a terv döntése — most, hogy a védő lapja is látszik
        _eletjel("terv_lap")
        uj = _lepes_utes_dontes(keres, h, rek, dd_zar)
        rek.utes_dontes = list(rek.utes_dontes or []) + (
            _egyutt(h, uj[0] if uj else None) or [[len(h.lejatszott), u, None, None]])
        if uj and uj[1]:
            rek.utes_dontes_nev = uj[1]
        if uj and uj[2]:
            rek.utes_megtart = sorted(set(rek.utes_megtart or []) | set(uj[2]))
        with _ZAR:
            ment(kulcs, rek, "a védő hívására tett lap: " + ("a terv döntése" if uj else "nincs jobb a szokásosnál"))
        v.kenyszer = _kenyszer(rek)
        v.megtart = {Lap.parse(x) for x in rek.utes_megtart or []}
    if _elokeszites_kell(rek, h) and _van_ido_opcionalisra(keres):
        # ELOKESZITHETO_TERVEK (a szerkesztő, 2026-12-07): nagy résnél a lapcsoportok
        # maradék helyzetére tervezünk; a legjobb csoport lapja és terve megy
        _eletjel("elokeszites")
        try:
            mostani = vegrehajto(rek, h)[0].lap(u)
        except Exception:                        # noqa: BLE001
            mostani = None
        ek = _elokeszitheto(keres, h, rek, dd_zar, mostani)
        if ek is not None:
            c, terv, db, unio, alap_db, n = ek
            leiras = (f"előkészíthető tervek: {c} → {terv.nev}: {db}/{n} (unió {unio}/{n}), "
                      f"a mostani terv {alap_db}/{n}")
            if db - alap_db >= UTES_MIN_VILAG:
                rek.terv = terv
                rek.lejatszott = list(h.lejatszott)          # a terv innen indul
                rek.utes_dontes = [[len(h.lejatszott), u, str(c), leiras]]
                with _ZAR:
                    ment(kulcs, rek, leiras + " — ez megy")
                v, j, _ = vegrehajto(rek, h)
            else:
                rek.utes_dontes = list(rek.utes_dontes or []) + [[len(h.lejatszott), u, None, leiras]]
                with _ZAR:
                    ment(kulcs, rek, leiras + " — marad a mostani terv")
    if _kiutes_dontes_kell(rek, h, v) and ok is None and len(rek.lejatszott) < len(h.lejatszott) \
            and (any(e.allapot in ("siker", "kesz", "kudarc") for e in v.egysegek) or _vedo_vitte(h, rek)):
        # KIUTES_DONTES (a szerkesztő, 2026-12-07): a döntési pontban új terv — ha a terv egy
        # része (pl. a halasztott kiaduzás alatti dobások) teljesült, vagy a védők vittek egy
        # ütést; a kiaduzás/halasztás döntése már az új tervvel megy
        ok = "döntési pont: kiaduzás vagy halasztás (a terv egy része lezárult, vagy a védők ütöttek)"
        rek = _uj_terv(keres, h, kulcs, dd_zar, ok, rek)
        v, j, _ = vegrehajto(rek, h)
    if _kiutes_dontes_kell(rek, h, v) and _van_ido_opcionalisra(keres):
        # KIUTES_DONTES (a szerkesztő, 2026-12-07): kiaduzás most vagy később — a szimuláció dönt
        _eletjel("kiutes_dontes")
        kiutes_futott = True
        kd = _lepes_kiutes_dontes(keres, h, rek, dd_zar, v)
        if kd is not None:
            d, mod, (most, kesobb), n = kd
            rek.utes_dontes = list(rek.utes_dontes or []) + (d or [[len(h.lejatszott), u, None, None]])
            with _ZAR:
                ment(kulcs, rek, f"kiaduzás most vagy később: {most}/{n} – {kesobb}/{n}"
                     + (f" → {'most' if mod == 'KIUTES' else 'később'}" if mod else " (nincs érdemi különbség)"))
            v, j, _ = vegrehajto(rek, h)
    elotte = len(v.naplo)
    lap = v.lap(u)
    if ok is None and lap is not None and SZABALY_VEDOHIVAS_AGAK and _van_ido_opcionalisra(keres):
        # VEDOHIVAS_AGAK: a kiadás előtti dobás a védő visszahívásai szerint
        ag = None
        try:
            _eletjel("vedohivas_agak")
            ag = vedohivas_agak(h, u, _dd_fv(dd_zar), time.time() + _hatarido_s(keres) / 2)
        except Exception:                        # noqa: BLE001 — a szokásos dobás marad
            ag = None
        if ag is not None:
            uj = agak_valaszt(ag, lap, v._dobas_koltseg(u))
            szoveg = _agak_szoveg(ag, uj)
            if uj != lap and uj in h.allas_mb.legalis:
                # (a végrehajtó szokásos dobása helyett: az indoklás az ágak táblázata)
                v.naplo[elotte:] = [f"{_lap(uj)} — {szoveg} (a szokásos dobás {_lap(lap)} lett volna)"]
                lap = uj
            else:
                v.naplo.append(szoveg)
            with _ZAR:
                ment(kulcs, rek, szoveg)
    if ok is None and lap is not None and SZABALY_NYERO_OSSZEVETES and len(h.lejatszott) % 4 \
            and _van_ido_opcionalisra(keres) \
            and any("a színkezelés szerint (a védő hívására)" in x for x in v.naplo[elotte:]):
        uj = _nyero_osszevetes(keres, h, rek, dd_zar, v, u, lap)
        if uj is not None:
            lap, szoveg = uj
            v.naplo[elotte:] = [szoveg]
            rek.utes_dontes = list(rek.utes_dontes or []) + [[len(h.lejatszott), u, str(lap), szoveg]]
            with _ZAR:
                ment(kulcs, rek, szoveg)
    if ok is None and any("nem játszható" in x for x in v.naplo[elotte:]):
        ok = "a terv egysége elakadt: " + _szep(next(x for x in v.naplo[elotte:] if "nem játszható" in x))
        rek = _uj_terv(keres, h, kulcs, dd_zar, ok)
        v, j, _ = vegrehajto(rek, h)
        elotte = len(v.naplo)
        lap = v.lap(u)
    if ok is None and lap is not None and not (kiutes_futott and lap.szin == h.adu) \
            and _van_ido_opcionalisra(keres) \
            and not _szandekos_kiadas(v) and rek.fa is None and _kiadas_elotti_kell(rek, h, j, u, lap):
        # (a kiaduzás döntése ebben az ütésben már lefutott: a kiütést a szimuláció mérte —
        # LEPES_IDOKERET, a 101. tábla)
        # KIADAS_ELOTTI_FELULVIZSGALAT (a szerkesztő, 2026-12-07, a 72. tábla): a terv lapja
        # biztosan kiadja az ütést — előtte (ütésenként egyszer) felülvizsgáljuk a tervet;
        # a régi marad, ha az új nem érezhetően jobb (TERV_MEGTARTAS tűrése)
        _eletjel("felulvizsgalat")
        ok = f"felülvizsgálat: a terv lapja ({_lap(lap)}) kiadja az ütést"
        rek = _uj_terv(keres, h, kulcs, dd_zar, ok, rek)
        rek.utes_dontes = list(rek.utes_dontes or []) + [[len(h.lejatszott), u, None, "felülvizsgálat"]]
        with _ZAR:
            ment(kulcs, rek, ok)
        v, j, _ = vegrehajto(rek, h)
        elotte = len(v.naplo)
        lap = v.lap(u)
    indok = v.naplo[elotte:]
    if jegyzet and ok is None:
        indok.append(jegyzet)
    legalis = h.allas_mb.legalis
    esely = rek.eredmenyek[0].esely if rek.eredmenyek else 0.0
    nullan = SZABALY_TERV_LAP_NULLAN and esely <= 0 and bool(rek.eredmenyek) \
        and rek.dd_felso is not None and rek.dd_felso > LEHETETLEN_KUSZOB
    if (esely <= 0 and not nullan) or lap not in legalis or _hibrid(rek):
        if esely <= 0 and _semahiany(rek):
            miert = (f"SEMAHIANY: egyik terv sem teljesít egyik sorsolt világban sem, pedig a mindent "
                     f"látó felvevő a világok {100 * rek.dd_felso:.0f}%-ában teljesít — a technikáink "
                     f"nem fedik a partit (hiányzó séma vagy szabály)")
        elif esely <= 0:
            miert = "egyik terv sem teljesít egyik sorsolt világban sem"
        elif lap not in legalis:
            miert = f"a terv lapja ({_lap(lap)}) itt nem szabályos"
        else:
            miert = (f"a terv ({100 * esely:.0f}%) messze elmarad a mindent látó felvevőtől "
                     f"({100 * rek.dd_felso:.0f}%): a technikák nem fedik ezt a partit")
        ki = _tartalek(keres, tartalek_fv, miert)
    else:
        szoveg = _szep("; ".join(s.split(": ", 1)[1] if ": " in s else s for s in indok)) or "a terv szerint"
        ki = _alap_valasz(keres, "step", "action_available",
                          f"{_lap(lap)} — {szoveg}" + (f" (új terv: {_szep(ok)})" if ok else "")
                          + (f" [cél: {_cel(rek.kontraktus, rek.cel_lent)} ütés, "
                             + (f"{rek.cel_lent} bukással]" if rek.cel_lent > 0 else f"{-rek.cel_lent} szűrrel]")
                             if rek.cel_lent else ""))
        ki["action"] = {"type": "play", "card": legalis[lap]}
        if esely >= 1.0 and not j.aktualis():
            claim = _terites(h, dd_zar)
            if claim is not None:
                ki.setdefault("meta", {}).setdefault("kibic", {})["claim"] = claim
                ki["summary"] += f" — terítés: {claim['statement']}"
    ki.update(plan_id=rek.plan_id, plan_revision=rek.revizio,
              analysis_result="existing_plan" if ok is None else "new_plan",
              replan_reason=ok, plan=_terv_adat(rek),
              observation={"log": [_szep(x) for x in v.naplo[-30:]]},
              presentation=_html("kibic — lépés", [
                  ("A javasolt lap", (f"<p class=\"lap\">{_lap(lap)}</p>" if ki.get("action") and
                                      ki["meta"].get("source") != "fallback" else "")
                   + "".join(f"<p>{html.escape(_szep(s))}</p>" for s in indok)
                   + (f"<p><b>Új terv:</b> {html.escape(_szep(ok))}</p>" if ok else "")),
                  ("A terv", f"<p><b>{html.escape(_szep(_terv_nev(rek)))}</b> — {100 * esely:.0f}%</p>"
                   + _egysegek_html(rek.terv, v)),
                  ("A napló", "<ol>" + "".join(f"<li>{html.escape(_szep(s))}</li>" for s in v.naplo) + "</ol>"),
                  ("A jelölt tervek", _terv_html(rek))]))
    if _semahiany(rek):
        ki["plan"]["coverage_gap"] = True
        ki["meta"].setdefault("kibic", {})["coverage_gap"] = {
            "dd_upper_bound": round(rek.dd_felso, 3),
            "best_plan": _szep(rek.eredmenyek[0].terv.nev),
            "best_mean_tricks": round(rek.eredmenyek[0].utesek / rek.eredmenyek[0].n, 2)
            if rek.eredmenyek[0].n else None,
            "target_tricks": _cel(rek.kontraktus, rek.cel_lent)}
    ki["meta"]["elapsed_ms"] = int((time.time() - t0) * 1000)
    return ki


# A szándékos kiadás sémái: a kiadás maga a terv (bedobás, beszorítás után kényszerhívás;
# az elé-lopásnál a kontrollszerzés és a vesztő hívása — 4T01 #1, 2026-12-15: a ♣4 előtti
# felülvizsgálat a félig lejátszott elé-lopást egy sima lopásra cserélte, és bukott)
SZANDEKOS_KIADAS = ("BEDOBAS", "BESZORITAS", "VETKOZTETO", "LOPAS_ROVID_ELELOPASSAL")
# a vesztő lap hívása (lehiv) mint a séma része: a kikergető, a kiürítő szingli
SZANDEKOS_VESZTO_HIVAS = ("VESZTOCSERES_KIMAGASITAS", "KERESZTLOPAS_KIURITESSEL")


def _szandekos_kiadas(v) -> bool:
    """KIADAS_ELOTTI_FELULVIZSGALAT kivétele (a szerkesztő, 2026-12-09, a 93. tábla): a terv
    lapja egy bedobás / beszorítás egységének kiadó köre — vagy egy ág (a megfigyelés már
    eldöntötte) kiadása. Ezt nem vizsgáljuk felül: az új terv a félig lejátszott sémát már
    nem ismerné fel (a 93. táblán a ♥D kiadása helyett a ♦7 ment, a bukás)."""
    f = getattr(v, "folyo", None)
    if not f:
        return False
    e, k = f[0], f[1]
    if k.fajta == "lehiv" and e.p.sema.azon in SZANDEKOS_VESZTO_HIVAS and k.lap is not None \
            and not v._nyero(k.lap):
        # (a szerkesztő, 2026-12-16, 4E01 #12) a kikergető és a kiürítő szingli hívása (♥K az
        # Á ellen) a séma része: a félig lejátszott kikergetést az új terv nem ismerné fel
        return True
    if k.fajta != "kiad":
        return False
    return getattr(k, "ag", None) is not None or e.p.sema.azon.startswith(SZANDEKOS_KIADAS)


def _kiadas_elotti_kell(rek: Rekord, h: Helyzet, j, u: str, lap: Lap) -> bool:
    """KIADAS_ELOTTI_FELULVIZSGALAT: mi hívunk (új ütés), és a lap biztosan kiadja az ütést:
    a színben a kint lévő legnagyobb lap a két kezünk minden lapjánál nagyobb, és a partner
    sem lophat (van lapja a színben, vagy nincs adója). Ütésenként egyszer."""
    if not SZABALY_KIADAS_ELOTTI or len(h.lejatszott) % 4 or not j.mi(u):
        return False
    i = len(h.lejatszott)
    if any(int(x[0]) == i for x in rek.utes_dontes or []):
        return False
    if len(rek.lejatszott) == len(h.lejatszott):
        return False                               # a terv épp most készült
    sz = lap.szin
    kint = j.kint(sz)
    if not kint:
        return False
    P = j.partner(u)
    mi = [x.rang for x in j.szin(u, sz) + j.szin(P, sz)]
    if max(x.rang for x in kint) < max(mi, default=0):
        return False
    if h.adu and sz != h.adu and not j.szin(P, sz) and j.szin(P, h.adu):
        return False                               # a partner lophat
    return True


def _semahiany(rek: Rekord) -> bool:
    """SEMAHIANY: egyik terv sem teljesít, a mindent látó felvevő mégis (legalább
    SEMAHIANY_KUSZOB arányban)."""
    return bool(rek.eredmenyek) and rek.eredmenyek[0].esely <= 0 and rek.dd_felso is not None \
        and rek.dd_felso >= SEMAHIANY_KUSZOB


def _tartalek(keres: dict, tartalek_fv, miert: str) -> dict:
    """A kibic általános lejátszója ad lapot (a /play döntése)."""
    ki = _alap_valasz(keres, "step", "action_available", "")
    if tartalek_fv is None:
        ki.update(status="unsupported_continuation", summary=f"A tervnek nincs lapja: {miert}.")
        return ki
    v = tartalek_fv(keres)
    akcio = (v or {}).get("action") or {}
    ki["action"] = {"type": "play", "card": akcio.get("card")}
    ki["summary"] = f"{miert} — a kibic általános lejátszója dönt: {(v or {}).get('explanation') or ''}".strip()
    ki["meta"].update(source="fallback", fallback_reason=miert)
    claim = (((v or {}).get("meta") or {}).get("kibic") or {}).get("claim")
    if claim:
        ki["meta"]["kibic"] = {"claim": claim}
    return ki


# BEGYUJTES_TERV (a szerkesztő, 2026-12-09, a 95. tábla): ha a terítés biztos terve (a
# kint lévő lapoktól függetlenül nyerő ütések sora) a felvételt teljesíti, a hátralévő
# lapokat ebben a sorrendben hívjuk és tesszük (a partnerkéz lapjait is) — „a begyűjtés is
# terv”: más szabály (lehívási sorrend, felülvizsgálat, újratervezés) nem szól bele.
SZABALY_BEGYUJTES = os.getenv("KIBIC_K_BEGYUJTES_TERV", "1") != "0"
_BEGYUJTES_UT: dict = {}       # kulcs -> (a sor kezdetének lapszáma, [Lepes])
_BEGYUJTOTT: dict = {}         # kulcs -> {(sorszám, lap)}: a begyűjtés lapjai (nem eltérés a tervtől)
# A terítés sora végigment, a felvétel megvan, a többi ütést a terítés átadja („a többit
# átadom”): ezekben az ütésekben nincs újratervezés, a tárolt terv lapja megy
_ATADVA: dict = {}             # kulcs -> a lapszám, amikortól átadjuk (újrajátszott partinál nem él)
ATADAS = ("ATADAS",)


# TERITES_TOBB (a szerkesztő, 2026-12-12, a 117. tábla): terítés (és a terítés sorának
# begyűjtése, utána a maradék átadása) csak akkor, ha a továbbjátszás nem hozhat többet: a
# sorsolt világokon (a látott lapokkal összeférően) a mindent látó lejátszás sehol sem ad
# több ütést, mint a terítés. Különben játszunk tovább (a terv szerint) — a 117. tábla 37.
# lapján a terítés 9-et mondott, a ♥6 beszorította volna Délt (♦D és ♣B-xx): 10.
SZABALY_TERITES_TOBB = os.getenv("KIBIC_K_TERITES_TOBB", "1") != "0"
TERITES_TOBB_VILAG = int(os.getenv("KIBIC_TERITES_TOBB_VILAG", "40"))
_TOBB_TAR: dict = {}


def _tobb_lehet(h: Helyzet, osszes: int, dd_zar=None) -> bool:
    """TERITES_TOBB: van-e olyan sorsolt világ, amelyben a mindent látó lejátszás a mostani
    állásból több ütést ad, mint `osszes` (a terítés ütésszáma)."""
    if not SZABALY_TERITES_TOBB:
        return False
    kulcs = (tuple((u, str(l)) for u, l in h.lejatszott), h.felvevo, osszes)
    if kulcs in _TOBB_TAR:
        return _TOBB_TAR[kulcs]
    ki = False
    try:
        vilagok = _vilag_fv(h)(len(h.lejatszott))[:TERITES_TOBB_VILAG]
        dd = _dd_fv(dd_zar)
        jatszott = [str(l) for _, l in h.lejatszott]
        for w in vilagok:
            r = dd(w, jatszott, h.kontraktus)
            if r and max(x.felvevo_osszesen for x in r) > osszes:
                ki = True
                break
    except Exception:                           # noqa: BLE001
        ki = False
    if len(_TOBB_TAR) > 2000:
        _TOBB_TAR.clear()
    _TOBB_TAR[kulcs] = ki
    return ki


def _begyujtes_lap(kulcs, h: Helyzet, dd_zar=None) -> tuple | None:
    """(lap, leírás), ha a terítés sora szerint most a mi lapunk jön."""
    if not SZABALY_BEGYUJTES:
        return None
    from ..motor.terites import terites
    n = len(h.lejatszott)
    lement = {str(l) for _, l in h.lejatszott}
    if n % 4 == 0:
        elozo = _BEGYUJTES_UT.get(kulcs)
        try:
            t = terites(h.allas_mb)
        except Exception:                           # noqa: BLE001
            t = None
        if t is not None and t.terv and t.eddig + t.utesek >= 6 + h.kontraktus.szint \
                and not _tobb_lehet(h, t.osszes, dd_zar):
            _BEGYUJTES_UT[kulcs] = (n, list(t.terv))
        else:
            _BEGYUJTES_UT.pop(kulcs, None)
            if elozo is not None and n >= elozo[0] + 4 * len(elozo[1]) \
                    and all(str(x.hivott) in lement and str(x.tett) in lement for x in elozo[1]):
                _ATADVA[kulcs] = n                  # a sor végigment, a felvétel megvan
            return ATADAS if _ATADVA.get(kulcs, 99) <= n else None
    if _ATADVA.get(kulcs, 99) <= n and kulcs not in _BEGYUJTES_UT:
        return ATADAS
    ut = _BEGYUJTES_UT.get(kulcs)
    if ut is None:
        return None
    kezd, terv = ut
    i = (n - kezd) // 4
    if n < kezd or i >= len(terv):
        return None
    if any(str(x.hivott) not in lement or str(x.tett) not in lement for x in terv[:i]):
        _BEGYUJTES_UT.pop(kulcs, None)             # a sor megszakadt
        return None
    lep = terv[i]
    akt = h.lejatszott[n - n % 4:]
    u = h.allas_mb.ules
    if not akt:
        lap = lep.hivott if u == lep.hivo else None
    else:
        lap = lep.tett if (u == lep.tevo and akt[0][1] == lep.hivott) else None
    if lap is None or lap not in h.allas_mb.legalis:
        return None
    if len(_BEGYUJTOTT) > 4096:
        _BEGYUJTOTT.clear()
        _ATADVA.clear()
    _BEGYUJTOTT.setdefault(kulcs, set()).add((n, str(lap)))
    return lap, f"begyűjtés a terítés sora szerint ({i + 1}/{len(terv)})"


# KENYSZER_LAP (a szerkesztő, 2026-12-10, a 101/102. tábla): az első terv az első valódi
# döntésnél születik — az első olyan védőhívásnál, amelyre választásunk van (ütjük,
# kiengedjük, mivel ütjük, lopunk vagy dobunk). Kényszer: a védő hívására színt adunk, egyik
# kezünk sem tud a színben az ütés mostani legnagyobb lapja fölé menni, és a társkéz a színben
# az ütés után üres (nincs mit deblokkolni) — a legkisebb lap megy, terv nélkül. A 102.
# táblán a ♦Á-ra az asztal ♦B863-ból kicsi, Kelet szinglije: eddig itt készült az első
# terv (93 s), most a ♦K-nál (lopunk vagy dobunk).
SZABALY_KENYSZER_LAP = os.getenv("KIBIC_K_KENYSZER_LAP", "1") != "0"


def kenyszer_lap(h: Helyzet) -> tuple[Lap, str] | None:
    a = h.allas_mb
    akt = a.aktualis
    if not akt or vonal(akt[0][0]) == vonal(h.felvevo):
        return None                                # nem a védők hívtak
    u = a.ules
    sz = akt[0][1].szin
    sajat = [l for l in a.legalis if l.szin == sz]
    if not sajat or len(sajat) != len(a.legalis):
        return None                                # üres a színben: lop vagy dob — döntés
    if len(sajat) == 1:
        return sajat[0], "kényszer: egyetlen lap"
    P = h.felvevo if u == h.asztal else h.asztal
    lent = {l for _, l in h.lejatszott}
    p_szin = [l for l in h.kezek[P] if l.szin == sz and l not in lent]
    p_tett = any(uu == P for uu, _ in akt)
    if len(p_szin) > (0 if p_tett else 1):
        return None                                # a társkéznek a színben marad lapja (deblokk?)
    if not p_tett and not p_szin:
        return None                                # a társkéz üres a színben: lop vagy dob — döntés
    def uti(l, m):
        if l.szin == m.szin:
            return l.rang > m.rang
        return l.szin == h.adu
    legnagyobb = akt[0][1]
    for _, l in akt[1:]:
        if uti(l, legnagyobb):
            legnagyobb = l
    if any(uti(l, legnagyobb) for l in sajat + ([] if p_tett else p_szin)):
        return None                                # valamelyik kezünk fölé mehet — döntés
    lap = min(sajat, key=lambda l: l.rang)
    return lap, "kényszer: nem ütünk, kicsi"


def _begyujtes_valasz(keres: dict, h: Helyzet, kulcs, rek, t0, dd_zar=None) -> dict | None:
    b = _begyujtes_lap(kulcs, h, dd_zar)
    if b is None:
        return None
    atad = b is ATADAS
    if atad:
        lap = None
        if rek is not None and h.lejatszott[:len(rek.lejatszott)] == rek.lejatszott:
            try:
                v, j, _ = vegrehajto(rek, h, _BEGYUJTOTT.get(kulcs, frozenset()))
                lap = v.lap(j.soron())
            except Exception:                       # noqa: BLE001
                lap = None
        if lap not in h.allas_mb.legalis:
            lap = max(h.allas_mb.legalis, key=lambda x: LAPOK.index(x.ertek))   # a legkisebb
        b = (lap, "a terítés a többi ütést átadja (nincs újratervezés)")
    lap, leiras = b
    ki = _alap_valasz(keres, "step", "action_available", f"{_lap(lap)} — {leiras}")
    ki["action"] = {"type": "play", "card": h.allas_mb.legalis[lap]}
    if not atad and not h.lejatszott[len(h.lejatszott) - len(h.lejatszott) % 4:]:
        claim = _terites(h, dd_zar)
        if claim is not None:
            # a /play terítésének alakja (doc/MohaBridzs-kibic-interfesz.md): rule, claim, confidence 1,0
            ki.setdefault("meta", {}).setdefault("kibic", {}).update(rule="TERITES", claim=claim)
            ki["confidence"] = 1.0
            ki["summary"] += f" — terítés: {claim['statement']}"
    if rek is not None:
        ki.update(plan_id=rek.plan_id, plan_revision=rek.revizio, analysis_result="existing_plan",
                  replan_reason=None, plan=_terv_adat(rek))
    ki.setdefault("meta", {})["elapsed_ms"] = int((time.time() - t0) * 1000)
    return ki


def _terites(h: Helyzet, dd_zar=None) -> dict | None:
    """Terítés, ha a biztos terv (motor/terites.py) a felvételt teljesíti, és a
    továbbjátszás nem hozhat többet (TERITES_TOBB)."""
    from ..motor.terites import szoveg, terites
    try:
        t = terites(h.allas_mb)
    except Exception:                           # noqa: BLE001
        return None
    if t is None or t.osszes < 6 + h.kontraktus.szint:
        return None
    if _tobb_lehet(h, t.osszes, dd_zar):
        return None
    return {"tricks": t.utesek, "remaining": t.hatralevo, "total_tricks": t.osszes,
            "statement": szoveg(t)}


# IDOMERES: a lépés mért részei (a modul végén, hogy a modulon belüli hívások is ezeket lássák)
tervjeloltek = _mert("jeloltek", tervjeloltek)
ertekel_lepcsos = _mert("szimulacio", ertekel_lepcsos)
_vilag_keszlet = _mert("vilagok", _vilag_keszlet)
utes_dontes = _mert("lapdontes", utes_dontes)
terv_esely_most = _mert("terv_ellenorzes", terv_esely_most)
_elokeszitheto = _mert("elokeszitheto", _elokeszitheto)
vegrehajto = _mert("vegrehajto", vegrehajto)
tervez = _mert("tervezes", tervez)
_tartalek = _mert("tartalek", _tartalek)
