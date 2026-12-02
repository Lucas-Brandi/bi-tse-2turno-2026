-- =====================================================================
-- Tabelas finais (agregadas) para o Power BI.
-- Só cargo Presidente, 2º turno. Agregadas por UF/município/candidato
-- e por UF/município (aptos/comparecimento/abstenção deduplicados).
--
-- Regra de votos (TSE):
--   válidos  = DS_TIPO_VOTAVEL in ('Nominal','Legenda')
--   brancos  = DS_TIPO_VOTAVEL = 'Branco'
--   nulos    = DS_TIPO_VOTAVEL = 'Nulo'
-- Abstenção: calculada sobre os aptos (qt_abstencoes / qt_aptos),
--   deduplicada por seção (uf, município, zona, seção).
-- =====================================================================

-- Recria o schema inteiro para garantir idempotência (dropa tabelas e
-- views dependentes de uma vez, sem erro de dependência).
DROP SCHEMA IF EXISTS bi CASCADE;
CREATE SCHEMA bi;

-- ---------------------------------------------------------------------
-- 1) Votos por UF / município / candidato, com categoria de voto.
--    Para brancos/nulos o "candidato" é a própria categoria.
-- ---------------------------------------------------------------------

CREATE TABLE bi.votos_candidato AS
SELECT
    sg_uf,
    cd_municipio,
    nm_municipio,
    CASE
        WHEN ds_tipo_votavel IN ('Nominal', 'Legenda') THEN 'Válido'
        WHEN ds_tipo_votavel = 'Branco'                THEN 'Branco'
        WHEN ds_tipo_votavel = 'Nulo'                  THEN 'Nulo'
        ELSE 'Outro'
    END                                               AS tipo_voto,
    CASE
        WHEN ds_tipo_votavel IN ('Nominal', 'Legenda') THEN nm_votavel
        ELSE ds_tipo_votavel
    END                                               AS candidato,
    MAX(nr_votavel) FILTER (
        WHERE ds_tipo_votavel IN ('Nominal', 'Legenda')
    )                                                 AS nr_votavel,
    SUM(qt_votos)                                     AS qt_votos
FROM staging.bu_raw
WHERE ds_cargo_pergunta = 'Presidente'
  AND nr_turno = 2
GROUP BY sg_uf, cd_municipio, nm_municipio, tipo_voto, candidato;

-- ---------------------------------------------------------------------
-- 2) Aptos / comparecimento / abstenção por UF / município.
--    Deduplicado por seção (uf, município, zona, seção) ANTES de somar,
--    porque esses valores repetem em cada linha de candidato da seção.
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS bi.participacao;

CREATE TABLE bi.participacao AS
WITH secao AS (
    SELECT DISTINCT
        sg_uf,
        cd_municipio,
        nm_municipio,
        nr_zona,
        nr_secao,
        qt_aptos,
        qt_comparecimento,
        qt_abstencoes
    FROM staging.bu_raw
    WHERE ds_cargo_pergunta = 'Presidente'
      AND nr_turno = 2
)
SELECT
    sg_uf,
    cd_municipio,
    nm_municipio,
    SUM(qt_aptos)          AS qt_aptos,
    SUM(qt_comparecimento) AS qt_comparecimento,
    SUM(qt_abstencoes)     AS qt_abstencoes
FROM secao
GROUP BY sg_uf, cd_municipio, nm_municipio;

-- ---------------------------------------------------------------------
-- 3) Dimensão de municípios/UF (base para o mapa).
--    Código IBGE e lat/long não vêm no BoletimUrnaWeb; ficam nulos
--    para enriquecimento posterior (ver etl/dim_municipio.py).
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS bi.dim_municipio;

CREATE TABLE bi.dim_municipio AS
SELECT DISTINCT
    sg_uf,
    cd_municipio,
    nm_municipio,
    NULL::text        AS cd_ibge,
    NULL::numeric     AS latitude,
    NULL::numeric     AS longitude
FROM staging.bu_raw
WHERE ds_cargo_pergunta = 'Presidente'
  AND nr_turno = 2;

ALTER TABLE bi.dim_municipio
    ADD PRIMARY KEY (sg_uf, cd_municipio);

-- ---------------------------------------------------------------------
-- 4) View com percentuais prontos por UF/município (conveniência).
-- ---------------------------------------------------------------------
DROP VIEW IF EXISTS bi.vw_resumo_municipio;

CREATE VIEW bi.vw_resumo_municipio AS
WITH v AS (
    SELECT
        sg_uf,
        cd_municipio,
        nm_municipio,
        SUM(qt_votos) FILTER (WHERE tipo_voto = 'Válido') AS validos,
        SUM(qt_votos) FILTER (WHERE tipo_voto = 'Branco') AS brancos,
        SUM(qt_votos) FILTER (WHERE tipo_voto = 'Nulo')   AS nulos
    FROM bi.votos_candidato
    GROUP BY sg_uf, cd_municipio, nm_municipio
)
SELECT
    v.sg_uf,
    v.cd_municipio,
    v.nm_municipio,
    COALESCE(v.validos, 0) AS validos,
    COALESCE(v.brancos, 0) AS brancos,
    COALESCE(v.nulos, 0)   AS nulos,
    p.qt_aptos,
    p.qt_comparecimento,
    p.qt_abstencoes
FROM v
JOIN bi.participacao p
  ON p.sg_uf = v.sg_uf
 AND p.cd_municipio = v.cd_municipio;
