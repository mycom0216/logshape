"""Summary를 마크다운 또는 JSON으로 출력한다."""
from __future__ import annotations

import json
from datetime import datetime

from .cluster import Pattern, Summary


def _iso(ts: datetime | None) -> str | None:
    return ts.isoformat() if ts else None


def _hm(ts: datetime | None) -> str:
    return ts.strftime("%Y-%m-%d %H:%M") if ts else "-"


# Counter와 datetime을 일반 JSON 값으로 바꾼다. ISO 시각이나 null을 쓰므로 출력 소비자가 Python 객체를 알 필요가 없다.
def _pattern_dict(p: Pattern) -> dict:
    return {
        "template": p.template,
        "count": p.count,
        "levels": dict(p.levels),
        "first": _iso(p.first),
        "last": _iso(p.last),
        "example": p.example,
        "spikes": [
            {"start": _iso(s.start), "end": _iso(s.end), "total": s.total, "peak_per_minute": s.peak}
            for s in p.spikes
        ],
    }


def to_dict(s: Summary) -> dict:
    return {
        "total_records": s.total_records,
        "selected_records": s.selected_records,
        "skipped_lines": s.skipped_lines,
        "min_level": s.min_level,
        "distinct_patterns": s.distinct_patterns,
        "patterns": [_pattern_dict(p) for p in s.patterns],
    }


def render_json(s: Summary) -> str:
    return json.dumps(to_dict(s), ensure_ascii=False, indent=2)


# 로그 원문 속 세로줄이 표를 가르거나 백틱이 인라인 코드 블록을 닫지 않도록 출력에서만 치환한다.
def _esc(text: str) -> str:
    return text.replace("|", "\\|").replace("`", "'")


def render_md(s: Summary) -> str:
    lines = [
        "# LogShape 리포트",
        "",
        f"- 파싱된 레코드: {s.total_records}건 (해석 못 한 줄 {s.skipped_lines}줄)",
        f"- {s.min_level} 이상: {s.selected_records}건 → 고유 패턴 {s.distinct_patterns}개",
        "",
    ]
    if not s.patterns:
        lines.append("해당 레벨의 로그가 없습니다.")
        return "\n".join(lines) + "\n"
    lines += ["| # | 건수 | 패턴 | 최초 | 최종 | 급증 |", "|---|---|---|---|---|---|"]
    for i, p in enumerate(s.patterns, 1):
        spike = "<br>".join(
            f"{_hm(sp.start)}~{sp.end.strftime('%H:%M')} ({sp.total}건, 최대 {sp.peak}/분)" for sp in p.spikes
        ) or "-"
        lines.append(f"| {i} | {p.count} | `{_esc(p.template)}` | {_hm(p.first)} | {_hm(p.last)} | {spike} |")
    lines += ["", "## 대표 예시", ""]
    for i, p in enumerate(s.patterns, 1):
        lines.append(f"{i}. `{_esc(p.example)}`")
    return "\n".join(lines) + "\n"
