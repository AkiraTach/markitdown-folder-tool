# Folder-to-Markdown Tool (Offline Edition)

A single-file Windows exe built on Microsoft [MarkItDown](https://github.com/microsoft/markitdown) 0.1.9.
**Runs fully offline**: no internet connection, no Python installation, no runtime setup required.

## Usage

1. Double-click `markitdown-folder.exe`
2. Pick the folder to convert in the dialog
3. Results are written to a sibling folder named `<folder>_md`, **preserving the original directory structure**
4. When conversion finishes, the window stays open showing the converted / skipped / failed counts; press Enter to close

You can also **drag a folder onto the exe icon**, or run it from the command line:

```
markitdown-folder.exe <input_folder> [output_folder]
```

A `_conversion_log.txt` in the output root records the result for every file.

## Supported formats

| Category | Extensions |
| --- | --- |
| Documents | pdf, docx, pptx, xlsx, xls, msg (Outlook mail), epub |
| Web / data | html, htm, csv, tsv, json, xml, txt |
| Images | jpg, png, gif, bmp, tif, webp (OCR text; EXIF metadata when no text is found) |
| Other | zip (contents merged into a single md), md (copied as-is) |

## Excel cleanup

Excel output goes through a cleanup pass, because MarkItDown reads sheets
with pandas and pandas fills empty areas with placeholders:

- Cells whose entire value is a pandas placeholder (`NaN`, `NaT`, `<NA>`,
  `None`, `Unnamed: N`) are emptied. This is whole-cell matching only: real
  text such as "finance" or "banana" is never altered
- Rows and columns that end up completely empty are dropped, so form-style
  sheets (e.g. Japanese design documents) collapse to their used area
- Office lock files (`~$...`), created while a workbook is open in Excel,
  are skipped. Close Excel before converting a folder

## OCR (scanned PDFs and images)

Tesseract OCR is bundled into the exe, so recognition also works fully
offline. Languages: Japanese, Simplified Chinese, and English
(`jpn+chi_sim+eng`; override with the `MARKITDOWN_OCR_LANG` environment
variable, e.g. `eng`).

- Image files are converted from their OCR text; the previous EXIF-only
  output is kept when no text is recognized
- PDFs keep their normal text-layer conversion. Pages with no text layer
  (scanned pages) are rendered at 300 DPI and OCR'd: for an all-scanned
  PDF the OCR text becomes the document; for a mixed PDF it is appended
  under an `## OCR (scanned pages)` heading
- Expect errors on handwriting, blurry or low-resolution scans, and
  complex layouts; tables inside scans come out as plain text lines

## Not supported / notes

- **Legacy .doc / .ppt are not supported** (only .docx / .pptx; .xls works)
- Audio transcription (mp3/wav), YouTube, and Azure document services all require a network connection and are not included
- Same-stem files in one folder (`report.docx` and `report.xlsx`) never overwrite each other: the first becomes `report.md`, the next `report__xlsx.md`
- Unsupported formats are skipped and counted in the log

## Build

The Windows exe is built by GitHub Actions (windows-latest + PyInstaller), see `.github/workflows/build.yml`.
Local logic test: `python app.py <input_folder> [output_folder]` (run `pip install -r requirements.txt` first).
