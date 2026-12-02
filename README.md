# LogShape

앱 로그에서 에러를 **패턴(템플릿)별로 묶어** 건수, 최초/최종 시각, 급증 구간, 대표 예시를 요약합니다. Python 표준 라이브러리만 사용합니다.

```
2026-12-01 10:12:03 ERROR DB connection timeout after 3000ms host=10.0.1.90:5432
2026-12-01 10:12:05 ERROR DB connection timeout after 2999ms host=10.0.4.12:5432
        ↓ 숫자·IP 치환
DB connection timeout after <N>ms host=<IP>   (54건, 10:12~10:14 급증, 최대 21/분)
```

## 실행
```powershell
cd logshape
$env:PYTHONPATH = "src"
python -m logshape summarize samples/app.log --top 10
python -m logshape summarize samples/api.jsonl --format json
python -m logshape summarize samples/mixed.log --min-level WARN
python -I -m unittest discover -s tests
python samples/make_samples.py     # 샘플 재생성 (결정적)
```

| 옵션 | 설명 |
|---|---|
| `files` | 로그 파일 여러 개 (`-`는 표준입력) |
| `--top N` | 상위 N개 패턴 (기본 10) |
| `--format md\|json` | 출력 형식 (기본 md) |
| `--min-level` | TRACE/DEBUG/INFO/WARN/ERROR/FATAL 이상만 (기본 ERROR) |

종료 코드: 0 정상, 2 파일을 읽을 수 없음.

## 지원 입력
- 텍스트: `2026-12-01 10:00:01,123 ERROR msg`, `[2026-12-01 10:00:01] [WARNING] msg`, `2026-12-01T10:00:01+0900 CRITICAL msg`
- JSON line: `ts`/`time`/`timestamp`/`@timestamp`(ISO 또는 epoch 초·밀리초), `level`/`severity`, `msg`/`message`
- 레벨 별칭: WARNING→WARN, CRITICAL→FATAL, ERR/SEVERE→ERROR
- 타임존이 없는 시각은 UTC로 간주합니다.

## 치환 규칙
URL, 경로(`/a/b`, `C:\a\b`), UUID, IP(포트 포함), 16진수, 숫자(`3000ms`, `91%` 단위 유지) 순서로 `<URL> <PATH> <UUID> <IP> <HEX> <N>` 토큰으로 바꿉니다.

## 급증 판정
1분 단위로 센 건수가 `max(5, 3 × 로그 전체 시간 범위의 분당 평균)` 이상인 분을 연속 구간으로 묶습니다. 기준은 로그 전체의 시간 범위입니다.

## 한계
- 스택트레이스처럼 타임스탬프가 없는 줄은 앞 레코드에 붙이지 않고 `skipped_lines`로만 셉니다.
- 경로는 `<PATH>` 하나로 합쳐져 `/api/orders/1`과 `/api/users/1`이 같은 패턴이 됩니다.
- 급증 기준(5건, 3배)은 고정값이며 옵션으로 바꿀 수 없습니다.
- 파일 전체를 메모리에 올립니다. 대용량 스트리밍은 지원하지 않습니다.
- 샘플 로그는 직접 만든 가짜 데이터입니다.

문서: [docs/](docs/) (데이터 정의서: [docs/06_데이터정의서.md](docs/06_데이터정의서.md))
