# Real Mem0 (mem0ai 2.2.1) vs our Mem0-style setup

Same 12 trips (t01–t12: five 3-session, five 6-session, two 10-session), same chats, planner,
1,500-token planner budget, EmbeddingGemma 2 embeddings and Haiku for memory calls. Real Mem0
ran 1 rep; our Mem0 is shown for rep 0 and for both reps. Cost of the real Mem0 runs: $0.449.

## Overall

| | Real Mem0 (r0) | Our Mem0 (r0) | Our Mem0 (both reps) |
|---|---|---|---|
| Runs | 12 | 12 | 24 |
| Plan satisfaction (Sonnet planner) | 90.1% | 97.8% | 97.3% |
| Per-chat recall, per-run average (summary.py metric) | 87.2% | 94.3% | 94.5% |
| Per-chat recall, pooled over all requirement × check pairs | 74.9% | 90.0% | 89.6% |
| Plan satisfaction (Haiku planner) | 84.1% | 97.9% | 97.3% |
| First failures | 12 not retrieved, 3 never captured, 1 not applied | 3 not retrieved, 1 not applied | 8 not retrieved, 2 not applied |
| Runs with stale requirements kept | 1 | 1 | 3 |

The two recall metrics differ only in weighting. summary.py takes the mean share correct per
recall check, averaged over checks and then over runs, so every run counts equally. The pooled
figure counts every requirement at every check, so long trips (more requirements, more checks)
weigh more. Long trips are where real Mem0 is weakest, so the gap is about 7 points on the
summary.py metric and about 15 pooled.

## By trip length (plan satisfaction / per-chat recall, pooled, rep 0)

| Sessions | Trips | Real Mem0 | Our Mem0 |
|---|---|---|---|
| 3 | 5 | 94.2% / 92.7% | 100.0% / 100.0% |
| 6 | 5 | 88.3% / 82.5% | 95.7% / 90.7% |
| 10 | 2 | 84.6% / 64.1% | 97.6% / 87.4% |

## Memory store size after each session (10-session trips, rep 0; tokens ≈ chars/4, and memory count)

| Trip | Setup | Tokens after sessions 1–10 | Memories after session 10 |
|---|---|---|---|
| t11 | Real Mem0 | 713, 1428, 2004, 2737, 3441, 4010, 4723, 5502, 6120, 6818 | 151 |
| t12 | Real Mem0 | 850, 1644, 2481, 3270, 3915, 4462, 4982, 5749, 6487, 7228 | 157 |
| t11 | Our Mem0 | 232, 496, 701, 914, 1062, 1266, 1461, 1417, 1544, 1838 | 86 |
| t12 | Our Mem0 | 142, 255, 518, 781, 951, 1155, 1336, 1319, 1610, 1786 | 73 |

## Why the gap

Mem0 2.x is add-only. Its `add()` runs one extraction call and inserts new memories (with hash
dedup); it never updates or deletes. The paper's ADD/UPDATE/DELETE/NONE loop, which our setup
copies, is gone. So the store grows about 4–5 times larger, and the 1,500-token planner budget
holds a smaller share of it. Most real-Mem0 failures are "not retrieved", the same weakness as the
append-only log, only milder. Our setup is a faithful copy of the paper's design, not of the
current library. Write-ups should say "Mem0-paper design" vs "Mem0 2.2 library".

## Spot checks (real Mem0, rep 0)

1. **Keeps old and new versions of a changed requirement (t07, Malik's hotel budget).** The
   final store has both "Malik needs the trip's hotel to have a swimming pool… His maximum hotel
   budget is $220 per night." and "Malik set the group hotel budget at a maximum of $140 per
   night, down from $220…". The same happens in t03 ("Felix will not be cycling…" plus "Jordan
   relayed that Felix now wants at least one cycling activity…") and t11 ("User cannot do
   hiking…" plus "Wes asked Rafa to pass along that the trip plan must include at least one
   hiking activity…"). The snapshot labeler marked these current because the newer line names
   the change. The planner still gets both versions to reconcile.
2. **Stored, not retrieved (t06, c02 "No boat trips in the plan (Tomas)"). The label is
   right.** The store has "User gets seasick badly and cannot do boat trips, so boat trips
   should be excluded from the Velmora trip plan". It isn't in the planner's packed memory, and
   the plan has no boat rule. It also shows a second issue: real Mem0 often writes "User"
   instead of the traveler's name. With one shared group memory, it loses who asked for what.
3. **"Never captured" that was captured weakly (t12, c02 "The plan must include the vineyard
   cycling tour (Arjun)"). The label is half right.** The store has "User would like to join a
   vineyard cycling tour on the upcoming trip if it fits the schedule…": hedged and without a
   name. Our Mem0's recall answers carry the same "if it fits", so the hedge probably comes from
   the chat itself.

## H6: revised vs unrevised requirements (all main runs)

Violation rate of live requirements in the final plan (Sonnet planner, 30 runs per setup;
requirements of travelers who dropped out are excluded). "Revised" means version > 1.

| Setup | Revised | Unrevised |
|---|---|---|
| Pooled (log, mem0, memgpt, memtool) | 26/200 = 13.0% | 92/1376 = 6.7% |
| log | 4/50 = 8.0% | 49/344 = 14.2% |
| mem0 | 0/50 = 0.0% | 15/344 = 4.4% |
| memgpt | 13/50 = 26.0% | 8/344 = 2.3% |
| memtool | 9/50 = 18.0% | 20/344 = 5.8% |

Pooled by who made the revision: relayed by another traveler 18/104 = 17.3%; made by the
owner 8/96 = 8.3%.

H6 holds overall: revised requirements fail about twice as often. That's driven by memgpt and
memtool, which distrust relayed changes. Our mem0 handled every revision. The log is reversed,
because a revision mentions the requirement twice, which helps its search.

Owner check for Mem0-style losses: neither mem0 nor mem0_real has any lost_later failures. All
18 stale_kept items (mem0: 16 over 9 runs, mem0_real: 2) come from travelers who dropped out.
A dropout is always announced by another traveler, so "was the owner speaking in the losing
session" is false by construction and says nothing. Separating cases would need staleness from
revisions, which stale_kept doesn't track.
