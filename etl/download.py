"""Obtém os boletins faltantes a partir dos recursos publicados pelo TSE."""

import csv
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

CATALOG = (
    "https://dadosabertos.tse.jus.br/api/3/action/package_show"
    "?id=resultados-2026-boletim-de-urna"
)
UFS = frozenset(
    "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO ZZ".split()
)
FILE_RE = re.compile(r"^bweb_2t_([A-Z]{2})_([0-9]+)\.csv$", re.IGNORECASE)


def digest(path: Path, algorithm: str = "sha256") -> str:
    """Calcula o hash sem carregar o arquivo inteiro em memória."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def fetch_missing(directory: Path) -> None:
    """Baixa apenas UFs ausentes e verifica o SHA-512 oficial do ZIP."""
    directory.mkdir(parents=True, exist_ok=True)
    present = {m[1].upper() for p in directory.iterdir() if (m := FILE_RE.fullmatch(p.name))}
    if UFS <= present:
        return
    with urlopen(CATALOG, timeout=60) as response:
        resources = json.load(response)["result"]["resources"]

    for uf in sorted(UFS - present):
        bulletin = re.compile(rf"^{uf} - Boletim de Urna - Segundo turno - ")
        matches = [r for r in resources if bulletin.match(r["name"])]
        if len(matches) != 1:
            raise ValueError(f"{uf}: esperado um recurso oficial, encontrados {len(matches)}")
        resource, = matches
        url = resource["url"]
        archive = Path(url).name
        name = Path(archive).with_suffix(".csv").name
        checksums = [
            r["url"] for r in resources
            if r["name"].startswith(f"{uf} - Hash SHA2 - Segundo turno - ")
            and Path(r["url"]).name == archive + ".sha512"
        ]
        if not FILE_RE.fullmatch(name) or len(checksums) != 1:
            raise ValueError(f"{uf}: nome ou checksum oficial ausente para {archive}")
        with urlopen(checksums[0], timeout=60) as response:
            expected, filename = response.read().decode("ascii").split()
        if filename != archive or not re.fullmatch(r"[a-fA-F0-9]{128}", expected):
            raise ValueError(f"{uf}: checksum oficial inválido")
        with tempfile.TemporaryDirectory(dir=directory) as temp:
            zip_path = Path(temp) / archive
            with urlopen(url, timeout=60) as response, zip_path.open("wb") as out:
                shutil.copyfileobj(response, out)
            if digest(zip_path, "sha512") != expected.lower():
                raise ValueError(f"{uf}: SHA-512 do ZIP diverge do TSE")
            csv_path = Path(temp) / name
            with ZipFile(zip_path) as bundle:
                member, = [m for m in bundle.namelist() if Path(m).name == name]
                with bundle.open(member) as source, csv_path.open("wb") as out:
                    shutil.copyfileobj(source, out)
            with csv_path.open(encoding="latin-1", newline="") as source:
                records = csv.DictReader(source, delimiter=";")
                first = next(records, {})
                if tuple(first.get(k) for k in ("ANO_ELEICAO", "NR_TURNO", "SG_UF")) != (
                    "2026", "2", uf,
                ):
                    raise ValueError(f"{uf}: identificação eleitoral inválida em {name}")
            provenance = dict(url=url, resource_id=resource["id"], version=resource["name"],
                              sha512_zip=expected.lower(), sha256=digest(csv_path))
            metadata = directory / (name + ".json")
            metadata.write_text(json.dumps(provenance, ensure_ascii=False), encoding="utf-8")
            csv_path.replace(directory / name)
            print(f"{uf}: {name} ({provenance['sha256']})")


if __name__ == "__main__":
    fetch_missing(Path("data/raw"))
