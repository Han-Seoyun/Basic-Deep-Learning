"""Pure layout decisions used by the DOCX compositor."""
from __future__ import annotations

import re
import unicodedata


def visible_width(value) -> float:
    return sum(2 if unicodedata.east_asian_width(char) in "WFA" else 1 for char in str(value))


def _kind(values) -> str:
    text = [str(x).strip() for x in values if str(x).strip()]
    if text and sum(bool(re.fullmatch(r"(?:CHEMBL|M2M_|REINVENT_|[A-Za-z]+)\d+", x)) for x in text) >= len(text) / 2:
        return "identifier"
    if text and sum(bool(re.fullmatch(r"[−+\-]?[\d,.]+%?", x)) for x in text) >= len(text) / 2:
        return "numeric"
    return "text"


def column_widths(columns, rows, total_mm=171.0):
    """Allocate table width by content while reserving readable numeric and ID columns."""
    if not columns:
        raise ValueError("Table needs columns")
    content = [columns, *rows]
    kinds = [_kind(row[j] for row in rows) for j in range(len(columns))]
    floors, weights = [], []
    for j, heading in enumerate(columns):
        widths = sorted(visible_width(row[j]) for row in content)
        representative = widths[min(len(widths) - 1, round((len(widths) - 1) * .85))]
        kind = kinds[j]
        floor = 34.0 if kind == "identifier" else (15.0 if kind == "numeric" else 17.0)
        floor = max(floor, min(30.0, visible_width(heading) * 1.05 + 4.0))
        floors.append(floor)
        weights.append(max(4.0, min(30.0, representative)))
    if sum(floors) > total_mm:
        minimum = min(12.0, total_mm / len(floors))
        flexible = [max(0.0, x - minimum) for x in floors]
        available = total_mm - minimum * len(floors)
        floors = [minimum + (available * x / sum(flexible) if sum(flexible) else available / len(floors))
                  for x in flexible]
    spare = total_mm - sum(floors)
    if spare > 0:
        total_weight = sum(weights)
        floors = [floor + spare * weight / total_weight for floor, weight in zip(floors, weights)]
    # Make the sum deterministic despite floating-point rounding.
    floors[-1] += total_mm - sum(floors)
    return floors


_HIGHER = re.compile(r"(?:↑|maximize|higher|R[²2]|AUC|AUROC|accuracy|precision|recall|coverage|validity|uniqueness|Spearman|IntDiv|diversity|pIC50)", re.I)
_LOWER = re.compile(r"(?:↓|minimize|lower|RMSE|MAE|MSE|loss|error|오차|시간|time|memory|메모리|RSS|AMES|hERG|DILI)", re.I)


def metric_direction(heading):
    if _LOWER.search(str(heading)):
        return -1
    if _HIGHER.search(str(heading)):
        return 1
    return 0


def emphasis_cells(columns, rows):
    """Return data-cell coordinates for extrema with an explicit metric direction."""
    selected = set()
    for j, heading in enumerate(columns):
        direction = metric_direction(heading)
        if not direction:
            continue
        values = []
        percent = set()
        for i, row in enumerate(rows, 1):
            raw = str(row[j]).strip()
            percent.add(raw.endswith("%"))
            number = raw.replace(",", "").replace("%", "").replace("−", "-")
            if re.fullmatch(r"-?\d+(?:\.\d+)?", number):
                values.append((i, float(number)))
        if len(values) < 2 or len(percent) != 1 or len({v for _, v in values}) < 2:
            continue
        best = (max if direction > 0 else min)(v for _, v in values)
        selected.update((i, j) for i, value in values if value == best)
    return selected


def keep_row_with_next(row_index, row_count, keep_rows=4):
    """Bind headers to first data and final data to caption without stranding large tables."""
    if row_count <= keep_rows:
        return row_index < row_count
    return row_index in (0, 1, row_count - 2, row_count - 1)
