"""
LinkedIn profile PDF parser.

Extracts structured profile data from LinkedIn PDF exports using
PyMuPDF block-level text extraction with two-column layout detection.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from text_cleaner import clean_text

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SIDEBAR_THRESHOLD = 0.35  # blocks with x0 < page_width * threshold → sidebar

_SECTION_HEADERS = [
    "Contact",
    "Top Skills",
    "Languages",
    "Certifications",
    "Licenses & Certifications",
    "Summary",
    "Experience",
    "Education",
    "Volunteering",
    "Publications",
    "Projects",
    "Recommendations",
    "Honors & Awards",
    "Courses",
    "Test Scores",
    "Organizations",
    "Patents",
]

_SECTION_PATTERN = re.compile(
    r"^\s*(" + "|".join(re.escape(h) for h in _SECTION_HEADERS) + r")\s*$",
    re.IGNORECASE | re.MULTILINE,
)

_LINKEDIN_URL = re.compile(
    r"https?://(?:www\.)?linkedin\.com/in/[\w\-]+/?",
    re.IGNORECASE,
)

_LINKEDIN_URL_BARE = re.compile(
    r"(?:www\.)?linkedin\.com/in/[\w\-]+/?",
    re.IGNORECASE,
)

_MONTH_NAMES = (
    r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
)

_DATE_LINE = re.compile(
    rf"^({_MONTH_NAMES})\s+(\d{{4}})\s*[-–]\s*(Present|(?:{_MONTH_NAMES})\s+\d{{4}})"
    rf"(?:\s*[·•]\s*(.+))?$"
    rf"|^(\d{{4}})\s*[-–]\s*(Present|\d{{4}})(?:\s*[·•]\s*(.+))?$",
    re.IGNORECASE,
)

_EDU_DATE = re.compile(
    r"^\d{4}\s*[-–]\s*(\d{4}|Present)\s*$",
    re.IGNORECASE,
)

_LANG_PROFICIENCY = re.compile(r"^(.+?)\s*\((.+?)\)\s*$")

_EMPLOYMENT_TYPES = {
    "full-time", "part-time", "contract", "freelance",
    "self-employed", "internship", "apprenticeship",
    "seasonal", "volunteer", "temporary",
}

_LOCATION_KEYWORDS = re.compile(
    r"\b(Area|Region|Metropolitan|Province|District|County|Remote|Worldwide|Global|"
    r"United Kingdom|United States|South Africa|Australia|Canada|Germany|France|"
    r"Netherlands|Singapore|UAE|Dubai|London|New York|San Francisco|Cape Town|"
    r"Johannesburg|Durban|Pretoria)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Public: file discovery
# ---------------------------------------------------------------------------

def find_pdf_files(input_folder: Path, recursive: bool = False) -> list[Path]:
    if input_folder.is_file() and input_folder.suffix.lower() == ".pdf":
        return [input_folder]
    pattern = "**/*.pdf" if recursive else "*.pdf"
    return sorted(input_folder.glob(pattern))


# ---------------------------------------------------------------------------
# Public: extraction
# ---------------------------------------------------------------------------

def extract_pdf_blocks(pdf_path: Path) -> dict[str, Any]:
    """
    Returns:
        page_count      int
        blocks_by_page  list[list[tuple]]   7-tuple per block (text blocks only)
        page_widths     list[float]
        raw_text        str                 plain text per page joined with newline
    """
    doc = fitz.open(str(pdf_path))
    blocks_by_page: list[list[tuple]] = []
    page_widths: list[float] = []
    raw_parts: list[str] = []

    for page in doc:
        text_blocks = [b for b in page.get_text("blocks") if b[6] == 0]
        blocks_by_page.append(text_blocks)
        page_widths.append(page.rect.width)
        raw_parts.append(page.get_text("text"))

    doc.close()
    return {
        "page_count": len(blocks_by_page),
        "blocks_by_page": blocks_by_page,
        "page_widths": page_widths,
        "raw_text": "\n".join(raw_parts),
    }


def extract_raw_text(pdf_path: Path) -> str:
    doc = fitz.open(str(pdf_path))
    text = "\n".join(page.get_text("text") for page in doc)
    doc.close()
    return text


# ---------------------------------------------------------------------------
# Public: detection
# ---------------------------------------------------------------------------

def detect_linkedin_profile(raw_text: str) -> bool:
    if _LINKEDIN_URL.search(raw_text) or _LINKEDIN_URL_BARE.search(raw_text):
        return True
    count = sum(
        1
        for h in _SECTION_HEADERS
        if re.search(
            rf"^\s*{re.escape(h)}\s*$", raw_text, re.IGNORECASE | re.MULTILINE
        )
    )
    return count >= 2


# ---------------------------------------------------------------------------
# Public: main parser
# ---------------------------------------------------------------------------

def parse_linkedin_sections(
    raw_text: str,
    blocks_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Returns a structured profile dict.
    """
    profile = _empty_profile()

    if blocks_data and blocks_data.get("blocks_by_page"):
        sidebar_text, main_text = _split_columns(
            blocks_data["blocks_by_page"],
            blocks_data["page_widths"],
        )
        sidebar_text = clean_text(sidebar_text)
        main_text = clean_text(main_text)
        combined = sidebar_text + "\n" + main_text
    else:
        combined = clean_text(raw_text)
        main_text = combined
        sidebar_text = ""

    combined_lines = [l.rstrip() for l in combined.splitlines()]
    main_lines = [l.rstrip() for l in main_text.splitlines()]

    # Extract name/headline/location exclusively from the main column
    # (lines before the first section header in main_text)
    _extract_header_lines(main_lines, profile)

    # LinkedIn URL may only appear in the sidebar; search combined text if not found
    if not profile["linkedin_url"]:
        for line in combined_lines:
            m = _LINKEDIN_URL.search(line) or _LINKEDIN_URL_BARE.search(line)
            if m:
                url = m.group(0)
                if not url.startswith("http"):
                    url = "https://" + url
                profile["linkedin_url"] = url
                break

    # Run the full section state machine over the combined text
    _run_section_state_machine(combined_lines, profile)

    # Remove name/headline/location from certifications if they leaked in
    _clean_certifications(profile)

    return profile


# ---------------------------------------------------------------------------
# Two-column reconstruction
# ---------------------------------------------------------------------------

def _reconstruct_column_order(
    blocks_by_page: list[list[tuple]],
    page_widths: list[float],
) -> str:
    sidebar_text, main_text = _split_columns(blocks_by_page, page_widths)
    return sidebar_text + "\n" + main_text


def _split_columns(
    blocks_by_page: list[list[tuple]],
    page_widths: list[float],
) -> tuple[str, str]:
    """Return (sidebar_text, main_text) separated by column position."""
    sidebar_parts: list[str] = []
    main_parts: list[str] = []

    for i, page_blocks in enumerate(blocks_by_page):
        if not page_blocks:
            continue
        page_width = page_widths[i] if i < len(page_widths) else 595.0
        threshold_x = page_width * SIDEBAR_THRESHOLD

        sidebar = sorted(
            [b for b in page_blocks if b[0] < threshold_x],
            key=lambda b: b[1],
        )
        main = sorted(
            [b for b in page_blocks if b[0] >= threshold_x],
            key=lambda b: b[1],
        )

        for b in sidebar:
            t = b[4].strip()
            if t:
                sidebar_parts.append(t)
        for b in main:
            t = b[4].strip()
            if t:
                main_parts.append(t)

    return "\n".join(sidebar_parts), "\n".join(main_parts)


# ---------------------------------------------------------------------------
# Header extraction (name, headline, location, URL)
# ---------------------------------------------------------------------------

def _extract_header_lines(lines: list[str], profile: dict) -> None:
    """
    Extract name, headline, location and LinkedIn URL from main-column lines.
    These are the first non-section-header, non-URL content lines before the
    first main section header (Summary / Experience / Education).
    """
    stripped = [l.strip() for l in lines]

    # LinkedIn URL: scan whole main column
    for line in stripped:
        m = _LINKEDIN_URL.search(line) or _LINKEDIN_URL_BARE.search(line)
        if m:
            url = m.group(0)
            if not url.startswith("http"):
                url = "https://" + url
            profile["linkedin_url"] = url
            break

    # Collect lines before the first section header
    pre_section: list[str] = []
    for line in stripped:
        if _SECTION_PATTERN.match(line):
            break
        if line and not _LINKEDIN_URL.search(line) and not _LINKEDIN_URL_BARE.search(line):
            pre_section.append(line)

    if not pre_section:
        return

    profile["name"] = pre_section[0]

    if len(pre_section) < 2:
        return

    # Headline may wrap across 2 lines in the PDF — join them if the second
    # line doesn't look like a location and the first ends mid-phrase.
    headline_parts = [pre_section[1]]
    idx = 2
    while idx < len(pre_section):
        candidate = pre_section[idx]
        if _is_location_line(candidate):
            profile["location"] = candidate
            break
        # Accept as headline continuation only if: short, no section header,
        # and the previous headline part ends without terminal punctuation.
        prev = headline_parts[-1]
        if (len(candidate) < 80
                and not prev.endswith((".", "!", "?"))
                and not _SECTION_PATTERN.match(candidate)):
            headline_parts.append(candidate)
        else:
            # Not a continuation — check if it's a location
            if _is_location_line(candidate):
                profile["location"] = candidate
            break
        idx += 1

    profile["headline"] = " ".join(headline_parts)


def _clean_certifications(profile: dict) -> None:
    """
    Remove name/headline/location lines that leaked into certifications due to
    column-ordering: the main column's header lines (name, headline, location)
    appear between the last sidebar section and the first main section in the
    combined text, so they end up in the certifications buffer.
    """
    name = profile.get("name", "")
    headline = profile.get("headline", "")
    location = profile.get("location", "")

    # Build a set of strings to remove: exact values + any substring of headline
    remove_exact = {s for s in (name, location) if s}
    # headline may be a join of multiple PDF lines — treat each part as removable
    headline_parts = {p.strip() for p in headline.split("|")} if headline else set()
    # Also treat the raw headline as a whole
    if headline:
        headline_parts.add(headline)

    def _should_remove(cert: str) -> bool:
        if cert in remove_exact:
            return True
        # Check if cert is a substring/part of the full headline
        if cert in headline_parts:
            return True
        if headline and cert in headline:
            return True
        # Heuristic: remove lines that look like a professional headline or name
        # (contain "|", or look like "Word Word" name pattern without cert keywords)
        if "|" in cert or " - " in cert:
            return True
        return False

    profile["certifications"] = [
        c for c in profile["certifications"]
        if not _should_remove(c)
    ]


# ---------------------------------------------------------------------------
# Section state machine
# ---------------------------------------------------------------------------

def _run_section_state_machine(lines: list[str], profile: dict) -> None:
    current_section: str | None = None
    section_buffer: list[str] = []

    for line in lines:
        stripped = line.strip()
        m = _SECTION_PATTERN.match(stripped)
        if m:
            if current_section is not None:
                _flush_section(current_section, section_buffer, profile)
            raw_header = m.group(1)
            current_section = _normalise_section_key(raw_header)
            if current_section not in profile["_sections_found"]:
                profile["_sections_found"].append(current_section)
            section_buffer = []
        elif current_section is not None:
            section_buffer.append(stripped)

    if current_section is not None:
        _flush_section(current_section, section_buffer, profile)


def _normalise_section_key(header: str) -> str:
    key = header.lower().strip()
    if "licenses" in key or "licence" in key:
        return "certifications"
    return key


def _flush_section(section: str, buffer: list[str], profile: dict) -> None:
    clean_buf = [l for l in buffer if l]

    if section == "contact":
        profile["contact"] = clean_buf

    elif section == "top skills":
        profile["top_skills"] = clean_buf

    elif section == "languages":
        profile["languages"] = _parse_languages(clean_buf)

    elif section == "certifications":
        profile["certifications"].extend(clean_buf)

    elif section == "summary":
        profile["summary"] = "\n\n".join(
            _join_paragraph(para)
            for para in _split_paragraphs(clean_buf)
        )

    elif section == "experience":
        profile["experience"] = _parse_experience(clean_buf)

    elif section == "education":
        profile["education"] = _parse_education(clean_buf)

    elif section == "volunteering":
        profile["volunteering"] = _parse_experience(clean_buf)

    elif section in ("publications", "projects"):
        profile[section] = _parse_titled_list(clean_buf)

    elif section == "recommendations":
        profile["recommendations"] = _parse_recommendations(clean_buf)

    else:
        profile["other_sections"][section] = clean_buf


# ---------------------------------------------------------------------------
# Section parsers
# ---------------------------------------------------------------------------

def _parse_languages(lines: list[str]) -> list[dict]:
    result = []
    for line in lines:
        m = _LANG_PROFICIENCY.match(line)
        if m:
            result.append({
                "language": m.group(1).strip(),
                "proficiency": m.group(2).strip(),
            })
        else:
            result.append({"language": line, "proficiency": ""})
    return result


def _parse_experience(lines: list[str]) -> list[dict]:
    """
    Two-pass experience parser anchored on date lines.
    Pass 1: locate all date line indices.
    Pass 2: for each anchor, look back for company/role, forward for description.
    """
    if not lines:
        return []

    # Pass 1: find date anchors
    date_indices = [i for i, l in enumerate(lines) if _DATE_LINE.match(l)]

    if not date_indices:
        return [{
            "company": "",
            "role": "",
            "employment_type": "",
            "date_range": "",
            "duration": "",
            "location": "",
            "description": " ".join(lines),
        }]

    entries = []

    for idx, date_idx in enumerate(date_indices):
        m = _DATE_LINE.match(lines[date_idx])
        date_range, duration = _extract_date_duration(m)

        # Look back for role and company
        lookback_start = date_indices[idx - 1] + 1 if idx > 0 else 0
        pre_lines = [l for l in lines[lookback_start:date_idx] if l.strip()]

        company = ""
        role = ""
        employment_type = ""

        if pre_lines:
            role = pre_lines[-1]
            if len(pre_lines) >= 2:
                if pre_lines[-2].lower() in _EMPLOYMENT_TYPES:
                    employment_type = pre_lines[-2]
                    company = pre_lines[-3] if len(pre_lines) >= 3 else ""
                else:
                    company = pre_lines[-2]

        # Post-lines: from after this date anchor to the LOOKBACK START of the
        # next entry (not the next date anchor itself), so we don't include
        # the next entry's company/role lines in this entry's description.
        next_anchor = date_indices[idx + 1] if idx + 1 < len(date_indices) else len(lines)
        all_post = [l for l in lines[date_idx + 1:next_anchor] if l]

        if idx + 1 < len(date_indices):
            # Determine how many tail lines belong to next entry (company + role)
            next_date_idx = date_indices[idx + 1]
            next_pre = [l for l in lines[date_idx + 1:next_date_idx] if l.strip()]
            n_header_lines = 1  # at minimum: role
            if len(next_pre) >= 2:
                if next_pre[-2].lower() in _EMPLOYMENT_TYPES:
                    n_header_lines = min(3, len(next_pre))
                else:
                    n_header_lines = min(2, len(next_pre))
            # Remove those tail lines from this entry's description
            post_lines = all_post[:-n_header_lines] if n_header_lines <= len(all_post) else []
        else:
            post_lines = all_post

        location = ""
        desc_start = 0
        if post_lines and _is_location_line(post_lines[0]):
            location = post_lines[0]
            desc_start = 1

        description = "\n\n".join(
            _join_paragraph(para)
            for para in _split_paragraphs(post_lines[desc_start:])
        )

        entries.append({
            "company": company,
            "role": role,
            "employment_type": employment_type,
            "date_range": date_range,
            "duration": duration,
            "location": location,
            "description": description,
        })

    return entries


def _extract_date_duration(m: re.Match) -> tuple[str, str]:
    """Extract (date_range_str, duration_str) from a _DATE_LINE match."""
    g = m.groups()
    # Groups: (month1, year1, end_part, duration1, year_only_start, year_only_end, duration2)
    if g[0]:
        # Month YYYY - ...
        start = f"{g[0]} {g[1]}"
        end = g[2]
        duration = (g[3] or "").strip()
        return f"{start} - {end}", duration
    else:
        # YYYY - ...
        start = g[4]
        end = g[5]
        duration = (g[6] or "").strip()
        return f"{start} - {end}", duration


def _parse_education(lines: list[str]) -> list[dict]:
    entries = []
    current: dict | None = None

    for line in lines:
        if not line:
            continue

        if _EDU_DATE.match(line):
            if current is not None:
                current["dates"] = line
            continue

        # Heuristic: if current is None or line looks like a new school
        if current is None:
            current = {"school": line, "degree": "", "dates": "", "notes": ""}
        elif not current["degree"]:
            current["degree"] = line
        else:
            # Could be a new school if it looks institutional
            if _looks_like_institution(line) and current["degree"]:
                entries.append(current)
                current = {"school": line, "degree": "", "dates": "", "notes": ""}
            else:
                sep = " " if current["notes"] else ""
                current["notes"] = current["notes"] + sep + line

    if current:
        entries.append(current)

    return entries


def _parse_titled_list(lines: list[str]) -> list[dict]:
    """Generic parser for Publications / Projects."""
    if not lines:
        return []
    entries = []
    current: dict | None = None

    for line in lines:
        if not line:
            continue
        if current is None or _looks_like_title(line):
            if current:
                entries.append(current)
            current = {"title": line, "details": ""}
        else:
            sep = " " if current["details"] else ""
            current["details"] = current["details"] + sep + line

    if current:
        entries.append(current)

    return entries


def _parse_recommendations(lines: list[str]) -> list[str]:
    """Group recommendation lines into individual recommendation strings."""
    recommendations = []
    current_parts: list[str] = []

    for line in lines:
        if not line and current_parts:
            recommendations.append(" ".join(current_parts))
            current_parts = []
        elif line:
            current_parts.append(line)

    if current_parts:
        recommendations.append(" ".join(current_parts))

    return recommendations


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _empty_profile() -> dict[str, Any]:
    return {
        "name": "",
        "headline": "",
        "location": "",
        "linkedin_url": "",
        "contact": [],
        "top_skills": [],
        "languages": [],
        "certifications": [],
        "summary": "",
        "experience": [],
        "education": [],
        "volunteering": [],
        "publications": [],
        "projects": [],
        "recommendations": [],
        "other_sections": {},
        "_sections_found": [],
    }


_GEO_PATTERN = re.compile(
    r"\b("
    r"London|Manchester|Birmingham|Leeds|Glasgow|Edinburgh|Bristol|Liverpool|"
    r"New York|San Francisco|Los Angeles|Chicago|Boston|Seattle|Austin|"
    r"Cape Town|Johannesburg|Durban|Pretoria|"
    r"Dubai|Abu Dhabi|Riyadh|Doha|"
    r"Sydney|Melbourne|Brisbane|Auckland|"
    r"Toronto|Vancouver|Montreal|Calgary|"
    r"Berlin|Munich|Frankfurt|Hamburg|"
    r"Paris|Lyon|Marseille|"
    r"Amsterdam|Rotterdam|"
    r"Singapore|Hong Kong|Tokyo|Shanghai|"
    r"United Kingdom|United States|South Africa|Australia|Canada|"
    r"Germany|France|Netherlands|Ireland|Spain|Italy|"
    r"Area|Region|Metropolitan|Province|District|County|"
    r"Remote|Worldwide|Global"
    r")\b",
    re.IGNORECASE,
)


def _is_location_line(line: str) -> bool:
    """True only when line contains a recognisable geographic indicator."""
    if not line or len(line) > 100:
        return False
    return bool(_GEO_PATTERN.search(line))


def _looks_like_institution(line: str) -> bool:
    keywords = re.compile(
        r"\b(University|College|School|Institute|Academy|Polytechnic|"
        r"Faculty|Department|Business|MBA|Bachelor|Master|PhD|Honours)\b",
        re.IGNORECASE,
    )
    return bool(keywords.search(line)) and len(line) < 100


def _looks_like_title(line: str) -> bool:
    if len(line) > 120:
        return False
    if line[0].isupper() and not line.endswith(","):
        return True
    return False


def _split_paragraphs(lines: list[str]) -> list[list[str]]:
    """Split a list of lines into paragraph groups separated by empty lines."""
    paragraphs: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if line:
            current.append(line)
        else:
            if current:
                paragraphs.append(current)
                current = []
    if current:
        paragraphs.append(current)
    return paragraphs


def _join_paragraph(lines: list[str]) -> str:
    return " ".join(lines)
