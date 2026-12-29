"""Reproduce two published descriptions of WildChat-4.8M, then repeat them without the group.

- Hicke and Tomlinson (arXiv 2605.29018, section 3.2): the addresses they treat as users, after their filter.
- Ma et al. (arXiv 2609.28990, section 4.1): the languages of conversations marked Australia.

Needs `python -m origami.extract states`.
"""

import json
from pathlib import Path

import duckdb

from origami.robustness import table

HICKE = {"addresses": 1_830_631, "conversations": 2_522_330, "addresses_removed": 3_099}
MA = {"conversations": 37_845, "languages": 65, "English": 0.607, "Persian": 0.113, "Chinese": 0.057,
      "Russian": 0.048, "French": 0.043, "Yoruba": 0.031}  # fmt: skip


def shared_network_filter(db: duckdb.DuckDBPyConnection, where: str = "true") -> dict:
    """At most 161 conversations and three countries, states and languages per address."""
    return table(
        db,
        f"""WITH per_address AS (
            SELECT count(*) AS n, count(*) FILTER (signature) AS client,
                count(*) <= 161 AND count(DISTINCT country) <= 3 AND count(DISTINCT state) <= 3
                    AND count(DISTINCT language) <= 3 AS kept
            FROM placed WHERE {where} GROUP BY hashed_ip)
        SELECT count(*) FILTER (kept) AS addresses, (sum(n) FILTER (kept))::BIGINT AS conversations,
            count(*) FILTER (NOT kept) AS addresses_removed, (sum(client) FILTER (kept))::BIGINT AS client,
            count(*) FILTER (kept AND n = 1) / count(*) FILTER (kept) AS used_once
        FROM per_address""",
    )[0]


def languages(db: duckdb.DuckDBPyConnection, country: str, where: str = "true") -> dict:
    """Conversations, detected languages, and the share of each language that the paper names."""
    named = [k for k in MA if k not in ("conversations", "languages")]
    shares = ", ".join(f"avg((language = '{name}')::INT) AS \"{name}\"" for name in named)
    return table(
        db,
        f"""SELECT count(*) AS conversations, count(DISTINCT language) AS languages, {shares},
            count(DISTINCT hashed_ip) AS addresses, avg((turn = 1)::INT) AS single_turn
        FROM placed WHERE country = '{country}' AND {where}""",
    )[0]


def main() -> None:
    with duckdb.connect("data/traffic.duckdb", read_only=True) as db:
        db.execute("SET memory_limit = '4GB'")
        db.execute("""CREATE TEMP TABLE placed AS
            SELECT hashed_ip, country, state, language, turn, signature
            FROM traffic JOIN read_parquet('data/states/*.parquet') USING (source_file, file_row)""")
        result = {
            "hicke_tomlinson": {
                "published": HICKE,
                "reproduced": shared_network_filter(db),
                "without_group": shared_network_filter(db, "NOT signature"),
            },
            "ma_australia": {
                "published": MA,
                "reproduced": languages(db, "Australia"),
                "without_group": languages(db, "Australia", "NOT signature"),
                "group_only": languages(db, "Australia", "signature"),
            },
        }
    Path("results/published.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
