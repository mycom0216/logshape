import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from logshape.cli import main
from logshape.cluster import find_spikes, summarize
from logshape.parser import parse_line, parse_lines, parse_ts
from logshape.template import normalize

SAMPLES = ROOT / "samples"
UTC = timezone.utc


class TestTemplate(unittest.TestCase):
    def test_numbers_and_units(self):
        self.assertEqual(normalize("timeout after 3000ms retry 3"), "timeout after <N>ms retry <N>")

    def test_uuid_ip_hex(self):
        m = "user=3f2b8a1e-1c2d-4e5f-8a9b-0c1d2e3f4a5b ip=10.0.3.7:5432 addr=0xdeadbeef"
        self.assertEqual(normalize(m), "user=<UUID> ip=<IP> addr=<HEX>")

    def test_path_and_url(self):
        self.assertEqual(normalize("open /var/log/app/a-1.log failed"), "open <PATH> failed")
        self.assertEqual(normalize("GET https://x.io/a?b=1 502"), "GET <URL> <N>")
        self.assertEqual(normalize(r"read C:\data\in\b_3.csv"), "read <PATH>")

    def test_word_digits_untouched(self):
        self.assertEqual(normalize("oauth2 token v3x"), "oauth2 token v3x")

    def test_same_template_for_different_values(self):
        a = normalize("DB connection timeout after 3000ms host=10.0.1.5:5432")
        b = normalize("DB connection timeout after 2500ms host=10.0.9.77:5432")
        self.assertEqual(a, b)


class TestParser(unittest.TestCase):
    def test_text_formats(self):
        r1 = parse_line("2026-12-01 10:00:01,123 ERROR boom 7")
        r2 = parse_line("[2026-12-01 10:00:01] [WARNING] disk 91%")
        r3 = parse_line("2026-12-01T10:00:01+0900 CRITICAL oom")
        self.assertEqual((r1.level, r1.message), ("ERROR", "boom 7"))
        self.assertEqual(r2.level, "WARN")
        self.assertEqual(r3.level, "FATAL")
        self.assertEqual(r3.ts.utcoffset(), timedelta(hours=9))

    def test_json_and_epoch(self):
        r = parse_line('{"time": 1764583200000, "level": "error", "msg": "bad", "error": "gw"}')
        self.assertEqual(r.message, "bad: gw")
        self.assertEqual(r.ts, datetime(2025, 12, 1, 10, 0, tzinfo=UTC))

    def test_garbage_and_stack_lines_skipped(self):
        recs, skipped = parse_lines([
            "2026-12-01 10:00:00 ERROR x",
            "    at com.example.Foo.bar(Foo.java:1)",
            "",
            "garbage",
            '{"level": "nope", "msg": "x"}',
        ])
        self.assertEqual(len(recs), 1)
        self.assertEqual(skipped, 3)

    def test_naive_ts_is_utc(self):
        self.assertEqual(parse_ts("2026-12-01 10:00:00").tzinfo, UTC)
        self.assertIsNone(parse_ts("not a date"))


class TestCluster(unittest.TestCase):
    def _rec(self, lines):
        return parse_lines(lines)

    def test_groups_by_template_and_counts(self):
        recs, sk = self._rec([
            "2026-12-01 10:00:00 ERROR fail user 1",
            "2026-12-01 10:00:05 ERROR fail user 2",
            "2026-12-01 10:01:00 ERROR other thing",
            "2026-12-01 10:01:00 INFO ignored",
        ])
        s = summarize(recs, sk)
        self.assertEqual(s.selected_records, 3)
        self.assertEqual(s.distinct_patterns, 2)
        self.assertEqual(s.patterns[0].template, "fail user <N>")
        self.assertEqual(s.patterns[0].count, 2)
        self.assertEqual(s.patterns[0].example, "fail user 1")

    def test_min_level_and_top(self):
        recs, _ = self._rec([
            "2026-12-01 10:00:00 WARN w",
            "2026-12-01 10:00:00 ERROR a",
            "2026-12-01 10:00:00 ERROR b",
        ])
        self.assertEqual(summarize(recs, min_level="WARN").selected_records, 3)
        self.assertEqual(len(summarize(recs, top=1).patterns), 1)

    def test_spike_detected_and_merged(self):
        from collections import Counter
        base = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
        pm = Counter({base + timedelta(minutes=m): 1 for m in range(0, 30)})
        pm[base + timedelta(minutes=10)] = 12
        pm[base + timedelta(minutes=11)] = 9
        spikes = find_spikes(pm)
        self.assertEqual(len(spikes), 1)
        self.assertEqual((spikes[0].peak, spikes[0].total), (12, 21))

    # 특정 패턴이 나타난 구간만 분모로 삼으면 항상 바쁜 패턴처럼 보인다. 전체 로그 시간대를 기준으로 순간 집중을 구분한다.
    def test_burst_only_pattern_is_spike_against_whole_log_span(self):
        # 패턴이 6분 동안만 분당 8건 나왔다. 자기 구간만 보면 평탄하지만 60분 로그 전체로 보면 급증이다.
        from collections import Counter
        base = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
        pm = Counter({base + timedelta(minutes=m): 8 for m in range(20, 26)})
        self.assertEqual(find_spikes(pm), [])
        spikes = find_spikes(pm, span_minutes=60)
        self.assertEqual(len(spikes), 1)
        self.assertEqual(spikes[0].total, 48)

    def test_no_spike_when_flat(self):
        from collections import Counter
        base = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
        self.assertEqual(find_spikes(Counter({base + timedelta(minutes=m): 4 for m in range(20)})), [])


class TestCliAndSamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (SAMPLES / "app.log").exists():
            raise unittest.SkipTest("samples missing; run samples/make_samples.py")

    def _run(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(list(args))
        return code, buf.getvalue()

    def test_app_log_finds_db_timeout_spike(self):
        code, out = self._run("summarize", str(SAMPLES / "app.log"), "--format", "json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        top = data["patterns"][0]
        self.assertEqual(top["template"], "DB connection timeout after <N>ms host=<IP>")
        self.assertTrue(top["spikes"])
        self.assertTrue(top["spikes"][0]["start"].startswith("2026-12-01T10:1"))
        self.assertGreater(data["skipped_lines"], 0)  # 스택트레이스 줄

    def test_api_jsonl_mixed_timestamps(self):
        _, out = self._run("summarize", str(SAMPLES / "api.jsonl"), "--format", "json")
        top = json.loads(out)["patterns"][0]
        self.assertTrue(top["template"].startswith("upstream returned <N>: bad gateway from <URL>"))
        self.assertTrue(top["spikes"])

    def test_mixed_log_levels_and_garbage(self):
        _, out = self._run("summarize", str(SAMPLES / "mixed.log"), "--format", "json", "--min-level", "WARN")
        data = json.loads(out)
        self.assertEqual(data["skipped_lines"], 1)
        levels = {lv for p in data["patterns"] for lv in p["levels"]}
        self.assertTrue({"WARN", "ERROR"} <= levels)

    def test_markdown_output(self):
        code, out = self._run("summarize", str(SAMPLES / "app.log"), "--top", "3")
        self.assertEqual(code, 0)
        self.assertIn("# LogShape 리포트", out)
        self.assertIn("| 건수 |", out)

    def test_missing_file_exit_code(self):
        buf = io.StringIO()
        old = sys.stderr
        sys.stderr = buf
        try:
            code, _ = self._run("summarize", str(SAMPLES / "nope.log"))
        finally:
            sys.stderr = old
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
