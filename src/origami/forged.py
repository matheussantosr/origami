"""Were the addresses of one client real, rented from a proxy service, or made up?

Two tests that need only the hashes. If somebody draws 32 random bits for each request:

1. Repeats follow the birthday problem, and give back the size of what was drawn from: 2^32.
2. A known share falls where no user can be (private, loopback, multicast, reserved), and has no country.

A smaller pool of proxies would usually produce more repeats. Missing country data can have other causes.
"""

import ipaddress
import json
import math
from pathlib import Path

import duckdb

ALL_ADDRESSES = 2**32
# RFC 6890 and RFC 5771: addresses that never belong to a user on the public internet.
NOBODY = ("0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
          "192.168.0.0/16", "198.18.0.0/15", "224.0.0.0/3")  # fmt: skip


def nobody_share() -> float:
    return sum(ipaddress.ip_network(block).num_addresses for block in NOBODY) / ALL_ADDRESSES


def poisson_interval(count: int) -> tuple[float, float]:
    """95% interval for a count, by the Wilson-Hilferty approximation, within 1% of the exact one above 10."""
    low = count * (1 - 1 / (9 * count) - 1.96 / (3 * math.sqrt(count))) ** 3 if count else 0.0
    more = count + 1
    return low, more * (1 - 1 / (9 * more) + 1.96 / (3 * math.sqrt(more))) ** 3


def pool_size(requests: int, twice: int) -> tuple[float, float, float]:
    """How many addresses there were to draw from, given how many were drawn exactly twice.

    Counting addresses, and not pairs of requests, keeps one busy address from deciding the answer: 25 uses of the same
    one would be 300 pairs. While requests are few next to the pool, triple draws are rare.
    """
    possible = requests * (requests - 1) / 2
    low, high = poisson_interval(twice)
    return possible / twice, possible / high, possible / low


def real_share(nowhere: float, requests: int, elsewhere: float) -> float:
    """Approximate one-sided 95% upper bound on ordinary traffic under a two-group model.

    Real visitors almost always have a country. Each of them would pull the share without one below what chance gives.
    """
    expected = nobody_share()
    lowest = nowhere - 1.645 * math.sqrt(nowhere * (1 - nowhere) / requests)
    return max(0.0, (expected - lowest) / (expected - elsewhere))


def measure(db: duckdb.DuckDBPyConnection) -> dict:
    def one(query: str) -> tuple:
        row = db.execute(query).fetchone()
        assert row is not None
        return row

    total, addresses = one("SELECT count(*), count(DISTINCT hashed_ip) FROM traffic")
    found, found_addresses, single_turn, in_template = one("""
        SELECT count(*), count(DISTINCT hashed_ip), avg((turn = 1)::INT), avg(template::INT)
        FROM traffic WHERE signature""")
    # Exclude traffic before October 2024: volume was tiny and a few addresses were used over and over.
    requests, twice, more, busiest = one("""
        SELECT sum(k), count(*) FILTER (k = 2), count(*) FILTER (k > 2), max(k) FROM (
            SELECT count(*) AS k FROM traffic WHERE signature AND timestamp >= '2024-10-01' GROUP BY hashed_ip)""")
    without_country = dict(
        db.execute("""
            SELECT signature, avg((country IS NULL)::INT) FROM traffic
            WHERE timestamp >= '2024-10-01' GROUP BY 1""").fetchall()
    )
    estimate, low, high = pool_size(int(requests), twice)
    return {
        "conversations": total,
        "addresses": addresses,
        "signature": {
            "conversations": found,
            "addresses": found_addresses,
            "share_of_conversations": found / total,
            "share_of_addresses": found_addresses / addresses,
            "single_turn": single_turn,
            "in_template": in_template,
        },
        "repeats": {
            "requests": int(requests),
            "addresses_used_twice": twice,
            "addresses_used_more": more,
            "expected_pairs": math.comb(requests, 2) / ALL_ADDRESSES,
            "expected_if_random": math.comb(requests, 2)
            / ALL_ADDRESSES
            * math.exp((requests - 2) * math.log1p(-1 / ALL_ADDRESSES)),
            "busiest_address": busiest,
            "pool": estimate,
            "pool_low": low,
            "pool_high": high,
            "all_addresses": ALL_ADDRESSES,
        },
        "nowhere": {
            "expected_if_random": nobody_share(),
            "signature": without_country[True],
            "rest": without_country[False],
            "most_real_visitors": real_share(without_country[True], int(requests), without_country[False]),
        },
        "months": [
            {"month": str(m), "signature": a, "rest": b, "signature_addresses": c, "rest_addresses": d}
            for m, a, b, c, d in db.execute("""
                SELECT date_trunc('month', timestamp)::DATE, count(*) FILTER (signature),
                    count(*) FILTER (NOT signature), count(DISTINCT hashed_ip) FILTER (signature),
                    count(DISTINCT hashed_ip) FILTER (NOT signature)
                FROM traffic GROUP BY 1 ORDER BY 1""").fetchall()
        ],
        "rules": rules(db),
    }


def rules(db: duckdb.DuckDBPyConnection) -> list[dict]:
    """What each defense would have stopped: the client, and other visitors who look like an ordinary browser."""
    options = [(f"{t}+ from one address in a day", f"same_address >= {t}") for t in (5, 10, 20, 50)]
    options += [(f"text already seen from {t}+ addresses in a day", f"same_text >= {t}") for t in (5, 10, 20, 50)]
    options += [("address in no country", "country IS NULL"), ("the two headers together", "signature")]
    chosen = ", ".join(
        f"avg(coalesce({rule}, false)::INT) FILTER (signature), "
        f"avg(coalesce({rule}, false)::INT) FILTER (NOT signature AND browser)"
        for _, rule in options
    )
    row = db.execute(f"SELECT {chosen} FROM traffic WHERE timestamp >= '2024-10-01'").fetchone()
    assert row is not None
    return [{"rule": name, "client": row[2 * i], "browsers": row[2 * i + 1]} for i, (name, _) in enumerate(options)]


def main() -> None:
    with duckdb.connect("data/traffic.duckdb") as db:
        db.execute("SET memory_limit = '5GB'")
        db.execute(Path("sql/forged.sql").read_text())
        result = measure(db)
    result["source"] = {"dataset": "allenai/WildChat-4.8M", "revision": Path("data/revision.txt").read_text().strip()}
    Path("results").mkdir(exist_ok=True)
    Path("results/forged.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "months"}, indent=2))


if __name__ == "__main__":
    main()
