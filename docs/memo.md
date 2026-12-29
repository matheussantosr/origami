# Memo for a chat service with similar traffic

**Check how the service records addresses before tightening rate limits.** Trace a request from the network
edge to the stored field. Accept forwarded addresses only from trusted proxies that replace untrusted input.
Check the dataset export too. Until then, report conversations and address hashes separately from users.

## Why this matters

One header pair appears in 1.53 million of 3.2 million conversations. Almost all of its recorded addresses are
distributed like uniform random IPv4 draws. The dataset authors have not confirmed this. The data cannot tell us who
sent the requests, how many people were involved, or what the traffic cost.

Monthly distinct hashes rose more than twelvefold from September to October 2024. From October onward,
95% of distinct hashes appear with the header pair. Across the whole dataset, the pair appears in
97% of conversations labeled Yoruba and 74% labeled French. Language comparisons may reflect this group.

From October onward, 270 addresses in the group occur exactly twice, close to the 273 expected from random IPv4
draws. A country is missing in 13.8% of matching conversations. The upper bound on ordinary
traffic in this group is 0.3% if only reserved address space lacks a country, and 2.8% if the draws cover all of IPv4
([details](../README.md#why-the-addresses-look-random)).

## What the replay flagged

| Condition | Group | Other browsers |
|---|---:|---:|
| At least 5 prior conversations from the address in 24 hours | under 0.01% | 25.0% |
| Missing country | 13.8% | 0.3% |
| Same opening from at least 20 other addresses in 24 hours | 67.4% | 1.0% |

These are shares of conversations from October 2024 onward. The first rule flagged only nine conversations in the group.
Other browsers can include programs. None of these rates tells us how many people would be blocked.
The replay keeps earlier requests even if a rule would have flagged them. It cannot predict how clients would adapt.

## What to test

1. Monitor missing country daily. Since October 2024 the rate was 10.33% overall and 0.23% outside the group.
   Use the latter as a reference. A drop alone would not prove that the recorded addresses are reliable.
2. Try a sign-in prompt for repeated openings. People also copy popular prompts. For a proposed two-week trial,
   randomly exempt 5% of flagged traffic and compare return rates. Review a sample for legitimate use.
3. If verified addresses repeat often, replay the limits again before enforcing them.
