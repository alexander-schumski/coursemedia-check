# CourseMedia Check

**Local quality checks for multilingual course videos.** A small, dependency-free
Python tool for course creators, training providers and video teams who want to
catch missing subtitle tracks and timing errors before uploading a lesson.

## Why this exists

When videos are offered in several languages, a missing track, invalid timestamp
or subtitle extending beyond the clip can quietly break the learning experience.
CourseMedia Check scans a folder without uploading, editing or distributing
the media. It can be used as part of a manual publication checklist or CI.

## Quick start

Requires Python 3.10 or later. Run directly from the source directory:

```sh
python -m coursemedia_check ./my-course --languages de,ru,en
python -m coursemedia_check ./my-course --languages de,en --probe --json
```

Optional: install locally using `pip install .`; then use `coursemedia-check` in
place of `python -m coursemedia_check`. The `--probe` option requires FFmpeg's
`ffprobe` tool. All other checks require only Python's standard library.

### Naming convention

Video and subtitle tracks belong in the same folder and share the same base name.
Language tags are separated by a period, underscore or hyphen:

```
my-course/
  module-01/
    lesson-01.mp4
    lesson-01.de.vtt
    lesson-01.en.srt
    lesson-01.ru.vtt
```

Use a consistent delimiter. Both WebVTT and SRT are supported; common video
extensions are MP4, MOV, M4V, WEBM and MKV. Required languages may include regional
tags, such as `pt-br`. Matching is case-insensitive.

## Checks

- Missing or duplicate language tracks and duplicate video base names.
- Unmatched subtitles, empty media files, unreadable/non-UTF-8 subtitle files.
- WebVTT header, SRT numeric cue IDs, valid cue timestamps and duration, cue text,
  ordering and overlaps (warning by default; `--strict-overlap` makes them errors).
- Optional actual video-duration check with ffprobe, allowing a configurable
  250 ms margin (`--tolerance-ms`).
- Human-readable or JSON output. Exit 0 = no errors; exit 1 = validation errors;
  exit 2 = invalid command or input. Warnings are not errors by default.

No network, account, API key or third-party service is used. It is read-only.
Reports contain relative filenames, language tags and diagnostic messages; they
omit subtitle text. Review reports before sharing because filenames may identify
private courses. Do not point the tool at untrusted media unless your local
FFmpeg installation is up to date.

## Limitations

This is a technical pre-flight checker, not a transcription or translation
quality review. It does not evaluate pronunciation, translation accuracy,
legibility, content accuracy, DE/RU/EN semantics, digital rights, actual playback,
access controls or media corruption. Some legal overlapping WebVTT cues may be
intentional. The parser covers normal timed-text blocks, not the full WebVTT
standard. Default validation does not decode video; opt into duration probing.
A human must still review course content and actual playback.

## Tests

```sh
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md). The example generator creates *synthetic*
subtitle files and placeholder video bytes outside this repository; it does not
contain real course materials. To test actual durations, use a small genuine
test video you own and `--probe`.

---

## Deutsch

CourseMedia Check prüft lokal, ob zu jedem Kursvideo die erforderlichen
Untertitelsprachen vorhanden sind und ob die Zeitangaben plausibel sind. Das
Werkzeug verändert keine Dateien und sendet nichts ins Internet.

```sh
python -m coursemedia_check ./Kursordner --languages de,ru,en --probe
```

Die Dateien müssen denselben Namen und für Untertitel ein Sprachkürzel haben
(z. B. `lektion-01.mp4`, `lektion-01.de.vtt`). Mit `--json` lässt sich ein Prüfbericht
für eigene Abläufe erzeugen. Das Werkzeug ersetzt keine Sicht-, Hör-, Übersetzungs-
oder Zugriffsschutzprüfung. Geschützte Kursinhalte und personenbezogene Daten
gehören **nicht** in ein öffentliches Repository.

**License:** MIT (see [LICENSE](LICENSE)). This license covers the software only,
not third-party or commercial course media.
