| Setup | Satisfaction | Runs | Violated | Never captured | Lost in a later session | Not retrieved | Retrieved, not applied | Memory tokens |
|---|---|---|---|---|---|---|---|---|
| log | 86% | 30 | 53/394 | 0 | 0 | 53 | 0 | 1419 |
| mem0 | 97% | 30 | 15/394 | 0 | 0 | 11 | 4 | 1231 |
| mem0_real | 90% | 12 | 16/142 | 3 | 0 | 12 | 1 | 1310 |
| memgpt | 95% | 30 | 21/394 | 15 | 1 | 0 | 5 | 1420 |
| memtool | 93% | 30 | 29/394 | 18 | 3 | 4 | 4 | 1458 |
| long_context | 100% | 30 | 2/394 | – | – | 0 | 2 | 15347 |
| oracle | 100% | 30 | 0/394 | – | – | 0 | 0 | 334 |
| no_memory | 48% | 30 | 198/394 | – | – | – (198 with no memory) | 0 | 0 |

Per-chat recall (before each new chat, answered from memory only)

| Setup | Share recalled correctly | Recall failures | Not in memory | Stored, not recalled | Stale recalled | Median chats until forgotten |
|---|---|---|---|---|---|---|
| log | 56% | 282 | 0 | 282 | 0 | 0.0 |
| mem0 | 92% | 98 | 14 | 69 | 15 | 1 |
| mem0_real | 87% | 48 | 6 | 39 | 3 | 0 |
| memgpt | 92% | 60 | 30 | 23 | 7 | 1 |
| memtool | 92% | 69 | 29 | 37 | 3 | 1.0 |
| long_context | 98% | 15 | 0 | 15 | 0 | 0 |
| oracle | 100% | 0 | 0 | 0 | 0 | 0 |
| no_memory | 1% | 358 | 0 | 0 | 0 | 0.0 |

Cost: $7.465

| Step | Calls | Dollars |
|---|---|---|
| label_context | 162 | $0.161 |
| label_snapshot | 635 | $0.418 |
| mem0_extract | 190 | $0.088 |
| mem0_update | 190 | $0.122 |
| mem0real_extract | 65 | $0.161 |
| memgpt_write | 484 | $0.444 |
| memtool_write | 1018 | $1.056 |
| plan | 223 | $3.696 |
| plan_haiku | 222 | $0.380 |
| recall_answer | 874 | $0.589 |
| recall_grade | 873 | $0.349 |