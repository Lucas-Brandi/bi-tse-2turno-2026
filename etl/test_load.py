"""Testes de integração usando o PostgreSQL descartável do Compose."""

import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import psycopg

from etl import load
from etl.db import connect

BASE = dict(zip(load.SRC_COLS, (
    "AC", "1120", "RIO BRANCO", "1", "1", "2026", "2", "1", "1",
    "Presidente", "13", "CANDIDATO", "Nominal", "8", "12", "10", "2",
)))


class Integration(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.path = self.directory / "bweb_2t_AC_2026.csv"
        data = patch.object(load, "DATA_DIR", self.directory)
        data.start()
        self.addCleanup(data.stop)
        self.write_fixture()

    def write_fixture(self, **changes: str) -> None:
        """Gera uma seção com dois votáveis e uma linha de governador."""
        blank = dict(BASE, NR_VOTAVEL="95", CD_TIPO_VOTAVEL="2",
                     DS_TIPO_VOTAVEL="Branco", NM_VOTAVEL="Branco", QT_VOTOS="2")
        governor = dict(BASE, CD_CARGO_PERGUNTA="3",
                        DS_CARGO_PERGUNTA="Governador", QT_VOTOS="10")
        with self.path.open("w", encoding="latin-1", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=load.SRC_COLS, delimiter=";")
            writer.writeheader()
            writer.writerows([dict(BASE, **changes), blank, governor])

    def test_required_coverage(self) -> None:
        with self.assertRaisesRegex(ValueError, "ausentes"):
            load.main([])

    def test_duplicate_file(self) -> None:
        self.path.with_name("bweb_2t_AC_2.csv").write_bytes(self.path.read_bytes())
        with self.assertRaisesRegex(ValueError, "Dois arquivos"):
            load.main(["--partial"])

    def test_load_and_rollback(self) -> None:
        for _ in range(2):
            self.assertEqual(load.main(["--partial", "AC"]), 0)
        with connect() as conn:
            self.assertEqual(conn.execute(
                "SELECT validos, brancos, nulos, qt_abstencoes FROM bi.vw_resumo_municipio"
            ).fetchone(), (8, 2, 0, 2))
            self.assertTrue(conn.execute("SELECT parcial FROM bi.carga").fetchone()[0])
        for changes, pattern in [
            ({"ANO_ELEICAO": "2022"}, "ano_eleicao"),
            ({"NR_TURNO": "1"}, "nr_turno"),
            ({"SG_UF": "AL"}, "uf_arquivo"),
            ({"QT_APTOS": "11"}, "Seção inconsistente"),
            ({"QT_VOTOS": "-1"}, "quantidade inválida"),
        ]:
            with self.subTest(changes=changes):
                self.write_fixture(**changes)
                with self.assertRaisesRegex(psycopg.Error, pattern):
                    load.main(["--partial"])
        with patch.object(load, "UFS", {"AC", "ZZ"}):
            with self.assertRaisesRegex(ValueError, "substituir uma base nacional"):
                load.main(["--partial", "AC"])
        self.write_fixture()
        with self.path.open("a", encoding="latin-1", newline="") as f:
            csv.DictWriter(f, fieldnames=load.SRC_COLS, delimiter=";").writerow(BASE)
        with self.assertRaisesRegex(psycopg.Error, "duplicado por seção"):
            load.main(["--partial"])
        with connect() as conn:
            self.assertEqual(conn.execute(
                "SELECT SUM(qt_votos) FROM bi.votos_candidato"
            ).fetchone()[0], 10)
            with self.assertRaises(psycopg.errors.ForeignKeyViolation), conn.transaction():
                conn.execute("UPDATE bi.votos_candidato SET cd_municipio='99999'")


if __name__ == "__main__":
    unittest.main()
