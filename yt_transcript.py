"""Download a YouTube video's captions and save them as readable plain text.

Fetches subtitles with yt-dlp (no video download), strips the VTT markup,
rebuilds sentences from YouTube's fragmented caption cues, and writes a .txt
file. Falls back to local Whisper transcription when no captions exist.

Usage:
    python yt_transcript.py "https://youtu.be/VIDEO_ID"
"""

from pathlib import Path
import html
import re
import shutil
import sys
import tempfile

import yt_dlp
from yt_dlp.globals import supported_remote_components

# ---------------- CONFIG ----------------
url = sys.argv[1] if len(sys.argv) > 1 else input("YouTube URL: ").strip()

code_directory = Path(__file__).resolve().parent
transcript_directory = code_directory / "transcripts"
transcript_directory.mkdir(parents=True, exist_ok=True)

# Option A: an exported cookies.txt next to this script (Netscape format).
cookie_file = code_directory / "cookies.txt"

# Option B: read cookies straight from a logged-in browser.
# e.g. "firefox", "chrome", "chromium", "brave", "edge", "safari". None = off.
COOKIES_FROM_BROWSER = None

# Linux Chromium-family browsers encrypt their cookie DB with an OS keyring
# key. yt-dlp needs that keyring named explicitly (the CLI uppercases it for
# you, the Python API does not) and the `secretstorage` package installed.
# Allowed values: "GNOMEKEYRING", "KWALLET5", "KWALLET6", "BASICTEXT", None.
COOKIES_KEYRING = None

# YouTube gates some videos (members-only, SABR-only streaming) behind a JS
# challenge. Solving it requires a JS runtime (node or deno) plus this solver.
REMOTE_COMPONENTS = ["ejs:github"]

# See https://github.com/yt-dlp/yt-dlp/wiki/EJS
# The CLI whitelists these components at startup; when using the Python API we
# must do it ourselves, otherwise the solver is silently ignored.
for _component in REMOTE_COMPONENTS:
    if _component not in supported_remote_components.value:
        supported_remote_components.value.append(_component)

LANGS = ["en.*"]              # subtitle languages to try (regex): "en.*" matches en, en-orig, en-US...
JOIN_SENTENCES = True         # merge YouTube's 2-4 word caption fragments back into sentences
USE_WHISPER_FALLBACK = True   # transcribe audio locally if YouTube has no captions at all
WHISPER_MODEL = "small"       # tiny / base / small / medium
# ----------------------------------------


def auth_opts():
    opts = {}
    if COOKIES_FROM_BROWSER:
        opts["cookiesfrombrowser"] = (COOKIES_FROM_BROWSER, None, COOKIES_KEYRING, None)
        print(f"🍪 Using cookies from browser: {COOKIES_FROM_BROWSER} (keyring: {COOKIES_KEYRING})")
    elif cookie_file.exists():
        opts["cookiefile"] = str(cookie_file)
        print(f"🍪 Using cookies from: {cookie_file}")
    else:
        print("🍪 No cookies configured. Members-only videos will fail without them.")
    return opts


def safe_name(title):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", title).strip()
    return (name[:120].rstrip(" .")) or "youtube_video"


def join_sentences(text, paragraph_words=90):
    """Merge caption fragments into sentences, then group them into paragraphs."""
    sentence_end = re.compile(r"""[.!?]["'”’)\]]*$""")

    sentences, buf = [], []
    for line in text.splitlines():
        if buf and buf[-1].endswith("-"):
            buf[-1] = buf[-1] + line           # undo hyphenated line break
        else:
            buf.append(line)
        if sentence_end.search(line):
            sentences.append(" ".join(buf))
            buf = []
    if buf:
        sentences.append(" ".join(buf))

    paragraphs, current, words = [], [], 0
    for sentence in sentences:
        current.append(sentence)
        words += len(sentence.split())
        if words >= paragraph_words:
            paragraphs.append(" ".join(current))
            current, words = [], 0
    if current:
        paragraphs.append(" ".join(current))

    cleaned = []
    for para in paragraphs:
        para = re.sub(r"\s+([,.!?;:])", r"\1", para)
        para = re.sub(r"\s{2,}", " ", para).strip()
        if not para:
            continue
        if not re.search(r"\w", para) and cleaned:
            cleaned[-1] += para          # stray punctuation-only fragment
            continue
        cleaned.append(para)
    return "\n\n".join(cleaned)


def vtt_to_text(path):
    """Strip timestamps/tags and collapse YouTube's rolling duplicate caption lines."""
    out, last = [], ""
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or "-->" in line or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        line = html.unescape(re.sub(r"<[^>]+>", "", line)).strip()
        if line and line != last:
            out.append(line)
            last = line
    text = "\n".join(out)
    return join_sentences(text) if JOIN_SENTENCES else text


def pick_subtitle_file(info, workdir):
    """Prefer a human-made track over auto-generated, then fall back to whatever was written."""
    req = info.get("requested_subtitles") or {}
    manual = set((info.get("subtitles") or {}).keys())
    ordered = sorted(req.keys(), key=lambda lang: (lang not in manual, lang))
    for lang in ordered:
        fp = req[lang].get("filepath")
        if fp and Path(fp).exists():
            return Path(fp)
    files = sorted(workdir.glob("*.vtt"))
    return files[0] if files else None


def transcribe_with_whisper(info, workdir):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("   faster-whisper not installed. Run: pip install faster-whisper")
        return None
    if shutil.which("ffmpeg") is None:
        print("   FFmpeg not found on PATH, needed to decode audio.")
        return None

    print("\n🎧 No captions available. Grabbing audio for local transcription...")
    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(workdir / "audio.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "remote_components": REMOTE_COMPONENTS,
        **auth_opts(),
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([info["webpage_url"]])
    audio = next((p for p in workdir.glob("audio.*")), None)
    if not audio:
        return None

    print(f"🧠 Transcribing with Whisper ({WHISPER_MODEL})... this can take a while.")
    model = WhisperModel(WHISPER_MODEL, compute_type="int8")
    segments, _ = model.transcribe(str(audio))
    return "\n".join(s.text.strip() for s in segments)


with tempfile.TemporaryDirectory() as tmp:
    workdir = Path(tmp)

    opts = {
        "skip_download": True,          # transcript only, no video
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": LANGS,
        "subtitlesformat": "vtt",
        "outtmpl": str(workdir / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "cachedir": False,
        "quiet": False,
        "no_warnings": False,
        "ignore_no_formats_error": True,   # transcript-only: we never need a media format
        "remote_components": REMOTE_COMPONENTS,
        **auth_opts(),
    }

    print("\n🔎 Fetching info for:", url)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as e:
        msg = str(e)
        print("\n❌ yt-dlp error:", msg)
        if "members-only" in msg.lower() or "sign in" in msg.lower() or "join this channel" in msg.lower():
            print("   Auth problem: your cookies are missing, expired, or from a different account.")
            print("   Re-export cookies.txt while logged in, or set COOKIES_FROM_BROWSER.")
        raise SystemExit(1)

    title = safe_name(info.get("title") or info.get("id", "youtube_video"))
    sub_file = pick_subtitle_file(info, workdir)

    if sub_file:
        print(f"\n📝 Found captions: {sub_file.name}")
        text = vtt_to_text(sub_file)
    elif USE_WHISPER_FALLBACK:
        text = transcribe_with_whisper(info, workdir)
    else:
        text = None

    if not text:
        print("\n❌ No transcript could be produced.")
        raise SystemExit(1)

    destination = transcript_directory / f"{title}.txt"
    destination.write_text(text, encoding="utf-8")
    print("\n✅ Transcript saved!")
    print(f"📂 {destination}")
