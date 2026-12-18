"""So sanh 2 lan benchmark cua engine, theo tung file.

Dung:
    python eval/compare_bench.py bench_a/benchmark.csv bench_b/benchmark.csv \
        --label-a baseline --label-b new

In ra:
  - mean n, mean utilization, valid rate
  - so file thang/hoa/thua
  - delta trung binh + khoang tin cay 95% (paired bootstrap)
  - top file cai thien va top file tut lai
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path


def load(path: Path) -> dict[str, dict]:
    """Doc benchmark.csv cua tools/batch_runner.py hoac eval/fast_bench.py."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        fields = reader.fieldnames or []
    if "test_id" in fields:
        return {row["test_id"]: row for row in rows}
    # fast_bench.py
    out: dict[str, dict] = {}
    for row in rows:
        test_id = row["file"].replace(".json", "")
        util = float(row.get("util") or 0.0) * 100.0
        out[test_id] = {
            "n_effective": row.get("n") or "0",
            "utilization_pct": f"{util}",
            "valid": "True" if str(row.get("valid")) in {"1", "True"} else "False",
        }
    return out


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def bootstrap_ci(deltas: list[float], iters: int = 2000, seed: int = 0) -> tuple[float, float]:
    if not deltas:
        return 0.0, 0.0
    rng = random.Random(seed)
    n = len(deltas)
    means = []
    for _ in range(iters):
        means.append(sum(deltas[rng.randrange(n)] for _ in range(n)) / n)
    means.sort()
    return means[int(0.025 * iters)], means[int(0.975 * iters) - 1]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_a", type=Path)
    ap.add_argument("csv_b", type=Path)
    ap.add_argument("--label-a", default="A")
    ap.add_argument("--label-b", default="B")
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args(argv)

    a = load(args.csv_a)
    b = load(args.csv_b)
    common = sorted(set(a) & set(b))
    if not common:
        print("Khong co test_id chung.")
        return 1

    def get(row: dict, key: str) -> float:
        try:
            return float(row.get(key) or 0.0)
        except ValueError:
            return 0.0

    na = [get(a[t], "n_effective") for t in common]
    nb = [get(b[t], "n_effective") for t in common]
    ua = [get(a[t], "utilization_pct") for t in common]
    ub = [get(b[t], "utilization_pct") for t in common]
    va = [1.0 if (a[t].get("valid") == "True") else 0.0 for t in common]
    vb = [1.0 if (b[t].get("valid") == "True") else 0.0 for t in common]

    delta_n = [y - x for x, y in zip(na, nb)]
    delta_u = [y - x for x, y in zip(ua, ub)]
    lo, hi = bootstrap_ci(delta_n)

    wins = sum(1 for d in delta_n if d > 0)
    ties = sum(1 for d in delta_n if d == 0)
    losses = sum(1 for d in delta_n if d < 0)

    print(f"Files so sanh: {len(common)}")
    print(f"valid rate        : {args.label_a}={mean(va)*100:.2f}%  {args.label_b}={mean(vb)*100:.2f}%")
    print(f"mean n            : {args.label_a}={mean(na):.3f}  {args.label_b}={mean(nb):.3f}  "
          f"delta={mean(nb)-mean(na):+.3f} ({100*(mean(nb)-mean(na))/max(1e-9,mean(na)):+.2f}%)")
    print(f"mean utilization  : {args.label_a}={mean(ua):.3f}%  {args.label_b}={mean(ub):.3f}%  "
          f"delta={mean(ub)-mean(ua):+.3f} pt")
    print(f"delta n 95% CI    : [{lo:+.3f}, {hi:+.3f}]")
    print(f"win/tie/loss      : {wins}/{ties}/{losses}")

    order = sorted(common, key=lambda t: get(b[t], "n_effective") - get(a[t], "n_effective"))
    print(f"\nTop {args.top} tut lai:")
    for t in order[: args.top]:
        d = get(b[t], "n_effective") - get(a[t], "n_effective")
        if d < 0:
            print(f"  {t}: {get(a[t],'n_effective'):.0f} -> {get(b[t],'n_effective'):.0f} ({d:+.0f})")
    print(f"\nTop {args.top} cai thien:")
    for t in order[-args.top:][::-1]:
        d = get(b[t], "n_effective") - get(a[t], "n_effective")
        if d > 0:
            print(f"  {t}: {get(a[t],'n_effective'):.0f} -> {get(b[t],'n_effective'):.0f} ({d:+.0f})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
