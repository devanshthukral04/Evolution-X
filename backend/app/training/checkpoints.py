import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep

from ..evolution.genome import Genome


def write_json(path: Path, document: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".tmp", dir=path.parent, delete=False
        ) as handle:
            temporary_path = Path(handle.name)
            json.dump(document, handle, indent=2, allow_nan=False)
            handle.write("\n")
        for attempt in range(6):
            try:
                temporary_path.replace(path)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                sleep(0.015 * (attempt + 1))
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def save_genome(path: Path, genome: Genome) -> None:
    write_json(path, genome.to_dict())


def load_genome(path: Path) -> Genome:
    with path.open("rb") as handle:
        data = handle.read(256 * 1024 + 1)
    if len(data) > 256 * 1024:
        raise ValueError("genome file exceeds 256 KiB")
    try:
        return Genome.from_dict(json.loads(data))
    except (UnicodeError, RecursionError) as error:
        raise ValueError("invalid genome JSON") from error
