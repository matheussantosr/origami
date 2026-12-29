"""Check the upper bound on real traffic: how it is computed, and how often it holds when the truth is known.

The model: each conversation in the group has a random address with chance 1 - r, and otherwise comes from the same
countries as the addresses outside the group. The bound is the largest r whose log-likelihood is within 1.353 of the
best one, which is a one-sided 95% limit. Here we plant known shares of real traffic and count how often it covers them.

Run with: uv run --locked python -m origami.bound   (after origami.geolite, which prepares the files)
"""

import json
from collections import Counter
from pathlib import Path

import duckdb
import numpy as np

from origami.geolite import NOWHERE, SNAPSHOTS, expected_counts

DROP = 1.645**2 / 2
GRID = np.arange(0, 5_001) / 100_000
FLOOR = 1e-9  # So that a country missing from both maps does not decide everything.


def bounds(counts: np.ndarray, random: np.ndarray, real: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Best fit and one-sided 95% upper bound for each row of counts."""
    mix = np.maximum((1 - GRID)[:, None] * random + GRID[:, None] * real, FLOOR)
    fit = counts @ np.log(mix).T
    best = fit.argmax(axis=1)
    inside = fit >= fit.max(axis=1, keepdims=True) - DROP
    return GRID[best], GRID[len(GRID) - 1 - inside[:, ::-1].argmax(axis=1)]


def main() -> None:
    folder = Path("data/reference/geolite")
    spaces = {date: json.loads((folder / f"{date}.json").read_text()) for date in SNAPSHOTS}
    looked_up = "(SELECT max(d) FROM unnest($dates) s(d) WHERE d <= strftime(timestamp, '%Y-%m-%d'))"
    with duckdb.connect("data/traffic.duckdb", read_only=True) as db:
        rows = db.execute(
            f"""SELECT {looked_up}, coalesce(country, $nowhere), count(*) FILTER (signature),
                count(DISTINCT hashed_ip) FILTER (NOT signature), count(*) FILTER (NOT signature)
            FROM traffic WHERE timestamp >= TIMESTAMP '2024-10-01' GROUP BY ALL""",
            {"dates": list(SNAPSHOTS), "nowhere": NOWHERE},
        ).fetchall()
    group, addresses, conversations, requests = Counter(), Counter(), Counter(), Counter()
    for file, country, k, a, c in rows:
        group[country] += k
        addresses[country] += a
        conversations[country] += c
        requests[file] += k
    n = sum(group.values())
    rng = np.random.default_rng(20261229)
    result: dict = {"conversations": n, "drop_in_log_likelihood": DROP, "observed": [], "planted": []}
    for generator in ("0-255, 0-255", "1-255, 0-255", "0-254, 0-254"):
        expected = expected_counts({date: s[generator] for date, s in spaces.items()}, requests)
        names = sorted(group.keys() | expected.keys() | addresses.keys())

        def shares(counts: dict, names: list[str] = names) -> np.ndarray:
            values = np.array([counts.get(name, 0) for name in names], dtype=float)
            return values / values.sum()

        random, seen = shares(expected), np.array([[group[name] for name in names]], dtype=float)
        for source, counts in (("addresses", addresses), ("conversations", conversations)):
            best, high = bounds(seen, random, shares(counts))
            result["observed"].append(
                {"generator": generator, "real_mix": source, "best": float(best[0]), "upper": float(high[0])}
            )
        if generator != "1-255, 0-255":
            continue
        real = shares(addresses)
        for planted in (0.0001, 0.0003, 0.001, 0.005, 0.02):
            counts = rng.multinomial(n, (1 - planted) * random + planted * real, size=1000).astype(float)
            best, high = bounds(counts, random, real)
            result["planted"].append({
                "real": planted, "covered": float((high >= planted - 1e-12).mean()),
                "median_best": float(np.median(best)), "median_upper": float(np.median(high)),
            })  # fmt: skip
        # What if the real part does not look like the other visitors? Plant one country at a time.
        for country in ("United States", "China", "Brazil", "Russia", "India", NOWHERE):
            only = np.array([float(name == country) for name in names])
            counts = rng.multinomial(n, 0.99 * random + 0.01 * only, size=200).astype(float)
            best, high = bounds(counts, random, real)
            result.setdefault("planted_one_country", []).append(
                {"country": country, "real": 0.01, "median_best": float(np.median(best)),
                 "median_upper": float(np.median(high)), "covered": float((high >= 0.01).mean())}
            )  # fmt: skip
    Path("results/bound.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
