from __future__ import annotations

import argparse
import sys

from .cluster import summarize
from .parser import LEVELS, parse_lines
from .report import render_json, render_md


def _read(paths: list[str]) -> list[str]:
    lines: list[str] = []
    for p in paths:
        # 파일 외에 파이프로 넘긴 로그도 같게 처리한다. 현재 구현은 입력을 모두 메모리에 모은 뒤 파싱하는 일괄 처리다.
        if p == "-":
            lines.extend(sys.stdin.read().splitlines())
        else:
            with open(p, encoding="utf-8", errors="replace") as f:
                lines.extend(f.read().splitlines())
    return lines


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="logshape")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("summarize", help="로그 파일을 에러 패턴으로 묶어 요약")
    s.add_argument("files", nargs="+", help="로그 파일 경로 (- 는 표준입력)")
    s.add_argument("--top", type=int, default=10)
    s.add_argument("--format", choices=["md", "json"], default="md")
    s.add_argument("--min-level", choices=sorted(LEVELS, key=LEVELS.get), default="ERROR")
    args = ap.parse_args(argv)
    if args.top < 1:
        ap.error("--top 은 1 이상이어야 합니다")
    try:
        lines = _read(args.files)
    except OSError as e:
        print(f"파일을 읽을 수 없습니다: {e}", file=sys.stderr)
        return 2
    # CLI는 입출력과 종료 코드만 맡는다. 파싱·그룹 집계·렌더링을 나누어 각 단계의 테스트를 독립적으로 작성할 수 있다.
    records, skipped = parse_lines(lines)
    summary = summarize(records, skipped, args.min_level, args.top)
    sys.stdout.write(render_json(summary) if args.format == "json" else render_md(summary))
    if args.format == "json":
        sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
