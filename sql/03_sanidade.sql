DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM staging.bu_raw
        WHERE NOT CASE cd_cargo_pergunta
           WHEN 1 THEN ds_cargo_pergunta = 'Presidente'
           WHEN 3 THEN ds_cargo_pergunta = 'Governador'
           ELSE sg_uf = 'ZZ' AND ds_cargo_pergunta = '#NULO#' AND cd_tipo_votavel = -1
                    AND nr_votavel = '-1' AND qt_votos = 0 AND qt_comparecimento = 0
        END
    ) THEN RAISE EXCEPTION 'Código de cargo ou registro sem votação inválido'; END IF;

    IF EXISTS (
        SELECT 1 FROM staging.bu_raw
        WHERE cd_cargo_pergunta IN (1, 3) AND (
            qt_votos < 0 OR nm_votavel IN ('', '#NULO#')
            OR NOT (
                (cd_tipo_votavel = 1 AND ds_tipo_votavel = 'Nominal'
                    AND nr_votavel ~ '^[0-9]{2}$' AND nr_votavel NOT IN ('95', '96'))
                OR (cd_tipo_votavel = 2 AND ds_tipo_votavel = 'Branco' AND nr_votavel = '95')
                OR (cd_tipo_votavel = 3 AND ds_tipo_votavel = 'Nulo' AND nr_votavel = '96')
            )
        )
    ) THEN RAISE EXCEPTION 'Votável, categoria ou quantidade inválida'; END IF;

    IF EXISTS (
        SELECT 1 FROM staging.bu_raw WHERE cd_cargo_pergunta = 1
        GROUP BY nr_votavel HAVING count(DISTINCT nm_votavel) > 1
    ) THEN RAISE EXCEPTION 'Nome conflitante para um número de votável'; END IF;

    IF EXISTS (
        SELECT 1 FROM staging.bu_raw WHERE cd_cargo_pergunta = 1
        GROUP BY sg_uf, cd_municipio, nr_zona, nr_secao, nr_votavel
        HAVING count(*) > 1
    ) THEN RAISE EXCEPTION 'Registro presidencial duplicado por seção e votável'; END IF;
END
$$;

CREATE TEMP TABLE secao_presidencial ON COMMIT DROP AS
SELECT sg_uf, cd_municipio, nr_zona, nr_secao,
       min(qt_aptos) AS aptos, min(qt_comparecimento) AS comparecimento,
       min(qt_abstencoes) AS abstencoes,
       min(qt_aptos) <> max(qt_aptos)
           OR min(qt_comparecimento) <> max(qt_comparecimento)
           OR min(qt_abstencoes) <> max(qt_abstencoes)
           OR min(qt_aptos) - min(qt_comparecimento) <> min(qt_abstencoes)
           OR sum(qt_votos) <> min(qt_comparecimento)
           OR (bool_or(cd_cargo_pergunta = -1) AND count(*) <> 1) AS inconsistente
FROM staging.bu_raw
WHERE cd_cargo_pergunta IN (-1, 1)
GROUP BY sg_uf, cd_municipio, nr_zona, nr_secao;

DO $$
DECLARE
    chave record;
BEGIN
    SELECT sg_uf, cd_municipio, nr_zona, nr_secao INTO chave
    FROM secao_presidencial WHERE inconsistente LIMIT 1;
    IF FOUND THEN RAISE EXCEPTION 'Seção inconsistente (UF, município, zona, seção): %', chave; END IF;
END
$$;
