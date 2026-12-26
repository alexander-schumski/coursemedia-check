import argparse
import json
from pathlib import Path

from . import __version__
from .core import probe_duration_ms, validate

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check multilingual course video packages locally.")
    parser.add_argument("folder", type=Path, help="Folder containing video and subtitle files")
    parser.add_argument("--languages", default="de,ru,en", help="Comma-separated required language tags")
    parser.add_argument("--probe", action="store_true", help="Use ffprobe to check actual media duration")
    parser.add_argument("--strict-overlap", action="store_true", help="Treat overlapping cues as errors")
    parser.add_argument("--tolerance-ms", type=int, default=250, help="Tolerance for cues beyond video duration")
    parser.add_argument("--json", action="store_true", help="Print structured JSON instead of text")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        report = validate(args.folder, [item.strip() for item in args.languages.split(",")],
                          probe=probe_duration_ms if args.probe else None,
                          strict_overlap=args.strict_overlap, tolerance_ms=args.tolerance_ms)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    result = report.to_dict()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Videos: {report.videos} | Subtitle tracks: {report.subtitles} | Cues: {report.cue_count}")
        print(f"Errors: {result['errors']} | Warnings: {result['warnings']}")
        for issue in report.issues:
            print(f"{issue.level.upper():7} {issue.code:18} {issue.path}: {issue.detail}")
    return 1 if result["errors"] else 0
