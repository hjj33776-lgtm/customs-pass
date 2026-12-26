#!/usr/bin/env python3
"""직구통관체크(CUSTOMS PASS) 자동 검수 — 정적 문구·고지·규정 경계값 독립 검산·화면 조작·폭 넘침·다크모드·인쇄.

사용:
  python3 work/venture/customs_pass/check_customs.py            # 로컬 (index.html + 로컬 서버)
  python3 work/venture/customs_pass/check_customs.py --live     # https://customs.pickteller.com/
  python3 work/venture/customs_pass/check_customs.py --live https://customs.pickteller.com/
"""
from __future__ import annotations

import datetime
import functools
import http.server
import os
import pathlib
import re
import socketserver
import sys
import threading
import time
import urllib.request

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "/workspace/.pw-browsers")
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.libs/root/usr/lib/x86_64-linux-gnu")
os.environ.setdefault("TMPDIR", "/workspace/tmp/pw")
os.environ["FONTCONFIG_FILE"] = "/workspace/work/venture/fonts.conf"
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent
PORT = 8972
LIVE = "https://customs.pickteller.com/"
SHOTS = ROOT / "screenshots"


class Report:
    def __init__(self):
        self.passed = 0
        self.failed = []

    def check(self, cond: bool, name: str, detail: str = ""):
        if cond:
            self.passed += 1
        else:
            self.failed.append(f"{name}" + (f" — {detail}" if detail else ""))


# ── 독립 참조 모델 (규정 수치를 이 스크립트에서 따로 계산) ──────────────
DUTY_FREE = 150
SIMPLE_MAX = 2000


def limit_ref(origin: str) -> int:
    return 200 if origin == "us" else 150


def ref_judge(when: str, origin: str, usd: float, item: str, auth: str) -> dict:
    limit = limit_ref(origin)
    if item == "excluded":
        outcome, bucket, tone = "general", "general", "coral"
        proc, authkpi = "일반수입신고", "P부호 필요"
    elif usd <= limit:
        bucket = "list"
        if when == "2026" or auth == "yes":
            outcome, tone, proc = "list_ok", "emerald", "목록통관"
        else:
            outcome, tone, proc = "auth_needed", "amber", "목록통관(조건부)"
        if when == "2026":
            authkpi = "기존 방식"
        elif auth == "yes":
            authkpi = "있음 · 준비됨"
        elif auth == "no":
            authkpi = "아직 없음"
        else:
            authkpi = "잘 모름"
    elif usd <= SIMPLE_MAX:
        outcome, bucket, tone, proc, authkpi = "simplified", "simple", "indigo", "간이수입신고", "함께 제출"
    else:
        outcome, bucket, tone, proc, authkpi = "general", "general", "coral", "일반수입신고", "P부호 필요"
    if outcome == "list_ok":
        pill = "면제"
    elif outcome == "auth_needed":
        pill = "조건부"
    elif usd <= DUTY_FREE:
        pill = "면세 가능"
    else:
        pill = "과세"
    return {"outcome": outcome, "bucket": bucket, "tone": tone, "proc": proc, "tax": pill, "auth": authkpi, "pill": pill}


# ── 정적 검사 ────────────────────────────────────────────────────────────
REQUIRED_PHRASES = [
    "2027-01-01", "2026-12-31", "2026-12-31 이전", "2027-01-01 이후", "$200", "$150", "$2,000",
    "일회용 인증번호", "6자리", "개인통관고유부호", "일회용 개인통관부호", "협력인정업체",
    "목록통관", "간이수입신고", "일반수입신고", "목록통관 배제 품목", "건강기능식품", "의약품", "한약재",
    "식품류", "주류", "담배", "화장품", "검역대상", "별표 1", "별표 2",
    "관세청고시 제2026-51호", "관세청고시 제2026-56호", "제2026-51호", "제2026-56호",
    "2026-08-28", "2026-10-26", "2027-01-31", "2027-07-01", "2026-09-15",
    "합산과세", "과세가격", "국제운임", "보험료", "자가사용", "면세", "부가가치세",
    "신고하는 날짜", "신고일", "미확인", "안내",
    "관세사·법률 자문이 아닌 참고용", "최종 과세·통관 판단은 관세청 기준", "확인일 2026-12-20",
    "ecos.customs.go.kr", "BuyTaxCalculation", "전자상거래 통관포털",
]


def static_checks(html: str, rep: Report):
    for p in REQUIRED_PHRASES:
        rep.check(p in html, f"정적: 문구 '{p}'")
    hero = html.split("<!-- ── 딸깍이")[0]
    rep.check("관세사·법률 자문 아님" in hero, "정적: 히어로에 관세사·법률 자문 아님 고지")
    rep.check("2027-01-01 시행까지" in hero, "정적: 히어로 D-day 배너 문구")
    rep.check("2026-12-31" in hero and "일회용 인증번호 6자리" in hero, "정적: 히어로에 종료일·인증번호 라벨")
    rep.check('name="color-scheme" content="light"' in html, "정적: meta color-scheme light")
    rep.check("color-scheme: light" in html, "정적: CSS color-scheme light 강제")
    rep.check("prefers-color-scheme: dark" in html, "정적: 다크모드 방어 블록")
    verdict_html = html.split('id="verdict"')[1].split("</aside>")[0] if 'id="verdict"' in html else ""
    rep.check("관세사·법률 자문이 아닌 참고용" in verdict_html, "정적: 결과 카드에 면책 고지")
    rep.check("최종 과세·통관 판단은 관세청 기준" in verdict_html, "정적: 결과 카드에 최종 판단 고지")
    print_head = html.split('class="print-only print-head"')[1].split("</div>")[0] if 'class="print-only print-head"' in html else ""
    rep.check("관세사·법률 자문 아님" in print_head, "정적: 인쇄 머리말에 면책 고지")
    rep.check("확인일 2026-12-20" in print_head, "정적: 인쇄 머리말에 확인일")
    rep.check("확인일 2026-12-20" in html.split('id="sources"')[1][:1200] if 'id="sources"' in html else False, "정적: 출처 섹션 확인일")
    rep.check(html.count("class=\"step-n\"") == 4, "정적: 입력 단계 4개(번호 배지 4개)")
    rep.check(html.count("data-when=") == 2, "정적: 신고 예정일 토글 2개(2026/2027)")
    rep.check(html.count("data-origin=") == 2 and html.count("data-item=") == 2 and html.count("data-auth=") == 3,
              "정적: 필수 입력 옵션 수(발송국 2·품목 2·인증번호 3)")
    rep.check(html.count("class=\"cl-item\"") == 7, "정적: 체크리스트 7개")
    rep.check(html.count("type=\"checkbox\"") == 7, "정적: 체크박스 7개")
    # 금지 표현
    for bad in ["보장합니다", "무조건 승인", "100% 확정", "확실히 면세", "정부 공식 서비스", "관세청 공식"]:
        rep.check(bad not in html, f"정적: 금지 표현 '{bad}' 없음")
    rep.check(not re.search(r"fetch\s*\(|XMLHttpRequest|sendBeacon|document\.cookie", html), "정적: 네트워크 전송·쿠키 코드 없음")
    rep.check(html.count("localStorage") <= 8, "정적: localStorage는 체크리스트에만 사용", str(html.count("localStorage")))
    hosts = set(re.findall(r"https?://([a-zA-Z0-9._-]+)", html))
    allowed = {
        "cdn.jsdelivr.net", "customs.pickteller.com", "pickteller.com", "schema.org", "www.w3.org",
        "www.law.go.kr", "law.go.kr", "www.customs.go.kr", "customs.go.kr", "ecos.customs.go.kr",
        "www.korea.kr", "hyundaisf.com", "zicgoo.com", "logistics.onharu.app", "customs.govbrief.kr",
        "govbrief.kr", "www.taxnet.co.kr", "alzza24.com", "moneygrammar.co.kr", "therawcents.com",
        "tax.pickteller.com", "forms.pickteller.com", "quote.pickteller.com", "payout.pickteller.com",
        "seller.pickteller.com", "homeshop.pickteller.com", "care.pickteller.com", "stay.pickteller.com",
        "pension.pickteller.com", "chairstack.pickteller.com", "benefit.pickteller.com", "saju.pickteller.com",
        "vitals.pickteller.com", "imo.pickteller.com", "exit.pickteller.com", "lighthouse.pickteller.com",
        "jeonse.pickteller.com", "rental.pickteller.com", "alba.pickteller.com", "move.pickteller.com",
        "implant.pickteller.com",
    }
    rep.check(hosts <= allowed, "정적: 링크 호스트가 허용 목록 안", str(sorted(hosts - allowed)))
    fam = html.split('class="pf-family"')[1].split("</nav>")[0]
    rep.check(fam.count('class="pf-tool') == 23, "정적: 패밀리 바 23칩(22개 도구 + 허브)", str(fam.count('class="pf-tool')))
    rep.check('class="pf-tool is-here" aria-current="page" href="./" title="직구통관체크 — customs.pickteller.com"' in fam,
              "정적: 패밀리 바 현재 칩 = 직구통관체크(is-here 1개)")
    for sub in ["tax", "forms", "quote", "payout", "seller", "homeshop", "care", "stay", "pension", "chairstack",
                "benefit", "saju", "vitals", "imo", "exit", "lighthouse", "jeonse"]:
        rep.check(f"https://{sub}.pickteller.com/" in fam, f"정적: 패밀리 바 링크 {sub}")
    rep.check("https://pickteller.com/" in fam, "정적: 패밀리 바 허브 링크")
    rep.check('rel="canonical" href="https://customs.pickteller.com/"' in html, "정적: canonical = 커스텀 도메인")
    rep.check('property="og:url" content="https://customs.pickteller.com/"' in html, "정적: og:url = 커스텀 도메인")
    rep.check('property="og:image" content="https://customs.pickteller.com/assets/og.png"' in html, "정적: og:image = 커스텀 도메인")
    rep.check("hjj33776-lgtm.github.io" not in html, "정적: 구 github.io 주소 없음")
    rep.check((ROOT / "CNAME").exists() and (ROOT / "CNAME").read_text(encoding="utf-8").strip() == "customs.pickteller.com",
              "정적: CNAME customs.pickteller.com")
    rep.check('name="robots" content="index,follow"' in html, "정적: robots index,follow")
    rep.check('application/ld+json' in html and '"FAQPage"' in html, "정적: JSON-LD FAQPage")
    rep.check("<!--PF_" not in html and "__APP_" not in html, "정적: 빌드 자리표시자 잔여 없음")
    rep.check(html.count("step-head > span:not(.step-n)") >= 1, "정적: step-head 정렬 패턴 사용")
    rep.check("<title>직구통관체크" in html, "정적: title 직구통관체크")
    rep.check("og:image" in html and "assets/og.png" in html, "정적: OG 이미지 메타")
    rep.check(html.count("https://customs.pickteller.com/") >= 3, "정적: 공유 URL")


# ── 엔진(JS) 대조 ─────────────────────────────────────────────────────────
ENGINE_JS = r"""
() => {
  const C = window.CustomsPass;
  if (!C) return {error: 'no api'};
  const out = {cases: [], krw: [], dday: {}, limits: {us: C.limitFor('us'), other: C.limitFor('other')}, state: C.state()};
  const whens = ['2026','2027'], origins = ['us','other'], items = ['general','excluded'], auths = ['yes','no','unknown'];
  const prices = [0, 50, 100, 149, 150, 150.01, 179.99, 180, 199.99, 200, 200.01, 201, 250, 1999.99, 2000, 2000.01, 5000];
  whens.forEach(w => origins.forEach(o => items.forEach(it => auths.forEach(a => prices.forEach(p => {
    const r = C.judge({when:w, origin:o, price:p, unit:'usd', rate:1450, item:it, auth:a});
    out.cases.push({key:[w,o,p,it,a].join('|'), outcome:r.outcome, bucket:r.bucket, tone:r.tone,
      proc:r.kpi.proc.v, tax:r.kpi.tax.v, auth:r.kpi.auth.v, pill:r.tax.pill, usd:Math.round(r.usd*100)/100});
  })))));
  const krwCases = [
    ['us', 290000, 1450, 'yes'], ['us', 290001, 1450, 'yes'], ['other', 217500, 1450, 'yes'],
    ['other', 217501, 1450, 'yes'], ['us', 300000, 1500, 'yes'], ['us', 300001, 1500, 'yes'], ['us', 261000, 1450, 'no']
  ];
  krwCases.forEach(k => {
    const r = C.judge({when:'2027', unit:'krw', item:'general', price:k[1], rate:k[2], origin:k[0], auth:k[3]});
    out.krw.push({key:k.join('|'), usd:Math.round(r.usd*10000)/10000, outcome:r.outcome, title:r.title});
  });
  ['2026-12-20','2026-12-31','2027-01-01','2027-01-02','2027-02-01'].forEach(d => {
    out.dday['eff_'+d] = C.dday('2027-01-01', d);
    out.dday['old_'+d] = C.dday('2026-12-31', d);
  });
  return out;
}
"""


def engine_checks(eng: dict, rep: Report):
    if eng.get("error"):
        rep.check(False, "엔진: window.CustomsPass 접근", eng["error"])
        return
    rep.check(eng["limits"] == {"us": 200, "other": 150}, "엔진: 목록통관 한도 미국 200 / 그 외 150", str(eng["limits"]))
    bad = []
    for c in eng["cases"]:
        w, o, p, it, a = c["key"].split("|")
        exp = ref_judge(w, o, float(p), it, a)
        got = {"outcome": c["outcome"], "bucket": c["bucket"], "tone": c["tone"], "proc": c["proc"],
               "pill": c["pill"], "tax": c["tax"], "auth": c["auth"]}
        if got != exp or abs(c["usd"] - float(p)) > 0.002:
            bad.append({"key": c["key"], "exp": exp, "got": got, "usd": c["usd"]})
    rep.check(len(eng["cases"]) == 408, "엔진: 전체 조합 408건 실행", str(len(eng["cases"])))
    rep.check(not bad, "엔진: 408건 독립 참조 모델과 100% 일치", str(bad[:3]))
    # 핵심 경계값 명시 확인
    def find(key):
        return next((c for c in eng["cases"] if c["key"] == key), None)
    boundary = [
        ("2027|us|200|general|yes", "list_ok"), ("2027|us|200.01|general|yes", "simplified"),
        ("2027|other|150|general|yes", "list_ok"), ("2027|other|150.01|general|yes", "simplified"),
        ("2027|us|200|general|no", "auth_needed"), ("2027|us|200|general|unknown", "auth_needed"),
        ("2027|us|150|general|no", "auth_needed"), ("2027|us|150.01|general|no", "auth_needed"),
        ("2026|us|200|general|no", "list_ok"), ("2026|us|200.01|general|no", "simplified"),
        ("2027|us|2000|general|yes", "simplified"), ("2027|us|2000.01|general|yes", "general"),
        ("2027|other|2000|general|yes", "simplified"), ("2027|other|2000.01|general|yes", "general"),
        ("2027|us|150|excluded|yes", "general"), ("2027|us|150.01|excluded|yes", "general"),
        ("2027|us|180|excluded|yes", "general"), ("2027|us|200|excluded|yes", "general"),
        ("2027|us|50|excluded|yes", "general"), ("2026|us|50|excluded|no", "general"),
    ]
    for key, exp in boundary:
        c = find(key)
        rep.check(c is not None and c["outcome"] == exp, f"엔진 경계: {key} → {exp}", str(c and c["outcome"]))
    c = find("2027|us|180|excluded|yes")
    rep.check(c and c["tax"] == "과세" and c["pill"] == "과세", "엔진: 미국발 $180 배제 품목 → 과세(면세 $150 기준)", str(c))
    c = find("2027|us|150|excluded|yes")
    rep.check(c and c["tax"] == "면세 가능", "엔진: 배제 품목 $150 → 면세 가능", str(c))
    c = find("2027|us|150.01|excluded|yes")
    rep.check(c and c["tax"] == "과세", "엔진: 배제 품목 $150.01 → 과세", str(c))
    # 원화 환산 경계
    exp_krw = {"us|290000|1450|yes": "list_ok", "us|290001|1450|yes": "simplified",
               "other|217500|1450|yes": "list_ok", "other|217501|1450|yes": "simplified",
               "us|300000|1500|yes": "list_ok", "us|300001|1500|yes": "simplified",
               "us|261000|1450|no": "auth_needed"}
    ok = True
    detail = ""
    for k in eng["krw"]:
        if exp_krw.get(k["key"]) != k["outcome"]:
            ok = False
            detail += f"{k['key']} got {k['outcome']} "
    rep.check(ok, "엔진: 원화 환산 경계 7건(290,000원=$200 등)", detail)
    usd_by = {k["key"]: k["usd"] for k in eng["krw"]}
    rep.check(abs(usd_by.get("us|290000|1450|yes", 0) - 200) < 0.0001, "엔진: 290,000원 ÷ 1,450 = $200", str(usd_by.get("us|290000|1450|yes")))
    rep.check(abs(usd_by.get("us|261000|1450|no", 0) - 180) < 0.0001, "엔진: 261,000원 ÷ 1,450 = $180", str(usd_by.get("us|261000|1450|no")))
    # D-day
    dd = eng["dday"]
    exp_dd = {
        "eff_2026-12-20": "D-12", "old_2026-12-20": "D-11",
        "eff_2026-12-31": "D-1", "old_2026-12-31": "D-DAY",
        "eff_2027-01-01": "D-DAY", "old_2027-01-01": "D+1",
        "eff_2027-01-02": "D+1", "old_2027-01-02": "D+2",
        "eff_2027-02-01": "D+31", "old_2027-02-01": "D+32",
    }
    for k, v in exp_dd.items():
        got = (dd.get(k) or {}).get("label")
        rep.check(got == v, f"엔진 D-day: {k} = {v}", str(got))
    print("  · 엔진 대조: 전체 408 · 경계 20 · 원화 7 · D-day 10")


# ── 브라우저 검사 ─────────────────────────────────────────────────────────
class Server(socketserver.TCPServer):
    allow_reuse_address = True


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    httpd = Server(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def goto_retry(pg, url, **kw):
    last = None
    for _ in range(4):
        try:
            return pg.goto(url, **kw)
        except Exception as e:  # noqa: BLE001
            last = e
            pg.wait_for_timeout(1500)
    raise last


def txt(pg, sel):
    try:
        return pg.inner_text(sel)
    except Exception:  # noqa: BLE001
        return ""


def browser_checks(base: str, rep: Report, live: bool):
    today = datetime.date.today()
    eff_days = (datetime.date(2027, 1, 1) - today).days
    old_days = (datetime.date(2026, 12, 31) - today).days

    def dd_label(n):
        return f"D-{n}" if n > 0 else ("D-DAY" if n == 0 else f"D+{-n}")
    exp_eff = dd_label(eff_days)
    exp_old = dd_label(old_days)

    with sync_playwright() as p:
        b = p.chromium.launch(args=["--force-color-profile=srgb"])
        ctx = b.new_context(viewport={"width": 1440, "height": 950}, device_scale_factor=1, locale="ko-KR")
        pg = ctx.new_page()
        errs, hosts = [], set()

        def on_req(r):
            m = re.match(r"https?://([^/]+)", r.url)
            if m:
                hosts.add(m.group(1).split(":")[0])
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("request", on_req)
        goto_retry(pg, base, wait_until="load")
        pg.wait_for_timeout(1100)

        rep.check(not errs, "브라우저: 콘솔·페이지 오류 0", str(errs[:3]))
        allowed_hosts = {"127.0.0.1", "cdn.jsdelivr.net", "customs.pickteller.com"}
        ext = hosts - allowed_hosts
        rep.check(not ext, "브라우저: 외부 요청은 웹폰트뿐", str(sorted(ext)))

        # 엔진
        eng = pg.evaluate(ENGINE_JS)
        engine_checks(eng, rep)
        rep.check(eng.get("state", {}).get("when") == "2027" and eng.get("state", {}).get("auth") == "no",
                  "기본 상태: 신고일 2027-01-01 이후 · 인증번호 아직 없음", str(eng.get("state")))

        # ── 기본 화면 (2027 · 미국 · $180 · 일반 · 인증번호 없음) ──
        rep.check(txt(pg, "#v-main").strip() == "인증번호 필요", "기본: 판정 '인증번호 필요'", txt(pg, "#v-main"))
        vsub = txt(pg, "#v-sub")
        rep.check("일회용 인증번호 6자리" in vsub and "일반수입신고 전환" in vsub and "위험" in vsub, "기본: 이유에 인증번호·전환 위험", vsub[:80])
        rep.check(pg.get_attribute("#verdict", "data-tone") == "amber", "기본: 결과 톤 amber")
        rep.check(txt(pg, "#k-proc").strip() == "목록통관(조건부)", "기본: KPI 통관 절차", txt(pg, "#k-proc"))
        rep.check(txt(pg, "#k-limit").strip() == "$200", "기본: KPI 목록통관 한도 $200", txt(pg, "#k-limit"))
        rep.check(txt(pg, "#k-tax").strip() == "조건부", "기본: KPI 관부가세 조건부", txt(pg, "#k-tax"))
        rep.check(txt(pg, "#k-auth").strip() == "아직 없음", "기본: KPI 인증번호 아직 없음", txt(pg, "#k-auth"))
        vch = txt(pg, "#v-chips")
        rep.check("2027-01-01 이후 신고" in vch and "미국발" in vch and "$180" in vch and "일반 상품" in vch and "전환 시 $150 초과" in vch,
                  "기본: 결과 칩 5개", vch)
        rows = txt(pg, "#reason-rows")
        rep.check(rows.count("왜") == 0 and "전자상거래 전용 통관목록" in rows and "목록통관 한도 $200" in rows and
                  "$180 ≤ 한도 $200" in rows and "일반 상품" in rows and "일회용 인증번호 6자리 — 아직 없음" in rows,
                  "기본: 이유 행 5개 내용", rows[:120])
        rep.check(pg.locator("#reason-rows .rrow").count() == 5, "기본: 이유 행 개수 5", str(pg.locator("#reason-rows .rrow").count()))
        tax = txt(pg, "#tax-out")
        rep.check("인증번호 없으면 과세 위험" in tax and "$150을 넘어요" in tax and "과세가격" in tax and "관세청 해외직구물품 예상세액 조회" in tax,
                  "기본: 관부가세 과세 위험 안내", tax[:100])
        rep.check(pg.locator("#tax-out a.tax-link").get_attribute("href").startswith("https://customs.go.kr/kcs/ad/tax/BuyTaxCalculation.do"),
                  "기본: 관세청 예상세액 링크")
        rep.check("합산과세" in txt(pg, "#warn-list") and "미국발 $200" in txt(pg, "#warn-list") and "미확인" in txt(pg, "#warn-list"),
                  "기본: 주의 목록(합산과세·미국 $200·미확인)")
        rep.check("관세사·법률 자문이 아닌 참고용" in txt(pg, "#verdict"), "기본: 결과 카드 면책 고지")

        # ── D-day ──
        rep.check(txt(pg, "#dl-days").strip() == exp_eff, f"D-day: 오늘 기준 2027-01-01까지 {exp_eff}", txt(pg, "#dl-days"))
        rep.check(txt(pg, "#dl-today").strip() == today.isoformat(), "D-day: 오늘 날짜 표시", txt(pg, "#dl-today"))
        rep.check(exp_eff in txt(pg, "#hero-dday"), "D-day: 히어로 D-day 배너", txt(pg, "#hero-dday"))
        rep.check(exp_eff in (pg.text_content("#hero-art-dday") or ""), "D-day: 히어로 아트 D-day", pg.text_content("#hero-art-dday") or "")
        rep.check(exp_old in txt(pg, "#hero-dday-old"), "D-day: 기존 통관목록 종료 D-day", txt(pg, "#hero-dday-old"))
        rep.check("2027-01-01" in txt(pg, "#dl-days-label"), "D-day: 밴드 라벨")
        tl = txt(pg, ".tl-grid")
        rep.check(all(x in tl for x in ["2026-08-28", "2026-09-15", "2026-10-26", "2026-12-31", "2027-01-01", "2027-01-31", "2027-07-01", "2027년 생일"]),
                  "D-day: 타임라인 8개 카드")

        # ── 조작: 인증번호 있음 → 목록통관 가능 ──
        pg.click('.opt[data-auth="yes"]'); pg.wait_for_timeout(200)
        rep.check(txt(pg, "#v-main").strip() == "목록통관 가능", "조작: 인증번호 있음 → 목록통관 가능", txt(pg, "#v-main"))
        rep.check(pg.get_attribute("#verdict", "data-tone") == "emerald", "조작: 목록통관 가능 톤 emerald")
        rep.check(txt(pg, "#k-tax").strip() == "면제" and "면제" in txt(pg, "#tax-out"), "조작: 면세 안내", txt(pg, "#k-tax"))
        rep.check(txt(pg, "#k-auth").strip() == "있음 · 준비됨", "조작: 인증번호 있음 KPI", txt(pg, "#k-auth"))

        # ── 경계값 조작: 가격 칩·입력 ──
        pg.fill("#price", "200"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "목록통관 가능", "경계: 미국 $200 → 목록통관 가능", txt(pg, "#v-main"))
        pg.fill("#price", "200.01"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "간이수입신고", "경계: 미국 $200.01 → 간이수입신고", txt(pg, "#v-main"))
        rep.check(pg.get_attribute("#verdict", "data-tone") == "indigo", "경계: 간이수입신고 톤 indigo")
        rep.check("과세" in txt(pg, "#k-tax") and "$150" in txt(pg, "#tax-out"), "경계: 간이수입신고 과세 안내", txt(pg, "#k-tax"))
        pg.fill("#price", "2000"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "간이수입신고", "경계: $2,000 → 간이수입신고", txt(pg, "#v-main"))
        pg.fill("#price", "2000.01"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "일반수입신고 대상", "경계: $2,000.01 → 일반수입신고", txt(pg, "#v-main"))
        rep.check(pg.get_attribute("#verdict", "data-tone") == "coral", "경계: 일반수입신고 톤 coral")
        rep.check("$2,000" in txt(pg, "#v-sub"), "경계: $2,000 초과 안내", txt(pg, "#v-sub")[:80])

        # ── 조작: 그 외 국가 ──
        pg.click('.opt[data-origin="other"]'); pg.fill("#price", "150"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "목록통관 가능" and txt(pg, "#k-limit").strip() == "$150", "조작: 그 외 국가 $150 → 목록통관 가능", txt(pg, "#v-main"))
        pg.fill("#price", "150.01"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "간이수입신고", "경계: 그 외 국가 $150.01 → 간이수입신고", txt(pg, "#v-main"))
        pg.click('.opt[data-origin="us"]'); pg.fill("#price", "180"); pg.wait_for_timeout(150)

        # ── 조작: 목록통관 배제 품목 ──
        pg.click('.opt[data-item="excluded"]'); pg.wait_for_timeout(200)
        rep.check(txt(pg, "#v-main").strip() == "일반수입신고 대상", "조작: 배제 품목 $180 → 일반수입신고 대상", txt(pg, "#v-main"))
        rep.check("배제 품목" in txt(pg, "#v-sub") and "$150" in txt(pg, "#v-sub") and ("미국발 $200 목록통관 한도는 배제 품목이라 적용되지 않아요" in txt(pg, "#v-sub") or "국가 구분 없이 과세" in txt(pg, "#v-sub")),
                  "조작: 배제 품목 이유 안내", txt(pg, "#v-sub")[:90])
        rep.check("면세 가능 금액" not in txt(pg, "#reason-rows") and "과세 금액" in txt(pg, "#reason-rows"),
                  "조작: 배제 품목 가격 사유(과세 금액)", txt(pg, "#reason-rows")[:120])
        rep.check("과세" in txt(pg, "#k-tax") and txt(pg, "#k-auth").strip() == "P부호 필요", "조작: 배제 품목 KPI", txt(pg, "#k-tax") + "/" + txt(pg, "#k-auth"))
        pg.fill("#price", "150"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "일반수입신고 대상" and txt(pg, "#k-tax").strip() == "면세 가능",
                  "경계: 배제 품목 $150 → 일반수입신고 + 면세 가능", txt(pg, "#k-tax"))
        rep.check("면세 가능 금액" in txt(pg, "#reason-rows"), "경계: 배제 품목 $150 가격 사유(면세 가능 금액)")
        pg.fill("#price", "150.01"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#k-tax").strip() == "과세", "경계: 배제 품목 $150.01 → 과세", txt(pg, "#k-tax"))
        pg.fill("#price", "50"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "일반수입신고 대상" and txt(pg, "#k-tax").strip() == "면세 가능", "경계: 배제 품목 $50 → 일반수입신고 + 면세 가능")
        pg.click('.opt[data-item="general"]'); pg.fill("#price", "180"); pg.wait_for_timeout(150)

        # ── 조작: 인증번호 없음/모름 (2027) ──
        pg.click('.opt[data-auth="no"]'); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "인증번호 필요" and "미준비 시 일반수입신고 전환" in txt(pg, "#v-sub"), "조작: 인증번호 없음 → 전환 위험", txt(pg, "#v-main"))
        pg.fill("#price", "150"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#k-tax").strip() == "조건부" and "$150 이하" in txt(pg, "#k-tax-s") and "면세" in txt(pg, "#tax-out"),
                  "경계: 미국 $150 인증번호 없음 → 면세 가능 안내", txt(pg, "#k-tax-s"))
        pg.fill("#price", "150.01"); pg.wait_for_timeout(150)
        rep.check("$150 초과" in txt(pg, "#k-tax-s") and "과세 위험" in txt(pg, "#tax-out"), "경계: 미국 $150.01 인증번호 없음 → 과세 위험", txt(pg, "#k-tax-s"))
        pg.fill("#price", "180"); pg.click('.opt[data-auth="unknown"]'); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "인증번호 필요" and "발급 여부부터 확인" in txt(pg, "#v-sub"), "조작: 인증번호 잘 모름 → 확인 안내", txt(pg, "#v-sub")[:70])
        rep.check(txt(pg, "#k-auth").strip() == "잘 모름", "조작: 인증번호 잘 모름 KPI", txt(pg, "#k-auth"))

        # ── 조작: 신고 예정일 2026-12-31 이전 ──
        pg.click('.opt[data-auth="no"]'); pg.click('.when-seg button[data-when="2026"]'); pg.wait_for_timeout(200)
        rep.check(txt(pg, "#v-main").strip() == "목록통관 가능", "조작: 2026-12-31 이전 → 인증번호 없이 목록통관 가능", txt(pg, "#v-main"))
        rep.check("2026-12-31 이전" in txt(pg, "#v-sub") and "기존 서식" in txt(pg, "#v-sub"), "조작: 2026 기존 서식 안내", txt(pg, "#v-sub")[:70])
        rep.check(txt(pg, "#k-auth").strip() == "기존 방식", "조작: 2026 인증번호 KPI", txt(pg, "#k-auth"))
        rep.check("2026-08-28" in txt(pg, "#reason-rows"), "조작: 2026 이유에 신규·변경 P부호 주의")
        pg.fill("#price", "200"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "목록통관 가능", "경계: 2026 미국 $200 → 목록통관 가능", txt(pg, "#v-main"))
        pg.fill("#price", "200.01"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "간이수입신고", "경계: 2026 미국 $200.01 → 간이수입신고", txt(pg, "#v-main"))
        pg.click('.opt[data-item="excluded"]'); pg.fill("#price", "180"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "일반수입신고 대상", "조작: 2026 배제 품목 → 일반수입신고", txt(pg, "#v-main"))
        pg.click('.opt[data-item="general"]'); pg.click('.when-seg button[data-when="2027"]'); pg.fill("#price", "180"); pg.wait_for_timeout(150)

        # ── 원화(KRW) 환산 ──
        pg.click('.unit-seg button[data-unit="krw"]'); pg.wait_for_timeout(200)
        rep.check(txt(pg, "#cur-sym").strip() == "₩" and pg.input_value("#price") == "261000", "원화: USD 180 → ₩261,000 전환", pg.input_value("#price"))
        rep.check(not pg.locator("#krw-row").is_hidden() and "$180" in txt(pg, "#krw-eq"), "원화: 환율 행 표시·≈$180", txt(pg, "#krw-eq"))
        pg.fill("#price", "289999"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "인증번호 필요", "원화: 289,999원($199.999) → 한도 이하 인증번호 필요", txt(pg, "#v-main"))
        pg.fill("#price", "290000"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "인증번호 필요" and "≈ $200" in txt(pg, "#krw-eq"), "원화: 290,000원 = $200 → 한도 이하", txt(pg, "#krw-eq"))
        pg.fill("#price", "290001"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#v-main").strip() == "간이수입신고", "원화: 290,001원 → $200.0007 초과 간이수입신고", txt(pg, "#v-main"))
        pg.fill("#rate", "1500"); pg.fill("#price", "300000"); pg.wait_for_timeout(200)
        rep.check(txt(pg, "#v-main").strip() == "인증번호 필요" and "≈ $200" in txt(pg, "#krw-eq"), "원화: 환율 1500·300,000원 = $200 → 한도 이하", txt(pg, "#krw-eq"))
        pg.fill("#price", "300001"); pg.wait_for_timeout(200)
        rep.check(txt(pg, "#v-main").strip() == "간이수입신고", "원화: 환율 1500·300,001원 → 간이수입신고", txt(pg, "#v-main"))
        pg.fill("#price", "299999"); pg.wait_for_timeout(200)
        rep.check(txt(pg, "#v-main").strip() == "인증번호 필요", "원화: 환율 1500·299,999원 = $199.999 한도 이하", txt(pg, "#v-main"))
        pg.click('.unit-seg button[data-unit="usd"]'); pg.wait_for_timeout(200)
        rep.check(txt(pg, "#cur-sym").strip() == "$" and pg.locator("#krw-row").is_hidden(), "원화: USD로 되돌리기", pg.input_value("#price"))

        # ── 칩·초기화 ──
        pg.click('.qchip[data-price="250"]'); pg.wait_for_timeout(150)
        rep.check(pg.input_value("#price") == "250" and txt(pg, "#v-main").strip() == "간이수입신고", "칩: $250 → 간이수입신고", pg.input_value("#price"))
        pg.click("#reset"); pg.wait_for_timeout(200)
        rep.check(pg.input_value("#price") == "180" and txt(pg, "#v-main").strip() == "인증번호 필요", "초기화: 기본값으로 복귀", pg.input_value("#price"))

        # ── 공유 텍스트 ──
        share = pg.evaluate("window.CustomsPass.shareText()")
        rep.check("[직구통관체크]" in share and "판정: 인증번호 필요" in share and "관세사·법률 자문" in share and "2026-12-20" in share and
                  "https://customs.pickteller.com/" in share and "신고 예정일: 2027-01-01 이후" in share,
                  "공유: 공유 텍스트 내용", share[:120])
        ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        pg.click("#share-btn"); pg.wait_for_timeout(350)
        rep.check("복사했어요" in txt(pg, "#toast"), "공유: 공유 텍스트 복사 버튼 토스트", txt(pg, "#toast"))
        try:
            clip = pg.evaluate("navigator.clipboard.readText()")
            rep.check("[직구통관체크]" in clip, "공유: 클립보드에 공유 텍스트", clip[:40])
        except Exception:  # noqa: BLE001
            rep.check(True, "공유: 클립보드 읽기 건너뜀(브라우저 제한)")

        # ── 인쇄 ──
        pg.evaluate("(() => { window.__printed = 0; window.print = function () { window.__printed += 1; }; return typeof window.print; })()")
        pg.click("#print-btn"); pg.wait_for_timeout(180)
        rep.check(pg.evaluate("window.__printed") == 1, "인쇄: A4 인쇄 버튼이 window.print 호출", str(pg.evaluate("window.__printed")))
        pg.click("#print-btn2"); pg.wait_for_timeout(180)
        rep.check(pg.evaluate("window.__printed") == 2, "인쇄: 체크리스트 A4 인쇄 버튼", str(pg.evaluate("window.__printed")))

        # ── 체크리스트 ──
        rep.check(txt(pg, "#cl-count").strip() == "0 / 7 완료", "체크리스트: 초기 0 / 7", txt(pg, "#cl-count"))
        pg.check("#cl3"); pg.wait_for_timeout(120)
        pg.check("#cl4"); pg.wait_for_timeout(120)
        rep.check(txt(pg, "#cl-count").strip() == "2 / 7 완료", "체크리스트: 2개 체크 → 2 / 7", txt(pg, "#cl-count"))
        pg.reload(wait_until="load"); pg.wait_for_timeout(800)
        rep.check(pg.is_checked("#cl3") and pg.is_checked("#cl4") and txt(pg, "#cl-count").strip() == "2 / 7 완료",
                  "체크리스트: 새로고침 후 유지(localStorage)", txt(pg, "#cl-count"))
        pg.click("#cl-reset"); pg.wait_for_timeout(150)
        rep.check(txt(pg, "#cl-count").strip() == "0 / 7 완료" and not pg.is_checked("#cl3"), "체크리스트: 비우기", txt(pg, "#cl-count"))

        # ── 아코디언·비교·출처 ──
        rep.check(pg.locator("details.acc-item").count() == 4, "세부 기준: 아코디언 4개")
        pg.click("details.acc-item summary >> nth=0"); pg.wait_for_timeout(200)
        ex_txt = txt(pg, "details.acc-item >> nth=0")
        rep.check(pg.locator("details.acc-item >> nth=0").get_attribute("open") is not None and
                  all(x in ex_txt for x in ["의약품", "한약재", "건강기능식품", "식품류", "화장품", "검역대상", "별표 1"]),
                  "세부 기준: 배제 품목 목록 펼침")
        cmp_txt = txt(pg, "#changed")
        rep.check("2026년 12월 31일까지" in cmp_txt and "2027년 1월 1일부터" in cmp_txt and "전자상거래 전용 통관목록" in cmp_txt and
                  "$200" in cmp_txt and "$150" in cmp_txt, "비교: 2026 vs 2027 비교 카드")
        src_txt = txt(pg, "#sources")
        rep.check(all(x in src_txt for x in ["관세청고시 제2026-51호", "관세청고시 제2026-56호", "2026-09-15", "2026-08-27", "합산과세", "2026-12-20"]),
                  "출처: 출처 표 10행 확인일")
        rep.check(pg.locator("#sources a").count() >= 12, "출처: 링크 수", str(pg.locator("#sources a").count()))
        notice = txt(pg, "#notice")
        rep.check("관세사·법률 자문이 아닌 참고용" in notice and "최종 과세·통관 판단은 관세청 기준" in notice and "확인하지 못해" in notice and "미확인" in notice,
                  "면책: 고지·미확인 항목 명시")
        faq = txt(pg, "#faq")
        rep.check(faq.count("2027") >= 3 and "6자리" in faq and "합산과세" in faq and "기존 개인통관고유부호" in faq, "FAQ: 주요 질문 포함")
        rep.check(pg.locator("#faq details").count() == 10, "FAQ: 10개 질문", str(pg.locator("#faq details").count()))

        # ── 글꼴 ──
        fam = pg.evaluate("getComputedStyle(document.body).fontFamily")
        rep.check("Pretendard" in fam, "글꼴: 본문 Pretendard 계열", fam[:60])
        ctx.close()

        # ── 폭별 넘침·겹침 검사 ──
        widths = [320, 360, 390, 768, 1280, 1440]
        for w in widths:
            c = b.new_context(viewport={"width": w, "height": 900 if w < 700 else 950}, device_scale_factor=1,
                              locale="ko-KR", is_mobile=w < 700, has_touch=w < 700)
            p2 = c.new_page()
            e2 = []
            p2.on("console", lambda m: e2.append(m.text) if m.type == "error" else None)
            p2.on("pageerror", lambda e2e: e2.append(str(e2e)))
            goto_retry(p2, base, wait_until="load")
            p2.wait_for_timeout(900)
            sw = p2.evaluate("document.documentElement.scrollWidth")
            iw = p2.evaluate("window.innerWidth")
            rep.check(sw <= iw, f"폭 {w}px: 가로 넘침 0 (scrollWidth {sw} ≤ {iw})")
            rep.check(not e2, f"폭 {w}px: 콘솔 오류 0", str(e2[:2]))
            overflow = p2.evaluate("""() => {
              const out = [];
              document.querySelectorAll('body *').forEach(el => {
                if (el.closest('.sources-wrap') || el.closest('.hero-art') || el.classList.contains('skip')) return;
                const cs = getComputedStyle(el);
                if (cs.display === 'none' || cs.visibility === 'hidden') return;
                const r = el.getBoundingClientRect();
                if (r.width > 0 && (r.right > window.innerWidth + 1 || r.left < -1)) {
                  out.push((el.id ? '#' + el.id : (typeof el.className === 'string' && el.className ? '.' + el.className.split(' ')[0] : el.tagName)) + ':' + Math.round(r.left) + '..' + Math.round(r.right));
                }
              });
              return out.slice(0, 10);
            }""")
            rep.check(not overflow, f"폭 {w}px: 화면 밖으로 나간 요소 0", str(overflow))
            overlap = p2.evaluate("""() => {
              const groups = ['.top-in > *', '.step-head > *', '.price-line > *', '.kpis > .kpi',
                '.when-seg > button', '.opt-grid.two > .opt', '.opt-grid.three > .opt', '.tl-grid > .tl-card',
                '.cmp-grid > .cmp-card', '.prep-grid > .pcard', '.foot-links > a'];
              const bad = [];
              groups.forEach(sel => {
                const els = Array.from(document.querySelectorAll(sel)).filter(el => {
                  const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
                  return r.width > 0 && r.height > 0 && cs.display !== 'none';
                });
                for (let i = 0; i < els.length; i++) for (let j = i + 1; j < els.length; j++) {
                  const a = els[i].getBoundingClientRect(), b = els[j].getBoundingClientRect();
                  const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left);
                  const oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
                  if (ox > 2 && oy > 2) bad.push(sel + '#' + i + '×' + j);
                }
              });
              return bad.slice(0, 10);
            }""")
            rep.check(not overlap, f"폭 {w}px: 주요 요소 겹침 0", str(overlap))
            # 모바일/PC 레이아웃 핵심 요소 가시성
            rep.check(p2.locator(".hero h1").is_visible() and p2.locator("#form").is_visible() and p2.locator("#result").is_visible(),
                      f"폭 {w}px: 히어로·입력·결과 표시")
            btn = p2.locator(".top .btn.sm").bounding_box()
            rep.check(btn is not None and btn["x"] + btn["width"] <= w + 1, f"폭 {w}px: 상단 버튼 화면 안", str(btn))
            # 스텝 번호 배지와 제목 정렬
            hdr = p2.evaluate("""() => Array.from(document.querySelectorAll('.step-head')).map(h => {
              const n = h.querySelector('.step-n').getBoundingClientRect();
              const t = h.querySelector('h3').getBoundingClientRect();
              return Math.abs((n.top + n.height/2) - (t.top + t.height/2));
            })""")
            rep.check(max(hdr) <= 6, f"폭 {w}px: 단계 번호·제목 세로 정렬", str(hdr))
            c.close()

        # ── 다크모드 시뮬레이션 ──
        for w in (390, 1440):
            c = b.new_context(viewport={"width": w, "height": 900 if w < 700 else 950}, device_scale_factor=1,
                              locale="ko-KR", color_scheme="dark", is_mobile=w < 700, has_touch=w < 700)
            p3 = c.new_page()
            e3 = []
            p3.on("console", lambda m: e3.append(m.text) if m.type == "error" else None)
            p3.on("pageerror", lambda e3e: e3.append(str(e3e)))
            goto_retry(p3, base, wait_until="load")
            p3.wait_for_timeout(800)
            bg = p3.evaluate("getComputedStyle(document.body).backgroundColor")
            rep.check(bg == "rgb(251, 250, 247)", f"다크모드 {w}px: 배경 웜 크림 유지", bg)
            h1c = p3.evaluate("getComputedStyle(document.querySelector('.hero h1')).color")
            rep.check(h1c == "rgb(22, 26, 46)", f"다크모드 {w}px: 제목 잉크색 유지", h1c)
            opt = p3.evaluate("getComputedStyle(document.querySelector('.opt:not(.is-on)')).backgroundColor")
            rep.check(opt == "rgb(255, 255, 255)", f"다크모드 {w}px: 입력 옵션 흰 배경 유지", opt)
            rep.check(p3.evaluate("document.documentElement.scrollWidth") <= w, f"다크모드 {w}px: 가로 넘침 0")
            rep.check(not e3, f"다크모드 {w}px: 콘솔 오류 0", str(e3[:2]))
            c.close()

        # ── 강제 반전(forced-colors) ──
        c = b.new_context(viewport={"width": 390, "height": 900}, device_scale_factor=1, locale="ko-KR",
                          color_scheme="dark", forced_colors="active", is_mobile=True, has_touch=True)
        p4 = c.new_page()
        goto_retry(p4, base, wait_until="load")
        p4.wait_for_timeout(700)
        rep.check(p4.evaluate("document.documentElement.scrollWidth") <= 390, "강제 반전 390px: 가로 넘침 0")
        rep.check(txt(p4, "#v-main").strip() == "인증번호 필요", "강제 반전 390px: 판정 정상")
        c.close()

        # ── 인쇄 PDF ──
        try:
            pdf_path = SHOTS / ("print_live.pdf" if live else "print_local.pdf")
            SHOTS.mkdir(exist_ok=True)
            c = b.new_context(viewport={"width": 1280, "height": 950}, locale="ko-KR")
            p5 = c.new_page()
            goto_retry(p5, base, wait_until="load")
            p5.wait_for_timeout(900)
            p5.emulate_media(media="print")
            rep.check(p5.locator(".top").is_hidden() and p5.locator("#form").is_hidden(), "인쇄: 상단·입력폼 숨김")
            rep.check(p5.locator(".print-head").is_visible() and p5.locator("#result").is_visible(), "인쇄: 머리말·결과 표시")
            rep.check(p5.locator(".pf-family").is_hidden() and p5.locator("#faq").is_hidden(), "인쇄: 패밀리 바·FAQ 숨김")
            rep.check("관세사·법률 자문 아님" in txt(p5, ".print-head"), "인쇄: 머리말 면책 고지")
            p5.pdf(path=str(pdf_path), format="A4", print_background=True)
            rep.check(pdf_path.exists() and pdf_path.stat().st_size > 15000, "인쇄: A4 PDF 생성", str(pdf_path.stat().st_size if pdf_path.exists() else 0))
            c.close()
        except Exception as ex:  # noqa: BLE001
            rep.check(False, "인쇄: A4 PDF 생성", repr(ex))

        # ── 자산(라이브) ──
        if live:
            for rel in ["assets/app.css", "assets/app.js", "assets/favicon.svg", "assets/og.png", "robots.txt", "sitemap.xml"]:
                try:
                    with urllib.request.urlopen(base + rel, timeout=30) as r:
                        rep.check(r.status == 200, f"라이브 자산: {rel} HTTP 200", str(r.status))
                except Exception as ex:  # noqa: BLE001
                    rep.check(False, f"라이브 자산: {rel}", repr(ex))
            for rel in ["assets/og.png", "sitemap.xml", "robots.txt"]:
                rep.check((ROOT / rel).exists(), f"로컬 산출물 존재: {rel}")

        b.close()


def main() -> int:
    args = sys.argv[1:]
    live = "--live" in args
    base = LIVE
    if live:
        idx = args.index("--live")
        if len(args) > idx + 1 and args[idx + 1].startswith("http"):
            base = args[idx + 1]
        if not base.endswith("/"):
            base += "/"
    rep = Report()
    if live:
        last = None
        html = ""
        for _ in range(5):
            try:
                with urllib.request.urlopen(base, timeout=30) as r:
                    html = r.read().decode("utf-8", "replace")
                    rep.check(r.status == 200, "라이브: HTTP 200", str(r.status))
                last = None
                break
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(2)
        if last is not None:
            rep.check(False, "라이브: HTML 가져오기", repr(last))
    else:
        html = (ROOT / "index.html").read_text(encoding="utf-8")
    static_checks(html, rep)

    httpd = None
    if live:
        browser_checks(base, rep, True)
    else:
        httpd = serve()
        try:
            browser_checks(f"http://127.0.0.1:{PORT}/index.html", rep, False)
        finally:
            httpd.shutdown()

    print(f"\n{'[LIVE] ' if live else '[LOCAL] '}{base}")
    print(f"PASS {rep.passed} / FAIL {len(rep.failed)}")
    for f in rep.failed[:100]:
        print("  FAIL:", f)
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main())
