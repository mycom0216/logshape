"""로그 한 줄을 Record로 파싱한다. 텍스트 로그와 JSON line을 지원한다."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

LEVELS = {"TRACE": 0, "DEBUG": 1, "INFO": 2, "WARN": 3, "ERROR": 4, "FATAL": 5}
_ALIAS = {"WARNING": "WARN", "CRITICAL": "FATAL", "ERR": "ERROR", "SEVERE": "ERROR"}

_TEXT = re.compile(
    r"^\[?(?P<ts>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?)\]?"
    r"\s+\[?(?P<lvl>[A-Za-z]+)\]?\s*[:\-]?\s*(?P<msg>.*)$"
)
_FRAC = re.compile(r"(\.\d+)")
_TZ_NOCOLON = re.compile(r"([+-]\d{2})(\d{2})$")


@dataclass(frozen=True)
class Record:
    ts: datetime | None
    level: str
    message: str


def normalize_level(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    up = raw.strip().upper()
    up = _ALIAS.get(up, up)
    return up if up in LEVELS else None


def parse_ts(value: object) -> datetime | None:
    """ISO 문자열 또는 epoch(초/밀리초)를 UTC aware datetime으로. 타임존 없으면 UTC로 간주."""
    # bool은 int의 하위 타입이므로 먼저 거른다. true를 epoch 1초로 잘못 해석하지 않는다.
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        sec = value / 1000 if value > 1e11 else value
        try:
            return datetime.fromtimestamp(sec, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str):
        return None
    s = value.strip().replace(",", ".")
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    s = s.replace(" ", "T", 1)
    # 입력 레코드마다 소수 초 자릿수가 달라도 같은 정밀도로 파싱한다. 6자리 미만은 오른쪽을 0으로 채운다.
    s = _FRAC.sub(lambda m: (m.group(1) + "000000")[:7], s, count=1)
    s = _TZ_NOCOLON.sub(r"\1:\2", s) if re.search(r"T.*[+-]\d{4}$", s) else s
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _first(d: dict, keys: tuple[str, ...]):
    for k in keys:
        if k in d:
            return d[k]
    return None


def _parse_json(line: str) -> Record | None:
    try:
        obj = json.loads(line)
    except ValueError:
        return None
    if not isinstance(obj, dict):
        return None
    # 같은 의미의 키가 여러 이름으로 들어올 수 있다. 첫 번째로 존재하는 키를 선택하고 필수 값의 타입을 검사한다.
    level = normalize_level(_first(obj, ("level", "severity", "lvl", "levelname")))
    msg = _first(obj, ("msg", "message", "event"))
    if level is None or not isinstance(msg, str):
        return None
    err = obj.get("error")
    if isinstance(err, str) and err:
        msg = f"{msg}: {err}"
    return Record(parse_ts(_first(obj, ("ts", "time", "timestamp", "@timestamp"))), level, msg)


def parse_line(line: str) -> Record | None:
    line = line.strip()
    if not line:
        return None
    # 입력이 JSON 객체처럼 시작하면 JSON 파서에게만 맡긴다. 이 경로의 시각은 없어도 되지만 텍스트 경로는 해석 가능한 시각이 필요하다.
    if line.startswith("{"):
        return _parse_json(line)
    m = _TEXT.match(line)
    if not m:
        return None
    level = normalize_level(m.group("lvl"))
    ts = parse_ts(m.group("ts"))
    if level is None or ts is None:
        return None
    return Record(ts, level, m.group("msg").strip())


def parse_lines(lines: Iterable[str]) -> tuple[list[Record], int]:
    """(레코드 목록, 해석하지 못해 건너뛴 비어있지 않은 줄 수). 스택트레이스 줄도 skipped에 포함된다."""
    records: list[Record] = []
    skipped = 0
    for line in lines:
        if not line.strip():
            continue
        rec = parse_line(line)
        if rec is None:
            skipped += 1
        else:
            records.append(rec)
    return records, skipped
