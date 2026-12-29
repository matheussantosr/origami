"""Copy from WildChat what the study needs: "raw" is all Portuguese and 3% of English, "fingerprints" is a short row
for every conversation, and "states" adds the recorded state.

The rows are filtered while they stream, so the source dataset is never stored. Each source file is saved on its own,
and a run that stops picks up where it left off.
"""

import argparse
import json
import ssl
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import certifi
import duckdb

REPO = "allenai/WildChat-4.8M"
DATA = Path("data")
QUERIES = {
    "raw": Path("sql/extract.sql"),
    "fingerprints": Path("sql/fingerprints.sql"),
    "states": Path("sql/states.sql"),
}


def source_files() -> tuple[str, list[str]]:
    """The dataset's current revision and its files, so that every row comes from the same version."""
    trusted = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(f"https://huggingface.co/api/datasets/{REPO}", context=trusted) as response:
        info = json.load(response)
    names = sorted(f["rfilename"] for f in info["siblings"] if f["rfilename"].endswith(".parquet"))
    return info["sha"], names


def extract(what: str, revision: str, name: str) -> str:
    target = DATA / what / Path(name).name
    if target.exists():
        return f"{target.name} already here"
    url = f"https://huggingface.co/datasets/{REPO}/resolve/{revision}/{name}"
    partial = target.with_suffix(".partial")
    for attempt in range(5):
        try:
            with duckdb.connect() as db:
                db.execute(
                    "INSTALL httpfs; LOAD httpfs; SET threads = 2; SET memory_limit = '500MB'; SET http_timeout = 120"
                )
                db.execute(QUERIES[what].read_text().replace("$source", f"'{url}'").replace("$target", f"'{partial}'"))
            partial.rename(target)
            return target.name
        except (duckdb.HTTPException, duckdb.IOException):
            if attempt == 4:
                raise
            time.sleep(5 * 2**attempt)
    raise AssertionError("unreachable")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("what", choices=QUERIES)
    what = parser.parse_args().what
    (DATA / what).mkdir(parents=True, exist_ok=True)
    pinned = Path("data/revision.txt")
    revision, names = source_files()
    if pinned.exists() and pinned.read_text().strip() != revision:
        raise SystemExit("The dataset changed since the first run. Remove data/ to start over.")
    pinned.write_text(revision + "\n")
    with ThreadPoolExecutor(3) as pool:
        for done, result in enumerate(pool.map(lambda n: extract(what, revision, n), names), 1):
            print(f"{done}/{len(names)} {result}", flush=True)


if __name__ == "__main__":
    main()
