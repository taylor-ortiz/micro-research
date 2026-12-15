# Schema-Driven Type 2 Memory for Enterprise Agents

*The cost of overwriting agent memory: most frameworks rip and replace old facts or pile up loose notes. I borrowed Slowly Changing Dimensions from data warehousing to track a dimension's memory over time.*

![Schema-Driven Type 2 Memory](hero.jpg)

## Why I looked at this

Primarily, the idea of schema-driven Type 2 memory (borrowing Slowly Changing Dimensions Type 2 from data warehousing, where a new versioned row is appended only when an attribute changes rather than taking full daily snapshots) began from a simple axiom: "Agents in the enterprise, much like traditional automation and insight, need a shared schema for memory. Capturing standardized context from multiple users as memory snapshots across a core dimension (customers, accounts, deals) will significantly improve both response quality and the change history an agent holds over time."

Today, most memory frameworks handle changing facts in one of two ways: they either rip and replace the old fact with the new one (a Type 1 overwrite), or they append loose notes to a flat list and hope search pulls the right ones back later. With an overwrite, a $50k budget cap that grew from $20k looks identical to a $50k cap cut down from $150k. Currently in our solutions, there are so many avenues of memory management with little proven effectiveness. In high-volume enterprise surfaces like Slack and Chorus, memory compounds quickly, so picking the right architecture early matters. Getting the most out of snapshot memory is an upfront commitment.

## What I found

Across 144 test questions drawn from simulated Slack threads and Chorus calls, selective Type 2 memory (routed by a lightweight decision model, Jev) reached 78% accuracy. That matched and slightly beat dumping every raw transcript straight into the prompt (75%) while using 88% fewer tokens. On simple current-fact lookups, it tied overwrite-only Type 1 (88% each), while on history-dependent decisions it beat Type 1 by 24 points (73% vs. 49%).

Beyond the scores, three practical lessons stood out. First, preserving change history does not just give an agent more facts; it changes how the agent reasons when two accounts look identical on the surface. Second, Type 2 memory only pays off when paired with selective routing and a strong offline writer, since raw history dumps crowd out current context and sloppy writes stick around forever. Third, standardizing memory on the way in (schema-on-write) turns messy conversations into structured tables you can query with plain SQL across accounts, avoiding a continual LLM traversal tax.

## What I expected

I believed that a fixed, standardized schema would outpace an unstructured list of accumulated memories, because there are core details we want everyone on a team to share. In modern enterprises, business units share a commonality of thought and practice. There are always idiosyncratic details that sit adjacent to a role, but deal context, customer sentiment shifts, and organic team discussions all orbit a centralized theme and mission. My bet was that you could standardize and capture those recurring signals across every account, keeping them ready at runtime to drive better decisions.

## How I tested it

We are currently focused on building GTM agents that impact top and bottom line (like everyone else), so an account planning agent experience felt right. I started with 12 simulated companies, grouped into 6 twin pairs. Each pair shared identical CRM records and identical Type 1 values (standard overwrite-only memory). The only thing different between the twins was their historical trail. For example, one trail showed an increasing budget and the other showed a decreasing one, each captured through unstructured conversation as Type 2 attributes on that account. There were 10 conversations per company (120 total), made up of 6 Slack threads and 4 Chorus call transcripts, including one off-topic chatter thread per company to evaluate which approaches saved junk.

I defined an 11-slot conversation-only schema (plus an overflow bucket for one-off quirks) that memory was extracted into. This was a bit tricky because I did not want to track fields that would normally live in a CRM database, while still choosing signals worth passively capturing from everyone. I landed on the following:

* Champion and power map
* Competitive landscape
* Unspoken objections
* Deal strategy graveyard (plays already tried and killed)
* Commercial and budget posture
* Real timeline and slippage
* Communication guardrails and red lines
* Temporary conditions (like a temporary code freeze)
* Account risk and sentiment arc
* Team alignment and agent autonomy
* Open commitments and blockers

I asked 12 questions per company (144 total). 8 were history-dependent (96 total), such as whether to pitch a multi-year expansion or a starter deal, whether a June 30 launch date is credible or chronically slipping, or whether the agent should auto-send a weekly recap or pause for approval. The other 4 were simple lookups (48 total), such as the current budget cap, whether a Q1 code freeze is still active, or a one-off executive quirk.

Every memory approach competed on the same 144 questions under the same 2,000-token memory cap: selective Type 2 (using Jev to gate writes and decide when a question needs history), raw Type 2 dumped without a selector, overwrite-only Type 1, two unstructured baselines (a Mem0-style note list and a single Markdown file), a raw transcript dump with no cap (~10,908 tokens), and an Oracle ceiling. Oracle here means that I skipped the decision model and extraction completely, and just gave the ground-truth Type 2 history directly to the agent to gauge what a perfect score would look like to compare against. To keep the comparison fair, overwrite-only Type 1 used the exact same Jev write gate, 11-slot schema, and writer LLM as Type 2. The only difference was that Type 1 replaced the existing detail, while selective Type 2 appended a new versioned row and used a single Jev call at question time to determine if a history pull was needed versus just relying on the latest fact. Memory writes ran offline after conversations wrapped (tested with both Claude Haiku 5.5 and Sonnet 5.5 as the writer), while Sonnet 5.5 answered every question.

![Selective Type 2 Memory Architecture](architecture.png)

## What happened

The most interesting finding was the answers and guidance the chat gave based on the historical snapshot memory it possessed at the time it ran. Remember the twin account pairs above? This became extremely important because it allowed us to observe the agent behavior on both sides of the coin. Figure 2 below shows a real example from our run (Meridian FinTech), where both twins ended at the exact same $120k budget cap, yet opposite snapshot histories steered the agent in opposite directions.

![Same Current Fact, Opposite Agent Decisions](figure2_twins.png)

This is important because it made me question the meaning of a memory. If a memory is consistently overwritten with new state, what meaning do we lose out on that Type 2 might provide?

![Memory Accuracy and Token Cost Across 144 Questions](scoreboard.png)

Overall, selective Type 2 with a Sonnet writer led every real system at 78% accuracy, matching raw transcript dumps (75%) at 88% fewer tokens and beating overwrite-only Type 1 (62% overall, 49% on history).

### Findings

The second major reveal was the slots in the schema. All 11 slots write into the same fixed table structure with a small set of allowed columns: `slot`, `value`, `source_channel`, and `status`.

![Sample Type 2 Snapshot Records Over Time](snapshot_records.png)

A key part here is how good your "writer" is. The writer is the LLM that scans the chats and extracts sleep-state memory. As it scans, it determines the text and other attributes and writes them as a subsequent snapshot. (In our run, upgrading just the writer from Haiku to Sonnet cut stored rows nearly in half and dropped off-topic noise to 0%.) The beauty of this comes in two places. Standardized schemas help classifier models or traditional LLMs reason through capture and extraction much more fluidly, and they also make plain SQL much more plausible for pulling a broader corpus of insight across shared accounts. Pre-engineering and standardized assignment set the stage for lightning-fast retrieval the old-fashioned way. Or, it severely diminishes the context injection for synthesis tasks that are using an LLM to perform a broader insight. It is the classic schema-on-write versus schema-on-read tradeoff showing up in AI agents. With loose memory (schema-on-read), you would need to pay a continual LLM traversal tax that only gets more expensive.

Dumping raw Type 2 actually hurt the accuracy score, dropping it to 53% (50% on simple lookups) compared to 78% with selective routing. This is likely because of the 2k token cap, but like many other studies, I find exhaustive injection to be a less than suitable option, and as context accumulates over time, you run the risk of increasing latency, flooding the window too much, or just outright cutting off important context. I continue to find that using a decision model to select what enters context beats out raw context injection every time. In practice, Jev knew when to pull history and when to stay out of the way: it pulled the Type 2 history chain on 94% of history-dependent questions, and skipped history altogether on 86% of routine current-fact lookups (relying only on the latest value), all for under $0.05 across the entire study.

## What I'd do with this

As I reflect on what this means for me and my team, it gives real promise to doing the upfront work of deciding what context actually moves deals. Capturing snapshots of those memories across multiple systems, and sharing them across a workforce, can measurably influence decision-making. I would start by corralling business leaders to define a shared memory space whose change history provides the context that makes the difference in planning. Alternatively, I would look at an existing semantic layer, analyze the biggest drivers of insight for an org, and reverse-engineer what passive conversational context could make a favorable impact on those metrics. That would directly drive what we capture and standardize. The most revealing part of this experience for me was stepping back to consider the shape and depth of a memory, and the role both play in context-driven reasoning for agents. Most of the conversation today is about storing and retrieving more memories, not how a memory's structure and history actually change how an agent reasons.

## What I can't claim yet

A few honest limits and confounds in this run:

* **Small sample:** Only 12 simulated accounts (6 twin pairs), so 78% vs. 75% (112 vs. 108 out of 144) is really a tie with raw transcripts at 88% fewer tokens, not a blowout.
* **History-heavy question mix:** 8 of 12 questions (67%) needed history, which flatters Type 2 in the overall average.
* **Short synthetic calls:** Simulated Chorus calls (~800 words) were shorter and cleaner than real 45-minute calls (~10k words).
* **Weaker loose baseline:** Loose notes used Haiku + keyword search (BM25), not Sonnet + embeddings.
* **Blind judge tie:** A blind side-by-side critic comparing Type 1 vs. Type 2 prose answers tied (35 to 36).

**What I want to test next:**

* Using Jev to classify status tags directly on the write path (to see if a cheaper writer like Haiku can match Sonnet's clean snapshots).
* Real-time vs. sleep-state write timing.
* Schema evolution: watching what keeps landing in the overflow bucket over time and promoting recurring themes into new standardized schema slots.

Full research brief, code, and raw run data: [04-schema-memory on GitHub](https://github.com/taylor-ortiz/micro-research/tree/main/04-schema-memory).
