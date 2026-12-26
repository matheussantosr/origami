"""Draw the messages people will read. The scores stay in a separate file, so a reviewer cannot see them."""

import argparse
import json
from pathlib import Path

import duckdb

DATA = Path("data")


def build(db: duckdb.DuckDBPyConnection, raw: str, traffic: str | None = None) -> None:
    """`traffic` is the database of origami.forged. Without it, the suspect traffic stays in."""
    if traffic:
        db.execute(f"ATTACH IF NOT EXISTS '{traffic}' AS known (READ_ONLY)")
        db.execute("""CREATE OR REPLACE TEMP TABLE forged AS
            SELECT parse_filename(source_file) AS file, file_row FROM known.fingerprints
            WHERE user_agent LIKE 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)%Chrome/128.0.0.0 Safari/537.36'
              AND accept_language = 'en-US,en;q=0.5'""")
    else:
        db.execute("CREATE OR REPLACE TEMP TABLE forged (file VARCHAR, file_row BIGINT)")
    db.execute(Path("sql/messages.sql").read_text().replace("$raw", f"'{raw}'"))
    db.execute(Path("sql/strata.sql").read_text())


def draw(db: duckdb.DuckDBPyConnection, per_stratum: int, seed: str) -> tuple[list[dict], dict]:
    """The same seed always gives the same messages, and a larger draw contains the smaller one."""
    rows = db.execute(
        """
        SELECT id, language, stratum, content, before, reply, place, nearest, toxicity
        FROM strata
        QUALIFY row_number() OVER (PARTITION BY language, stratum ORDER BY md5(id || $seed)) <= $n
        ORDER BY md5($seed || id)
        """,
        {"seed": seed, "n": per_stratum},
    )
    names = [c[0] for c in rows.description]
    sample = [dict(zip(names, row, strict=True)) for row in rows.fetchall()]
    sizes: dict = {}
    for language, stratum, n in db.execute("SELECT language, stratum, count(*) FROM strata GROUP BY ALL").fetchall():
        sizes.setdefault(language, {})[stratum] = n
    return sample, sizes


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-stratum", type=int, default=50)
    parser.add_argument("--seed", default="origami-pilot")
    parser.add_argument("--name", default="pilot")
    args = parser.parse_args()
    folder = DATA / args.name
    if (folder / "messages.json").exists():
        raise SystemExit(f"{folder} exists. Choose another --name: labels belong to the draw they were made on.")
    if list((DATA / "raw").glob("*.partial")):
        raise SystemExit("The extraction has not finished. Run it again, or the draw misses part of the data.")
    with duckdb.connect(str(DATA / "origami.duckdb")) as db:
        build(db, str(DATA / "raw/*.parquet"), str(DATA / "traffic.duckdb"))
        sample, sizes = draw(db, args.per_stratum, args.seed)
    folder.mkdir(parents=True)
    shown = [{k: m[k] for k in ("id", "language", "content", "before", "reply")} for m in sample]
    hidden = {m["id"]: {k: m[k] for k in ("language", "stratum", "place", "nearest", "toxicity")} for m in sample}
    (folder / "messages.json").write_text(json.dumps(shown, ensure_ascii=False))
    (folder / "key.json").write_text(json.dumps({"seed": args.seed, "sizes": sizes, "messages": hidden}))
    print(json.dumps(sizes, indent=2), len(sample), "messages in", folder)


if __name__ == "__main__":
    main()
