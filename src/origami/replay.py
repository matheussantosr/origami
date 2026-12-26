"""Replay every conversation in the order it happened, and ask what two simple defenses would have seen.

- By address: how many conversations came from this address in the last day.
- By text: how many different addresses opened with this same text in the last day.

Each conversation is judged only with what came before it, as a live system would have to.
"""

from collections import Counter, deque
from collections.abc import Iterable, Iterator
from pathlib import Path

import duckdb

DAY = 24 * 60 * 60


def replay(rows: Iterable[tuple[int, int, int | None]], window: int = DAY) -> Iterator[tuple[int, int]]:
    """For (seconds, address, text) in time order: earlier uses of the address, and other addresses with the text."""
    by_address: dict[int, deque[int]] = {}
    by_text: dict[int, tuple[deque[tuple[int, int]], Counter[int]]] = {}
    for at, address, text in rows:
        times = by_address.setdefault(address, deque())
        while times and times[0] <= at - window:
            times.popleft()
        same_address = len(times)
        times.append(at)
        others = 0
        if text is not None:
            uses, addresses = by_text.setdefault(text, (deque(), Counter()))
            while uses and uses[0][0] <= at - window:
                _, gone = uses.popleft()
                addresses[gone] -= 1
                if not addresses[gone]:
                    del addresses[gone]
            others = len(addresses) - (address in addresses)
            uses.append((at, address))
            addresses[address] += 1
        yield same_address, others


def main() -> None:
    if list(Path("data/fingerprints").glob("*.partial")):
        raise SystemExit("The extraction has not finished. Run it again first.")
    with duckdb.connect("data/traffic.duckdb") as db:
        db.execute("SET preserve_insertion_order = false")
        db.execute("""
            CREATE OR REPLACE TABLE fingerprints AS
            SELECT row_number() OVER (ORDER BY timestamp, source_file, file_row) AS n, *
            FROM read_parquet('data/fingerprints/*.parquet')
        """)
        db.execute(Path("sql/openings.sql").read_text())
        rows = db.execute("""
            SELECT epoch(timestamp)::BIGINT, dense_rank() OVER (ORDER BY hashed_ip),
                CASE WHEN length(opening) >= 60 THEN dense_rank() OVER (ORDER BY left(opening, 80)) END, n
            FROM fingerprints ORDER BY n
        """).fetchnumpy()
        columns = [c.filled(-1).tolist() if hasattr(c, "filled") else c.tolist() for c in rows.values()]
        stream = ((at, address, None if text == -1 else text) for at, address, text, _ in zip(*columns, strict=True))
        lines = Path("data/replay.csv")
        with lines.open("w") as file:
            file.write("n,same_address,same_text\n")
            for n, (a, t) in zip(columns[3], replay(stream), strict=True):
                file.write(f"{n},{a},{t}\n")
        db.execute(f"CREATE OR REPLACE TABLE replay AS SELECT * FROM read_csv('{lines}')")
        lines.unlink()
        print(db.execute("SELECT count(*), max(same_address), max(same_text) FROM replay").fetchone())


if __name__ == "__main__":
    main()
