import ipaddress
import random
from collections import Counter

import duckdb
import pytest

from origami.geolite import chi_square, expected_counts, most_real, possible
from origami.published import languages, shared_network_filter


def test_possible_counts_the_addresses_a_generator_can_reach():
    small = ipaddress.ip_network("10.0.0.0/30")
    assert possible(small, (0, 255), (0, 255)) == 4
    assert possible(small, (1, 255), (1, 255)) == 0  # The second number is always 0.
    assert possible(ipaddress.ip_network("10.1.1.0/30"), (1, 255), (1, 255)) == 3
    assert possible(ipaddress.ip_network("0.0.0.0/8"), (1, 255), (0, 255)) == 0
    assert possible(ipaddress.ip_network("0.0.0.0/0"), (1, 255), (0, 255)) == 255 * 256**3


def test_expected_counts_weight_each_file_by_its_lookups():
    assert expected_counts({"a": {"X": 1.0}, "b": {"X": 0.5, "Y": 0.5}}, {"a": 10, "b": 20}) == {"X": 20, "Y": 10}


def test_chi_square_against_the_tables():
    # 18.307 is the 5% point for 10 degrees of freedom.
    step = (18.307 * 100 / 10) ** 0.5
    observed = {i: 100 + (step if i % 2 else -step) for i in range(10)} | {10: 100}
    statistic, freedom, p = chi_square(observed, {i: 100.0 for i in range(11)})
    assert (statistic, freedom) == (pytest.approx(18.307), 10)
    assert p == pytest.approx(0.05, abs=0.001)


def test_the_country_mix_shows_a_small_real_part():
    rng = random.Random(1)
    draws = rng.choices("AB", (0.9, 0.1), k=98_000) + rng.choices("AB", (0.1, 0.9), k=2_000)
    best, bound = most_real(Counter(draws), {"A": 90_000.0, "B": 10_000.0}, {"A": 10, "B": 90})
    assert best == pytest.approx(0.02, abs=0.004)
    assert 0.02 < bound < 0.03
    best, bound = most_real({"A": 90_000, "B": 10_000}, {"A": 90_000.0, "B": 10_000.0}, {"A": 10, "B": 90})
    assert best == 0
    assert bound < 0.003


def test_published_descriptions():
    with duckdb.connect() as db:
        db.execute("""CREATE TABLE placed AS
            SELECT 'busy' AS hashed_ip, 'Australia' AS country, 'Victoria' AS state, 'English' AS language, 2 AS turn,
                false AS signature FROM range(162)
            UNION ALL SELECT 'moving', 'Australia', 'State ' || i, 'English', 1, false FROM range(4) t(i)
            UNION ALL SELECT 'once', 'Australia', NULL, 'Yoruba', 1, true""")
        kept = shared_network_filter(db)
        assert (kept["addresses"], kept["conversations"], kept["addresses_removed"]) == (1, 1, 2)
        found = languages(db, "Australia", "NOT signature")
        assert (found["conversations"], found["languages"], found["Yoruba"]) == (166, 1, 0)
