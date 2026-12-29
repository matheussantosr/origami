"""Look for the same pattern in the earlier public release, WildChat-1M, which ends before the traffic starts.

This checks that the search does not flag ordinary traffic. It does not confirm the finding on new data: both releases
come from the same log, and they share most of their address hashes. Streams five columns and stores nothing.
"""

import json
import os
import ssl
import urllib.request
from pathlib import Path

import certifi
import duckdb

from origami.robustness import CHROME, table

REPO = "allenai/WildChat-1M"


def main() -> None:
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())
    trusted = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(f"https://huggingface.co/api/datasets/{REPO}", context=trusted) as response:
        info = json.load(response)
    names = [f["rfilename"] for f in info["siblings"] if f["rfilename"].endswith(".parquet")]
    urls = [f"https://huggingface.co/datasets/{REPO}/resolve/{info['sha']}/{name}" for name in names]
    with duckdb.connect() as db:
        db.execute("INSTALL httpfs; LOAD httpfs; SET memory_limit = '4GB'; SET threads = 4; SET http_timeout = 120")
        db.execute("SET TimeZone = 'UTC'")
        db.execute("ATTACH 'data/traffic.duckdb' AS later (READ_ONLY)")
        db.execute(
            """CREATE TABLE earlier AS SELECT timestamp, country, hashed_ip, header."user-agent" AS user_agent,
                header."accept-language" AS accept_language FROM read_parquet(?)""",
            [urls],
        )
        result = table(
            db,
            f"""SELECT count(*) AS conversations, count(DISTINCT hashed_ip) AS addresses,
                min(timestamp)::DATE::VARCHAR AS first, max(timestamp)::DATE::VARCHAR AS last,
                avg((country IS NULL)::INT) AS no_country,
                count(*) FILTER (user_agent = '{CHROME.format(128)}' AND accept_language = 'en-US,en;q=0.5') AS matches,
                count(DISTINCT hashed_ip) FILTER (hashed_ip IN (SELECT hashed_ip FROM later.fingerprints))
                    AS addresses_in_both
            FROM earlier""",
        )[0]
        # The rule of robustness.neighbors: nearly every address is used once, and many have no country.
        result["header_pairs_alike"] = table(
            db,
            """SELECT count(*) AS n FROM (SELECT count(*) AS k, count(DISTINCT hashed_ip) AS addresses,
                    count(*) FILTER (country IS NULL) AS missing FROM earlier GROUP BY user_agent, accept_language
                HAVING k >= 100 AND addresses >= 0.9 * k AND missing >= 0.05 * k)""",
        )[0]["n"]
    result["source"] = {"dataset": REPO, "revision": info["sha"]}
    Path("results/control.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
