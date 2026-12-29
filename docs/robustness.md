# Trying to break the finding

**It survives, with one correction.** Almost all of the group's recorded addresses still look like uniform random IPv4
draws, in every part of the data tested. But they do not cover all of IPv4: the first number seems never to be 0, or no number
is ever 255. Who sent the traffic, and why the addresses look this way, remain unknown.
Unless a link says otherwise, numbers come from [robustness.py](../src/origami/robustness.py) and
[robustness.json](../results/robustness.json). Tests start in October 2024 unless a row says otherwise.

## Does it hold in every part?

"Repeats" are addresses used exactly twice in the group, with at least one use in that part.
The chance rate for a missing country used here is 13.80%, the share of reserved space.

| Part | Conversations | Repeats, seen / expected | Missing country (95% interval) |
|---|---:|---:|---:|
| All | 1,531,554 | 270 / 273.1 | 13.81% (13.75–13.86) |
| Inside templates | 1,098,525 | 254 / 251.2 | 13.80% (13.74–13.87) |
| Outside templates | 433,029 | 124 / 132.6 | 13.81% (13.71–13.91) |
| gpt-4o | 604,387 | 176 / 173.0 | 13.86% (13.77–13.95) |
| gpt-4.1-mini | 563,657 | 171 / 164.0 | 13.80% (13.71–13.89) |
| gpt-4o-mini | 363,156 | 109 / 114.1 | 13.72% (13.61–13.84) |
| Ten months, range | 28,528–323,457 | 9 / 10.1 to 107 / 103.2 | 13.54%–13.96% |

I ran 99 overlapping tests, including 12 language groups and five start dates. Three have p < 0.05, where about five
would be expected by chance. None stays below 0.05 after Holm's correction. Counting only repeats inside one month or
language says little: most parts expect fewer than six.

**Where it fits worst:**

- Repeats within a day: 12 seen, 5.8 expected (p = 0.03). A few retries from one address could do this.
- Repeats touching Chinese: 29 seen, 43.4 expected (p = 0.03). Russian: 63 seen, 47.1 expected (p = 0.03).
- One address was used 25 times, which chance cannot explain. It has 42 uses in the group since 23 September 2024, plus
  one outside, all with one country and none in a template. Its 25 uses are also the group's only o1 conversations since
  October. It looks like a fixed address, perhaps from testing. That is a guess.
- September 2024 does not fit: some addresses repeat often, one of them 81 times.

## Other explanations

| Explanation | Result |
|---|---|
| A smaller pool | Excluded. Two repeat tests together give 4.33 billion addresses (3.92–4.81), against 4.29 billion in IPv4. |
| A random hash per request | Excluded. It would give no repeats. |
| A hash that changes by month | Excluded. 222 repeats cross months, with 229.8 expected. |
| A different hash for this group | Excluded. 107 of its addresses also occur outside it, with 107.3 expected. |
| Countries assigned separately | Unlikely. Both uses share a country in 269 of 270 repeats, and 103 of the 107 shared addresses match. |
| Mostly real users or proxies | Does not fit. Countries follow address space, not the other users. |
| A small real part | Possible: up to 0.3%, or 2.8% under another assumption (see below). |

The 107 shared addresses are a new, separate test. It assumes nearly all outside addresses are IPv4.
A fixed secret salt remains possible and changes nothing here.

**Countries.** The table gives shares of rows with a country. The last row is the share that would have to move to match
the group. The two public maps differ from each other by 4.9%, so neither can be matched exactly.

| | Group | [Registered space](https://ftp.ripe.net/pub/stats/ripencc/nro-stats/20241101/), Nov 2024 | [DB-IP](https://db-ip.com) map, Dec 2026 | Other addresses |
|---|---:|---:|---:|---:|
| United States | 41.5% | 43.7% | 39.5% | 14.1% |
| China | 9.4% | 9.3% | 9.5% | 1.2% |
| India | 1.3% | 1.1% | 1.4% | 8.2% |
| Russia | 1.2% | 1.2% | 1.3% | 16.8% |
| Distance from group | – | 2.6% | 2.7% | 47.1% |

**The missing countries, corrected.** The dataset's [public code](https://github.com/da03/wildchat) looks addresses up in
GeoLite2-City files chosen by date. [geolite.py](../src/origami/geolite.py) uses the same files
([results](../results/geolite.json)). Draws from all of IPv4 should have no country 14.16% of the time, which does not fit
13.81% (p ≈ 10⁻³⁵). Draws that skip the first number 0, or the number 255, give 13.82% and fit (p ≈ 0.6). The mix of
countries fits too (chi-square 250 on 219 degrees of freedom, p = 0.08). We tried seven ranges, so this is a good guess and
not a confirmed fact. The earlier match with 13.80% was partly luck.

**How much could be real?** Missing countries alone allow 0.3% if only reserved space lacks a country, 0.4% with GeoLite2 and
the range above, and 2.8% with all of IPv4. If real traffic had the same countries as other visitors, the limit would be
0.03% to 0.10%, but that limit fails when the assumption does ([bound.json](../results/bound.json)). Repeats alone are weak: they allow 5.8% from a pool of 70 million addresses.

**Is 48% an undercount?** Barely. Two other header pairs behave the same way: Chrome 130 with the same language value
(3,237 conversations, 12.6% missing a country) and a bare `Mozilla/5.0` (2,387 conversations, 14.1%). Chrome 129 with
that language value and Chrome 128 with other languages do not. Even if every missing country outside the group came from
random addresses, that would add about 8,600 conversations and give 48.2%. Invented addresses that avoid reserved ranges
would escape this check.

## What it changes

| Whole dataset, unless noted | With the group | Without |
|---|---:|---:|
| 1. Apparent users (distinct addresses) | 1,833,730 | 300,772 |
| 2. Distinct addresses, September to October 2024 | 12.5 times as many | 13% fewer |
| 3. United States, share and rank by addresses | 31.8%, first | 11.7%, third after Russia and China |
| 4. Conversations per address | 1.75 | 5.54 |
| 5. Yoruba conversations | 91,834 | 2,458 |
| Addresses used once | 92.9% | 56.7% |
| Single-turn conversations | 83.5% | 68.4% |
| Conversations, September to October 2024 | 4.1 times as many | 1.1 times as many |
| English share of conversations | 52.5% | 53.8% |

Not everything moves: English barely changes, and the United States stays first by conversations (29.5% to 23.7%).
"Without" is not a clean count of people. Other automated traffic remains.

Address filters aimed at heavy users make this worse. Applying the limits of [Hicke and Tomlinson](https://arxiv.org/abs/2605.29018)
(161 conversations, three countries, states and languages) keeps 99.99% of the group and raises its share from
48% to 61%. Their main analysis stops before September 2024, so this group hardly touches it.
[Zu](https://arxiv.org/abs/2607.00551) infers "software that rotates addresses" from templates with one request per address.
These tests add that the addresses do not behave like a proxy pool, and that 28% of the group falls outside our templates.

## Verdict

The evidence supports a short paper about measurement: **in this release, distinct hashed addresses do not count users.**

**Reword:**

- Say "recorded addresses distributed like uniform random IPv4 draws". Do not say who invented them, or that one client did.
- Say "almost all", not "all": one address is clearly fixed.
- Give the 0.3% limit together with its assumption and the 2.8% alternative.
- Stop using the match between 13.80% and 13.81% as evidence on its own.
- Replace "other unusual groups remain" with the two pairs above and the 48.2% limit.

**Still open:**

1. How the addresses were recorded. The dataset authors replied that our reading is plausible but that they cannot confirm
   where the traffic came from. Their public code keeps the first entry of
   `X-Forwarded-For`, which a client may be able to write.
2. A test on data not used to find the pattern, such as the gated full release. WildChat-1M ends before the traffic starts and
   comes from the same log, so it is only a control ([results](../results/control.json)).

Two published descriptions are now recomputed in [published.json](../results/published.json). A
[blog post](https://isonyma.com/blog/made-up-ip-addresses) reported the same pattern on 28 December 2026.
