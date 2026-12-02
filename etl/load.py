"""ETL do BoletimUrnaWeb (TSE) -> PostgreSQL.

Carrega os CSVs de ``data/raw/`` (padrão ``bweb_2t_UF_...csv``) na staging
via ``COPY`` (em chunks), monta as tabelas finais agregadas para o Power BI
e roda as validações de sanidade.

Idempotente: a staging é recriada a cada execução e as tabelas finais são
reconstruídas a partir dela, então reexecutar não duplica dados.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd
import psycopg

from etl.db import connect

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
    "NR_TURNO",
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
STAGING_COLS = [
    "sg_uf",
    "cd_municipio",
    "nm_municipio",
    "nr_zona",
    "nr_secao",
    "nr_turno",
    "ds_cargo_pergunta",
    "nr_votavel",
    "nm_votavel",
    "ds_tipo_votavel",
    "qt_votos",
    "qt_aptos",
    "qt_comparecimento",
    "qt_abstencoes",
    "uf_arquivo",
]

FILE_RE = re.compile(r"^bweb_2t_([A-Z]{2})_.*\.csv$", re.IGNORECASE)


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
    conn.commit()
    print(f"  SQL aplicado: {path.name}")


def copy_chunk(cur: psycopg.Cursor, df: pd.DataFrame) -> None:
    """Carrega um DataFrame na staging via COPY binário (write_row)."""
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
        quotechar='"',
    )
    with conn.cursor() as cur:
        for chunk in reader:
            chunk = chunk[SRC_COLS].copy()
            chunk.columns = [c.lower() for c in chunk.columns]
            chunk["uf_arquivo"] = uf
            copy_chunk(cur, chunk)
            total += len(chunk)
    conn.commit()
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

    print("\nB) Votos válidos por candidato (Brasil):")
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

    print("\nE) Totais Brasil:")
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
    files = sorted(p for p in DATA_DIR.glob("*.csv") if FILE_RE.match(p.name))
    if argv:
        wanted = {a.upper() for a in argv}
        files = [p for p in files if uf_from_filename(p) in wanted]
    if not files:
        print("Nenhum CSV encontrado em", DATA_DIR)
        return 1

    conn = connect()
    try:
        print("1) Recriando staging...")
        run_sql_file(conn, SQL_DIR / "01_staging.sql")

        print(f"2) Carregando {len(files)} arquivo(s) via COPY:")
        grand = 0
        for path in files:
            grand += load_csv(conn, path)
        print(f"   Total staging: {grand:,} linhas")

        print("3) Construindo tabelas finais (bi.*)...")
        run_sql_file(conn, SQL_DIR / "02_final_tables.sql")

        sanity_checks(conn)
        print("\nETL concluído.")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
