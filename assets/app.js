/* 직구통관체크 CUSTOMS PASS — 2027 전자상거래 통관 변경 목록통관 판정기
   기준: 「전자상거래물품의 특별통관에 관한 고시」(관세청고시 제2026-51호, 2026-08-24 시행),
        「특송물품 수입통관 사무처리에 관한 고시」(관세청고시 제2026-56호, 2026-09-29 시행) 제9조·별표 1·2,
        관세청 전자상거래 통관포털·공지(2026-08-27·2026-09-15), 특송사·업계 안내(2026-12-17). 확인일 2026-12-20.
   서버 전송 0 · 로그인 0 · 외부 요청은 웹폰트뿐. 체크리스트만 이 브라우저(localStorage)에 저장. */
(function () {
  'use strict';

  /* ── 규정 수치 (2026-12-20 재확인) ───────────────────────────── */
  var D = {
    EFFECTIVE: '2027-01-01',
    OLD_END: '2026-12-31',
    PILOT_START: '2026-08-28',
    PLATFORM: '2026-10-26',
    TRUST_END: '2027-01-31',
    EVAL_START: '2027-07-01',
    LIMIT_US: 200,          /* 한미 FTA 특송물품 통관 특례 해당 물품 — 목록통관 한도(달러) */
    LIMIT_DEFAULT: 150,     /* 그 외 — 목록통관 한도(달러) */
    SIMPLE_MAX: 2000,       /* 간이수입신고 상한(달러) */
    DUTY_FREE: 150,         /* 수입신고 시 소액 자가사용 면세 기준(달러, 국가 무관) */
    AUTH_DIGITS: 6
  };

  var DEFAULT = {
    when: '2027',        /* '2026' = 2026-12-31 이전 신고, '2027' = 2027-01-01 이후 신고 */
    origin: 'us',        /* 'us' | 'other' */
    price: 180,          /* 입력 단위(unit) 기준 숫자 */
    unit: 'usd',         /* 'usd' | 'krw' */
    rate: 1450,          /* 원/$ (원화 환산 예시 환율) */
    item: 'general',     /* 'general' | 'excluded' */
    auth: 'no'           /* 'yes' | 'no' | 'unknown' */
  };
  var state = clone(DEFAULT);
  var CHECK_KEY = 'customs.checks.v1';
  var CHECK_TOTAL = 7;

  function $(id) { return document.getElementById(id); }
  function qsa(sel) { return Array.prototype.slice.call(document.querySelectorAll(sel)); }
  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
  function stripTags(html) {
    return String(html).replace(/<[^>]*>/g, '').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/\s+/g, ' ').trim();
  }
  function numOr(v, dflt) {
    var n = Number(v);
    return isFinite(n) ? n : dflt;
  }
  function money(usd) {
    var r = Math.round(usd * 100) / 100;
    var txt = r.toLocaleString('en-US', { maximumFractionDigits: 2 });
    return '$' + txt;
  }
  function won(krw) {
    return '₩' + Math.round(krw).toLocaleString('ko-KR');
  }
  function toUsd(s) {
    s = Object.assign({}, DEFAULT, s || {});
    var p = Math.max(0, numOr(s.price, 0));
    if (s.unit === 'krw') {
      var r = Math.max(1, numOr(s.rate, DEFAULT.rate));
      return p / r;
    }
    return p;
  }
  function limitFor(origin) {
    return origin === 'us' ? D.LIMIT_US : D.LIMIT_DEFAULT;
  }
  function parseISO(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ''));
    if (!m) return null;
    return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  }
  function toISO(d) { return d.getUTCFullYear() + '-' + pad2(d.getUTCMonth() + 1) + '-' + pad2(d.getUTCDate()); }
  function todayISO() {
    var d = new Date();
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function dday(targetISO, today) {
    var t = parseISO(today || todayISO());
    var target = parseISO(targetISO);
    if (!t || !target) return { days: 0, label: 'D-DAY', phase: 'day' };
    var days = Math.round((target.getTime() - t.getTime()) / 86400000);
    var label = days > 0 ? 'D-' + days : (days === 0 ? 'D-DAY' : 'D+' + (-days));
    return { days: days, label: label, phase: days > 0 ? 'before' : (days === 0 ? 'day' : 'after') };
  }

  /* ── 판정 엔진 ─────────────────────────────────────────────── */
  function judge(input) {
    var s = Object.assign({}, DEFAULT, input || {});
    var usd = toUsd(s);
    var limit = limitFor(s.origin);
    var when = s.when === '2026' ? '2026' : '2027';
    var excluded = s.item === 'excluded';
    var auth = (s.auth === 'yes' || s.auth === 'unknown') ? s.auth : 'no';
    var isUs = s.origin === 'us';
    var originTxt = isUs ? '미국발' : '그 외 국가';
    var whenTxt = when === '2026' ? '2026-12-31 이전 신고' : '2027-01-01 이후 신고';
    var bucket, outcome, tone, title, sub, chips = [];
    var reasons = [];
    var tax = {};
    var kpi = {};

    if (excluded) {
      bucket = 'general';
      outcome = 'general';
      tone = 'coral';
      title = '일반수입신고 대상';
      var freeByPrice = usd <= D.DUTY_FREE;
      sub = '<b>목록통관 배제 품목</b>(식품·건강기능식품·의약품 등)은 금액과 무관하게 목록통관과 간이신고가 모두 배제돼 <b>일반수입신고</b> 대상이에요. ' +
        (freeByPrice
          ? '물품가격이 <b>$150 이하</b>이고 자가사용으로 인정되면 <b>관세·부가세는 면제</b>될 수 있어요. 다만 신고 대행 수수료 등은 생길 수 있어요.'
          : (isUs && usd <= D.LIMIT_US
            ? '물품가격이 <b>$150을 넘어</b> 과세 대상이에요. 미국발 $200 목록통관 한도는 배제 품목이라 적용되지 않아요!'
            : '물품가격이 <b>$150을 넘어</b> 국가 구분 없이 과세 대상이에요(과세가격 전체 기준).'));
      chips.push({ t: whenTxt, c: when === '2027' ? 'warn' : '' });
      chips.push({ t: originTxt + ' · 물품가격 ' + money(usd), c: '' });
      chips.push({ t: '목록통관 배제 품목', c: 'risk' });
      chips.push({ t: freeByPrice ? '$150 이하 · 면세 가능' : '$150 초과 · 과세', c: freeByPrice ? 'ok' : 'risk' });
    } else if (usd <= limit) {
      bucket = 'list';
      if (when === '2026') {
        outcome = 'list_ok';
        tone = 'emerald';
        title = '목록통관 가능';
        sub = '세관 신고일이 <b>2026-12-31 이전</b>이에요. 물품가격 ' + money(usd) + '은 목록통관 한도 <b>' + money(limit) + '</b> 이하인 일반 상품이라 <b>목록통관</b>(수입신고 생략) 대상이에요. 12-31까지 통관목록 신고가 끝나면 일회용 인증번호 없이 기존 서식으로 접수될 수 있어요.' +
          ((auth !== 'yes') ? ' <span class="em">단, 2026-08-28 이후 신규 발급·정보변경한 P부호라면 이미 인증번호가 필요할 수 있어요.</span>' : '');
        chips.push({ t: whenTxt, c: '' });
        chips.push({ t: originTxt + ' · 물품가격 ' + money(usd), c: '' });
        chips.push({ t: '일반 상품', c: '' });
        chips.push({ t: '관세·부가세 면제', c: 'ok' });
      } else if (auth === 'yes') {
        outcome = 'list_ok';
        tone = 'emerald';
        title = '목록통관 가능';
        sub = '물품가격 ' + money(usd) + '은 목록통관 한도 <b>' + money(limit) + '</b> 이하인 일반 상품이고, <b>일회용 인증번호 6자리</b>도 준비됐어요. 주문한 쇼핑몰에 인증번호를 정확히 제공해 통관목록에 함께 접수되게 하세요. <b>관세·부가세는 면제</b>돼요.';
        chips.push({ t: whenTxt, c: '' });
        chips.push({ t: originTxt + ' · 물품가격 ' + money(usd), c: '' });
        chips.push({ t: '일반 상품', c: '' });
        chips.push({ t: '인증번호 6자리 있음', c: 'ok' });
        chips.push({ t: '관세·부가세 면제', c: 'ok' });
      } else {
        outcome = 'auth_needed';
        tone = 'amber';
        title = '인증번호 필요';
        if (auth === 'no') {
          sub = '물품가격 ' + money(usd) + '은 목록통관 한도 <b>' + money(limit) + '</b> 이하인 일반 상품이지만, <b>2027-01-01 이후</b> 신고분은 <b>일회용 인증번호 6자리</b>가 없으면 목록통관이 안 돼요. <span class="em">미준비 시 일반수입신고 전환·추가 비용·통관 지연 위험!</span> 출고 전에 주문한 쇼핑몰·판매처에서 발급받으세요.';
        } else {
          sub = '물품가격 ' + money(usd) + '은 목록통관 한도 <b>' + money(limit) + '</b> 이하인 일반 상품이지만, <b>2027-01-01 이후</b> 신고분은 <b>일회용 인증번호 6자리</b>가 필요해요. <span class="em">아직 확인 전이면 주문한 쇼핑몰·구매대행에 발급 여부부터 확인하세요.</span>';
        }
        chips.push({ t: whenTxt, c: 'warn' });
        chips.push({ t: originTxt + ' · 물품가격 ' + money(usd), c: '' });
        chips.push({ t: '일반 상품', c: '' });
        chips.push({ t: auth === 'no' ? '인증번호 아직 없음' : '인증번호 확인 필요', c: 'warn' });
        chips.push(usd > D.DUTY_FREE
          ? { t: '전환 시 $150 초과 · 과세 위험', c: 'risk' }
          : { t: '전환돼도 $150 이하 · 면세 가능', c: 'ok' });
      }
    } else if (usd <= D.SIMPLE_MAX) {
      bucket = 'simple';
      outcome = 'simplified';
      tone = 'indigo';
      title = '간이수입신고';
      sub = '물품가격 ' + money(usd) + '은 목록통관 한도 <b>' + money(limit) + '</b>를 넘고 <b>$2,000 이하</b>라 <b>간이수입신고</b> 대상이에요. 물품가격이 <b>$150을 넘어 과세 대상</b>(과세가격 전체에 관세·부가세)이고, 전자상거래 전용 수입신고서에 부호·인증정보가 함께 제출돼요.';
      if (when === '2027' && auth === 'no') sub += ' <span class="em">일회용 인증번호 6자리도 함께 확인되니 미리 발급받으세요.</span>';
      else if (when === '2027' && auth === 'unknown') sub += ' <span class="em">일회용 인증번호 발급 여부를 확인하세요.</span>';
      chips.push({ t: whenTxt, c: when === '2027' ? 'warn' : '' });
      chips.push({ t: originTxt + ' · 물품가격 ' + money(usd), c: '' });
      chips.push({ t: '한도 ' + money(limit) + ' 초과', c: '' });
      chips.push({ t: '간이수입신고', c: '' });
      chips.push({ t: '$150 초과 · 과세', c: 'risk' });
    } else {
      bucket = 'general';
      outcome = 'general';
      tone = 'coral';
      title = '일반수입신고 대상';
      sub = '물품가격 ' + money(usd) + '은 <b>$2,000을 넘어</b> <b>일반수입신고</b> 대상이에요. 물품가격이 $150을 넘으니 <b>과세가격 전체</b>(물품가격 + 국제운임 + 보험료)에 관세·부가세가 붙어요.';
      chips.push({ t: whenTxt, c: when === '2027' ? 'warn' : '' });
      chips.push({ t: originTxt + ' · 물품가격 ' + money(usd), c: '' });
      chips.push({ t: '$2,000 초과', c: 'risk' });
      chips.push({ t: '일반수입신고', c: 'risk' });
      chips.push({ t: '$150 초과 · 과세', c: 'risk' });
    }

    /* ── KPI ── */
    var procVal, procSub, procCls;
    if (outcome === 'list_ok') { procVal = '목록통관'; procSub = '통관목록 제출 · 수입신고 생략'; procCls = 'ok'; }
    else if (outcome === 'auth_needed') { procVal = '목록통관(조건부)'; procSub = '인증번호 6자리 확보 시 가능'; procCls = 'warn'; }
    else if (outcome === 'simplified') { procVal = '간이수입신고'; procSub = '목록통관 한도 초과 ~ $2,000 이하'; procCls = 'hi'; }
    else { procVal = '일반수입신고'; procSub = excluded ? '목록통관·간이신고 배제 품목' : '$2,000 초과'; procCls = 'risk'; }

    var limitSub = isUs ? '미국발 · 한미 FTA 특송 특례' : '그 외 국가 기준';
    if (isUs && excluded) limitSub = '미국발 (배제 품목은 면세 $150)';

    var taxVal, taxSub, taxCls;
    if (outcome === 'list_ok') { taxVal = '면제'; taxSub = '목록통관 소액 자가사용 — 관세·부가세 면제'; taxCls = 'ok'; }
    else if (outcome === 'auth_needed') {
      taxVal = '조건부';
      taxSub = usd > D.DUTY_FREE ? '전환 시 $150 초과 — 과세 위험' : '전환돼도 $150 이하 — 면세 가능';
      taxCls = 'warn';
    } else if (usd <= D.DUTY_FREE) { taxVal = '면세 가능'; taxSub = '$150 이하 자가사용 — 관세·부가세 면제 가능'; taxCls = 'ok'; }
    else { taxVal = '과세'; taxSub = '$150 초과 — 과세가격 전체에 관세·부가세'; taxCls = 'risk'; }

    var authVal, authSub, authCls;
    if (bucket === 'list') {
      if (when === '2026') {
        authVal = '기존 방식';
        authSub = '12-31 이전 신고 — 인증번호 없이 가능(신규·변경 P부호 제외)';
        authCls = 'hi';
      } else if (auth === 'yes') { authVal = '있음 · 준비됨'; authSub = '2027-01-01 이후 목록통관 필수 — 충족'; authCls = 'ok'; }
      else if (auth === 'no') { authVal = '아직 없음'; authSub = '2027-01-01 이후 목록통관 필수 — 발급 필요'; authCls = 'warn'; }
      else { authVal = '잘 모름'; authSub = '쇼핑몰·구매대행에 발급 여부 확인'; authCls = 'warn'; }
    } else if (bucket === 'simple') {
      authVal = '함께 제출';
      authSub = '전자상거래 전용 수입신고 — 부호·인증정보 확인';
      authCls = 'hi';
    } else {
      authVal = 'P부호 필요';
      authSub = '일반수입신고 전환 시 O부호 사용 불가';
      authCls = 'risk';
    }

    kpi = {
      proc: { v: procVal, s: procSub, cls: procCls },
      limit: { v: money(limit), s: limitSub, cls: 'hi' },
      tax: { v: taxVal, s: taxSub, cls: taxCls },
      auth: { v: authVal, s: authSub, cls: authCls }
    };

    /* ── 이유 행 ── */
    if (when === '2026') {
      reasons.push({
        ic: 'info', t: '신고일 2026-12-31 이전 — 기존 통관목록 서식',
        d: '12-31까지 목록 신고가 끝나면 일회용 인증번호 없는 화물도 기존 방식으로 접수될 수 있어요. 단, 2026-08-28 이후 신규 발급·정보변경 P부호는 인증번호가 적용돼요.'
      });
    } else {
      reasons.push({
        ic: bucket === 'list' ? 'warn' : 'info', t: '신고일 2027-01-01 이후 — 전자상거래 전용 통관목록',
        d: '기존 통관목록 서식은 2026-12-31까지만. 전용 통관목록·수입신고는 개인통관고유부호(P 또는 O)와 일회용 인증번호 6자리가 함께 일치해야 접수돼요.'
      });
    }
    reasons.push({
      ic: 'info',
      t: (isUs ? '미국에서 출발 — 목록통관 한도 $200' : '그 외 국가에서 출발 — 목록통관 한도 $150'),
      d: (isUs
        ? '한미 FTA 특송물품 통관 특례에 해당하는 물품이 물품가격 200달러 이하일 때. 실제 발송국이 미국이 아니면 150달러 기준이에요.'
        : '물품가격 150달러 이하이고 목록통관 배제 품목이 아니면 목록통관(수입신고 생략) 대상이에요.')
    });
    var krwNote = s.unit === 'krw' ? '원화 결제금액을 기준 환율 ' + Math.round(numOr(s.rate, DEFAULT.rate)).toLocaleString('ko-KR') + '원/$로 환산했어요. ' : '';
    if (excluded) {
      var freeAmt = usd <= D.DUTY_FREE;
      reasons.push({
        ic: freeAmt ? 'warn' : 'risk',
        t: '물품가격 ' + money(usd) + (freeAmt ? ' ≤ $150 — 면세 가능 금액' : ' > $150 — 과세 금액'),
        d: krwNote + '목록통관 배제 품목이라 수입신고가 되면 국가 구분 없이 물품가격 $150이 면세 기준이에요. ' +
          (isUs && usd > D.DUTY_FREE && usd <= D.LIMIT_US ? '미국발 $200 목록통관 한도는 배제 품목이라 적용되지 않아요.' : '')
      });
    } else if (usd <= limit) {
      reasons.push({
        ic: 'ok',
        t: '물품가격 ' + money(usd) + ' ≤ 한도 ' + money(limit) + ' — 금액 요건 통과',
        d: krwNote + '목록통관 기준은 우리나라로 오는 국제운임·보험료를 뺀 물품가격. 명백히 구분되지 않으면 포함해서 봐요.'
      });
    } else if (usd <= D.SIMPLE_MAX) {
      reasons.push({
        ic: 'warn',
        t: '물품가격 ' + money(usd) + ' > 한도 ' + money(limit) + ', $2,000 이하 — 간이수입신고 구간',
        d: krwNote + '목록통관 한도를 넘어 수입신고가 필요해요. 부가세 등은 물품가격 $150 초과 시 과세가격 전체에 부과돼요.'
      });
    } else {
      reasons.push({
        ic: 'risk',
        t: '물품가격 ' + money(usd) + ' > $2,000 — 일반수입신고 구간',
        d: krwNote + '2,000달러를 넘는 특송물품은 일반수입신고를 해야 해요.'
      });
    }
    if (excluded) {
      reasons.push({
        ic: 'risk', t: '목록통관 배제 품목 — 일반수입신고 대상',
        d: '특송고시 별표 1 목록통관 배제 품목은 별표 2 간이신고 배제에도 포함돼 금액과 무관하게 일반수입신고예요. 면세는 물품가격 $150 이하 자가사용일 때만 가능해요.'
      });
    } else {
      reasons.push({
        ic: 'ok', t: '일반 상품 — 목록통관 배제 품목 아님',
        d: '식품·건강기능식품·의약품·한약재·주류·담배·일부 화장품·검역대상 농림축수산물 등이 아니어야 해요.'
      });
    }
    if (bucket === 'list') {
      if (when === '2026') {
        reasons.push({
          ic: 'info', t: '일회용 인증번호 — 12-31까지는 없어도 기존 방식 가능',
          d: '2026-08-28 이후 신규 발급·정보변경 P부호라면 이미 인증번호가 필요할 수 있어요.'
        });
      } else if (auth === 'yes') {
        reasons.push({
          ic: 'ok', t: '일회용 인증번호 6자리 — 있음',
          d: '주문 건에 발급된 6자리를 쇼핑몰에 정확히 제공하세요. 다른 주문의 번호는 쓸 수 없어요.'
        });
      } else if (auth === 'no') {
        reasons.push({
          ic: 'risk', t: '일회용 인증번호 6자리 — 아직 없음',
          d: '2027-01-01 이후 목록통관에 필수. 출고 전에 쇼핑몰·구매대행·배송대행에 발급·재발급을 요청하세요.'
        });
      } else {
        reasons.push({
          ic: 'warn', t: '일회용 인증번호 6자리 — 확인 필요',
          d: '주문한 쇼핑몰 주문내역·문자·이메일에서 발급 여부를 확인하세요. 협력인정업체 주문은 쇼핑몰이 대신 받을 수 있어요.'
        });
      }
    } else {
      reasons.push({
        ic: 'info', t: '일회용 인증정보 — 수입신고에 함께 제출',
        d: '전자상거래 전용 수입신고에도 부호와 인증정보가 함께 들어가요. 일반수입신고로 전환하면 O부호는 쓸 수 없고 P부호가 필요해요.'
      });
    }

    /* ── 관부가세 ── */
    if (outcome === 'list_ok') {
      tax = {
        cls: 'ok', big: '관세·부가세 면제', pill: '면제',
        desc: '목록통관 요건을 충족하면 소액 자가사용 물품으로 <b>관세와 부가가치세가 모두 면제</b>돼요. ' +
          (when === '2027' ? '다만 일회용 인증번호가 없어 일반수입신고로 전환되면 $150 초과분은 과세될 수 있으니 꼭 챙기세요.' : '12-31까지 목록 신고가 끝나야 기존 방식으로 접수돼요.'),
        cells: [['물품가격', money(usd)], ['면세 기준', '목록통관 한도 ' + money(limit)], ['예상 관부가세', '면제']],
        badge: '면제'
      };
    } else if (outcome === 'auth_needed') {
      var over = usd > D.DUTY_FREE;
      tax = {
        cls: 'warn', big: over ? '인증번호 없으면 과세 위험' : '인증번호 없으면 지연·수수료 위험', pill: '조건부',
        desc: over
          ? '<b>' + money(usd) + '은 $150을 넘어요.</b> 인증번호가 없어 일반수입신고로 전환되면 관세·부가세가 붙을 수 있어요. 과세가격은 물품가격에 국제운임·보험료를 더한 금액이고, 세금은 그 전체에 부과돼요.'
          : '물품가격이 $150 이하라 일반수입신고로 전환돼도 자가사용이 인정되면 관세·부가세는 면제될 수 있어요. 다만 신고 대행 수수료·통관 지연은 생길 수 있어요.',
        cells: [['물품가격', money(usd)], [over ? '수입신고 면세 기준' : '면세 기준', '$150 (국가 무관)'], ['인증번호 확보 시', '목록통관 · 관세·부가세 면제']],
        badge: '조건부'
      };
    } else if (usd <= D.DUTY_FREE) {
      tax = {
        cls: 'ok', big: '관세·부가세 면제 가능', pill: '면세 가능',
        desc: '물품가격이 $150 이하이고 자가사용으로 인정되면 일반수입신고 대상이더라도 <b>관세·부가세는 면제</b>될 수 있어요. 다만 운송사·관세사 신고 대행 수수료나 보세창고료는 별도일 수 있어요.',
        cells: [['물품가격', money(usd)], ['면세 기준', '$150 이하 자가사용(국가 무관)'], ['예상 관부가세', '면제 가능']],
        badge: '면세 가능'
      };
    } else {
      tax = {
        cls: 'risk', big: '과세 대상', pill: '과세',
        desc: '물품가격이 $150을 넘으면 공제 없이 <b>전체 과세가격(물품가격 + 국제운임 + 보험료)</b>에 관세·부가세가 붙어요. 관세율은 품목·원산지에 따라 달라요.',
        cells: [['물품가격', money(usd)], ['과세 기준', '$150 초과'], ['과세가격', '물품가격 + 국제운임 + 보험료']],
        badge: '과세'
      };
    }

    var priceTxtPlain = s.unit === 'krw'
      ? won(numOr(s.price, 0)) + ' (약 ' + money(usd) + ', 환율 ' + Math.round(numOr(s.rate, DEFAULT.rate)).toLocaleString('ko-KR') + '원/$)'
      : money(usd);
    var share = [
      '[직구통관체크] 2027 전자상거래 통관 판정',
      '· 신고 예정일: ' + (when === '2026' ? '2026-12-31 이전 (기존 통관목록)' : '2027-01-01 이후 (전자상거래 전용 통관목록)'),
      '· 발송국: ' + (isUs ? '미국' : '그 외 국가') + ' · 물품가격: ' + priceTxtPlain,
      '· 품목: ' + (excluded ? '목록통관 배제 품목' : '일반 상품') + ' · 일회용 인증번호 6자리: ' + (auth === 'yes' ? '있어요' : (auth === 'no' ? '아직 없어요' : '잘 모름')),
      '→ 판정: ' + title,
      '· 이유: ' + stripTags(sub),
      '· 관부가세: ' + tax.big + ' — ' + stripTags(tax.desc).split('. ')[0] + '.',
      '· 통관 절차: ' + procVal + ' / 목록통관 한도 ' + money(limit),
      '※ 관세사·법률 자문이 아닌 참고용 판정이며 최종 과세·통관 판단은 관세청 기준입니다. (확인일 2026-12-20)',
      'https://hjj33776-lgtm.github.io/customs-pass/'
    ].join('\n');

    return {
      usd: usd, limit: limit, when: when, excluded: excluded, auth: auth, bucket: bucket,
      outcome: outcome, tone: tone, title: title, sub: sub, chips: chips, kpi: kpi,
      reasons: reasons, tax: tax, share: share,
      priceTxtPlain: priceTxtPlain,
      originTxt: originTxt, whenTxt: whenTxt
    };
  }

  /* ── 화면 반영 ─────────────────────────────────────────────── */
  function onOff(el, on) {
    if (!el) return;
    el.classList.toggle('is-on', on);
    if (el.getAttribute('role') === 'radio') el.setAttribute('aria-checked', on ? 'true' : 'false');
  }
  function setBox(id, base, cls) {
    var el = $(id);
    if (!el) return;
    el.classList.remove('ok', 'warn', 'risk', 'hi');
    if (cls) el.classList.add(cls);
  }

  function render(syncInputs) {
    var r = judge(state);

    qsa('.opt[data-origin]').forEach(function (b) { onOff(b, b.getAttribute('data-origin') === state.origin); });
    qsa('.opt[data-item]').forEach(function (b) { onOff(b, b.getAttribute('data-item') === state.item); });
    qsa('.opt[data-auth]').forEach(function (b) { onOff(b, b.getAttribute('data-auth') === state.auth); });
    qsa('.when-seg button[data-when]').forEach(function (b) { b.setAttribute('aria-pressed', b.getAttribute('data-when') === state.when ? 'true' : 'false'); });
    qsa('.unit-seg button[data-unit]').forEach(function (b) { b.setAttribute('aria-pressed', b.getAttribute('data-unit') === state.unit ? 'true' : 'false'); });
    qsa('.qchip[data-price]').forEach(function (b) {
      b.setAttribute('aria-pressed', state.unit === 'usd' && Number(b.getAttribute('data-price')) === Number(state.price) ? 'true' : 'false');
    });

    if ($('cur-sym')) $('cur-sym').textContent = state.unit === 'krw' ? '₩' : '$';
    if (syncInputs !== false) {
      if ($('price')) $('price').value = state.unit === 'krw' ? Math.round(state.price) : Math.round(state.price * 100) / 100;
      if ($('rate')) $('rate').value = state.rate;
    }
    if ($('krw-row')) $('krw-row').hidden = state.unit !== 'krw';
    if ($('krw-eq')) $('krw-eq').textContent = '≈ ' + money(r.usd);
    var priceInput = $('price');
    if (priceInput) {
      priceInput.step = state.unit === 'krw' ? '100' : '1';
      priceInput.setAttribute('aria-label', state.unit === 'krw' ? '물품가격(원)' : '물품가격(달러)');
    }

    var v = $('verdict');
    if (v) v.setAttribute('data-tone', r.tone);
    if ($('v-when')) $('v-when').textContent = state.when === '2026' ? '신고일 2026-12-31 이전' : '신고일 2027-01-01 이후';
    if ($('v-main')) $('v-main').textContent = r.title;
    if ($('v-sub')) $('v-sub').innerHTML = r.sub;
    if ($('v-chips')) {
      $('v-chips').innerHTML = r.chips.map(function (c) {
        return '<span class="vchip' + (c.c ? ' ' + c.c : '') + '">' + esc(c.t) + '</span>';
      }).join('');
    }

    if ($('k-proc')) $('k-proc').textContent = r.kpi.proc.v;
    if ($('k-proc-s')) $('k-proc-s').textContent = r.kpi.proc.s;
    setBox('k-proc-box', 'kpi', r.kpi.proc.cls);
    if ($('k-limit')) $('k-limit').textContent = r.kpi.limit.v;
    if ($('k-limit-s')) $('k-limit-s').textContent = r.kpi.limit.s;
    setBox('k-limit-box', 'kpi', r.kpi.limit.cls);
    if ($('k-tax')) $('k-tax').textContent = r.kpi.tax.v;
    if ($('k-tax-s')) $('k-tax-s').textContent = r.kpi.tax.s;
    setBox('k-tax-box', 'kpi', r.kpi.tax.cls);
    if ($('k-auth')) $('k-auth').textContent = r.kpi.auth.v;
    if ($('k-auth-s')) $('k-auth-s').textContent = r.kpi.auth.s;
    setBox('k-auth-box', 'kpi', r.kpi.auth.cls);

    if ($('reason-rows')) {
      $('reason-rows').innerHTML = r.reasons.map(function (x) {
        return '<div class="rrow"><span class="ric ' + x.ic + '">' + (x.ic === 'ok' ? '✓' : (x.ic === 'risk' ? '!' : (x.ic === 'warn' ? '△' : 'i'))) + '</span>' +
          '<div><span class="rt">' + esc(x.t) + '</span><span class="rd">' + x.d + '</span></div></div>';
      }).join('');
    }

    if ($('tax-badge')) $('tax-badge').textContent = r.tax.badge;
    if ($('tax-out')) {
      $('tax-out').innerHTML =
        '<div class="tax-big ' + r.tax.cls + '">' + esc(r.tax.big) + ' <span class="tpill">' + esc(r.tax.pill) + '</span></div>' +
        '<p class="tax-desc">' + r.tax.desc + '</p>' +
        '<div class="tax-grid">' + r.tax.cells.map(function (c) {
          return '<div class="tax-cell"><span>' + esc(c[0]) + '</span><b>' + esc(c[1]) + '</b></div>';
        }).join('') + '</div>' +
        '<a class="tax-link" href="https://customs.go.kr/kcs/ad/tax/BuyTaxCalculation.do?mi=808" target="_blank" rel="noopener">관세청 해외직구물품 예상세액 조회 →</a>' +
        '<p class="tax-note">실제 세액은 품목별 관세율·원산지·통관 시점 고시환율로 정해져요. 최종 과세·통관 판단은 관세청 기준!</p>';
    }
    return r;
  }

  /* ── 공유 텍스트 ───────────────────────────────────────────── */
  function shareText() {
    return judge(state).share;
  }
  var toastTimer = null;
  function toast(msg) {
    var t = $('toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove('show'); }, 2200);
  }
  function copyText(txt) {
    function ok() { toast('공유 텍스트를 복사했어요'); }
    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = txt;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      ta.style.top = '0';
      document.body.appendChild(ta);
      ta.select();
      var done = false;
      try { done = document.execCommand('copy'); } catch (e) { done = false; }
      document.body.removeChild(ta);
      if (done) ok(); else toast('복사가 안 되면 화면의 요약을 길게 눌러 선택해 주세요');
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(ok, fallback);
    } else {
      fallback();
    }
  }

  /* ── D-day ─────────────────────────────────────────────────── */
  function renderDday() {
    var today = todayISO();
    var d1 = dday(D.EFFECTIVE, today);
    var d0 = dday(D.OLD_END, today);
    if ($('dl-today')) $('dl-today').textContent = today;
    if ($('dl-days')) $('dl-days').textContent = d1.label;
    if ($('dl-days-label')) {
      $('dl-days-label').textContent = d1.phase === 'before'
        ? '2027-01-01 전자상거래 전용 통관목록 시행까지'
        : (d1.phase === 'day' ? '2027-01-01 전자상거래 전용 통관목록 시행일' : '2027-01-01 전자상거래 전용 통관목록 시행 후');
    }
    if ($('hero-art-dday')) $('hero-art-dday').textContent = d1.label;
    if ($('hero-dday')) {
      $('hero-dday').textContent = d1.phase === 'before'
        ? '2027-01-01 시행까지 ' + d1.label
        : (d1.phase === 'day' ? '2027-01-01 시행 D-DAY' : '2027-01-01 시행 · ' + d1.label);
    }
    if ($('hero-dday-old')) {
      $('hero-dday-old').textContent = d0.phase === 'before'
        ? '기존 통관목록 서식 12-31 종료 · ' + d0.label
        : '기존 통관목록 서식 12-31 종료';
    }
    return { effective: d1, old: d0, today: today };
  }

  /* ── 체크리스트 ────────────────────────────────────────────── */
  function loadChecks() {
    var arr = [];
    try {
      arr = JSON.parse(localStorage.getItem(CHECK_KEY) || '[]') || [];
    } catch (e) { arr = []; }
    if (!Array.isArray(arr)) arr = [];
    return arr;
  }
  function saveChecks(arr) {
    try { localStorage.setItem(CHECK_KEY, JSON.stringify(arr)); } catch (e) { /* 저장 불가 환경 무시 */ }
  }
  function updateChecks() {
    var n = 0;
    for (var i = 1; i <= CHECK_TOTAL; i++) {
      var cb = $('cl' + i);
      if (cb && cb.checked) n++;
    }
    if ($('cl-count')) $('cl-count').textContent = n + ' / ' + CHECK_TOTAL + ' 완료';
    if ($('cl-bar-i')) $('cl-bar-i').style.width = Math.round(n / CHECK_TOTAL * 100) + '%';
    return n;
  }
  function initChecks() {
    var saved = loadChecks();
    for (var i = 1; i <= CHECK_TOTAL; i++) {
      (function (idx) {
        var cb = $('cl' + idx);
        if (!cb) return;
        cb.checked = saved.indexOf(idx) !== -1;
        cb.addEventListener('change', function () {
          var arr = loadChecks().filter(function (v) { return v !== idx; });
          if (cb.checked) arr.push(idx);
          arr.sort(function (a, b) { return a - b; });
          saveChecks(arr);
          updateChecks();
        });
      })(i);
    }
    if ($('cl-reset')) {
      $('cl-reset').addEventListener('click', function () {
        for (var j = 1; j <= CHECK_TOTAL; j++) { if ($('cl' + j)) $('cl' + j).checked = false; }
        saveChecks([]);
        updateChecks();
        toast('체크를 비웠어요');
      });
    }
    updateChecks();
  }

  /* ── 바인딩 ────────────────────────────────────────────────── */
  function bind() {
    qsa('.opt[data-origin]').forEach(function (b) {
      b.addEventListener('click', function () { state.origin = b.getAttribute('data-origin'); render(); });
    });
    qsa('.opt[data-item]').forEach(function (b) {
      b.addEventListener('click', function () { state.item = b.getAttribute('data-item'); render(); });
    });
    qsa('.opt[data-auth]').forEach(function (b) {
      b.addEventListener('click', function () { state.auth = b.getAttribute('data-auth'); render(); });
    });
    qsa('.when-seg button[data-when]').forEach(function (b) {
      b.addEventListener('click', function () { state.when = b.getAttribute('data-when'); render(); });
    });
    qsa('.unit-seg button[data-unit]').forEach(function (b) {
      b.addEventListener('click', function () {
        var next = b.getAttribute('data-unit');
        if (next === state.unit) return;
        var rate = Math.max(1, numOr(state.rate, DEFAULT.rate));
        if (next === 'krw') {
          state.price = Math.round(Math.max(0, numOr(state.price, 0)) * rate);
        } else {
          state.price = Math.round(Math.max(0, numOr(state.price, 0)) / rate * 100) / 100;
        }
        state.unit = next;
        render(true);
      });
    });
    if ($('price')) {
      $('price').addEventListener('input', function () {
        var v = parseFloat(this.value);
        if (!isFinite(v) || v < 0) v = 0;
        if (v > 100000000) v = 100000000;
        state.price = v;
        render(false);
      });
      $('price').addEventListener('blur', function () {
        if (this.value === '' || !isFinite(parseFloat(this.value))) { state.price = 0; render(true); }
      });
    }
    if ($('rate')) {
      $('rate').addEventListener('input', function () {
        var v = parseFloat(this.value);
        if (!isFinite(v) || v < 500 || v > 3000) return;
        state.rate = v;
        render(false);
      });
      $('rate').addEventListener('blur', function () {
        var v = parseFloat(this.value);
        if (!isFinite(v) || v < 500 || v > 3000) { state.rate = DEFAULT.rate; }
        this.value = state.rate;
        render(false);
      });
    }
    qsa('.qchip[data-price]').forEach(function (b) {
      b.addEventListener('click', function () {
        state.unit = 'usd';
        state.price = Number(b.getAttribute('data-price'));
        render(true);
      });
    });
    if ($('reset')) {
      $('reset').addEventListener('click', function () {
        state = clone(DEFAULT);
        render(true);
        toast('처음 값으로 되돌렸어요');
      });
    }
    if ($('share-btn')) $('share-btn').addEventListener('click', function () { copyText(shareText()); });
    if ($('share-btn2')) $('share-btn2').addEventListener('click', function () { copyText(shareText()); });
    if ($('print-btn')) $('print-btn').addEventListener('click', function () { window.print(); });
    if ($('print-btn2')) $('print-btn2').addEventListener('click', function () { window.print(); });
  }

  function init() {
    bind();
    initChecks();
    renderDday();
    render(true);
    if ($('print-date')) $('print-date').textContent = new Date().toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();

  /* 외부 검증용 (읽기 전용) */
  window.CustomsPass = {
    D: D,
    limitFor: limitFor,
    toUsd: toUsd,
    judge: judge,
    dday: dday,
    todayISO: todayISO,
    money: money,
    state: function () { return clone(state); },
    setState: function (s) { Object.assign(state, s || {}); return render(true); },
    shareText: shareText,
    reset: function () { state = clone(DEFAULT); return render(true); },
    render: render,
    renderDday: renderDday
  };
})();
