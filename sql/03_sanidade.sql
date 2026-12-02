-- =====================================================================
-- Queries de sanidade (Etapa 4.7). Rodadas pelo ETL ao final da carga.
-- =====================================================================

-- A) Total de votos (Presidente), por categoria.
-- SELECT tipo_voto, SUM(qt_votos) FROM bi.votos_candidato GROUP BY tipo_voto;

-- B) Votos válidos por candidato (Brasil).
-- SELECT candidato, SUM(qt_votos) AS votos
-- FROM bi.votos_candidato WHERE tipo_voto = 'Válido'
-- GROUP BY candidato ORDER BY votos DESC;

-- C) Identidade: válidos + brancos + nulos = comparecimento (por UF).
-- SELECT r.sg_uf,
--        SUM(r.validos + r.brancos + r.nulos) AS soma_votos,
--        SUM(r.qt_comparecimento)             AS comparecimento,
--        SUM(r.validos + r.brancos + r.nulos) - SUM(r.qt_comparecimento) AS diff
-- FROM bi.vw_resumo_municipio r GROUP BY r.sg_uf ORDER BY r.sg_uf;

-- D) Identidade: aptos - comparecimento = abstenções (por UF).
-- SELECT sg_uf, SUM(qt_aptos - qt_comparecimento - qt_abstencoes) AS diff
-- FROM bi.participacao GROUP BY sg_uf ORDER BY sg_uf;
