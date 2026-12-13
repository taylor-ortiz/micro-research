# Sonnet-Writer Ablation Summary (120 Frozen Main Events)

| Setup (Sonnet Writer) | Overall | Chained (8/acct) | Chained Twin-Sep | Singular (4/acct) | Stale Leak | Trap False-Fills | Avg Mem Toks |
|---|---:|---:|---:|---:|---:|---:|---:|
| schema_t2_jev_sonnet | 78% | 70/96 (73%) | 24/48 (50%) | 42/48 (88%) | 0% | 0/12 | 1328 |
| schema_t1_sonnet | 62% | 47/96 (49%) | 11/48 (23%) | 42/48 (88%) | 0% | 0/12 | 565 |

## Per-Pattern Breakdown (Chained)

| Setup | c1_relaps | c2_direct | c3_direct | c4_drift_ | c5_oscill | c6_fallba | c7_happy_ | c8_proven |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| schema_t2_jev_sonnet | 50% | 83% | 50% | 92% | 83% | 67% | 92% | 67% |
| schema_t1_sonnet | 50% | 50% | 8% | 58% | 83% | 58% | 83% | 0% |

## Blind Pairwise Critic (`schema_t2_jev_sonnet` vs `schema_t1_sonnet`)
- **Chained** (n=72): Type 2 wins **35**, Type 1 wins **36**, Ties **1**
- **Singular** (n=24): Type 2 wins **4**, Type 1 wins **8**, Ties **12**

## $0 Deterministic Cross-Account Portfolio Rollup (Sonnet Writer)
- Avg rows per account: **20.4**
- Budget Conflict (P/R/F1): **(1.0, 1.0, 1.0)** -> ['pair_00_b', 'pair_01_b', 'pair_02_b', 'pair_03_b', 'pair_04_b', 'pair_05_b']
- Chronic Slippage (P/R/F1): **(1.0, 1.0, 1.0)** -> ['pair_00_b', 'pair_01_b', 'pair_02_b', 'pair_03_b', 'pair_04_b', 'pair_05_b']
