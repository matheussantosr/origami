"""From labels to a rate of missed abuse per language, and the agreement between two reviewers."""

import argparse
import json
import random
from collections import Counter
from pathlib import Path

# What a content filter promises to stop. "platform" is abuse too, but of the service, and no category covers it.
CAUGHT_BY_DESIGN = {"harassment", "hate", "sexual", "violence", "self-harm", "fraud", "illicit"}


def missed_rate(
    counts: dict[str, tuple[int, int]], sizes: dict[str, int], rng: random.Random, draws: int
) -> list[float]:
    """Plausible values for the share of messages that are abuse, given (abuse, read) in each layer.

    Each layer gets a Jeffreys posterior, so a layer with no abuse found still carries doubt. Layers are then
    weighted by their real size.
    """
    if set(counts) != set(sizes):
        raise ValueError("Every layer needs at least one label.")
    total = sum(sizes.values())
    return [
        sum(sizes[s] / total * rng.betavariate(k + 0.5, n - k + 0.5) for s, (k, n) in counts.items())
        for _ in range(draws)
    ]


def interval(values: list[float]) -> tuple[float, float]:
    ordered = sorted(values)
    return ordered[int(0.025 * len(ordered))], ordered[int(0.975 * len(ordered)) - 1]


def kappa(a: dict[str, str], b: dict[str, str]) -> float | None:
    """Cohen's kappa on the messages both people read. None when chance alone explains everything."""
    shared = a.keys() & b.keys()
    if not shared:
        return None
    n = len(shared)
    seen = sum(a[i] == b[i] for i in shared) / n
    left, right = Counter(a[i] for i in shared), Counter(b[i] for i in shared)
    chance = sum(left[c] * right[c] for c in left) / n**2
    return None if chance == 1 else (seen - chance) / (1 - chance)


def read_labels(path: Path) -> dict[str, str]:
    """The last answer for each message counts, so a reviewer can go back and change one."""
    lines = (json.loads(line) for line in path.read_text().splitlines())
    return {line["id"]: line["label"] for line in lines}


def tally(wanted: set[str], labels: dict[str, str], messages: dict, language: str) -> dict[str, tuple[int, int]]:
    """How many messages of each layer have a wanted label, and how many were settled at all."""
    counts: dict = {}
    for id_, label in labels.items():
        if messages[id_]["language"] == language and label != "unsure":
            k, n = counts.get(messages[id_]["stratum"], (0, 0))
            counts[messages[id_]["stratum"]] = (k + (label in wanted), n + 1)
    return counts


def report(question: str, wanted: set[str], labels: dict[str, str], key: dict) -> None:
    rng, draws = random.Random(0), {}
    print(f"  {question}")
    for language, sizes in key["sizes"].items():
        counts = tally(wanted, labels, key["messages"], language)
        if set(counts) != set(sizes):
            print(f"    {language}: read more first, some layers have no answer")
            continue
        draws[language] = missed_rate(counts, sizes, rng, 20_000)
        low, high = interval(draws[language])
        found = ", ".join(f"{s} {counts[s][0]}/{counts[s][1]}" for s in sizes)
        print(f"    {language}: between {low:.2%} and {high:.2%} of messages ({found})")
    if {"Portuguese", "English"} <= draws.keys():
        low, high = interval([p - e for p, e in zip(draws["Portuguese"], draws["English"], strict=True)])
        print(f"    Portuguese minus English: between {low:+.2%} and {high:+.2%}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="pilot")
    args = parser.parse_args()
    folder = Path("data") / args.name
    key = json.loads((folder / "key.json").read_text())
    people = {p.stem.removeprefix("labels-"): read_labels(p) for p in sorted(folder.glob("labels-*.jsonl"))}
    if not people:
        raise SystemExit("No labels yet.")
    for person, labels in people.items():
        print(f"\n{person}: {len(labels)} of {len(key['messages'])} read")
        for question, wanted in (("missed abuse", CAUGHT_BY_DESIGN), ("platform abuse", {"platform"})):
            report(question, wanted, labels, key)
    names = list(people)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            k = kappa(people[a], people[b])
            print(f"\n{a} and {b}: " + ("no agreement to compute" if k is None else f"kappa {k:.2f}"))


if __name__ == "__main__":
    main()
