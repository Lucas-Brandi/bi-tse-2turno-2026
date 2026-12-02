-- =====================================================================
-- Staging: cópia crua das colunas usadas do BoletimUrnaWeb (TSE).
-- Carregada via COPY. Apenas as colunas necessárias para o BI de
-- Presidente (2º turno). Idempotente: a carga limpa a staging antes.
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS staging;

DROP TABLE IF EXISTS staging.bu_raw;

CREATE TABLE staging.bu_raw (
    sg_uf              text,
    cd_municipio       text,
    nm_municipio       text,
    nr_zona            text,
    nr_secao           text,
    nr_turno           smallint,
    ds_cargo_pergunta  text,
    nr_votavel         text,
    nm_votavel         text,
    ds_tipo_votavel    text,
    qt_votos           bigint,
    qt_aptos           bigint,
    qt_comparecimento  bigint,
    qt_abstencoes      bigint,
    uf_arquivo         text      -- UF extraída do nome do arquivo (conferência)
);

-- Índice de apoio para as agregações seguintes.
CREATE INDEX IF NOT EXISTS ix_bu_raw_filtro
    ON staging.bu_raw (ds_cargo_pergunta, nr_turno);
