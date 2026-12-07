"""Folder-to-Markdown converter built on Microsoft MarkItDown.

Double-click the exe (or run it without arguments) and pick a folder:
every convertible file in it is converted to Markdown and written to a
sibling folder named "<folder>_md", preserving the directory structure.

Command line use:
    markitdown-folder <input_folder> [output_folder]

Fully offline: only MarkItDown's local converters are used.
"""

import re
import shutil
import sys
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
            if src.suffix.lower() in COPY_AS_IS:
                shutil.copy2(src, dst)
                copied += 1
                print(f"{label}  (copied)")
            else:
                result = converter.convert(str(src))
                text = result.markdown
                if src.suffix.lower() in {".xlsx", ".xls"}:
                    text = clean_excel_markdown(text)
                dst.write_text(text, encoding="utf-8")
                converted += 1
                print(f"{label}  ->  {dst.name}")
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
