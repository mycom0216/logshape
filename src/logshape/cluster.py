"""템플릿별로 묶어 건수, 최초/최종 시각, 급증 구간, 대표 예시를 계산한다."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .parser import LEVELS, Record
from .template import normalize

MIN_SPIKE_COUNT = 5     # 분당 최소 건수
SPIKE_FACTOR = 3.0      # 구간 평균(분당)의 몇 배 이상이면 급증으로 볼지


@dataclass
class Spike:
    start: datetime
    end: datetime      # 해당 분의 시작 시각(포함)
    total: int
    peak: int


@dataclass
class Pattern:
    template: str
    count: int = 0
    first: datetime | None = None
    last: datetime | None = None
    example: str = ""
    levels: Counter = field(default_factory=Counter)
    per_minute: Counter = field(default_factory=Counter)
    spikes: list[Spike] = field(default_factory=list)


@dataclass
class Summary:
    total_records: int
    selected_records: int
    skipped_lines: int
    min_level: str
    patterns: list[Pattern]
    distinct_patterns: int


def _minute(ts: datetime) -> datetime:
    return ts.replace(second=0, microsecond=0)


def find_spikes(per_minute: Counter, span_minutes: int | None = None) -> list[Spike]:
    """분당 건수가 기준 평균의 SPIKE_FACTOR배 이상이고 MIN_SPIKE_COUNT 이상인 분을 연속 구간으로 묶는다.

    기준 평균 = 건수 / span_minutes. span_minutes는 로그 전체의 시간 범위(분)로 넘기는 것이 기본 용도다.
    그래야 장애 시간대에만 나타난 패턴이 자기 자신의 짧은 구간 대비로 묻히지 않는다.
    생략하면 이 패턴의 첫~끝 분(빈 분 포함)을 쓴다.
    """
    if not per_minute:
        return []
    if span_minutes is None:
        first, last = min(per_minute), max(per_minute)
        span_minutes = int((last - first).total_seconds() // 60) + 1
    # 발생한 분만 세면 빈 시간대를 놓치므로 분모는 전체 관측 범위(빈 분 포함)다. 범위가 0이어도 0으로 나누지 않는다.
    mean = sum(per_minute.values()) / max(span_minutes, 1)
    threshold = max(MIN_SPIKE_COUNT, SPIKE_FACTOR * mean)
    hot = sorted(m for m, c in per_minute.items() if c >= threshold)
    spikes: list[Spike] = []
    for m in hot:
        c = per_minute[m]
        # 기준을 넘긴 분이 연속할 때만 같은 급증으로 합친다. 사이에 한 분이라도 비면 새 구간이다.
        if spikes and m - spikes[-1].end == timedelta(minutes=1):
            s = spikes[-1]
            s.end, s.total, s.peak = m, s.total + c, max(s.peak, c)
        else:
            spikes.append(Spike(m, m, c, c))
    return spikes


def summarize(records: list[Record], skipped_lines: int = 0,
              min_level: str = "ERROR", top: int = 10) -> Summary:
    threshold = LEVELS[min_level]
    groups: dict[str, Pattern] = {}
    selected = 0
    for r in records:
        if LEVELS[r.level] < threshold:
            continue
        selected += 1
        key = normalize(r.message)
        p = groups.get(key)
        if p is None:
            p = groups[key] = Pattern(template=key, example=r.message)
        p.count += 1
        p.levels[r.level] += 1
        # 시각이 없는 JSON 레코드도 패턴의 발생 건수와 대표 예시에는 포함된다. 시간 범위와 분당 급증 계산에서만 제외한다.
        if r.ts is not None:
            if p.first is None or r.ts < p.first:
                p.first = r.ts
            if p.last is None or r.ts > p.last:
                p.last = r.ts
            p.per_minute[_minute(r.ts)] += 1
    # 건수가 같으면 템플릿 정렬로 출력 순서를 고정한다. 최종 상위 N개 제한과 전체 고유 패턴 수는 별개다.
    ordered = sorted(groups.values(), key=lambda p: (-p.count, p.template))
    stamps = [r.ts for r in records if r.ts is not None]
    span = None
    if stamps:
        span = int((_minute(max(stamps)) - _minute(min(stamps))).total_seconds() // 60) + 1
    for p in ordered:
        p.spikes = find_spikes(p.per_minute, span)
    return Summary(len(records), selected, skipped_lines, min_level, ordered[:top], len(groups))
