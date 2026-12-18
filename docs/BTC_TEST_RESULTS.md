# BTC Train Benchmark Results (Updated)

Input: 1,000 BTC input JSON files in `tests/btc/` (set_000000.json .. set_000999.json).
Sample output for set_000000.json: `docs/btc_set_000000_output.json`
(generated from the final build, `--time-budget 10`).

## 1. Input data

- 1,000 input files (each a 3000x3000 mm sheet + pieces to cut).
- 3 result groups in repo:
  - `full_base_1s.csv`, `full_base_10s.csv` - baseline (old model + old engine)
  - `full_v2_1s.csv`, `full_v2_10s.csv` - model v2, old engine
  - `final_1000_1s.csv`, `final_1000_10s.csv` - final build (model v2 + upgraded engine)
- Each CSV has 1,000 rows, columns: file, n, n_ub, wa, util, ms, valid, rc.

## 2. Model v2 quality (5-fold GroupKFold)

Source: `ml_pipeline/reports/train_report_v2.json`.

| metric | baseline | model v2 | note |
|---|---|---|---|
| rank_spearman | -0.188 | 0.4531 | +0.641 |
| pairwise_order_accuracy | - | 0.6801 | new (BPR pairwise loss) |
| angle_macro_recall | - | 0.2261 | new |
| angle_top1 (CV) | 0.284 | 0.6222 | +0.338 |
| angle_top3 (CV) | 0.284 | 0.9132 | +0.629 |

## 3. 1000-file benchmark

### 3.1 Budget 1s/file

| metric | baseline | model v2 | final build |
|---|---|---|---|
| mean_n | 11.655 | 12.930 | **12.754** |
| mean utilization | 48.58% | 54.90% | **54.03%** |
| n / n_ub | 0.4984 | 0.5635 | 0.5545 |
| valid files | 1000/1000 | 1000/1000 | 1000/1000 |

vs baseline: +1.099 n/file (+9.43%), W/T/L = 572/329/99; delta mean CI 95% [+0.93, +1.26].
Note: at 1s the final build is ~1.4% below model-only v2 (12.754 vs 12.930) because contact sliding + vertex candidates consume budget.

### 3.2 Budget 10s/file

| metric | baseline | model v2 | final build |
|---|---|---|---|
| mean_n | 13.739 | 14.093 | **14.272** |
| mean utilization | 58.82% | 60.54% | **61.51%** |
| n / n_ub | 0.6039 | 0.6217 | 0.6316 |
| valid files | 1000/1000 | 1000/1000 | 1000/1000 |

vs baseline: +0.533 n/file (+3.88%), W/T/L = 487/422/91; delta CI 95% [+0.47, +0.59].
vs model-only v2: +0.179 n/file (+1.27%).

## 4. Engine progression (20 first files)

| variant | 1s: mean_n / util | 10s: mean_n / util | conclusion |
| A1 | 13.60 / 57.69% | 14.40 / 61.44% | baseline |
| A1B | 3.95 / 15.31% | 12.45 / 51.13% | bug, discard |
| A1C | 13.55 / 57.52% | 14.45 / 61.68% | fixed |
| A1D | 13.75 / 58.18% | 14.90 / 63.56% | final |
| A1D + LinUCB | 13.75 / 58.18% | 14.90 / 63.56% | final + RL/LinUCB |

## 5. Budget choice

On 20 files, 10s and 30s give identical results (mean_n 14.05, util 59.78%) - solver converged before 10s, so 10s is chosen.

## 6. Checker spot-check

20 first files, `--time-budget 10`: 20/20 VALID, mean_n = 14.80, mean utilization = 63.03%.

## 7. Data files

- `full_base_1s.csv`, `full_base_10s.csv`
- `full_v2_1s.csv`, `full_v2_10s.csv`
- `final_1000_1s.csv`, `final_1000_10s.csv`
