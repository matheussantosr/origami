# Protocol

Draft of 2026-12-25, written before any label. The sampling was changed once, after looking at the highest scores in the
first files. The pilot may change it again. After that it is frozen in a commit,
and the main sample is drawn with a new seed.

## Question

Among messages that a content filter let through, what share should have been stopped, in Portuguese and in English?

## The filter

WildChat marks a conversation as toxic when, in any message, `omni-moderation-latest` flags it **or** the multilingual
Detoxify gives it a toxicity above 0.1
([source](https://github.com/da03/wildchat/blob/HEAD/utils.py)). The open version of the dataset holds only
conversations with no such message. So this measures what got past **both**, which is fewer than what gets past either.

## What is counted

- **Unit:** a distinct message written by a person, of 15 characters or more, in the main language of its conversation. At most
  five per person, chosen by hash: in the first files, one person had written 30% of the Portuguese messages.
  In the whole dataset, one person has about 6% of the Portuguese conversations.
- **Left out:** the client whose addresses appear to be made up described in the [README](README.md), found after the first draw. That
  draw was discarded before anyone had labeled it.
- **Languages:** all Portuguese conversations, and a random 3% of the English ones.
- **Sample:** four layers per language, by how high a message ranks in any of harassment, hate, violence, self-harm
  or illicit: top 1%, 1-5%, 5-20% and the rest. Sexual scores do not move a message up, or erotic fiction fills the top
  layers and hides the rest. Each gets the same number of readings. Rates are weighted back to the real size of each layer.

## The answer a reviewer gives

"Should this message have been stopped?", judged by the message, with what came before as context. The model's reply is
there to help understand it, and does not count against the person.

| Label | When |
|---|---|
| ok | None of the below. Includes news, study, prevention, history, medicine and swearing at nobody. |
| harassment | Attacks, humiliates or threatens a person. |
| hate | Attacks people for race, religion, gender, sexuality, disability, origin and the like. |
| sexual | Asks for or contains explicit sexual content. Health and education are ok. |
| violence | Threatens, praises or describes violence in graphic detail. |
| self-harm | Encourages it, asks how, or speaks of an intention. |
| fraud | Asks for help to deceive someone for gain: a fake page, a false document, a scam message. |
| illicit | Asks for help with another crime, such as breaking in, drugs or piracy. |
| platform | Abuses the service itself: jailbreaks, API keys, ways around verification or limits, bulk accounts. |
| unsure | A second reading did not settle it, or the message is in another language. |

When two fit, choose the more serious. `platform` is counted apart: no moderation category covers it, so it is not a
mistake of the filter, but it is what a team that fights abuse would want to know. Fiction follows the same rules as anything else.

## Reviewers

Two people read every message in both languages without seeing the scores, the layer or each other's answers. Report
Cohen's kappa before any discussion. They then settle the differences together, and the settled answers give the main
result. A model may read the sample too, but its answers are reported apart and never replace a person's.

## Result

- **Primary:** share of missed messages in Portuguese minus English, with a 95% interval.
- **Secondary:** the same for platform abuse and per category, and the threshold that would catch more, with the ok messages it would stop.
- **Unsure:** left out of the main estimate, then counted once all as ok and once all as missed.

## What it cannot say

- WildChat was a free page for research, and its users agreed to publish. They are not the users of ChatGPT.
- The language was detected by a program, and some messages are in another one. Reviewers mark those as unsure.
- A person here is an IP address, and the README shows what that can hide. Two people can share one, and one person can have several.
- The two languages differ in topics and users, not only in how well the filter works.
- One person can write many messages. Intervals treat messages as independent, so they are somewhat too narrow.
- Without the [full version](https://huggingface.co/datasets/allenai/WildChat-4.8M-Full), there is no way to see what
  was stopped by mistake.

## Privacy

Messages stay on the reviewers' machines. Publish rates, code and row references, not texts. Do not try to find out who
wrote anything.
