"""Try to break the finding in forged.py, and measure what the group changes.

Prints and writes aggregates only. Public reference files are downloaded once to data/reference/, which git ignores.
"""

import csv
import gzip
import ipaddress
import json
import math
import ssl
import urllib.request
from collections import Counter
from pathlib import Path

import certifi
import duckdb
import numpy as np

from origami.forged import ALL_ADDRESSES, NOBODY, nobody_share, poisson_interval, real_share

START = "TIMESTAMP '2024-10-01'"
CHROME = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{}.0.0.0 Safari/537.36"
)
REFERENCE = {
    # Address space by country of registration, as of November 2024.
    "nro": "https://ftp.ripe.net/pub/stats/ripencc/nro-stats/20241101/nro-delegated-stats",
    # Address space by geolocation (DB-IP Lite, CC BY 4.0). Old months are taken down, so this is a later month than the
    # data. The site refuses Python's downloader: put the file in data/reference/ by hand, or the comparison is skipped.
    "dbip": "https://download.db-ip.com/free/dbip-country-lite-2026-12.csv.gz",
    # Country codes and names.
    "names": "https://download.geonames.org/export/dump/countryInfo.txt",
}
OTHER_NAMES = {
    "TR": "Türkiye", "PS": "Palestine", "RE": "Réunion", "CW": "Curaçao", "CD": "DR Congo", "CG": "Congo Republic",
    "AX": "Åland Islands", "VC": "St Vincent and Grenadines", "KN": "St Kitts and Nevis", "TL": "Timor-Leste",
    "BQ": "Bonaire, Sint Eustatius, and Saba", "VA": "Vatican City", "FM": "Federated States of Micronesia",
    "ST": "São Tomé and Príncipe",
}  # fmt: skip


# Statistics


def poisson_tail(count: int, expected: float) -> float:
    """P(X <= count)."""
    return min(1.0, sum(math.exp(k * math.log(expected) - expected - math.lgamma(k + 1)) for k in range(count + 1)))


def poisson_p(count: int, expected: float) -> float:
    """Two-sided exact p-value: twice the smaller tail."""
    below = poisson_tail(count, expected)
    above = 1 - (poisson_tail(count - 1, expected) if count else 0.0)
    return min(1.0, 2 * min(below, above))


def share(hits: int, n: int) -> tuple[float, float, float]:
    """A share with its 95% Wilson interval."""
    p, z = hits / n, 1.96
    middle = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return p, middle - half, middle + half


def share_p(hits: int, n: int, expected: float) -> float:
    """Two-sided normal p-value for a share. Every group tested here expects more than 100 hits."""
    z = (hits / n - expected) / math.sqrt(expected * (1 - expected) / n)
    return math.erfc(abs(z) / math.sqrt(2))


def holm(p_values: list[float]) -> list[float]:
    """Adjust p-values for the number of tests, without assuming that the tests are independent."""
    adjusted, highest = [0.0] * len(p_values), 0.0
    for rank, i in enumerate(sorted(range(len(p_values)), key=p_values.__getitem__)):
        highest = max(highest, min(1.0, (len(p_values) - rank) * p_values[i]))
        adjusted[i] = highest
    return adjusted


def pairs_within(times: np.ndarray, seconds: int) -> int:
    """How many pairs of requests are at most this far apart."""
    times = np.sort(times)
    return int((np.searchsorted(times, times + seconds, side="right") - np.arange(len(times)) - 1).sum())


def most_real_by_repeats(requests: int, twice: int, pool: int) -> float:
    """95% upper bound on the share of requests from a real pool of this size, judging only by repeats.

    Requests x from the pool add x^2/2P pairs, and the others make (n-x)^2/2M. Find the largest x that the count allows.
    """
    low, high = float(twice), 2.0 * twice + 10
    while high - low > 1e-6:
        middle = (low + high) / 2
        low, high = (middle, high) if poisson_tail(twice, middle) > 0.05 else (low, middle)
    a = 1 / (2 * ALL_ADDRESSES) + 1 / (2 * pool)
    b = -requests / ALL_ADDRESSES
    c = requests**2 / (2 * ALL_ADDRESSES) - low
    if b * b < 4 * a * c:
        return 0.0
    return min(1.0, max(0.0, (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a) / requests))


def nobody_share_for(first: int, last: int) -> float:
    """Share of special addresses when each of the four numbers is drawn from first..last instead of 0..255."""
    values = last - first + 1
    total = 0.0
    for block in map(ipaddress.ip_network, NOBODY):
        ranges = zip(block.network_address.packed, block.broadcast_address.packed, strict=True)
        total += math.prod(max(0, min(b, last) - max(a, first) + 1) / values for a, b in ranges)
    return total


def distance(a: dict, b: dict) -> float:
    """Share of one distribution that would have to move to turn it into the other (total variation)."""
    x, y = sum(a.values()), sum(b.values())
    return sum(abs(a.get(k, 0) / x - b.get(k, 0) / y) for k in a.keys() | b.keys()) / 2


# Reference data


def reference(name: str) -> bytes | None:
    path = Path("data/reference") / REFERENCE[name].rsplit("/", 1)[1]
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        context = ssl.create_default_context(cafile=certifi.where())
        try:
            with urllib.request.urlopen(REFERENCE[name], context=context, timeout=300) as response:
                path.write_bytes(response.read())
        except OSError as error:
            print(f"Skipping {name}: {error}")
            return None
    return path.read_bytes()


def registered(lines: list[str]) -> tuple[Counter, float, float]:
    """IPv4 addresses by country code, the share reserved by IANA, and the share registries hold unassigned."""
    countries, iana, idle = Counter(), 0, 0
    for line in lines:
        fields = line.split("|")
        if len(fields) < 7 or fields[2] != "ipv4" or fields[3] == "*":
            continue
        if fields[6] == "assigned":
            countries[fields[1]] += int(fields[4])
        elif fields[0] == "iana":
            iana += int(fields[4])
        else:
            idle += int(fields[4])
    return countries, iana / ALL_ADDRESSES, idle / ALL_ADDRESSES


def geolocated(rows: list[list[str]]) -> Counter:
    countries = Counter()
    for first, last, code in rows:
        if ":" not in first:
            countries[code] += int(ipaddress.IPv4Address(last)) - int(ipaddress.IPv4Address(first)) + 1
    return countries


# The measurements


def table(db: duckdb.DuckDBPyConnection, query: str) -> list[dict]:
    result = db.execute(query)
    names = [d[0] for d in result.description]
    return [dict(zip(names, row, strict=True)) for row in result.fetchall()]


def strata(db: duckdb.DuckDBPyConnection) -> list[dict]:
    """The two tests in each part of the group. "touching" also counts repeats shared with another part."""
    db.execute(f"""
        CREATE TEMP TABLE client AS
        SELECT *, count(*) OVER (PARTITION BY hashed_ip) AS uses,
            CASE WHEN count(*) OVER (PARTITION BY language) >= 10000 THEN language ELSE 'all others' END
                AS big_language,
            CASE WHEN count(*) OVER (PARTITION BY model) >= 1000 THEN model ELSE 'all others' END AS big_model
        FROM traffic WHERE signature AND timestamp >= {START}""")
    total = table(db, "SELECT count(*) AS n FROM client")[0]["n"]
    parts = {
        "all": "'all'",
        "month": "strftime(timestamp, '%Y-%m')",
        "template": "CASE WHEN template THEN 'inside' ELSE 'outside' END",
        "model": "big_model",
        "language": "big_language",
    }
    found = []
    for kind, part in parts.items():
        for row in table(
            db,
            f"""
            SELECT part, sum(k) AS n, count(*) FILTER (k = 2 AND uses = 2) AS within,
                count(*) FILTER (uses = 2) AS touching, sum(missing) AS missing
            FROM (SELECT {part} AS part, hashed_ip, any_value(uses) AS uses, count(*) AS k,
                    sum((country IS NULL)::INT) AS missing FROM client GROUP BY ALL)
            GROUP BY part ORDER BY part""",
        ):
            n, within, touching, missing = (int(row[k]) for k in ("n", "within", "touching", "missing"))
            if n < 1000:  # The 25 o1 conversations and a few hundred others: too few to test.
                continue
            pairs = math.comb(n, 2) / ALL_ADDRESSES
            all_pairs = pairs + n * (total - n) / ALL_ADDRESSES
            rate, low, high = share(missing, n)
            found.append({
                "kind": kind, "part": row["part"], "conversations": n,
                "twice": within, "twice_interval": poisson_interval(within), "twice_expected": pairs,
                "twice_p": poisson_p(within, pairs),
                "touching": touching, "touching_expected": all_pairs, "touching_p": poisson_p(touching, all_pairs),
                "missing": rate, "missing_interval": (low, high), "missing_p": share_p(missing, n, nobody_share()),
            })  # fmt: skip
    return found


def cutoffs(db: duckdb.DuckDBPyConnection) -> list[dict]:
    """The October start was chosen after seeing the data. What do other starts give?"""
    found = []
    for start in ("2024-08-01", "2024-09-24", "2024-10-01", "2024-11-01", "2025-01-01"):
        row = table(
            db,
            f"""SELECT sum(k)::BIGINT AS n, count(*) FILTER (k = 2) AS twice, count(*) FILTER (k > 2) AS more,
                sum(missing)::BIGINT AS missing
            FROM (SELECT count(*) AS k, sum((country IS NULL)::INT) AS missing FROM traffic
                WHERE signature AND timestamp >= TIMESTAMP '{start}' GROUP BY hashed_ip)""",
        )[0]
        expected = math.comb(row["n"], 2) / ALL_ADDRESSES
        found.append({"start": start, "conversations": row["n"], "twice": row["twice"], "expected": expected,
                      "twice_p": poisson_p(row["twice"], expected), "more": row["more"],
                      "missing": row["missing"] / row["n"],
                      "missing_p": share_p(row["missing"], row["n"], nobody_share())})  # fmt: skip
    return found


def hashing(db: duckdb.DuckDBPyConnection) -> dict:
    """Is one fixed function applied to every address, in the group and outside it, in every period?"""
    times = db.execute("SELECT epoch(timestamp)::BIGINT AS t FROM client").fetchnumpy()["t"]
    requests = len(times)
    twice = table(
        db,
        """SELECT count(*) AS n, count(*) FILTER (months = 1) AS same_month, count(*) FILTER (gap <= 86400) AS day,
            count(*) FILTER (gap <= 3600) AS hour, count(*) FILTER (countries = 1) AS same_country,
            count(*) FILTER (missing = 2) AS both_missing
        FROM (SELECT epoch(max(timestamp))::BIGINT - epoch(min(timestamp))::BIGINT AS gap,
                count(DISTINCT date_trunc('month', timestamp)) AS months, sum((country IS NULL)::INT) AS missing,
                count(DISTINCT coalesce(country, '')) AS countries
            FROM client WHERE uses = 2 GROUP BY hashed_ip)""",
    )[0]
    same_month = sum(
        math.comb(r["n"], 2)
        for r in table(db, "SELECT count(*) AS n FROM client GROUP BY date_trunc('month', timestamp)")
    )
    gaps = [
        ("same month", twice["same_month"], same_month),
        ("different months", twice["n"] - twice["same_month"], math.comb(requests, 2) - same_month),
        ("within a day", twice["day"], pairs_within(times, 86400)),
        ("within an hour", twice["hour"], pairs_within(times, 3600)),
    ]
    shared = table(
        db,
        """WITH others AS (SELECT hashed_ip, count(DISTINCT country) AS countries, any_value(country) AS country
                FROM traffic WHERE NOT signature GROUP BY 1),
            ours AS (SELECT hashed_ip, any_value(country) AS country FROM client GROUP BY 1)
        SELECT (SELECT count(*) FROM others) AS outside, count(*) AS shared,
            count(*) FILTER (o.countries = 1 AND o.country = c.country) AS same_country
        FROM others o JOIN ours c USING (hashed_ip)""",
    )[0]
    expected = requests * shared["outside"] / ALL_ADDRESSES
    both, both_expected = twice["n"] + shared["shared"], math.comb(requests, 2) / ALL_ADDRESSES + expected
    low, high = poisson_interval(both)
    return {
        "twice": twice["n"],
        "twice_same_country": twice["same_country"],
        "twice_both_missing": twice["both_missing"],
        "gaps": [{"gap": name, "observed": seen, "expected": pairs / ALL_ADDRESSES,
                  "p": poisson_p(seen, pairs / ALL_ADDRESSES)} for name, seen, pairs in gaps],
        "shared_with_outside": {**shared, "expected": expected, "p": poisson_p(shared["shared"], expected),
                                "interval": poisson_interval(shared["shared"])},
        "pool_from_both": [ALL_ADDRESSES * both_expected / k for k in (both, high, low)],
    }  # fmt: skip


def busiest(db: duckdb.DuckDBPyConnection) -> dict:
    return table(
        db,
        f"""SELECT count(*) FILTER (signature AND timestamp >= {START}) AS uses,
            count(*) FILTER (signature) AS uses_ever,
            count(*) FILTER (NOT signature) AS uses_outside, min(timestamp)::DATE::VARCHAR AS first,
            max(timestamp)::DATE::VARCHAR AS last, count(DISTINCT country) AS countries,
            count(*) FILTER (template) AS in_template, count(DISTINCT left(opening, 80)) AS openings,
            count(*) FILTER (signature AND timestamp >= {START} AND model LIKE 'o1%') AS o1,
            (SELECT count(*) FROM client WHERE model LIKE 'o1%') AS o1_in_group
        FROM traffic WHERE hashed_ip = (SELECT hashed_ip FROM client WHERE uses > 2 GROUP BY 1)""",
    )[0]


def neighbors(db: duckdb.DuckDBPyConnection) -> dict:
    """Do other header pairs behave the same? And how much could be hidden anywhere outside the group?"""
    columns = """count(*) AS conversations, count(DISTINCT hashed_ip) AS addresses,
        count(*) FILTER (country IS NULL) AS missing"""
    near = table(
        db,
        f"""SELECT user_agent, accept_language, {columns} FROM traffic
        WHERE NOT signature AND timestamp >= {START} AND ((user_agent = '{CHROME.format(128)}')
            OR (accept_language = 'en-US,en;q=0.5' AND user_agent LIKE '%Chrome/%')
            OR (user_agent = 'Mozilla/5.0' AND accept_language IS NULL))
        GROUP BY 1, 2 HAVING conversations >= 200 ORDER BY conversations DESC""",
    )
    for row in near:
        row["missing_share"] = share(row["missing"], row["conversations"])
    alike = table(
        db,
        f"""SELECT user_agent, accept_language, {columns}, min(timestamp)::DATE::VARCHAR AS first,
            max(timestamp)::DATE::VARCHAR AS last FROM traffic WHERE NOT signature
        GROUP BY 1, 2 HAVING conversations >= 100 AND addresses >= 0.9 * conversations
            AND missing >= 0.05 * conversations ORDER BY conversations DESC""",
    )
    rest = table(db, f"SELECT {columns} FROM traffic WHERE NOT signature AND timestamp >= {START}")[0]
    return {"near": near, "alike": alike, "rest": rest, "most_hidden": rest["missing"] / nobody_share()}


def countries(db: duckdb.DuckDBPyConnection) -> dict:
    """Does the group look like the map of address space, or like the other users?"""
    rows = table(
        db,
        f"""SELECT country, count(*) FILTER (signature) AS client,
            count(DISTINCT hashed_ip) FILTER (NOT signature) AS others
        FROM traffic WHERE timestamp >= {START} AND country IS NOT NULL GROUP BY 1""",
    )
    client = {r["country"]: r["client"] for r in rows}
    others = {r["country"]: r["others"] for r in rows}
    result: dict = {"distance": {"other addresses": distance(client, others)}}
    names_file, nro_file, dbip_file = reference("names"), reference("nro"), reference("dbip")
    if names_file is None or nro_file is None:
        return result
    lines = (line.split("\t") for line in names_file.decode().splitlines() if not line.startswith("#"))
    names = {fields[0]: fields[4] for fields in lines} | OTHER_NAMES
    space, iana, idle = registered(nro_file.decode().splitlines())
    sources = {"registered space": space}
    result["special_share"] = {
        "list_in_forged": nobody_share(),
        "reserved_by_iana": iana,
        "registries_unassigned": idle,
    }
    if dbip_file is not None:
        located = geolocated(list(csv.reader(gzip.decompress(dbip_file).decode().splitlines())))
        result["special_share"]["no_country_in_dbip"] = located.pop("ZZ") / ALL_ADDRESSES
        sources["geolocated space"] = located
    maps = {k: {names.get(code, code): n for code, n in v.items()} for k, v in sources.items()}
    for name, space_by_name in maps.items():
        result["distance"][name] = distance(client, space_by_name)
    if len(maps) == 2:
        result["distance"]["between the two maps"] = distance(*maps.values())
    maps = {"client": client, **maps, "other addresses": others}
    top = sorted(client, key=client.__getitem__, reverse=True)[:8] + ["India", "Russia"]
    result["top"] = [
        {"country": c, **{k: v.get(c, 0) / sum(v.values()) for k, v in maps.items()}} for c in dict.fromkeys(top)
    ]
    return result


def consequences(db: duckdb.DuckDBPyConnection) -> dict:
    """The same descriptive numbers with every conversation, and without the group."""
    result = {}
    for name, rows in (("with", "true"), ("without", "NOT signature")):
        for period, dates in (("all", "true"), ("since_october_2024", f"timestamp >= {START}")):
            where = f"WHERE {rows} AND {dates}"
            summary = table(
                db,
                f"""SELECT sum(k)::BIGINT AS conversations, count(*) AS addresses, sum(k) / count(*) AS per_address,
                    avg((k = 1)::INT) AS used_once, sum(single) / sum(k) AS single_turn
                FROM (SELECT count(*) AS k, count(*) FILTER (turn = 1) AS single FROM traffic {where}
                    GROUP BY hashed_ip)""",
            )[0]
            for key, column in (("countries", "country"), ("languages", "language")):
                for unit, count in (("conversations", "count(*)"), ("addresses", "count(DISTINCT hashed_ip)")):
                    summary[f"{key}_by_{unit}"] = table(
                        db,
                        f"""SELECT {column} AS name, {count} AS n FROM traffic {where} GROUP BY 1
                        ORDER BY n DESC LIMIT 12""",
                    )
            summary["yoruba"] = table(db, f"SELECT count(*) AS n FROM traffic {where} AND language = 'Yoruba'")[0]["n"]
            result.setdefault(period, {})[name] = summary
        result.setdefault("months", {})[name] = table(
            db,
            f"""SELECT strftime(timestamp, '%Y-%m') AS month, count(*) AS conversations,
                count(DISTINCT hashed_ip) AS addresses FROM traffic WHERE {rows} GROUP BY 1 ORDER BY 1""",
        )
    # The address filter of Hicke and Tomlinson, without its limit on states, which this table does not have.
    result["published_filter"] = table(
        db,
        """SELECT count(*) AS conversations, count(DISTINCT hashed_ip) AS addresses,
            count(*) FILTER (signature) AS client, (SELECT count(*) FROM traffic WHERE signature) AS client_before
        FROM traffic WHERE hashed_ip IN (SELECT hashed_ip FROM traffic GROUP BY 1
            HAVING count(*) <= 161 AND count(DISTINCT country) <= 3 AND count(DISTINCT language) <= 3)""",
    )[0]
    return result


def main() -> None:
    with duckdb.connect("data/traffic.duckdb", read_only=True) as db:
        db.execute("SET memory_limit = '4GB'")
        db.execute("SET threads = 4")
        result = {
            "strata": strata(db),
            "cutoffs": cutoffs(db),
            "hashing": hashing(db),
            "busiest": busiest(db),
            "neighbors": neighbors(db),
            "countries": countries(db),
            "consequences": consequences(db),
        }
    everything = result["strata"][0]
    requests, twice = everything["conversations"], everything["twice"]
    outside = result["neighbors"]["rest"]
    elsewhere = outside["missing"] / outside["conversations"]
    # If the unknown geolocation database gave no country to space that registries hold unassigned, chance alone would
    # leave more addresses without one, and more real traffic could hide in the gap.
    wider = nobody_share() + result["countries"].get("special_share", {}).get("registries_unassigned", 0.0)
    lowest = everything["missing"] - 1.645 * math.sqrt(everything["missing"] * (1 - everything["missing"]) / requests)
    result["mixture"] = {
        "most_real_if_unassigned_space_has_no_country": (wider - lowest) / (wider - elsewhere),
        "most_real_by_country": real_share(everything["missing"], requests, elsewhere),
        "most_real_by_repeats": {
            str(pool): most_real_by_repeats(requests, twice, pool)
            for pool in (1_000_000, 10_000_000, 70_000_000, 1_000_000_000)
        },
    }
    result["generators"] = {f"{a}-{b}": nobody_share_for(a, b) for a, b in ((0, 255), (1, 255), (1, 254), (0, 254))}
    # One correction for every p-value reported, whether or not it came out well.
    tests = [(row, key) for row in result["strata"] for key in ("twice_p", "touching_p", "missing_p")]
    tests += [(row, key) for row in result["cutoffs"] for key in ("twice_p", "missing_p")]
    tests += [(row, "p") for row in result["hashing"]["gaps"]] + [(result["hashing"]["shared_with_outside"], "p")]
    for (row, key), adjusted in zip(tests, holm([row[key] for row, key in tests]), strict=True):
        row[f"{key}_holm"] = adjusted
    result["tests"] = {"number": len(tests), "below_0.05": sum(row[key] < 0.05 for row, key in tests),
                       "below_0.05_after_holm": sum(row[f"{key}_holm"] < 0.05 for row, key in tests)}  # fmt: skip
    result["reference"] = REFERENCE
    Path("results/robustness.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(result["tests"]))


if __name__ == "__main__":
    main()
