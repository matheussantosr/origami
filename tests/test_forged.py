import random
from collections import Counter

import pytest

from origami.forged import ALL_ADDRESSES, nobody_share, poisson_interval, pool_size, real_share


def twice(draws):
    return sum(k == 2 for k in Counter(draws).values())


def test_random_addresses_give_back_the_whole_internet():
    rng = random.Random(5)
    draws = [rng.getrandbits(32) for _ in range(600_000)]
    _, low, high = pool_size(len(draws), twice(draws))
    assert low < ALL_ADDRESSES < high


def test_a_large_proxy_service_does_not():
    rng = random.Random(5)
    draws = [rng.randrange(70_000_000) for _ in range(200_000)]
    _, low, high = pool_size(len(draws), twice(draws))
    assert low < 70_000_000 < high < ALL_ADDRESSES / 10


def test_the_share_where_nobody_can_be():
    assert nobody_share() == pytest.approx(0.1383, abs=0.0005)


@pytest.mark.parametrize(("count", "low", "high"), [(10, 4.80, 18.39), (100, 81.36, 121.63), (287, 254.8, 322.2)])
def test_poisson_interval_matches_the_tables(count, low, high):
    assert poisson_interval(count) == pytest.approx((low, high), rel=0.01)


def test_real_visitors_would_show():
    assert real_share(nobody_share(), 1_500_000, 0.002) < 0.005
    assert real_share(0.9 * nobody_share() + 0.1 * 0.002, 1_500_000, 0.002) == pytest.approx(0.1, abs=0.005)
