"""
Markdown builder and file writer for LinkedIn profile data.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


# ---------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------

def build_markdown(profile_data: dict[str, Any], args_meta: dict[str, Any]) -> str:
    parts: list[str] = []

    name = profile_data.get("name") or Path(args_meta.get("source_file", "Unknown")).stem
    headline = profile_data.get("headline", "")
    location = profile_data.get("location", "")
    linkedin_url = profile_data.get("linkedin_url", "")

    # --- YAML frontmatter ---
    frontmatter = {
        "title": name,
        "source_file": Path(args_meta.get("source_file", "")).name,
        "converted_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
        "page_count": args_meta.get("page_count", 0),
        "document_type": "linkedin_profile",
        "linkedin_url": linkedin_url,
        "headline": headline,
        "location": location,
        "conversion_status": args_meta.get("conversion_status", "unknown"),
    }
    parts.append("---")
    parts.append(
        yaml.dump(frontmatter, allow_unicode=True, default_flow_style=False).strip()
    )
    parts.append("---")
    parts.append("")

    # --- H1 name ---
    parts.append(f"# {name}")
    parts.append("")

    # --- Headline and location block ---
    if headline:
        parts.append(f"**Headline:** {headline}  ")
    if location:
        parts.append(f"**Location:** {location}  ")
    if linkedin_url:
        parts.append(f"**LinkedIn:** [{linkedin_url}]({linkedin_url})  ")
    if headline or location or linkedin_url:
        parts.append("")

    # --- Contact ---
    _append_list_section(parts, "Contact", profile_data.get("contact", []))

    # --- Top Skills ---
    _append_list_section(parts, "Top Skills", profile_data.get("top_skills", []))

    # --- Languages ---
    langs = profile_data.get("languages", [])
    if langs:
        parts.append("## Languages")
        parts.append("")
        for lang in langs:
            if isinstance(lang, dict):
                label = lang.get("language", "")
                prof = lang.get("proficiency", "")
                parts.append(f"- {label}: {prof}" if prof else f"- {label}")
            else:
                parts.append(f"- {lang}")
        parts.append("")

    # --- Certifications ---
    _append_list_section(parts, "Certifications", profile_data.get("certifications", []))

    # --- Summary ---
    summary = profile_data.get("summary", "")
    if summary:
        parts.append("## Summary")
        parts.append("")
        parts.append(summary)
        parts.append("")

    # --- Experience ---
    experience = profile_data.get("experience", [])
    if experience:
        parts.append("## Experience")
        parts.append("")
        for entry in experience:
            _append_experience_entry(parts, entry)

    # --- Education ---
    education = profile_data.get("education", [])
    if education:
        parts.append("## Education")
        parts.append("")
        for entry in education:
            _append_education_entry(parts, entry)

    # --- Volunteering ---
    volunteering = profile_data.get("volunteering", [])
    if volunteering:
        parts.append("## Volunteering")
        parts.append("")
        for entry in volunteering:
            _append_experience_entry(parts, entry)

    # --- Publications ---
    publications = profile_data.get("publications", [])
    if publications:
        parts.append("## Publications")
        parts.append("")
        for item in publications:
            _append_titled_item(parts, item)

    # --- Projects ---
    projects = profile_data.get("projects", [])
    if projects:
        parts.append("## Projects")
        parts.append("")
        for item in projects:
            _append_titled_item(parts, item)

    # --- Recommendations ---
    recs = profile_data.get("recommendations", [])
    if recs:
        parts.append("## Recommendations")
        parts.append("")
        for rec in recs:
            parts.append(f"> {rec}")
            parts.append("")

    # --- Catch-all other sections ---
    for section_key, lines in profile_data.get("other_sections", {}).items():
        if lines:
            parts.append(f"## {section_key.title()}")
            parts.append("")
            for line in lines:
                parts.append(line)
            parts.append("")

    return "\n".join(parts)


def write_markdown(output_path: Path, markdown_str: str) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(markdown_str, encoding="utf-8")


def write_raw_backup(output_path: Path, raw_text: str) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(raw_text, encoding="utf-8")


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _append_list_section(parts: list[str], heading: str, items: list) -> None:
    if not items:
        return
    parts.append(f"## {heading}")
    parts.append("")
    for item in items:
        parts.append(f"- {item}")
    parts.append("")


def _append_experience_entry(parts: list[str], entry: dict) -> None:
    company = entry.get("company", "")
    role = entry.get("role", "")
    employment_type = entry.get("employment_type", "")
    date_range = entry.get("date_range", "")
    duration = entry.get("duration", "")
    location = entry.get("location", "")
    description = entry.get("description", "")

    if company:
        parts.append(f"### {company}")
    if role:
        parts.append(f"**{role}**  ")

    meta_pieces = []
    if employment_type:
        meta_pieces.append(employment_type)
    if date_range:
        meta_pieces.append(date_range)
    if duration:
        meta_pieces.append(f"({duration})")
    if meta_pieces:
        parts.append(f"_{' · '.join(meta_pieces)}_  ")

    if location:
        parts.append(f"_{location}_  ")

    if description:
        parts.append("")
        parts.append(description)

    parts.append("")


def _append_education_entry(parts: list[str], entry: dict) -> None:
    school = entry.get("school", "")
    degree = entry.get("degree", "")
    dates = entry.get("dates", "")
    notes = entry.get("notes", "")

    if school:
        parts.append(f"### {school}")
    if degree:
        parts.append(f"**{degree}**  ")
    if dates:
        parts.append(f"_{dates}_  ")
    if notes:
        parts.append("")
        parts.append(notes)
    parts.append("")


def _append_titled_item(parts: list[str], item: dict | str) -> None:
    if isinstance(item, dict):
        title = item.get("title", "")
        details = item.get("details", "")
        if title:
            parts.append(f"### {title}")
        if details:
            parts.append(details)
    else:
        parts.append(f"- {item}")
    parts.append("")
