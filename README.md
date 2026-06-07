# LinkedIn PDF to Markdown Converter

Converts LinkedIn profile PDF exports into clean, structured Markdown files with YAML frontmatter — ready for AI analysis, CRM research, and outreach preparation.

---

## What it does

- Reads LinkedIn profile PDFs using PyMuPDF with block-level text extraction
- Detects the two-column sidebar layout (Contact, Top Skills, Languages, Certifications on the left; Name, Headline, Summary, Experience, Education on the right)
- Parses and structures all standard LinkedIn profile sections
- Outputs one `.md` file per PDF with YAML frontmatter
- Logs successes, partial conversions, skipped files, and failures separately
- Processes 100+ files reliably — one bad PDF never stops the batch

---

## Requirements

- Python 3.10 or later
- PyMuPDF (`fitz`) — already installed on most systems with `pip install PyMuPDF`
- PyYAML
- tqdm

### Install dependencies

```
pip install -r requirements.txt
```

Or individually:

```
pip install PyMuPDF PyYAML tqdm
```

---

## Basic usage (Windows)

```
python linkedin_pdf_to_md.py --input "C:\Users\you\LinkedIn PDFs" --output "C:\Users\you\output"
```

---

## Example commands

### Convert a single file

```
python linkedin_pdf_to_md.py --input "profiles\Craig Dickson.pdf" --output "output"
```

### Convert all PDFs in a folder

```
python linkedin_pdf_to_md.py --input "profiles" --output "output"
```

### Convert with raw text backup (recommended for first run)

```
python linkedin_pdf_to_md.py --input "profiles" --output "output" --raw-backup
```

### Overwrite existing output files

```
python linkedin_pdf_to_md.py --input "profiles" --output "output" --overwrite
```

### Verbose mode (per-file detail in console)

```
python linkedin_pdf_to_md.py --input "profiles" --output "output" --verbose
```

### Search subfolders recursively

```
python linkedin_pdf_to_md.py --input "profiles" --output "output" --recursive
```

### Full options

```
python linkedin_pdf_to_md.py --input "profiles" --output "output" --overwrite --raw-backup --verbose
```

---

## All command-line flags

| Flag | Description |
|---|---|
| `--input PATH` | Path to a single PDF or a folder of PDFs (required) |
| `--output PATH` | Output folder — created if it does not exist (required) |
| `--overwrite` | Re-convert files that already have a Markdown output |
| `--recursive` | Search input folder and all subfolders for PDF files |
| `--verbose` | Print per-file status and section detail to the console |
| `--add-page-breaks` | Insert `--- Page N ---` markers in raw text backup files |
| `--raw-backup` | Save raw extracted text to `output/raw-text/*.txt` |
| `--profile-mode` | Parser mode — currently only `linkedin` (default) |

---

## Output folder structure

```
output/
  markdown/
    Craig Dickson.md
    Jane Smith.md
  raw-text/              ← only present when --raw-backup is used
    Craig Dickson.txt
    Jane Smith.txt
  logs/
    conversion-log.txt   ← all events
    error-log.txt        ← failed files only
    skipped-log.txt      ← skipped files only
    partial-log.txt      ← partial conversions only
```

---

## Markdown output format

Each `.md` file looks like this:

```markdown
---
title: Craig Dickson
source_file: Craig Dickson.pdf
converted_at: '2026-01-15 09:30'
page_count: 3
document_type: linkedin_profile
linkedin_url: https://www.linkedin.com/in/craig-dickson
headline: Fractional CFO | KAIZENCORP Finance Advisory
location: London Area, United Kingdom
conversion_status: success
---

# Craig Dickson

**Headline:** Fractional CFO | KAIZENCORP Finance Advisory  
**Location:** London Area, United Kingdom  
**LinkedIn:** [https://www.linkedin.com/in/craig-dickson](...)  

## Contact

- LinkedIn: https://www.linkedin.com/in/craig-dickson

## Top Skills

- Risk Management
- IFRS consolidations

## Summary

...

## Experience

### KaizenCorp Finance Advisory

**Fractional CFO**  
_February 2024 - Present_  

Description...

## Education

### University of KwaZulu-Natal

**B.Com Honours Accounting**  
_2001 - 2004_  
```

Conversion status values:
- `success` — name detected and 3 or more sections parsed
- `partial` — fewer than 3 sections detected, or name missing
- `failed` — no text could be extracted or a file error occurred

---

## Recommended test process

Before converting all 103 files, test on a small sample:

1. Copy 3–5 PDFs into a test folder, e.g. `test-profiles\`
2. Run with verbose and raw-backup flags:
   ```
   python linkedin_pdf_to_md.py --input "test-profiles" --output "test-output" --verbose --raw-backup
   ```
3. Open `test-output\markdown\*.md` and check:
   - Does the YAML frontmatter look correct?
   - Are the section headings present?
   - Is the experience section structured (company, role, dates)?
   - Is the summary readable?
4. Open `test-output\raw-text\*.txt` to see what was extracted from the PDF — this helps diagnose any parsing gaps
5. Check `test-output\logs\conversion-log.txt` for the status of each file
6. If results look good, run on the full folder

---

## Known limitations

- **Two-column detection**: Uses a 35% page-width threshold to split sidebar from main content. Unusual LinkedIn PDF layouts may misclassify some blocks. Use `--raw-backup` to inspect raw extraction when results look odd.
- **No OCR**: PDFs that are scanned images (not text-layer PDFs) will produce zero text and be marked as `failed`. Run `ocrmypdf input.pdf output.pdf` first to add a text layer.
- **Non-English section headers**: Section detection relies on English section names (Contact, Summary, Experience, etc.). Non-English LinkedIn profiles will likely be marked as `partial`.
- **Experience parsing**: The parser anchors on date lines to find role/company boundaries. Entries with unusual date formats may not parse into separate roles.
- **Duplicate content**: Some LinkedIn PDFs repeat content across pages due to their export format. The deduplication logic removes repeated section headers but cannot remove all duplicate body text.

---

## Project structure

```
linkedin-pdf-to-md/
  linkedin_pdf_to_md.py   Main CLI entry point
  linkedin_parser.py      PDF extraction and section parsing
  text_cleaner.py         Text cleaning utilities
  markdown_writer.py      Markdown and YAML output
  logger_setup.py         Log routing to four separate log files
  requirements.txt
  README.md
  sample_input/           Place sample PDFs here for testing
  sample_output/          Sample output files
```
