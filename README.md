# origami

**Can a hashed IP address stand in for a user in WildChat?**

The open release of [WildChat-4.8M](https://huggingface.co/datasets/allenai/WildChat-4.8M) contains
3,199,860 conversations that passed the dataset's content filter. One pair of request headers appears in
1,533,510 conversations (48%) and accounts for 1,533,089 of 1,833,730 distinct address hashes (84%).

Almost all of its **recorded addresses are distributed like uniform random IPv4 draws**. The dataset authors have not
confirmed this. Here, "the group" means traffic with that header pair. We do not know who sent it, or how many people or
programs did. A paper on what this means for security
and for studies that count users is in preparation. The [robustness checks](docs/robustness.md) give more detail.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/months-dark.svg">
  <img src="docs/images/months-light.svg" alt="Monthly distinct addresses rose from 27,630 in September 2024 to 344,697 in October. The group accounted for over 320,000 in both October and November.">
</picture>

## How the pattern surfaced

A game chatbot opening appeared in 205,438 conversations from 205,429 address hashes across 211 country labels.
They shared the first 80 normalized characters, though the full messages varied. Every one carried these two values.

- `user-agent` — `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36`
- `accept-language` — `en-US,en;q=0.5`

Outside this group of matching headers, among language values matching `en-US,en;q=[0-9.]+` in full,
94.5% of user agents containing `Chrome/` used `0.9`, while 99.94% of those containing `Firefox/` used `0.5`.
These strings can be changed. They do not identify the actual browser.

[The rule](sql/forged.sql) checks only the two exact values. To see how sensitive a study is to this traffic,
run it with and without matching rows. Two smaller header pairs behave the same way. Even if every missing country outside
the group came from random addresses, its share would rise only from 48% to 48.2%.

## Why the addresses look random

The tests below cover the 1,531,554 matching conversations from October 2024 onward. Earlier traffic was sparse
and included frequent reuse. This cutoff was chosen after looking at the data.

| Measure | Random IPv4 draws | Observed |
|---|---:|---:|
| Addresses used exactly twice | 273 | 270 |
| Addresses also seen outside the group | 107 | 107 |
| Conversations with no country | 13.82%* | 13.81% |

With n draws from M = 2³² addresses, the expected number of equal pairs is n(n−1)/(2M) = 273. One address appeared 25 times,
which chance cannot explain, so the pattern covers almost all of the group and not all of it.

\* This assumes that the first of the four numbers is never 0, or that none is ever 255. Draws from all of IPv4 would give
14.16%, which does not fit. The prediction uses the GeoLite2 files that the dataset's
[public code](https://github.com/da03/wildchat) names. An earlier version of this page compared 13.81% with reserved
address space (13.80%). That close match was partly luck.

**How much ordinary traffic could be in the group?** Up to 0.4% if the first number is never 0, and up to 2.8% if
the draws cover all of IPv4. If only reserved space lacked a country, the limit would be 0.3%. Each bound depends on its
assumption.

The dataset's public code keeps the first entry of `X-Forwarded-For`, which a client may be able to write. That might explain
the pattern. The dataset authors told us that this seems plausible but that they cannot confirm it. A logging or processing
error remains possible.

## What rate limits would flag

The [replay](src/origami/replay.py) processes all conversations in timestamp order, breaking ties by file and row.
Each decision uses earlier rows in a rolling 24-hour window. Rates below start in October 2024.
The comparison group has a user agent starting with `Mozilla/5.0 (` and a language header, excluding the group.
It can include automated traffic.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/defenses-dark.svg">
  <img src="docs/images/defenses-light.svg" alt="Five prior requests per address flagged under 0.01% of group conversations and 25.0% of other browser traffic. Twenty flagged 0% and 8.2%. Missing country flagged 13.8% and 0.3%. The same opening on 20 other addresses flagged 67.4% and 1.0%.">
</picture>

[The memo](docs/memo.md) explains how to test a sign-in prompt and why these rates cannot measure harm to people.

## A daily check that would have noticed

For each day, [this check](src/origami/crowd.py) takes the header pair that brought the most distinct addresses and computes its
share of all addresses that day. On the 508 days with data before September 2024, the share never passed 21%. On 3 October 2024 it
was 47%, when 99.7% of the group's conversations had yet to arrive. We chose the 30% alarm after seeing the data
([results](results/crowd.json)).

## Related work

[Hicke and Tomlinson](https://arxiv.org/html/2605.29018v1) report a jump in apparent users after September 2024
and find that 39% of conversations share a template under their rule (500 identical initial characters in at least
100 conversations). Here an opening needs at least 60 normalized characters and must match on up to 80 characters
across at least 20 distinct addresses. Under this different rule, 28% of the group's conversations fall outside
templates. Removing repeated openings alone would leave much of the suspect traffic.

A [blog post by isonyma](https://isonyma.com/blog/made-up-ip-addresses), published on 28 December 2026, reports the same header
pair and the same main conclusion. We found the pattern independently, before we saw
that post.

## Run locally

Use uv in a fresh checkout. The source files total about 15 GB. The extracted fingerprints occupy about 206 MB
before building the database. The extractor reads the current release and records its revision in `data/revision.txt`.
Compare it with [the published run](results/forged.json) before comparing results.

```sh
uv run --locked python -m origami.extract fingerprints
uv run --locked python -m origami.replay
uv run --locked python -m origami.forged
uv run --locked python -m origami.robustness
uv run --locked python -m origami.extract states
uv run --locked python -m origami.published
uv run --locked python -m origami.control
uv run --locked python -m origami.bound
uv run --locked python -m origami.crowd
uv run --locked python -m origami.forwarded
uv run --locked --with maxminddb python -m origami.geolite
uv run --locked python -m origami.figures
uv run --locked pytest
```

For the other counts in this report, run [these queries](sql/checks.sql) against `data/traffic.duckdb`.

Keep `data/` private. It contains message fragments and address hashes. Only aggregate findings are included here.

A separate [study protocol](PROTOCOL.md) covers missed abuse in Portuguese and English. It has no results yet.
