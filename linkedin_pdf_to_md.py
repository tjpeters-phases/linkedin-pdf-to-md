"""
LinkedIn PDF to Markdown converter — CLI entry point.

Usage:
    python linkedin_pdf_to_md.py --input "PATH" --output "PATH" [OPTIONS]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

try:
    from tqdm import tqdm
except ImportError:
    def tqdm(iterable, **kwargs):  # type: ignore[misc]
        return iterable

import fitz  # PyMuPDF

from linkedin_parser import (
    extract_pdf_blocks,
    find_pdf_files,
    parse_linkedin_sections,
)
from logger_setup import log_result, setup_logger
from markdown_writer import build_markdown, write_markdown, write_raw_backup


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert LinkedIn profile PDF exports to structured Markdown.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python linkedin_pdf_to_md.py --input "profiles" --output "output"
  python linkedin_pdf_to_md.py --input "profiles" --output "output" --overwrite --raw-backup
  python linkedin_pdf_to_md.py --input "profiles" --output "output" --recursive --verbose
        """,
    )
    parser.add_argument("--input", required=True, metavar="PATH",
                        help="Input PDF file or folder containing PDF files")
    parser.add_argument("--output", required=True, metavar="PATH",
                        help="Output folder (created if it does not exist)")
    parser.add_argument("--overwrite", action="store_true",
                        help="Overwrite existing Markdown files")
    parser.add_argument("--recursive", action="store_true",
                        help="Search subfolders recursively for PDF files")
    parser.add_argument("--verbose", action="store_true",
                        help="Print per-file progress and detail to console")
    parser.add_argument("--add-page-breaks", action="store_true",
                        help="Insert page-break markers in raw text backup")
    parser.add_argument("--raw-backup", action="store_true",
                        help="Save raw extracted text alongside Markdown output")
    parser.add_argument("--profile-mode", default="linkedin",
                        choices=["linkedin"],
                        help="Parser mode (default: linkedin)")
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Directory setup
# ---------------------------------------------------------------------------

def setup_output_dirs(output_path: Path, raw_backup: bool) -> dict[str, Path]:
    dirs: dict[str, Path] = {
        "markdown": output_path / "markdown",
        "logs": output_path / "logs",
    }
    if raw_backup:
        dirs["raw_text"] = output_path / "raw-text"
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return dirs


# ---------------------------------------------------------------------------
# Single-file processor
# ---------------------------------------------------------------------------

def process_single_pdf(
    pdf_path: Path,
    output_dirs: dict[str, Path],
    args: argparse.Namespace,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "pdf": pdf_path.name,
        "status": "failed",
        "message": "",
        "output_file": None,
    }

    out_md = output_dirs["markdown"] / (pdf_path.stem + ".md")

    if out_md.exists() and not args.overwrite:
        result["status"] = "skipped"
        result["message"] = "Output already exists — use --overwrite to replace"
        return result

    try:
        blocks_data = extract_pdf_blocks(pdf_path)

        if not blocks_data["raw_text"].strip():
            result["status"] = "failed"
            result["message"] = (
                "Zero text extracted. PDF may be scanned/image-based. "
                "Run 'ocrmypdf' on this file before converting."
            )
            return result

        raw_text_for_backup = blocks_data["raw_text"]

        if args.add_page_breaks and args.raw_backup:
            raw_text_for_backup = _insert_page_breaks(
                blocks_data["blocks_by_page"], blocks_data["page_widths"]
            )

        profile = parse_linkedin_sections(blocks_data["raw_text"], blocks_data)

        sections_found = profile.get("_sections_found", [])
        has_name = bool(profile.get("name"))
        section_count = len(sections_found)

        if has_name and section_count >= 3:
            status = "success"
            message = f"{section_count} sections detected"
        elif section_count >= 1 or has_name:
            status = "partial"
            message = (
                f"{section_count} section(s) detected. "
                f"Name: {'yes' if has_name else 'no'}. "
                f"Sections: {', '.join(sections_found) or 'none'}"
            )
        else:
            status = "failed"
            message = "No profile sections detected — check raw-text output"

        if status == "failed":
            result["status"] = status
            result["message"] = message
            # Still write raw backup to help diagnose
            if args.raw_backup and "raw_text" in output_dirs:
                raw_path = output_dirs["raw_text"] / (pdf_path.stem + ".txt")
                write_raw_backup(raw_path, raw_text_for_backup)
            return result

        args_meta = {
            "source_file": str(pdf_path),
            "page_count": blocks_data["page_count"],
            "conversion_status": status,
        }
        md_str = build_markdown(profile, args_meta)
        write_markdown(out_md, md_str)
        result["output_file"] = str(out_md)

        if args.raw_backup and "raw_text" in output_dirs:
            raw_path = output_dirs["raw_text"] / (pdf_path.stem + ".txt")
            write_raw_backup(raw_path, raw_text_for_backup)

        result["status"] = status
        result["message"] = message

    except fitz.FileDataError as exc:
        result["status"] = "failed"
        result["message"] = f"PyMuPDF could not open file: {exc}"
    except Exception as exc:
        result["status"] = "failed"
        result["message"] = f"{type(exc).__name__}: {exc}"

    return result


# ---------------------------------------------------------------------------
# Page-break raw text helper
# ---------------------------------------------------------------------------

def _insert_page_breaks(
    blocks_by_page: list,
    page_widths: list[float],
) -> str:
    pages = []
    for i, page_blocks in enumerate(blocks_by_page):
        lines = sorted(
            (b[4].strip() for b in page_blocks if b[6] == 0 and b[4].strip()),
            key=lambda _: 0,
        )
        # Preserve vertical order via y0
        sorted_blocks = sorted(
            [b for b in page_blocks if b[6] == 0 and b[4].strip()],
            key=lambda b: b[1],
        )
        page_text = "\n".join(b[4].strip() for b in sorted_blocks)
        pages.append(f"--- Page {i + 1} ---\n{page_text}")
    return "\n\n".join(pages)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    args = parse_args()
    input_path = Path(args.input)
    output_path = Path(args.output)

    if not input_path.exists():
        print(f"Error: input path does not exist: {input_path}")
        sys.exit(1)

    output_dirs = setup_output_dirs(output_path, args.raw_backup)
    logger = setup_logger(output_dirs["logs"])

    pdf_files = find_pdf_files(input_path, recursive=args.recursive)

    if not pdf_files:
        print(f"No PDF files found at: {input_path}")
        sys.exit(0)

    print(f"Found {len(pdf_files)} PDF file(s).")
    print(f"Output folder: {output_path}")
    print()

    counts: dict[str, int] = {"success": 0, "partial": 0, "failed": 0, "skipped": 0}

    use_tqdm = not args.verbose and sys.stdout.isatty()
    iterator = tqdm(pdf_files, desc="Converting", unit="file") if use_tqdm else pdf_files

    for pdf_path in iterator:
        if args.verbose:
            print(f"  [{pdf_path.name}]")

        result = process_single_pdf(pdf_path, output_dirs, args)
        status = result["status"]
        counts[status] = counts.get(status, 0) + 1
        log_result(logger, status, pdf_path.name, result.get("message", ""))

        if args.verbose:
            icon = {"success": "OK", "partial": "~~", "failed": "!!", "skipped": "--"}.get(status, "?")
            print(f"    {icon} {status.upper()}: {result.get('message', '')}")

    # Summary
    total = len(pdf_files)
    print()
    print("=" * 50)
    print("Conversion summary")
    print("=" * 50)
    print(f"  Total PDFs found:      {total}")
    print(f"  Successfully converted: {counts['success']}")
    print(f"  Partially converted:    {counts['partial']}")
    print(f"  Skipped (exist):        {counts['skipped']}")
    print(f"  Failed:                 {counts['failed']}")
    print()
    print(f"  Markdown output:  {output_dirs['markdown']}")
    if "raw_text" in output_dirs:
        print(f"  Raw text output:  {output_dirs['raw_text']}")
    print(f"  Log folder:       {output_dirs['logs']}")
    if counts["failed"] > 0:
        print(f"\n  See error details: {output_dirs['logs'] / 'error-log.txt'}")
    if counts["partial"] > 0:
        print(f"  See partial list:  {output_dirs['logs'] / 'partial-log.txt'}")
    print()


if __name__ == "__main__":
    main()
