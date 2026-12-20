"""Pure layout decisions used by the DOCX compositor."""
from __future__ import annotations

import re
import unicodedata


def report_header(section, fmt, *, status: str = "") -> None:
    """Keep the running title and student ID on one line above a full-width rule."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    section.header_distance = Mm(10)
    header = section.header.paragraphs[0].clear()
    header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    header.paragraph_format.space_before = Pt(0)
    header.paragraph_format.space_after = Pt(0)
    header.paragraph_format.line_spacing = Pt(15)
    title = header.add_run(fmt["header_left"])
    title.font.size = Pt(10)
    title.font.bold = True
    title.font.color.rgb = RGBColor.from_string(fmt["header_title_rgb"])
    if status:
        note = header.add_run("   " + status)
        note.font.size = Pt(9)
        note.bold = True
    tab = OxmlElement("w:ptab")
    tab.set(qn("w:alignment"), "right")
    tab.set(qn("w:relativeTo"), "margin")
    tab.set(qn("w:leader"), "none")
    header.add_run()._r.append(tab)
    header.add_run(fmt["header_right"]).font.size = Pt(11)

    props = header._p.get_or_add_pPr()
    old = props.find(qn("w:pBdr"))
    if old is not None:
        props.remove(old)
    border = OxmlElement("w:pBdr")
    rule = OxmlElement("w:bottom")
    rule.set(qn("w:val"), "single")
    rule.set(qn("w:sz"), "4")  # 0.5 pt in eighths of a point
    rule.set(qn("w:space"), "3")
    rule.set(qn("w:color"), fmt["header_rule_rgb"])
    border.append(rule)
    props.insert_element_before(border, "w:spacing", "w:ind", "w:jc")


def report_footer(section) -> None:
    """Keep only the automatic page number at the right margin."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    footer = section.footer.paragraphs[0].clear()
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)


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
        if re.search(r"(?:^|[_\s])ID(?:$|[_\s])|identifier", str(heading), re.I):
            kind = "identifier"
        floor = 34.0 if kind == "identifier" else (18.0 if kind == "numeric" else 17.0)
        # At 11 pt, Latin metric names need about 1.5 mm per visible
        # character. Reserve that width before distributing spare space so a
        # label such as CNNaffinity does not strand its final letter.
        floor = max(floor, min(34.0, visible_width(heading) * 1.55 + 4.0))
        if heading == "모델·버전":
            floor = max(floor, 35.0)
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


_COUNT_HEADING = re.compile(
    r"(?:^n$|건수|개수|분자\s*수|화합물\s*수|유사체\s*수|scaffold\s*수|"
    r"입력|유지|제외|통과|성공|실패|retained|excluded|count)", re.I)


def display_value(heading, value):
    """Format count cells for reading while leaving the source object intact."""
    raw = str(value)
    normalized = raw.strip().replace(",", "")
    if _COUNT_HEADING.search(str(heading)) and re.fullmatch(r"[+-]?\d+", normalized):
        return f"{int(normalized):,}"
    return raw


def no_wrap(value) -> bool:
    """Keep compact identifiers, numeric values and short headers on one line."""
    text = str(value).strip()
    return bool(text) and visible_width(text) <= 22 and (
        _kind([text]) in {"identifier", "numeric"} or " " not in text
        or bool(re.search(r"(?:pIC50|CNN|Tanimoto|RMSE|AUROC)", text, re.I)))


def exhibit_lead_in(text) -> bool:
    """Recognize an explicit table/figure lead-in that should travel with it."""
    value = str(text).strip()
    return len(value) <= 240 and bool(re.search(
        r"(?:그림|표)\s*\d+[^.。]*(?:보여|제시|비교|정리|나타)|"
        r"(?:아래|다음)\s*(?:그림|표)", value, re.I))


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


def keep_row_with_next(row_index, row_count, keep_rows=4, *, column_count=None, allow_split=False):
    """Bind headers to first data and final data to caption without stranding large tables."""
    compact_limit = 12 if column_count is not None and column_count <= 4 else keep_rows
    if not allow_split and row_count <= max(keep_rows, compact_limit):
        return row_index < row_count
    return row_index in (0, 1, row_count - 2, row_count - 1)
