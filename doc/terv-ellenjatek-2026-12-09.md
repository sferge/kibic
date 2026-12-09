# Tervre épülő ellenjáték — a „Védekezés és jelzések” szál terve (2026-12-09)

*A szál indulása: 2026-12-09, a `main` 279fca3-ről (a #149 összefésülése).*
*Ág-előtag: `vedo/…`; migrációk: 090–109.*
*A projektben (claude.ai, „Bridzs”) is megvan: `claude/terv-ellenjatek-2026-12-09.md`.*

## 0. Haladás

| Lépés | Állapot |
|---|---|
| 1. Lavinthal a lopásadásnál (küldő + fogadó, MOHA_STAND) | PR #150 (`vedo/lavinthal-lopasadas`) — jóváhagyásra vár |
| 2. A partner váltása a kért folytatás helyett (`PARTNER_VALTASA`, súly 0,25) | PR #150 — a board 96-on Észak szingli kőrjének súlya ~13% → ~30% |
| 3–6. | hátravan |

A PR #150 tanulságai:
- A valódi DD-vel a board 96 4. ütésében a kibic most ♥D-t hív (3 futásból
  2-ször „lopásadás: Lavinthal”, egyszer a sorozat-szabályból). A küszöb
  (`KIBIC_LOPAS_BIZTOS`) 0,25: a Lavinthal-lap csak az egyenértékűek közül
  választ, ezért olcsó; ha a partner mégsem lop, a lap lapszámként félreérthető.
- A `PARTNER_VALTASA` két jó okot ismer: szingli a hívott színben, ill. a
  folytatást a felvevő oldala felüllopná. A board 96-on MINDKETTŐ igaz (Kelet is
  renonsz káróban), ezért a szingli súlya csak ~30%. Az erősebb következtetéshez
  a partnermodell kell (4. lépés): a „futile” világokban a partner kétlapos
  kőrrel is váltana-e kőrre.
- A fogadó oldal (a lopás után a kért szín) a PARTNER_KERESE tűrésén belül
  dönt; a board 96-on a káró az elemzés szerint is a legjobb, így itt nem kellett.
- A „szín az elemzésé” elv miatt a küldő csak akkor jelez, ha a DD maga is a
  lopásadó színt választja. Ha a lopásadás egy terv része (3. lépés), a tervnek
  kell a színt is választania.

## 1. Kiindulás — mi volt 2026-12-09-én

- `motor/lejatszas.py`: mintavétel (licit-következtetéssel) → DD minden mintán →
  jelzési szabályréteg (Smith, kérés/lapszám, az indulás és az első dobás
  olvasása, korlátozott választás, `PARTNER_KERESE`, `ATVETEL`).
- Lavinthal: a jelzéskódok között megvolt (`kartya.py`: `LAVINTHAL`,
  `LAVINTHAL_3`), a Szegedi–Mráz YAML-ban szerepel, a kód nem kezelte, a
  MOHA_STAND nem ismerte (a PR #150 óta: igen).
- A tervműhely (`szolgaltatas/tervmuhely.py`) védőként nem tervez: tartalékként
  az általános lejátszó dönt.

## 2. Az első tesztparti (MB, 2026-12-09, board 96)

Kelet: ♠AKQ87 ♥T763 ♦J2 ♣Q2 · Nyugat (asztal): ♠J42 ♥K84 ♦Q43 ♣AJT6 ·
Dél: ♠93 ♥AQJ92 ♦A5 ♣K854 · Észak: ♠T65 ♥5 ♦KT9876 ♣973.
Licit: 1♠ (K) – 2♥ – 3♥ – passz – 3♠ – passz, passz, passz. Felvétel: 3♠ Keleten.

Lejátszás: ♦A, ♦5 (nagy–kicsi: dubló) → Észak a ♦K-val üt, és **nem kárót hív
vissza, hanem a ♥5-öt**. Észak tudja, hogy Kelet is kifogyott káróból (♦J2),
a káró-lopás tehát semmit sem érne; a saját szingli kőrjével lopni akar.

- Dél helyes gondolata: a partner nem „buta”, JÓ OKA van eltérni a kért
  folytatástól → lopni akar vagy impasszt kér (itt az utóbbi kizárt: a ♥D és a
  ♥B Délnél van). Dél üt az ásszal, és kőrt ad vissza lopásra.
- A visszahívott lap **Lavinthal**: nagy lap = a megmaradt két nem-adu szín közül
  a magasabbat kéri, kicsi = az alacsonyabbat. Itt a ♥D (nagy) kárót kér; ha Délnek
  ♣A-ja volna, kis kőrt hívna.
- A kibic (a PR #150 előtt) a 4. ütésben ♣4-et választott
  (`RACS/VEDO_HIV/SZIN/1 › MODSZER/LAPSZAM`, JO 5 / TALAN 5). A mintavétel csak
  licit-következtetést használt (`LICIT_PONTHATAR`).
- Mellékes, a Felvevő tervjáték szálnak: az 5. ütésben a felvevő vesztőt dobott
  vesztőre (♥7), magas lopás helyett — érdemes megnézni.

## 3. Miért kell új réteg

1. **A DD-ben a jelzés értéke nulla.** Minden mintában a partner is mindent lát
   („tudja”, mit kell hívni), ezért a jelzés nem nyer semmit, és a DD nem is
   választja. Az együttműködés a terv dolga; a jelzés a terv része.
2. **A partner DÖNTÉSE is bizonyíték.** Eddig csak a jelzéseit olvastuk (indulás,
   első dobás), a döntéseit nem (pl. „eltért a kérésemtől”). Ez a terv-lejatszas
   dokumentum „implicit információja”.
3. **Nincs ütésszámlálás.** „Honnan jön a bukáshoz szükséges ütés?” — ma laponként
   a DD-átlag felel, terv nélkül.

## 4. A felépítés (hibrid; a mostani motor a tartalék)

**A) Közös kép.** A tervet mindkét védő a KÖZÖS tudásból (licit, asztal, lement
lapok, jelzések) és a saját kezéből állítja elő. A jelzés a protokoll, amely a
közös képet a privát lapokkal összehangolja.

**B) Védőtervek tára — adat (YAML), ütésforrás szerint.**

| Terv | Ütésforrás | Tipikus feltétel | Hozzá tartozó jelzés |
|---|---|---|---|
| LOPASADAS | a partner lop | a partner rövid (szingli hívás, dubló jel), nálunk az átmenet | a visszahívott lap: Lavinthal; az ász-előzés („üss, add vissza”) |
| SAJAT_LOPAS | mi lopunk | rövidségünk, a partner átmenete | nagy–kicsi; a kért átmenet Lavinthallal |
| ADUEMELES | aduemelés (uppercut, promóció) | a felvevő aduja felett/alatt álló védőadu | — |
| KIMAGASITAS | hosszú szín | a partner átmenete, a felvevő késői kontrollja | kérés/attitűd, lapszám (kiengedés) |
| KASSZIROZAS | gyors ütések | az asztal hosszú színe dobást ad | Smith, attitűd |
| PASSZIV | a felvevő vesztői maradnak | kiegyensúlyozott leosztás, nincs dobóhely | — |
| ADUHIVAS | az asztali lopások megfogása | az asztal rövid, a felvevő lopni akar | — |
| FORSZOLAS | a felvevő aduja fogy | négy védőadu, hosszú színünk | — |
| ATMENET_ELVAGAS | a hosszú szín nem jön be | az asztal hosszú színe, kevés átmenet | lapszám (mikor üssünk) |

**C) Partnermodell — az új algoritmus.** Egy világ súlya ∝ annak a valószínűsége,
hogy *ugyanaz a motor a partner székében* (a partner tudásával) ezt tette volna.
Teljes egymásba ágyazott mintavétel túl drága (2000 × 20 DD); helyette a partner
tudásállapotait OSZTÁLYOKRA bontjuk (a releváns színek hossza és figurái — a
felvevő szál `tervszamolo.osztalyok` mintájára), és osztályonként számoljuk a
partner döntését. Első közelítés: szabálysablonok — az első ilyen a
`PARTNER_VALTASA` (PR #150).

**D) A felvevő tervének elképzelése.** A Felvevő tervjáték szál tervtára (csak
olvasva) → a felvevő valószínű terve → ellenterv (pl. az asztalon lopna →
aduhívás; kimagasítana → átmenet elvágása, kiengedés).

**E) Hibrid döntés.** A tervréteg csak akkor írja felül a DD-réteg lapját, ha a
terv mérhetően jobb. Mérőpad: a Pavlicek-partik védő döntései (eddig 164
eredményrontó védőlap, ember 161), a fred-partik, és a szál saját tesztpartijai.

## 5. Sorrend

1. ~~Lavinthal a lopásadásnál~~ — PR #150.
2. ~~A partner eltérése a kéréstől~~ (`PARTNER_VALTASA`) — PR #150.
3. A védőtervek tárának első változata (LOPASADAS, SAJAT_LOPAS, ADUHIVAS,
   KASSZIROZAS) és az ütésszámlálás; a terv választja a színt is.
4. A partnermodell osztályonként.
5. A felvevő tervének elképzelése a tervtárból.
6. Mérés, hibrid küszöb, élesítés.

## 6. Fájlok

- A szál saját fájljai: `motor/vedoterv*.py`, `motor/ellenjatek*.py`,
  `rendszerek/vedotervek/**`.
- A jelzésfájlok (`motor/jelzes*.py`, `rendszerek/jelzesek/**`,
  `jelzes_szerk.py`) KÖZÖS gazdájúak a Felvevő tervjáték szállal (a szerkesztő
  döntése, 2026-12-09): módosítás előtt-után bejegyzés az EGYUTTMUKODES
  közös-mag naplójába.
- `motor/lejatszas.py`: csak vékony bekötés, bejegyzéssel.
