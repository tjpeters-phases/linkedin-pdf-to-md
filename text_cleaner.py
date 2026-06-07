import html
import re
import unicodedata

_PAGE_FOOTER = re.compile(
    r"^\s*Page\s+\d+\s+of\s+\d+\s*$",
    re.MULTILINE | re.IGNORECASE,
)

_ZERO_WIDTH = re.compile(
    r"[​‌‍﻿­   ]"
)

_COLLAPSE_BLANKS = re.compile(r"\n{3,}")

_BROKEN_WORD = re.compile(
    r"(?<=[a-z]{3})-\n(?=[a-z]{3})",
    re.MULTILINE,
)

_KNOWN_HEADERS = {
    "contact",
    "top skills",
    "languages",
    "certifications",
    "licenses & certifications",
    "summary",
    "experience",
    "education",
    "volunteering",
    "publications",
    "projects",
    "recommendations",
    "honors & awards",
    "courses",
    "test scores",
    "organizations",
    "patents",
}


def decode_html_entities(text: str) -> str:
    return html.unescape(text)


def remove_page_footers(text: str) -> str:
    return _PAGE_FOOTER.sub("", text)


def fix_broken_words(text: str) -> str:
    return _BROKEN_WORD.sub(r"", text)


def deduplicate_section_headers(text: str) -> str:
    lines = text.splitlines()
    result = []
    last_header: str | None = None
    last_header_idx = -100

    for i, line in enumerate(lines):
        stripped = line.strip().lower()
        if stripped in _KNOWN_HEADERS:
            if stripped == last_header and (i - last_header_idx) < 8:
                continue
            last_header = stripped
            last_header_idx = i
        result.append(line)

    return "\n".join(result)


def clean_text(text: str) -> str:
    text = decode_html_entities(text)
    text = _ZERO_WIDTH.sub(" ", text)
    text = unicodedata.normalize("NFC", text)
    text = remove_page_footers(text)
    text = deduplicate_section_headers(text)
    text = fix_broken_words(text)
    text = _COLLAPSE_BLANKS.sub("\n\n", text)
    return text.strip()
