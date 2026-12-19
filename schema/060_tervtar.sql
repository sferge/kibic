-- 060_tervtar.sql — a felvevő tervjátékának tudása adattáblában (2026-12-19)
--
-- A licit és a jelzések mintájára a tervjáték sémái, szabályai, paraméterei,
-- elvlistái és fogalmai is láthatók az adatbázisban (HeidiSQL, webes szerkesztő
-- Tervtár lapja). AZ 1. LÉPÉS: a táblák SZÁRMAZTATOTTAK — a kanonikus alak a
-- rendszerek/tervek/sema/technikak.yaml és a kód (a kapcsolók, a paraméterek);
-- az import írja őket:
--     python -m kibic.cli.tervtarimport
-- A motor egyelőre NEM innen olvas (a viselkedés nem változik).
--
-- A játék-szál migrációs tartománya: 060–089 (EGYUTTMUKODES.md).

CREATE TABLE IF NOT EXISTS `terv_sema` (
  `id` smallint(5) unsigned NOT NULL AUTO_INCREMENT,
  `azon` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `sorrend` smallint(5) unsigned NOT NULL,
  `nev` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `rovid` varchar(120) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `leiras` text COLLATE utf8mb4_unicode_ci
    COMMENT 'A séma megjegyzései a YAML-ból (a szerkesztő leírása, a minta partik)',
  `definicio` json NOT NULL COMMENT 'A séma YAML-ja JSON-ként',
  `aktiv` tinyint(1) NOT NULL DEFAULT '1',
  `frissitve` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_terv_sema` (`azon`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `terv_sema_szerep` (
  `id` int(10) unsigned NOT NULL AUTO_INCREMENT,
  `sema_azon` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `sorrend` smallint(5) unsigned NOT NULL,
  `nev` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `kifejezes` varchar(1000) COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_terv_sema_szerep` (`sema_azon`, `sorrend`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `terv_sema_feltetel` (
  `id` int(10) unsigned NOT NULL AUTO_INCREMENT,
  `sema_azon` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `fajta` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL
    COMMENT 'ALKALMAZHATO / SIKER / HOZAM / KUDARC_KOLTSEG / HASZNAL / ELFOGYASZT / KOCKAZAT',
  `sorrend` smallint(5) unsigned NOT NULL,
  `kifejezes` varchar(1000) COLLATE utf8mb4_unicode_ci NOT NULL,
  `hatas` varchar(20) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'KOCKAZAT: bukik / -1',
  `szoveg` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_terv_sema_feltetel` (`sema_azon`, `fajta`, `sorrend`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `terv_sema_kor` (
  `id` int(10) unsigned NOT NULL AUTO_INCREMENT,
  `sema_azon` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `sorrend` smallint(5) unsigned NOT NULL,
  `fajta` varchar(20) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'lehiv / impassz / lop / kiad / elemzo …',
  `ismetles` varchar(300) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `hivo` varchar(100) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `lopo` varchar(100) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `szin` varchar(100) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `lap` varchar(300) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `egyeb` json DEFAULT NULL COMMENT 'A kör többi kulcsa (amig, dob, begyujtes …)',
  PRIMARY KEY (`id`),
  KEY `ix_terv_sema_kor` (`sema_azon`, `sorrend`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `terv_szabaly` (
  `id` smallint(5) unsigned NOT NULL AUTO_INCREMENT,
  `nev` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'A kapcsoló: KIBIC_K_<nev>',
  `modul` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `alapertek` tinyint(1) NOT NULL,
  `leiras` text COLLATE utf8mb4_unicode_ci COMMENT 'doc/kibic-beallitasok.md',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_terv_szabaly` (`nev`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `terv_parameter` (
  `id` smallint(5) unsigned NOT NULL AUTO_INCREMENT,
  `nev` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `modul` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `ertek` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `kornyezet` varchar(60) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'A felülíró környezeti változó',
  `leiras` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_terv_parameter` (`modul`, `nev`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `terv_elvlista` (
  `id` smallint(5) unsigned NOT NULL AUTO_INCREMENT,
  `lista` varchar(40) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'pl. DOBAS_KIZAROLAGOS, DOBAS_SZEMPONTOK',
  `sorrend` smallint(5) unsigned NOT NULL,
  `nev` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `kapcsolo` varchar(60) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  `szoveg` varchar(300) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_terv_elvlista` (`lista`, `sorrend`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `terv_fogalom` (
  `id` smallint(5) unsigned NOT NULL AUTO_INCREMENT,
  `nev` varchar(60) COLLATE utf8mb4_unicode_ci NOT NULL,
  `leiras` varchar(1000) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_terv_fogalom` (`nev`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
