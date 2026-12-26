"""Generate fictional fixtures for a local smoke test; not playable media."""
import argparse
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("directory", type=Path)
args = p.parse_args()
args.directory.mkdir(parents=True, exist_ok=True)
files = {"lesson-01.mp4": b"synthetic placeholder, not a video"}
for lang, text in {"de":"Willkommen zum Beispiel.", "ru":"Добро пожаловать в пример.", "en":"Welcome to the example."}.items():
    files[f"lesson-01.{lang}.vtt"] = f"WEBVTT\n\n00:00:00.000 --> 00:00:03.000\n{text}\n".encode()
if any((args.directory / name).exists() for name in files):
    raise SystemExit("Existing example file found; choose an empty directory")
for name, data in files.items():
    (args.directory / name).write_bytes(data)
print(f"Generated {len(files)} synthetic example files in {args.directory}; run without --probe.")
