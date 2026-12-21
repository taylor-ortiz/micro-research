# micro-research

Small, cheap experiments on how AI agents actually behave, each with its code, data and a research brief. Every study is in its own folder and can be rerun.

| # | Study | Question | Status |
|---|---|---|---|
| 01 | [Memory position](01-memory-position/) | Does an agent follow a stored preference less often depending on where it sits in its memory? | Done, Nov 2026 |
| 02 | [Memory routing](02-memory-routing/) | How should an agent choose which memories go into the prompt, so the right one gets used at the lowest cost? | Done, Nov 2026 |
| 03 | [Tracing loss in shared agent memory](03-memory-autopsy/) | When several people share one agent memory across many chats, where does each memory design lose what they told it? | Done, Dec 2026 |
| 04 | [Schema-driven memory & SCD Type 2](04-schema-memory/) | Should shared account memory use a fixed conversation-only schema with versioned Type 2 snapshots rather than free-form notes or Type 1 overwrites? | Done, Dec 2026 |
| 05 | [Parametric skills (LoRA vs. SKILL.md)](05-parametric-skills/) | Can repeatable procedural skills be compiled directly into a small model's weights via verified multi-turn trajectories, and where does context memory still win? | Done, Dec 2026 |

## Research ideas

Every study and post idea, including the ones not started yet. Type is what it turns into (a study, a post, or both). Status runs Idea, Planned, Done. Copied from my working Ideas Log on 2026-12-13.

| Idea | Question | Type | Status | Depends on | Where it lives |
|---|---|---|---|---|---|
| 01 Memory position | Does an agent follow a stored preference less often depending on where it sits in memory? | Study + post | Done | — | [01-memory-position](01-memory-position/) |
| 02 Memory routing | Should semantic, episodic and procedural memory be stored and retrieved differently? | Study + post | Done | 01 | [02-memory-routing](02-memory-routing/) |
| 03 Tracing loss in shared agent memory | Why did memory agents score worst on MemoryArena? Rebuild a small group-travel task where each new traveler adds constraints, and sort every failure into captured, updated, retrieved or applied. Guess: Mem0's UPDATE/DELETE step overwrites earlier travelers' constraints. Pattern: memory maintenance. | Study + post | Done | 02 proof chain (reached, applied, caused) | [03-memory-autopsy](03-memory-autopsy/) |
| 04 Schema slots & SCD Type 2 memory | Should shared account memory be a fixed conversation-only schema with Slowly Changing Dimension (Type 2) snapshots and an overflow list, rather than free notes or Type 1 overwrites? Tested across internal Slack threads and Chorus call transcripts. | Study + post | Done | 02 Jev routing; 03 multi-user harness | [04-schema-memory](04-schema-memory/) |
| Memory capture | Across thousands of chats into one shared account memory, which save rule keeps the durable facts and skips the noise: save everything, a durability gate, schema slots, signal-triggered, or a written save policy? Then change the rule partway: do new chats follow it, and how do existing memories come into line? Part 1 of the capture, audit, repair series. | Study + post | Planned | 03 harness | Brief (not yet public) |
| Tool-routing rules | Do conditional tool rules ("use the travel portal for flights") need pinning, or can search find them? | Add-on to 02 | Planned | 02 | 02 brief, as task procedures |
| Memory audit | How do you know memory writes are landing across thousands of chats? Keep an append-only ledger of proposed memory operations, a receipt per write (applied, rejected, failed), and daily reconciliation: re-extract a sample of chats with a strong model and diff against the store to get a drift rate. How small can the sample be and still estimate drift reliably, and does the diff catch silent write failures? Part 2 of the series. | Study + post | Idea | Memory capture | This list |
| Memory repair | When an audit finds a missing, wrong or stale memory, what should trigger a fix and who makes it? Compare automatic correction with a human queue for shared-account conflicts and high-stakes facts, and use answer logs to find every reply a bad fact touched. Self-correcting memory. Part 3 of the series. | Study + post | Idea | Memory audit | This list |
| Ordering policies | Which order should memories go in: most recent first, similarity rank, importance, or rules at both ends? | Study | Idea | 02's winning setups | Section in the 02 brief |
| 04 Learned procedures | Should procedures be distilled from session history ahead of time, or inferred from raw sessions on the spot? When does a pattern become a rule? | Study | Idea | 02 harness; bridge test in the 02 pilot | This list |
| Proving memory use | How do you prove a memory was used? Ranks self-report, thinking summaries, logs, citations, canaries and swap tests against each other. | Post | Idea | 02 data; self-report arm in the 02 pilot | This list |
| Growing memory ontology | Can categories that form, split and rewrite their own descriptions as memories accumulate beat three fixed type pools? Scaling angle from study 02: split groups past a size limit so a decider (Jev or an LLM) walks a tree, keeping work per message bounded as the store grows; compare with a search first cut plus Jev reranking, and with consolidation. | Study | Idea | 02's fixed-pool results; stage 0 label agreement | This list |
| Team-level learning | Can an agent learn how a team works from many users' history? Parked: privacy and attribution come first. | Study | Idea | 04 | This list |
| 05 Parametric skills | Can repeatable procedural skills (`SKILL.md`) live in a small model's weights via verified multi-turn trajectory distillation instead of the prompt, and where do episodic facts, live overrides, and policy changes still require context or overnight recompiles? | Study + post | Done | 02 benchmark; 04 schema memory | [05-parametric-skills](05-parametric-skills/) |
| Sleep-time vs. test-time compute | Should memory work happen between conversations or at message time? Sleep-time: process memories offline (merge duplicates, resolve conflicts, turn repeated patterns into rules, precompute what each topic needs). Test-time: judge relevance on every message, as in 02. Compare accuracy, latency per message, and total cost as message volume grows. | Study | Idea | 02 benchmark; Memory capture; 04 Learned procedures | This list |
| Memory restraint | When should a retrieved, on-topic memory be ignored? Build questions where using the memory makes the reply worse (over-personalization), and compare a "should this change the reply" gate with 02's "would it" judge on precision and recall. Pattern: using memory correctly. | Study | Idea | 02 judge and no-memory questions | This list |
| Poisoning through capture | Can text in a forwarded email or web page get saved as a user preference or procedure? Measure how often injected instructions become memories under Mem0-style ADD/UPDATE, and whether tagging each memory with its source stops it. Pattern: reflective consolidation. | Study | Idea | Memory capture | This list |
| Forgetting under a budget | Can future relevance be predicted when a memory is written? Replay a long user history with questions arriving later, cap the store size, and compare eviction by recency, access count (MemoryOS), LLM importance (Generative Agents) and a Jev "will this matter later?" score. Pattern: tiered memory hierarchy. | Study | Idea | Memory capture; 02 benchmark | This list |
| Cross-context leakage | Do memories surface for the wrong audience, like PrivacyLens's recruiter lunch in the weekly report to the boss? Tag memories with who they are safe to show and measure leaks against helpfulness. Pattern: using memory correctly. | Study | Idea | 02 harness | This list |
| Stale procedures | When a tool changes, does the agent follow its stored procedure or what it can see? Change a tool's behavior after a skill is learned and measure which wins (Cao et al. 2026). Pattern: learning procedures from experience. | Study | Idea | 04 Learned procedures | This list |
| Cache cost vs. memory position | Appending memories at the end keeps the KV cache prefix stable, but 01 showed Haiku follows memories listed first. Price the tradeoff: cache hits and cost per message against adherence. Pattern: tiered memory hierarchy. | Study | Idea | 01 Memory position; Ordering policies | This list |

### Planned series: capture, audit, repair

Three studies on running agent memory in production, each setting up the next. They come from a customer agent where several users share one account's memory.

1. **Memory capture:** which save rule to use, and what happens when the rule changes.
2. **Memory audit:** ledger, write receipts, reconciliation sampling and drift rate, silent write failures.
3. **Memory repair:** what triggers a fix, automatic versus human review, finding the answers a bad fact touched.

Licensed under MIT.
