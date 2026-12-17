# A kibic beállításai (környezeti változók) — 2026-10-25

Ezek a **kibic** folyamat beállításai. Két helyen hatnak:

- **a szolgáltatásban** (uvicorn, amit az MB hív): induláskor olvassa be — változtatás után **újraindítás** kell;
- **a mérőeszközökben** (`jatekmeres`, `inditaselemzes` …): abban a shellben kell megadni, ahonnan indítod
  (pl. `KIBIC_ALFAMU=1 PYTHONPATH=src python -m kibic.cli.jatekmeres …`). A szolgáltatás beállításai a mérést nem érintik, és fordítva.

Megadás: shellből `export NEV=érték`; fájlból (systemd `EnvironmentFile=`, Docker `env_file`, dotenv) `NEV=érték`, `export` nélkül.

## Kapcsolat, rendszer, titok

| Változó | Alap | Mire |
|---|---|---|
| `KIBIC_SHARED_SECRET` | – | a kibic titka; = az MB `AI_SHARED_SECRET`-je |
| `KIBIC_AI_SHARED_SECRET` | – | külön titok csak az AI-végpontokra (üresen a fenti) |
| `KIBIC_HOST`, `KIBIC_USER`, `KIBIC_PASS`, `KIBIC_DB` | localhost, kibic, –, kibic | az adatbázis |
| `KIBIC_RENDSZER` | LICREN_STAND | az alaprendszer (`default_system`) |
| `KIBIC_PAR` | – | alapértelmezett pár-paraméterek |
| `KIBIC_PROFILOK` | – | profilkód → rendszer: `kod=RENDSZER:pár;…` |
| `KIBIC_TESZT_MOD` | ki | `1`: a JAVASOLT szabályok is élnek |

## Naplók

| Változó | Alap | Mire |
|---|---|---|
| `KIBIC_ATJARO_NAPLO` | – | az átjáró JSONL-naplója (útvonal) |
| `KIBIC_ATJARO_NAPLO_KERES` | ki | `1`: a teljes kérés is (a kezek!) — a visszajátszáshoz, méréshez |
| `KIBIC_KIOSZTAS_NAPLO` | – | a kiosztástervező naplója |
| `KIBIC_TERVMUHELY_TAR` | `~/.cache/kibic/tervmuhely` | a tervfájlok: partinként egy JSON (a terv, a jelöltek, a történet) és egy HTML (a játékterv-nézet) |

Az útvonalakban (TAR_PORT, 2026-12-10) a `{port}` helyére a szolgáltatás portja kerül, a `~` és a
`$VALTOZO` kifejtődik — így egy gépen több példány nem írja egymás fájljait:

```
KIBIC_TERVMUHELY_TAR=~/.cache/kibic/tervmuhely/{port}
KIBIC_ATJARO_NAPLO=~/kibic-naplo/atjaro-{port}.jsonl
```

A port: a `python -m kibic.cli.szolgaltatas --port N` beállítja (`KIBIC_PORT`); az
`uvicorn ... --port N` parancssorából is kiolvassa; ha egyik sincs, `alap`. Indításkor a
`kibic.cli.szolgaltatas` kiírja a tervtár és az átjáró napló útját. (Eddig a `~` nem fejtődött
ki: a `.env`-ben `~/...` a munkakönyvtárban egy `~` nevű mappát jelentett.)

## Licit

| Változó | Alap | Mire |
|---|---|---|
| `KIBIC_ATJARO_SZIMULACIO` | 1 | mérlegelő helyzetekben DD-szimuláció |
| `KIBIC_ATJARO_SZIM_MS` | 10000 | a szimuláció időkerete licitdöntésenként |
| `KIBIC_ATJARO_SZIM_TARTALEK_MS` | 1500 | a határidőből ennyi marad a licit többi részére |
| `KIBIC_SZIM_MS` | 10000 | a /v1/kibic/licit szimulációs kerete |
| `KIBIC_SZIM_MIN_MINTA` | 12 | legalább ennyi kiszámolt minta a szimulációs döntéshez |
| `KIBIC_KOVETKEZTETES_MS` | 800 | a kizárásos következtetés licitdöntésenként (a `bid`-nél legfeljebb a határidő negyede) |
| `KIBIC_KOVETKEZTETES_MINTA` | 120 | a kizárásos következtetés mintaszáma |
| `KIBIC_MUHELY_KOVETKEZTETES_MS` | 3000 | ugyanez a tanári részletnél (`/v1/kibic/magyaraz`) |
| `KIBIC_INFO_KERES` | 1 | `0`: nem kér magyarázatot licitdöntés közben |
| `KIBIC_ARNYEK` | – | árnyék mód (új döntéshozó / másik rendszer próbája élesben) |

## Lejátszás

| Változó | Alap | Mire |
|---|---|---|
| `KIBIC_LEJATSZAS_MS` | 10000 | időkeret lapdöntésenként (legfeljebb a `deadline_ms` 40%-a) |
| `KIBIC_LEJATSZAS_MINTA` | 3000 | legfeljebb ennyi minta (a döntés biztossága szerint áll meg) |
| `KIBIC_LEJATSZAS_MIN_MINTA` | 60 | legalább ennyi minta, mielőtt biztosnak veszi |
| `KIBIC_LEJATSZAS_KOVETKEZTETES_MS` | 15000 | a licit kizárásos következtetése a lejátszásban (leosztásonként egyszer; legfeljebb a határidő 30%-a) |
| `KIBIC_LEJATSZAS_KIS_LAP` | 8 | kimerítő elemzésben ennél nem nagyobb rejtett lapok egyenértékűek (`0`: ki) |
| `KIBIC_LEJATSZAS_MINTAZAT_HATAR` | 5000 | ennyi mintázatig a teljes sokaságot nézi |
| `KIBIC_LICIT_LAZA` | 0.15 | puha licitkorlát: a minta legfeljebb ekkora része jöhet a licitnek nem megfelelő kezekből (`0`: kemény korlát) |
| `KIBIC_VALASZTAS_KORLAT` | 1 | korlátozott választás (restricted choice) a mintában (`0`: ki) |
| `KIBIC_ALFAMU` | 0 | `1`: „ugyanaz a lap minden világban” előrelátás a felvevőnek (kísérleti) |
| `KIBIC_ALFAMU_VILAG` | 40 | az előrelátás világszáma (120 ajánlott, ha be van kapcsolva) |
| `KIBIC_KOVETKEZTETES_SULY` | – | a jelzésrendszer következtetés-sorainak súly-felülírása (hangoláshoz), pl. `FELVETEL_HIHETO=0.4` |
| `KIBIC_GONDOLKODAS_MS` | 1500-3000 | a kijátszás legrövidebb válaszideje (kényszerű lapnál se azonnal); `0`: ki |
| `KIBIC_TERITES` | 1 | a felvevő terítést ajánl (`meta.kibic.claim`) |
| `KIBIC_CLAIM_MS` | 20000 | a terítés elbírálásának időkerete (legfeljebb a határidő fele) |

## Összhang az MB-vel

Az MB (az „AI gateway” kliense) minden kérésben megküldi a határidőt (`deadline_ms`, a tesztasztalon 60 000).
A kibic minden időkeretét ehhez igazítja, ezért **a két oldalon csak ennyi kell**:

- **Titok:** `KIBIC_SHARED_SECRET` = MB `AI_SHARED_SECRET`.
- **Határidő:** az MB `AI_PLAY_TIMEOUT_MS` / `AI_CLAIM_TIMEOUT_MS` (ezt küldi `deadline_ms`-ként). A kibic lapdöntése legfeljebb a `deadline_ms` 40%-a + a licit-következtetés (első döntésnél, legfeljebb 30%) — 60 s-nél bőven belefér. Ha az MB-n a határidőt 20 s alá veszed, a kibic gondolkodása arányosan rövidül.
- **Az MB kapcsolói** (nem kibic-beállítás): „AI játékos teríthet”, „AI játékos elbírálhatja a terítést”, tanári asztal / tesztmód.
- **Tanári asztal:** az MB minden döntéshez tanári részletet kér (`/v1/kibic/magyaraz`); ezt a `KIBIC_MUHELY_KOVETKEZTETES_MS` fogja rövidre.

Ellenőrzés: a kibic naplójában (`KIBIC_ATJARO_NAPLO`) minden válasznál ott az `elapsed_ms` és a `deadline_ms`.

## Háttértervezés és terhelés (2026-12-02)

| Változó | Alap | Jelentés |
|---|---|---|
| `KIBIC_TERVEZO_HATTER_S` | 60 | A régi felvevő tervező (`KIBIC_TERVEZO`) a határidő után legfeljebb ennyi másodpercig számol a háttérben, aztán leáll, a folyamataival együtt. |
| `KIBIC_TERVEZO_HATTER_MAX` | 2 | Egyszerre legfeljebb ennyi háttértervezés fut. Ha több kellene, a régi lejátszó dönt. Ugyanannak a partinak az új állása a régi állás tervezését leállítja. |

A naplósor `load` mezője (minden döntésnél): `wall_ms`, `cpu_ms` (a kérés saját CPU-ideje), `inflight_start`, `inflight_max` (hány kérés futott egyszerre), `loadavg1`, `cpus`. Ha a `wall_ms` sokkal nagyobb a `cpu_ms`-nél, a kérés várt, nem számolt.

## A /play felvevői lapja a tervműhelyből (2026-12-02)

| Változó | Alap | Jelentés |
|---|---|---|
| `KIBIC_PLAY_TERVMUHELY` | 0 | 1 (be): a /play felvevői és asztali lapja a tervműhely terve szerint, mint a /step. Ha a partihoz nincs terv, az első felvevői lapnál készül, és a tervműhely tárába kerül (`~/.cache/kibic/tervmuhely`). Ha a tervnek nincs lapja, a régi lejátszó dönt. A naplóban `pipeline: kibic_tervmuhely`. |
| `KIBIC_PLAY_TERVEZO_PROFILOK` | (nincs) | PLAY_PROFILOK (2026-12-08): vesszővel elválasztott profilkódok (`actor.profile_code`); a /play tervműhelye csak ezeknek jár, a többieknek a régi lejátszó dönt. Ha nincs megadva, a `KIBIC_TERVEZO_PROFILOK` listája érvényes; ha az is üres, vagy a lista `*`, mindenkinek. |
| `KIBIC_PLAY_ELOVIZSGALAT` | 1 | ELOVIZSGALAT (2026-12-08): ha egyetlen szabályos lap van, vagy a szabályos lapok egyenértékű sorozatot alkotnak (azonos szín, a köztes lapok a saját kézben vannak vagy lementek; a partner kezében lévő köztes lap nem számít), a lap terv nélkül megy, a terv ellenőrzése és az újratervezés a következő valódi döntésre marad. A naplóban `meta.kibic.pre_check`. 0: ki. |
| `KIBIC_SOROZAT_LAP` | also | Az egyenértékű sorozatból tett lap: `also` (a legkisebb), `felso` (a legnagyobb), `veletlen`. Ha a terv mást tett volna, a következő döntésnél „eltérés a tervtől” újratervezés jöhet. |

Indítás parancssori kapcsolóval (a meglévő környezeti változót felülírja):

```
python -m kibic.cli.szolgaltatas --port 9050 --play-terv be --regi-tervezo ki
```

A `--regi-tervezo ki` a régi felvevő tervezőt (`KIBIC_TERVEZO`, `KIBIC_TERVEZO_PROFILOK`) kapcsolja ki.

## Az első terv ideje és a sürgetés (2026-12-02)

| Változó | Alap | Jelentés |
|---|---|---|
| `KIBIC_TERV_ELSO_ARANY` | 0.85 | A parti első tervére (az indulás utáni első felvevői lapnál) a `deadline_ms` ekkora része jut. A többi tervre a `KIBIC_TERVMUHELY_ARANY` (0.45) érvényes. 60 s-os határidőnél ez 51 s a 27 s helyett. |

Sürgetés (`/v1/bridge/urge`, `expedite`): a tervműhelyes `/play` (`KIBIC_PLAY_TERVMUHELY=1`) a következő világ előtt megáll, és az eddig értékelt jelöltek legjobbjának lapja megy ki (`meta.kibic.stopped: "SURGETES"`). A `status` válasz szövege: „Felvevőként a játéktervet készítem…”.

| Változó | Alap | Jelentés |
|---|---|---|
| `KIBIC_TERV_ELSO_MAX_S` | 0 (ki) | Az MB 2026-12-02-i változásához: az indulás utáni első AI-felvevői döntésnél az MB a „még dolgozom” (`/urge` `status` → `working`) válaszra 30 s türelmi időt ad, a kérés kezdetétől legfeljebb 3 percig, akkor is, ha az eredeti HTTP-kérés közben lejárt. Ha a változó > 0, a tervműhelyes `/play` első terve legfeljebb ennyi másodpercig tarthat. Ajánlott: 150, így marad tartalék a 3 perces felső határ előtt. A terv magától véget ér, ha minden világot értékelt; nem tölti ki feltétlenül az időt. |
| `KIBIC_TERV_ELSO_VILAG` | 120 | A hosszú első terv legfeljebb ennyi világon értékel (a többi tervnél `KIBIC_TERVMUHELY_VILAG`, 60). |

Indítás: `python -m kibic.cli.szolgaltatas --port 9050 --play-terv be --regi-tervezo ki --elso-terv-s 150`

## Párhuzamos tervezés (2026-12-02)

ARVA_PORT (2026-12-08): a forkolt tervező munkások induláskor bezárják az örökölt hallgató socketet (a szolgáltatás portját), így a szolgáltatás leállítása után egy még számoló munkás nem tartja foglalva a portot (`Address already in use`).

FORK_KIMENET (2026-12-09, a 101. tábla): a forkolt munkások saját stdout/stderr-t kapnak (a szülő zárja a fork pillanatában foglalt lehetett — egy másik kérés naplója —, és a munkás a kilépéskori ürítésnél örökre megállt); a pool lezárása nem vár a munkásokra, hanem lelövi őket, amikor az eredmények megvannak. Eddig ilyenkor a kérés soha nem válaszolt, és napló sem íródott.

LEPES_IDOKERET és LEPES_OR (2026-12-09, a 101. tábla): a lépéskérés (`/v1/bridge/step`) mindig válaszol a határidőn belül.

| Változó | Alap | Mire |
|---|---|---|
| `KIBIC_K_LEPES_IDOKERET` | 1 | A lépés részeinek (kiaduzás döntése, újratervezés, felülvizsgálat, előkészítés, a hívásra tett lap) közös kerete a határidő `KIBIC_LEPES_ARANY` (0,85) része: mindegyik legfeljebb a maradékot kapja (eddig külön-külön 45%-ot — a 101. táblán 82 s + 172 s). Az elhagyható részek kimaradnak, ha a maradék kevesebb, mint a határidő `KIBIC_OPCIONALIS_MIN` (0,30) része. A kiadás előtti felülvizsgálat kimarad, ha ebben az ütésben a kiaduzás döntése már lefutott, és a lap adu. |
| `KIBIC_K_LEPES_OR` | 1 | A terv lépése külön szálon fut; ha a határidő `KIBIC_LEPES_OR_ARANY` (0,80) részéig nem végez, a kibic általános lejátszója ad lapot a maradék idővel (`meta.source = fallback`), a tervezés a háttérben befejeződik, a következő lépés már az új tervvel megy. A `/play` tervműhelyes útja ezt nem használja (ott a régi lejátszó a tartalék). Partinként egyszerre egy tervezés (2026-12-10, a 104. tábla): ha az előző lépés tervezése a háttérben még fut, a következő lépés nem indít mellette újat, hanem megvárja a keret erejéig, különben a tartalék dönt (a ♦K-nál két tervezés futott egyszerre, 262 s és 171 s). Ha a tartalék sem végez a határidő `KIBIC_VESZ_ARANY` (0,95) részéig, vészlap megy; színhiánynál, ha a védők viszik az ütést, a legkisebb ütő adu. |
| `KIBIC_K_NAGY_RES_ELLENORZES` | 1 | A „nagy rés” (gyenge terv) az elágazási pontokon nem indít azonnal teljes újratervezést: előbb csak a mostani terv esélye a látott lapokkal, a lépés keretének `KIBIC_NAGY_RES_ARANY` (0,35) részéig, legalább `KIBIC_NAGY_RES_MIN_VILAG` (1) világon; újratervezés csak, ha a terv érezhetően romlott (`terv_borult`). A 101. tábla 5. lapja: 200 s → 133 s (az újratervezés 4 világon készült volna, a régi terv 19-en). |
| `KIBIC_K_KENYSZER_LAP` | 1 | Az első terv az első valódi döntésnél készül (a szerkesztő, 2026-12-10). Kényszer: a védő hívására színt adunk, egyik kezünk sem mehet az ütés legnagyobb lapja fölé, és a társkéz a színben az ütés után üres (nincs mit deblokkolni), vagy egyetlen lapunk van — a legkisebb lap megy, terv nélkül; a `/plan` ilyenkor `no_plan` („a terv az első valódi döntésnél készül”). Ha a társkéz a színből üres (lop vagy dob), az már döntés. A 102. tábla: a ♦Á-ra eddig 93 s (terv), most azonnal; a terv a ♦K-nál készül. |
| `KIBIC_K_KVAZI_NAGY_LAP` | 1 | A KVAZI_NAGY_LAP séma végrehajtása (a szerkesztő, 2026-12-10, a 101/102. tábla): a kvázi nagy lap (fölötte kint pontosan egy lap, mi nem tartunk nagyobbat) és a nem vele egyenértékű kísérője foglalt, amíg a séma a tervben van. Ha a védők a színt hívják: a nagy lapra a kísérő megy, és a színből üres, adus partner lopás helyett vesztőt dob; kis lapra (ha a kvázi nagy lap keze a második) a nagy lap feltételezett helye szerint (a sorsolt világokból) a kvázi nagy lap üt, vagy kicsi megy. A kimagasodott lapra vesztő megy (a lehívás köre, a dobóhelyhez hasonlóan vár). |

BETOLT_TAR (2026-12-08): a tárolt terv betöltésekor a színkezelés-elemző eredménye a folyamat memóriájában marad (`KIBIC_ELEMZO_TAR_MAX`, alap 512 bejegyzés), nem számolódik újra minden kérésnél (a 3♥-es táblán kérésenként ~35 s volt, újratervezésnél többször is).

| Változó | Alap | Jelentés |
|---|---|---|
| `KIBIC_TERV_FOLYAMATOK` | a magok fele, legfeljebb 16 | A tervműhely ennyi folyamatban értékeli a jelölt terveket a világokon. Egy feladat egy világ az összes jelölttel. Az eredmény ugyanaz, mint egy szálon, csak gyorsabban. 1 = kikapcsolva. A folyamatok kérésenként indulnak, és a kérés végén, a határidőnél vagy sürgetésre mindig leállnak; a háttérben nem maradnak. |
| `KIBIC_TERV_FOLYAMAT_GB` | 3 | Egy értékelő folyamat becsült memóriaigénye (GB). Egy nehéz színkezelésű leosztásnál (pl. adu-felvétel) egy folyamat 2–3 GB-ot is elérhet; a tervműhely legfeljebb annyi folyamatot indít, amennyi a szabad memóriába belefér (szabad GB / ez az érték). Így a gép nem fut ki a memóriából (OOM), és a folyamatkészlet nem omlik össze. |

## Vesztőre vesztő az adukontrollért, a dobás ütéspotenciálja (2026-12-02)

| Változó | Alap | Jelentés |
|---|---|---|
| `KIBIC_K_DOBAS_POTENCIAL` | 1 | A dobás nem viszi el a szín későbbi ütését, például a hosszúsági ütést (♣K1097 / ♣ÁD6: a ♣7). Lapról lapra számolja, mennyit veszít a színe a kint lévő lapok elosztásain, és a legolcsóbbat dobja. A szín ütéseinek számolásában körönként a lehívás és a kiengedés közül a jobbat választja (♠D95 / ♠Á32 a K ellen: előbb kiengedünk, és a D megmarad, így a ♠5 szinte semmit nem ér). Ez a terv foglalásai előtt dönt, az adu marad a végére. Csak színfelvételben működik: szanban a hosszúsági ütéshez beütés is kell, ezt még nem nézi. A védők által kikényszerített dobóhelyet (♦B8, ha a ♦D-t ők hívják) nem számolja. 0 = a régi sorrend. |
| `KIBIC_K_VESZTORE_ADU` | 1 | Ha a védők olyan színt hívnak, amelyből a hosszú adus kezünk üres, és a lopás után elveszhet az adukontroll, a tervező lopás helyett egy valódi vesztő dobását is kipróbálja (a VESZTORE_ADU séma). A lépéskérésnél is így tesz; a szimuláció dönt. Ha a dobást választja, a szín további hívásaira is vesztőt dob, amíg az adukontroll veszélyben van. 0 = kikapcsolva. |

## Kimagasítás vesztőcserével, dobóhely, gyenge terv (2026-12-03)

| Változó | Alap | Jelentés |
|---|---|---|
| `KIBIC_K_VESZTOCSERE_KIMAGASITAS` | 1 | Két új forrás (séma). **Kimagasítás vesztőcserével:** a partner olyan lappal hív, amely kikergeti a kint lévő felső lapot (♦B10 a ♦D ellen). A színből üres adus kéz közben valódi vesztőt dob, utána a magas lapra is. **Dobóhely:** ha a védők hívják a színt (rövidítenek), az adus kéz nem lop, hanem vesztőt dob, a partner a kísérőjét teszi, és a felső lap kiesése után a dobóhelyre is vesztő megy (♦B8 a ♦D ellen). Amíg a dobóhely nem magas, az egység vár. 0 = a végrehajtó nem dob a lopás helyett (a sémák a sématárban maradnak). |
| `KIBIC_K_GYENGE_TERV` | 1 | Gyenge tervnél minden új ütés elején újratervez, ütésenként legfeljebb egyszer. Gyenge a terv, ha az esélye `KIBIC_GYENGE_TERV_ESELY` (0,70) alatt van, vagy legalább `KIBIC_GYENGE_TERV_RES`-sel (0,25) elmarad a mindent látó felvevő esélyétől. Az újratervezés a lépéskérés határidején belül fut. |
| `KIBIC_K_GYENGE_ELAGAZAS` | 1 | A gyenge terv (GYENGE_TERV) sem tervez újra minden ütésben: amíg a terv „fonalasan” megy (a saját hívásaink követik egymást), marad; újratervezés csak elágazási ponton, ha a terv készülte óta egy ütést a védők vittek. A váratlan események (kimutatás, eltérés, dobóhely) ettől függetlenül újraterveznek. 0: minden új ütés elején (a régi). |
| `KIBIC_K_KIUTES_DONTES` | 1 | A kiaduzás döntési pont: ha mi hívunk, és a kiaduzás kiadná az ütést (kint van a mieinknél magasabb adu), a lépéskérés 60 sorsolt világon összeveti a kiaduzást most és később (a terv folytatásával, a felvétel céljával, a terv sorrendváltozatai nélkül); a felvétel teljesítése dönt, legalább 2 világ különbséggel, különben a terv szabályai. A döntési pontban új terv készül, ha a terv egy része lezárult, vagy a védők vittek egy ütést. |
| `KIBIC_K_DOBAS_ELEMZES` | 1 | Ha a kéz a hívott színből üres, a dobás lapját a dobás szabálya (DOBAS_POTENCIAL) adja, nem a lapok szimulációja. A szimuláció csak azt méri, jobb-e lopni. 20 világon egy-két világ különbsége zaj (a 38. táblán így ment el a ♣7 a ♠4 helyett). 0 = a régi működés: minden lapot kipróbál. |
| `KIBIC_K_DOBOHELY_UJRATERV` | 1 | Lépéskérésnél újratervezés, ha a védő hívásával most születik meg a dobóhely (DOBOHELY_VARAS: az utolsó M feletti lapra, vagy M alatti hívásra, ha a partner a negyedik kéz; legalább két valódi vesztővel), és a terv még nem számol vele. |
| `KIBIC_K_LAPOK_PROBAJA` | 0 | A hívásra tett lapnál (HIVASRA_TETT_LAP) a lapváltozatokat (kis lap, kép) is szimulációval próbálja ki. Alapból ki van kapcsolva: a hozzátett lapot a terv (a sémák változatai) adja, nem a lapok szimulációja, mert kevés világon a különbség zaj. |
| `KIBIC_K_KONTROLL_MEGTARTAS` | 1 | Kontrollmegtartás: ha a legjobb terv egy színben a felső lapot hívja le előbb (felső előbb, ejtés), és az egyszerű szöktetéses párja legfeljebb `KIBIC_KONTROLL_TUR` (0,03) eséllyel rosszabb, a szöktetéses terv nyer. Feltétel (első közelítés): a magas lap később lehívható legyen, ezt most az jelzi, hogy a két kezünkben együtt legalább két lap van a színből. A misfites esetek finomítása később jön. |
| `KIBIC_K_DONTO_SZAKASZ` | 1 | Döntő szakasz: a legjobb `KIBIC_DONTO_DB` (4) jelölt további világokat kap, legalább `KIBIC_DONTO_MIN` (100), legfeljebb `KIBIC_DONTO_MAX` (300) világig, `KIBIC_DONTO_BLOKK` (40) világos blokkokban. Mindegyik jelölt ugyanazokon a világokon fut, és párosított összevetés dönt: a vezető akkor különül el egy jelölttől, ha nyert − vesztett ≥ 2·√(nyert + vesztett) + 1 azokon a világokon, ahol a kettő eredménye eltér. Ha nem különülnek el, a döntetlen-szabályok döntenek (pl. a kontrollmegtartás). A szakasz a tervezés időkeretén belül fut, és ha az elfogy, a meglévő világszámmal ér véget. Kevés világon (`KIBIC_DONTO_MIN` alatt) a döntetlen nem számít. |
| `KIBIC_K_DOBAS_A_KIUTES_ELOTT` | 1 | A kint lévő felső adu kiütése (vesztő aduval) kiadja a hívást, és a védő lehívja a nyerőjét. Ha a terv következő köre egy magas lap, amelyre a másik kezünk vesztőt dob (dobóhely, vesztőcsere), és egyik védő sem mutatott színhiányt abban a színben, a dobás jön előbb, a kiütés utána (a 41. tábla: ♥9 helyett ♣ átmenet, a ♦B-re ♠ vesztő). |
| `KIBIC_K_VESZTO_A_KIUTES_ELOTT` | 1 | Ha már csak magas adu van kint (mind nagyobb a mieinknél), de a kiadása a többi vesztővel együtt nem fér bele a kiadási keretbe, az aduzás vár: előbb a többi (nem-adu) vesztőtől szabadulunk meg, a kiütés a terv többi köre után jön. |
| `KIBIC_K_MAGAS_ADU_PRIORITAS` | 1 | A VESZTO_A_KIUTES_ELOTT prioritása: ha a kint lévő magas aduk + a BIZTOSAN kiadó ütések (vesztők, amelyekkel szemben nincs kontrollunk) száma nagyobb a keretnél, az aduzás akkor is vár (előbb a vesztőktől szabadulunk), ha a védő rosszkor lopva elvághatná a két kezet. 0: az elvágás veszélye mindig a kiütést hozza előre. |
| `KIBIC_K_LOPHATO_NYERO` | 1 | Az ellopható nyerő (kint adu, egy adut tartható védő a színből üres vagy nagy valószínűséggel üres, és nem tudjuk felüllopni) vesztő: beszámít a biztos kiadók közé, a dobás elsőként ezt választja. A VESZTO_A_KIUTES_ELOTT akkor is él, ha a kint lévő aduk közül csak egy magasabb a mieinknél; ilyenkor az adu színében játszó egységek is várnak. Az átmenet lopással drága, ha a lopó kéz után jövő védő felüllophat. 0: a régi viselkedés. |
| `KIBIC_K_LOPASOS_ATMENET` | 1 | A színenkénti elemző átmenetei közé a lopásos átmenet is beszámít: a kéz egy mellékszínből üres, van adója, és a védőknél van abból a színből (kezenként legfeljebb egy, csak a rövidebb adus kézben: a hosszú adus kéz lopása az adukontrollt rontja). Az 54. táblán így lett jelölt a „♦K-t kiadjuk, a ♦D-re pikket dobunk” (eddig az elemző 0%-ot adott rá). |
| `KIBIC_K_KIMAGASITAS_KIKERGETESSEL` | 1 | Ha a végrehajtó ütést ad ki egy színben, és a védőknél a legfelső lapunk fölött van lap, a kikergető lappal (a védők többi lapjánál nagyobb legkisebb lapunkkal) adja ki, nem kicsivel — ha a kikergetés után marad a terv által az adott színben várt számú kimagasított lap (a színt kezelő egység még hiányzó ütései; egység nélkül 1); a cél a kimagasítással szerzett plusz ütés. Az 56. táblán a ♦D a ♦4 helyett (kint a magas adu: a kicsi után a védő lehívta volna, mielőtt a káró kimagasodik). |
| `KIBIC_K_CELCSOKKENTES` | 1 | Ha a lépéskérésnél egyik terv sem teljesít, a terv eggyel kisebb céllal készül (egy bukással), legfeljebb `KIBIC_CEL_LENT_MAX` (3) lépcsőig, amíg az idő engedi (egy lépcsőhöz legalább `KIBIC_CEL_LENT_MIN_S` = 4 s); a terv szabályai így is érvényesek. A régi lejátszó csak akkor dönt, ha így sincs terv. A válaszban: `plan.target_tricks`, `plan.undertricks_accepted`. |
| `KIBIC_K_VISSZALEPES_MERES` | 1 | A visszalépést a szimuláció igazolja: mindig az eredeti céllal tervez (a korábbi visszalépés nem öröklődik); ha a legjobb terv esélye `KIBIC_VISSZALEPES_KUSZOB` (0,5) alatt van, a csökkentett célú tervek is értékelődnek, és a várható pontérték (a világonkénti ütésszámokból, a beliállással) dönt; egyenlőségnél a csökkentett cél, ha az eredetire egyik terv sem teljesít. 0: a régi szabály (csak 0%-nál lép vissza, és a visszalépés öröklődik). |
| `KIBIC_K_BIZONYTALAN_ALLAPOT` | 1 | A bizonytalan helyzet közös definíciója. **Lehetetlen:** a DD-felső határ (a mindent látó felvevő esélye a sorsolt világokon) ≤ `KIBIC_LEHETETLEN_KUSZOB` (0,05) → célcsökkentés, a várható pontérték dönt. **Nagy rés:** DD-felső határ − a legjobb terv esélye ≥ `KIBIC_GYENGE_TERV_RES` (0,25) → újratervezés elágazási ponton. A régi 50%-os (`KIBIC_VISSZALEPES_KUSZOB`) és 70%-os (`KIBIC_GYENGE_TERV_ESELY`) küszöb csak 0 mellett él. |
| `KIBIC_K_ELOKESZITHETO_TERVEK` | 1 | Nagy résnél, ha mi hívunk: a hívható lapok csoportjaira (színenként a legmagasabb — saját ütés, ha nyerő — és a legkisebb — kiadás) a maradék helyzetre tervez (`KIBIC_ELOKESZITES_TERV`, 4 terv csoportonként), és `KIBIC_ELOKESZITES_VILAG` (40) világon értékel. A csoport értéke a legjobb terve (a naplóban mellette az unió). A legjobb csoport lapja és terve megy, ha a mostani tervnél legalább 2 világgal jobb. |
| `KIBIC_K_ELOKESZITES_PAROS` | 1 | Az előkészíthető tervek legjobb csoportja csak akkor győz, ha ugyanazokon a világokon párosítva elkülönül a mostani tervtől (nyert − vesztett ≥ 2·√(nyert + vesztett) + 1, mint a döntő szakaszban); az alap a mostani terv és a terv lapjával kezdődő csoport legjobbja közül a nagyobb. A csoport legjobbja több terv maximuma: kis különbség zaj (a 49. tábla tesztje: ♥8 26/40 a mostani 21/40-dal szemben nem elég). |
| `KIBIC_K_ELIM_TARTALEK` | 1 | Helyes sorrend (esélyek kombinálása): a bedobás (elimináció + kiadás) akkor is jelölt, ha a védőnek marad olyan színe, amelynek a hívása nem ad biztosan ütést (tartalékszín). A tartalékszín kezelése (pl. színkezelés) vár a bedobás végéig, és utána is megy: ha a védő dob-lopot ad vagy a színt nyitja, az nekünk jó; ha nem, a színkezelés még megvan (fordítva nem működik). A 67. tábla 3. ütésében így a ♦ elimináció és a ♥K kiadása jön a ♣ előtt (72% → 87%). 0: a régi feltétel (minden maradó szín kényszerszín). |
| `KIBIC_K_ELIM_LOPASSAL` | 1 | A bedobás saját köreiben lopással is eliminál: az egyik kezünk a színben csak nyerőket tart (vagy üres), a másik maradékát ez a kéz lopja, ha az adója a kiaduzás (a kint lévő aduk fele, felfelé kerekítve) és a lopások után is legalább `KIBIC_ELIM_LOP_MARAD` (1) — a dob-lophoz. 0: lopva csak egy külön lopó egység eliminál. |
| `KIBIC_K_DOBAS_KONTROLL` | 1 | A vesztőcsere dobott színének választása (LEGHASZNOSABB_DOBAS) előbb abból a színből dob, amelyben nincs kontrollunk (biztos kiadás: a kint lévő legnagyobb lap a mieink fölött) — ha a hívást kiadjuk, a védő azonnal lehívná; a kontrollos szín vesztője (tempóvesztő) várhat. A kontroll nélküli szín dobása mindig jelölt marad (akkor is, ha egy esélyes egység, pl. szöktetés kezelné a színt), a szimuláció dönt. A 69. tábla: a pikkekre a ♦10, nem a ♣5. |
| `KIBIC_K_ELIM_DOBASSAL` | 1 | A vesztőcsere és a bedobás együtt: ha a vesztőcsere a bedobó színből dob, az egyik kezünk kiürül — ez elimináció, nem ütközés (a másik kéz lapja a bedobó kiadás). A vesztőcsere színét is eliminálja (a nyerőkre a rövidebb kéz követ, aztán dob). |
| `KIBIC_K_ADU_KERET_TERV` | 1 | Az aduszín kiadási kerete (ADU_IGENY) tervenként: a többi szín biztos kiadásaiból levonja a terv mellékszín-egységeinek hozamát (dobás, lopás, bedobás; színenként legfeljebb a szín vesztőinek számáig, a felmérés szerint) — így a biztos aduvesztő (a 69./72. táblán a ♥D) belefér a keretbe. Csak ha a várható aduvesztő legfeljebb `KIBIC_ADU_KERET_MAX` (1,0); több aduvesztőnél az aduszín kezelése kell. |
| `KIBIC_K_DEBLOKK_ALA` | 1 | A lehívandó lap a másik kezünkben van, és a hívó kézben az egység egy nagyobb lehívandó lapja: azt hívjuk, és a partner a sajátját alá teszi (♠ÁDB / ♠K8: az ♠Á-ra a ♠K) — nem kell átmenet a rövid kézbe. |
| `KIBIC_K_IMPASSZ_OKAFOGYOTT` | 1 | Az impassz / szöktetés köre elmarad, ha a figura, amely mellett játszanánk, már lement: a lapunk a színben a legnagyobb, biztos ütés; az egység sikerült, a hívó kéz kis lapjának foglalása megszűnik. A 89. tábla (3♠): az ♣Á már lement, mégis a ♣K felé „szöktetett”, a ♣8-at foglalta, és a lopásra a ♣D-t tette. |
| `KIBIC_K_DOBAS_SORREND` | 1 | Ha a védőknek biztos adu ütésük van (a kint lévő adu a mieinknél nagyobb), és több vesztőcseréből dobunk: előbb a közös mag (a vesztőcserék azon körei, amelyekre a dobó kéz még színt ad), aztán az a dobási kör, amelyben az adu birtokosa még színt ad; amelyikben kifogyhatott, az marad utoljára — ha ott lop, az úgyis az ő ütése, a dobás megvan (vesztőre vesztő). FS01 8. tábla, 6♠: ♠AJ7652 ♥D5 ♦DB2 ♣K2 / ♠K83 ♥KT ♦ÁK64 ♣ÁD74, Északnál a ♠D: a 2-2 kör után a 3. káró; ha a káró 3-3, a 3. treff, ha 4-2 (a 4. Északnál), a 4. káró. |
| `KIBIC_K_HOSSZU_LOP_FELTETEL` | 1 | A „nem lop a hosszú adus kézben” (`HOSSZU_LOP`) pontosítva (a 96. tábla): második kézben a hosszú adus kéz csak akkor dob lopás helyett, ha (1) a lopás rövidít: utána A − K < F (A: a kéz aduinak száma, K: a kint lévőké, F: ahányszor az ellenvonal a teljesítésig még hívásba jut — adukiadóink és biztos kiadóink, mindegyik újabb lopásra kényszeríthet); (2) van még keretünk; (3) van valódi vesztőnk (a terv más úton — lopás a rövid adus kézben, vesztőcsere — nem viszi el): azt dobja. Különben lop. `0`: a régi feltétel. |
| `KIBIC_K_MAGAS_LOPAS_LEGNAGYOBB` | 1 | Ha a mögöttünk ülő védő felüllophat (`MAGAS_LOPAS`), a lehető legnagyobb aduval lopunk, amely még nem ad a védőknek plusz adu ütést (eddig: éppen a kint lévők fölé); ilyenkor az adukezelés (`ADU_LOPO_LAP`) nem írja felül. A 96. tábla: ♦10-re ♠Á (Dél a ♦Á, kis káró után üres). |
| `KIBIC_K_TERV_LAP_NULLAN` | 0 | Ha egyik terv sem teljesít a sorsolt világokon, de a felvétel nem lehetetlen (DD-felső határ > `KIBIC_LEHETETLEN_KUSZOB`), a legtöbb ütést hozó terv lapja megy, a terv szabályaival — nem a tartalék lejátszóé. Alapból ki (a szerkesztő, 2026-12-07: ez a helyzet sémahiányt jelez, lásd `KIBIC_SEMAHIANY_KUSZOB`). |
| `KIBIC_SEMAHIANY_KUSZOB` | 0.05 | Sémahiány jelzése: ha egyik terv sem teljesít, de a mindent látó felvevő a világok legalább ennyi részében igen, a válaszban `plan.coverage_gap: true` és `meta.kibic.coverage_gap` (DD-felső határ, a legjobb terv neve és átlagos ütésszáma, a cél), a summary „SEMAHIANY:”-nyal kezdődik — az átjáró naplójában kereshető. |
| `KIBIC_K_KIADAS_ELOTTI_FELULVIZSGALAT` | 1 | Ha mi hívunk, és a terv lapja biztosan kiadja az ütést (a színben a kint lévő legnagyobb lap a két kezünk minden lapjánál nagyobb, és a partner sem lophat — kiadás, kikergetés, a kint lévő magas adu üt), előtte ütésenként egyszer terv-felülvizsgálat: új terv a mostani helyzetből, a régi marad, ha az új nem érezhetően jobb. Így a halasztás (előbb a dobás a vesztőre, aztán a kiadás) a tárolt terv mellett is érvényesül. A 72. tábla 4. ütése: a ♦10 helyett ♠K. |
| `KIBIC_K_BIZTOS_ADUVESZTO` | 1 | A helyzetfelmérés és a színelemző a kimutatott színhiányt figyelembe veszi: ha egy védő egy színből már nem követett, a szín kint lévő lapjai mind a másik védőnél vannak. A 69./73. táblán a 3-0-s adu után a ♥D biztos vesztő (a felmérés eddig 0,48-at mondott, a „♥ 5 ütés, 0 vesztés” kezelés 52%-ot) — így a többi szín nem kap kiadási keretet. |
| (séma) FIGURAPAR_IMPASSZ_LOPIMPASSZ | – | Új séma (technikak.yaml), ágas körökkel: kicsi a ♦Á10 felé; ha nem jön figura, a ♦10 üt (ág „nem”: az ász lehívása, a dobóhelyre a másik vesztő); ha jön, az ász üti (ág „fed”): a dobóhelyre a szín maradék lapja megy, aztán lopimpassz. A 73. tábla mindhárom ágán 12 ütés. |
| (séma) LOPIMPASSZ | – | Új séma: L üres a színben (vagy egyetlen lapja a „nagy” lap), van adója; H a hiányzó figura alatti sorozat tetejét hívja — fedésre L lop, különben vesztőt dob. Előtte a nagy lap(ok) (ÁDBT a K ellen, KBT98 a D ellen). |
| (séma) BESZORITAS | – | Új séma (2026-12-08, a 90. tábla, 3♠): egyszerű beszorítás egy védő ellen. Akkor jelölt, ha a hátralévő ütések (majdnem) mind kellenek; SZ-ben egylapos fenyegetés (V: egy kint lévő lap, F nagyobb nála), egy másik (nem adu) színben hosszú fenyegetés (a hosszabb kezünk hosszabb, mint a kint lévő lapok száma). Körök: F fölötti lapjaink (pl. ♥Á), aztán a többi szín biztos nyerői (a záró lapok, tipikusan az aduk); a fenyegetések és a hosszú szín lapjai foglaltak. Siker: F és a hosszú szín fogása ugyanannál a védőnél. |
| (séma) BESZORITAS_KIADASSAL | – | A BESZORITAS változata (2026-12-08): a számolás helyreállítása. Ha a hátralévőkből pontosan egy ütést kiadhatunk, előbb egy harmadik szín (nem adu, nem fenyegetés, minden lapunk vesztő) vesztőjét adjuk ki — a védő fölösleges lapja is eltűnik —, aztán a beszorítás körei. |
| (séma) VETKOZTETO_BESZORITAS | – | Új séma (2026-12-08, a 91. tábla): kétszínű beszorítás kényszerhívásba. Egylapos fenyegetés (♥D a ♥K ellen) + egy szín, amelyben a védő a hosszú kezünkkel egyforma hosszú (♣D / ♣K52 a ♣1076 ellen). Két vesztőnk van, egyiket sem adhatjuk ki veszély nélkül. A záró lapok (az aduk) után a „szamol” kör a védő dobásaiból választ ágat: 0 — V lehívása; 1 — a rövid kéz lapja, a partner kicsit tesz, aztán V kiadása (bedobás); 2 — a rövid kéz lapját a partner átüti. Új körfajták: `szamol` (ág a kint maradt lapok száma szerint), `parlap` (a hívásra a partner megadott lapja). Kapcsoló: `KIBIC_K_VETKOZTETO`. |
| `KIBIC_K_TERV_ELFOGYOTT` | 1 | Ha a terv minden egysége lezárult, de több ütés kell, mint ahány biztos nyerőnk van, vagy a hátralévők (majdnem) mind kellenek és van alkalmazható beszorítás-séma, az új ütés elején újratervezés (a 91. táblán a régi terv „begyűjtése” a ♣D-t hívta). |
| `KIBIC_K_BEGYUJTES_TERV` | 1 | Ha a terítés-modul (`motor/terites.py`) biztos begyűjtési sort talál, amely a vállalást eléri, a felvevő és az asztal laponként ezt a sort játssza (hívás és a partner lapja is, pl. deblokkoló dobás), terítést ajánl (a `/play` alakjában: `meta.kibic.rule = TERITES`, `meta.kibic.claim`, `confidence` 1,0), és semmilyen más szabály (újratervezés, felülvizsgálat, sorrend-szabályok) nem szól közbe; a begyűjtés lapja nem „eltérés a tervtől”. Ha a sor végigment és a terítés a többit átadja, a hátralévő ütésekben sincs újratervezés (a tárolt terv lapja, ha nem szabályos, a legkisebb). A 95. tábla kétlapos végállása: ♥D (az asztal egy treffet dob), aztán ♣D a ♣K-ra. |
| (kivétel) KIADAS_ELOTTI_FELULVIZSGALAT | – | 2026-12-09, a 93. tábla: a szándékos kiadás (a bedobás / beszorítás sémáinak kiadó köre, vagy egy megfigyeléssel eldőlt ág kiadása) előtt nincs felülvizsgálat — az új terv a félig lejátszott sémát már nem ismerné fel (♥D helyett ♦7 ment, a bukás). |
| `KIBIC_K_ATMENET_MEGORZES` | 1 | Az egyenértékű lapok (a színben köztük nincs kint lévő, sem a folyó ütésben lement lap) közül az megy, amelyik után a két kezünk nem nyerő lapjai között mindkét irányban a legtöbb átmenet marad. ♥B9764 / ♥Á53, kint ♥D10: a ♥6, nem a ♥4 (a ♥4 a híd az asztal ♥5-éhez). |
| `KIBIC_K_ERTEK_ALAPU_CEL` | 1 | A terv célját a várható érték választja, a versenyforma (`game.scoring`) szerint; ha nincs, IMP. A mérce világonként a pontos teljesítéshez viszonyított eredmény: IMP-ben imp(pontszám − a pontos teljesítés pontszáma) (4♥ nem beliben: szűr +1, egy bukás −10), MP-ben a többlet / hiányzó ütések száma. A viszonyítás alatti rész `KIBIC_ERTEK_KOCKAZAT_IMP` / `KIBIC_ERTEK_KOCKAZAT_MP` (1,0) szorzóval számít (nagyobb: óvatosabb). Ha a legjobb terv esélye legalább `KIBIC_SZUR_KUSZOB_IMP` (0,90) / `KIBIC_SZUR_KUSZOB_MP` (0,50), a tervező eggyel nagyobb céllal is tervez (legfeljebb `KIBIC_SZUR_MAX` = 2 lépcső, ha legalább `KIBIC_SZUR_MIN_S` = 3 s maradt). Az új cél akkor megy, ha ugyanazokon a világokon többet ér; ha valamelyik világban kevesebb ütést hoz (kockázatos), legalább `KIBIC_ERTEK_MIN_TOBBLET` (2) egységgel (IMP, ill. ütés, a világok összegén). A célcsökkentés (VISSZALEPES_MERES) is ezzel a mércével dönt. A válaszban: `plan.target_tricks`, `plan.overtricks_sought`. 0: csak a teljesítés esélye számít, a célcsökkentés a várható pontértékkel. |
| `KIBIC_FELULLOPAS_KUSZOB` | 0.50 | MAGAS_LOPAS (b): a mögöttünk ülő védő ennyi eséllyel üres a színben (a licit és az indulás szerint sorsolt világokból, ennek híján lapszámolásból) — magasan lopunk, és a partner nyerőjére sem dobunk. |
| `KIBIC_K_ADU_LEALLAS_KERET` | 0 | Az ADU_LEALLAS régi feltétele („a kint lévő aduk a többi vesztővel együtt beleférnek a keretbe”). 2026-12-04 óta nem része a szabálynak; bekapcsolva visszahozza (összevetéshez). |
| `KIBIC_ELVAGAS_KUSZOB` | 0.10 | ADU_LEALLAS: a két kéz elvágása akkor fenyeget, ha a magas adus védő legalább ekkora eséllyel ellophatja az utolsó átmenetet (a lapszámolásból, hipergeometrikusan). |

## Aduvesztő-osztályok, a feltételes forrás előzetes esélye (2026-12-10)

A szerkesztő javaslata (a 101. tábla, 3♥): a terv első szorzója az, hány aduvesztőnk lesz; ettől
függ, hány forrás kell még a mellékszínekből.

| Változó | Alap | Mire |
|---|---|---|
| `KIBIC_K_ELOZETES` | 1 | A séma `elozetes` kulcsa (technikak.yaml): a feltételes forrás becsült esélye a terv előzetes esélyében; az ilyen egység nem „biztos”. A KVAZI_NAGY_LAP-é 0,25 (a védőknek kell hívniuk a színt, és a nagy lap helyét el kell találnunk) — eddig 100%-nak számított, és minden jelölt tervbe bekerült. |
| `KIBIC_K_ADU_OSZTALY` | 1 | A jelöltek előzetes esélye aduvesztő-osztályonként: az aduszín alapkezelése (csak a biztos aduvesztők kerete) j vesztőt ad P(j) eséllyel (az elemző a tartásokon végigjátssza); j-nél r_j = ⌈mellékszín-vesztők + j − megengedett − 0,25⌉ forrás kell még; a terv esélye Σ P(j)·P(a mellékszín-egységek hozama ≥ r_j). Ha valamelyik osztályban kevesebb forrás is elég (akár semmi), az ennyit hozó tervek is jelöltek. A szimulációba osztályonként a legjobb kiegészítések is bejutnak. A játékterv-nézet mutatja az eloszlást és tervenként az osztályonkénti esélyt. |
| `KIBIC_ADU_OSZTALY_MIN` | 0.05 | ennél ritkább aduvesztő-osztály nem számít |

## A tervfájl időmérése, egy tervezés partinként (2026-12-10, a 107. tábla)

- **TERVEZES_FOLYIK** — a parti tervezése egyszerre egy szálon fut. Ha a `/step` háttérben
  tervez, és a tartaléka (a `/play` tervműhelyes útja, `KIBIC_PLAY_TERVMUHELY`) is a
  tervműhelyhez fordulna, az nem kezd mellette egy második tervezést (a régi lejátszó dönt);
  a következő `/step` és a `/plan` megvárja a futót (a `/plan` a kész tervet adja vissza).
  Eddig a 107. táblán a ♦K-nál két tervezés futott egyszerre (13 és 4 világgal), és a JSON és
  a HTML más-más tervezésből maradt meg.
- **IDOMERES** — a tervfájlban (`KIBIC_TERVMUHELY_TAR`):
  - a `tortenet` bejegyzései: új tervnél `tervezes_s` (a tervezés ideje) és `vilag`; minden
    bejegyzésnél `lepes_s` (a lépés eddigi ideje) és `reszek`: a mért részek ideje (s) —
    `tervezes`, `jeloltek`, `vilagok`, `szimulacio`, `lapdontes` (HIVASRA_TETT_LAP),
    `terv_ellenorzes`, `elokeszitheto`, `vegrehajto`, `tartalek`. A részek egymásba
    ágyazódnak: a `tervezes` a `jeloltek`-et, a `szimulacio`-t stb. is tartalmazza.
  - `lepesek`: lépésenként (a `/step` kérései) az idő, a lap sorszáma, ki jön, a megadott lap,
    a forrás (`model` / `fallback`), az összegzés, újratervezésnél az oka, és ugyanígy
    `lepes_s` és `reszek`. Legfeljebb `KIBIC_LEPES_NAPLO_MAX` (120) bejegyzés.

- **ZAR_ROVID** (2026-12-11, a 108. tábla) — a tervfájl zárja alatt csak az írás fut (a
  játékterv-nézet és a régi terv beolvasása előtte, zár nélkül), és a `lepesek` napló külön
  szálon íródik: a háttérben végző tervezés miatt a lépéskérés válasza nem várhat (a 108.
  táblán a ♦K-nál 244 s — a #162 hibája).

## A védő hívására tett lap: egy döntés a két kezünkre (2026-12-11, a 108. tábla)

| Változó | Alap | Mire |
|---|---|---|
| `KIBIC_K_HIVASRA_EGYUTT` | 1 | A szerkesztő: „a két kezünk lapjáról egyszerre döntsön — csak így lehet jó”. A HIVASRA_TETT_LAP döntése (a tervezéskor vagy az ütés első lapunknál) a folyó ütés minden még nem tett kezünkre szól; a második kezünknél nem fut újra. Eddig a 108. táblán a ♦K-ra a tervkérés 15 s-ot, Nyugat lapja 47 s-ot, Kelet lapja még 40 s-ot számolt ugyanarról az ütésről. |

## A jelöltek lapjainak védelme a dobásnál (2026-12-11, a 107/108. tábla)

| Változó | Alap | Mire |
|---|---|---|
| `KIBIC_K_JELOLT_VEDES` | 1 | A szerkesztő: a tervek csak az esélyük szerint rangsorolódnak, a választott sem elsőbbségi. Dobásnál (a nyerők és az adu után) az a lap megy, amelynek eldobása után a legjobb ép jelölt terv esélye a legnagyobb. Egy jelölt ép, ha a sémaegységei szerepeinek lapjai megvannak (pl. a kvázi nagy lap és a kísérője, a szöktetés figurája és kísérője), és az elemzős színkezelései színében a lap nem kell (a szín nem veszít ütést nélküle — DOBAS_POTENCIAL). A jelöltek: a terv lejátszott jelöltjei (legalább `KIBIC_JELOLT_VEDES_MIN_N` = 20 világon). |
| `KIBIC_K_JELOLT_EGYSEG` | 1 | Minden alkalmazható sémaegység (séma + szín) legjobb előzetes esélyű terve a szimulációba is bejut (legfeljebb `KIBIC_JELOLT_EGYSEG_MAX` = 4 plusz jelölt) — a 108. táblán a 19. lapnál a kvázi nagy lapos terv (előzetes esély 25%) ki sem került a lejátszásra, így a ♦6 és egy kis pikk eldobását nem lehetett összevetni. |

## A védő visszahívásai: a kiadás előtti dobás (2026-12-11, a 108. tábla)

| Változó | Alap | Mire |
|---|---|---|
| `KIBIC_K_VEDOHIVAS_AGAK` | 1 | A szerkesztő: ha tudjuk, hogy kiadjuk az ütést, és melyik védő üti, minden visszahívására legyen válaszunk; a kiadás előtti dobást eszerint kell beárazni. Ha a folyó ütésben a soron lévő kezünk után már csak egy védő jön, aki biztosan üt (a hívott szín minden kint lévő lapja nála van), és nekünk dobnunk kell: sorok a dobásaink, oszlopok a védő visszahívásai (az adu is); egy cella: ha a védő ezt a színt hívja (a nekünk legrosszabb lapját), a sorsolt világok hány százalékában teljesíthető még a szerződés (DD). A hívás valószínűsége: a világok hány százalékában ez a védő legjobb hívása. Ha van ingyenes dobás (egyik visszahívás esélyét sem rontja), az megy; ha nincs, a legnagyobb Σ P(hívás)·cella. Egyenlőségnél az a lap, amelynek a színe a legkevesebbet veszít nélküle (DOBAS_POTENCIAL — a DD mindent lát, a színkezelés nem). A táblázat a lépés indoklásában és a tervfájl `tortenet`-ében. |
| `KIBIC_AGAK_VILAG` | 40 | ennyi sorsolt világon |
| `KIBIC_AGAK_TURES` | 0.03 | ennyi eltérés a cellában még „ugyanannyi” |

## A sémák megőrzése a dobásnál (2026-12-11, a 110. tábla)

| Változó | Alap | Mire |
|---|---|---|
| `KIBIC_K_SEMA_MEGORZES` | 1 | A szerkesztő: „olyan dobást választanék, amely nem jár séma-feladással; ha nincs ilyen, a legkisebb rosszat”. A JELOLT_VEDES („a legjobb megmaradó terv”) helyett: a dobás ára (1) a feladott sémák ára — egy séma elvész, ha a lap a szerepének lapja (a kvázi nagy lap és kísérője, a szöktetés figurája és kísérője), vagy ha a séma színében a kéz kevesebb lappal maradna, mint ahány köre van (a ♣ ejtés: ♣Á, D, K, 10 — a 4. treff is kell); ára a legjobb rá épülő jelölt terv esélye; (2) az elemzős színkezelés nem vész el, csak gyengül: a szín várható ütésvesztesége (DOBAS_POTENCIAL). Előbb a kisebb (1), aztán a kisebb (2), aztán a szokásos sorrend. A 110. táblán a ♥D-re: ♠4/♠5 (0; 0,26), ♦8 (a kvázi nagy lap: 0,70), ♣7 (a ♣ ejtés: 1,75) → ♠5 (eddig a ♦8). Elágazásnál (VEDOHIVAS_AGAK) a védőhívás-táblázat dönt. |
| (pontosítás) SEMA_KISERO | – | 2026-12-11, a 111. tábla: a séma a kéz lapjaiból a színben annyit igényel, ahány szereplapja volt (a már lejátszottakat is), és ahány köre van; a kísérő kis lap pótolható (a ♦6 a ♦K alá ment — a ♦8 lett a kvázi nagy lap kísérője, eldobása a sémát adja fel; a szöktetés kísérője, a ♠4 helyett a ♠5 is jó), a pótolhatatlan szereplap (a kéz minden nem-szereplapjánál nagyobb: a figura, a kvázi nagy lap, az ejtés ♣10-e) nem dobható ingyen. |
| `KIBIC_K_SEMA_LAP_VEDES` | 1 | A szerkesztő, 2026-12-11, a 112. tábla: a terv élő egységének lapja (a kimagasodott kvázi nagy lap, a dobóhely) nem dobható el elsőként azért, mert a LOPHATO_NYERO szerint ellopható: ha belelopnak, a dobás a lopás alatt is megtörténik. Védett, amíg (1) elérhető (a partner hívhatja a színét, vagy a kéznek van beütése: nyerő egy olyan színben, amelyből a partnernek van lapja, vagy adu, és a partner hívhat olyan színt, amelyből a kéz üres), és (2) van másik dobás, amely legfeljebb egy ütésbe kerül (az adu és a nyerő egy, a többi a színe várható vesztesége). A 112. táblán a terv „kiaduzás → ♦ vesztőcsere (dobás: ♠) → ♣ ejtés” volt, a ♦B a ♦ egység lapja; a ♥B-re eddig a ♦B ment, most egy kis treff (DD: 9 ütés; a ♦B dobásával 8). 0: a régi viselkedés. |
| `KIBIC_K_MAGAS_ADU_ELOBB` | 1 | A szerkesztő, 2026-12-11, a 113. tábla: „a nyerők begyűjtése előtt aduzni kell (különben ellopják)” — a régi elv eddig csak a szakasz nélküli tervben élt, és ott sem, ha az aduszínt élő elemzős egység kezelte (akkor nem volt általános adukör). Most minden tervben: ha a terv következő köre egy mellékszín nyerőjének lehívása (lehívás, begyűjtés, „ha sikerült” kör), és van magas adunk (a kint lévő aduk fölött; vagy a partner magas adujára hívunk), előbb az megy; ha az aduszínt élő egység kezeli, az ő köre, ha az magas adu. Ésszerű keretek: a magas adu a hívást nem adja ki; ha a tervben élő lopásos egység van (asztalfordítás, keresztlopás, lopás a rövid kézben), nem lép közbe — ott a terv ütemezi az adukat (BM A-6 #2, BM A-2 #1); az ADU_LEALLAS megállíthatja; a lépés szimulációs kiaduzás-döntése (KIUTES_DONTES) felülírja. A 113. táblán a ♦ dobóhely ♦B-je (♣6 → ♣K) előtt a ♥B (kint a ♥10 7; Észak, ha üres káróban, a ♥7-tel lopná a ♦B-t). 0: a régi viselkedés. |
| `KIBIC_K_KIUTES_DONTETLEN` | 1 | A szerkesztő, 2026-12-11, a 114. tábla: ha a kiaduzás-döntés (KIUTES_DONTES) szimulációja nem lát érdemi különbséget (kevesebb, mint `KIBIC_TERVMUHELY_UTES_MIN_VILAG` világ), az adu elsőbbsége dönt: a kiaduzás megy előbb, ha a végrehajtó keretei (VESZTO_A_KIUTES_ELOTT) nem várakoztatnak — a védők a kiütött adu után nem hívhatják le a bukó ütést. Ugyanitt javítva: a KIUTES ág a szakaszos tervben (a kiaduzás előtti egységek mellett) és az aduszín élő elemzős kezelése mellett eddig nem talált adukör-jelöltet, és ugyanazt játszotta, mint a HALASZT — a szimuláció ezért mért „nincs különbség”-et; most az adukör jelöltjei (ha az aduszínt egység kezeli, az ő köre). A 114. táblán a 17. lapnál (♥B 9 6 a ♥K 10 ellen): eddig ♠2 (szöktetés; a valódi leosztásban 8 ütés), most ♥B (kiütés; 9 ütés); a szimuláció 49/60 – 50/60. 0: a régi viselkedés (a KIUTES ág javítása megmarad). |
| `KIBIC_K_SZINKEZELES_VEDOHIVASRA` | 1 | A szerkesztő, 2026-12-11/12, a 115. és a 116. tábla: „a színkezelés ne függjön attól, ki hívott”. A színelemző (tervszinkezeles) eddig csak a mi hívásainkat ismerte („a felvevő minden ütés elején bármelyik kezéből hívhat”); most a kör a védő hívásával is indulhat (`Elemzo.vedo_hivas`): a védő lapja megfigyelés, a második és a negyedik kezünk lapja a látott lapokon választott döntés, a védők mindent látnak, a folytatás a szokásos fa. A második kezünk lapját ez dönti el, a cél szerint („k ütés legfeljebb m vesztéssel”): a terv élő színkezelésének célja, ha van; aztán sorban (k, 0), (k, korlátlan) a legtöbb ütéstől lefelé — az első, amelyben a lapok 2%-nál többel különböznek (az 5% alatti cél nem számít). Feltételek: a színt a terv egy élő egysége kezeli (bármilyen sémával; a terven kívüli színben az általános szabályok — MB 4♠, BM A-2 #5); a kiengedés nem kockáztatja a felvételt (különben „üt a nyerővel”). A 115. táblán Észak ♠7-ére Kelet ♠Á32, Nyugat ♠D95: ♠2 (2 ütés legfeljebb 2 vesztéssel: 100%, az ♠Á-val 53%). A 116. táblán Dél kis pikkjére Nyugat ♠D95, Kelet ♠Á2: ♠D (2 ütés vesztés nélkül: 49%; ♠9: 22%, ♠5: 1%) — a kicsi után a ♠K mindig üt, a kimagasodó ♠D-re nincs vesztőnk. A korábbi, mindent látó (DD) változatot ez váltja fel. 0: a régi viselkedés. |
| `KIBIC_K_VEDOHIVAS_ATMENET` | 1 | A szerkesztő, 2026-12-12, a 3. tábla: „NEM LEHET LEKÖZLEKEDNI”. A védő hívására a színelemző (SZINKEZELES_VEDOHIVASRA) eddig korlátlan átmenettel számolt; most a kezek színen kívüli átmeneteivel (`elemzo_atmenetek`, mint a mi hívásunknál), és a kör után az hív tovább, aki vitte. Észak ♣ÁD6, Dél (asztal) ♣K1097, Délnek a ♣K-n kívül nincs átmenete; Nyugat ♣3-at hív: korlátlan átmenettel a ♣6 (4 ütés vesztés nélkül 100%, ♣D 61%) — valójában a ♣K ütése után a ♣ÁD elzárja az asztal ♣10-esét, és a ♦-kezeléshez kellő egyetlen híd is elfogy; az átmenetekkel: ♣D 60%, ♣6 0%. 0: korlátlan átmenet (a régi). |
| `KIBIC_K_FELTETELES_LOPAS` | 1 | A szerkesztő, 2026-12-14, 4U01 #2 (6♦, ♠ÁK7643 / ♠2): a lopásos kimagasítás (LOPASOS_KIMAGASITAS_HOSSZ) lopásainak száma a megfigyeléstől függ — a lopás köre (`amig: kint_tobb`) elmarad, ha a védőknél a színben legfeljebb annyi lap maradt, ahány nyerőnk még van benne. A ♠Á után 3-3-nál egy lopás és egy biztonsági, 4-2-nél kettő, 5-1-nél három. 0: minden tervezett lopás lemegy. |
| `KIBIC_K_ADU_ATMENET` | 1 | A szerkesztő, 2026-12-14, 4U01 #2: ha a hosszabb adus kéz lop (H), és a lopásokhoz a partnerbe (P) kell átmenet, P aduit alulról párosítjuk H nála kisebb aduival (W ♦KJ3 / E ♦ÁD1076 52: ♦3–♦2, ♦J–♦5, ♦K–♦6). (1) A lopáshoz az aduátmenet megy a külső átmenetek előtt, a legkisebb most nyerő partnerlappal, a hozzá rendelt lappal hívva (♦5 a ♦J-hez, nem a ♦2). (2) Magas adut a lopó kézből (ATMENET_ADUKOR) csak akkor és annyit, amennyi az aduátmenetek számát nem csökkenti: a partnernek páron kívüli adu kell (♦KJ3: egy sem; ♦KJ43: egy, a ♦4-gyel). (3) A lopás a párokon kívüli aduval: a legkisebb „elég nagy” (minden kint lévő adunál nagyobb) aduval, ha abból legalább annyi van, ahány lopás hátravan; ha nincs, előbb a legnagyobb nem elég naggyal (a későbbi lopásnál nagyobb a felüllopás kockázata). A 4U01 #2 ♠-kimagasítása (N=2) a sandboxban 0/60 → 51/60. A rövidebb adus kéz lopásainál nem él (BridgeMasters #1: ott minden adu lopás). 0: a régi (a legkisebb aduval lop, a magas aduk a kézből a partner adujait is elviszik). |
| `KIBIC_K_ELELOPAS_KONTROLL` | 1 | A szerkesztő, 2026-12-15, 4T01 #1 (LOPAS_ROVID_ELELOPASSAL): (1) a kontrollszerző kiadás (`amig: nincs_kontroll`) elmarad, ha a színben már van kontrollunk (a legnagyobb kint lévő lap fölötti lapunk, vagy adus kezünk, amely üres benne); (2) az elé-lopás körében a rövid kéz dob, ha a második kéz védő elé-lopott, és lop, ha nem — ekkor a záró lopáskör elmarad. 0: a régi követés. |
| `KIBIC_K_AZONNAL_UT` | 1 | A szerkesztő, 2026-12-15, 4T01 #1: az elé-lopás után, amíg a rövid kéz lopása hátravan, a védők hívására az a kezünk, amelyik biztosan üt, azonnal üt a legkisebb biztos nyerőjével (♦A az asztalon a ♦D helyett) — a védők ne mehessenek át egymáshoz egy újabb elé-lopásért. 0: a régi követés. |
| `KIBIC_K_BEGYUJTES_HALASZTAS` | 1 | A szerkesztő, 2026-12-15, 4E01 #12: a szakaszos tervben a kiaduzás előtti egység `begyujtes` körei (biztos nyerők lehívása) a kiaduzás utánra maradnak, amíg kint adu van — a kikergetés a kiaduzás előtt, a magas és a hosszú lapok utána. Ha adukör nem mehet, a kör a kiaduzás utáni sorban jön. 0: az egység a kiaduzás előtt végig lemegy. |
| `KIBIC_K_KIKERGETO_NYERT` | 1 | A szerkesztő, 2026-12-15, 4E01 #12: a kikergetéses kimagasításban a védők nem ütötték a kikergetőnket (a ♥K-ra kicsi): a következő magas lapunk lesz a kikergető, nem bukik az egység (a hozam ugyanannyi). 0: a nem nyerő magas lapnál az egység kudarc. |
| `KIBIC_K_MAGAS_ADU_CSAK_NYERO` | 1 | A szerkesztő, 2026-12-15, 4E01 #12: a MAGAS_ADU_ELOBB csak nyerő lehívása előtt hoz előre magas adut; a vesztő hívása (kikergető: ♥K az Á ellen) előtt nem. 0: a régi viselkedés. |
| `KIBIC_K_VESZTO_CSOKKENTO_DOBAS` | 1 | A szerkesztő, 2026-12-16, 4E01 #12: dobáskor abból a színből dobunk, ahol a legkevesebb további dobás kell ahhoz, hogy a szín vesztője (a két kezünk együtt, a partner lopásával számolva) eggyel csökkenjen. A ♦7654 a ♦ÁK2 ellen 1 vesztő, két káródobás után 0; a ♣B654 a ♣Á ellen 0 vesztő, amíg az asztalnak van adója — treffet dobni nem csökkent. A pontozásban a „színe nem veszít ütést” előtt. 0: a régi sorrend. |
| `KIBIC_K_KULSO_NYERO_IDOBEN` | 1 | A szerkesztő, 2026-12-16, 4E01 #12: a keresztlopás lopásköre előtt a külső színek biztos nyerőit lehívjuk, amint már nem kellenek sem átmenetnek (a hátralévő lopáskörök sorában a hívó kézbe szükséges átmenetek), sem kontrollnak (amíg kiadás van hátra). Különben egy védő a lopáskörökre eldobja a színét, és ellopja a magas lapunkat. 0: nincs ilyen. |
| `KIBIC_K_LOPAS_HIVAS_FELSO` | 1 | A szerkesztő, 2026-12-16, 4E01 #12: a lopásra hívandó lapok foglalásakor a nagyobbat tartjuk meg (bármelyik lap megfelel a lopásra hívásra): a ♦Á alá a ♦4 megy, nem a ♦B. 0: a régi (a legkisebbek foglaltak). |
| `KIBIC_K_TERV_FA` | 1 | A szerkesztő, 2026-12-13/16 (a fa-leírás 9. pontja, 4E01 #12): a jelölt vonalak lapsorrendjeiből (a tervezés világain) előtagfa: a közös szakaszon egy terv, az első eltérésnél a megfigyelés (ütésenként: ki hívott, milyen színt, ki vitte, ki nem követett) csoportjának döntése választ ágat. A fa csak akkor készül, ha a legjobb vonalnál legalább max(2, `KIBIC_FA_MIN_NYERES` × világ) világgal többet teljesít (legfeljebb `KIBIC_FA_MAX_AG` ág, csoport legalább `KIBIC_FA_MIN_OSZTALY` világ). Átugrás: a megfigyelési csomópontban (mi hívunk, a védők vitték az előző ütést) az elhagyott ágak a mostani állásból (`KIBIC_FA_UGRAS_VILAG` világ); ha valamelyik legalább `KIBIC_FA_UGRAS_KUSZOB`-bal jobb, arra ugrunk. 0: nincs fa. |
| `KIBIC_K_RESZLEGES_KIADUZAS` | 1 | A szerkesztő, 2026-12-16, 4P01 #1: a lopásos tervek változata „részleges kiaduzás (1 adu kint marad)”: a kiaduzás megáll, ha már csak egy védőadu van kint; a szimuláció dönt (a DD-védők visszaaduznak, ha az nekik jobb — adukontroll). 0: nincs ilyen változat. |
| `KIBIC_K_KOMBINALT_FOGLALAS` | 1 | A szerkesztő, 2026-12-16, 4P01 #1: kombinált terv — amíg az egyik lehetőséget próbáljuk, a másik lefoglalt lapjaihoz nem nyúlunk. Ha a színt a terv lopásra tartja (♣ÁB5 a ♣4 ellen: ♣Á-ütés, két kis treff ellopásra, a színben 0 kiadó), a védő hívására üt a nyerő (nincs impassz, kiengedés); a fogadó kéz lopásra foglalt aduja nem átmenet. 0: a régi. |
| `KIBIC_K_NYERO_OSSZEVETES` | 1 | A szerkesztő, 2026-12-16, 4P01 #1: ha a színelemző a védő hívására nem a nyerőt tenné (impassz, kiengedés), a lépésnél a terv szimulációja ugyanazokon a világokon az „üt a nyerővel”-t is lefuttatja; a nyerő megy, ha legalább egy világgal jobb (a későbbi átmenet, a védő visszahívása, a sorrend is benne van). 0: a színelemző lapja. |
| `KIBIC_K_UTKOZO_ALAP` | 1 | A szerkesztő, 2026-12-16, 4E01 #3: az esélyes egység, amely a biztos alap egy egységével ugyanazokat a lapokat használná (az előkészített szöktetés maga hívja le a ♣ÁKD-t, mint a ♣ vesztőcsere), az alap nem ütköző részével is jelölt. 0: csak az alappal nem ütköző esélyes egységek. |
| `KIBIC_K_KERESZT_ATRENDEZES` | 1 | A szerkesztő, 2026-12-17, 4E01 #2: a keresztlopás felváltott lopásköreinek sorrendje a hívástól függ — ha a soron lévő kört a másik kézből kellene hívni, de egy későbbi kör hívója a hívó kéz, az kerül előre (nem „nincs átmenet” kudarc). 0: a körök a séma sorrendjében. |
| `KIBIC_K_MAGAS_KERESZT_LOPO` | 1 | A szerkesztő, 2026-12-17, 4E01 #2 (MAGAS_KERESZTLOPAS): a magas keresztlopásban a legkisebb MAGAS aduval lopunk (a védők nem-kiadó aduinál nagyobbal), a magas aduk a lopásoké (aduhívásra a kicsi megy); a lopott színben a partner nyerőjére valódi vesztőt dobunk (dobás nyerőre); a védő hívott lapjánál kisebb partnerlap nem „üt”. 0: a régi lopó lap és követés. |
| `KIBIC_K_MARADEK_LOPAS` | 1 | A szerkesztő, 2026-12-17, 4A01 #19: a mellékszín kezelése a rövid kéz hosszáig is jelölt (n kör, k ütés, legfeljebb n − k vesztés), és a hosszú kéz maradék lapját a rövid adus kéz lopja (♣ÁD95 / ♣642: három kör egy kiadóval, a negyediket az asztal lopja; 3-3-nál nem kell lopni). A rövid kéz utolsó köre előtt nyerő aduval adukör, ha a lopó kéznek marad adója. 0: csak a teljes színre szóló kezelés. |
| `KIBIC_K_ELEMZO_HIVO` | 1 | A szerkesztő, 2026-12-17, 4A01 #19: a védő hívását abban a kezünkben ütjük, ahonnan a terv következő színkezelése indul (az aduindulást az asztalon, ha a treff az asztalról jön); ha mindkét kéz biztosan üthet, a kezelés esélye dönt a hívás helyével. 0: a kezelés indulókeze csak a már felépített kezelésből. |
| `KIBIC_K_ELOK_ADUKOR` | 0 | Az előkészített szöktetésben az adukör a lopás előtt (a hívó kéz kis adujával a lopó kéz felső adujához), ha a lopó kéz után ülő védő felülophat (`KIBIC_ELOK_FELULLOPAS_KUSZOB`). Alapból ki: a kotta az utolsó lopás elé teszi a felső adukat. |
| `KIBIC_K_KET_KEZ_VESZTO` | 1 | A szerkesztő, 2026-12-11, a 115. tábla: „a terv a két kézre együtt értendő — ütésenként, amibe mindkét kéz ad”. A mellékszín-vesztők (a VESZTO_A_KIUTES_ELOTT „egyéb vesztői”) színenként körről körre: a védők a legnagyobb kint lévő lapjukat hívják, a kört mi visszük, ha valamelyik kezünkben van nála nagyobb lap (vagy a színből üres adus kezünk lop), különben ők. Eddig a hosszú adus kéz lapjai számítottak a két kéz felső lapjai fölött. A 115. tábla 41. lapján Kelet ♠32, Nyugat ♠D9, kint ♠K B 10: egy vesztő (a ♠K), nem kettő — a kiaduzás így nem vár (1 adu + 1 vesztő a 2-es keretben). Ugyanitt a dobás indoklása: ha a séma-ár döntött, de a lap is feladott sémát, „a legkevesebb sémát adja fel (ára …)” (eddig tévesen „egyik sémát sem adja fel”). 0: a régi vesztőszámolás. |
| `KIBIC_K_ADU_LEALLAS_FELTETEL` | 1 | A szerkesztő, 2026-12-11, a 115. tábla: az ADU_LEALLAS (kint csak a mieinknél nagyobb adu) akkor állítja meg az adukört, ha (a) az adun kívül minden ütésünk magas — a meglévő ütéseink és a mellékszínek felső lapjai (a két kéz együtt) kiadják a célt; a védők csak a magas adujukkal lophatják —, vagy (b) a tervhez minden adunk kell a lopásokhoz (keresztlopáshoz); ÉS (c) nem fenyeget, hogy a kint lévő aduk külön-külön ütnek, és a védők a megengedettnél többet visznek (a kint lévő aduk és a biztos kiadók beleférnek a keretbe; 3 magas adu 2-1-ben: egy adukör kettőt egy ütésbe hoz); (d) ha csak a (b) áll: nem fenyeget a kirövidítés (a hosszabb adus kezünkben több adu van, mint kint). Különben az adukör megy. A 115. tábla 41. lapján: 8 ütésünk van, a mellékszínekben nincs felső lap — a ♥9 megy (Észak a ♥10-zel üt, és a ♠K B-ből kell hívnia a ♠D 9 felé: bedobás, 9 ütés). A régi `test_adu_leallas_egyedul` helyzetében (41. tábla) így nem az ADU_LEALLAS, hanem a VESZTO_A_KIUTES_ELOTT és a DOBAS_A_KIUTES_ELOTT tartja vissza a kiütést. 0: a régi feltétel (kint csak magasabb adu, és nincs elvághatóság). |

### A dobás elvlistája (DOBAS_ELVLISTA, 2026-12-11)

Az audit (2026-12-10) 4.2. pontja: mit dobunk — egy helyen, kimondott sorrendben (`tervkonyvelo.DOBAS_KIZAROLAGOS`, `DOBAS_SZEMPONTOK`). Eddig a sorrendet a kód ágainak sorrendje adta, és a kapcsolóktól függően három különböző kulcs volt (a 112. tábla hibája: az ellopható nyerő a terv saját lapját dobatta el).

1. **Kizárólagos elvek** (az első, amelyik lapot ad, dönt): DEBLOKK → FIGURAPAR_FED → TERV_DOBASSZIN (vesztőcsere / bedobás) → LOPHATO_NYERO (a SEMA_LAP_VEDES kivétellel).
2. **Pontozás** (kisebb = előbb dobjuk; a következő szempont csak egyenlőségnél számít): NYERO → ADU → SEMA_AR → JELOLT_ERTEK (ha nincs SEMA_AR) → KOLTSEG (színfelvételben) → KEMENY (színfelvételben) → FOGLALT → VESZTOK → HOSSZ → RANG.

A lépés indoklása a döntő elvet mondja, a legjobb más színű lappal szemben („dobás: ♣7 — egyik sémát sem adja fel (a ♠9 helyett)”).

A régitől eltérő pontok (az egységesítés miatt):
- séma-ár nélkül (pl. a tervezés szimulációiban) a KOLTSEG a KEMENY előtt áll (eddig fordítva; a végrehajtásnál, séma-árral, eddig is így);
- szanban a KOLTSEG nem számít akkor sem, ha van séma-ár (eddig a séma-áras ágban számított);
- DOBAS_POTENCIAL nélkül az ADU a JELOLT_ERTEK és a FOGLALT előtt áll.

A mérés (2026-12-11, 40 parti, `KIBIC_K_DOBAS_ELVLISTA=1`): az elvlista 357 döntést érintett, 6-ban tért el a régi ágaktól, mind DD-egyenlő. Ezért alapértelmezett lett, a régi ágak és a `KIBIC_K_DOBAS_ELVLISTA` kapcsoló törölve. Az egyes szempontok kapcsolói (SEMA_MEGORZES, DOBAS_POTENCIAL, DOBAS, DEBLOKK_DOBAS, LOPHATO_NYERO, SEMA_LAP_VEDES, JELOLT_VEDES) megmaradtak: kikapcsolva a szempont kimarad a listából.
| `KIBIC_K_TERITES_TOBB` | 1 | A szerkesztő, 2026-12-12, a 117. tábla: terítés (és a terítés sorának begyűjtése, utána a maradék átadása) csak akkor, ha a továbbjátszás nem hozhat többet: a sorsolt világokon (`KIBIC_TERITES_TOBB_VILAG`, alapból 40; a látott lapokkal összeférően) a mindent látó lejátszás a mostani állásból sehol sem ad több ütést, mint a terítés. Különben a terv szerint játszunk tovább. A 117. tábla 37. lapján a terítés 9-et mondott („a hátralévő 4 ütésből 3”), pedig a ♥6 beszorította volna Délt (♦D és ♣B-xx): most nem terít, és Dél bármelyik dobása után 10 ütés lesz. 0: a régi viselkedés. |
| `KIBIC_K_PLAY_LEPESOR` | 1 | 2026-12-12, a 2. tábla (09999f67) ♦K-ja: a /play útján (KIBIC_PLAY_TERVMUHELY) eddig nem élt a lépésőr (LEPES_OR) és a DDS közös zára sem — a tervműhely lépése `tartalek_fv` nélkül futott. A terv lépése 184 s-ig futott a 180 s-os határidőn túl (a 2. táblán a 8., a 3. táblán a 6. lapnál), és a platform a legkisebb lapot tette le: a 2. táblán a ♠3-at a ♥4-es lopás helyett. Most a /play is a határidő 80%-ánál a régi lejátszóval válaszol, a tervezés a háttérben folytatja (mint a /step). 0: a régi viselkedés. |
