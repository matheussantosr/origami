import duckdb

from origami.crowd import summary


def test_an_alarm_when_one_pair_brings_most_addresses():
    with duckdb.connect() as db:
        db.sql("""CREATE TABLE traffic
            (timestamp TIMESTAMP, user_agent VARCHAR, accept_language VARCHAR, hashed_ip VARCHAR, signature BOOLEAN)""")
        # Ten browsers with one address each, on three days.
        for day in ("2024-08-01", "2024-10-01", "2024-10-02"):
            db.executemany(
                "INSERT INTO traffic VALUES (?, ?, 'en', ?, false)", [(day, f"b{i}", f"a{i}") for i in range(10)]
            )
        # From the second one, a group with 10 new addresses a day, and one of them used twice.
        for day in ("2024-10-01", "2024-10-02"):
            rows = [(day, f"{day}{i}") for i in range(10)]
            db.executemany("INSERT INTO traffic VALUES (?, 'g', NULL, ?, true)", [*rows, rows[0]])
        found = summary(db)
    assert found["ordinary_highest"] == 0.1 and found["ordinary_alarms"] == 0
    assert found["first_alarm"] == "2024-10-01" and found["first_share"] == 0.5
    assert found["alarms_after"] == 2 and found["alarms_from_other_pairs"] == 0
    assert found["group_conversations_after_first_alarm"] == 0.5
