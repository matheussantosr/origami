# origami

**Can a hashed IP address stand in for a user in WildChat?**

The open release of [WildChat-4.8M](https://huggingface.co/datasets/allenai/WildChat-4.8M) contains
3,199,860 conversations that passed the dataset's content filter. One pair of request headers appears in
1,533,510 conversations (48%) and accounts for 1,533,089 of 1,833,730 distinct address hashes (84%).

The addresses **appear to be made up**. The dataset authors have not confirmed this or how addresses were recorded.
Here, “client” means traffic with that header pair. Many people could use the same software.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/months-dark.svg">
  <img src="docs/images/months-light.svg" alt="Monthly distinct addresses rose from 27,630 in September 2024 to 344,697 in October. The client accounted for over 320,000 in both October and November.">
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
run it with and without matching rows. Other unusual groups remain. For example, 12.4% of conversations with
a user agent ending in `Chrome/130.0.0.0 Safari/537.36` and the same language value have no country.

## Why the addresses look random

The tests below cover the 1,531,554 matching conversations from October 2024 onward. Earlier traffic was sparse
and included frequent reuse. This cutoff was chosen after looking at the data.

| Measure | Independent uniform IPv4 draws | Observed |
|---|---:|---:|
| Addresses used exactly twice | 273 | 270 |
| Share in selected special IPv4 ranges | 13.80% | 13.81% missing a country |

With n draws from M = 2³² addresses, the expected number of equal pairs is n(n−1)/(2M) = 273.07.
For addresses used exactly twice, multiply by (1−1/M)^(n−2) to get 272.97. One address appeared 25 times.
It contributes to the draw count but falls outside the twice-used group. Inverting the pair approximation
gives a pool of 4.34 billion addresses (approximate 95% Poisson interval of 3.86 to 4.91 billion).

The second row compares different quantities. We cannot see the IPs. We use missing country as a proxy for
the [selected ranges](src/origami/forged.py). Geolocation can also fail for public addresses.
If random draws lack a country at the predicted rate and ordinary traffic at the rate seen in all remaining
conversations since October (0.23%), the estimated one-sided 95% upper bound on ordinary traffic in the group
is about 0.3%. That bound depends on both assumptions.

A client-supplied header such as `X-Forwarded-For` might explain the pattern. The data cannot distinguish
that from a change in logging or dataset processing.

## What rate limits would flag

The [replay](src/origami/replay.py) processes all conversations in timestamp order, breaking ties by file and row.
Each decision uses earlier rows in a rolling 24-hour window. Rates below start in October 2024.
The comparison group has a user agent starting with `Mozilla/5.0 (` and a language header, excluding the client.
It can include automated traffic.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/defenses-dark.svg">
  <img src="docs/images/defenses-light.svg" alt="Five prior requests per address flagged under 0.01% of client conversations and 25.0% of other browser traffic. Twenty flagged 0% and 8.2%. Missing country flagged 13.8% and 0.3%. The same opening on 20 other addresses flagged 67.4% and 1.0%.">
</picture>

[The memo](docs/memo.md) explains how to test a sign-in prompt and why these rates cannot measure harm to people.

## Related work

[Hicke and Tomlinson](https://arxiv.org/html/2605.29018v1) report a jump in apparent users after September 2024
and find that 39% of conversations share a template under their rule (500 identical initial characters in at least
100 conversations). Here an opening needs at least 60 normalized characters and must match on up to 80 characters
across at least 20 distinct addresses. Under this different rule, 28% of the client's conversations fall outside
templates. Removing repeated openings alone would leave much of the suspect traffic.

## Run locally

Use uv in a fresh checkout. The source files total about 15 GB. The extracted fingerprints occupy about 206 MB
before building the database. The extractor reads the current release and records its revision in `data/revision.txt`.
Compare it with [the published run](results/forged.json) before comparing results.

```sh
uv run --locked python -m origami.extract fingerprints
uv run --locked python -m origami.replay
uv run --locked python -m origami.forged
uv run --locked python -m origami.figures
uv run --locked pytest
```

For the other counts in this report, run [these queries](sql/checks.sql) against `data/traffic.duckdb`.

Keep `data/` private. It contains message fragments and address hashes. Only aggregate findings are included here.

A separate [study protocol](PROTOCOL.md) covers missed abuse in Portuguese and English. It has no results yet.
