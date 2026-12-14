# 동천동 숨겨진 맛집! (팀: 흑동요리사)

이우고등학교 글로컬 수업 프로젝트. 학교 주변 동천동의 숨은 맛집을 팀원들이 직접 지도에 올리고,
팁·메뉴·별점·후기를 함께 쌓는 사이트. 외부 공개용이 아니라 팀원끼리만 쓴다(로그인 없음, 관리자 기능 불필요).

## 사용자에 대해
- 프로젝트 주인은 고등학생이고 **바이브 코딩**으로 진행한다. 개발 용어를 모른다고 가정하고,
  모든 설명은 **한국어로 쉽게**, 해야 할 일은 복사·붙여넣기 가능한 단계로 안내한다.
- 터미널 명령을 직접 실행시킬 때는 무엇을 하는 명령인지 한 줄로 먼저 설명한다.

## 파일 구성
- `flask_app.py` — 서버(Flask + SQLite). 화면(index.html)을 보여 주고 JSON API로 데이터를 저장한다.
- `index.html` — 화면 전체(HTML + CSS + JS 한 파일). 카카오맵 JavaScript SDK 사용.
- `matjip.db` — 데이터 파일. 서버가 처음 실행될 때 자동으로 생긴다. **git에 올리지 않는다(.gitignore).**

## 서버 / 데이터 구조
테이블: `places`(name, category, address, summary, lat, lng, pin_shape, pin_color, created_at),
`menus`(place_id, name, price), `tips`(place_id, text, author), `reviews`(place_id, rating 1~5, text, author).
하위 항목은 place 삭제 시 함께 삭제(ON DELETE CASCADE).

API
- `GET /api/places` 목록(평균 별점, 후기 수, 메뉴 미리보기 포함)
- `POST /api/places`, `GET/PUT/DELETE /api/places/<id>`
- `POST /api/places/<id>/menus | tips | reviews`
- `PUT/DELETE /api/<menus|tips|reviews>/<id>`

**DB 구조를 바꿀 때 규칙:** 운영 중인 사이트에 실제 데이터가 있다. 새 칸은 `init_db()`에서
`PRAGMA table_info`로 확인 후 `ALTER TABLE ... ADD COLUMN`으로 추가하는 방식(현재 pin_shape/pin_color처럼)을
지켜서 기존 데이터가 절대 사라지지 않게 한다. 테이블을 지우거나 새로 만드는 변경은 하지 않는다.

## 화면(index.html) 구조
- 위쪽 `<script>` 안의 설정: `CATEGORIES`(음식 종류와 색: 현재 한식·중식), `PIN_COLORS`, `PIN_SHAPES`
  (물방울·동그라미·네모·하트·별, SVG path), `SCHOOL`(이우고등학교 37.3524681, 127.0905889 — 지도 기준점),
  `KAKAO_JS_KEY`.
- 화면 전환은 주소의 `#` 뒤로 한다: `''` 목록, `#place-ID` 상세, `#add` 추가, `#edit-ID` 수정.
- 지도 관련 코드는 "지도 (카카오맵)" 구역에 모여 있다(loadKakao, initMap, drawMarkers, setPick, kakaoSearch).
  맛집 추가 시 카카오 장소 검색(keywordSearch, 학교 반경 10km) → 실패하면 주소 검색(Geocoder).
- 사용자 입력은 항상 `esc()`로 이스케이프하거나 textContent로 넣는다.
- 디자인: 깔끔·밝은 톤, Pretendard 폰트, 포인트 색 #d9381e, 둥근 카드, 지도도 모서리 둥근 카드.

## 카카오맵
- JavaScript 키는 `index.html`의 `KAKAO_JS_KEY`에 들어 있다(공개용 키라 코드에 있어도 됨).
- Kakao Developers 앱 설정: [카카오맵] > [사용 설정] ON, [앱] > [플랫폼 키] > [JavaScript 키] >
  [JavaScript SDK 도메인]에 사이트 주소가 등록되어 있어야 지도가 뜬다.
- **내 컴퓨터에서 테스트할 때는** `http://localhost:5000`(필요하면 `http://127.0.0.1:5000`도)을
  JavaScript SDK 도메인에 추가로 등록해야 지도가 보인다.

## 내 컴퓨터에서 실행하기
1. Python 3과 Flask 필요: `pip install flask`
2. 이 폴더에서 `python flask_app.py` → 브라우저에서 http://localhost:5000
3. 내 컴퓨터의 matjip.db는 테스트용이다. 실제 데이터는 PythonAnywhere에 있다.
   로컬 db를 PythonAnywhere에 올려서 실제 데이터를 덮어쓰지 않도록 주의.

## 배포 (PythonAnywhere 무료 계정)
- 사이트: `https://ddongle.pythonanywhere.com` (아이디 ddongle) (Flask 웹앱, 파일 위치 `/home/<아이디>/mysite/`)
- (예전 방법) Files 탭에서 `flask_app.py`, `index.html`을 `mysite` 폴더에 올려 교체 → Web 탭 **Reload**.
  `matjip.db`는 절대 지우거나 덮어쓰지 않는다.
- 무료 계정은 한 달마다 Web 탭에서 연장 버튼을 눌러야 한다.

## GitHub
- 저장소: https://github.com/yeinnam/dongcheon-matjip (Public, main 브랜치에 올라가 있음)
- 자동 업데이트(웹훅 방식, 무료 계정이라 SSH 불가):
  - flask_app.py의 `/update_server`(POST)가 GitHub 서명(X-Hub-Signature-256)을 검증한 뒤
    `git fetch origin main` + `git reset --hard origin/main` 실행, 이어서
    `/var/www/*_pythonanywhere_com_wsgi.py`를 touch 해서 웹앱을 다시 시작한다.
  - 비밀값: 서버 `~/mysite/webhook_secret.txt`(.gitignore) 또는 환경변수 `WEBHOOK_SECRET`.
  - git이 관리하지 않는 matjip.db, webhook_secret.txt는 업데이트해도 그대로 남는다.
  - 서버에서 직접 고친 파일은 다음 push 때 GitHub 내용으로 덮어써진다 → 수정은 항상 GitHub 쪽에서.
  - 설정 완료(2026-12-14, GitHub 웹훅 등록됨). 처음 설정했던 방법: PythonAnywhere Bash 콘솔에서 `~/mysite`를 git 저장소로 연결
    (`git init` → `git remote add origin ...` → `git fetch` → `git checkout -f -B main origin/main`),
    webhook_secret.txt 만들기, Web 탭 Reload, GitHub Settings → Webhooks에
    `https://<아이디>.pythonanywhere.com/update_server`, `application/json`, 같은 비밀값, push 이벤트로 등록.

## 나중에 하고 싶은 것
- "숨은 맛집 선정 기준" 소개 문구 추가
- 음식 종류 추가(일식, 카페 등): `CATEGORIES`에 한 줄 추가
