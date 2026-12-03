# Eleições Presidenciais 2026 — Segundo Turno

Trabalho acadêmico da disciplina ME, Unidade II. O Python lê os boletins de urna
do TSE em lotes e carrega a staging via COPY. O PostgreSQL valida as seções e
publica agregações por município para consumo no Power BI Desktop.

- [Boletins de urna do TSE](https://dadosabertos.tse.jus.br/dataset/resultados-2026-boletim-de-urna)
- [Totalização oficial do TSE](https://dadosabertos.tse.jus.br/dataset/resultados-2026)

## Reproduzir a carga

Requisitos locais: Python 3.11 ou superior para baixar os boletins, Docker com
Compose para executar a carga e Power BI Desktop no Windows para abrir o relatório.

```powershell
Copy-Item .env.example .env
python -m etl.download
docker compose run --rm etl
docker compose run --rm etl python -m etl.audit
```

O Compose inicia o PostgreSQL 16 e espera o banco estar saudável. A porta padrão
é publicada em loopback. Se estiver ocupada, altere `POSTGRES_HOST_PORT` no
`.env` e ajuste a origem do PBIX. O serviço usa o Python 3.12, pandas e psycopg.

A clonagem contém 24 UFs e o exterior. O downloader consulta o catálogo para
obter PE, RJ e SP, verifica os ZIPs com o SHA-512 publicado pelo TSE, extrai os
CSVs e grava arquivos locais de procedência. Os CSVs já presentes são reutilizados.
A carga guarda em `bi.carga` o nome, o SHA-256, o número de linhas e, quando
gerados pelo downloader, o recurso, a versão e o SHA-512 oficial do ZIP.

A execução padrão exige registros presidenciais nas 27 UFs e em ZZ. Para
experimentar com uma amostra no banco de desenvolvimento, execute
`docker compose run --rm etl python -m etl.load --partial AC ZZ`. A carga
identifica a amostra em `bi.carga.parcial` e a bloqueia se o banco já contiver
todas as UFs territoriais. O ETL valida e publica em uma transação. Uma falha
preserva a publicação anterior.

## Granularidade e fórmulas

| Objeto | Granularidade |
| --- | --- |
| `staging.bu_raw` | Linha de boletim |
| `bi.dim_municipio` | UF e código do município TSE |
| `bi.votos_candidato` | UF, município e número do votável |
| `bi.participacao` | UF e município, somados a partir das seções |
| `bi.vw_resumo_municipio` | UF e município, incluindo as três categorias de votos |

A carga exige ano 2026 e turno 2. O cargo 1 corresponde a Presidente e o cargo
3 a Governador. Votos nominais, brancos e nulos são identificados pelos códigos
1, 2 e 3 de tipo do votável. Duas seções no exterior têm cargo -1, zero
comparecimento e 102 aptos somados. Seus registros entram apenas na participação.
Seções agregadas entram pela sua mesa receptora, conforme o boletim.

Total de votos é a soma de válidos, brancos e nulos. Os três percentuais usam
comparecimento como denominador. Abstenções correspondem a aptos menos
comparecimento e o seu percentual usa aptos como denominador. O percentual
de cada candidato usa o total de votos válidos da seleção geográfica. As medidas
DAX usam razões entre totais e `DIVIDE` para denominadores iguais a zero.

## Resultados comprovados

A carga de 28 arquivos importou 2.088.107 linhas, das quais 1.931.103
presidenciais, e identificou 499.207 mesas receptoras. A auditoria independente
conferiu a participação e os votos por município e votável, incluindo Aracaju
(SE) e Alagoinha (PB e PE). A amostra original de 25 arquivos totaliza
84.667.769 votos. Os 112.032.158 exibidos no PBIX original correspondem a um
conjunto diferente dos CSVs versionados. O recorte original do PBIX inclui SP
e ZZ e tem PE e RJ ausentes.

| Indicador | Brasil territorial | Exterior (ZZ) | Eleição presidencial |
| --- | ---: | ---: | ---: |
| Aptos nas seções que funcionaram | 157.828.819 | 916.260 | 158.745.079 |
| Comparecimento e total de votos | 127.854.631 | 381.443 | 128.236.074 |
| Abstenções | 29.974.188 | 534.817 | 30.509.005 |
| Votos válidos | 123.710.622 | 371.651 | 124.082.273 |
| Votos brancos | 1.425.821 | 4.675 | 1.430.496 |
| Votos nulos | 2.718.188 | 5.117 | 2.723.305 |

Incluindo o exterior, Lula (13) recebeu 64.256.232 votos válidos (51,79%) e
Flavio Bolsonaro (22) recebeu 59.826.041 (48,21%). O relatório oficial do
segundo turno, de 25/10/2026 às 23h28min44s, confirma os totais da eleição.
Os 423 eleitores de seções não instaladas constam separadamente na totalização.

## Power BI Desktop

Abra `powerbi/Dashboard.pbix` no Power BI Desktop. O relatório está em modo
Import e contém os dados dos 28 boletins da homologação. Para uma nova
atualização, conecte a origem PostgreSQL a `localhost:5432`, banco
`tse_2t_2026`, e use as credenciais locais do `.env`. O Azure Maps requer
uma sessão do Power BI Desktop com acesso ao visual.

O cartão **Votos no Brasil (sem exterior)** mostra os 127.854.631 votos
territoriais e permanece fixo durante as seleções. O mapa exclui ZZ e abre
no nível estadual, com nomes de estados qualificados por Brasil e descida
para municípios. A pizza e a comparação por UF incluem o exterior na
visão geral, identificado como ZZ no gráfico por UF.

A segmentação **Município e UF** distingue nomes homônimos. Use **Buscar
município** (Text Filter) para pesquisa parcial e a borracha de cada filtro
para limpar a seleção. A consulta DAX salva no PBIX permite reproduzir a
conferência nacional, por candidato e para seis municípios de referência.
As medidas do modelo estão descritas em `powerbi/medidas.dax`.

## Testes

Execute em uma instância descartável com um projeto Compose separado e uma
porta livre. Os testes inserem fixtures no banco e exigem o mesmo schema do ETL.

```powershell
$env:POSTGRES_HOST_PORT = "55432"
docker compose -p tse_testes run --rm etl python -m unittest etl.test_load
```
