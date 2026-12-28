import json


def render_admin_page(page: str, entity_id: str | None = None) -> str:
    config = json.dumps({"page": page, "entityId": entity_id}, ensure_ascii=False)
    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Pakit Admin</title>
  <style>
    :root {{ color-scheme: dark; --bg:#11131a; --panel:#1b1e29; --line:#303545;
      --text:#f4f5f8; --muted:#9da5ba; --accent:#8ea2ff; }}
    * {{ box-sizing:border-box }} body {{ margin:0; background:var(--bg); color:var(--text);
      font-family:system-ui,-apple-system,sans-serif }}
    header {{ position:sticky;top:0;background:#11131aee;border-bottom:1px solid var(--line);
      padding:18px 24px;display:flex;gap:24px;align-items:center;z-index:2 }}
    header strong {{font-size:20px}} nav a {{color:var(--muted);text-decoration:none;margin-right:16px}}
    main {{max-width:1280px;margin:0 auto;padding:28px 24px 60px}}
    h1 {{font-size:28px;margin:0 0 22px}} h2 {{font-size:19px;margin:28px 0 12px}}
    .cards {{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}}
    .card,.panel {{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px}}
    .label {{color:var(--muted);font-size:13px}} .value {{font-size:27px;font-weight:800;margin-top:7px}}
    .grid {{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}}
    table {{width:100%;border-collapse:collapse;font-size:14px}} th,td {{text-align:left;padding:11px 9px;
      border-bottom:1px solid var(--line);white-space:nowrap}} th {{color:var(--muted)}}
    .scroll {{overflow:auto}} a {{color:var(--accent)}} input,select,button {{background:#151823;color:var(--text);
      border:1px solid var(--line);border-radius:8px;padding:10px}} button {{cursor:pointer;background:#536de8}}
    form {{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px}} pre {{white-space:pre-wrap;word-break:break-word;
      background:#0d0f15;border-radius:10px;padding:16px;max-height:70vh;overflow:auto}}
    .toggle {{display:inline-flex;align-items:center;gap:6px;color:#9aa4bf;font-size:13px;white-space:nowrap}}
    .toggle input {{width:auto;margin:0}}
    .error {{color:#ff9da7}} .pill {{display:inline-block;padding:4px 8px;border-radius:99px;background:#282d3d;
      margin:2px;font-size:12px}} .hint {{color:var(--muted);font-size:12px;margin-top:8px;line-height:1.5}}
    .card.main {{border-color:var(--accent);background:#232845}} .card.main .value {{font-size:36px;color:var(--accent)}}
    button.ghost {{background:#151823}} tfoot td {{font-weight:700;border-top:2px solid var(--line)}} td.conv,th.conv {{background:#232845}} td.rate {{color:var(--accent);font-weight:800}}
    .split {{border-left:1px solid var(--line)}} th.group {{color:var(--text);font-size:12px;border-bottom:none}} @media(max-width:700px){{header{{display:block}}nav{{margin-top:10px}}}}
  </style>
</head>
<body>
<header><strong>Pakit Admin</strong><nav><a href="/admin">대시보드</a><a href="/admin/results">전체 결과</a><a href="/admin/analytics">통계</a><a href="/admin/payments">결제 내역</a><a href="/admin/users">로그인 유저</a><a href="/admin/paid-reports">유료 결과</a></nav></header>
<main id="app"><p class="label">불러오는 중…</p></main>
<script>
const CONFIG = {config};
const app = document.querySelector('#app');
const esc = value => String(value ?? '-').replace(/[&<>"']/g, ch => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[ch]));
const pct = value => value == null ? '계측 전/데이터 없음' : `${{value}}%`;
const fraction = (value,total) => `${{value}} / ${{total}}`;
const dt = value => value ? new Date(value).toLocaleString('ko-KR') : '-';
const money = (value,currency='KRW') => `${{Number(value).toLocaleString('ko-KR')}} ${{currency}}`;
const linkPills = (values,prefix) => values.length ? values.map(value=>`<a class="pill" href="${{prefix}}${{encodeURIComponent(value)}}">${{esc(value)}}</a>`).join('') : '-';
async function api(path, options) {{ const response = await fetch(path, options); if(!response.ok) throw new Error(`${{response.status}} ${{await response.text()}}`); return response.json(); }}
function dist(title, items) {{ return `<section class="panel"><h2>${{esc(title)}}</h2>${{items.length ? items.map(x=>`<div>${{esc(x.key)}} <b>${{x.count}}</b> <span class="label">(${{x.ratio}}%)</span></div>`).join('') : '<p class="label">데이터 없음</p>'}}</section>`; }}
const seoulToday = () => new Date().toLocaleDateString('sv-SE',{{timeZone:'Asia/Seoul'}});
const shiftDay = (iso,days) => {{ const d=new Date(iso+'T00:00:00Z'); d.setUTCDate(d.getUTCDate()+days); return d.toISOString().slice(0,10); }};
const num = value => Number(value).toLocaleString('ko-KR');
const rate = value => value == null ? '-' : `${{value}}%`;
function fillForm(form,params) {{ for(const [key,value] of params){{ const el=form.elements[key]; if(!el) continue; if(el.type==='checkbox') el.checked=value==='1'; else el.value=value; }} }}
function testToggle() {{ return `<label class="toggle"><input type="checkbox" name="include_test_accounts" value="1"> 테스트 계정 포함</label>`; }}
function metricCells(x) {{ return `<td class="conv">${{num(x.new_results)}}</td><td class="conv">${{num(x.converted_results)}}</td><td class="conv rate">${{rate(x.conversion_rate)}}</td><td class="split">${{num(x.compatibility_people)}}</td><td>${{num(x.compatibility_pairs)}}</td><td>${{num(x.result_views)}}</td>`; }}
function paymentCells(p) {{
  const count = n => n == null ? '<span class="label">미수집</span>' : num(n);
  return `<td class="split">${{count(p.purchase_clicks)}}</td><td>${{count(p.converted_results)}}</td><td class="rate">${{rate(p.payment_rate)}}</td><td>${{num(p.paid_orders)}}</td><td>${{num(p.revenue_krw)}}원</td>`;
}}
function paymentRow(day,x) {{
  return `<tr><td>${{esc(day)}}</td>${{paymentCells(x.personal)}}${{paymentCells(x.compatibility)}}</tr>`;
}}
async function dashboard(query=location.search) {{
  const d=await api('/api/admin/dashboard?'+new URLSearchParams(query)); const s=d.summary;
  const card=(label,value,hint,main='')=>`<div class="card ${{main}}"><div class="label">${{label}}</div><div class="value">${{value}}</div><div class="hint">${{hint}}</div></div>`;
  app.innerHTML=`<h1>운영 대시보드</h1>
  <form id="period"><input name="date_from" type="date" value="${{esc(d.date_from)}}"><input name="date_to" type="date" value="${{esc(d.date_to)}}"><button>조회</button>
    <button type="button" class="ghost" data-days="1">오늘</button><button type="button" class="ghost" data-days="7">최근 7일</button><button type="button" class="ghost" data-days="30">최근 30일</button></form>
  <p class="label">${{esc(d.date_from)}} ~ ${{esc(d.date_to)}} (서울 기준) · 누적 결과 ${{num(d.total_results)}}건</p>
  <div class="cards">
    ${{card('신규 → 궁합 전환',rate(s.conversion_rate),`기간에 결과를 만든 ${{num(s.new_results)}}명 중 <b>${{num(s.converted_results)}}명</b>이 지금까지 궁합을 한 번 이상 봤어요`,'main')}}
    ${{card('신규 결과',`${{num(s.new_results)}}명`,'기간에 테스트를 완료한 사람')}}
    ${{card('궁합 본 사람',`${{num(s.compatibility_people)}}명`,'기간에 열린 궁합에 나온 서로 다른 사람 (신규·기존, 내 쪽·친구 쪽 모두)')}}
    ${{card('궁합 쌍',`${{num(s.compatibility_pairs)}}쌍`,'기간에 열린 서로 다른 두 사람 조합 (A→B, B→A, 재방문 모두 1쌍)')}}
    ${{card('결과 조회',`${{num(s.result_views)}}회`,'결과 페이지가 열린 횟수')}}
  </div>
  <h2>상품별 결제</h2>
  <div class="grid">
    ${{[['개인 비밀 사용 설명서',s.personal,'상품 카드·예시의 구매 버튼'],['케미 관계 설명서',s.compatibility,'결제 카드·팁·갈등에서 구매 진입']].map(([name,p,source])=>card(name,
      `${{num(p.revenue_krw)}}원 · ${{num(p.paid_orders)}}건`,
      `${{source}}<br>${{p.clicks_from ? `구매 진입 <b>${{num(p.purchase_clicks)}}</b> → 결제한 결과 <b>${{num(p.converted_results)}}</b> · 전환율 <b>${{rate(p.payment_rate)}}</b>${{p.clicks_from>d.date_from ? '<br>클릭·전환은 '+esc(p.clicks_from)+'부터 집계' : ''}}` : '구매 진입 기록 미수집'}}`)).join('')}}
  </div>
  <h2>일별 결제</h2><div class="panel scroll"><table><thead>
  <tr><th></th><th class="conv group" colspan="5">개인 비밀 사용 설명서</th><th class="split group" colspan="5">케미 관계 설명서</th></tr>
  <tr><th>날짜</th>${{'<th class="split">구매 진입</th><th>진입 후 결제</th><th>전환율</th><th>승인 건수</th><th>매출</th>'.repeat(2)}}</tr></thead>
  <tbody>${{d.daily.slice().reverse().map(x=>paymentRow(x.date,x)).join('')}}</tbody>
  <tfoot>${{paymentRow('기간 전체',s)}}</tfoot></table>
  <p class="hint">· 구매 진입은 상품별로 같은 내 결과의 반복 클릭을 한 번만 세요. 진입 후 결제는 클릭 이후 지금까지 같은 상품을 결제한 결과 수예요. 케미는 상대도 같아야 해요.<br>· 전환율은 진입 후 결제 ÷ 구매 진입이에요. 승인 건수와 매출은 실제 승인일 기준이라 클릭일과 다를 수 있어요.<br>· 운영자 계정의 승인과 연결된 운영자 결과의 클릭은 제외해요. 미수집 기간에도 승인 건수와 매출은 표시해요.</p></div>
  <h2>일별 활동</h2><div class="panel scroll"><table><thead><tr><th></th><th class="conv group" colspan="3">신규 → 궁합 전환</th><th class="split group" colspan="3">그날 궁합·조회 활동</th></tr><tr><th>날짜</th><th class="conv">신규 결과</th><th class="conv">그중 궁합 본 사람</th><th class="conv">전환율</th><th class="split">궁합 본 사람</th><th>궁합 쌍</th><th>결과 조회</th></tr></thead>
  <tbody>${{d.daily.slice().reverse().map(x=>`<tr><td>${{esc(x.date)}}</td>${{metricCells(x)}}</tr>`).join('')}}</tbody>
  <tfoot><tr class="total"><td>기간 전체</td>${{metricCells(s)}}</tr></tfoot></table>
  <p class="hint">· 전환은 그날 만든 결과가 <b>지금까지</b> 궁합에 나온 적이 있는지 보는 값이라, 최근 날짜는 시간이 지나며 올라갈 수 있어요.<br>· 같은 사람·쌍이 여러 날에 나올 수 있어서 궁합 본 사람·궁합 쌍은 일별 합과 기간 전체 값이 다를 수 있어요.</p></div>
  <h2>기간 분포 <span class="label">신규 결과·기간 궁합 기준</span></h2>
  <div class="grid">${{dist('MBTI 상위',d.top_mbti)}}${{dist('장난감 상위',d.top_characters)}}${{dist('키워드 상위',d.top_tags)}}${{dist('궁합 조합 상위',d.top_compatibility_pairs)}}</div>`;
  const form=document.querySelector('#period');
  const load=params=>{{ history.replaceState(null,'','?'+params); dashboard('?'+params).catch(error=>{{app.innerHTML=`<p class="error">불러오지 못했습니다: ${{esc(error.message)}}</p>`}}); }};
  form.addEventListener('submit',event=>{{ event.preventDefault(); load(new URLSearchParams(new FormData(form))); }});
  form.querySelectorAll('[data-days]').forEach(button=>button.addEventListener('click',()=>{{ const to=seoulToday(); load(new URLSearchParams({{date_from:shiftDay(to,1-Number(button.dataset.days)),date_to:to}})); }}));
}}
async function results(query='') {{
  const params = new URLSearchParams(query);
  const d = await api('/api/admin/results?' + params);
  app.innerHTML=`<h1>전체 결과 <span class="label">${{d.total}}건</span></h1>
  <form id="search">
    <input name="result_code" placeholder="결과 코드"><input name="nickname" placeholder="닉네임">
    <input name="mbti" placeholder="MBTI"><input name="character_id" placeholder="장난감 ID">
    <input name="tag" placeholder="키워드"><input name="date_from" type="date"><input name="date_to" type="date">
    <input name="assessment_version" placeholder="문항 버전"><input name="content_version" placeholder="콘텐츠 버전">
    <select name="has_compatibility"><option value="">궁합 전체</option><option value="true">궁합 있음</option><option value="false">궁합 없음</option></select>
    <select name="sort"><option value="newest">최신순</option><option value="oldest">오래된순</option></select><button>검색</button>
  </form>
  <div class="panel scroll"><table><thead><tr><th>생성</th><th>코드</th><th>닉네임</th><th>MBTI</th><th>결과</th><th>키워드</th><th>축 점수</th><th>버전</th><th>조회</th><th>궁합</th></tr></thead><tbody>${{d.items.map(x=>`<tr><td>${{new Date(x.created_at).toLocaleString('ko-KR')}}</td><td><a href="/admin/results/${{esc(x.result_code)}}">${{esc(x.result_code)}}</a></td><td>${{esc(x.nickname)}}</td><td>${{esc(x.mbti)}}</td><td>${{esc(x.result_name)}}</td><td>${{x.tags.map(t=>`<span class="pill">${{esc(t)}}</span>`).join('')}}</td><td>${{Object.values(x.axis_scores).join(' / ')}}</td><td>${{esc(x.assessment_version)}}<br>${{esc(x.content_version)}}</td><td>${{x.view_count}}</td><td>${{x.compatibility_count}}</td></tr>`).join('')}}</tbody></table></div>
  <p><button id="prev" ${{d.page<=1?'disabled':''}}>이전</button> <span class="label">${{d.page}} / ${{d.pages || 1}}</span> <button id="next" ${{d.page>=d.pages?'disabled':''}}>다음</button></p>`;
  const form=document.querySelector('#search');
  for(const [key,value] of params) if(form.elements[key]) form.elements[key].value=value;
  form.addEventListener('submit',e=>{{e.preventDefault();const q=new URLSearchParams(new FormData(e.target));for(const [k,v] of [...q])if(!v)q.delete(k);q.delete('page');results(q)}});
  document.querySelector('#prev').addEventListener('click',()=>{{params.set('page',String(d.page-1));results(params)}});
  document.querySelector('#next').addEventListener('click',()=>{{params.set('page',String(d.page+1));results(params)}});
}}
async function detail() {{ const d=await api('/api/admin/results/'+encodeURIComponent(CONFIG.entityId)); app.innerHTML=`<h1>${{esc(d.result_code)}} 상세</h1><div class="cards"><div class="card"><div class="label">닉네임</div><div class="value">${{esc(d.nickname)}}</div></div><div class="card"><div class="label">공개 조회</div><div class="value">${{d.usage.view_count}}</div></div><div class="card"><div class="label">궁합</div><div class="value">${{d.usage.compatibility_count}}</div></div></div><h2>생성 당시 스냅샷</h2><pre id="snapshot"></pre>`;document.querySelector('#snapshot').textContent=JSON.stringify(d,null,2); }}

async function payments(query='') {{
  const params=new URLSearchParams(query);const d=await api('/api/admin/payments?'+params);
  app.innerHTML=`<h1>결제 내역 <span class="label">${{d.total}}건</span></h1><form id="search"><input name="order_id" placeholder="주문번호"><input name="user_id" type="number" min="1" placeholder="사용자 ID"><input name="product_code" placeholder="상품 코드"><select name="status"><option value="">상태 전체</option><option>CREATED</option><option>READY</option><option>APPROVED</option><option>CANCELED</option><option>FAILED</option></select><input name="date_from" type="date"><input name="date_to" type="date">${{testToggle()}}<button>검색</button></form><div class="panel scroll"><table><thead><tr><th>생성</th><th>주문번호</th><th>상품</th><th>사용자</th><th>금액</th><th>상태</th><th>승인</th><th>유료 결과</th></tr></thead><tbody>${{d.items.map(x=>`<tr><td>${{dt(x.created_at)}}</td><td><a href="/admin/payments/${{encodeURIComponent(x.order_id)}}">${{esc(x.order_id)}}</a></td><td>${{esc(x.product_name)}}<br><span class="label">${{esc(x.product_code)}}</span></td><td><a href="/admin/users/${{x.user_id}}">${{x.user_id}}</a></td><td>${{money(x.amount,x.currency)}}</td><td><span class="pill">${{esc(x.status)}}</span></td><td>${{dt(x.approved_at)}}</td><td>${{x.report_code?`<a href="/admin/paid-reports/${{encodeURIComponent(x.report_code)}}">${{esc(x.report_code)}}</a>`:'-'}}</td></tr>`).join('')}}</tbody></table></div><p><button id="prev" ${{d.page<=1?'disabled':''}}>이전</button> <span class="label">${{d.page}} / ${{d.pages||1}}</span> <button id="next" ${{d.page>=d.pages?'disabled':''}}>다음</button></p>`;
  const form=document.querySelector('#search');fillForm(form,params);
  form.addEventListener('submit',e=>{{e.preventDefault();const q=new URLSearchParams(new FormData(e.target));for(const [k,v] of [...q])if(!v)q.delete(k);q.delete('page');payments(q)}});
  document.querySelector('#prev').addEventListener('click',()=>{{params.set('page',String(d.page-1));payments(params)}});document.querySelector('#next').addEventListener('click',()=>{{params.set('page',String(d.page+1));payments(params)}});
}}

async function paymentDetail() {{
  const d=await api('/api/admin/payments/'+encodeURIComponent(CONFIG.entityId));
  app.innerHTML=`<h1>결제 상세</h1><div class="cards"><div class="card"><div class="label">상태</div><div class="value">${{esc(d.status)}}</div></div><div class="card"><div class="label">금액</div><div class="value">${{money(d.amount,d.currency)}}</div></div><div class="card"><div class="label">사용자</div><div class="value"><a href="/admin/users/${{d.user_id}}">${{d.user_id}}</a></div></div></div><div class="panel"><p><span class="label">주문번호</span><br>${{esc(d.order_id)}}</p><p><span class="label">상품</span><br>${{esc(d.product_name)}} (${{esc(d.product_code)}})</p><p><span class="label">생성 / 승인</span><br>${{dt(d.created_at)}} / ${{dt(d.approved_at)}}</p><p><span class="label">카카오 TID / AID</span><br>${{esc(d.kakaopay_tid)}} / ${{esc(d.kakaopay_aid)}}</p><p><span class="label">결제 수단</span><br>${{esc(d.payment_method_type)}}</p><p><span class="label">유료 결과</span><br>${{d.report_code?`<a href="/admin/paid-reports/${{encodeURIComponent(d.report_code)}}">${{esc(d.report_code)}}</a>`:'-'}}</p>${{d.status==='APPROVED'&&d.product_code==='romantic-report-v1'?'<p><button id="refresh-report">최신 버전으로 재생성</button><br><span class="label">이 주문만 현재 프롬프트·프로필·모델 버전의 보고서로 교체합니다. 기존 보고서는 보존됩니다.</span></p>':''}}</div><h2>구매 스냅샷</h2><pre id="payload"></pre>`;document.querySelector('#payload').textContent=JSON.stringify(d.product_payload,null,2);
  const button=document.querySelector('#refresh-report');if(button)button.addEventListener('click',async()=>{{if(!confirm('이 주문의 관계 설명서를 최신 버전으로 재생성할까요?'))return;button.disabled=true;button.textContent='생성 중…';try{{const report=await api('/api/admin/payments/'+encodeURIComponent(CONFIG.entityId)+'/relationship-report/refresh',{{method:'POST'}});location.href='/admin/paid-reports/'+encodeURIComponent(report.report_code)}}catch(error){{button.disabled=false;button.textContent='최신 버전으로 재생성';alert('재생성하지 못했습니다: '+error.message)}}}});
}}

async function users(query='') {{
  const params=new URLSearchParams(query);const d=await api('/api/admin/users?'+params);
  app.innerHTML=`<h1>로그인 유저 <span class="label">${{d.total}}명</span></h1><form id="search"><input name="user_id" type="number" min="1" placeholder="사용자 ID">${{testToggle()}}<button>검색</button></form><div class="panel scroll"><table><thead><tr><th>가입</th><th>사용자 ID</th><th>최근 로그인</th><th>연결 결과</th><th>결제 성공</th><th>누적 결제</th><th>유료 결과</th></tr></thead><tbody>${{d.items.map(x=>`<tr><td>${{dt(x.created_at)}}</td><td><a href="/admin/users/${{x.user_id}}">${{x.user_id}}</a></td><td>${{dt(x.last_logged_in_at)}}</td><td>${{x.result_count}}</td><td>${{x.approved_payment_count}}</td><td>${{money(x.total_paid_amount)}}</td><td>${{x.report_count}}</td></tr>`).join('')}}</tbody></table></div><p><button id="prev" ${{d.page<=1?'disabled':''}}>이전</button> <span class="label">${{d.page}} / ${{d.pages||1}}</span> <button id="next" ${{d.page>=d.pages?'disabled':''}}>다음</button></p>`;
  const form=document.querySelector('#search');fillForm(form,params);form.addEventListener('submit',e=>{{e.preventDefault();const q=new URLSearchParams(new FormData(e.target));for(const [k,v] of [...q])if(!v)q.delete(k);q.delete('page');users(q)}});document.querySelector('#prev').addEventListener('click',()=>{{params.set('page',String(d.page-1));users(params)}});document.querySelector('#next').addEventListener('click',()=>{{params.set('page',String(d.page+1));users(params)}});
}}

async function userDetail() {{
  const d=await api('/api/admin/users/'+encodeURIComponent(CONFIG.entityId));
  app.innerHTML=`<h1>사용자 #${{d.user_id}}</h1><div class="cards"><div class="card"><div class="label">가입</div><div class="value">${{dt(d.created_at)}}</div></div><div class="card"><div class="label">최근 로그인</div><div class="value">${{dt(d.last_logged_in_at)}}</div></div><div class="card"><div class="label">누적 결제</div><div class="value">${{money(d.total_paid_amount)}}</div></div></div><h2>연결된 결과</h2><div class="panel">${{linkPills(d.result_codes,'/admin/results/')}}</div><h2>결제 주문</h2><div class="panel">${{linkPills(d.order_ids,'/admin/payments/')}}</div><h2>유료 결과</h2><div class="panel">${{linkPills(d.report_codes,'/admin/paid-reports/')}}</div>`;
}}

const productLabel = x => x.product_code==='personal-report-v1'?'개인 설명서':'케미 설명서';
const pairText = (mine,other) => other ? esc(mine)+' / '+esc(other) : esc(mine);
async function paidReports(query='') {{
  const params=new URLSearchParams(query);const d=await api('/api/admin/paid-reports?'+params);
  app.innerHTML=`<h1>유료 결과 <span class="label">${{d.total}}건</span></h1><form id="search"><select name="product_code"><option value="">전체 상품</option><option value="personal-report-v1">개인 설명서</option><option value="romantic-report-v1">케미 설명서</option></select><input name="report_code" placeholder="결과 코드 또는 주문번호"><input name="user_id" type="number" min="1" placeholder="사용자 ID"><input name="date_from" type="date"><input name="date_to" type="date">${{testToggle()}}<button>검색</button></form><div class="panel scroll"><table><thead><tr><th>생성</th><th>상품</th><th>유료 결과 코드</th><th>사용자</th><th>테스트 결과</th><th>성별</th><th>모델</th><th>버전</th><th>결제 주문</th></tr></thead><tbody>${{d.items.map(x=>`<tr><td>${{dt(x.created_at)}}</td><td>${{productLabel(x)}}</td><td><a href="/admin/paid-reports/${{encodeURIComponent(x.report_code)}}">${{esc(x.report_code)}}</a></td><td>${{x.user_ids.map(id=>`<a href="/admin/users/${{id}}">${{id}}</a>`).join(', ')}}</td><td>${{pairText(x.mine_result_code,x.partner_result_code)}}</td><td>${{pairText(x.mine_gender,x.partner_gender)}}</td><td>${{esc(x.model)}}</td><td>${{esc(x.prompt_version)}}<br>${{esc(x.profile_version)}}</td><td>${{x.order_count}}</td></tr>`).join('')}}</tbody></table></div><p><button id="prev" ${{d.page<=1?'disabled':''}}>이전</button> <span class="label">${{d.page}} / ${{d.pages||1}}</span> <button id="next" ${{d.page>=d.pages?'disabled':''}}>다음</button></p>`;
  const form=document.querySelector('#search');fillForm(form,params);form.addEventListener('submit',e=>{{e.preventDefault();const q=new URLSearchParams(new FormData(e.target));for(const [k,v] of [...q])if(!v)q.delete(k);q.delete('page');paidReports(q)}});document.querySelector('#prev').addEventListener('click',()=>{{params.set('page',String(d.page-1));paidReports(params)}});document.querySelector('#next').addEventListener('click',()=>{{params.set('page',String(d.page+1));paidReports(params)}});
}}

async function paidReportDetail() {{
  const d=await api('/api/admin/paid-reports/'+encodeURIComponent(CONFIG.entityId));
  app.innerHTML=`<h1>${{productLabel(d)}} · ${{esc(d.report_code)}}</h1><div class="cards"><div class="card"><div class="label">생성</div><div class="value">${{dt(d.created_at)}}</div></div><div class="card"><div class="label">사용자</div><div class="value">${{d.user_ids.map(id=>`<a href="/admin/users/${{id}}">${{id}}</a>`).join(', ')}}</div></div><div class="card"><div class="label">토큰</div><div class="value">${{d.input_tokens??'-'}} / ${{d.output_tokens??'-'}}</div></div></div><div class="panel"><p><span class="label">결제 주문</span><br>${{linkPills(d.order_ids,'/admin/payments/')}}</p><p><span class="label">결과 코드</span><br>${{pairText(d.mine_result_code,d.partner_result_code)}}</p><p><span class="label">성별</span><br>${{pairText(d.mine_gender,d.partner_gender)}}</p><p><span class="label">모델·버전</span><br>${{esc(d.model)}} · ${{esc(d.prompt_version)}} · ${{esc(d.profile_version)}}</p></div><h2>사용자 결과 본문</h2><pre id="content"></pre><h2>생성 입력 스냅샷</h2><pre id="input"></pre>`;document.querySelector('#content').textContent=d.content;document.querySelector('#input').textContent=d.product_code==='personal-report-v1'?'개인 설명서는 생성 입력을 별도로 저장하지 않아요.':JSON.stringify(d.input_snapshot,null,2);
}}
async function analytics(query='') {{
  const params=new URLSearchParams(query);
  const suffix=params.toString()?'?'+params:'';
  const [r,c]=await Promise.all([api('/api/admin/analytics/results'+suffix),api('/api/admin/analytics/compatibility'+suffix)]);
  app.innerHTML=`<h1>백엔드 통계</h1><form id="period"><input name="date_from" type="date"><input name="date_to" type="date"><button>기간 적용</button></form><div class="cards"><div class="card"><div class="label">생성 결과</div><div class="value">${{r.total_results}}</div></div><div class="card"><div class="label">결과 조회</div><div class="value">${{c.result_view_count}}</div></div><div class="card"><div class="label">조회된 결과 비율</div><div class="value">${{pct(c.viewed_result_ratio)}}</div></div><div class="card"><div class="label">궁합 완료</div><div class="value">${{c.completed_count}}</div></div><div class="card"><div class="label">궁합 도달 결과</div><div class="value">${{fraction(c.experienced_result_count,c.total_result_count)}}</div></div><div class="card"><div class="label">궁합 경험 비율</div><div class="value">${{pct(c.experience_ratio)}}</div></div><div class="card"><div class="label">평균 궁합 점수</div><div class="value">${{c.average_score ?? '-'}}</div></div></div><div class="grid">${{dist('MBTI',r.mbti)}}${{dist('장난감',r.characters)}}${{dist('키워드',r.tags)}}${{dist('궁합 조합',c.mbti_combinations)}}${{dist('궁합 버전',c.versions)}}${{dist('가장 잘 맞는 영역 (현재 규칙)',c.strongest_areas)}}</div><h2>영역별 평균 (현재 규칙)</h2><pre>${{esc(JSON.stringify(c.area_averages,null,2))}}</pre><h2>성향 축</h2><pre>${{esc(JSON.stringify(r.axes,null,2))}}</pre>`;
  const form=document.querySelector('#period');for(const [key,value] of params)if(form.elements[key])form.elements[key].value=value;
  form.addEventListener('submit',e=>{{e.preventDefault();const q=new URLSearchParams(new FormData(e.target));for(const [k,v] of [...q])if(!v)q.delete(k);analytics(q)}});
}}
(async()=>{{try{{if(CONFIG.page==='dashboard')await dashboard();else if(CONFIG.page==='results')await results();else if(CONFIG.page==='detail')await detail();else if(CONFIG.page==='analytics')await analytics();else if(CONFIG.page==='payments')await payments();else if(CONFIG.page==='payment-detail')await paymentDetail();else if(CONFIG.page==='users')await users();else if(CONFIG.page==='user-detail')await userDetail();else if(CONFIG.page==='paid-reports')await paidReports();else await paidReportDetail();}}catch(error){{app.innerHTML=`<p class="error">불러오지 못했습니다: ${{esc(error.message)}}</p>`}}}})();
</script></body></html>"""
