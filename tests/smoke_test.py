"""Offline smoke test: stub yt-dlp, feed a sample VTT, check the written transcript."""
import runpy
import sys
import types
from pathlib import Path

SAMPLE = """WEBVTT
Kind: captions
Language: en

00:00:00.000 --> 00:00:02.000
Hello, my name is

00:00:02.000 --> 00:00:04.000
Hello, my name is

00:00:04.000 --> 00:00:06.000
Andriy Dzhikh.

00:00:06.000 --> 00:00:08.000
I hope you are all <c>well</c>

00:00:08.000 --> 00:00:09.000
.

00:00:09.000 --> 00:00:11.000
I love old-

00:00:11.000 --> 00:00:13.000
school investors.  Yes.
"""

script = Path(sys.argv[1]).resolve()
workdir_holder = {}


class FakeYDL:
    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=False):
        outdir = Path(self.opts["outtmpl"]).parent
        path = outdir / "fakeid.en.vtt"
        path.write_text(SAMPLE, encoding="utf-8")
        return {
            "id": "fakeid",
            "title": "Fake Video: a/test",
            "webpage_url": url,
            "subtitles": {},
            "requested_subtitles": {"en": {"filepath": str(path)}},
        }


yt_dlp = types.ModuleType("yt_dlp")
yt_dlp.YoutubeDL = FakeYDL
globals_mod = types.ModuleType("yt_dlp.globals")
globals_mod.supported_remote_components = types.SimpleNamespace(value=[])
yt_dlp.globals = globals_mod
sys.modules["yt_dlp"] = yt_dlp
sys.modules["yt_dlp.globals"] = globals_mod

sys.argv = [str(script), "https://youtu.be/fakeid"]
runpy.run_path(str(script), run_name="__main__")

out = next((script.parent / "transcripts").glob("Fake Video*.txt"), None)
assert out is not None, "expected output not written"
text = out.read_text(encoding="utf-8")

print("=== written file ===")
print(text)
print("====================")

checks = {
    "duplicate cue collapsed": text.count("Hello, my name is") == 1,
    "html tag stripped": "<c>" not in text and "well" in text,
    "lone punctuation cue attached": "well." in text and "well.." not in text,
    "hyphenated line rejoined": "old-school" in text,
    "sentence whitespace fixed": " ," not in text and "  " not in text,
    "paragraphs not per-cue": len([p for p in text.split("\n\n") if p.strip()]) < 3,
    "safe filename": "/" not in out.name and ":" not in out.name,
    "solver component registered": "ejs:github" in globals_mod.supported_remote_components.value,
}
for name, ok in checks.items():
    print(f"{'PASS' if ok else 'FAIL'}  {name}")
sys.exit(0 if all(checks.values()) else 1)
