"""Draw the repeated texts that a person will judge, and keep what the rule knows about them in a separate file."""

import json
from pathlib import Path

import duckdb


def draw(raw: str, per_stratum: int) -> tuple[list[dict], dict]:
    query = Path("sql/template_sample.sql").read_text().replace("$raw", f"'{raw}'").replace("$n", str(per_stratum))
    with duckdb.connect() as db:
        db.execute("SET memory_limit = '5GB'")
        rows = db.execute(query)
        names = [c[0] for c in rows.description]
        found = [dict(zip(names, row, strict=True)) for row in rows.fetchall()]
    shown = [{"id": r["id"], "content": "\n\n────────────\n\n".join(r["texts"])} for r in found]
    return shown, {r["id"]: {k: v for k, v in r.items() if k not in ("id", "texts")} for r in found}


def main() -> None:
    folder = Path("data/templates")
    if folder.exists():
        raise SystemExit("data/templates exists. Its labels belong to that draw.")
    shown, hidden = draw("data/raw/*.parquet", 20)
    folder.mkdir()
    (folder / "messages.json").write_text(json.dumps(shown, ensure_ascii=False))
    (folder / "key.json").write_text(json.dumps(hidden, ensure_ascii=False))
    print(len(shown), "repeated texts to judge")


if __name__ == "__main__":
    main()
