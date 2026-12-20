# 직구통관체크 · CUSTOMS PASS (P27)

2027-01-01 시행 전자상거래 통관 변경(전자상거래 전용 통관목록 · 일회용 인증번호 6자리)에 따른 **목록통관·간이수입신고·일반수입신고**와 **관부가세 면세 여부**를 4가지 입력으로 판정하는 정적 1페이지 도구.

- 라이브: https://customs.pickteller.com/ (2026-12-20 커스텀 도메인 연결 · 구 주소 https://hjj33776-lgtm.github.io/customs-pass/ 는 301)
- 저장소: https://github.com/hjj33776-lgtm/customs-pass
- 기준 확인일: **2026-12-20** · 0원 · 로그인 없음 · 서버 전송 0 · 체크리스트만 localStorage

## 4가지 입력 + 신고 예정일 토글

1. **발송국** — 미국(한미 FTA 특송 특례 최대 $200) / 그 외 국가($150)
2. **물품가격** — USD 또는 KRW 간편 환산(기본 환율 1,450원/$, 수정 가능)
3. **품목** — 일반 상품 / 목록통관 배제 품목(식품·건강기능식품·의약품 등)
4. **일회용 인증번호 6자리** — 있어요 / 아직 없어요 / 잘 모름
- **세관 신고 예정일** — 2026-12-31 이전(기존 통관목록) / 2027-01-01 이후(전용 통관목록 + 인증번호)

## 판정 규칙 (확인일 2026-12-20)

| 조건 | 결과 | 관부가세 |
|---|---|---|
| 2027-01-01 이후 · 일반 상품 · 물품가격 ≤ 한도 · 인증번호 있음 | **목록통관 가능** | 면제 |
| 2027-01-01 이후 · 일반 상품 · 물품가격 ≤ 한도 · 인증번호 없음/모름 | **인증번호 필요** (미준비 시 일반수입신고 전환·추가 비용·지연 위험) | 전환 시 $150 기준 |
| 2026-12-31 이전 · 일반 상품 · 물품가격 ≤ 한도 | **목록통관 가능** (인증번호 없는 화물은 기존 서식 접수 가능) | 면제 |
| 일반 상품 · 한도 < 물품가격 ≤ $2,000 | **간이수입신고** | $150 초과 과세 |
| 일반 상품 · 물품가격 > $2,000 | **일반수입신고 대상** | 과세 |
| **목록통관 배제 품목**(식품·건강기능식품·의약품 등, 별표 1 → 별표 2 간이신고도 배제) · 금액 무관 | **일반수입신고 대상** | 물품가격 $150 이하 자가사용이면 면세 가능, 초과 시 과세(미국발도 $150) |

- 목록통관 한도: **미국발 $200**(한미 FTA 특송물품 통관 특례 해당 물품) · **그 외 $150**
- 면세 기준: 수입신고 시 국가 무관 **물품가격 $150 이하** 자가사용 (관세법 시행규칙 제45조 제2항제1호, 부가세법 제27조 제6호)
- 과세 시: 공제 없이 전체 **과세가격(물품가격 + 국제운임 + 보험료)** 에 관세·부가세
- 합산과세: 하나의 B/L·AWB 분할 통관, 같은 해외공급자·같은 날짜 구매 분할 반입 (수입통관 사무처리 고시 제68조. 입항일 기준 제2호는 2022-11-17 이후 삭제)

## 근거 (확인일 2026-12-20)

| 항목 | 근거 |
|---|---|
| 전용 통관목록·수입신고, 일회용 인증번호, O부호(13자리), 협력인정업체, 부칙(제11조 2027-01-01 · 제12조 2027-07-01 · 2027-01-31 특례) | 「전자상거래물품의 특별통관에 관한 고시」 관세청고시 제2026-51호 (2026-08-21 개정·2026-08-24 시행) https://www.law.go.kr/LSW/admRulInfoR.do?admRulSeq=2100000284188 |
| 목록통관 한도·간이신고·배제 품목 별표 1·2 | 「특송물품 수입통관 사무처리에 관한 고시」 관세청고시 제2026-56호 (2026-09-29 시행) 제9조·별표 1·2 https://www.law.go.kr/flDownload.do?flSeq=169816613 |
| 기존 통관목록 서식 2026-12-31 이후 사용 불가, O부호는 전용 신고서에만 | 관세청 전자상거래전용통관플랫폼 공지 2026-09-15 https://www.customs.go.kr/kcs/na/ntt/selectNttInfo.do?bbsId=3800&mi=14185&nttSn=10176752&nttSnUrl=3b573b9f4b7b279e8dd65292538f1afd |
| 통관포털 2026-08-28 개설, 신규·정보변경 P부호부터 인증번호, 기존 발급자는 2027년 생일 갱신 전 기존 방식(인증번호 쇼핑몰 직접 제공) | 관세청 전자상거래 통관포털 공지 2026-08-27 https://ecos.customs.go.kr/ecp/usersppt/retrieveNtcnDtlQry.do?ntarId=202608270004 |
| 시범운영 2026-08-28, 도용 차단·인증번호 도입 | 정책브리핑 부처 브리핑 2026-08-24 https://www.korea.kr/briefing/policyBriefingView.do?newsId=156775283 · 정책브리핑 2026-09-14 https://www.korea.kr/news/reporterView.do?newsId=148971720 |
| 2027-01-01 목록통관 시 인증번호(6자리) 필수, 2026-12-31 기존 통관목록 종료, 적용 기준 = 세관 목록 신고일, 미준비 시 일반수입신고 전환 위험 | 현대택배 SF 공지 2026-12-17 https://hyundaisf.com/notice/detail.asp?seqno=446 · 직구닷컴 공지 2026-12-17 https://zicgoo.com/board/notice/detail.asp?seqno=1318 (업계·특송사 안내) |
| 면세 $150(목록통관 미국발 $200 포함), $150 초과 시 총과세가격 과세, 배제 품목 수입신고 시 국가 무관 $150 면세 | 관세청 해외직구물품 예상세액 조회 안내 https://customs.go.kr/kcs/ad/tax/BuyTaxCalculation.do?mi=808 · Logistics Library 2026-10-27 https://logistics.onharu.app/library/customs/cu-ecommerce |
| 합산과세 기준, 입항일 기준 삭제 | 관세청 FAQ 469 https://customs.govbrief.kr/faq/kcs-469/ · 수입통관 사무처리에 관한 고시 제68조 https://govbrief.kr/scan/2100000269780/68/ |
| 배제 품목은 간이신고도 배제 → 일반수입신고, $150 이하 자가사용 면세 가능 | 택스넷 포스트 2026-11-30 https://www.taxnet.co.kr/contents/taxnetpost/post-detail?gubunCode=TP0020&id=5755 · 알짜24 2026-12-04 https://alzza24.com/articles/overseas-direct-purchase-customs-duty-2026 |
| 일정 정리(2026-10-26 정식 개통, 2027-01-31 특례, 2027-07-01 반기 평가), P·O·인증번호 구분 | Moneygrammar 2026-10-28 https://moneygrammar.co.kr/ecommerce-customs-platform-launch/ · RawCents 2026-10-25 https://therawcents.com/deadlines/2027-01-01-customs-ecommerce-trusted-operator-registration/ |

## 미확인 · ‘안내’로 처리한 항목

1. 2026-08-28 이전 발급 기존 P부호 보유자의 2027-01-01 이후 개별 처리 방식(인증번호 쇼핑몰 직접 제공 등)
2. 해외 쇼핑몰·플랫폼별 일회용 인증번호 연동 시점·적용 방식
3. 인증번호 유효시간·재발급 세부 기준
4. 2027-01-01 이후 별도 유예·경과조치 여부
5. 합산과세된 미국발 묶음에 $200을 적용하는지 여부(조문 문구 없음)

## 파일

- `index.src.html` → `build.py` → `index.html` (CSS·JS·딸깍이·패밀리 바 인라인)
- `assets/app.css` · `assets/app.js` · `assets/favicon.svg`(고유 마크) · `assets/og.png`
- `check_customs.py` — 로컬/`--live` 자동 검수 (정적 70+ · 엔진 408 조합 + 경계 20 + 원화 7 + D-day 10 · 브라우저 조작 · 폭 320~1440 · 다크모드 · 강제 반전 · 인쇄 PDF)
- `shots.py` — 폭별·다크모드·상태별 스크린샷, `tools/og_shot.py` — OG 이미지 생성
- `CNAME`(`customs.pickteller.com`) · `robots.txt` · `sitemap.xml` · `.nojekyll` · `google0a0da08af174e792.html`
- 패밀리 바: 19칩(18개 도구 + 허브, 현재 칩 is-here = 직구통관체크). 다른 17개 도구 저장소·허브도 같은 19칩으로 통일.
- 커스텀 도메인: `customs.pickteller.com` — 카페24 별칭 CNAME `customs` → `hjj33776-lgtm.github.io`, GitHub Pages 커스텀 도메인·Enforce HTTPS(2026-12-20).
