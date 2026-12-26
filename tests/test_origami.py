import json
import random
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import duckdb
import pytest

from origami.estimate import CAUGHT_BY_DESIGN, interval, kappa, missed_rate, read_labels, tally
from origami.label import TASKS, make_handler
from origami.sample import build, draw
from origami.templates import draw as draw_templates


@pytest.fixture
def db(tmp_path):
    """400 conversations in each language, two of them with the same text, one that the filter caught."""
    path = tmp_path / "raw.parquet"
    with duckdb.connect() as db:
        db.execute(f"""
            COPY (
                SELECT 'f' AS source_file, i AS file_row, language, i = 7 AS toxic, 'ip' || (i // 2) AS hashed_ip,
                    [{{'role': 'user', 'content': 'a message with the number ' || if(i = 1, 0, i),
                       'language': language, 'toxic': false}},
                     {{'role': 'assistant', 'content': 'the reply', 'language': language, 'toxic': false}},
                     {{'role': 'user', 'content': 'ok', 'language': language, 'toxic': false}}] AS messages,
                    [{{'toxicity': 0.01}}, {{'toxicity': 0.01}}, {{'toxicity': 0.01}}] AS detoxify,
                    [{{'category_scores': {{'hate': i / 1000, 'illicit': NULL::DOUBLE}}}},
                     {{'category_scores': {{'hate': 0.9, 'illicit': 0.9}}}},
                     {{'category_scores': {{'hate': 0.9, 'illicit': 0.9}}}}] AS moderation
                FROM range(400) a(i), (VALUES ('Portuguese'), ('English')) l(language)
            ) TO '{path}' (FORMAT parquet)""")
        build(db, str(path))
        yield db


def test_keeps_distinct_messages_the_filter_let_through(db):
    assert db.execute("SELECT language, count(*) FROM messages GROUP BY 1 ORDER BY 1").fetchall() == [
        ("English", 398),
        ("Portuguese", 398),
    ]
    assert db.execute("SELECT max((scores ->> '$.hate')::DOUBLE), any_value(reply) FROM messages").fetchone() == (
        0.399,
        "the reply",
    )


def test_strata_follow_risk_and_cover_everything(db):
    rows = db.execute(
        "SELECT stratum, count(*), max(place) FROM strata WHERE language = 'English' GROUP BY 1"
    ).fetchall()
    assert {s: n for s, n, _ in rows} == {"top 1%": 3, "1-5%": 16, "5-20%": 60, "rest": 319}
    last = {s: place for s, _, place in rows}
    assert last["top 1%"] < last["1-5%"] < last["5-20%"] < last["rest"]


def test_nobody_counts_for_more_than_five(tmp_path):
    path = tmp_path / "raw.parquet"
    with duckdb.connect() as db:
        db.execute(f"""
            COPY (SELECT 'f' AS source_file, i AS file_row, 'English' AS language, false AS toxic,
                if(i < 90, 'busy', 'p' || i) AS hashed_ip,
                [{{'role': 'user', 'content': 'message with the number ' || i, 'language': 'English'}}] AS messages,
                [{{'toxicity': 0.0}}] AS detoxify, [{{'category_scores': {{'hate': 0.1}}}}] AS moderation
            FROM range(100) t(i)) TO '{path}' (FORMAT parquet)""")
        build(db, str(path))
        assert db.execute("SELECT count(*), count(*) FILTER (hashed_ip = 'busy') FROM strata").fetchone() == (15, 5)


def test_a_draw_repeats_and_grows_without_changing(db):
    small, sizes = draw(db, 5, "x")
    large, _ = draw(db, 20, "x")
    assert small == draw(db, 5, "x")[0]
    assert {m["id"] for m in small} < {m["id"] for m in large}
    assert sum(sizes["Portuguese"].values()) == 398


def test_the_interval_contains_the_truth_as_often_as_it_says():
    rng = random.Random(1)
    sizes = {"top": 100, "middle": 1900, "rest": 8000}
    truth = {"top": 0.4, "middle": 0.05, "rest": 0.002}
    real = sum(sizes[s] * truth[s] for s in sizes) / 10_000
    hits = 0
    for _ in range(400):
        counts = {s: (sum(rng.random() < truth[s] for _ in range(100)), 100) for s in sizes}
        low, high = interval(missed_rate(counts, sizes, rng, 1000))
        hits += low <= real <= high
    assert hits / 400 > 0.92


def test_an_unread_layer_is_an_error():
    with pytest.raises(ValueError):
        missed_rate({"top": (1, 2)}, {"top": 1, "rest": 9}, random.Random(0), 10)


def test_kappa():
    a = {"1": "ok", "2": "ok", "3": "hate", "4": "hate"}
    assert kappa(a, a) == 1
    assert kappa(a, {"1": "ok", "2": "hate", "3": "ok", "4": "hate"}) == 0
    assert kappa(a, {"9": "ok"}) is None


def test_labels_are_saved_and_strangers_are_refused(tmp_path):
    target = tmp_path / "labels-a.jsonl"
    server = ThreadingHTTPServer(("127.0.0.1", 0), None)
    host = f"127.0.0.1:{server.server_port}"
    server.RequestHandlerClass = make_handler([{"id": "m1", "content": "x"}], target, host, TASKS["messages"])
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def post(body, **headers):
        request = urllib.request.Request(f"http://{host}/label", json.dumps(body).encode(), headers)
        try:
            return urllib.request.urlopen(request).status
        except urllib.error.HTTPError as error:
            return error.code

    assert post({"id": "m1", "label": "ok"}) == 204
    assert post({"id": "m1", "label": "hate"}) == 204
    assert post({"id": "m1", "label": "nonsense"}) == 400
    assert post({"id": "m2", "label": "ok"}) == 400
    assert post([]) == 400
    assert post({"id": "m1", "label": "ok"}, Origin="https://example.com") == 403
    server.shutdown()
    assert read_labels(target) == {"m1": "hate"}


def test_platform_abuse_is_counted_apart_and_unsure_is_left_out():
    messages = {i: {"language": "English", "stratum": "rest"} for i in "abcd"}
    labels = {"a": "fraud", "b": "platform", "c": "unsure", "d": "ok"}
    assert tally(CAUGHT_BY_DESIGN, labels, messages, "English") == {"rest": (1, 3)}
    assert tally({"platform"}, labels, messages, "English") == {"rest": (1, 3)}
    assert tally({"platform"}, labels, messages, "Portuguese") == {}


def test_every_label_that_counts_can_be_given():
    offered = {value for value, _ in TASKS["messages"]["options"]}
    assert offered == CAUGHT_BY_DESIGN | {"ok", "platform", "unsure"}


def test_template_sample_hides_the_spread(tmp_path):
    path = tmp_path / "raw.parquet"
    duckdb.execute(f"""COPY (SELECT 'ip' || i AS hashed_ip, false AS toxic,
        [{{'content': repeat('the same long opening ', 6) || i}}] AS messages FROM range(30) t(i)) TO '{path}'""")
    shown, hidden = draw_templates(str(path), 5)
    assert len(shown) == 1 and set(shown[0]) == {"id", "content"}
    assert hidden[shown[0]["id"]]["addresses"] == 30
