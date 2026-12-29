/* ---------- 左: 動いている席。場面・していること・帯は、すべて席の記録のとおりに動く ---------- */
const PX = .25, OB0 = performance.timeOrigin / 1000;                   // 帯の 1 秒の幅 (px) と、帯の 0 の時刻
const YURU = matchMedia('(prefers-reduced-motion:reduce)'); let TOME = false, okiku = false;
/* ---------- 物が出る・移るときの、共通の動き。どれも 1 回だけで、短く終える。控えめにし、ずっと動き続ける物は足さない ---------- */
const ugokuka = () => !YURU.matches && !TOME && !document.hidden;
/* 薄い所から、y px だけ動いて出る */
const deru = (e, y = 6, ms = 180) => { if (e && ugokuka()) e.animate([{opacity:0, transform:`translateY(${y}px)`, offset:0}], {duration:ms, easing:'ease-out'}); };
/* 並び u を描き直す前に呼び、返す関数を描き直したあとに呼ぶ。残った行は前の場所から滑り、増えた行は薄い所から出る。半分より多くが入れ替わったときは、別の並びとみて動かさない */
function suberu(u, fuwa = 1){
  if (!ugokuka()) return () => {};
  const basho = () => { const y = u.getBoundingClientRect().top - u.scrollTop; return [...u.querySelectorAll('h2,li:not(li li,[hidden])')].map(e => { const r = e.getBoundingClientRect(); return [e.matches('h2') ? 'h2' + e.firstChild?.textContent : e.querySelector('[data-f]')?.dataset.f, r.top - y, r.top < innerHeight + 200 && r.bottom > -200, e]; }).filter(x => x[0]); }, mae = new Map(basho());
  return () => { const l = basho(), m = l.filter(x => mae.has(x[0])).length; if (m * 2 < l.length) return;
    l.forEach(([k, y, mieru, e]) => { if (!mieru) return; if (!mae.has(k)) { if (fuwa) deru(e, 0, 260); return; } const d = mae.get(k) - y; if (Math.abs(d) > 1) e.animate([{transform:`translateY(${d}px)`, offset:0}], {duration:240, easing:'cubic-bezier(.2,0,0,1)'}); }); };
}
/* 縮小の絵のコピー c を、場所 r から to の真ん中へ飛ばす。減速しながら bai 倍になり、着く手前で薄くなって消える。稼働中と要確認の、どちらの向きもこれを使う */
function tobasu(c, r, to, bai, ato){
  c.classList.add('tobu'); c.removeAttribute('data-seat'); c.style.cssText = `left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px`; document.body.append(c);
  c.animate([{opacity:1}, {opacity:1, offset:.45}, {opacity:0}], {duration:640, fill:'forwards'});
  c.animate([{transform:'none'}, {transform:`translate(${to.left + to.width / 2 - r.left - r.width / 2}px,${to.top + to.height / 2 - r.top - r.height / 2}px) scale(${bai})`}], {duration:640, easing:'cubic-bezier(.4,0,.1,1)', fill:'forwards'}).onfinish = () => { c.remove(); ato?.(); };
}
/* 件数が増えたら、数字を 1 回だけ小さく膨らませる (iPhone は下のタブ、PC は左の欄の見出し) */
const KAZUM = {};
function kazuKita(){ $$('#tabs a,.hd-t[data-gawa=you]').forEach(a => { const b = a.querySelector('b'), k = a.getAttribute('href') || a.closest('aside').id, n = b && +b.textContent, m = KAZUM[k]; if (!b) return; KAZUM[k] = n; if (n > m && ugokuka()) b.animate([{transform:'none'}, {transform:'scale(1.14)', offset:.4}, {transform:'none'}], {duration:420, easing:'ease-out'}); }); }
const KARI = [];                                                       // この画面で頼み、席が開くのを待っている物
const sekiOf = e => SK_.get(e.dataset.seat || e.dataset.kei || e.closest('[data-seat]')?.dataset.seat);
const kei = z => z.h ? byou(Math.max(0, imaS() - z.h)) : '';

/* ---------- 裏で動かしているエージェント (サブエージェントと、別の CLI) とコマンド。1 体 1 行で縦に並べ、押すと直近の作業が開く ---------- */
const EG = sv('<rect x="2.750" y="5.250" width="10.500" height="8" rx="2"/><path d="M8 5.250V2.750M.9 8.500v2M15.100 8.500v2M6 8.600v1.300M10 8.600v1.300"/><circle cx="8" cy="2.200" r=".7" fill="currentColor" stroke="none"/>'), AGA = new Set();
const agTime = h => byou(Math.max(0, imaS() - h));
const agGyou = (z, x, ic, ue, naka) => { const k = z.id + ':' + x.i, a = AGA.has(k); return `<li><button data-ag="${k}" data-f="ag-${k}" aria-expanded="${a}">${ic}<b>${esc(x.n)}</b><time data-hj="${x.h}"></time>${ue}</button>${a ? `<div class="agn">${naka || '<p>まだ何も出ていない</p>'}</div>` : ''}</li>`; };
const agShin = p => p ? `<span class="agp"><i style="width:${Math.round(p[0] / p[1] * 100)}%"></i></span><small>${p[0]}/${p[1]}</small>` : '';
/* エージェントは ko.js の xkRan */
const agHtml = z => { const c = z.hc || []; return xkRan(z.id)
  + (c.length ? `<h3>${IC.sousa}コマンド<b>${c.length}</b></h3><ul class="agl">${c.map(x => agGyou(z, x, IC.sousa, '', x.l.length ? `<ol class="agd">${x.l.map(w => `<li>${esc(w)}</li>`).join('')}</ol>` : '')).join('')}</ul>` : ''); };
/* 中身が替わるたびに作り直すので、アイコンの動きを、作り直す前の続きから始める */
const agIre = (e, z) => { const f = e.contains(document.activeElement) && document.activeElement.dataset.f; if (!irekae(e, agHtml(z))) return; e.style.setProperty('--ag-d', -(performance.now() % 12000) + 'ms'); if (f) e.querySelector(`[data-f="${CSS.escape(f)}"]`)?.focus({preventScroll:true}); xkToki(); };
document.addEventListener('click', e => { const b = e.target.closest('[data-ag]'); if (!b) return; const k = b.dataset.ag; AGA.has(k) ? AGA.delete(k) : AGA.add(k); const z = SK_.get(k.split(':')[0]), s = $('#shai'); if (z && s) { agIre(s, z); s.querySelector(`[data-ag="${CSS.escape(k)}"]`)?.focus(); } });

/* ---------- 場面 (480×300)。いちばん新しい手元を見せる ---------- */
/* 開いた画像 (e)・書いている文 (b)・扱っている PDF や Excel (f) のうち、いちばん新しい物。どれも無ければ、していることの並び (t)。プログラムの文字は出さない */
const FURUI = 7200;                                                    // これより前の物は、手元として出さない (秒)
const temoto = z => [z.e && ['e', z.e[1], z.e[2]], z.b && ['b', z.b[0], z.b[1]], z.m && ['f', z.m[0], z.m[2]]].filter(x => x && imaS() - x[1] < FURUI).sort((a, b) => b[1] - a[1])[0];
const bamenK = z => { const t = temoto(z); if (t) return t[0] + t[1] + t[2]; const j = jitsu(z); return !'bk'.includes(j[0]) ? 'j' + j[0] + j[1] : z.st === 'mat' ? 'm' + z.hai.join() + (z.ag || []).map(x => x.n + x.w) : 't' + (z.te?.at(-1)?.[0] || 0) + (z.w || iu(z)); };
const fuda = t => `<b class="fuda">${esc(t[2] || (t[0] === 'e' ? '開いた画像' : '書いている文'))}<time data-mae="${t[1]}"></time></b>`;
const teLi = l => l.map(([, k, w, f, o], n) => `<li class="${o || n < l.length - 1 ? 'ok' : ''}">${esc(k === 'iu' ? `「${w}」` : w)}</li>`).join('');
const bamenIn = z => { const k = bamenK(z)[0], t = temoto(z);
  return k === 'e' ? `<div class="b-e"><img src="e/${z.e[0]}.jpg" alt="">${fuda(t)}</div>`
    : k === 'f' ? `<div class="b-e">${E.f(z.m[1], z.m[2])}${fuda(t)}</div>`
    : k === 'j' ? (([s, i, n]) => `<div class="b-e">${s === 'e' ? `<img src="e/${i}.jpg" alt="">` : E[s](i, n)}</div>`)(jitsu(z))
    : k === 'b' ? `<div class="b-kami"><p>${esc(z.b[2])}</p>${fuda(t)}</div>`
    : k === 'm' ? `<div class="b-te machi"><b>${z.ag?.length ? `エージェント ${z.ag.length}` : '動いているコマンド'}</b><ol>${(z.ag?.length ? z.ag.slice(-6).map(x => [x.a, `${x.n}　${x.w}`]) : z.hai.slice(-6).map(w => ['', w])).map(([a, w]) => `<li>${a ? ai(a, 20, 1) : ''}${esc(w)}</li>`).join('')}</ol></div>`
    : `<div class="b-te"><ol>${teLi((z.te || []).filter(x => x[1] !== 'kan').slice(-7)) || `<li${ugoki(z) ? '' : ' class="ok"'}>${esc(iu(z))}</li>`}</ol></div>`; };
const sceneHtml = z => `<span class="cb sc" aria-hidden="true" inert data-seat="${z.id}"><span class="cb-in" data-ba></span></span>`;
const obHtml = z => `<span class="ob" aria-hidden="true" data-seat="${z.id}"><u-g data-ob><svg width="1" height="26"><path class="nn"/><path class="lo"/><path class="up"/><path class="me"/></svg></u-g></span>`;
/* 書いた文は、書いた順に出していく。初めに描くときは、書き終わった所を出す */
const UTSU = new Map();
function egakuBa(e, z, hajime){
  const k = bamenK(z); if (e._b === k) return; const mae = e._b; e._b = k; e.innerHTML = bamenIn(z);
  if (k[0] !== 'b') { if (mae && !YURU.matches && !TOME) e.animate([{opacity:.6}, {opacity:1}], 320); return; }
  const p = e.querySelector('.b-kami p'), t = z.b[2]; if (hajime || !mae || YURU.matches || TOME) { p.scrollTop = 1e6; return; } p.textContent = ''; UTSU.set(p, {t, n:0});
}
setInterval(() => { if (document.hidden) return; UTSU.forEach((u, p) => { if (!p.isConnected || u.n >= u.t.length) { UTSU.delete(p); return; } u.n += Math.max(3, Math.round(u.t.length / 120)); p.textContent = u.t.slice(0, u.n); p.scrollTop = 1e6; }); }, 66);
/* 帯。低い線 = 読む・調べる・試す (長くかかった物は横に伸びる)、高い線 = 書く、上からの白い線 = あなたの言葉 */
const OBM = new Map(); let OBT = 0;                                      // 60 分ぶんの線。広い帯を出している間だけ、5 分ごとに読む
async function obiYomu(){ if (Date.now() - OBT < 3e5) return; OBT = Date.now(); try { Object.entries(await totte('api/nagare')).forEach(([k, l]) => OBM.set(k, l)); } catch { OBT = 0; } }
const obiZen = z => { const l = z.ob || [], t = l[0]?.[0] ?? Infinity, m = OBM.get(z.id); return m ? [...m.filter(x => x[0] < t), ...l] : l; };
function egakuOb(e, z){
  const x = t => ((t - ZURE - OB0) * PX).toFixed(1), n = imaS(); let nn = '', lo = '', up = '';
  obiZen(z).forEach(([a, w, b], i, l) => { const end = b || (i === l.length - 1 && !z.kan ? n : a); if (end - a > 6) nn += `M${x(a)} 24V${w ? 5 : 16}H${x(end)}V24z`; if (w) up += `M${x(a)} 24V5`; else lo += `M${x(a)} 24V16`; });
  const me = (SK[z.id]?.say || []).slice(-6).map(s => `M${x(BASE + s[0] * 60)} 0V10`).join('');
  [nn, lo, up, me].forEach((d, i) => { const p = e.children[i]; if (p._d !== d) p.setAttribute('d', p._d = d); });
}
/* 席の様子を、画面に出ている所すべてに入れる */
function egaku(r = document, hajime){
  r.querySelectorAll('[data-ba]').forEach(e => { const z = sekiOf(e); if (z) egakuBa(e, z, hajime); });
  const z = SK_.get(R().v === 'seki' ? R().a : kaiwaNo(cur())); if (z && $('#sdan')) sekiNaka(z); else if (z && $('#shai')) agIre($('#shai'), z);   // 段取り・裏の作業・していること
  if (r === document) xkEgaku();
}
// 作業内容の繰り返しは表示しない。見える文字列だけを比較する。
function nbTochuu(e, w){
  if (!w || !e.classList.contains('nb-i')) return w;
  const trim = s => s.normalize('NFKC').replace(/[\s\p{P}\p{S}]/gu, '');
  const work = e.previousElementSibling?.textContent || '';
  const a = trim(work), b = trim(w);
  if (a.includes(b)) return '';
  if (!a || !b.startsWith(a)) return w;
  // 元の文の区切りで切り、続きの表記や引用符を保つ。
  let n = 0, i = 0;
  for (const c of w) {
    i += c.length;
    n += trim(c).length;
    if (n >= a.length) break;
  }
  return /^[\s。、，,．.!！?？：:]/u.test(w.slice(i)) ? w.slice(i).replace(/^[\s。、，,．.!！?？：:]+/u, '') : w;
}
/* 「いつ始めたか」を足したせいで 2 行に折れる題は、1 行のまま「…」で省く (行を高くしない)。幅・字の大きさ・字が替わった行だけ測り直す */
function nbDaiGyou(){
  const u = $('#seki');
  if (!(u.dataset.dan > 1)) return;                              // 段 1 と 0 の題は、もともと 1 行
  const l = $$('#seki .nb-d:has(>.nb-h)>b').filter(b => {
    const d = b.parentElement, k = [d.clientWidth, getComputedStyle(b).fontSize, d.textContent].join('|');
    return b._k !== k && (b._k = k);
  });
  if (!l.length) return;
  const gyou = () => l.map(b => Math.round(b.offsetHeight / parseFloat(getComputedStyle(b).lineHeight)));
  l.forEach(b => b.classList.remove('nb-ichi'));
  const ari = gyou();
  u.classList.add('nb-hnashi');
  const nashi = gyou();
  u.classList.remove('nb-hnashi');
  l.forEach((b, i) => b.classList.toggle('nb-ichi', ari[i] > 1 && nashi[i] === 1));
}
// 実際に使った行の高さをまとめて読み、空いた行数だけ途中の言葉を表示する。
// 欄の幅や文字の大きさが変わった場合にも、背景を含めて文の枠に収める。
function nbGyousuu(){
  nbDaiGyou();
  const changes = [], gyo = +$('#seki').dataset.gyo || 0;
  const ireru = () => { for (const [e, n] of changes.splice(0)) e.dataset.gyou = n; };
  const ue = w => [...w.querySelectorAll('.nb-w>.nb-g,.nb-j')].reduce((a, e) => a + e.getBoundingClientRect().height, 0);
  // 画面に収めるために縮めた行では、残った行を先に「していること」で使う。途中の言葉があれば、2 行までにして残りを譲る。
  if (gyo) for (const e of $$('#seki .nb-s')) {
    const nokori = gyo - Math.round(ue(e.parentElement) / parseFloat(getComputedStyle(e).lineHeight));
    const n = String(Math.max(1, Math.min(e.nextElementSibling?.textContent ? 2 : 3, nokori)));
    if (e.dataset.gyou !== n) changes.push([e, n]);
  }
  ireru();
  for (const e of $$('#seki .nb-i:not(:empty)')) {
    const w = e.parentElement, h = w.getBoundingClientRect().height;
    if (!h) continue;
    const j = ue(w);
    const a = w.querySelector('.nb-s').getBoundingClientRect().height;
    const r = parseFloat(getComputedStyle(w).lineHeight);
    const n = String(Math.max(0, Math.min(2, Math.floor((h - j - a + .1) / r))));
    if (e.dataset.gyou !== n) changes.push([e, n]);
  }
  ireru();
  // 案件名は題の末尾から右端まで。最初の1文字も入らない場合は説明にだけ残す。
  const names = [];
  for (const e of $$('#seki .nb-an')) {
    const b = e.parentElement;
    if (!b.clientWidth) continue;
    const width = b.clientWidth - e.offsetLeft;
    const limit = (width < parseFloat(getComputedStyle(e).fontSize) ? 0 : width) + 'px';
    if (e.style.maxWidth !== limit) names.push([e, limit]);
  }
  for (const [e, limit] of names) e.style.maxWidth = limit;
}
/* 1 秒ごと: 帯を左へ流し、時間を進める。字が長くて幅が 0 の帯は、流さない (見えない物を流すと、GPU に任せられず、1 コマごとに画面を計算し直す)。幅は、書く前にまとめて読む */
function nagare(){
  if (NBV !== undefined && NBV !== TBS) { nbKaku(0); egaku($('#ima')); }
  const now = Date.now() / 1000, tobu = !ugokuka(); document.documentElement.classList.toggle('tomeu', TOME || YURU.matches); if (R().v === 'seki') obiYomu(); egakuJz();
  $$('[data-ob]').map(e => [e, e.parentElement.clientWidth]).forEach(([e, haba]) => { const z = sekiOf(e); if (!z) return; egakuOb(e.firstChild, z); if (z.st === 'tome') return; const hajime = !e.style.transform; e.style.transition = tobu || hajime || !haba ? 'none' : 'transform 1s linear'; e.style.transform = `translateX(${(-(now + (tobu ? 0 : 1) - OB0) * PX).toFixed(2)}px)`; });
  $$('[data-kei]').forEach(e => { const z = sekiOf(e), w = z ? kei(z) : ''; if (e.textContent !== w) e.textContent = w; });
  ryouKaku();
  $$('[data-say],[data-nbs]').forEach(e => { const z = sekiOf(e), w = z ? (e.dataset.nbs === undefined ? iuH : nbIu)(z) : ''; if (e._w === w) return; const kr = x => x?.replace(/<small[\s\S]*?<\/small>/, ''), same = e._w === undefined || kr(e._w) === kr(w); e.innerHTML = e._w = w; if (!same && !tobu) e.animate([{opacity:.5}, {opacity:1}], 260); });
  $$('[data-ugk]').forEach(e => { const w = `動きなし ${arai(imaS() - e.dataset.ugk)}`; if (e.textContent !== w) e.textContent = w; });
  const jikan = (e, t) => {
    const w = t ? maekara(mi(t)) : '—';
    if (e.textContent === w) return;
    e.textContent = w;
    const label = t ? '最後に話しかけてから ' + w : '本人が話しかけた記録なし';
    e.title = label;
    e.setAttribute('aria-label', label);
  };
  $$('[data-nbt]').forEach(e => jikan(e, NBT.get(e.dataset.nbt)));
  $$('[data-nbn]').forEach(e => { const n = nbKazu(NBL.find(x => x.g === e.dataset.nbn)?.l.flatMap(y => y.z ? [y.z] : []) || []), w = String(n); if (e.textContent !== w) e.textContent = w; });
  $$('[data-nbg]').forEach(e => jikan(e, NBL.find(x => x.g === e.dataset.nbg)?.t));
  $$('#seki .nb-h').forEach(e => { const w = nbHajiJi(sekiOf(e)); if (w && e.textContent !== w) e.textContent = w; });
  $$('[data-hj]').forEach(e => { const w = agTime(+e.dataset.hj); if (e.textContent !== w) e.textContent = w; });
  $$('[data-iu]').forEach(e => { const z = sekiOf(e); irekae(e, esc(z ? nbTochuu(e, imaW(z)) : '')); });
  nbGyousuu();
  nbAita();
  $$('[data-mae]').forEach(e => { const s = imaS() - e.dataset.mae, w = s < 120 ? '' : maekara(mi(+e.dataset.mae)); if (e.textContent !== w) e.textContent = w; });
  $$('[data-itsu]').forEach(e => { const w = itsu(e.dataset.itsu); if (e.textContent !== w) e.textContent = w; });
  $$('.se').forEach(e => { const z = SK_.get(e.dataset.li); if (z) e.classList.toggle('shizu', shizuka(z)); });
  okuKaku(); $$('[data-kari]').forEach(e => { e.textContent = byou(now - e.dataset.kari); });
  const n = NOW(); $('#tokei').textContent = `${dd(n)}(${wd(n)})\n${hm(n)}:${String(Math.floor(imaS() % 60)).padStart(2, '0')}`; if (irekae($('#kazu'), kazuHtml())) takasa(); irekae($('#imaic'), IC.ai); if (!IP) ranIchi();
}

/* ---------- 左の欄 ---------- */
/* 並び順とカードの高さ。見出しの下の 1 行で選び、端末ごとに残す。空文字が最初の値。iPhone は、いつもスクロールする */
const NBE = {narabi:['並び順', ['', 'ゴールごと'], ['hira', '話しかけた順']], ...(IP ? {} : {takasa:['カードの高さ', ['', '画面に収める'], ['nobi', 'スクロール']], you:['カードの高さ', ['', '画面に収める'], ['nobi', 'スクロール']]})};
/* この画面で使う値。開いたときに端末から読み、選ぶと変わる (端末に残せない設定でも)。別の窓で選んだ値は、開き直すまで使わない */
const NBE_V = {};
const nbEra = k => { const v = NBE_V[k] ??= ranYomu('ima-' + k) || ''; return NBE[k]?.slice(1).some(x => x[0] === v) ? v : ''; };
function nbSentaku(e = $('#nbr'), kagi = ['narabi', 'takasa']){
  irekae(e, kagi.filter(k => NBE[k]).map(k => [k, NBE[k]]).map(([k, [na, ...l]]) => `<select data-nbe="${k}" aria-label="${na}" title="${na}">` +
    l.map(([v, w]) => `<option value="${v}">${w}</option>`).join('') + '</select>').join(''));
  e.querySelectorAll('select').forEach(s => { const v = nbEra(s.dataset.nbe); if (s.value !== v) s.value = v; });
}
document.addEventListener('change', e => {
  const k = e.target.dataset?.nbe;
  if (!k) return;
  ranOku('ima-' + k, (NBE_V[k] = e.target.value) || null);
  if (k === 'you') { YRS.clear(); yrTakasa(); $('#you>.ki').scrollTop = 0; return; }
  drawIma();
  $('#ima').scrollTop = 0;
});
/* ゴールの見出し。押すと、そのゴールの画面が開く。数は nagare が入れる */
const nbDai = g => g ? short(g) : 'ゴール未定';
const nbMida = ({g}) => `<li class="nb-m"><h3><a href="#goal/${g || 'mitei'}" data-f="nb-${g || 'mitei'}"${IP ? '' : ` title="${esc(g ? GN[g].name : 'ゴール未定')}"`}>${g ? IC.goal : ''}<span class="nb-n">${esc(nbDai(g))}</span><span class="vh">　稼働中 </span><b data-nbn="${g}"></b><time data-nbg="${g}"></time></a></h3></li>`;
/* 1 行。左に小さい絵と、最後に話しかけてからの時間。右に、題・何の件か・していること・AI の途中の言葉。右の端に、いつ始めたか・モデル・エージェント */
// agy のグラデーションは会話ごとに固定する。ほかの欄や仮の行と ID を共有しない。
const nbAi = (a, key, u) => ai(a, 16, u).replace(/agx\d+/g, () => 'agx-nb-' +
  String(key).replace(/[^0-9a-z-]/giu, c => '_' + c.codePointAt(0).toString(16) + '_'));
const nbModel = z => [z.mo, z.ef].filter(Boolean).join(' ');
const nbKenHtml = (subject, model, g) => {
  const goal = g ? `<span class="nb-g">${IC.goal}${esc(short(g))}</span>` : '';
  return (subject ? goal : '') + (subject || model || goal ?
    `<span class="nb-j">${subject ? `<span class="nb-k">${subject}</span>` : goal}${model ? `<span class="nb-mo">${esc(model)}</span>` : ''}</span>` : '');
};
const anmei = z => {
  if (!z.g || z.g === 'cho' || nbG(z.g, z.id)) return '';
  const n = GN[z.g]?.log ? GN[z.g].name : AN[z.g] || short(z.g);
  return n && !(z.t || '').includes(n.slice(0, 3)) ? n : '';
};
/* いつ始めたセッションか。今日なら時刻、昨日より前なら日付。会話の記録がまだ無いセッションには出さない */
const nbHaji = z => SK[z.id]?.a ? dt(SK[z.id].a) + ' に始めた' : '';
const nbHajiJi = z => { const a = SK[z?.id]?.a; return a ? `${HI0(a) === HI0(NOW()) ? hm(a) : dd(a)}〜` : ''; };
const nbHajiHtml = z => { const w = nbHaji(z); return w && `<time class="nb-h" title="${w}" aria-label="${w}">${nbHajiJi(z)}</time>`; };
const seki = (z, oya) => {
  const an = oya ? '' : anmei(z);
  const [k, y] = nbKen(z), model = nbModel(z), title = z.t || '', g = nbG(z.g, z.id);
  const tip = IP && !an ? '' : ` title="${esc([title, g && GN[g].name, an, k, model, nbHaji(z)].filter(Boolean).join('\n'))}"`;
  return `<li class="se${z.st === 'tome' ? ' tome' : ''}" data-seat="${z.id}" data-li="${z.id}"><a href="#seki/${z.id}" data-f="se-${z.id}"${tip}>` +
    `<span class="nb-d">${nbAi(z.ai, z.id, 1)}<span class="vh">${esc(z.ai || '')}　</span><b>${esc(title)}${sotoHtml(z)}` +
    (an ? `<span class="nb-an">${esc(an)}</span>` : '') + `</b>${nbHajiHtml(z)}</span>` +
    `<span class="nb-l">${sceneHtml(z)}<time data-nbt="${z.id}" title="最後に話しかけてから"></time></span>` +
    `<span class="nb-w">${nbKenHtml(y && k ? `「${esc(k)}」` : esc(k), model, nbEra('narabi') && g)}<span class="nb-t"></span><span class="nb-s" data-nbs></span><span class="nb-i" data-iu></span></span></a>${hnPinHtml(z.id, 'se-' + z.id)}</li>`;
};
const kariHtml = x => {
  const model = nbModel(x), g = nbG(x.g), tip = IP ? '' : [g && GN[g].name, model].filter(Boolean).join('\n');
  const subject = `セッションを始めている <span data-kari="${x.t}"></span>`;
  return `<li class="se kari" data-kr="${x.t}"><div${tip ? ` title="${esc(tip)}"` : ''}><span class="nb-d">${nbAi(x.a, 'kari-' + x.t)}<b>${esc(x.n || '')}</b></span>` +
    `<span class="nb-l"><span class="cb sc aki3" aria-hidden="true"></span><time></time></span>` +
    `<span class="nb-w">${nbKenHtml(subject, model, nbEra('narabi') && g)}<span class="nb-s"></span></span></div></li>`;
};
const kazuHtml = () => { const n = nbKazu(SE), q = SE.filter(shizuka).length, t = SE.filter(z => z.st === 'tome').length; return `<b${!IP && !n ? ' class="zero"' : ''}>${n}</b>${q ? `<button class="iro" data-act="shizu">動きなし ${q}</button>` : ''}${t ? `<span class="iro">止めた ${t}</span>` : ''}`; };
/* していること。「4分前から待ち」などの理由を先に出し、残りを文に使う */
const nbIu = z => {
  const [i, w, a] = yousu(z), main = `<span class="iw">${esc(w || '')}</span>`;
  const sub = a ? `<small class="ia">${esc(a)}</small>` : '';
  return (i ? IC[i] : '') + (i === 'asshuku' ? main + ' ' + sub : sub + main);
};
const nbHtml = () => NBL.map(x => (x.g === null ? '' : nbMida(x)) + x.l.map(y => y.x ? kariHtml(y.x) : seki(y.z, y.oya)).join('')).join('') || `<li class="nashi">${AYA ? 'mycmux から返事が無い。つながると、セッションがここに出る' : JUN.length ? `<a href="#ban">「要確認」に ${JUN.length} 件届いている</a>` : '頼むと、ここで動き出す'}</li>`;
/* 更新中に入れ子が一度消えるので、描画の前後でスクロール位置とキーボードの位置を保つ。 */
// 行全体が同じでも、子だけを更新したり、入れ子の表示を切り替えたりする場合がある。
function nbFocus(u){
  const el = document.activeElement;
  if (!u.contains(el) || !el.dataset.f) return () => {};
  const key = el.dataset.f, item = el.closest('#seki > li');
  const row = item?.matches('.x-ne') ? item.previousElementSibling : item;
  const id = row?.dataset.li;
  const rows = [...u.querySelectorAll(':scope > li')];
  const i = rows.indexOf(row);
  // 並べ替え前の次の行から探し、末尾なら前に戻る。見出しと子は数えない。
  const ids = [...rows.slice(i + 1), ...rows.slice(0, i).reverse()]
    .filter(x => !x.hidden && x.dataset.li).map(x => x.dataset.li);
  return () => {
    if (el.isConnected && el === document.activeElement && !row?.hidden) return;
    if (document.activeElement !== document.body && document.activeElement !== el) return;
    const find = i => u.querySelector(`[data-li="${CSS.escape(i)}"]:not([hidden])`);
    const li = id && find(id), ne = li?.nextElementSibling;
    let next = u.querySelector(`[data-f="${CSS.escape(key)}"]`);
    if (!next || next.closest('[hidden]')) {
      next = (ne?.matches('.x-ne') && ne.querySelector('button')) || li?.querySelector('a');
    }
    for (const candidate of ids) {
      if (next) break;
      next = find(candidate)?.querySelector('a');
    }
    next?.focus({preventScroll:true});
  };
}
let NBV;
function nbKaku(ugo){
  nbNarabe();
  // HTML が変化せず既存の要素を使う場合も、復帰した行の退場処理を終える。
  for (const [id, stop] of NB_OWARI) if (SE.some(z => z.id === id) || !ugokuka()) stop();
  tkKumu();
  NBV = TBS;
  const u = $('#seki'), i = $('#ima'), y = i.scrollTop, h = nbHtml();
  const f = ugo && u._h && u._h !== h ? suberu(u, 0) : () => {};
  const focus = nbFocus(u);
  const mite = u.querySelector('.se.mite')?.dataset.li;
  const c = irekae(u, h);
  if (c && mite) u.querySelector('[data-li="' + CSS.escape(mite) + '"]')?.classList.add('mite');
  irekae($('#kazu'), kazuHtml());
  takasa();
  focus();
  i.scrollTop = y;
  return [c, f];
}
// 会話を表示中の iPhone などで、欄が開くまで一度だけ待つ。
// 別の会話を開いた場合はその選択を優先する。
function nbAita(){
  const p = nbYoyaku;
  if (!p) return;
  const r = R();
  if (p.hash !== location.hash && r.a && ['seki', 'kaiwa', 'ban'].includes(r.v) &&
      r.a !== p.id && r.a !== 's-' + p.id) { nbYoyaku = null; return; }
  if (!$('#ima').clientHeight) return;
  // 描画中のスクロール位置の復元と、仮の行からの差し替えを待つ。
  requestAnimationFrame(() => {
    if (nbYoyaku === p && $('#ima').clientHeight) nbMiseru(p.id);
  });
}
addEventListener('hashchange', nbAita);
// 頼んだ行の最終位置を基準に動かす。ほかの欄やページのスクロール位置は変えない。
function nbMiseru(id){
  const i = $('#ima'), u = $('#seki');
  nbYoyaku = null;
  if (!i.clientHeight) { nbYoyaku = {id, hash:location.hash}; return; }
  const parent = NBL.flatMap(x => x.l).find(y => y.z?.id === id)?.oya;
  const key = String(parent || id);
  const li = u.querySelector(key.startsWith('kari-') ?
    `[data-kr="${CSS.escape(key.slice(5))}"]` : `[data-li="${CSS.escape(key)}"]`);
  if (!li?.offsetHeight) return;
  const top = li.getBoundingClientRect().top - i.getBoundingClientRect().top -
    new DOMMatrixReadOnly(getComputedStyle(li).transform === 'none' ? undefined : getComputedStyle(li).transform).m42;
  const ue = i.scrollTop + top + li.offsetHeight <= i.clientHeight + .5;
  if (ue ? i.scrollTop === 0 : top >= 0 && top + li.offsetHeight <= i.clientHeight) return;
  // 行が画面外から移動してきた場合、絵の着地点を測る前に位置を決める。
  li.getAnimations().filter(a => a.effect?.getKeyframes().some(k => k.transform)).forEach(a => a.finish());
  if (ue) { i.scrollTop = 0; return; }
  const heading = li.previousElementSibling;
  const head = heading?.matches('.nb-m') ? heading.offsetHeight : 0;
  i.scrollTop += top < 0 ? top - head : top + li.offsetHeight - i.clientHeight;
}
function drawIma(){ const f = nbKaku(1)[1]; egaku($('#ima'), !$('#ima')._e); $('#ima')._e = 1; nagare(); f(); }

/* 段 3 は途中の言葉まで、2 は空いた行だけに途中の言葉、1 は題も 1 行。0 は、縮めた行 (絵の右に、題と文を 4〜1 行)。
   画面に収める: 下の表を前から試し、全部の行が入る所で止める。余った高さは行に等分する。最後の段でも入らない分は、下の行から題だけ (.nb-dake) にする。
   スクロール: 縮めない。iPhone は、いつもこちら。11 本からは、題を 1 行にする。欄を閉じた形は nbToji。
   表の中身は [段, 縮めた行の文の行数, エージェントの出し方 (ko.js の xkNe)]。「何の件か」を消す前に、エージェントの行を畳む */
const NB_DAN = [[3, '', 0], [2, '', 0], [1, '', 0], [3, '', 2], [2, '', 2], [1, '', 2], [0, 4, 2], [0, 3, 2], [0, 2, 2], [0, 2, 3], [0, 1, 3]], NB_YA = 20;
let NBD = '', NBC = 0;
function takasa(){
  const focus = nbFocus($('#seki')), ue = () => $('#ima>header').offsetHeight, h = ue();
  nbTakasa();
  if (ue() !== h) nbTakasa();      // 縦のスクロールバーが消えて、上の段の折り返しが変わったとき
  nbGyousuu();
  focus();
  nbAita();
}
function nbTakasa(){
  const u = $('#seki'), i = $('#ima');
  if (!i.clientHeight) return;                                   // 欄が隠れている間は測れない。見えたときに takasa() を呼べば測り直す
  nbSentaku();
  const header = $('#ima>header').offsetHeight, n = NBL.reduce((a, x) => a + x.l.filter(y => !y.oya).length, 0), nobi = !!nbEra('takasa'), toji = document.body.classList.contains('t-hidari');
  const aki = () => i.clientHeight - header - $('#nbr').offsetHeight - 1 - u.offsetHeight;
  const dan = ([d, gyo, ne]) => {
    u.dataset.dan = d; u.dataset.gyo = gyo; u.dataset.ne = ne;
    if (ne !== NBC) xkNe(NBC = ne);
    nbDaiGyou();
    return aki() >= 0;
  };
  const zai = [nobi, innerWidth, i.clientWidth, i.clientHeight, header, document.body.className, R().a,
    ...SE.map(z => [z.id, z.ag?.map(a => a.se || a.wf || '-').join(), z.wf?.length, !!z.ow, shizuka(z)]), u._h].join('|');
  if (zai === NBD) { xkNe(NBC); return; }
  NBD = zai; xkNe(NBC = 0); u.querySelectorAll('.nb-dake').forEach(e => e.classList.remove('nb-dake'));
  u.classList.toggle('hira', !!nbEra('narabi')); u.style.setProperty('--nb-ya', '0px'); u.dataset.toji = '';
  if (IP) dan(NB_DAN[n > 10 ? 2 : n > 3 ? 1 : 0]);
  else if (nobi || toji) { dan(NB_DAN[0]); if (!nobi) nbToji(u, aki, n); }
  else {
    // 段 1 でエージェントをまとめても入らなければ、段 0 から試す (段 3〜1 の中で、これがいちばん低い)
    const hikui = NB_DAN.findIndex(x => !x[0]);
    if (!NB_DAN.slice(dan(NB_DAN[hikui - 1]) ? 0 : hikui).some(dan)) nbDake(u, aki);
    nbYa(u, Math.max(0, aki()), n);
  }
}
/* 余った高さ a を、n 行に等分する。縮めた行のときは、詰めた見出しにも 8px まで分ける。CSS の min(var(--nb-ya),8px) と同じ数 */
function nbYa(u, a, n){
  const d = u.dataset.dan, k = d === '0' ? u.querySelectorAll('.nb-m').length : 0;
  let y = Math.floor(a / Math.max(1, n + k));
  if (k && y > 8) y = Math.floor((a - 8 * k) / Math.max(1, n));
  u.style.setProperty('--nb-ya', (y > NB_YA && d === '3' ? 0 : Math.min(NB_YA, y)) + 'px');
}
/* 欄を閉じた形で画面に収める。入る所まで順に、1 = 見出しを線にする、2 = 時間を外して会社のアイコンと絵を横に並べる。2 では、余った高さで絵を大きくする */
function nbToji(u, aki, n){
  ['', '1', '2'].some(x => { u.dataset.toji = x; return aki() >= 0; });
  if (u.dataset.toji === '2') u.style.setProperty('--nb-ya', Math.min(NB_YA, Math.max(0, Math.floor(aki() / n))) + 'px');
}
/* 足りない高さの分だけ、下の行から題だけにする。始めている途中・止めた・動きなしは、文に出るので残す */
function nbDake(u, aki){
  const l = [...u.querySelectorAll('.se[data-li]:not([hidden],.tome)')].filter(e => { const z = SK_.get(e.dataset.li); return !z || !shizuka(z); }).reverse(), a = aki();
  if (!l.length) return;
  l[0].classList.add('nb-dake');
  l.slice(1, Math.ceil(-a / (aki() - a))).forEach(e => e.classList.add('nb-dake'));
}
/* 前提を並べて隠れた後や、広げた後に、欄が元の大きさへ戻ったら測り直す。つまみで幅を変えている間は、離したときに測る */
if (!IP) new ResizeObserver(() => { if (!document.body.classList.contains('u-hiku')) takasa(); }).observe($('#ima'), {box:'border-box'});
/* 席が止まって報告か質問が出た。復帰したときは退場中の効果だけを取り消す。 */
const NB_OWARI = new Map();
function owaru(id, ato){
  NB_OWARI.get(id)?.();
  const li = $(`[data-li="${CSS.escape(id)}"]`), to = (IP ? $('#tban b') : hdKazuE('you'))?.getBoundingClientRect();
  if (!li?.offsetParent || !to || !ugokuka()) return ato();
  const a = li.querySelector('.sc'), c = a.cloneNode(true), visible = a.style.visibility;
  const l = $$('#seki>li').filter(x => !x.hidden && !x.matches('.x-ne')), n = l.indexOf(li);
  const m = l[n - 1], e = m?.matches('.nb-m') && !NBL.some(x => x.g === m.querySelector('[data-nbn]').dataset.nbn) ? m : null;
  const parts = [li, e, li.nextElementSibling?.matches('.x-ne') ? li.nextElementSibling : null].filter(Boolean);
  const effects = parts.map(x => x.animate([{opacity:1, height:x.offsetHeight + 'px'},
    {opacity:0, height:x.offsetHeight + 'px', offset:.3}, {opacity:0, height:0}], {duration:600, fill:'forwards', easing:'ease'}));
  const stop = () => {
    if (NB_OWARI.get(id) !== stop) return;
    NB_OWARI.delete(id);
    effects.forEach(animation => animation.cancel());
    a.style.visibility = visible;
    c.getAnimations().forEach(animation => animation.cancel());
    c.remove();
    // 複数の行が一緒に終わったときも完了通知は行ごとに 1 回。描画中の再入を避ける。
    queueMicrotask(ato);
  };
  NB_OWARI.set(id, stop);
  tobasu(c, a.getBoundingClientRect(), to, .2, stop);
  a.style.visibility = 'hidden';
}
const hairu = id => { const li = $(`[data-li="${id}"]`); if (!li) return; li.classList.add('atarashi'); setTimeout(() => li.classList.remove('atarashi'), 2600); };

/* ---------- ターミナル (並べ方は yoko.js) ---------- */
const yomenaiN = z => `このセッションは、まだ会話が始まっていない。${z.ji ? '' : z.soto ? `${esc(z.soto)} で開いている` : z.ws ? `mycmux の「${esc(z.ws)}」で開いている` : ''}`;
const tojitaHtml = id => `<div class="kara"><${IP ? 'h2' : 'h1'}>このセッションは、もう閉じている</${IP ? 'h2' : 'h1'}>${SK[id] ? `<p><a class="lk" href="#kaiwa/${id}">会話を開く</a></p>` : ''}</div>`;
const DAN = {completed:'ok', in_progress:'ima'};
/* ターミナルのうち、席が動くたびに変わる所 */
function sekiNaka(z){
  irekae($('#sdan'), z.dan?.length ? `<h3>段取り</h3><ol class="te">${z.dan.map(([s, w]) => `<li class="${DAN[s] || ''}">${s === 'completed' ? IC.sumi : s === 'in_progress' ? IC.ai : IC.mada}<span>${esc(w)}</span></li>`).join('')}</ol>` : '');
  if ($('#shai')) agIre($('#shai'), z);
  irekae($('#slog'), (z.te || []).slice().reverse().filter(x => x[1] !== 'kan').map(([t, k, w, f]) => `<li class="${k === 'iu' ? 'iu1' : ''}"><time>${hm(mi(t))}</time><span>${esc(w)}${f && !w.includes(f) ? ` <small>${esc(f)}</small>` : ''}</span></li>`).join(''));
  const o = $('.skd .ob'), j = $('.skd .jikan span'); if (o && j) j.textContent = `${Math.round(o.offsetWidth / PX / 60)}分前`;
}
