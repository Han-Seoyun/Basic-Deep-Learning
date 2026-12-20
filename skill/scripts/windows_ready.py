"""Windows runtime checks. Never contacts Upstage or reads an existing report."""
import argparse
from importlib import import_module, metadata
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def expected_versions():
    versions = {}
    for name in ("requirements.txt", "requirements-windows.lock.txt"):
        for line in (HERE / name).read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith(("#", "-r ")):
                continue
            package, version = line.split(";")[0].split("==")
            versions[package] = version
    return versions


def package_errors():
    errors = []
    for name, wanted in expected_versions().items():
        try:
            found = metadata.version(name)
        except metadata.PackageNotFoundError:
            found = "missing"
        if found != wanted:
            errors.append(f"{name} expected {wanted}, found {found}")
    return errors


def smoke_render(parent):
    """Exercise real DOCX -> Korean text -> PNG in an outside-project temp folder."""
    from docx import Document
    from docx.oxml.ns import qn
    from PIL import Image
    from common.plot_style import select_report_font
    from review_layout import _portable_render, _word_render

    reasons = []
    for name, render in (("word", _word_render), ("libreoffice+poppler", _portable_render)):
        with TemporaryDirectory(dir=parent, prefix="dl-check-") as tmp:
            dest = Path(tmp)
            path = dest / "probe.docx"
            doc = Document()
            run = doc.add_paragraph().add_run("한글 문서 환경 확인 123")
            run.font.name = select_report_font()
            run._element.rPr.rFonts.set(qn("w:eastAsia"), run.font.name)
            doc.save(path)
            try:
                pages, _, failures, _ = render(path, dest)
                with Image.open(dest / "page_001.png") as image:
                    image.verify()
                if pages != 1 or failures:
                    raise RuntimeError("Expected a single test page")
                return name, reasons
            except Exception as exc:
                reasons.append(f"{name}: {type(exc).__name__}")
    raise RuntimeError("Install or repair LibreOffice and Poppler, or desktop Word. " + ", ".join(reasons))


def check():
    if (sys.version_info[:2] != (3, 12) or sys.platform != "win32"
            or platform.python_implementation() != "CPython" or struct.calcsize("P") != 8):
        raise RuntimeError("Use CPython 3.12 x64 on Windows")
    errors = package_errors()
    if errors:
        raise RuntimeError("Run Prepare. " + ", ".join(errors))
    if Path(sys.prefix).resolve().is_relative_to(ROOT):
        raise RuntimeError("Place the virtual environment outside the repository")
    for module in ("docx", "pypdf", "PIL.Image", "numpy", "pandas", "matplotlib",
                   "rdkit.Chem", "rdkit.Chem.Draw", "win32com.client"):
        import_module(module)
    from common.plot_style import select_report_font
    from skill_integrity import check_skill
    from workspace_space import choose_temp_parent, source_size
    from recover_derived import RECOVERABLE

    check_skill(ROOT, recoverable=RECOVERABLE)
    size = source_size(ROOT)
    parent = choose_temp_parent(ROOT, size)
    font = select_report_font()
    for folder in (ROOT / "experiment" / "report_audit", ROOT / "report"):
        existing = folder if folder.exists() else folder.parent
        if not existing.is_dir() or not os.access(existing, os.W_OK):
            raise PermissionError(f"Output directory unavailable: {existing}")
    renderer, notes = smoke_render(parent)
    profile = json.loads((ROOT / "skill/assets/solar-profile.json").read_bytes())
    print(json.dumps(dict(status="ready_offline", python=platform.python_version(),
                          packages=len(expected_versions()), font=font, renderer=renderer,
                          fallback_notes=notes, model=profile["model"], effort=profile["reasoning_effort"],
                          source_mib=size >> 20, temp_free_mib=shutil.disk_usage(parent).free >> 20,
                          solar_called=False), ensure_ascii=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packages-only", action="store_true")
    args = parser.parse_args()
    if args.packages_only:
        sys.exit(int(bool(package_errors())))
    check()
