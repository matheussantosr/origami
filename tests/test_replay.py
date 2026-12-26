import random

from origami.replay import replay


def test_judges_only_by_what_came_before():
    rows = [(0, 1, 7), (1, 2, 7), (2, 2, 7), (3, 3, None), (4, 3, 7)]
    assert list(replay(rows)) == [(0, 0), (0, 1), (1, 1), (0, 0), (1, 2)]


def test_forgets_after_the_window():
    assert list(replay([(0, 1, 7), (9, 2, 7), (10, 3, 7), (10, 1, 7)], window=10)) == [(0, 0), (0, 1), (0, 1), (0, 2)]


def test_agrees_with_counting_everything_again():
    rng = random.Random(3)
    rows = [(rng.randrange(300), rng.randrange(12), rng.choice([None, 1, 2, 3])) for _ in range(500)]
    rows.sort(key=lambda row: row[0])
    slow = []
    for i, (at, address, text) in enumerate(rows):
        recent = [r for r in rows[:i] if r[0] > at - 40]
        same_text = {r[1] for r in recent if text is not None and r[2] == text} - {address}
        slow.append((sum(r[1] == address for r in recent), len(same_text)))
    assert list(replay(rows, window=40)) == slow
