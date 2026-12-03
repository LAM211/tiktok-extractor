import os
import subprocess
import tempfile
from flask import Flask, request, jsonify, make_response

app = Flask(__name__)

def add_cors_headers(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    return resp

@app.after_request
def after_request(response):
    return add_cors_headers(response)

@app.route("/extract", methods=["OPTIONS"])
def extract_options():
    return make_response("", 204)

@app.get("/")
def home():
    return jsonify({"ok": True, "service": "yt-dlp-tiktok-extractor"})

@app.post("/extract")
def extract():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    raw_cookies = (data.get("cookies") or os.environ.get("TIKTOK_COOKIES") or "").strip()

    if not url:
        return jsonify({"error": "Missing url"}), 400

    tmp_cookie_path = None
    try:
        cmd = [
            "yt-dlp",
            "--no-warnings",
            "-f", "best[ext=mp4]/best",
            "-g",
        ]

        if raw_cookies:
            tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".txt", delete=False)
            tmp.write(raw_cookies + "\n")
            tmp.close()
            tmp_cookie_path = tmp.name
            cmd.extend(["--cookies", tmp_cookie_path])

        cmd.append(url)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

        if proc.returncode != 0:
            return jsonify({"error": proc.stderr.strip() or "Extraction failed"}), 422

        lines = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
        if not lines:
            return jsonify({"error": "No stream URL found"}), 422

        return jsonify({"mediaUrl": lines[0]})
    finally:
        if tmp_cookie_path and os.path.exists(tmp_cookie_path):
            try:
                os.remove(tmp_cookie_path)
            except OSError:
                pass
