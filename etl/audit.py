"""Reconcilia agregações do PostgreSQL com leitura independente dos boletins."""

import csv
from collections import Counter, defaultdict

from etl.db import connect
from etl.load import DATA_DIR
from etl.download import FILE_RE


def main() -> None:
    """Confere votos por município e número e participação por município."""
    votes = Counter()
    turnout = defaultdict(lambda: [0, 0, 0])
    city_names = defaultdict(set)
    counts = Counter()
    sections_by_uf = Counter()
    for path in sorted(DATA_DIR.glob("*.csv")):
        if not FILE_RE.fullmatch(path.name):
            continue
        counts["arquivos"] += 1
        sections = {}
        with path.open(encoding="latin-1", newline="") as stream:
            for row in csv.DictReader(stream, delimiter=";"):
                counts["linhas"] += 1
                uf = row["SG_UF"]
                city = row["CD_MUNICIPIO"]
                if row["DS_CARGO_PERGUNTA"] == "Governador":
                    counts[f"governador_{uf}"] += 1
                    continue
                city_names[row["NM_MUNICIPIO"]].add((uf, city))
                key = (uf, city, row["NR_ZONA"], row["NR_SECAO"])
                metrics = tuple(int(row[k]) for k in ("QT_APTOS", "QT_COMPARECIMENTO",
                                                     "QT_ABSTENCOES"))
                if sections.setdefault(key, metrics) != metrics:
                    raise ValueError(f"Participação conflitante: {key}")
                if row["DS_CARGO_PERGUNTA"] == "Presidente":
                    counts["presidenciais"] += 1
                    votes[uf, city, row["NR_VOTAVEL"]] += int(row["QT_VOTOS"])
        for (uf, city, _, _), metrics in sections.items():
            for i, metric in enumerate(metrics):
                turnout[uf, city][i] += metric
            counts["secoes"] += 1
            sections_by_uf[uf] += 1
    with connect() as conn:
        actual_votes = {
            (uf, city, number): n for uf, city, number, n in conn.execute(
                "SELECT sg_uf, cd_municipio, nr_votavel, qt_votos FROM bi.votos_candidato"
            )
        }
        actual_turnout = {
            (uf, city): [a, c, b] for uf, city, a, c, b in conn.execute(
                "SELECT sg_uf, cd_municipio, qt_aptos, qt_comparecimento, qt_abstencoes "
                "FROM bi.participacao"
            )
        }
    if actual_votes != dict(votes) or actual_turnout != dict(turnout):
        raise ValueError("Os boletins e as tabelas publicadas têm agregações divergentes")
    print(dict(counts))
    print("UF | seções | aptos | comparecimento | abstenções | válidos | brancos | nulos")
    by_uf = Counter()
    for (uf, _, number), total in votes.items():
        by_uf[uf, number] += total
    for uf in sorted(sections_by_uf):
        a, c, b = (sum(values) for values in zip(
            *(v for (state, _), v in turnout.items() if state == uf)
        ))
        blank, null = by_uf[uf, "95"], by_uf[uf, "96"]
        print(uf, sections_by_uf[uf], a, c, b, c - blank - null, blank, null)
    homonym = next(
        name for name, keys in sorted(city_names.items())
        if len({uf for uf, _ in keys} - {"ZZ"}) > 1
    )
    for name in ("ARACAJU", homonym):
        for uf, code in sorted(city_names[name]):
            print(name, uf, code, turnout[uf, code],
                  {n: v for (s, m, n), v in votes.items() if (s, m) == (uf, code)})
    print("Agregações por município e votável reconciliadas.")


if __name__ == "__main__":
    main()
