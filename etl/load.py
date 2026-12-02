"""ETL do BoletimUrnaWeb (TSE) -> PostgreSQL.

Carrega os CSVs de ``data/raw/`` (padrão ``bweb_2t_UF_...csv``) na staging
via ``COPY`` (em chunks), monta as tabelas finais agregadas para o Power BI
e roda as validações de sanidade.

Idempotente: a staging é recriada a cada execução e as tabelas finais são
reconstruídas a partir dela, então reexecutar não duplica dados.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import psycopg

from etl.db import connect
from etl.download import CATALOG, FILE_RE, UFS, digest

# Diretórios dentro do container (montados via docker-compose).
DATA_DIR = Path("/data/raw")
SQL_DIR = Path("/sql")

ENCODING = "latin-1"
SEP = ";"
CHUNK_ROWS = 200_000

# Colunas do BoletimUrnaWeb usadas no BI (nomes reais do CSV do TSE).
SRC_COLS = [
    "SG_UF",
    "CD_MUNICIPIO",
    "NM_MUNICIPIO",
    "NR_ZONA",
    "NR_SECAO",
    "ANO_ELEICAO",
    "NR_TURNO",
    "CD_CARGO_PERGUNTA",
    "CD_TIPO_VOTAVEL",
    "DS_CARGO_PERGUNTA",
    "NR_VOTAVEL",
    "NM_VOTAVEL",
    "DS_TIPO_VOTAVEL",
    "QT_VOTOS",
    "QT_APTOS",
    "QT_COMPARECIMENTO",
    "QT_ABSTENCOES",
]

# Ordem das colunas na tabela staging.bu_raw (inclui uf_arquivo no fim).
STAGING_COLS = [column.lower() for column in SRC_COLS] + ["uf_arquivo"]


def uf_from_filename(path: Path) -> str:
    """Extrai a UF do nome do arquivo ``bweb_2t_UF_...csv``."""
    m = FILE_RE.match(path.name)
    if not m:
        raise ValueError(f"Nome de arquivo fora do padrão esperado: {path.name}")
    return m.group(1).upper()


def run_sql_file(conn: psycopg.Connection, path: Path) -> None:
    """Executa um arquivo .sql inteiro."""
    sql = Path(path).read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql)
    print(f"  SQL aplicado: {path.name}")


def copy_chunk(cur: psycopg.Cursor, df: pd.DataFrame) -> None:
    """Carrega um DataFrame na staging via COPY (write_row)."""
    cols = ", ".join(STAGING_COLS)
    # Troca NaN do pandas por None (NULL do Postgres).
    records = df.where(pd.notna(df), None).itertuples(index=False, name=None)
    with cur.copy(f"COPY staging.bu_raw ({cols}) FROM STDIN") as cp:
        for row in records:
            cp.write_row(row)


def load_csv(conn: psycopg.Connection, path: Path) -> int:
    """Carrega um CSV inteiro na staging, em chunks. Retorna nº de linhas."""
    uf = uf_from_filename(path)
    total = 0
    reader = pd.read_csv(
        path,
        sep=SEP,
        encoding=ENCODING,
        dtype=str,
        usecols=SRC_COLS,
        chunksize=CHUNK_ROWS,
        keep_default_na=False,
        quotechar='"',
    )
    with reader, conn.cursor() as cur:
        for chunk in reader:
            chunk = chunk[SRC_COLS].copy()
            chunk.columns = [c.lower() for c in chunk.columns]
            chunk["uf_arquivo"] = uf
            copy_chunk(cur, chunk)
            total += len(chunk)
    print(f"  {path.name}: {total:,} linhas (UF {uf})")
    return total


def q(conn: psycopg.Connection, sql: str) -> list[tuple]:
    """Executa uma query e devolve as linhas."""
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


def sanity_checks(conn: psycopg.Connection) -> None:
    """Roda e imprime as validações de sanidade (Etapa 4.7)."""
    print("\n=== VALIDAÇÕES DE SANIDADE ===")

    print("\nA) Total de votos por categoria:")
    for tipo, votos in q(
        conn,
        "SELECT tipo_voto, SUM(qt_votos) FROM bi.votos_candidato "
        "GROUP BY tipo_voto ORDER BY tipo_voto",
    ):
        print(f"   {tipo:<8} {votos:>15,}")

    print("\nB) Votos válidos por candidato na carga:")
    for cand, votos in q(
        conn,
        "SELECT candidato, SUM(qt_votos) AS v FROM bi.votos_candidato "
        "WHERE tipo_voto = 'Válido' GROUP BY candidato ORDER BY v DESC",
    ):
        print(f"   {cand:<22} {votos:>15,}")

    print("\nC) válidos + brancos + nulos = comparecimento (por UF):")
    print(f"   {'UF':<4}{'soma_votos':>15}{'comparec.':>15}{'diff':>8}")
    for uf, soma, comp, diff in q(
        conn,
        "SELECT sg_uf, SUM(validos+brancos+nulos) AS soma, SUM(qt_comparecimento) AS comp, "
        "SUM(validos+brancos+nulos) - SUM(qt_comparecimento) AS diff "
        "FROM bi.vw_resumo_municipio GROUP BY sg_uf ORDER BY sg_uf",
    ):
        flag = "" if diff == 0 else "  <-- DIVERGE"
        print(f"   {uf:<4}{soma:>15,}{comp:>15,}{diff:>8,}{flag}")

    print("\nD) aptos - comparecimento - abstenções = 0 (por UF):")
    for uf, diff in q(
        conn,
        "SELECT sg_uf, SUM(qt_aptos - qt_comparecimento - qt_abstencoes) AS diff "
        "FROM bi.participacao GROUP BY sg_uf ORDER BY sg_uf",
    ):
        flag = "OK" if diff == 0 else f"DIVERGE ({diff})"
        print(f"   {uf:<4} {flag}")

    print("\nE) Total da carga, incluindo ZZ quando presente:")
    (aptos, comp, abst) = q(
        conn,
        "SELECT SUM(qt_aptos), SUM(qt_comparecimento), SUM(qt_abstencoes) FROM bi.participacao",
    )[0]
    print(f"   Aptos         {aptos:>15,}")
    print(f"   Comparecimento{comp:>15,}")
    print(f"   Abstenções    {abst:>15,}")
    if aptos:
        print(f"   % abstenção   {abst / aptos * 100:>14.2f}%")


def main(argv: list[str]) -> int:
    """Valida e publica uma carga em uma única transação."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partial", action="store_true")
    parser.add_argument("ufs", nargs="*")
    args = parser.parse_args(argv)
    wanted = {uf.upper() for uf in args.ufs}
    if wanted - UFS or (wanted and not args.partial):
        parser.error("UFs inválidas ou seleção sem --partial")

    files = {}
    for path in sorted(DATA_DIR.glob("*.csv")):
        uf = uf_from_filename(path)
        if uf not in UFS:
            raise ValueError(f"UF inválida: {path.name}")
        if wanted and uf not in wanted:
            continue
        if uf in files:
            raise ValueError(f"Dois arquivos para {uf}: {files[uf].name}, {path.name}")
        files[uf] = path

    missing = (wanted or UFS) - files.keys()
    if not files or (missing and (wanted or not args.partial)):
        raise ValueError(f"Arquivos ausentes: {', '.join(sorted(missing))}")

    manifest = {}
    hashes = set()
    for uf, path in files.items():
        sha = digest(path)
        if sha in hashes:
            raise ValueError(f"Arquivo duplicado por SHA-256: {path.name}")
        hashes.add(sha)
        sidecar = path.with_suffix(".csv.json")
        metadata = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {}
        if metadata and metadata.get("sha256") != sha:
            raise ValueError(f"SHA-256 divergente: {path.name}")
        manifest[uf] = {"arquivo": path.name, "sha256": sha, "catalogo": CATALOG, **metadata}

    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(20260201)")
        if args.partial and conn.execute(
            "SELECT to_regclass('bi.dim_municipio') IS NOT NULL"
        ).fetchone()[0]:
            existing = {row[0] for row in q(conn, "SELECT DISTINCT sg_uf FROM bi.dim_municipio")}
            if UFS - {"ZZ"} <= existing:
                raise ValueError("Uma carga parcial não pode substituir uma base nacional")
        run_sql_file(conn, SQL_DIR / "01_staging.sql")
        for uf, path in files.items():
            manifest[uf]["linhas"] = load_csv(conn, path)
        run_sql_file(conn, SQL_DIR / "03_sanidade.sql")
        effective = {row[0] for row in q(
            conn, "SELECT DISTINCT sg_uf FROM staging.bu_raw WHERE cd_cargo_pergunta = 1"
        )}
        if effective != files.keys():
            raise ValueError(f"Sem registros presidenciais: {sorted(files.keys() - effective)}")
        run_sql_file(conn, SQL_DIR / "02_final_tables.sql")
        conn.execute(
            "INSERT INTO bi.carga (parcial, arquivos) VALUES (%s, %s::jsonb)",
            (args.partial or effective != UFS, json.dumps(manifest)),
        )
        sanity_checks(conn)
    print("ETL concluído.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except (ValueError, OSError, psycopg.Error) as exc:
        sys.exit(f"Falha na carga: {exc}")
