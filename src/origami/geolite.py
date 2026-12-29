"""Predict the countries of random addresses with the same geolocation files the dataset used, and compare.

The dataset's release code (github.com/da03/wildchat, hash_ips and download_mmdb.py) looks each address up in the newest
GeoLite2-City file, from a public mirror, that is not newer than the conversation. Random IPv4 addresses therefore have
a known country mix, with nothing to adjust. The files total about 230 MB and stay in data/reference/geolite/.

Run with: uv run --locked --with maxminddb python -m origami.geolite
This work uses GeoLite2 data created by MaxMind, available from https://www.maxmind.com.
"""

import gzip
import ipaddress
import json
import math
import ssl
import tempfile
import urllib.request
from collections import Counter
from pathlib import Path

import certifi
import duckdb

from origami.robustness import share_p

MIRROR = "https://raw.githubusercontent.com/wp-statistics/GeoLite2-City/{}/GeoLite2-City.mmdb.gz"
SNAPSHOTS = {
    "2024-09-20": "516f51703c2605a623cb4e948f1a294acebd8904",
    "2024-10-22": "d310d5e0a4e99496727260fe662b1c1dd8206b38",
    "2024-12-06": "5e85f6b52bb0f9c468a3a934ffd51857fedd690f",
    "2025-03-11": "4fb9e597d7f5a2266bc6e7ec4444b4d65bb977b8",
    "2025-04-11": "adcc8f793dc925c1751dea324a6d35d87ced9e04",
    "2025-06-10": "581d942041206ff8bc8a097609a2e615b29b7160",
    "2025-07-30": "b55075a7af719b3618b24dd35cdf9606092476da",
}
NOWHERE = "(no country)"
# Ways to write "four random numbers": the range of the first one, and of the other three.
GENERATORS = {
    "0-255, 0-255": ((0, 255), (0, 255)),
    "1-255, 0-255": ((1, 255), (0, 255)),
    "1-255, 1-255": ((1, 255), (1, 255)),
    "0-254, 0-254": ((0, 254), (0, 254)),
    "1-254, 0-255": ((1, 254), (0, 255)),
    "1-254, 1-254": ((1, 254), (1, 254)),
    "1-223, 0-255": ((1, 223), (0, 255)),
}


def possible(network: ipaddress.IPv4Network, first: tuple[int, int], rest: tuple[int, int]) -> int:
    """How many addresses of a network a generator can produce."""
    ends = zip(network.network_address.packed, network.broadcast_address.packed, (first, rest, rest, rest), strict=True)
    return math.prod(max(0, min(high, top) - max(low, bottom) + 1) for low, high, (bottom, top) in ends)


def space(date: str, commit: str) -> dict[str, dict[str, float]]:
    """For each generator, the chance that an address falls in each country, by one file."""
    import maxminddb  # Not a dependency of the project: only this script reads the files.

    folder = Path("data/reference/geolite")
    packed, counted = folder / f"{date}.mmdb.gz", folder / f"{date}.json"
    if counted.exists():
        return json.loads(counted.read_text())
    if not packed.exists():
        folder.mkdir(parents=True, exist_ok=True)
        context = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(MIRROR.format(commit), context=context, timeout=300) as response:
            packed.write_bytes(response.read())
    countries: dict[str, Counter] = {name: Counter() for name in GENERATORS}
    with tempfile.NamedTemporaryFile(suffix=".mmdb") as file:
        file.write(gzip.decompress(packed.read_bytes()))
        file.flush()
        with maxminddb.open_database(file.name) as reader:
            for network, record in reader:
                if network.version == 6:  # IPv4 comes first.
                    break
                name = record.get("country", {}).get("names", {}).get("en")
                if name:
                    for generator, ranges in GENERATORS.items():
                        countries[generator][name] += possible(network, *ranges)
    chances = {}
    for generator, (first, rest) in GENERATORS.items():
        everything = possible(ipaddress.IPv4Network("0.0.0.0/0"), first, rest)
        chances[generator] = {name: n / everything for name, n in countries[generator].items()}
        chances[generator][NOWHERE] = 1 - sum(countries[generator].values()) / everything
    counted.write_text(json.dumps(chances, ensure_ascii=False))
    return chances


def expected_counts(chances: dict[str, dict[str, float]], requests: dict[str, int]) -> dict[str, float]:
    """Expected conversations per country if every address were random. `requests` counts lookups in each file."""
    expected: Counter = Counter()
    for date, n in requests.items():
        for name, chance in chances[date].items():
            expected[name] += n * chance
    return dict(expected)


def chi_square(observed: dict[str, int], expected: dict[str, float], least: float = 5) -> tuple[float, int, float]:
    """The statistic, its degrees of freedom and its p-value (Wilson-Hilferty). Rare countries are put together."""
    pooled_seen, pooled_expected, statistic, cells = 0.0, 0.0, 0.0, 0
    for name in observed.keys() | expected.keys():
        seen, chance = observed.get(name, 0), expected.get(name, 0.0)
        if chance < least:
            pooled_seen, pooled_expected = pooled_seen + seen, pooled_expected + chance
        else:
            statistic, cells = statistic + (seen - chance) ** 2 / chance, cells + 1
    if pooled_expected:
        statistic, cells = statistic + (pooled_seen - pooled_expected) ** 2 / pooled_expected, cells + 1
    freedom = cells - 1
    spread = 2 / (9 * freedom)
    z = ((statistic / freedom) ** (1 / 3) - (1 - spread)) / math.sqrt(spread)
    return statistic, freedom, math.erfc(z / math.sqrt(2)) / 2


def most_real(observed: dict[str, int], random: dict[str, float], others: dict[str, int]) -> tuple[float, float]:
    """If a share of the group came from the same places as the other addresses: the best fit, and a 95% upper bound."""
    n, m = sum(random.values()), sum(others.values())

    def fit(real: float) -> float:
        # A tiny floor keeps a country that is missing from both maps from deciding everything.
        return sum(
            k * math.log(max((1 - real) * random.get(c, 0) / n + real * others.get(c, 0) / m, 1e-9))
            for c, k in observed.items()
        )

    grid = [i / 100_000 for i in range(5_001)]
    values = [fit(real) for real in grid]
    best = max(range(len(grid)), key=values.__getitem__)
    allowed = [g for g, v in zip(grid, values, strict=True) if v >= values[best] - 1.645**2 / 2]
    return grid[best], max(allowed)


def main() -> None:
    spaces = {date: space(date, commit) for date, commit in SNAPSHOTS.items()}
    looked_up = "(SELECT max(d) FROM unnest($dates) s(d) WHERE d <= strftime(timestamp, '%Y-%m-%d'))"
    with duckdb.connect("data/traffic.duckdb", read_only=True) as db:
        db.execute("SET memory_limit = '4GB'")
        rows = db.execute(
            f"""SELECT {looked_up} AS file, coalesce(country, $nowhere) AS country,
                count(*) FILTER (signature) AS client, count(DISTINCT hashed_ip) FILTER (NOT signature) AS others,
                count(*) FILTER (NOT signature) AS other_conversations
            FROM traffic WHERE timestamp >= TIMESTAMP '2024-10-01' GROUP BY ALL""",
            {"dates": list(SNAPSHOTS), "nowhere": NOWHERE},
        ).fetchall()
    outside = sum(row[4] for row in rows)
    nowhere_outside = sum(row[4] for row in rows if row[1] == NOWHERE)
    observed, others, requests = Counter(), Counter(), Counter()
    for file, country, client, other, _ in rows:
        observed[country] += client
        others[country] += other
        requests[file] += client
    n, other_total = sum(observed.values()), sum(others.values())
    located = {c: k for c, k in observed.items() if c != NOWHERE}
    # The upper bound of forged.real_share, with what each generator predicts in place of the reserved ranges.
    missing = observed[NOWHERE] / n
    lowest = missing - 1.645 * math.sqrt(missing * (1 - missing) / n)
    elsewhere = nowhere_outside / outside
    fits = []
    for generator in GENERATORS:
        expected = expected_counts({date: s[generator] for date, s in spaces.items()}, requests)
        nowhere = expected.pop(NOWHERE)
        scale = sum(located.values()) / sum(expected.values())
        everyone = chi_square(observed, expected | {NOWHERE: nowhere})
        # The second test ignores the missing countries, which are what tells the generators apart.
        placed = chi_square(located, {c: e * scale for c, e in expected.items()})
        best, bound = most_real(observed, expected | {NOWHERE: nowhere}, others)
        fits.append({
            "generator": generator, "no_country": nowhere / n,
            "no_country_p": share_p(observed[NOWHERE], n, nowhere / n),
            "all": dict(zip(("chi_square", "freedom", "p"), everyone, strict=True)),
            "with_a_country": dict(zip(("chi_square", "freedom", "p"), placed, strict=True)),
            "distance": sum(abs(observed[c] - expected.get(c, 0)) for c in located | expected) / 2 / n
            + abs(observed[NOWHERE] - nowhere) / 2 / n,
            "real_by_missing_country": max(0.0, (nowhere / n - lowest) / (nowhere / n - elsewhere)),
            "real_best_fit": best, "real_upper_bound": bound,
        })  # fmt: skip
    expected = expected_counts({date: s["1-255, 0-255"] for date, s in spaces.items()}, requests)
    worst = sorted(expected, key=lambda c: -abs(observed[c] - expected[c]) / math.sqrt(max(expected[c], 5)))[:8]
    top = sorted(expected, key=expected.__getitem__, reverse=True)[:9] + ["India", "Russia", "Australia"]
    result = {
        "conversations": n,
        "no_country": observed[NOWHERE] / n,
        "conversations_by_file": dict(sorted(requests.items())),
        "no_country_by_file": {date: s["0-255, 0-255"][NOWHERE] for date, s in spaces.items()},
        "generators": fits,
        "distance_from_other_addresses": sum(abs(observed[c] / n - others[c] / other_total) for c in observed | others)
        / 2,
        "example": "1-255, 0-255",
        "top": [
            {"country": c, "observed": observed[c], "expected": expected[c], "others_share": others[c] / other_total}
            for c in top
        ],
        # For the figure. Rare countries are left out.
        "countries": [
            {"country": c, "observed": observed[c] / n, "expected": e / n, "others": others[c] / other_total}
            for c, e in sorted(expected.items(), key=lambda pair: -pair[1])
            if e >= 100
        ],
        "worst": [{"country": c, "observed": observed[c], "expected": expected[c]} for c in worst],
        "source": {"mirror": MIRROR, "commits": SNAPSHOTS},
    }
    Path("results/geolite.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "source"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
