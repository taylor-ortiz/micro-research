# Tracing Loss in Shared Agent Memory

*Most of what shared agent memory loses was saved. It just wasn't found, or wasn't used.*

## Why I looked at this

I recently watched a [Stanford lecture on memory architectures](https://www.youtube.com/watch?v=qh5tP6PBZ6U) to understand the more advanced ways agents manage memory. At Ping, memory has become a big consideration in how we support both our customer and internal agent experiences. This study focuses on one slice of that: a group of users who share one memory. As the group's chats go on, which modern architectures do best at keeping memories up to date, finding the right one when it matters, and not losing anything? And when they do lose something, where exactly does it go wrong?

## The setup: one trip, many chats

Picture nine people planning a weekend trip with the same AI travel assistant. They never chat together. Each one talks to it on their own, days apart. Zoe has a sesame allergy. Dmitri can't pay more than $140 a night. Wes says no hiking, then later asks Rafa to tell the assistant he wants a hike after all. Ana drops out partway through. The assistant has to keep track of all of it, reconcile the changes, and eventually plan one trip that works for everyone who's still going. Figure 1 shows what that trip's ten chats actually looked like.

![Figure 1: What the group actually typed: one trip, ten chats, one traveler at a time.](images/group-chats.png)

**What I mean by loss.** A loss is when someone told the assistant something that still applies, and it doesn't act on it when it matters. I checked two moments: before each new chat, could it list what the group still needed from memory alone, and did the final plan respect it. For every loss, I traced where it went wrong:

- **Never saved:** it never made it into memory.
- **Erased:** it was saved, then overwritten or deleted.
- **Not found:** it was saved, but the search didn't bring it back.
- **Not used:** the assistant saw it and still didn't follow it.

**Four ways to remember.** I gave the same chats to four memory designs, each limited to about a page of notes (1,500 tokens) when it came time to plan:

- **Save everything:** keeps every chat word for word, then searches it for the parts that seem most relevant.
- **Mem0 (paper design):** after each chat, writes down short facts. When something changes, it replaces the old fact.
- **MemGPT-style:** keeps a small notepad of key facts the AI always sees, plus an archive it can search. The AI edits both itself.
- **Memory tool:** the AI keeps its own notes files and rewrites them however it sees fit. This is modeled on Claude's memory tool.

The last three all keep short notes instead of whole chats, so I call them the note-keeping designs.

I also ran the **Mem0 library 2.2**, the version of Mem0 you can download today, on 12 of the trips as a check on my version of its design.

For comparison, I also tried giving the AI every chat in full, a perfect list of the requirements, and no memory at all.

## What I found

- Saving every chat was the worst approach. Everything was stored, but search couldn't find the right parts, and it got worse as chats piled up. After the first chat it could list 67% of what the group needed. By the ninth, only 26% (Figure 4).
- Short notes that get updated worked best. The design from the Mem0 paper kept a short list and rewrote it whenever something changed, like turning "Wes: no hiking" into "Wes: wants at least one hike". It missed only about 4 in 100 requirements in the final plan, the fewest of any design (Figure 2).
- Changes passed on by someone else were the weak spot. When Rafa passed along that Wes now wanted a hike, one design wrote it down but kept planning with no hiking. Across all trips, changes passed on like this were missed about twice as often as changes people made themselves (17% vs 8%; Figures 5 and 6).
- Erasing was rare. Only 4 of about 120 misses came from something being saved and later overwritten or deleted. Most of the rest were not found or not used (Figure 2).

![Figure 2: Most losses were not found or not used. Very few were erased.](images/where-loss-happened.png)

## What I expected

Going in, I expected the save-everything design to lose things at search, and the note-keeping designs to erase things when they rewrote or trimmed their notes. The save-everything design keeps every chat, so if it failed, it would be at search. The Mem0-paper design rewrites its notes, so I expected it to lose a requirement when a later traveler seemed to contradict it, like overwriting Wes's "no hiking" because someone else said they love hikes. MemGPT-style and the memory tool squeeze their notes to stay under the size limit, so I expected them to drop key memories as they tried to compress. And because [MemoryArena](https://arxiv.org/abs/2602.16313) found that memory systems didn't reliably beat simply sending every chat in full on group travel, I expected sending everything to win on the longest trips.

My guesses about the save-everything design and about sending every chat came true. The rest didn't: rewriting almost never erased anything, and the biggest weak spot was one I hadn't predicted, changes passed on secondhand.

## How I tested it

I generated 15 group trips to one made-up city: five with 3 chats, five with 6 and five with 10. Each chat is one traveler talking to the assistant alone, about 1,200–1,400 words, mostly small talk, with two or three real requirements tucked in (a budget, an allergy, a must-do activity). About 41% of later chats change an earlier requirement, sometimes on someone else's behalf, and every 10-chat trip has someone drop out. Because I wrote the script for each trip, I always knew exactly what the group still needed after every chat.

Every design read the same chats in the same order, used the same AI model for its memory work (Claude Haiku), and had the same size limit. At the end, the same planner (Claude Sonnet) built a 3-day itinerary from a fixed catalog of hotels, restaurants and activities, so a script could grade every requirement.

Figure 3 shows one run from start to finish. To trace loss, I saved a copy of each memory after every chat and labeled each requirement as current, outdated or missing. Before each new chat, I also asked each design, from memory alone, "what has the group asked for so far?" I added that recall check midway, after realizing the final plan alone hid a lot of what was happening along the way.

![Figure 3: How each run worked: one loop per chat, then a final plan graded by code.](images/how-tested.png)

The first pilots were too easy: chats were short and every design scored near 100%, so I made chats longer and added the 10-chat trips. The chat writer also had bugs, like splicing an "actually, never mind" right after a real requirement, or adding conditions nobody asked for, so every chat is now read back and checked before use. Finally, I hand-checked 114 of the automatic labels and grades. The memory labels were about 90% right, and that check is where the secondhand-change pattern showed up.

In total: 210 runs plus a check of the real Mem0 library, for about $9.85.

## What happened

The save-everything design got worse with every chat (Figure 4). After the first chat it could list 67% of what the group needed, and by the ninth it was down to 26%. By then it had saved about 20,000 tokens of chat but could only give the planner about 1,500, so search had to pick a smaller and smaller slice, and it missed more each time. The Mem0-paper design held up well at first, staying above 90% through the fifth chat, but it slipped to 62% by the ninth. MemGPT-style and the memory tool were the most stable, staying at 84% or higher the whole way.

![Figure 4: The longer the trip, the less saving everything and both Mem0 versions recall.](images/recall-by-chat.png)

Changes passed on by someone else were a different story. Figure 5 traces one example. When Rafa passed along that Wes now wanted a hike, both the Mem0-paper design and MemGPT-style saved the message, but only Mem0 acted on it. MemGPT-style kept "no hiking", and its final plan had no hike.

![Figure 5: Both saved Rafa's message. Only one acted on it.](images/one-requirement-b.png)

This wasn't a one-off. MemGPT-style missed 26% of requirements that changed during a trip, against 2% of ones that never changed (Figure 6). The changes it missed were mostly ones passed on by someone else: 11 of 26 of those, but only 2 of 24 that people made themselves. Across all four designs, passed-on changes were missed about twice as often as people's own changes (17% vs 8%). Unlike search, this didn't get worse on longer trips. It happened as soon as the change came in, whether that was the third chat or the tenth.

![Figure 6: Changed requirements were missed twice as often, mostly by MemGPT-style.](images/changed-requirements.png)

Two things I didn't set out to test turned out to matter. The first: the open-source Mem0 library ([mem0ai 2.2.1](https://pypi.org/project/mem0ai/2.2.1/)) only adds memories. The [Mem0 paper](https://arxiv.org/abs/2504.19413) (Chhikara et al., 2025) describes an update step that decides, for each new fact, whether to add it, update or delete an old memory, or do nothing. The library's own documentation says the current release uses single-pass, add-only extraction with no update or delete. So after ten chats its store held about 154 memories (around 7,000 tokens), against about 80 (around 1,800) for the paper's design (Figure 7). Most of what it missed was saved but not found: with four times as much to search, less of it fit in what the planner saw. It also kept both "no hiking" and "wants a hike", and because I used one shared memory for the whole group, about half its memories said "User" instead of a name. In my runs it missed about three times as many requirements as the paper's design on the same trips. I ran it with Claude Haiku and my own embedding model rather than its defaults, so this is a check on the design, not a benchmark of the product.

![Figure 7: The Mem0 library only adds, so its memory grew to almost four times the size.](images/store-growth.png)

Second, people leaving was its own problem. When a traveler dropped out, the Mem0-paper design still kept some of their requests in 9 of 30 runs. Notes that say who asked for what make that cleanup possible.

Finally, sending every chat in full got 99.5% of requirements right, as expected. It just read about ten times as much each time.

## What I'd do with this

If I were building shared account memory tomorrow, starting with the agents we're working on at Ping:

- **If the history fits, send it all.** Use a memory system only once the history is too long or too expensive to send every time.
- **Don't just save every chat and search it.** Storing everything isn't remembering. It gets worse with every chat.
- **Keep short notes that replace old facts** when things change, not ones that pile up new versions next to old ones.
- **Put a name on every note.** In shared memory, "User has a peanut allergy" is useless, and you can't clean up after someone leaves.
- **Decide the rule for secondhand changes on purpose.** Holding a relayed change as unconfirmed is reasonable caution, since you wouldn't want anyone to quietly change your allergy, but then the agent needs a way to confirm it, such as asking the owner next time they show up.
- **Measure recall along the way**, not just whether the final task worked.

Anyone building memory shared by several people should care most. A single-user assistant with short histories can mostly ignore this.

## What I can't claim yet

- **The chats are synthetic,** written by Claude Haiku from scripts, and they cover one kind of task: trip planning.
- **These are my own versions of each design,** built from their published descriptions. Only Mem0 was checked against the real library, on one run of 12 trips. MemGPT-style was never compared with the real Letta software.
- **15 trips is small.** Gaps of a few points between the three note-keeping designs aren't reliable. The save-everything design's gap and the recall trends are.
- **The recall grader is imperfect.** It was about 80% accurate on failures when I checked it, so recall for the note-keeping designs is probably 2–3 points higher than shown.
- **The assistant never used its memory mid-chat.** It never asked Wes to confirm a change, for example. A live version where memory shapes each reply is the obvious next study.

The full research brief, code and data are here: [GitHub](https://github.com/taylor-ortiz/micro-research/tree/study-03-memory-autopsy/03-memory-autopsy)
