-- 061_tervtar_csalad.sql — a sémacsaládok (2026-12-19)
--
-- A technikak.yaml `csalad` mezője és a változatok alapja (`alap`): a szerkesztő
-- Tervtár lapja ezekből rajzolja a fát (család → alap → változatok). Futtatás után:
--     python -m kibic.cli.tervtarimport

ALTER TABLE `terv_sema`
  ADD COLUMN `csalad` varchar(60) COLLATE utf8mb4_unicode_ci DEFAULT NULL AFTER `azon`,
  ADD COLUMN `alap` varchar(60) COLLATE utf8mb4_unicode_ci DEFAULT NULL
    COMMENT 'A változat alapsémája (öröklés)' AFTER `csalad`,
  ADD COLUMN `elteres` varchar(500) COLLATE utf8mb4_unicode_ci DEFAULT NULL
    COMMENT 'Változatnál: a felülírt mezők' AFTER `alap`;
