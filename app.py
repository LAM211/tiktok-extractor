import os
import subprocess
import tempfile
from flask import Flask, request, jsonify, make_response, send_file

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
@app.route("/audio", methods=["OPTIONS"])
def options_handler():
    return make_response("", 204)


@app.get("/")
def home():
    return jsonify({"ok": True, "service": "yt-dlp-tiktok-extractor"})


def write_temp_cookie(raw_cookies: str):
    if not raw_cookies:
        return None
    tmp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".txt", delete=False)
    tmp.write(raw_cookies.strip() + "\n")
    tmp.close()
    return tmp.name


def cleanup_file(path: str):
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


@app.post("/extract")
def extract():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    raw_cookies = (data.get("cookies") or os.environ.get("TIKTOK_COOKIES") or "").strip()

    if not url:
        return jsonify({"error": "Missing url"}), 400

    tmp_cookie_path = None
    try:
        tmp_cookie_path = write_temp_cookie(raw_cookies)
        cmd = [
            "yt-dlp",
            "--no-warnings",
            "-f",
            "best[ext=mp4][height<=720]/best[ext=mp4]/best",
            "-g",
        ]
        if tmp_cookie_path:
            cmd.extend(["--cookies", tmp_cookie_path])
        cmd.append(url)

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            return jsonify({"error": proc.stderr.strip() or "Extraction failed"}), 422

        lines = [line.strip() for line in (proc.stdout or "").splitlines() if line.strip()]
        if not lines:
            return jsonify({"error": "No stream URL found"}), 422

        return jsonify({"mediaUrl": lines[0]})
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Extraction timed out"}), 504
    finally:
        cleanup_file(tmp_cookie_path)


@app.post("/audio")
def audio_proxy():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    raw_cookies = (data.get("cookies") or os.environ.get("TIKTOK_COOKIES") or "").strip()

    if not url:
        return jsonify({"error": "Missing url"}), 400

    tmp_cookie_path = None
    tmp_dir = tempfile.mkdtemp(prefix="tt_media_")
    out_template = os.path.join(tmp_dir, "media.%(ext)s")

    try:
        tmp_cookie_path = write_temp_cookie(raw_cookies)
        cmd = [
            "yt-dlp",
            "--no-warnings",
            "--no-playlist",
            "-f",
            "best[ext=mp4][height<=720]/best[ext=mp4]/best",
            "-o",
            out_template,
        ]
        if tmp_cookie_path:
            cmd.extend(["--cookies", tmp_cookie_path])
        cmd.append(url)

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        if proc.returncode != 0:
            return jsonify({"error": proc.stderr.strip() or "Media download failed"}), 422

        files = [
            os.path.join(tmp_dir, f)
            for f in os.listdir(tmp_dir)
            if os.path.isfile(os.path.join(tmp_dir, f))
        ]
        if not files:
            return jsonify({"error": "Downloaded media file not found"}), 422

        downloaded_path = files[0]
        ext = os.path.splitext(downloaded_path)[1].lower()
        mimetype = "video/mp4" if ext == ".mp4" else "application/octet-stream"

        resp = make_response(send_file(downloaded_path, mimetype=mimetype, as_attachment=False))
        return add_cors_headers(resp)
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Media download timed out"}), 504
    finally:
        cleanup_file(tmp_cookie_path)
        for root, _, filenames in os.walk(tmp_dir, topdown=False):
            for name in filenames:
                cleanup_file(os.path.join(root, name))
        try:
            os.rmdir(tmp_dir)
        except OSError:
            pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
