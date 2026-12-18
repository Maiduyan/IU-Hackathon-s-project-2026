"""Huấn luyện MLP 12 -> 32 -> 32 -> 17 và xuất ``neural_weights.hpp``.

Nhãn:
  - out[0]      : priority_score (MSE)
  - out[1..16]  : logits 16 bin góc xoay (CrossEntropy)

Chia fold theo ``file_id`` (GroupKFold) để báo cáo không bị rò rỉ dữ liệu.
Sau khi báo cáo, train lại trên toàn bộ dữ liệu với số epoch chọn từ CV và
xuất trọng số double (bảo đảm parity tuyệt đối với bản C++).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch import nn

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from features import FEATURE_NAMES  # noqa: E402

ANGLE_BINS = 16
INPUT_DIM = 12
HIDDEN = 32
OUTPUT_DIM = 1 + ANGLE_BINS


class WarmStartMLP(nn.Module):
    def __init__(self) -> None:
        super().__init__()
        self.fc1 = nn.Linear(INPUT_DIM, HIDDEN)
        self.fc2 = nn.Linear(HIDDEN, HIDDEN)
        self.fc3 = nn.Linear(HIDDEN, OUTPUT_DIM)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = torch.relu(self.fc1(x))
        x = torch.relu(self.fc2(x))
        return self.fc3(x)


@dataclass
class Scaler:
    mean: np.ndarray
    std: np.ndarray

    @classmethod
    def fit(cls, X: np.ndarray) -> "Scaler":
        mean = X.mean(axis=0)
        std = X.std(axis=0)
        std = np.where(std > 1e-12, std, 1.0)
        return cls(mean=mean, std=std)

    def transform(self, X: np.ndarray) -> np.ndarray:
        return (X - self.mean) / self.std


def rankdata(values: np.ndarray) -> np.ndarray:
    order = np.argsort(values, kind="mergesort")
    ranks = np.empty(len(values), dtype=np.float64)
    sorted_values = values[order]
    i = 0
    while i < len(values):
        j = i + 1
        while j < len(values) and sorted_values[j] == sorted_values[i]:
            j += 1
        ranks[order[i:j]] = 0.5 * (i + j - 1) + 1.0
        i = j
    return ranks


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 3:
        return 0.0
    ra = rankdata(a)
    rb = rankdata(b)
    ra -= ra.mean()
    rb -= rb.mean()
    denom = math.sqrt(float(np.sum(ra * ra) * np.sum(rb * rb)))
    if denom <= 0.0:
        return 0.0
    return float(np.sum(ra * rb) / denom)


def metrics(priority: np.ndarray, logits: np.ndarray, y_rank: np.ndarray,
            y_angle: np.ndarray, file_id: np.ndarray | None = None) -> dict:
    pred_top1 = np.argmax(logits, axis=1)
    top3 = np.argsort(-logits, axis=1)[:, :3]
    top3_hit = np.any(top3 == y_angle[:, None], axis=1)
    base = {
        "rank_mae": float(np.mean(np.abs(priority - y_rank))),
        "rank_spearman": spearman(priority, y_rank),
        "angle_top1": float(np.mean(pred_top1 == y_angle)),
        "angle_top3": float(np.mean(top3_hit)),
        "n": int(len(y_rank)),
    }
    if file_id is None:
        return base

    # --- Metric theo file (không rò rỉ qua fold) ---
    per_file_spearman: list[float] = []
    pairwise_accs: list[float] = []
    for fid in np.unique(file_id):
        idx = np.where(file_id == fid)[0]
        if len(idx) < 2:
            continue
        per_file_spearman.append(float(spearman(priority[idx], y_rank[idx])))
        pairwise_accs.append(_pairwise_order_accuracy(priority[idx], y_rank[idx]))

    # --- Angle macro-recall (trung bình recall trên mỗi bin có mẫu) ---
    n_bins = int(logits.shape[1])
    bin_recalls: list[float] = []
    for b in range(n_bins):
        gt_b = y_angle == b
        if gt_b.sum() == 0:
            continue
        bin_recalls.append(float((pred_top1[gt_b] == b).mean()))
    angle_macro_recall = float(np.mean(bin_recalls)) if bin_recalls else 0.0

    # --- Top3 cân bằng theo bin (macro top3) ---
    bin_top3: list[float] = []
    for b in range(n_bins):
        gt_b = y_angle == b
        if gt_b.sum() == 0:
            continue
        bin_top3.append(float(np.any(top3[gt_b] == b, axis=1).mean()))
    angle_top3_balanced = float(np.mean(bin_top3)) if bin_top3 else 0.0

    base.update({
        "spearman_per_file_mean": float(np.mean(per_file_spearman)) if per_file_spearman else 0.0,
        "spearman_per_file_std": float(np.std(per_file_spearman)) if per_file_spearman else 0.0,
        "pairwise_order_accuracy": float(np.mean(pairwise_accs)) if pairwise_accs else 0.0,
        "angle_macro_recall": angle_macro_recall,
        "angle_top3_balanced": angle_top3_balanced,
    })
    return base


def _pairwise_order_accuracy(priority: np.ndarray, rank: np.ndarray) -> float:
    """Tỷ lệ cặp mảnh trong cùng file mà thứ tự ưu tiên dự đoán khớp với thứ tự đặt thực tế.

    rank cao hơn = đặt sớm hơn = priority dự đoán nên cao hơn. Bỏ qua cặp rank bằng nhau.
    """
    n = len(priority)
    if n < 2:
        return 0.0
    prio_diff = priority[:, None] - priority[None, :]
    rank_diff = rank[:, None] - rank[None, :]
    mask = rank_diff != 0
    match = (prio_diff > 0) == (rank_diff > 0)
    iu = np.triu_indices(n, k=1)
    mask2 = mask[iu]
    match2 = match[iu]
    if mask2.sum() == 0:
        return 0.0
    return float(match2[mask2].mean())


def build_pairs(
    files: np.ndarray,
    ranks: np.ndarray,
    max_per_file: int = 64,
    seed: int = 0,
) -> tuple[np.ndarray | None, np.ndarray | None]:
    """Sinh cap (i, j) cung file voi rank[i] > rank[j] cho BPR loss."""
    rng = np.random.default_rng(seed)
    pi: list[int] = []
    pj: list[int] = []
    for fid in np.unique(files):
        idx = np.where(files == fid)[0]
        if len(idx) < 2:
            continue
        made = 0
        attempts = 0
        limit = max_per_file * 10
        while made < max_per_file and attempts < limit:
            attempts += 1
            a = int(rng.integers(0, len(idx)))
            b = int(rng.integers(0, len(idx)))
            if a == b:
                continue
            ra, rb = float(ranks[idx[a]]), float(ranks[idx[b]])
            if abs(ra - rb) < 1e-6:
                continue
            if ra < rb:
                a, b = b, a
            pi.append(int(idx[a]))
            pj.append(int(idx[b]))
            made += 1
    if not pi:
        return None, None
    return np.asarray(pi, dtype=np.int64), np.asarray(pj, dtype=np.int64)


def train_model(
    Xtr: np.ndarray,
    ytr_rank: np.ndarray,
    ytr_angle: np.ndarray,
    wtr: np.ndarray,
    Xva: np.ndarray | None,
    yva_rank: np.ndarray | None,
    yva_angle: np.ndarray | None,
    wva: np.ndarray | None,
    max_epochs: int,
    seed: int,
    patience: int = 40,
    mse_weight: float = 1.0,
    ce_weight: float = 1.0,
    wtr_angle: np.ndarray | None = None,
    wva_angle: np.ndarray | None = None,
    file_tr: np.ndarray | None = None,
    pair_weight: float = 0.0,
    pair_i: np.ndarray | None = None,
    pair_j: np.ndarray | None = None,
) -> tuple[WarmStartMLP, int, dict]:
    torch.manual_seed(seed)
    np.random.seed(seed)
    model = WarmStartMLP()
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3, weight_decay=1e-5)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=max(1, max_epochs), eta_min=1e-5
    )

    Xtr_t = torch.from_numpy(Xtr.astype(np.float32))
    rank_t = torch.from_numpy(ytr_rank.astype(np.float32))
    angle_t = torch.from_numpy(ytr_angle.astype(np.int64))
    weight_t = torch.from_numpy(wtr.astype(np.float32))
    angle_weight_t = torch.from_numpy(
        (wtr if wtr_angle is None else wtr_angle).astype(np.float32)
    )
    file_t = (
        torch.from_numpy(file_tr.astype(np.int64)) if file_tr is not None else None
    )
    pair_i_t = (
        torch.from_numpy(pair_i.astype(np.int64)) if pair_i is not None else None
    )
    pair_j_t = (
        torch.from_numpy(pair_j.astype(np.int64)) if pair_j is not None else None
    )
    PAIR_BATCH = 2048

    Xva_t = None
    if Xva is not None:
        Xva_t = torch.from_numpy(Xva.astype(np.float32))
        va_rank = torch.from_numpy(yva_rank.astype(np.float32))
        va_angle = torch.from_numpy(yva_angle.astype(np.int64))
        va_weight = torch.from_numpy(wva.astype(np.float32))
        va_angle_weight = torch.from_numpy(
            (wva if wva_angle is None else wva_angle).astype(np.float32)
        )

    best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
    best_loss = math.inf
    best_epoch = 0
    stale = 0
    batch_size = min(256, max(32, len(Xtr) // 8))
    epochs_run = 0

    for epoch in range(1, max_epochs + 1):
        epochs_run = epoch
        model.train()
        permutation = torch.randperm(len(Xtr_t))
        for start in range(0, len(Xtr_t), batch_size):
            idx = permutation[start : start + batch_size]
            batch_x = Xtr_t[idx]
            batch_weight = weight_t[idx]
            batch_angle_weight = angle_weight_t[idx]
            out = model(batch_x)
            mse = (out[:, 0] - rank_t[idx]) ** 2
            ce = nn.functional.cross_entropy(
                out[:, 1:], angle_t[idx], reduction="none"
            )
            loss_rank = (mse * batch_weight).sum() / torch.clamp(
                batch_weight.sum(), min=1e-6
            )
            loss_angle = (ce * batch_angle_weight).sum() / torch.clamp(
                batch_angle_weight.sum(), min=1e-6
            )
            loss = mse_weight * loss_rank + ce_weight * loss_angle
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()

        # --- BPR pairwise ranking loss tren cap (cung file, khac rank) ---
        if pair_weight > 0.0 and pair_i_t is not None:
            perm_p = torch.randperm(len(pair_i_t))
            for ps in range(0, len(pair_i_t), PAIR_BATCH):
                pb = perm_p[ps : ps + PAIR_BATCH]
                hi = model(Xtr_t[pair_i_t[pb]])[:, 0]
                lo = model(Xtr_t[pair_j_t[pb]])[:, 0]
                loss_pair = nn.functional.softplus(-(hi - lo)).mean()
                optimizer.zero_grad()
                (pair_weight * loss_pair).backward()
                optimizer.step()
        scheduler.step()

        if Xva_t is not None:
            model.eval()
            with torch.no_grad():
                out = model(Xva_t)
                mse = (out[:, 0] - va_rank) ** 2
                ce = nn.functional.cross_entropy(
                    out[:, 1:], va_angle, reduction="none"
                )
                val_loss = float(
                    mse_weight
                    * ((mse * va_weight).sum() / torch.clamp(va_weight.sum(), min=1e-6))
                    + ce_weight
                    * (
                        (ce * va_angle_weight).sum()
                        / torch.clamp(va_angle_weight.sum(), min=1e-6)
                    )
                )
            if val_loss < best_loss - 1e-6:
                best_loss = val_loss
                best_epoch = epoch
                stale = 0
                best_state = {
                    k: v.detach().clone() for k, v in model.state_dict().items()
                }
            else:
                stale += 1
                if stale >= patience:
                    break

    if Xva_t is not None:
        model.load_state_dict(best_state)

    info = {
        "best_val_loss": best_loss if math.isfinite(best_loss) else None,
        "best_epoch": best_epoch,
        "epochs_run": epochs_run,
    }
    return model, (best_epoch or max_epochs), info


def model_to_arrays(model: WarmStartMLP) -> dict[str, np.ndarray]:
    return {
        "W1": model.fc1.weight.detach().numpy().astype(np.float64),
        "b1": model.fc1.bias.detach().numpy().astype(np.float64),
        "W2": model.fc2.weight.detach().numpy().astype(np.float64),
        "b2": model.fc2.bias.detach().numpy().astype(np.float64),
        "W3": model.fc3.weight.detach().numpy().astype(np.float64),
        "b3": model.fc3.bias.detach().numpy().astype(np.float64),
    }


def forward_numpy(x: np.ndarray, params: dict[str, np.ndarray]) -> np.ndarray:
    z1 = x @ params["W1"].T + params["b1"]
    a1 = np.maximum(z1, 0.0)
    z2 = a1 @ params["W2"].T + params["b2"]
    a2 = np.maximum(z2, 0.0)
    return a2 @ params["W3"].T + params["b3"]


def _fmt(value: float) -> str:
    if value == 0.0:
        return "0.0"
    return f"{value:.17g}"


def _emit_array(
    lines: list[str],
    name: str,
    values: np.ndarray,
    dtype: str = "double",
    rows: int | None = None,
    cols: int | None = None,
) -> None:
    if rows is None or cols is None:
        flat = values.reshape(-1)
        lines.append(f"inline constexpr {dtype} {name}[{len(flat)}] = {{")
        for i in range(0, len(flat), 6):
            chunk = ", ".join(_fmt(v) for v in flat[i : i + 6])
            lines.append(f"    {chunk},")
        lines.append("};")
        return

    lines.append(f"inline constexpr {dtype} {name}[{rows}][{cols}] = {{")
    for r in range(rows):
        chunk = ", ".join(_fmt(v) for v in values[r])
        lines.append(f"    {{{chunk}}},")
    lines.append("};")


def export_header(
    path: Path,
    scaler: Scaler,
    params: dict[str, np.ndarray],
) -> None:
    lines: list[str] = [
        "// neural_weights.hpp - AUTO-GENERATED by train_and_export.py.",
        "// MLP 12 -> 32 -> 32 -> 17, ReLU, StandardScaler, double weights.",
        "// Standalone C++17 header: no ML libraries, no network access.",
        "#pragma once",
        "",
        "#include <algorithm>",
        "#include <array>",
        "#include <cmath>",
        "#include <vector>",
        "",
        "namespace mlp {",
        "",
        f"inline constexpr int kNeuralInputs = {INPUT_DIM};",
        f"inline constexpr int kNeuralHidden = {HIDDEN};",
        f"inline constexpr int kNeuralOutputs = {OUTPUT_DIM};",
        f"inline constexpr int kAngleBins = {ANGLE_BINS};",
        "",
        "struct NeuralFeatures {",
        "    double v[kNeuralInputs] = {};",
        "};",
        "",
        "struct WarmStartResult {",
        "    std::vector<int> order;                        // priority order",
        "    std::vector<std::array<int, 3>> top3_angles;   // top-3 angle bins",
        "};",
        "",
    ]
    _emit_array(lines, "kFeatureMean", scaler.mean)
    _emit_array(lines, "kFeatureStd", scaler.std)
    _emit_array(lines, "kW1", params["W1"], rows=HIDDEN, cols=INPUT_DIM)
    _emit_array(lines, "kB1", params["b1"])
    _emit_array(lines, "kW2", params["W2"], rows=HIDDEN, cols=HIDDEN)
    _emit_array(lines, "kB2", params["b2"])
    _emit_array(lines, "kW3", params["W3"], rows=OUTPUT_DIM, cols=HIDDEN)
    _emit_array(lines, "kB3", params["b3"])

    lines.extend(
        [
            "",
            "// Forward pass in double, same accumulation order as Python float64.",
            "inline std::array<double, kNeuralOutputs> neural_forward(",
            "    const NeuralFeatures& raw) {",
            "    std::array<double, kNeuralInputs> x{};",
            "    for (int i = 0; i < kNeuralInputs; ++i) {",
            "        const double std = (kFeatureStd[i] > 1e-12) ? kFeatureStd[i] : 1.0;",
            "        x[static_cast<std::size_t>(i)] =",
            "            (raw.v[i] - kFeatureMean[i]) / std;",
            "    }",
            "",
            "    std::array<double, kNeuralHidden> h1{};",
            "    for (int i = 0; i < kNeuralHidden; ++i) {",
            "        double sum = kB1[i];",
            "        for (int j = 0; j < kNeuralInputs; ++j) {",
            "            sum += kW1[i][j] * x[static_cast<std::size_t>(j)];",
            "        }",
            "        h1[static_cast<std::size_t>(i)] = (sum > 0.0) ? sum : 0.0;",
            "    }",
            "",
            "    std::array<double, kNeuralHidden> h2{};",
            "    for (int i = 0; i < kNeuralHidden; ++i) {",
            "        double sum = kB2[i];",
            "        for (int j = 0; j < kNeuralHidden; ++j) {",
            "            sum += kW2[i][j] * h1[static_cast<std::size_t>(j)];",
            "        }",
            "        h2[static_cast<std::size_t>(i)] = (sum > 0.0) ? sum : 0.0;",
            "    }",
            "",
            "    std::array<double, kNeuralOutputs> out{};",
            "    for (int i = 0; i < kNeuralOutputs; ++i) {",
            "        double sum = kB3[i];",
            "        for (int j = 0; j < kNeuralHidden; ++j) {",
            "            sum += kW3[i][j] * h2[static_cast<std::size_t>(j)];",
            "        }",
            "        out[static_cast<std::size_t>(i)] = sum;",
            "    }",
            "    return out;",
            "}",
            "",
            "// Returns priority order (high -> low) and top-3 angles per piece.",
            "inline WarmStartResult predict_warm_start(",
            "    const std::vector<NeuralFeatures>& pieces) {",
            "    WarmStartResult result;",
            "    const int count = static_cast<int>(pieces.size());",
            "    if (count == 0) {",
            "        return result;",
            "    }",
            "",
            "    std::vector<double> priority(static_cast<std::size_t>(count), 0.0);",
            "    result.top3_angles.resize(static_cast<std::size_t>(count));",
            "",
            "    for (int p = 0; p < count; ++p) {",
            "        const auto out = neural_forward(pieces[static_cast<std::size_t>(p)]);",
            "        priority[static_cast<std::size_t>(p)] = out[0];",
            "        std::array<int, kAngleBins> bins{};",
            "        for (int i = 0; i < kAngleBins; ++i) {",
            "            bins[static_cast<std::size_t>(i)] = i;",
            "        }",
            "        std::stable_sort(bins.begin(), bins.end(),",
            "                         [&out](int a, int b) {",
            "                             return out[static_cast<std::size_t>(a + 1)] >",
            "                                    out[static_cast<std::size_t>(b + 1)];",
            "                         });",
            "        result.top3_angles[static_cast<std::size_t>(p)] =",
            "            {bins[0], bins[1], bins[2]};",
            "    }",
            "",
            "    result.order.resize(static_cast<std::size_t>(count));",
            "    for (int i = 0; i < count; ++i) {",
            "        result.order[static_cast<std::size_t>(i)] = i;",
            "    }",
            "    std::stable_sort(result.order.begin(), result.order.end(),",
            "                     [&priority](int a, int b) {",
            "                         return priority[static_cast<std::size_t>(a)] >",
            "                                priority[static_cast<std::size_t>(b)];",
            "                     });",
            "    return result;",
            "}",
            "",
            "}  // namespace mlp",
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def export_parity_fixture(
    path: Path,
    scaler: Scaler,
    params: dict[str, np.ndarray],
    X_raw: np.ndarray,
    count: int = 64,
    seed: int = 0,
) -> None:
    rng = np.random.default_rng(seed)
    if len(X_raw) >= count:
        indices = rng.choice(len(X_raw), size=count, replace=False)
        samples = X_raw[indices]
    else:
        samples = X_raw
        count = len(samples)
    normalized = scaler.transform(samples)
    outputs = forward_numpy(normalized, params)

    lines = [
        "// AUTO-GENERATED by train_and_export.py - neural parity fixture.",
        "#pragma once",
        "",
        "namespace neural_fixture {",
        f"inline constexpr int kCount = {count};",
        f"inline constexpr int kInputs = {INPUT_DIM};",
        f"inline constexpr int kOutputs = {OUTPUT_DIM};",
        "",
        "inline constexpr double kInputsRaw[][kInputs] = {",
    ]
    for row in samples:
        lines.append("    {" + ", ".join(_fmt(v) for v in row) + "},")
    lines.append("};")
    lines.append("")
    lines.append("inline constexpr double kExpected[][kOutputs] = {")
    for row in outputs:
        lines.append("    {" + ", ".join(_fmt(v) for v in row) + "},")
    lines.append("};")
    lines.append("")
    lines.append("}  // namespace neural_fixture")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train MLP và xuất C++ header")
    parser.add_argument("--dataset", type=Path, default=HERE / "dataset.npz")
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--epochs", type=int, default=600)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--mse-weight", type=float, default=1.0)
    parser.add_argument("--ce-weight", type=float, default=1.0)
    parser.add_argument(
        "--pair-weight",
        type=float,
        default=0.0,
        help="Trọng số BPR pairwise ranking loss (0 = tắt).",
    )
    parser.add_argument(
        "--quality-alpha",
        type=float,
        default=1.0,
        help="Số mũ quality-weight theo utilization (0 = tắt, cần row_util trong npz).",
    )
    parser.add_argument(
        "--header", type=Path, default=HERE / "neural_weights.hpp"
    )
    parser.add_argument(
        "--weights", type=Path, default=HERE / "neural_weights.npz"
    )
    parser.add_argument(
        "--report", type=Path, default=HERE / "reports" / "train_report.json"
    )
    parser.add_argument(
        "--fixture",
        type=Path,
        default=HERE / "tests" / "neural_fixture.hpp",
    )
    args = parser.parse_args(argv)

    torch.set_num_threads(4)
    data = np.load(args.dataset, allow_pickle=False)
    X = np.asarray(data["X"], dtype=np.float64)
    y_rank = np.asarray(data["y_rank"], dtype=np.float32)
    y_angle = np.asarray(data["y_angle"], dtype=np.int64)
    weight = np.asarray(data["weight"], dtype=np.float32)
    angle_conf = np.asarray(data["angle_conf"], dtype=np.float32)
    file_id = np.asarray(data["file_id"], dtype=np.int32)

    mask = weight > 0.0
    X, y_rank, y_angle, weight, file_id, angle_conf = (
        X[mask],
        y_rank[mask],
        y_angle[mask],
        weight[mask],
        file_id[mask],
        angle_conf[mask],
    )
    # --- Quality weight theo utilization cua file (Expert Iteration) ---
    quality_note = "off"
    if args.quality_alpha > 0.0 and "row_util" in data.files:
        util_rows = np.asarray(data["row_util"], dtype=np.float32)[mask]
        ref = float(np.median(util_rows))
        if ref > 1e-9:
            quality = np.clip(
                (util_rows / ref) ** args.quality_alpha, 0.2, 1.5
            ).astype(np.float32)
            weight = weight * quality
            quality_note = (
                f"alpha={args.quality_alpha} ref={ref:.4f} "
                f"range=[{quality.min():.2f},{quality.max():.2f}]"
            )
    print(f"quality weight: {quality_note}")
    # Nhãn góc đối xứng (residual lớn) đóng góp ít hơn, nhưng không bị bỏ hẳn.
    angle_weight = weight * np.clip(angle_conf, 0.2, 1.0)
    if len(X) < 20:
        print("Dataset quá nhỏ (cần >= 20 dòng có nhãn).", file=sys.stderr)
        return 1

    unique_files = np.unique(file_id)
    print(
        f"rows={len(X)} files={len(unique_files)} "
        f"angle_hist={np.bincount(y_angle, minlength=ANGLE_BINS).tolist()}"
    )

    # --- Baseline đơn giản để so sánh ---
    area = X[:, FEATURE_NAMES.index("area")]
    rank_base = np.zeros(len(X), dtype=np.float32)
    angle_base = np.zeros(len(X), dtype=np.int64)
    for fid in unique_files:
        idx = np.where(file_id == fid)[0]
        order = np.argsort(-area[idx], kind="mergesort")
        scores = np.empty(len(idx), dtype=np.float32)
        if len(idx) == 1:
            scores[:] = 1.0
        else:
            scores[order] = np.linspace(1.0, 0.0, len(idx), dtype=np.float32)
        rank_base[idx] = scores
    baseline = {
        "rank_mae": float(np.mean(np.abs(rank_base - y_rank))),
        "rank_spearman": spearman(rank_base, y_rank),
        "angle_top1": float(np.mean(angle_base == y_angle)),
        "angle_top3": float(np.mean(angle_base == y_angle)),
        "n": int(len(X)),
    }
    print(f"baseline: {json.dumps(baseline, ensure_ascii=False)}")

    # --- GroupKFold theo file ---
    from sklearn.model_selection import GroupKFold

    folds = min(args.folds, len(unique_files))
    if folds < 2:
        print("Cần ít nhất 2 file để cross-validate.", file=sys.stderr)
        return 1
    splitter = GroupKFold(n_splits=folds)
    fold_metrics = []
    best_epochs = []
    for fold, (train_idx, val_idx) in enumerate(
        splitter.split(X, y_angle, groups=file_id), start=1
    ):
        scaler = Scaler.fit(X[train_idx])
        Xtr = scaler.transform(X[train_idx])
        Xva = scaler.transform(X[val_idx])
        pair_i, pair_j = (
            build_pairs(file_id[train_idx], y_rank[train_idx], seed=args.seed + fold)
            if args.pair_weight > 0
            else (None, None)
        )
        model, best_epoch, info = train_model(
            Xtr,
            y_rank[train_idx],
            y_angle[train_idx],
            weight[train_idx],
            Xva,
            y_rank[val_idx],
            y_angle[val_idx],
            weight[val_idx],
            args.epochs,
            args.seed + fold,
            mse_weight=args.mse_weight,
            ce_weight=args.ce_weight,
            wtr_angle=angle_weight[train_idx],
            wva_angle=angle_weight[val_idx],
            file_tr=file_id[train_idx],
            pair_weight=args.pair_weight,
            pair_i=pair_i,
            pair_j=pair_j,
        )
        model.eval()
        with torch.no_grad():
            out = model(torch.from_numpy(Xva.astype(np.float32))).numpy()
        fold_result = metrics(
            out[:, 0], out[:, 1:], y_rank[val_idx], y_angle[val_idx],
            file_id[val_idx],
        )
        fold_result.update({"fold": fold, "epochs": best_epoch})
        fold_metrics.append(fold_result)
        best_epochs.append(best_epoch)
        print(f"fold {fold}/{folds}: {json.dumps(fold_result, ensure_ascii=False)}")

    mean_metrics = {
        key: float(np.mean([fold[key] for fold in fold_metrics]))
        for key in [
            "rank_mae",
            "rank_spearman",
            "angle_top1",
            "angle_top3",
            "pairwise_order_accuracy",
            "angle_macro_recall",
            "angle_top3_balanced",
        ]
        if all(key in fold for fold in fold_metrics)
    }
    print(f"CV mean: {json.dumps(mean_metrics, ensure_ascii=False)}")

    # --- Train lại trên toàn bộ dữ liệu ---
    scaler = Scaler.fit(X)
    X_all = scaler.transform(X)
    epochs = int(round(float(np.median(best_epochs)))) if best_epochs else args.epochs
    epochs = max(20, min(args.epochs, int(epochs * 1.15) + 5))
    print(f"Train final trên toàn bộ dữ liệu: epochs={epochs}")
    pair_i_all, pair_j_all = (
        build_pairs(file_id, y_rank, seed=args.seed) if args.pair_weight > 0 else (None, None)
    )
    model, _epoch, _info = train_model(
        X_all,
        y_rank,
        y_angle,
        weight,
        None,
        None,
        None,
        None,
        epochs,
        args.seed,
        mse_weight=args.mse_weight,
        ce_weight=args.ce_weight,
        wtr_angle=angle_weight,
        file_tr=file_id,
        pair_weight=args.pair_weight,
        pair_i=pair_i_all,
        pair_j=pair_j_all,
    )
    model.eval()
    with torch.no_grad():
        out = model(torch.from_numpy(X_all.astype(np.float32))).numpy()
    train_metrics = metrics(out[:, 0], out[:, 1:], y_rank, y_angle, file_id=file_id)

    params = model_to_arrays(model)
    np.savez_compressed(
        args.weights,
        mean=scaler.mean,
        std=scaler.std,
        **params,
    )
    export_header(args.header, scaler, params)
    export_parity_fixture(args.fixture, scaler, params, X, count=64, seed=args.seed)

    report = {
        "rows": int(len(X)),
        "files": int(len(unique_files)),
        "feature_names": FEATURE_NAMES,
        "baseline": baseline,
        "cv_mean": mean_metrics,
        "cv_folds": fold_metrics,
        "final_epochs": epochs,
        "train_metrics": train_metrics,
        "angle_hist": np.bincount(y_angle, minlength=ANGLE_BINS).tolist(),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Đã xuất {args.header}")
    print(f"Đã xuất {args.weights}, {args.report}, {args.fixture}")
    print(f"train (toàn bộ): {json.dumps(train_metrics, ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
