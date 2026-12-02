# BI — Boletim de Urna 2º Turno 2026 (Presidente)

Trabalho acadêmico (Unit — disciplina ME, Unidade II). Pipeline de dados e
dashboard de Business Intelligence sobre o **boletim de urna do 2º turno da
eleição presidencial de 2026**, a partir dos dados abertos do TSE.

O projeto cobre o fluxo completo: baixar os CSVs do TSE, carregá-los num
PostgreSQL via um ETL em Python, modelar os dados no Power BI Desktop e montar
um dashboard com mapa, pizza, cartão, segmentações e gráfico comparativo.

Fonte oficial dos dados:
<https://dadosabertos.tse.jus.br/dataset/resultados-2026-boletim-de-urna>

---

## Sumário

- [Arquitetura](#arquitetura)
- [Stack](#stack)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Pré-requisitos](#pré-requisitos)
- [Como rodar](#como-rodar)
- [ETL](#etl)
- [Modelo de dados (Postgres → Power BI)](#modelo-de-dados-postgres--power-bi)
- [Medidas DAX](#medidas-dax)
- [Dashboard (visuais)](#dashboard-visuais)
- [Resultados validados](#resultados-validados)
- [Dados](#dados)
- [Decisões de projeto](#decisões-de-projeto)

---

## Arquitetura

```
CSVs do TSE (data/raw/)
        │
        ▼
   ETL em Python  ──COPY──►  PostgreSQL 16 (Docker)
 (filtra Presidente,            │  schema staging  (dados crus)
  deduplica seção,              │  schema bi       (tabelas finais agregadas)
  agrega por município)         │
                                ▼
                        Power BI Desktop
                   (modelo estrela + medidas DAX
                        + dashboard de visuais)
```

O Power BI lê **tabelas já agregadas** por município/candidato (schema `bi`),
não os milhões de linhas de urna, mantendo o relatório leve.

---

## Stack

- **PostgreSQL 16** (container Docker) — banco lido pelo Power BI Desktop.
- **ETL em Python 3.12** — `pandas` + `psycopg` v3, carga via `COPY` em chunks.
- **Docker Compose** — serviços `db` (Postgres) e `etl` (Python).
- **Power BI Desktop** (Windows) — dashboard final, conectado ao Postgres.

Sem framework web: o Power BI conecta direto no Postgres.

---

## Estrutura do projeto

```
.
├── data/raw/              CSVs do TSE (bweb_2t_UF_*.csv)
├── docs/                  documentação de apoio (ex.: leiame do TSE)
├── etl/                   ETL em Python
│   ├── Dockerfile
│   ├── db.py              conexão com o Postgres
│   └── load.py            carga via COPY + agregações + validações
├── sql/                   DDL e views (versionados)
│   ├── 01_staging.sql     tabela de staging (dados crus)
│   ├── 02_final_tables.sql tabelas finais do schema bi
│   └── 03_sanidade.sql    queries de validação
├── powerbi/
│   ├── Dashboard.pbix     relatório do Power BI
│   └── medidas.dax        código DAX das 12 medidas
├── docker-compose.yml     serviços db + etl
├── requirements.txt       dependências Python (versões fixadas)
├── .env.example           modelo de variáveis de ambiente
├── .gitignore
└── AGENTS.md              convenções do projeto
```

---

## Pré-requisitos

- **Docker** e **Docker Compose**.
- **Power BI Desktop** (Windows) para abrir o `Dashboard.pbix`.
- Os CSVs do TSE em `data/raw/` (os versionados já vêm no repo; veja
  [Dados](#dados) sobre arquivos grandes que precisam ser baixados à parte).

> **Não é preciso instalar Python nem as bibliotecas localmente.** O ETL roda
> dentro do container `etl`, que instala o `requirements.txt` durante o build da
> imagem (`docker compose` cuida disso). Basta ter Docker. A instalação manual
> do `requirements.txt` só é necessária se você optar por rodar o ETL fora do
> Docker, contra um Postgres local.

---

## Como rodar

```bash
# 1. Variáveis de ambiente
cp .env.example .env        # ajuste as credenciais se quiser

# 2. Sobe o PostgreSQL
docker compose up -d db

# 3. Roda o ETL (carrega todos os CSVs de data/raw/)
docker compose run --rm etl python -m etl.load

# Opcional: carregar apenas algumas UFs (ex.: Acre e exterior)
docker compose run --rm etl python -m etl.load AC ZZ
```

Ao final, o ETL imprime as validações de sanidade (totais, votos por candidato
e conferência das identidades contábeis).

O Power BI Desktop conecta em `localhost:5432`, banco `tse_2t_2026` (ou o valor
definido no `.env`), e lê as tabelas do schema `bi`.

---

## Conectar o Power BI Desktop ao Postgres

Depois de subir o banco e rodar o ETL, importe as tabelas no Power BI Desktop
para então montar os gráficos.

> O conector PostgreSQL do Power BI pode pedir o provedor **Npgsql** na primeira
> vez. Se aparecer esse aviso, instale o Npgsql (link indicado pelo próprio
> Power BI) e reinicie o Power BI Desktop.

1. Abra o **Power BI Desktop**.
2. **Página Inicial → Obter dados → Banco de dados PostgreSQL**
   (*Home → Get data → PostgreSQL database*).
3. Preencha:
   - **Servidor** (*Server*): `localhost:5432`
   - **Banco de dados** (*Database*): `tse_2t_2026`
     (ou o valor de `POSTGRES_DB` no seu `.env`).
4. Em **Modo de Conectividade de Dados**, escolha **Importar** (*Import*) — o
   volume é pequeno porque os dados já vêm agregados.
5. Credenciais (aba **Banco de dados**):
   - **Usuário**: `tse`
   - **Senha**: `tse_local_2026`
     (valores padrão do `.env.example`; ajuste se mudou o `.env`).
6. No **Navegador** (*Navigator*), marque as três tabelas do schema `bi`:
   - `bi dim_municipio`
   - `bi votos_candidato`
   - `bi participacao`
7. Clique em **Carregar** (*Load*).

> **Já existe um `Dashboard.pbix` no repositório** com o modelo pronto
> (relacionamentos, hierarquia Estado → Município e as 12 medidas DAX). Ao abrir
> esse arquivo basta **atualizar** (*Refresh*) para recarregar os dados do seu
> Postgres local; não é preciso reimportar as tabelas nem recriar as medidas.
> Se você montar o modelo do zero num `.pbix` novo, confira os relacionamentos
> (`votos_candidato` e `participacao` → `dim_municipio` por `cd_municipio`,
> Muitos-para-Um, direção única) e cole as medidas de
> [`powerbi/medidas.dax`](powerbi/medidas.dax).

### Preparar o mapa (categoria geográfica)

Antes de criar o mapa, marque as colunas de `bi dim_municipio` como geográficas
(senão o Power BI não localiza no mapa):

- `sg_uf` → **Ferramentas de coluna → Categoria de dados → Estado ou Província**
  (*State or Province*).
- `nm_municipio` → **Categoria de dados → Cidade** (*City*).

Depois é só montar os cinco visuais descritos em
[Dashboard (visuais)](#dashboard-visuais).

---

## ETL

`etl/load.py` executa, de forma **idempotente** (reexecutar não duplica dados):

1. **Recria a staging** (`sql/01_staging.sql`) e carrega cada CSV via `COPY`,
   em chunks de 200 mil linhas (há arquivos grandes). O encoding é `latin-1` e o
   separador é `;` (formato BoletimUrnaWeb do TSE).
2. **Filtra apenas o cargo Presidente e o 2º turno** (`DS_CARGO_PERGUNTA =
   'Presidente'` e `NR_TURNO = 2`); descarta Governador. A UF também é extraída
   do nome do arquivo (`bweb_2t_UF_...`) para conferência.
3. **Monta as tabelas finais** (`sql/02_final_tables.sql`) agregadas por
   município/candidato.
4. **Valida** com queries de sanidade (`sql/03_sanidade.sql`).

### Categorias de voto

| Categoria | Regra (`DS_TIPO_VOTAVEL`) |
| --- | --- |
| Válido  | `Nominal` (e `Legenda`, se houver) |
| Branco  | `Branco` |
| Nulo    | `Nulo` |

### Regra da abstenção

A abstenção é calculada **sobre os aptos**: `% abstenção = abstenções / aptos`.
Os campos de aptos, comparecimento e abstenções **repetem em cada linha de
candidato** da mesma seção eleitoral, então o ETL **deduplica por seção**
(`UF, município, zona, seção`) antes de somar, para não contar em dobro.

---

## Modelo de dados (Postgres → Power BI)

Tabelas do schema `bi` importadas no Power BI, em **esquema estrela**:

```
          bi.dim_municipio  (dimensão)
          ▲               ▲
  Many→One │               │ Many→One
  bi.votos_candidato     bi.participacao
```

| Tabela | Conteúdo | Grão |
| --- | --- | --- |
| `bi.dim_municipio` | UF, código e nome do município (+ colunas IBGE/lat/long reservadas) | 1 linha por município |
| `bi.votos_candidato` | votos por UF/município/candidato, com `tipo_voto` (Válido/Branco/Nulo) | 1 linha por município × voto |
| `bi.participacao` | aptos, comparecimento e abstenções (deduplicados por seção) | 1 linha por município |

Relacionamentos: `votos_candidato` e `participacao` → `dim_municipio` por
`cd_municipio`, **Many-para-Um, direção única**.

Hierarquia no modelo: **Estado → Município** (`sg_uf` → `nm_municipio`) em
`bi.dim_municipio`.

---

## Medidas DAX

As 12 medidas estão em [`powerbi/medidas.dax`](powerbi/medidas.dax) e no modelo
do `.pbix`, organizadas em três pastas:

| Pasta | Medidas |
| --- | --- |
| Votos | Total de Votos, Votos Válidos, Votos Brancos, Votos Nulos |
| Participação | Comparecimento, Aptos, Abstenções |
| Percentuais | % Válidos, % Brancos, % Nulos, % Abstenção, % do Candidato por UF |

- `% Válidos`, `% Brancos`, `% Nulos` têm por base o **comparecimento**.
- `% Abstenção` tem por base os **aptos**.
- `% do Candidato por UF` = votos válidos do candidato ÷ votos válidos da UF.

---

## Dashboard (visuais)

O `Dashboard.pbix` deve conter cinco visuais (montados manualmente no Power BI
Desktop a partir do modelo e das medidas):

1. **Mapa** com hierarquia Estado → Município; tooltips com % válidos, %
   brancos, % nulos e % abstenção.
2. **Pizza** com total de votos válidos por candidato.
3. **Cartão** com o total geral de votos do Brasil.
4. **Segmentações** por Estado e Município + visual **Text Filter** (AppSource)
   para buscar cidade.
5. **Gráfico de colunas** com o % de cada candidato por Estado.

> Para o mapa, marque em `bi.dim_municipio` a categoria de dados: `sg_uf` =
> *State or Province* e `nm_municipio` = *City*.

---

## Resultados validados

Carga do **Brasil** (26 arquivos presentes; ~1,86 milhão de linhas de staging).
Todos os números abaixo saem do ETL e foram conferidos também no Power BI via
consultas DAX.

| Indicador | Valor |
| --- | --- |
| Votos válidos (total) | 108.397.780 |
| Votos brancos | 1.262.056 |
| Votos nulos | 2.372.322 |
| Comparecimento | 112.032.158 |
| Aptos | 138.664.224 |
| Abstenções | 26.632.066 |
| % abstenção (Brasil) | 19,21% |

Votos válidos por candidato:

| Candidato | Votos válidos |
| --- | --- |
| LULA | 55.573.326 |
| FLAVIO BOLSONARO | 52.824.454 |

Identidades conferidas em **todas as UFs** (diferença zero):

- `válidos + brancos + nulos = comparecimento`
- `aptos − comparecimento − abstenções = 0`

> Os números dependem dos CSVs presentes em `data/raw/` no momento da carga.
> Como SP não é versionado e PE/RJ não estão no repositório (ver abaixo), para
> reproduzir exatamente estes totais é preciso ter os mesmos arquivos.

---

## Dados

Os CSVs do TSE são **públicos** e versionados neste repositório (uso acadêmico),
em `data/raw/`. Cada arquivo segue o padrão `bweb_2t_UF_...csv`. Só interessa o
cargo de **Presidente**; linhas de Governador são descartadas no ETL. O arquivo
`bweb_2t_ZZ_...csv` corresponde aos votos no **exterior** e é incluído.

### Arquivos NÃO versionados (limite de 100 MB do GitHub)

O GitHub rejeita arquivos acima de 100 MB por push. O arquivo abaixo ultrapassa
esse limite e por isso foi **ignorado no Git** (ver `.gitignore`). Baixe-o
separadamente no portal do TSE e coloque em `data/raw/` antes de rodar o ETL:

| Arquivo | UF | Tamanho aprox. |
| --- | --- | --- |
| `bweb_2t_SP_261020260742.csv` | São Paulo | ~173 MB |

Download: <https://dadosabertos.tse.jus.br/dataset/resultados-2026-boletim-de-urna>

> **Arquivos grandes versionados:** `bweb_2t_MG_*` (~86 MB) e `bweb_2t_BA_*`
> (~58 MB) estão acima do tamanho *recomendado* do GitHub (50 MB), mas abaixo do
> limite rígido de 100 MB, então foram versionados normalmente.

> **UFs ausentes:** PE (Pernambuco) e RJ (Rio de Janeiro) não estão em
> `data/raw/`. Para o Brasil completo, baixe-os na mesma fonte do TSE.

---

## Decisões de projeto

- **Agregação no banco, não no Power BI:** o ETL entrega tabelas já somadas por
  município/candidato, evitando enviar milhões de linhas de urna ao relatório.
- **Deduplicação por seção** antes de somar aptos/comparecimento/abstenção,
  porque esses valores repetem em cada linha de candidato da seção.
- **Esquema estrela** com uma única dimensão de município, para cálculos
  consistentes entre votos e participação.
- Convenções de código, lint e commits estão em [`AGENTS.md`](AGENTS.md).
