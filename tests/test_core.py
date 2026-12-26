import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from coursemedia_check.core import parse_subtitles, parse_timestamp, validate

VTT = "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nHello\n"
SRT = "1\n00:00:00,000 --> 00:00:02,000\nHello\n"

class SubtitleTests(unittest.TestCase):
    def codes(self, text, suffix=".vtt", **kw):
        return {x.code: x.level for x in parse_subtitles(text, suffix, "test" + suffix, **kw)[1]}
    def test_vtt(self):
        cues, issues = parse_subtitles(VTT, ".vtt", "ok.vtt")
        self.assertEqual([(c.start_ms, c.end_ms) for c in cues], [(0, 2000)])
        self.assertEqual(issues, [])
    def test_srt(self):
        self.assertEqual(self.codes(SRT, ".srt"), {})
    def test_short_timestamp(self):
        self.assertEqual(parse_timestamp("02:03.456", ".vtt"), 123456)
    def test_long_timestamp(self):
        self.assertEqual(parse_timestamp("12:03:04,005", ".srt"), 43384005)
    def test_bom_crlf(self):
        self.assertEqual(self.codes("\ufeff" + VTT.replace("\n","\r\n")), {})
    def test_vtt_settings_id_note_style(self):
        data = "WEBVTT - sample\n\nNOTE comment\nnot a cue\n\nSTYLE\n::cue {color:white;}\n\ncue-a\n00:02.000 --> 00:03.000 align:start\n<b>Test</b>\n"
        self.assertEqual(self.codes(data), {})
    def test_header_missing(self):
        self.assertIn("vtt_header", self.codes(VTT[8:]))
    def test_header_blank_missing(self):
        self.assertIn("vtt_header", self.codes(VTT.replace("WEBVTT\n\n","WEBVTT\n")))
    def test_invalid_timestamp(self):
        self.assertIn("timestamp", self.codes(VTT.replace("00:00:02.000","00:00:62.000")))
    def test_end_before_start(self):
        self.assertIn("cue_duration", self.codes(VTT.replace("00:00:02.000","00:00:00.000")))
    def test_empty_text(self):
        self.assertIn("empty_cue", self.codes(VTT.replace("Hello", "<b></b>")))
    def test_empty_track(self):
        self.assertIn("no_cues", self.codes("WEBVTT\n\n"))
    def test_srt_number(self):
        self.assertIn("srt_number", self.codes(SRT.replace("1\n","bad\n"), ".srt"))
    def test_overlap_warning_and_strict(self):
        data = VTT + "\n00:00:01.000 --> 00:00:03.000\nOverlap\n"
        self.assertEqual(self.codes(data)["cue_overlap"], "warning")
        self.assertEqual(self.codes(data, strict_overlap=True)["cue_overlap"], "error")
    def test_nested_overlap(self):
        data = "WEBVTT\n\n00:00:00.000 --> 00:00:10.000\nFirst\n\n00:00:01.000 --> 00:00:02.000\nSecond\n\n00:00:03.000 --> 00:00:04.000\nThird\n"
        self.assertEqual(sum(i.code == "cue_overlap" for i in parse_subtitles(data, ".vtt", "x")[1]), 2)
    def test_order(self):
        data = VTT.replace("00:00:00.000","00:00:01.000") + "\n00:00:00.000 --> 00:00:01.000\nOut of order\n"
        self.assertIn("cue_order", self.codes(data))
    def test_srt_wrong_decimal(self):
        self.assertIn("timestamp", self.codes(SRT.replace(",", "."), ".srt"))
    def test_missing_timing(self):
        self.assertIn("cue_timing", self.codes("WEBVTT\n\nrandom\ntext\n"))

class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
    def file(self, name, data=b"fake"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data.encode() if isinstance(data, str) else data)
        return path
    def good(self, subdir=""):
        prefix = subdir + "/" if subdir else ""
        self.file(prefix + "lesson.mp4")
        self.file(prefix + "lesson.de.vtt", VTT)
        self.file(prefix + "lesson_ru.srt", SRT)
        self.file(prefix + "lesson-en.vtt", VTT)
    def codes(self, **kw):
        return [i.code for i in validate(self.root, **kw).issues]
    def test_valid(self):
        self.good()
        r = validate(self.root)
        self.assertEqual((r.videos, r.subtitles, r.cue_count, r.issues), (1, 3, 3, []))
    def test_nested(self):
        self.good("one")
        self.good("two")
        self.assertEqual(validate(self.root).videos, 2)
        self.assertEqual(self.codes(), [])
    def test_missing_languages(self):
        self.file("lesson.mp4")
        self.assertEqual(self.codes().count("missing_language"), 3)
    def test_duplicate_track(self):
        self.good()
        self.file("lesson-de.srt", SRT)
        self.assertIn("duplicate_track", self.codes())
    def test_duplicate_video(self):
        self.good()
        self.file("lesson.mov")
        self.assertIn("duplicate_video", self.codes())
    def test_unmatched(self):
        self.good()
        self.file("not-present.de.vtt", VTT)
        self.assertIn("unmatched_subtitle", self.codes())
    def test_extra_language(self):
        self.good()
        self.file("lesson.fr.vtt", VTT)
        self.assertIn("extra_language", self.codes())
    def test_empty_video(self):
        self.good()
        self.file("lesson.mp4", b"")
        self.assertIn("empty_video", self.codes())
    def test_bad_encoding(self):
        self.good()
        self.file("lesson.de.vtt", b"\xff\xfe")
        self.assertIn("subtitle_read", self.codes())
    def test_no_videos(self):
        self.assertIn("no_videos", self.codes())
    def test_duration_exceeded(self):
        self.good()
        self.assertEqual(self.codes(probe=lambda _: 1000).count("beyond_video"), 3)
    def test_duration_tolerance(self):
        self.good()
        self.assertEqual(self.codes(probe=lambda _: 1850), [])
        self.assertIn("beyond_video", self.codes(probe=lambda _: 1850, tolerance_ms=0))
    def test_probe_failure(self):
        self.good()
        def bad(_): raise RuntimeError("no")
        self.assertIn("media_probe", self.codes(probe=bad))
    def test_regional_tag(self):
        self.file("lesson-01.mp4")
        self.file("lesson-01-pt-br.vtt", VTT)
        self.assertEqual(self.codes(languages=["pt-BR"]), [])
    def test_case_insensitive(self):
        self.file("Lesson.MP4")
        self.file("lesson.DE.VTT", VTT)
        self.assertEqual(self.codes(languages=["de"]), [])
    def test_longest_video_match(self):
        self.file("lesson.mp4")
        self.file("lesson-part.mp4")
        self.file("lesson.de.vtt", VTT)
        self.file("lesson-part.de.vtt", VTT)
        self.assertEqual(self.codes(languages=["de"]), [])
    def test_no_text_in_report(self):
        self.good()
        report = json.dumps(validate(self.root).to_dict())
        self.assertNotIn("Hello", report)
        self.assertNotIn(str(self.root), report)
    def test_read_only(self):
        self.good()
        before = {p.name:p.read_bytes() for p in self.root.iterdir()}
        validate(self.root)
        self.assertEqual(before, {p.name:p.read_bytes() for p in self.root.iterdir()})
    def test_no_symlink_files(self):
        self.good()
        (self.root/"secret.vtt").symlink_to(self.root/"lesson.de.vtt")
        self.assertEqual(self.codes(), [])
    def test_cli_valid_and_bad(self):
        self.good()
        cmd = [sys.executable, "-m", "coursemedia_check", str(self.root), "--json"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["errors"], 0)
        (self.root/"lesson.de.vtt").unlink()
        result = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["errors"], 1)
    def test_invalid_languages(self):
        with self.assertRaises(ValueError):
            validate(self.root, [""])
    def test_negative_tolerance(self):
        with self.assertRaises(ValueError):
            validate(self.root, tolerance_ms=-1)

if __name__ == "__main__":
    unittest.main()
