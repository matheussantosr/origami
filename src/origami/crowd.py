"""Would a check on the whole crowd have noticed the traffic, and when?

For each day, take the pair of headers that brought the most distinct addresses, and its share of that day's addresses.
A service could compute this every night. It reads no message and needs no list of suspects.
"""

import json
from pathlib import Path

import duckdb

LIMIT = 0.3
"""Chosen after seeing the data. The results also give the highest ordinary day, to judge any other limit."""
START = "2024-09-01"
"""Until the day before, the group had a single conversation."""

DAILY = """
    WITH pairs AS (
        SELECT timestamp::DATE AS day, user_agent, accept_language, bool_or(signature) AS is_group,
            count(DISTINCT hashed_ip) AS addresses
        FROM traffic GROUP BY ALL
    ), days AS (
        SELECT timestamp::DATE AS day, count(DISTINCT hashed_ip) AS total FROM traffic GROUP BY day
    )
    SELECT day, max(addresses) / any_value(total) AS share, arg_max(is_group, addresses) AS is_group
    FROM pairs JOIN days USING (day) GROUP BY day ORDER BY day
"""


def summary(db: duckdb.DuckDBPyConnection, limit: float = LIMIT) -> dict[str, object]:
    days = db.sql(DAILY).fetchall()
    before = [share for day, share, _ in days if str(day) < START]
    after = [(day, share, is_group) for day, share, is_group in days if str(day) >= START]
    alarms = [(day, share, is_group) for day, share, is_group in after if share > limit]
    first = alarms[0][0] if alarms else None
    [(group, late)] = db.execute(
        "SELECT count(*), count(*) FILTER (timestamp::DATE > ?) FROM traffic WHERE signature", [first]
    ).fetchall()
    return {
        "limit": limit,
        "ordinary_days": len(before),
        "ordinary_highest": max(before),
        "ordinary_alarms": sum(share > limit for share in before),
        "first_alarm": str(first) if first else None,
        "first_share": alarms[0][1] if alarms else None,
        "days_after": len(after),
        "alarms_after": len(alarms),
        "alarms_from_other_pairs": sum(not is_group for _, _, is_group in alarms),
        "group_conversations_after_first_alarm": late / group if group else None,
    }


def main() -> None:
    with duckdb.connect("data/traffic.duckdb", read_only=True) as db:
        found = summary(db)
        days = db.sql(DAILY).fetchall()
    Path("results/crowd.json").write_text(json.dumps(found, indent=2) + "\n")
    rows = [f"{(day - days[0][0]).days} {100 * share:.1f}" for day, share, _ in days]
    folder = Path("paper/figures")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "crowd.dat").write_text("day share\n" + "\n".join(rows) + "\n")
    print(json.dumps(found, indent=2))


if __name__ == "__main__":
    main()
