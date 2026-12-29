from origami.forwarded import first, simulate, trusted


def test_a_client_can_write_the_first_entry_and_not_the_last():
    assert first("1.2.3.4, 5.6.7.8") == "1.2.3.4"
    assert trusted("1.2.3.4, 5.6.7.8") == "5.6.7.8"
    assert trusted("1.2.3.4, 5.6.7.8, 10.0.0.1", proxies=2) == "5.6.7.8"


def test_one_client_looks_like_many_users_only_by_the_first_entry():
    assert simulate(requests=50) == {"requests": 50, "first_entry": 50, "trusted_entry": 1}
