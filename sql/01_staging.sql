CREATE SCHEMA IF NOT EXISTS staging;
DROP TABLE IF EXISTS staging.bu_raw;

CREATE TABLE staging.bu_raw (
    sg_uf               text NOT NULL,
    cd_municipio        text NOT NULL CHECK (cd_municipio ~ '^[0-9]+$'),
    nm_municipio        text NOT NULL CHECK (btrim(nm_municipio) NOT IN ('', '#NULO#')),
    nr_zona             integer NOT NULL CHECK (nr_zona > 0),
    nr_secao            integer NOT NULL CHECK (nr_secao > 0),
    ano_eleicao         smallint NOT NULL CHECK (ano_eleicao = 2026),
    nr_turno            smallint NOT NULL CHECK (nr_turno = 2),
    cd_cargo_pergunta   smallint NOT NULL CHECK (cd_cargo_pergunta IN (-1, 1, 3)),
    cd_tipo_votavel     smallint NOT NULL,
    ds_cargo_pergunta   text NOT NULL,
    nr_votavel          text NOT NULL,
    nm_votavel          text NOT NULL,
    ds_tipo_votavel     text NOT NULL,
    qt_votos            bigint NOT NULL,
    qt_aptos            bigint NOT NULL CHECK (qt_aptos >= 0),
    qt_comparecimento   bigint NOT NULL CHECK (qt_comparecimento >= 0),
    qt_abstencoes       bigint NOT NULL CHECK (qt_abstencoes >= 0),
    uf_arquivo          text NOT NULL CONSTRAINT uf_arquivo_coerente CHECK (sg_uf = uf_arquivo)
);
