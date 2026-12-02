# AGENTS.md

Convenções do projeto.

## Código

- `snake_case` para nomes em Python e SQL (tabelas, colunas, funções).
- Tipagem estática nas funções Python (type hints).
- Docstrings curtas e objetivas nas funções públicas.

## Formatação e lint

- `black` e `ruff` para formatação e lint.
- Limite de 100 caracteres por linha.

## Commits

- Padrão [Conventional Commits](https://www.conventionalcommits.org/)
  (`feat:`, `fix:`, `chore:`, `docs:`, `refactor:`, ...).

## Segredos

- Nunca commitar segredos. O `.env` fica fora do Git.
- Versionar apenas o `.env.example`.

## ETL

- O ETL deve ser idempotente: reexecutar não duplica dados.

## SQL

- Todo SQL (DDL e views) fica versionado na pasta `sql/`.

## Como rodar

```bash
cp .env.example .env   # ajuste as credenciais
docker compose up -d   # sobe db + etl
```

Executar o ETL (serviço `etl`):

```bash
docker compose run --rm etl python -m etl.load
```
