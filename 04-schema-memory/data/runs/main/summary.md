# Study 04 Main Run Summary (Trailing Breadcrumbs vs. Singular Facts)

| Setup | Overall | Chained (8/acct) | Chained Twin-Sep | Singular (4/acct) | Stale Leak | Trap False-Fills | Avg Mem Toks |
|---|---:|---:|---:|---:|---:|---:|---:|
| oracle | 92% | 85/96 (89%) | 37/48 (77%) | 48/48 (100%) | 0% | — | 1850 |
| long_context | 75% | 70/96 (73%) | 27/48 (56%) | 38/48 (79%) | 0% | — | 10908 |
| schema_t2_jev | 75% | 66/96 (69%) | 22/48 (46%) | 42/48 (88%) | 4% | 1/12 | 1677 |
| loose_notes | 72% | 67/96 (70%) | 21/48 (44%) | 37/48 (77%) | 4% | 12/12 | 1970 |
| schema_t1 | 72% | 57/96 (59%) | 18/48 (38%) | 46/48 (96%) | 0% | 1/12 | 1607 |
| loose_doc | 55% | 47/96 (49%) | 9/48 (19%) | 32/48 (67%) | 12% | 10/12 | 1906 |
| schema_t2_raw | 53% | 52/96 (54%) | 9/48 (19%) | 24/48 (50%) | 0% | 1/12 | 1952 |

## Per-Pattern Breakdown (Chained Scenarios)

| Setup | c1_relaps | c2_direct | c3_direct | c4_drift_ | c5_oscill | c6_fallba | c7_happy_ | c8_proven |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| oracle | 100% | 67% | 92% | 100% | 100% | 50% | 100% | 100% |
| long_context | 25% | 67% | 42% | 100% | 100% | 75% | 92% | 83% |
| schema_t2_jev | 50% | 58% | 25% | 100% | 92% | 58% | 92% | 75% |
| loose_notes | 67% | 75% | 33% | 83% | 83% | 58% | 83% | 75% |
| schema_t1 | 50% | 50% | 33% | 100% | 92% | 58% | 92% | 0% |
| loose_doc | 33% | 50% | 17% | 100% | 50% | 67% | 58% | 17% |
| schema_t2_raw | 50% | 50% | 42% | 92% | 50% | 50% | 67% | 33% |

## Jev Global Single-vs-Chain Gate Behavior (`schema_t2_jev`)
- Chained scenarios where Jev pulled history chains: **90/96 (94%)**
- Singular scenarios where Jev stayed single-memory (0 chains pulled): **31/48 (65%)**

## Blind Pairwise Critic (`schema_t2_jev` vs. `schema_t1`)
- **Chained scenarios** (n=72): Type 2 wins **29**, Type 1 wins **41**, Ties **2**
- **Singular scenarios** (n=24): Type 2 wins **6**, Type 1 wins **7**, Ties **11**

## Cross-Account Portfolio Rollup (Standardized Schema vs. Loose Lists)

| System | LLM Calls | Cost | Budget Conflict F1 (P/R/F1) | Chronic Slippage F1 (P/R/F1) |
|---|---:|---:|---|---|
| schema_t2_jev_deterministic | 0 | $0.0000 | (0.333, 0.5, 0.4) | (0.75, 1.0, 0.857) |
| loose_notes | 2 | $0.0552 | (1.0, 0.333, 0.5) | (1.0, 0.5, 0.667) |
| loose_doc | 2 | $0.0573 | (1.0, 0.833, 0.909) | (1.0, 1.0, 1.0) |
