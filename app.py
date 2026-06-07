"""
LinkedIn PDF to Markdown — web app.
Run:  python app.py
Then open http://localhost:5000 in your browser.
"""

from __future__ import annotations

import io
import tempfile
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from linkedin_parser import extract_pdf_blocks, parse_linkedin_sections
from markdown_writer import build_markdown

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB limit


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/convert", methods=["POST"])
def convert():
    if "pdf" not in request.files:
        return jsonify({"error": "No file attached."}), 400

    file = request.files["pdf"]

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Please attach a PDF file."}), 400

    filename = Path(file.filename).stem

    # Save to a temp file (PyMuPDF needs a real path or bytes)
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        file.save(tmp.name)
        tmp_path = Path(tmp.name)

    try:
        blocks_data = extract_pdf_blocks(tmp_path)

        if not blocks_data["raw_text"].strip():
            return jsonify({
                "error": (
                    "No text could be extracted from this PDF. "
                    "It may be a scanned image. Try running ocrmypdf on it first."
                )
            }), 422

        profile = parse_linkedin_sections(blocks_data["raw_text"], blocks_data)

        sections_found = profile.get("_sections_found", [])
        has_name = bool(profile.get("name"))
        section_count = len(sections_found)

        if has_name and section_count >= 3:
            status = "success"
        elif section_count >= 1 or has_name:
            status = "partial"
        else:
            status = "no_sections"

        if not profile.get("name"):
            profile["name"] = filename

        args_meta = {
            "source_file": file.filename,
            "page_count": blocks_data["page_count"],
            "conversion_status": status,
        }
        markdown = build_markdown(profile, args_meta)

        return jsonify({
            "markdown": markdown,
            "filename": filename + ".md",
            "status": status,
            "sections": sections_found,
            "page_count": blocks_data["page_count"],
            "name": profile.get("name", ""),
            "headline": profile.get("headline", ""),
        })

    except Exception as exc:
        return jsonify({"error": f"Conversion failed: {type(exc).__name__}: {exc}"}), 500

    finally:
        tmp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    print("LinkedIn PDF -> Markdown converter")
    print(f"Open http://localhost:{port} in your browser")
    app.run(debug=False, host="0.0.0.0", port=port)
