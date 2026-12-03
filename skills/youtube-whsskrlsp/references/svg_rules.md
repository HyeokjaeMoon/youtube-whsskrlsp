# 시각자료(SVG) 규칙

## 넣는 기준
아래 중 하나에 해당하고, 글로만 설명하면 세 문장을 넘는 개념에만 넣는다. 영상 하나에 최대 3개.
| 상황 | 유형 |
|---|---|
| 단계, 절차, 되돌아가는 과정 | flow |
| 두세 가지를 같은 기준으로 비교 | compare |
| 큰 개념 아래 하위 요소 | hierarchy |
| 반복되는 고리 | cycle |
| 시간 순서, 연도별 변화 | timeline |
| 영상이 제시한 수치 비교 | bars |

## 작성 방법
summary.json 의 visuals 항목에 svg 대신 spec 을 쓴다. build_html.py 가 그린다.
```json
{ "id": "v1", "title": "그림 제목", "caption": "한 줄 설명", "ts": [900],
  "spec": { "type": "flow", "title": "그림 제목", "steps": ["1일", "3일", "7일"],
            "loop": { "from": 2, "to": 0, "label": "틀리면 처음으로" }, "note": "맞히면 다음 간격으로" } }
```
| type | 필수 필드 | 선택 필드 | 한도 |
|---|---|---|---|
| flow | steps | loop{from,to,label}, note | 단계 6개 |
| compare | columns, rows[{label,values}] | | 열 3개, 행 6개 |
| hierarchy | root, children[{label,children[]}] | | 가지 5개, 잎 5개 |
| cycle | steps | center | 단계 6개 |
| timeline | events[{time,label}] | events[].note | 사건 7개 |
| bars | items[{label,value}] | unit, highlight, source | 막대 8개 |

## 글자
- 칸 하나에 한국어 12자 안팎. 넘치면 자동 줄바꿈되고 3줄을 넘으면 말줄임표로 잘린다.
- bars 의 수치는 영상에 나온 값만 쓴다. 지어내지 않는다. 영상 속 수치라면 source 에 "영상 속 화자 발표"처럼 적는다.

## 직접 그릴 때 (6종으로 표현할 수 없을 때만)
- viewBox 폭 640, 색은 클래스로만 지정: sv-box, sv-accent, sv-good, sv-line, sv-acc-line, sv-text, sv-muted, sv-head, sv-arrow
- `<title>`, `<desc>` 필수. script, 이벤트 속성, 외부 링크, 이미지는 build_html.py 가 지운다.
- marker 등 id 는 그림마다 다르게 붙인다(예: ar-v3).
