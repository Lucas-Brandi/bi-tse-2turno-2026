# BI — Boletim de Urna 2º Turno 2026 (Presidente)

Trabalho acadêmico (Unit — ME, Unidade II). Pipeline de dados e dashboard de BI
sobre o **boletim de urna do 2º turno da eleição presidencial de 2026**, a partir
dos dados abertos do TSE.

Fonte oficial dos dados:
<https://dadosabertos.tse.jus.br/dataset/resultados-2026-boletim-de-urna>

## Stack

- **PostgreSQL 16** (Docker) — banco lido pelo Power BI Desktop.
- **ETL em Python 3.12** (`pandas` + `psycopg` v3, carga via `COPY`).
- **Power BI Desktop** (Windows) — dashboard final, conectado ao Postgres.

## Como rodar

```bash
cp .env.example .env     # ajuste as credenciais
docker compose up -d     # sobe o Postgres
docker compose run --rm etl python -m etl.load   # roda o ETL
```

O Power BI Desktop conecta em `localhost:5432` (banco definido no `.env`).

## Dados

Os CSVs do TSE são **públicos** e versionados neste repositório (uso acadêmico),
em `data/raw/`. Só interessa o cargo de **Presidente**; linhas de Governador são
descartadas no ETL.

### Arquivos grandes NÃO versionados (limite de 100 MB do GitHub)

Os arquivos abaixo ultrapassam o limite de 100 MB por arquivo do GitHub e, por
isso, foram **ignorados no Git** (ver `.gitignore`). Baixe-os separadamente no
portal do TSE e coloque em `data/raw/` antes de rodar o ETL:

| Arquivo | Tamanho aprox. |
| --- | --- |
| `bweb_2t_SP_261020260742.csv` | ~173 MB |

Download: <https://dadosabertos.tse.jus.br/dataset/resultados-2026-boletim-de-urna>

> Observação: PE e RJ não estão presentes em `data/raw/`. Caso queira o Brasil
> completo, baixe-os na mesma fonte.
