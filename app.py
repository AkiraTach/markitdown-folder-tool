"""Folder-to-Markdown converter built on Microsoft MarkItDown.

Double-click the exe (or run it without arguments) and pick a folder:
every convertible file in it is converted to Markdown and written to a
sibling folder named "<folder>_md", preserving the directory structure.

Command line use:
    markitdown-folder <input_folder> [output_folder]

Fully offline: only MarkItDown's local converters are used, plus the
bundled Tesseract OCR engine for images and scanned (image-only) PDFs.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

# Extensions handled by MarkItDown's local (offline) converters.
SUPPORTED = {
    ".pdf", ".docx", ".pptx", ".xlsx", ".xls", ".msg",
    ".html", ".htm", ".csv", ".tsv", ".json", ".xml",
    ".txt", ".text", ".epub", ".zip",
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp",
}
# Markdown files are copied unchanged so the output mirrors the input.
COPY_AS_IS = {".md", ".markdown"}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".tif", ".tiff", ".webp"}
# OCR languages (Tesseract names); override with MARKITDOWN_OCR_LANG.
OCR_LANG = os.environ.get("MARKITDOWN_OCR_LANG", "jpn+chi_sim+eng")
OCR_DPI = 300
# A PDF page whose text layer holds fewer characters than this counts as
# image-only and goes through OCR.
MIN_PAGE_TEXT = 5

# Values pandas emits for empty cells and headerless columns in Excel files.
NOISE_CELLS = {"NaN", "nan", "NaT", "<NA>", "None"}
UNNAMED_CELL = re.compile(r"^Unnamed: \d+$")
SEPARATOR_CELL = re.compile(r"^:?-+:?$")
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")


def _table_cells(line: str) -> list[str]:
    parts = UNESCAPED_PIPE.split(line.strip())
    if parts and parts[0] == "":
        parts = parts[1:]
    if parts and parts[-1] == "":
        parts = parts[:-1]
    return [p.strip() for p in parts]


def _clean_table(lines: list[str]) -> list[str]:
    rows = []
    for line in lines:
        cells = _table_cells(line)
        if cells and all(SEPARATOR_CELL.match(c) for c in cells):
            continue
        rows.append([
            "" if c in NOISE_CELLS or UNNAMED_CELL.match(c) else c
            for c in cells
        ])
    rows = [r for r in rows if any(r)]
    if not rows:
        return []
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    keep = [i for i in range(width) if any(r[i] for r in rows)]
    if not keep:
        return []
    rows = [[r[i] for i in keep] for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |",
           "| " + " | ".join("---" for _ in keep) + " |"]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return out


def clean_excel_markdown(markdown: str) -> str:
    """Remove pandas artifacts from Excel conversion output.

    Whole-cell cleanup only: a cell is emptied when its entire value is a
    pandas placeholder (NaN, NaT, Unnamed: N, ...); real cell text is
    never touched. Rows and columns that end up completely empty are
    dropped, which collapses form-style sheets to their used area.
    """
    lines = markdown.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        if lines[i].lstrip().startswith("|"):
            block = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                block.append(lines[i])
                i += 1
            out.extend(_clean_table(block))
        else:
            out.append(lines[i])
            i += 1
    return "\n".join(out).strip("\n") + "\n"


def find_tesseract() -> tuple[str, Path | None] | None:
    """Locate Tesseract: the copy bundled with the app first, then PATH.

    Returns (exe path, tessdata dir), or None when OCR is unavailable.
    The tessdata dir is None for a system install (its default applies).
    """
    roots = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass) / "tesseract")
    roots.append(Path(__file__).resolve().parent / "tesseract")
    exe_name = "tesseract.exe" if os.name == "nt" else "tesseract"
    for root in roots:
        if (root / exe_name).is_file():
            return str(root / exe_name), root / "tessdata"
    found = shutil.which("tesseract")
    return (found, None) if found else None


def _ocr_png(png: Path, tess: tuple[str, Path | None]) -> str:
    exe, tessdata = tess
    args = [exe, str(png), "stdout", "-l", OCR_LANG]
    if tessdata is not None:
        args += ["--tessdata-dir", str(tessdata)]
    proc = subprocess.run(
        args, capture_output=True, timeout=600,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return proc.stdout.decode("utf-8", errors="replace").strip()


def ocr_image_file(src: Path, tess: tuple[str, Path | None]) -> str:
    """OCR a standalone image file (first frame for animated formats)."""
    from PIL import Image

    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "image.png"
        with Image.open(src) as im:
            im.seek(0)
            im.convert("RGB").save(png)
        return _ocr_png(png, tess)


def ocr_pdf_scanned_pages(src: Path, tess: tuple[str, Path | None]) -> str:
    """OCR the image-only pages of a PDF; '' when every page has text."""
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf

    sections = []
    with pymupdf.open(src) as doc, tempfile.TemporaryDirectory() as tmp:
        for i, page in enumerate(doc):
            if len(page.get_text().strip()) >= MIN_PAGE_TEXT:
                continue
            png = Path(tmp) / f"page{i + 1}.png"
            page.get_pixmap(dpi=OCR_DPI).save(png)
            text = _ocr_png(png, tess)
            if text:
                sections.append(f"### Page {i + 1}\n\n{text}")
    return "\n\n".join(sections)


def pick_folder(title: str) -> Path | None:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        chosen = filedialog.askdirectory(title=title)
    finally:
        root.destroy()
    return Path(chosen) if chosen else None


def target_name(src: Path, taken: set[str]) -> str:
    """Output file name for src; later collisions get a __<ext> suffix."""
    name = src.stem + ".md"
    if name.lower() in taken:
        name = f"{src.stem}__{src.suffix.lstrip('.')}.md"
    taken.add(name.lower())
    return name


def convert_folder(input_dir: Path, output_dir: Path) -> int:
    from markitdown import MarkItDown

    files = sorted(
        (p for p in input_dir.rglob("*") if p.is_file()),
        key=lambda p: str(p.relative_to(input_dir)).lower(),
    )
    # "~$..." files are Office lock files, not real documents: skip them.
    todo = [
        p for p in files
        if not p.name.startswith("~$")
        and p.suffix.lower() in SUPPORTED | COPY_AS_IS
    ]
    skipped = len(files) - len(todo)

    print(f"Input : {input_dir}")
    print(f"Output: {output_dir}")
    print(f"Files : {len(todo)} to process, {skipped} unsupported or temp (skipped)")
    print("-" * 60)

    converter = MarkItDown()
    tess = find_tesseract()
    print(f"OCR   : {'on (' + OCR_LANG + ')' if tess else 'off (Tesseract not found)'}")
    converted, copied, failed = 0, 0, []
    taken_by_dir: dict[Path, set[str]] = {}

    for i, src in enumerate(todo, 1):
        rel = src.relative_to(input_dir)
        out_dir = output_dir / rel.parent
        out_dir.mkdir(parents=True, exist_ok=True)
        taken = taken_by_dir.setdefault(out_dir, set())
        dst = out_dir / target_name(src, taken)
        label = f"[{i}/{len(todo)}] {rel}"
        try:
            suffix = src.suffix.lower()
            if suffix in COPY_AS_IS:
                shutil.copy2(src, dst)
                copied += 1
                print(f"{label}  (copied)")
            else:
                note = ""
                text = None
                if suffix in IMAGE_EXTS and tess is not None:
                    try:
                        ocr = ocr_image_file(src, tess)
                    except Exception:
                        ocr = ""
                    if len(ocr) >= 2:
                        text, note = ocr + "\n", "  (OCR)"
                if text is None:
                    result = converter.convert(str(src))
                    text = result.markdown
                    if suffix in {".xlsx", ".xls"}:
                        text = clean_excel_markdown(text)
                    elif suffix == ".pdf" and tess is not None:
                        try:
                            ocr = ocr_pdf_scanned_pages(src, tess)
                        except Exception:
                            ocr = ""
                        if ocr:
                            note = "  (OCR: scanned pages)"
                            if len(text.strip()) < 20:
                                text = ocr + "\n"
                            else:
                                text = (text.rstrip("\n")
                                        + "\n\n---\n\n## OCR (scanned pages)\n\n"
                                        + ocr + "\n")
                dst.write_text(text, encoding="utf-8")
                converted += 1
                print(f"{label}  ->  {dst.name}{note}")
        except Exception:
            failed.append(rel)
            print(f"{label}  FAILED")
            traceback.print_exc(limit=2)

    lines = [
        f"Converted: {converted}",
        f"Copied as-is (Markdown): {copied}",
        f"Skipped (unsupported/temp): {skipped}",
        f"Failed: {len(failed)}",
        *[f"  FAILED: {rel}" for rel in failed],
    ]
    (output_dir / "_conversion_log.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )

    print("-" * 60)
    print("\n".join(lines))
    print(f"Done. Output folder: {output_dir}")
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    interactive = len(argv) < 2
    if interactive:
        print("Select the folder to convert...")
        input_dir = pick_folder("Select the folder to convert to Markdown")
        if input_dir is None:
            print("Cancelled.")
            return 0
        output_dir = input_dir.parent / (input_dir.name + "_md")
    else:
        input_dir = Path(argv[1])
        output_dir = (
            Path(argv[2])
            if len(argv) > 2
            else input_dir.parent / (input_dir.name + "_md")
        )

    if not input_dir.is_dir():
        print(f"Not a folder: {input_dir}")
        return 2

    code = convert_folder(input_dir, output_dir)
    if interactive:
        input("\nPress Enter to exit...")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
