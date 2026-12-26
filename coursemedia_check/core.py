"""Read-only validation of local video and subtitle packaging."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Iterable

VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov", ".m4v", ".mkv"}
SUBTITLE_EXTENSIONS = {".vtt", ".srt"}
LANGUAGE = re.compile(r"^[a-z]{2,3}(?:-[a-z0-9]{2,8})*$", re.I)
TIMESTAMP_VTT = re.compile(r"(?:(\d{2,}):)?([0-5]\d):([0-5]\d)\.(\d{3})$")
TIMESTAMP_SRT = re.compile(r"(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})$")
TAG = re.compile(r"<[^>]*>")

@dataclass(frozen=True)
class Issue:
    level: str
    code: str
    path: str
    detail: str

@dataclass(frozen=True)
class Cue:
    start_ms: int
    end_ms: int

@dataclass
class Report:
    videos: int
    subtitles: int
    cue_count: int
    issues: list[Issue]

    def to_dict(self) -> dict:
        return {
            "videos": self.videos,
            "subtitles": self.subtitles,
            "cue_count": self.cue_count,
            "errors": sum(i.level == "error" for i in self.issues),
            "warnings": sum(i.level == "warning" for i in self.issues),
            "issues": [asdict(i) for i in self.issues],
        }

def parse_timestamp(value: str, suffix: str) -> int:
    pattern = TIMESTAMP_VTT if suffix == ".vtt" else TIMESTAMP_SRT
    match = pattern.fullmatch(value)
    if not match:
        raise ValueError("Malformed timestamp")
    hours, minutes, seconds, millis = match.groups()
    return ((int(hours or 0) * 60 + int(minutes)) * 60 + int(seconds)) * 1000 + int(millis)

def parse_subtitles(text: str, suffix: str, path: str, strict_overlap: bool = False) -> tuple[list[Cue], list[Issue]]:
    issues: list[Issue] = []
    cues: list[Cue] = []
    max_end = 0
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n[ \t]*\n+", text.strip())
    if suffix == ".vtt":
        header = blocks.pop(0).splitlines() if blocks else []
        if not header or not re.fullmatch(r"WEBVTT(?:[ \t].*)?", header[0]):
            return [], [Issue("error", "vtt_header", path, "Missing WEBVTT header")]
        if any("-->" in line for line in header[1:]):
            return [], [Issue("error", "vtt_header", path, "Missing blank line after header")]
    for block_number, block in enumerate(blocks, 1):
        lines = block.splitlines()
        if not lines or not block.strip():
            continue
        if suffix == ".vtt" and (lines[0] == "NOTE" or lines[0].startswith(("NOTE ", "NOTE\t")) or lines[0] in {"STYLE", "REGION"}):
            continue
        timing_index = 0 if "-->" in lines[0] else 1
        if suffix == ".srt" and (timing_index != 1 or not lines[0].isdigit()):
            issues.append(Issue("error", "srt_number", path, f"Block {block_number}: missing numeric cue identifier"))
        if timing_index >= len(lines) or "-->" not in lines[timing_index]:
            issues.append(Issue("error", "cue_timing", path, f"Block {block_number}: timing line missing"))
            continue
        parts = re.split(r"\s+-->\s+", lines[timing_index].strip())
        try:
            if len(parts) != 2 or not parts[1].split():
                raise ValueError
            end_parts = parts[1].split()
            if suffix == ".srt" and len(end_parts) != 1:
                raise ValueError
            start = parse_timestamp(parts[0], suffix)
            end = parse_timestamp(end_parts[0], suffix)
        except ValueError:
            issues.append(Issue("error", "timestamp", path, f"Block {block_number}: invalid timestamp"))
            continue
        if end <= start:
            issues.append(Issue("error", "cue_duration", path, f"Block {block_number}: end must follow start"))
            continue
        if not TAG.sub("", "\n".join(lines[timing_index + 1:])).strip():
            issues.append(Issue("error", "empty_cue", path, f"Block {block_number}: subtitle text missing"))
        if cues and start < cues[-1].start_ms:
            issues.append(Issue("error", "cue_order", path, f"Block {block_number}: cue starts out of order"))
        if cues and start < max_end:
            issues.append(Issue("error" if strict_overlap else "warning", "cue_overlap", path, f"Block {block_number}: overlaps an earlier cue"))
        max_end = max(max_end, end)
        cues.append(Cue(start, end))
    if not cues:
        issues.append(Issue("error", "no_cues", path, "No valid subtitle cues"))
    return cues, issues

def probe_duration_ms(path: Path) -> int:
    """Read media duration via ffprobe; no modification or network access."""
    executable = shutil.which("ffprobe")
    if not executable:
        raise RuntimeError("ffprobe not installed")
    try:
        result = subprocess.run(
            [executable, "-v", "error", "-protocol_whitelist", "file,pipe", "-show_entries", "format=duration",
             "-of", "json", str(path.resolve())],
            capture_output=True, text=True, timeout=30, check=True,
        )
        duration = float(json.loads(result.stdout)["format"]["duration"])
        if not 0 < duration < 1_000_000_000:
            raise ValueError
        return round(duration * 1000)
    except (subprocess.SubprocessError, KeyError, ValueError, TypeError, OSError) as exc:
        raise RuntimeError("Unable to read valid media duration") from exc

def validate(root: Path, languages: Iterable[str] = ("de", "ru", "en"), *,
             probe: Callable[[Path], int] | None = None,
             strict_overlap: bool = False, tolerance_ms: int = 250) -> Report:
    root = root.resolve()
    langs = tuple(dict.fromkeys(x.lower() for x in languages))
    if not root.is_dir():
        raise ValueError("Input must be an existing directory")
    if not langs or any(not LANGUAGE.fullmatch(x) for x in langs):
        raise ValueError("Use valid language tags, e.g. de, en, ru, pt-br")
    if tolerance_ms < 0:
        raise ValueError("Tolerance must be nonnegative")
    files = sorted((p for p in root.rglob("*") if p.is_file() and not p.is_symlink()), key=lambda p: p.as_posix())
    videos: dict[tuple[Path, str], list[Path]] = {}
    subtitles: list[Path] = []
    for path in files:
        suffix = path.suffix.lower()
        if suffix in VIDEO_EXTENSIONS:
            videos.setdefault((path.parent, path.stem.casefold()), []).append(path)
        elif suffix in SUBTITLE_EXTENSIONS:
            subtitles.append(path)
    issues: list[Issue] = []
    cue_count = 0
    tracks: dict[tuple[Path, str, str], list[Path]] = {}
    durations: dict[tuple[Path, str], int] = {}
    def rel(path: Path) -> str:
        return path.relative_to(root).as_posix()
    for key, group in videos.items():
        path = group[0]
        if len(group) > 1:
            issues.append(Issue("error", "duplicate_video", rel(path), "Multiple videos with the same base name"))
        if path.stat().st_size == 0:
            issues.append(Issue("error", "empty_video", rel(path), "Video file is empty"))
        elif probe and len(group) == 1:
            try:
                duration = probe(path)
                if duration <= 0:
                    raise RuntimeError("Invalid media duration")
                durations[key] = duration
            except (RuntimeError, OSError):
                issues.append(Issue("error", "media_probe", rel(path), "Media duration unavailable"))
    for path in subtitles:
        name = path.stem
        # Prefer exact video base matching, longest base first. This also handles regional language tags.
        options = [(key, name[len(key[1]) + 1:].lower()) for key in videos
                   if key[0] == path.parent and name.casefold().startswith(key[1])
                   and len(name) > len(key[1]) and name[len(key[1])] in "._-"]
        options = [(key, lang) for key, lang in options if LANGUAGE.fullmatch(lang)]
        options.sort(key=lambda pair: len(pair[0][1]), reverse=True)
        if options:
            key, lang = options[0]
            tracks.setdefault((*key, lang), []).append(path)
            if lang not in langs:
                issues.append(Issue("warning", "extra_language", rel(path), f"Language {lang} is not in required set"))
        else:
            issues.append(Issue("error", "unmatched_subtitle", rel(path), "No matching video and language suffix"))
            key = None
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (UnicodeError, OSError):
            issues.append(Issue("error", "subtitle_read", rel(path), "Cannot read valid UTF-8 subtitle"))
            continue
        cues, findings = parse_subtitles(text, path.suffix.lower(), rel(path), strict_overlap)
        cue_count += len(cues)
        issues.extend(findings)
        if key in durations and cues and max(cue.end_ms for cue in cues) > durations[key] + tolerance_ms:
            issues.append(Issue("error", "beyond_video", rel(path), "Cue exceeds video duration and tolerance"))
    for key, group in videos.items():
        for lang in langs:
            matched = tracks.get((*key, lang), [])
            if not matched:
                issues.append(Issue("error", "missing_language", rel(group[0]), f"Required language: {lang}"))
    for key, group in tracks.items():
        if len(group) > 1:
            issues.append(Issue("error", "duplicate_track", rel(group[0]), f"More than one track for {key[-1]}"))
    if not videos:
        issues.append(Issue("error", "no_videos", ".", "No supported video files found"))
    issues.sort(key=lambda i: (i.path, i.level, i.code, i.detail))
    return Report(sum(map(len, videos.values())), len(subtitles), cue_count, issues)
