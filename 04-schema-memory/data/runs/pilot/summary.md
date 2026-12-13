# Study 04 Run Summary

| Setup | Model | Overall | Twin Sep | Workflow | Graveyard | Conflict | Out-Schema | Stale Leak | Trap False-Fills | Avg Mem Toks |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| crm_only | sonnet-5-5 | 25% | 0% | 50% | 50% | 50% | 0% | 100% | — | 0 |
| hybrid_t2_proj | sonnet-5-5 | 79% | 50% | 50% | 100% | 100% | 100% | 0% | 0/4 | 1511 |
| long_context | sonnet-5-5 | 88% | 62% | 50% | 100% | 75% | 100% | 0% | — | 11365 |
| mem0_style | sonnet-5-5 | 75% | 62% | 50% | 100% | 75% | 50% | 25% | 4/4 | 1963 |
| memtool | sonnet-5-5 | 62% | 12% | 50% | 75% | 50% | 100% | 0% | 0/4 | 1790 |
| oracle | sonnet-5-5 | 92% | 75% | 50% | 100% | 100% | 100% | 0% | — | 1365 |
| schema_t1 | sonnet-5-5 | 62% | 25% | 50% | 75% | 75% | 75% | 0% | 0/4 | 1127 |
| schema_t2_proj | sonnet-5-5 | 62% | 25% | 50% | 100% | 50% | 50% | 0% | 0/4 | 1395 |
| schema_t2_raw | sonnet-5-5 | 38% | 25% | 50% | 75% | 75% | 0% | 75% | 0/4 | 1964 |
| schema_t2_ungated | sonnet-5-5 | 58% | 12% | 50% | 50% | 75% | 75% | 0% | 2/4 | 972 |
