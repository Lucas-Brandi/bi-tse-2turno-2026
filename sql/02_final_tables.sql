CREATE SCHEMA IF NOT EXISTS bi;

DROP VIEW IF EXISTS bi.vw_resumo_municipio;
DROP TABLE IF EXISTS bi.votos_candidato, bi.participacao, bi.dim_municipio, bi.carga;

CREATE TABLE bi.dim_municipio AS
SELECT DISTINCT sg_uf, cd_municipio, nm_municipio,
       NULL::text AS cd_ibge, NULL::numeric AS latitude, NULL::numeric AS longitude
FROM staging.bu_raw
WHERE cd_cargo_pergunta IN (-1, 1);

-- O PBIX existente relaciona as tabelas pelo código municipal do TSE.
ALTER TABLE bi.dim_municipio
    ADD PRIMARY KEY (sg_uf, cd_municipio),
    ADD UNIQUE (cd_municipio);

CREATE TABLE bi.votos_candidato AS
SELECT sg_uf, cd_municipio, nm_municipio,
       CASE cd_tipo_votavel WHEN 1 THEN 'Válido' WHEN 2 THEN 'Branco' ELSE 'Nulo' END AS tipo_voto,
       CASE cd_tipo_votavel WHEN 1 THEN nm_votavel WHEN 2 THEN 'Branco' ELSE 'Nulo' END AS candidato,
       nr_votavel, sum(qt_votos)::bigint AS qt_votos
FROM staging.bu_raw
WHERE cd_cargo_pergunta = 1
GROUP BY sg_uf, cd_municipio, nm_municipio, tipo_voto, candidato, nr_votavel;

ALTER TABLE bi.votos_candidato
    ADD PRIMARY KEY (sg_uf, cd_municipio, nr_votavel),
    ADD FOREIGN KEY (sg_uf, cd_municipio) REFERENCES bi.dim_municipio,
    ALTER COLUMN qt_votos SET NOT NULL,
    ADD CHECK (qt_votos >= 0);

CREATE TABLE bi.participacao AS
SELECT s.sg_uf, s.cd_municipio, d.nm_municipio,
       sum(s.aptos)::bigint AS qt_aptos,
       sum(s.comparecimento)::bigint AS qt_comparecimento,
       sum(s.abstencoes)::bigint AS qt_abstencoes
FROM secao_presidencial s JOIN bi.dim_municipio d USING (sg_uf, cd_municipio)
GROUP BY s.sg_uf, s.cd_municipio, d.nm_municipio;

ALTER TABLE bi.participacao
    ADD PRIMARY KEY (sg_uf, cd_municipio),
    ADD FOREIGN KEY (sg_uf, cd_municipio) REFERENCES bi.dim_municipio,
    ALTER COLUMN qt_aptos SET NOT NULL,
    ALTER COLUMN qt_comparecimento SET NOT NULL,
    ALTER COLUMN qt_abstencoes SET NOT NULL,
    ADD CHECK (qt_comparecimento >= 0 AND qt_abstencoes >= 0
               AND qt_aptos - qt_comparecimento = qt_abstencoes);

CREATE TABLE bi.carga (
    publicada_em timestamptz NOT NULL DEFAULT now(),
    parcial boolean NOT NULL,
    arquivos jsonb NOT NULL
);

CREATE VIEW bi.vw_resumo_municipio AS
SELECT p.sg_uf, p.cd_municipio, p.nm_municipio,
       coalesce(sum(v.qt_votos) FILTER (WHERE v.tipo_voto = 'Válido'), 0) AS validos,
       coalesce(sum(v.qt_votos) FILTER (WHERE v.tipo_voto = 'Branco'), 0) AS brancos,
       coalesce(sum(v.qt_votos) FILTER (WHERE v.tipo_voto = 'Nulo'), 0) AS nulos,
       p.qt_aptos, p.qt_comparecimento, p.qt_abstencoes
FROM bi.participacao p LEFT JOIN bi.votos_candidato v USING (sg_uf, cd_municipio)
GROUP BY p.sg_uf, p.cd_municipio;
