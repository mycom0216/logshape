"""메시지의 가변 값(URL/경로/UUID/IP/16진수/숫자)을 토큰으로 치환해 템플릿을 만든다."""
from __future__ import annotations

import re

MAX_LEN = 200

# 순서가 중요하다: 경로가 UUID/숫자를 통째로 삼키도록 경로를 먼저, 숫자는 마지막에 처리한다.
_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"https?://[^\s'\")\]]+"), "<URL>"),
    (re.compile(r"(?<![\w<>])(?:[A-Za-z]:\\|/)(?:[\w.\-@]+[/\\])*[\w.\-@]+"), "<PATH>"),
    (re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"), "<UUID>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<IP>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b|\b[0-9a-fA-F]{16,}\b"), "<HEX>"),
    (re.compile(r"(?<![\w<.])-?\d+(?:\.\d+)?(?=(?:ms|s|m|h|kb|mb|gb|KB|MB|GB|%)?(?![\w>]))"), "<N>"),
]
_WS = re.compile(r"\s+")


# 메시지의 가변값을 정규화하면 형식이 같은 로그를 하나의 그룹으로 비교할 수 있습니다.
# 정규화를 너무 넓게 잡으면 서로 다른 에러까지 합쳐지므로 대표 사례와 오분류 사례를 함께 테스트하세요.
def normalize(message: str) -> str:
    out = message
    for pattern, token in _RULES:
        out = pattern.sub(token, out)
    # 가변 값을 가린 뒤 연속 공백을 한 칸으로 통일한다. 길이 제한은 원문 보존과 별개이며 집계 키에도 적용된다.
    out = _WS.sub(" ", out).strip()
    if len(out) > MAX_LEN:
        out = out[: MAX_LEN - 1] + "…"
    return out
