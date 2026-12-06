# youtube-transcript-tool

A small script that downloads a YouTube video's captions and saves them as
readable plain text. No video or audio is downloaded unless the fallback
transcription path is needed.

## What it does

- Fetches subtitles only (`skip_download`), so it is fast and cheap
- Strips VTT timestamps, markup and YouTube's rolling duplicate cues
- Rebuilds sentences from YouTube's 2-4 word caption fragments and groups them
  into ~90 word paragraphs, instead of emitting one line per cue
- Prefers a human-authored caption track over an auto-generated one when both
  exist
- Falls back to local [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
  transcription when a video has no captions at all

## Requirements

- Python 3.9+
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) (`pip install -U yt-dlp`)
- Optional, for the Whisper fallback: `faster-whisper` and `ffmpeg` on `PATH`
- Optional, for members-only videos: a JS runtime (`node` or `deno`) so yt-dlp
  can solve YouTube's JS challenge

## Install

```bash
git clone https://github.com/Leshan3D/youtube-transcript-tool.git
cd youtube-transcript-tool
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

```bash
python yt_transcript.py "https://youtu.be/VIDEO_ID"
```

Or run it with no argument to be prompted for the URL:

```bash
python yt_transcript.py
```

The transcript is written to `transcripts/<video title>.txt` next to the script.

## Configuration

All configuration lives in the `CONFIG` block at the top of `yt_transcript.py`:

| Setting | Purpose |
| --- | --- |
| `LANGS` | Subtitle languages to try, as regex. `"en.*"` matches `en`, `en-orig`, `en-US` |
| `JOIN_SENTENCES` | Merge caption fragments into sentences/paragraphs (`True` by default) |
| `USE_WHISPER_FALLBACK` | Transcribe locally when no captions exist |
| `WHISPER_MODEL` | `tiny`, `base`, `small`, `medium` |
| `COOKIES_FROM_BROWSER` | Read cookies from a logged-in browser: `"firefox"`, `"chrome"`, `"brave"`, ... |
| `COOKIES_KEYRING` | Linux only: keyring used to decrypt chromium cookies |
| `REMOTE_COMPONENTS` | yt-dlp JS challenge solver components |

## Private and members-only videos

Public videos work with no setup. Members-only or otherwise gated videos need
cookies from an account that has access. Two options:

1. **Browser cookies** (recommended): set `COOKIES_FROM_BROWSER` to the browser
   you are logged into YouTube with.
2. **Cookie file**: export `cookies.txt` (Netscape format) into the repo
   directory. `cookies.txt` is gitignored — never commit it.

### Linux: chromium-family cookie decryption

Chrome, Chromium, Brave and Edge encrypt their cookie database with a key stored
in the OS keyring. To read those cookies yt-dlp needs:

```bash
pip install secretstorage
```

and the keyring named explicitly, because the CLI uppercases the value for you
but the Python API does not:

```python
COOKIES_FROM_BROWSER = "brave"
COOKIES_KEYRING = "GNOMEKEYRING"   # or "KWALLET5" / "KWALLET6"
```

Without this you get `cannot decrypt v11 cookies: no key found`, followed by
either an HTTP 400 or a misleading "members-only" error, because yt-dlp falls
back to a placeholder key and sends garbage cookies.

Firefox is not affected: its cookies can be read without a keyring.

## Known limitations

- Captions are whatever YouTube provides. Auto-generated tracks are speech
  recognition, so expect artefacts (`do n't`, mangled proper nouns) and no
  speaker labels.
- When YouTube serves a video in SABR-only mode, the format list can end up
  image-only. `ignore_no_formats_error` is set so caption writing still
  succeeds; the script never needs a media format.
- The JS solver (`ejs:github`) is fetched from GitHub on first use, so the first
  run of a gated video needs network access to GitHub.
- A URL that is not a single video (playlist, channel) is not supported:
  `noplaylist` is set.

## Tests

An offline smoke test exercises the caption parsing pipeline with a stubbed
yt-dlp, so it makes no network requests:

```bash
python tests/smoke_test.py yt_transcript.py
```

## License

MIT
