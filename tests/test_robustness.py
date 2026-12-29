import random
from collections import Counter

import numpy as np
import pytest

from origami.forged import nobody_share
from origami.robustness import (
    distance,
    geolocated,
    holm,
    most_real_by_repeats,
    nobody_share_for,
    pairs_within,
    poisson_p,
    poisson_tail,
    registered,
    share,
    share_p,
)


def test_poisson_against_known_values():
    assert poisson_tail(2, 3.0) == pytest.approx(0.42319, abs=1e-5)
    assert poisson_p(0, 3.0) == pytest.approx(2 * 0.049787, abs=1e-5)
    assert poisson_p(270, 273.0) > 0.8
    assert poisson_p(0, 273.0) < 1e-100


def test_share_interval_and_p_value():
    assert share(50, 100) == pytest.approx((0.5, 0.4038, 0.5962), abs=1e-4)
    assert share_p(596, 1000, 0.5) < 1e-8
    assert share_p(531, 1000, 0.5) == pytest.approx(0.04993, abs=1e-4)


def test_holm_keeps_the_order_and_never_goes_down():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([0.9, 0.8]) == [1.0, 1.0]


def test_pairs_within_agrees_with_counting():
    rng = random.Random(3)
    times = [rng.randrange(1000) for _ in range(200)]
    slow = sum(abs(a - b) <= 50 for i, a in enumerate(times) for b in times[:i])
    assert pairs_within(np.array(times), 50) == slow


@pytest.mark.parametrize("real", [0.1, 0.3])
def test_the_bound_from_repeats_covers_a_real_mixture(real):
    rng = random.Random(7)
    n, pool = 600_000, 20_000_000
    x = int(real * n)
    draws = [rng.getrandbits(32) for _ in range(n - x)] + [2**32 + rng.randrange(pool) for _ in range(x)]
    twice = sum(k == 2 for k in Counter(draws).values())
    assert real < most_real_by_repeats(n, twice, pool) < real + 0.1


def test_special_share_depends_on_the_generator():
    assert nobody_share_for(0, 255) == pytest.approx(nobody_share())
    assert nobody_share_for(1, 255) == pytest.approx((nobody_share() * 256 - 1) / 255, abs=1e-4)


def test_distance():
    assert distance({"a": 1, "b": 1}, {"a": 50, "b": 50}) == 0
    assert distance({"a": 1}, {"b": 9}) == 1


def test_reference_parsers():
    lines = ["nro|*|ipv4|*|2|summary", "arin|US|ipv4|1.0.0.0|256|2000|assigned|x|e",
             "arin|US|asn|1|9|2000|assigned|x|e",
             "iana|ZZ|ipv4|0.0.0.0|512||reserved|ietf|iana", "apnic||ipv4|2.0.0.0|1024||available||e"]  # fmt: skip
    countries, iana, idle = registered(lines)
    assert countries == {"US": 256}
    assert (iana * 2**32, idle * 2**32) == (512, 1024)
    rows = [["1.0.0.0", "1.0.0.255", "AU"], ["1.0.1.0", "1.0.3.255", "AU"], ["::", "::1", "ZZ"]]
    assert geolocated(rows) == {"AU": 1024}
