"""
LinkedIn PDF to Markdown — web app.
Run:  python app.py
Then open http://localhost:5000 in your browser.
"""

from __future__ import annotations

import io
import tempfile
import zipfile
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file

from linkedin_parser import extract_pdf_blocks, parse_linkedin_sections
from markdown_writer import build_markdown

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024  # 200 MB for batch uploads


def _convert_one(file) -> dict:
    """Convert a single uploaded PDF file. Returns a result dict."""
    filename = Path(file.filename).stem

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        file.save(tmp.name)
        tmp_path = Path(tmp.name)

    try:
        blocks_data = extract_pdf_blocks(tmp_path)

        if not blocks_data["raw_text"].strip():
            return {
                "filename": filename + ".md",
                "original": file.filename,
                "status": "failed",
                "error": "No text extracted — may be a scanned PDF.",
                "markdown": "",
                "name": filename,
                "headline": "",
                "sections": [],
                "page_count": 0,
            }

        profile = parse_linkedin_sections(blocks_data["raw_text"], blocks_data)

        sections_found = profile.get("_sections_found", [])
        has_name = bool(profile.get("name"))
        section_count = len(sections_found)

        if has_name and section_count >= 3:
            status = "success"
        elif section_count >= 1 or has_name:
            status = "partial"
        else:
            status = "failed"

        if not profile.get("name"):
            profile["name"] = filename

        args_meta = {
            "source_file": file.filename,
            "page_count": blocks_data["page_count"],
            "conversion_status": status,
        }
        markdown = build_markdown(profile, args_meta)

        return {
            "filename": filename + ".md",
            "original": file.filename,
            "status": status,
            "error": "",
            "markdown": markdown,
            "name": profile.get("name", filename),
            "headline": profile.get("headline", ""),
            "sections": sections_found,
            "page_count": blocks_data["page_count"],
        }

    except Exception as exc:
        return {
            "filename": filename + ".md",
            "original": file.filename,
            "status": "failed",
            "error": f"{type(exc).__name__}: {exc}",
            "markdown": "",
            "name": filename,
            "headline": "",
            "sections": [],
            "page_count": 0,
        }

    finally:
        tmp_path.unlink(missing_ok=True)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/convert", methods=["POST"])
def convert():
    files = request.files.getlist("pdfs")
    if not files or all(f.filename == "" for f in files):
        return jsonify({"error": "No files attached."}), 400

    pdf_files = [f for f in files if f.filename.lower().endswith(".pdf")]
    if not pdf_files:
        return jsonify({"error": "Please attach PDF files only."}), 400

    results = [_convert_one(f) for f in pdf_files]
    return jsonify({"results": results})


@app.route("/download-zip", methods=["POST"])
def download_zip():
    """Receive {files: [{filename, markdown}]} and return a ZIP."""
    data = request.get_json()
    if not data or "files" not in data:
        return jsonify({"error": "No files provided."}), 400

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in data["files"]:
            zf.writestr(item["filename"], item["markdown"])
    buf.seek(0)

    return send_file(
        buf,
        mimetype="application/zip",
        as_attachment=True,
        download_name="linkedin-profiles.zip",
    )


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    print("LinkedIn PDF -> Markdown converter")
    print(f"Open http://localhost:{port} in your browser")
    app.run(debug=False, host="0.0.0.0", port=port)
