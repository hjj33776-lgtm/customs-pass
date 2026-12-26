#!/usr/bin/env python3
"""직구통관체크(CUSTOMS PASS) 빌드 — index.src.html + assets + 공방 공통 레이어 → index.html.

사용: python3 work/venture/customs_pass/build.py
"""
from __future__ import annotations

import datetime
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
import pf_mate as M  # noqa: E402
from brand_marks import mark  # noqa: E402

DOMAIN = "https://customs.pickteller.com/"
HERE = "customs"

# 딸깍공방 패밀리 바 23칩(22개 도구 + 허브). 순서·표기는 brand_sync.TOOLS 와 같다.
TOOLS = [
    ("tax", "환급시계", "tax", "TAXCLOCK"),
    ("forms", "서식자판기", "forms", "FORMS"),
    ("quote", "견적방패", "quote", "QUOTE SHIELD"),
    ("payout", "정산저울", "payout", "PAYOUT SCALE"),
    ("seller", "팔면얼마", "seller", "SELLER FEE"),
    ("homeshop", "진짜총액", "homeshop", "REAL PRICE"),
    ("care", "효도영수증", "care", "CARE BENEFIT"),
    ("stay", "요양갈림길", "stay", "CARE FORK"),
    ("pension", "연금 출발선", "pension", "PENSION START"),
    ("chairstack", "ChairStack", "chairstack", "DENTAL STACK"),
    ("lens", "혜택돋보기", "benefit", "BENEFIT LENS"),
    ("saju", "팔자나침반", "saju", "PALJA COMPASS"),
    ("vitals", "건강계기판", "vitals", "VITALS GAUGE"),
    ("imo", "이모딱지", "imo", "IMO DDAKJI"),
    ("exit", "퇴사나침반", "exit", "EXIT COMPASS"),
    ("lighthouse", "간병등대", "lighthouse", "CARE LIGHTHOUSE"),
    ("jeonse", "전세문턱", "jeonse", "JEONSE THRESHOLD"),
    ("customs", "직구통관체크", "customs", "CUSTOMS PASS"),
    ("rental", "보편문턱", "rental", "RENTAL THRESHOLD"),
    ("alba", "알바보험돋보기", "alba", "ALBA INSURANCE"),
    ("relocate", "이전수당", "move", "RELOCATE BENEFIT"),
    ("implant", "임플란트 문턱", "implant", "IMPLANT GATE"),
]

MATE_LINE = ("발송국·물품가격·품목·일회용 인증번호 6자리만 고르면 <b>목록통관 가능 · 인증번호 필요 · "
             "간이수입신고 · 일반수입신고</b>를 바로 판정해 줄게요. 2027-01-01부터 인증번호가 없으면 "
             "목록통관이 안 돼요!")
MATE_NOTE = ("관세청고시 제2026-51호 · 특송물품 수입통관 고시(제2026-56호) 별표 1·2 기준, 2026-12-20 재확인. "
             "<b>관세사·법률 자문이 아니고</b> 최종 과세·통관 판단은 관세청 기준이에요.")
MATE_WORDS = [
    ("일회용 인증번호", "관세청이 수입화주에게 보내는 <b>주문 건별 6자리 번호</b>. 통관목록·수입신고에 부호와 함께 제출되어 일치해야 접수돼요."),
    ("개인통관고유부호 (P)", "<b>P + 숫자 12자리, 13자리</b>. 개인을 식별하는 기본 부호로 기존처럼 계속 사용해요. 2027년 생일 전후로 갱신해요."),
    ("일회용 개인통관부호 (O)", "<b>O + 발급연도 2자리 + 무작위 10자리, 13자리</b>. 협력인정업체가 관세청에서 받아 <b>전자상거래 전용 신고서·통관목록에만</b> 써요."),
    ("목록통관", "특송업체가 통관목록을 세관에 내면 <b>수입신고를 생략</b>하는 통로. 물품가격 $150 이하(미국 특례 $200 이하)이고 배제 품목이 아닐 때."),
    ("간이수입신고", "목록통관 한도를 넘고 <b>$2,000 이하</b>인 일반 상품에 적용되는 간이한 수입신고. $150을 넘으면 과세돼요."),
    ("일반수입신고", "<b>$2,000 초과</b>이거나 목록통관 배제 품목처럼 목록통관·간이신고가 모두 배제될 때 하는 정식 수입신고."),
    ("목록통관 배제 품목", "의약품·한약재·식품류·주류·담배·건강기능식품·검역대상 농림축수산물·일부 화장품 등. 금액과 무관하게 <b>일반수입신고</b> 대상(별표 1)."),
    ("협력인정업체", "본인확인 체계를 갖춰 관세청에 등록한 쇼핑몰. 회원 본인이 수하인이면 P부호 대신 <b>O부호·인증번호를 쇼핑몰이 받아</b> 처리해요."),
    ("통관목록", "특송업체가 수입신고 대신 세관에 제출하는 물품 목록. 2027-01-01부터는 <b>전자상거래 전용 통관목록</b>을 써요."),
    ("물품가격", "상품대금 + 발송국 안에서 생긴 세금·내륙운임·보험료. 우리나라로 오는 <b>국제운임·보험료는 명백히 구분되면 제외</b>해요."),
    ("과세가격", "세금을 매길 때 기준이 되는 가격. <b>물품가격 + 국제운임 + 보험료</b>예요. 과세되면 이 전체에 관세·부가세가 붙어요."),
    ("합산과세", "같은 판매자에게 <b>같은 날</b> 산 물품을 나눠 받거나 한 운송장 물품을 분할 통관하면 물품가격을 합쳐 면세 기준 초과 여부를 봐요."),
    ("자가사용", "내가 쓰거나 선물로 받는 물품. 판매·사업용은 소액 면세나 목록통관 요건을 충족하지 못할 수 있어요."),
    ("신고일 기준", "주문일·발송일이 아니라 <b>세관에 통관목록을 신고하는 날짜</b>. 2027-01-01 이후 신고면 새 제도예요."),
]


def family_bar(indent: str = "    ") -> str:
    rows = [f'{indent}<nav class="pf-family" aria-label="딸깍공방 무료 도구">']
    for key, name, sub, en in TOOLS + [("hub", "딸깍공방", "pickteller.com", "PICKTELLER LAB")]:
        if key == HERE:
            rows.append(f'{indent}  <a class="pf-tool is-here" aria-current="page" href="./" title="{name} — customs.pickteller.com">')
        elif key == "hub":
            rows.append(f'{indent}  <a class="pf-tool" target="_blank" rel="noopener" href="https://pickteller.com/" title="{name} — pickteller.com">')
        else:
            rows.append(f'{indent}  <a class="pf-tool" target="_blank" rel="noopener" href="https://{sub}.pickteller.com/" title="{name} — {sub}.pickteller.com">')
        rows.append(f'{indent}    <span class="pf-mark" aria-hidden="true">{mark(key, 30, suffix="nav")}</span>')
        rows.append(f'{indent}    <span class="pf-txt"><b>{name}</b><i>{en}</i></span>')
        rows.append(f"{indent}  </a>")
    rows.append(f"{indent}</nav>")
    return "\n".join(rows)


def main() -> int:
    src = (ROOT / "index.src.html").read_text(encoding="utf-8")
    css = (ROOT / "assets" / "app.css").read_text(encoding="utf-8")
    js = (ROOT / "assets" / "app.js").read_text(encoding="utf-8")
    mate = M.guide(MATE_LINE, note=MATE_NOTE, c1="#2B4BE0", c2="#9DB6FF", sfx="js") + "\n" + \
        M.words(MATE_WORDS, sfx="js", c1="#2B4BE0", lead="어려운 용어 14개를 한 줄로 풀었습니다.")
    out = src
    out = out.replace("__APP_CSS__", css)
    out = out.replace("__PF_MATE_CSS__", M.CSS)
    out = out.replace("__PF_MOTION__", M.MOTION_JS)
    out = out.replace("__APP_JS__", js)
    out = out.replace("<!--PF_MATE-->", '<div class="pf-mate-wrap no-print">\n' + mate + "\n</div>")
    out = out.replace("<!--PF_BRAND_MARK-->", mark(HERE, 34, suffix="hd"))
    out = out.replace("<!--PF_FAMILY-->", family_bar())
    for ph in ("__APP_CSS__", "__APP_JS__", "<!--PF_MATE-->", "<!--PF_FAMILY-->", "<!--PF_BRAND_MARK-->", "__PF_MATE_CSS__"):
        if ph in out:
            raise SystemExit(f"자리표시자 남음: {ph}")
    (ROOT / "index.html").write_text(out, encoding="utf-8")

    # 파비콘은 고유 마크에서 생성(40x40).
    fav = mark(HERE, 40, suffix="fv")
    (ROOT / "assets" / "favicon.svg").write_text(fav, encoding="utf-8")

    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {DOMAIN}sitemap.xml\n", encoding="utf-8")
    today = datetime.date.today().isoformat()
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f'  <url>\n    <loc>{DOMAIN}</loc>\n    <lastmod>{today}</lastmod>\n'
        '    <changefreq>weekly</changefreq>\n    <priority>1.0</priority>\n  </url>\n</urlset>\n',
        encoding="utf-8")
    (ROOT / ".nojekyll").write_text("", encoding="utf-8")
    (ROOT / "CNAME").write_text("customs.pickteller.com\n", encoding="utf-8")
    print(f"index.html {len(out)/1024:.1f}KB · 패밀리 칩 {len(TOOLS) + 1}개 · 용어 {len(MATE_WORDS)}개")
    return 0


if __name__ == "__main__":
    sys.exit(main())
