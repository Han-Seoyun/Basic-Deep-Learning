#!/usr/bin/env python3
"""Render and measure a generated DOCX without changing the document."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

from PIL import Image, ImageChops
import os
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[2]
MAX_PAGES = 20
MAX_BOTTOM_WHITESPACE_RATIO = 0.35
SEVERE_BOTTOM_WHITESPACE_RATIO = 0.60
WD_ACTIVE_END_PAGE_NUMBER = 3
WD_PRINT_VIEW = 3


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def page_number(word_range) -> int:
    return int(word_range.Information(WD_ACTIVE_END_PAGE_NUMBER))


def paragraph_text(paragraph) -> str:
    return paragraph.Range.Text.rstrip("\r\a").strip()


def caption_kind(text: str) -> str | None:
    if re.match(r"^(그림|Figure)\s*\d+", text, flags=re.IGNORECASE):
        return "figure"
    if re.match(r"^(표|Table)\s*\d+", text, flags=re.IGNORECASE):
        return "table"
    return None


def caption_order_failures(captions):
    counts = {"figure": 0, "table": 0}
    failures = []
    for item in captions:
        kind = item["kind"]
        counts[kind] += 1
        number = re.search(r"\d+", item["text"])
        if not number or int(number[0]) != counts[kind]:
            failures.append(f"{kind} {counts[kind]} 캡션 번호 불일치")
    return failures


def style_name(paragraph) -> str:
    try:
        return str(paragraph.Range.Style.NameLocal)
    except AttributeError:
        return ""


def is_heading(paragraph) -> bool:
    name = style_name(paragraph).lower()
    return name.startswith(("heading", "제목"))


def page_spacing_findings(
    page_rows: list[dict], reference_start_page: int | None
) -> tuple[list[str], list[str]]:
    """Classify pagination problems without changing report content or layout."""
    failures: list[str] = []
    warnings: list[str] = []
    last_page = len(page_rows)
    for row in page_rows:
        number = row["number"]
        whitespace = row["bottom_whitespace_ratio"]
        if whitespace > SEVERE_BOTTOM_WHITESPACE_RATIO and number < last_page:
            failures.append(
                f"{number}쪽 하단 공백이 {whitespace:.1%}임. 그림 크기, 문단 간격 또는 "
                "주요 절의 페이지 나누기를 조정해 빈 페이지에 가까운 구성을 해소해야 함")
        elif whitespace > MAX_BOTTOM_WHITESPACE_RATIO:
            warnings.append(
                f"{number}쪽 하단 공백이 {whitespace:.1%}임. 본문 11pt와 여백은 유지하고 "
                "관련 표·그림 크기, 문단 간격 또는 페이지 나누기를 재조정할 것")

    if reference_start_page and reference_start_page > 1:
        prior = page_rows[reference_start_page - 2]
        if prior["bottom_whitespace_ratio"] > 0.20:
            warnings.append(
                f"참고문헌이 {reference_start_page}쪽에서 시작하지만 {reference_start_page - 1}쪽 "
                f"하단 공백이 {prior['bottom_whitespace_ratio']:.1%}임. 참고문헌을 앞쪽 남은 공간에 "
                "이어 배치할 수 있는지 확인할 것")
    return failures, warnings


def bottom_whitespace_ratio(path: Path) -> float:
    image = Image.open(path).convert("RGB")
    # Measure within the text area, excluding footer page numbers and fixed margins.
    margin = round(image.height * 18.7 / 297)
    image = image.crop((0, margin, image.width, image.height - margin))
    background = Image.new("RGB", image.size, "white")
    difference = ImageChops.difference(image, background).convert("L")
    # Ignore antialiasing and compression noise while retaining text and rules.
    mask = difference.point(lambda value: 255 if value > 18 else 0)
    box = mask.getbbox()
    if box is None:
        return 1.0
    return round((image.height - box[3]) / image.height, 4)


def inspect_layout(
    document, page_count: int
) -> tuple[list[dict], list[str], int | None]:
    paragraphs = list(document.Paragraphs)
    captions: list[dict] = []
    reference_start_page = None
    for paragraph_index, paragraph in enumerate(paragraphs):
        text = paragraph_text(paragraph)
        if reference_start_page is None and text.strip() in {"참고문헌", "References"}:
            reference_start_page = page_number(paragraph.Range)
        kind = caption_kind(text)
        if kind and paragraph.Range.Style.NameLocal == document.Styles(-35).NameLocal:
            captions.append({
                "kind": kind,
                "text": text,
                "page": page_number(paragraph.Range),
                "start": int(paragraph.Range.Start),
                "centered": paragraph.Alignment == 1,
                "paragraph_index": paragraph_index,
            })

    failures: list[str] = []
    failures.extend(caption_order_failures(captions))
    for c in captions:
        if not c["centered"]:
            failures.append(f"캡션 가운데 정렬 필요 {c['text'][:12]}")
    if sum(c["kind"] == "figure" for c in captions) != document.InlineShapes.Count:
        failures.append("그림과 그림 캡션 개수 불일치")
    if sum(c["kind"] == "table" for c in captions) != document.Tables.Count:
        failures.append("표와 표 캡션 개수 불일치")
    figures: list[dict] = []
    for number, shape in enumerate(document.InlineShapes, start=1):
        shape_page = page_number(shape.Range)
        following = next((item for item in captions
                          if item["kind"] == "figure" and item["start"] >= int(shape.Range.End)), None)
        caption_page = following["page"] if following else None
        interpretation = None
        if following:
            for paragraph in paragraphs[following["paragraph_index"] + 1:]:
                text = paragraph_text(paragraph)
                if not text:
                    continue
                if caption_kind(text) or is_heading(paragraph):
                    break
                interpretation = {
                    "text": text,
                    "page": page_number(paragraph.Range),
                }
                break
        figures.append({"number": number, "page": shape_page,
                        "caption_page": caption_page,
                        "caption": following["text"] if following else None,
                        "interpretation_page": interpretation["page"] if interpretation else None,
                        "interpretation": interpretation["text"] if interpretation else None})
        if following and following["start"] != int(shape.Range.End)+1:
            failures.append(f"그림 {number} 바로 아래에 캡션 필요")
        if following is None:
            failures.append(f"그림 {number}의 캡션을 찾지 못함")
        elif caption_page != shape_page:
            failures.append(f"그림 {number}과 캡션이 다른 페이지에 있음")
        if following and interpretation is None:
            failures.append(f"그림 {number}의 캡션 뒤 결과 해석을 찾지 못함")
        elif interpretation and interpretation["page"] != shape_page:
            failures.append(f"그림 {number}, 캡션과 결과 해석이 같은 페이지에 있지 않음")

    tables: list[dict] = []
    for number, table in enumerate(document.Tables, start=1):
        table_page = page_number(table.Cell(1, 1).Range)
        table_captions = [c for c in captions if c["kind"]=="table"]
        caption = table_captions[number-1] if number <= len(table_captions) else None
        if caption and caption["start"] != int(table.Range.End):
            failures.append(f"표 {number} 바로 아래에 캡션 필요")
        caption_page = caption["page"] if caption else None
        row_pages = [page_number(table.Cell(i, 1).Range) for i in range(2, table.Rows.Count+1)]
        if len(row_pages)>1 and row_pages[-1]!=row_pages[-2]:
            failures.append(f"표 {number} 마지막 한 행만 다음 쪽에 분리됨")
        if row_pages and row_pages[0]!=table_page:
            failures.append(f"표 {number} 머리글과 첫 자료 행 분리")
        tables.append({"number": number, "page": table_page, "data_row_pages": row_pages,
                       "caption_page": caption_page,
                       "caption": caption["text"] if caption else None})
        if caption is None:
            failures.append(f"표 {number}의 하단 캡션을 찾지 못함")
        elif caption_page != (row_pages[-1] if row_pages else table_page):
            failures.append(f"표 {number}과 캡션이 다른 페이지에 있음")

    if not 0 < page_count <= MAX_PAGES:
        failures.append(f"페이지 수가 허용 범위를 벗어남: {page_count}")
    return [*figures, *tables], failures, reference_start_page


def _office_programs():
    """Use existing installations. No network download or global Office profile."""
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office:
        choices = [Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")]
        for key in ("ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(key):
                choices.append(Path(os.environ[key]) / "LibreOffice/program/soffice.exe")
        office = next((str(p) for p in choices if p.is_file()), None)
    poppler = shutil.which("pdftoppm")
    if not office or not poppler:
        raise RuntimeError("Install LibreOffice (soffice) and Poppler (pdftoppm on PATH), "
                           "or use Windows with Word and pywin32.")
    return office, poppler


def _children(node):
    children = node.get("/K", [])
    for child in children if isinstance(children, list) else [children]:
        if not isinstance(child, int):
            yield child.get_object()


def _nodes(node):
    yield node
    for child in _children(node):
        yield from _nodes(child)


def _tagged_placements(target, pdf):
    """Map DOCX block order to tagged Writer PDF. Reject ambiguous mappings."""
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    page_id = {page.indirect_reference.idnum: i for i, page in enumerate(pdf.pages, 1)}
    doc = Document(target)
    blocks = list(doc.iter_inner_content())
    root, = _children(pdf.trailer["/Root"]["/StructTreeRoot"])
    tags = list(_children(root))
    if root.get("/S") != "/Document" or len(tags) != len(blocks):
        raise ValueError("Tagged PDF does not map one-to-one to Word document blocks")
    failures, placements, captions = [], [], []
    counts = {"figure": 0, "table": 0}
    refs = None

    def page(node):
        return page_id[node["/Pg"].indirect_reference.idnum]

    def single_page(node, label):
        first = page(node)
        if any(page(part) != first for part in _nodes(node) if "/Pg" in part):
            failures.append(label + " 여러 쪽에 분리됨")
        return first

    for i, (block, tag) in enumerate(zip(blocks, tags)):
        if isinstance(block, Paragraph):
            if block.text.strip() in {"참고문헌", "References"}:
                refs = page(tag)
            if block.style.style_id == "Caption":
                if tag.get("/S") != "/Caption" or caption_kind(block.text) is None:
                    raise ValueError("Unmapped PDF caption")
                captions.append(dict(kind=caption_kind(block.text), text=block.text))
                if block.alignment != 1:
                    failures.append("캡션 가운데 정렬 필요 " + block.text[:12])
                continue
            if not block._p.xpath(".//w:drawing"):
                continue
            kind = "figure"
            figure, = (part for part in _nodes(tag) if part.get("/S") == "/Figure")
            start = end = single_page(figure, "그림")
        else:
            if not isinstance(block, Table) or tag.get("/S") != "/Table":
                raise ValueError("Unmapped PDF table")
            kind = "table"
            rows = [item for item in _children(tag) if item.get("/S") == "/TR"]
            if len(rows) != len(block.rows) or len(rows) < 2:
                raise ValueError("Incomplete PDF row placement data")
            row_pages = [single_page(row, f"표 {counts[kind]+1} 행 {n}")
                         for n, row in enumerate(rows, 1)]
            start, end = row_pages[0], row_pages[-1]
        counts[kind] += 1
        number = counts[kind]
        label = ("그림 " if kind == "figure" else "표 ") + str(number)
        caption = blocks[i + 1]
        if (not isinstance(caption, Paragraph) or caption.style.style_id != "Caption"
                or caption_kind(caption.text) != kind):
            raise ValueError(label + " 바로 아래에 캡션 필요")
        cap_page = single_page(tags[i + 1], label + " 캡션")
        entry = dict(number=number, page=start, caption_page=cap_page, caption=caption.text)
        if cap_page != end:
            failures.append(label + "과 캡션이 다른 페이지에 있음")
        if kind == "figure":
            interp = blocks[i + 2]
            if (not isinstance(interp, Paragraph) or interp.style.style_id != "Normal"
                    or not interp.text.strip()):
                raise ValueError(label + " 캡션 뒤 결과 해석을 찾지 못함")
            interp_page = single_page(tags[i + 2], label + " 결과 해석")
            entry.update(interpretation_page=interp_page, interpretation=interp.text)
            if interp_page != start:
                failures.append(label + "의 결과 해석이 다른 페이지에 있음")
        else:
            entry["data_row_pages"] = row_pages[1:]
            if start != row_pages[1]:
                failures.append(label + " 머리글과 첫 자료 행 분리")
            if len(row_pages) > 2 and end != row_pages[-2]:
                failures.append(label + " 마지막 한 행만 다음 쪽에 분리됨")
        placements.append(entry)

    if (len(placements) != len(captions) or counts["figure"] != len(doc.inline_shapes)
            or counts["table"] != len(doc.tables)):
        raise ValueError("Inconsistent caption or object count")
    failures.extend(caption_order_failures(captions))
    if not 0 < len(pdf.pages) <= MAX_PAGES:
        failures.append(f"페이지 수가 허용 범위를 벗어남: {len(pdf.pages)}")
    return placements, failures, refs


def _portable_render(target, preview_dir):
    from pypdf import PdfReader
    office, poppler = _office_programs()
    with tempfile.TemporaryDirectory(prefix="screening-layout-") as tmp:
        folder = Path(tmp)
        profile = (folder / "profile").as_uri()
        export = 'pdf:writer_pdf_Export:{"UseTaggedPDF":{"type":"boolean","value":"true"}}'
        subprocess.run([office, "-env:UserInstallation=" + profile, "--headless", "--convert-to",
                        export, "--outdir", tmp, str(target)], check=True, timeout=45,
                       capture_output=True)
        path = folder / (target.stem + ".pdf")
        with path.open("rb") as stream:
            pdf = PdfReader(stream)
            count = len(pdf.pages)
            placements, failures, refs = _tagged_placements(target, pdf)
        subprocess.run([poppler, "-r", "150", "-png", str(path), str(folder / "page")],
                       check=True, capture_output=True, timeout=45)
        images = sorted(folder.glob("page-*.png"), key=lambda p: int(p.stem.split("-")[-1]))
        if [int(p.stem.split("-")[-1]) for p in images] != list(range(1, count + 1)):
            raise ValueError("Missing rendered page")
        for number, image in enumerate(images, 1):
            shutil.copyfile(image, preview_dir / f"page_{number:03d}.png")
        return count, placements, failures, refs


def _word_render(target, preview_dir):
    if os.name != "nt":
        raise RuntimeError("Microsoft Word COM requires Windows")
    import win32com.client
    word = win32com.client.DispatchEx("Word.Application")
    document = None
    try:
        word.Visible = False
        word.DisplayAlerts = 0
        document = word.Documents.Open(
            str(target.resolve()), ReadOnly=True, AddToRecentFiles=False, Visible=False)
        window = document.Windows(1)
        window.View.Type = WD_PRINT_VIEW
        document.Repaginate()
        page_count = int(document.ComputeStatistics(2))
        placements, failures, reference_start_page = inspect_layout(document, page_count)
        pages = window.Panes(1).Pages
        if pages.Count != page_count:
            raise ValueError("Incomplete Word preview")
        for number in range(1, pages.Count + 1):
            emf = preview_dir / f"page_{number:03d}.emf"
            png = preview_dir / f"page_{number:03d}.png"
            emf.write_bytes(bytes(pages(number).EnhMetaFileBits))
            with Image.open(emf) as image:
                image.load(dpi=150)
                image.save(png)
            emf.unlink()
        return page_count, placements, failures, reference_start_page
    finally:
        try:
            if document is not None:
                document.Close(0)
        finally:
            word.Quit()


def render(run: Path) -> dict:
    if not run.is_relative_to(ROOT / "report/runs") or not run.is_dir():
        raise ValueError("--run must name an existing directory below report/runs")
    layout = json.loads((run / "layout_validation.json").read_bytes())
    target = (ROOT / layout.get('docx_path', 'report/DHODH_Virtual_Screening.docx')).resolve()
    if target.parent != ROOT / 'report' or target.suffix.lower() != '.docx' or not target.is_file():
        raise ValueError('Invalid report path')
    if layout['docx_sha256'] != sha256(target):
        raise ValueError("DOCX does not match the selected rendering")
    preview_dir = run / 'layout_preview'
    preview_dir.mkdir(parents=True, exist_ok=True)
    renderer = "word"
    try:
        measured = _word_render(target, preview_dir)
    except Exception as word_error:
        # A measured layout failure is returned normally and never bypassed.
        renderer = "libreoffice"
        try:
            measured = _portable_render(target, preview_dir)
        except Exception as fallback_error:
            reason = (f"Word measurement unavailable ({type(word_error).__name__}). "
                      f"LibreOffice measurement unavailable ({type(fallback_error).__name__}): "
                      f"{fallback_error}. Check Korean fonts, Word/pywin32 or LibreOffice/Poppler.")
            (run / "layout_blocked.json").write_text(json.dumps(
                dict(reason=reason, docx_sha256=layout["docx_sha256"], visual_review_completed=False),
                ensure_ascii=False, indent=2), encoding="utf8")
            raise ValueError(reason) from fallback_error
    page_count, placements, failures, reference_start_page = measured
    if layout["docx_sha256"] != sha256(target):
        raise ValueError("DOCX changed during rendering")
    page_rows = []
    for number in range(1, page_count + 1):
        png = preview_dir / f"page_{number:03d}.png"
        page_rows.append({"number": number, "preview": png.relative_to(run).as_posix(),
                          "sha256": sha256(png),
                          "bottom_whitespace_ratio": bottom_whitespace_ratio(png)})
    spacing_failures, warnings = page_spacing_findings(page_rows, reference_start_page)
    failures.extend(spacing_failures)

    result = {
        "schema_version": 1, "renderer": renderer, "review_method": "automated_page_measurement",
        "docx_path": target.relative_to(ROOT).as_posix(),
        "docx_sha256": sha256(target),
        "page_count": page_count,
        "page_limit": MAX_PAGES,
        "reference_start_page": reference_start_page,
        "pages": page_rows,
        "placements": placements,
        "failures": failures,
        "warnings": warnings,
        "visual_review_required": False, "solar_measurement_review_required": True,
        "visual_review_completed": False,
    }
    output = run / "page_review.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render the current DOCX and write run-specific layout review evidence.")
    parser.add_argument("--run", type=Path, required=True,
                        help="Report run directory, for example report/runs/20261215T081622962039Z")
    args = parser.parse_args()
    run = (ROOT / args.run).resolve() if not args.run.is_absolute() else args.run.resolve()
    try:
        result = render(run)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"BLOCKED: {exc}") from exc
    print(json.dumps({"page_count": result["page_count"],
                      "failures": len(result["failures"]),
                      "review": str((run / 'page_review.json').relative_to(ROOT))},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
