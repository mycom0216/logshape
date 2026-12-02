"""가짜 샘플 로그 3개를 결정적으로 생성한다. 실행: python samples/make_samples.py"""
import json
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parent
rnd = random.Random(42)


def uid() -> str:
    return str(uuid.UUID(int=rnd.getrandbits(128), version=4))


def ip() -> str:
    return f"10.0.{rnd.randint(1, 9)}.{rnd.randint(2, 250)}"


# 1) app.log: 텍스트 로그, 10:12~10:14 DB 타임아웃 급증, 스택트레이스 줄 포함
start = datetime(2026, 12, 1, 10, 0, 0)
lines = []
for sec in range(0, 30 * 60, 7):
    t = start + timedelta(seconds=sec)
    stamp = t.strftime("%Y-%m-%d %H:%M:%S") + f",{rnd.randint(0, 999):03d}"
    lines.append(f"{stamp} INFO  order-service request ok path=/api/orders/{rnd.randint(1000, 9999)} took={rnd.randint(8, 90)}ms")
    if rnd.random() < 0.05:
        lines.append(f"{stamp} WARN  slow query took {rnd.randint(900, 2500)}ms")
    if rnd.random() < 0.03:
        lines.append(f"{stamp} ERROR Payment declined for order {rnd.randint(10000, 99999)} user={uid()}")
    if rnd.random() < 0.02:
        lines.append(f"{stamp} ERROR NullPointerException at OrderMapper.map line {rnd.randint(40, 60)}")
        lines.append("    at com.example.order.OrderMapper.map(OrderMapper.java:48)")
        lines.append("    at com.example.order.OrderService.create(OrderService.java:112)")
    if 12 * 60 <= sec < 15 * 60 and rnd.random() < 0.9:
        for _ in range(rnd.randint(1, 3)):
            lines.append(f"{stamp} ERROR DB connection timeout after 3000ms host={ip()}:5432")
(OUT / "app.log").write_text("\n".join(lines) + "\n", encoding="utf-8")

# 2) api.jsonl: JSON line, 20:40~20:41 502 급증 + epoch 밀리초 타임스탬프 혼합
base = datetime(2026, 12, 1, 20, 30, 0, tzinfo=timezone.utc)
rows = []
for sec in range(0, 20 * 60, 5):
    t = base + timedelta(seconds=sec)
    ts = t.isoformat().replace("+00:00", "Z")
    rows.append({"ts": ts, "level": "info", "msg": "request handled", "route": "/v1/items", "ms": rnd.randint(5, 80)})
    if rnd.random() < 0.04:
        rows.append({"ts": ts, "level": "error", "msg": f"upstream 429 rate limited client={ip()}"})
    if 10 * 60 <= sec < 12 * 60:
        for _ in range(rnd.randint(1, 2)):
            ms = int(t.timestamp() * 1000) + rnd.randint(0, 999)
            rows.append({"time": ms, "level": "ERROR", "msg": "upstream returned 502",
                         "error": f"bad gateway from http://inventory.internal/v1/stock/{rnd.randint(100, 999)}"})
(OUT / "api.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")

# 3) mixed.log: 대괄호 형식, 타임존 포함 ISO, WARNING/CRITICAL 별칭 혼합
base = datetime(2026, 12, 2, 3, 0, 0)
lines = []
for sec in range(0, 10 * 60, 11):
    t = base + timedelta(seconds=sec)
    lines.append(f"[{t.strftime('%Y-%m-%d %H:%M:%S')}] [INFO] batch heartbeat seq={sec}")
    if rnd.random() < 0.15:
        lines.append(f"[{t.strftime('%Y-%m-%d %H:%M:%S')}] [WARNING] disk usage {rnd.randint(81, 94)}% on /var/lib/data")
    if rnd.random() < 0.08:
        lines.append(f"{t.strftime('%Y-%m-%dT%H:%M:%S')}+09:00 ERROR failed to read file C:\\data\\import\\batch_{rnd.randint(1, 40)}.csv")
    if rnd.random() < 0.02:
        lines.append(f"[{t.strftime('%Y-%m-%d %H:%M:%S')}] [CRITICAL] out of memory pid={rnd.randint(1000, 9999)} addr=0x{rnd.getrandbits(32):08x}")
lines.append("this line is garbage and should be skipped")
(OUT / "mixed.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("samples written:", [p.name for p in OUT.glob("*.log")] + ["api.jsonl"])
