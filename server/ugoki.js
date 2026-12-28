/* ---------- 左: 動いている席。場面・していること・帯は、すべて席の記録のとおりに動く ---------- */
const PX = .25, OB0 = performance.timeOrigin / 1000;                   // 帯の 1 秒の幅 (px) と、帯の 0 の時刻
const YURU = matchMedia('(prefers-reduced-motion:reduce)'); let TOME = false, okiku = false;
/* ---------- 物が出る・移るときの、共通の動き。どれも 1 回だけで、短く終える。控えめにし、ずっと動き続ける物は足さない ---------- */
const ugokuka = () => !YURU.matches && !TOME && !document.hidden;
/* 薄い所から、y px だけ動いて出る */
const deru = (e, y = 6, ms = 180) => { if (e && ugokuka()) e.animate([{opacity:0, transform:`translateY(${y}px)`, offset:0}], {duration:ms, easing:'ease-out'}); };
/* 並び u を描き直す前に呼び、返す関数を描き直したあとに呼ぶ。残った行は前の場所から滑り、増えた行は薄い所から出る。半分より多くが入れ替わったときは、別の並びとみて動かさない */
function suberu(u){
  if (!ugokuka()) return () => {};
  const basho = () => { const y = u.getBoundingClientRect().top - u.scrollTop; return [...u.querySelectorAll('h2,li:not(li li)')].map(e => { const r = e.getBoundingClientRect(); return [e.matches('h2') ? 'h2' + e.firstChild?.textContent : e.querySelector('[data-f]')?.dataset.f, r.top - y, r.top < innerHeight + 200 && r.bottom > -200, e]; }).filter(x => x[0]); }, mae = new Map(basho());
  return () => { const l = basho(), m = l.filter(x => mae.has(x[0])).length; if (m * 2 < l.length) return;
    l.forEach(([k, y, mieru, e]) => { if (!mieru) return; if (!mae.has(k)) { deru(e, 0, 260); return; } const d = mae.get(k) - y; if (Math.abs(d) > 1) e.animate([{transform:`translateY(${d}px)`, offset:0}], {duration:240, easing:'cubic-bezier(.2,0,0,1)'}); }); };
}
/* 縮小の絵のコピー c を、場所 r から to の真ん中へ飛ばす。減速しながら bai 倍になり、着く手前で薄くなって消える。稼働中と要確認の、どちらの向きもこれを使う */
function tobasu(c, r, to, bai, ato){
  c.classList.add('tobu'); c.removeAttribute('data-seat'); c.style.cssText = `left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px`; document.body.append(c);
  c.animate([{opacity:1}, {opacity:1, offset:.45}, {opacity:0}], {duration:640, fill:'forwards'});
  c.animate([{transform:'none'}, {transform:`translate(${to.left + to.width / 2 - r.left - r.width / 2}px,${to.top + to.height / 2 - r.top - r.height / 2}px) scale(${bai})`}], {duration:640, easing:'cubic-bezier(.4,0,.1,1)', fill:'forwards'}).onfinish = () => { c.remove(); ato?.(); };
}
/* 上のタブの件数が増えたら、数字を 1 回だけ小さく膨らませる */
const KAZUM = {};
function kazuKita(){ $$('#tabs a').forEach(a => { const b = a.querySelector('b'), k = a.getAttribute('href'), n = b && +b.textContent, m = KAZUM[k]; if (!b) return; KAZUM[k] = n; if (n > m && ugokuka()) b.animate([{transform:'none'}, {transform:'scale(1.14)', offset:.4}, {transform:'none'}], {duration:420, easing:'ease-out'}); }); }
const KARI = [];                                                       // この画面で頼み、席が開くのを待っている物
const sekiOf = e => SK_.get(e.dataset.seat || e.dataset.kei || e.closest('[data-seat]')?.dataset.seat);
const kei = z => z.h ? byou(Math.max(0, imaS() - z.h)) : '';
/* いましていること */
/* iu と iuH は shirushi.js */
/* どの案件の席か。席の名前で分かるときは付けない */
const anmei = z => { const n = GN[z.g]?.log ? GN[z.g].name : AN[z.g] || short(z.g); return z.g && z.g !== 'cho' && !z.t.includes(n.slice(0, 3)) ? `<i>${esc(n)}</i>` : ''; };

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
  if (r === document) { if (IP) xkNe(false); xkEgaku(); }
}
/* 1 秒ごと: 帯を左へ流し、時間を進める。字が長くて幅が 0 の帯は、流さない (見えない物を流すと、GPU に任せられず、1 コマごとに画面を計算し直す)。幅は、書く前にまとめて読む */
function nagare(){
  const now = Date.now() / 1000, tobu = YURU.matches || TOME; document.documentElement.classList.toggle('tomeu', TOME || YURU.matches); if (R().v === 'seki') obiYomu(); egakuJz();
  $$('[data-ob]').map(e => [e, e.parentElement.clientWidth]).forEach(([e, haba]) => { const z = sekiOf(e); if (!z) return; egakuOb(e.firstChild, z); if (z.st === 'tome') return; const hajime = !e.style.transform; e.style.transition = tobu || hajime || !haba ? 'none' : 'transform 1s linear'; e.style.transform = `translateX(${(-(now + (tobu ? 0 : 1) - OB0) * PX).toFixed(2)}px)`; });
  $$('[data-kei]').forEach(e => { const z = sekiOf(e), w = z ? kei(z) : ''; if (e.textContent !== w) e.textContent = w; });
  $$('[data-say]').forEach(e => { const z = sekiOf(e), w = z ? iuH(z) : ''; if (e._w === w) return; const kr = x => x?.replace(/<small[\s\S]*$/, ''), same = e._w === undefined || kr(e._w) === kr(w); e.innerHTML = e._w = w; if (!same && !tobu) e.animate([{opacity:.5}, {opacity:1}], 260); });
  $$('[data-ugk]').forEach(e => { const w = `動きなし ${arai(imaS() - e.dataset.ugk)}`; if (e.textContent !== w) e.textContent = w; });
  $$('[data-hj]').forEach(e => { const w = agTime(+e.dataset.hj); if (e.textContent !== w) e.textContent = w; });
  $$('[data-iu]').forEach(e => { const z = sekiOf(e); irekae(e, esc(z ? imaW(z) : '')); });
  $$('[data-mae]').forEach(e => { const s = imaS() - e.dataset.mae, w = s < 120 ? '' : maekara(mi(+e.dataset.mae)); if (e.textContent !== w) e.textContent = w; });
  $$('[data-itsu]').forEach(e => { const w = itsu(e.dataset.itsu); if (e.textContent !== w) e.textContent = w; });
  $$('.se').forEach(e => { const z = SK_.get(e.dataset.li); if (z) e.classList.toggle('shizu', shizuka(z)); });
  okuKaku(); $$('[data-kari]').forEach(e => { e.textContent = byou(now - e.dataset.kari); });
  const n = NOW(); $('#tokei').textContent = `${dd(n)}(${wd(n)})\n${hm(n)}:${String(Math.floor(imaS() % 60)).padStart(2, '0')}`; irekae($('#kazu'), kazuHtml()); irekae($('#imaic'), IC.ai); if (!IP) ranIchi();
}

/* ---------- 左の欄 ---------- */
const seki = z => `<li class="se${z.st === 'tome' ? ' tome' : ''}" data-seat="${z.id}" data-li="${z.id}"><a href="#seki/${z.id}" data-f="se-${z.id}"${IP ? '' : ` title="${esc(z.t)}"`}>${sceneHtml(z)}<span class="tx"><span class="nm">${ai(z.ai, 16, 1)}<span class="vh">${z.ai}　</span><span class="na"><b>${esc(z.t)}</b>${sotoHtml(z)}${anmei(z)}</span></span>${IP && tanonda(z)[0] ? `<span class="tno">${esc(tanonda(z)[0])}</span>` : ''}<span class="say" data-say></span><span class="un">${anmei(z).replace('<i>', '<i aria-hidden="true">')}<time data-kei></time>${obHtml(z)}</span></span></a></li>`;
const kariHtml = x => `<li class="se kari" data-kr="${x.t}"><div><span class="cb sc aki3" aria-hidden="true"></span><span class="tx"><span class="nm">${ai(x.a)}<span class="na"><b>${esc(x.n)}</b></span></span><span class="say">セッションを始めている <span data-kari="${x.t}"></span></span></span></div></li>`;
const kazuHtml = () => { const q = SE.filter(shizuka).length, t = SE.filter(z => z.st === 'tome').length; return `<b>${SE.length - q - t}</b>${q ? `<button class="iro" data-act="shizu">動きなし ${q}</button>` : ''}${t ? `<span class="iro">止めた ${t}</span>` : ''}`; };
function drawIma(){
  irekae($('#seki'), KARI.map(kariHtml).join('') + SE.map(seki).join('') || `<li class="nashi">${AYA ? 'mycmux から返事が無い。つながると、セッションがここに出る' : JUN.length ? `<a href="#ban">「要確認」に ${JUN.length} 件届いている</a>` : '頼むと、ここで動き出す'}</li>`);
  takasa(); egaku($('#ima'), !$('#ima')._e); $('#ima')._e = 1; nagare();
}
/* 1 行の高さ。動いている席がいつも全部見えるように、席の数と画面の高さで決める。低くなったら、出す物を減らす */
/* 行に使える高さ。行が低くて帯を出さないときは、帯の目盛りと凡例の場所も空ける。目盛りの下の余白 4px と、小数の端数の 1px も引く (引かないと、縦のスクロールバーが出ることがある) */
function takasaH(n, W){ const m = $('#mede'), hr = $('.hanrei2'), h = () => $('#ima').clientHeight - $('#ima>header').offsetHeight - m.offsetHeight - $('#ato').offsetHeight - (m.offsetHeight ? 5 : 1), k = x => { m.hidden = x; if (hr) hr.hidden = x; }; k(false); if (!IP && W <= 1800 && h() / Math.max(1, n) < 64) k(true); return h(); }
function takasa(){
  const u = $('#seki'), n0 = SE.length + KARI.length, [xk, xp] = xkNeAwase(n0), n = n0 - xk, W = innerWidth, M = W >= 2100 ? 132 : W <= 1560 ? 96 : 110, H = takasaH(n, W) - xp, hiku = !IP && $('#mede').hidden, ooki = n > 0 && n < 3 && (IP || H > n * 380), h = ooki ? 0 : IP ? n > 10 ? 78 : 0 : Math.max(31, Math.min(M, Math.floor(H / Math.max(1, n)))), l = [...u.querySelectorAll('.se:not(.kari)')];
  u.style.setProperty('--sh', h + 'px'); u.dataset.mitsu = ooki ? 9 : !h || h >= 92 ? 0 : h >= 64 ? 1 : 2; u.classList.toggle('hiku', h > 0 && h < 78); u.classList.toggle('naka', h >= 92 && h < 98); u.classList.toggle('sema', h > 0 && h < 35); u.classList.toggle('ni', h >= 52); u.classList.toggle('taka', h >= 60); u.classList.toggle('takai', h >= 80);
  /* 案件の名前が、席の名前と同じ行に入らないときは、下の行の頭へ回す (ngi) */
  l.forEach(e => e.classList.remove('naga', 'ngi', 'hiku2')); const nn = l.map(e => { const b = e.querySelector('.na b'), i = e.querySelector('.na i'), n = b.scrollWidth > b.clientWidth + 1; return [n, !!i && (n || i.offsetTop > b.offsetTop + 8)]; }); l.forEach((e, k) => { e.classList.toggle('naga', nn[k][0]); e.classList.toggle('hiku2', !ooki && h < 92 && W <= 1800); e.classList.toggle('ngi', nn[k][1]); }); if (!ooki && h < 92 && W <= 1800 && !IP) l.map(e => e.querySelector('.na b').offsetHeight > 20).forEach((x, k) => l[k].classList.toggle('naga', x));   // 狭い画面では、題が実際に 2 行に折れたかで決める
  /* 帯の目盛り。左の端が何分前かを、帯の幅から出す */
  const o = l.map(e => e.querySelector('.ob')).filter(e => e?.offsetWidth).sort((a, b) => b.offsetWidth - a.offsetWidth)[0], m = $('#mede'); m.hidden = !o || hiku; const hr = $('.hanrei2'); if (hr) hr.hidden = !o || hiku; if (o) { m.style.setProperty('--ow', o.offsetWidth + 'px'); m.firstElementChild.textContent = `${Math.round(o.offsetWidth / PX / 60)}分前`; }
}
/* 席が止まって、報告か質問が出た。左から抜けて「要確認」に入る */
function owaru(id, ato){
  const li = $(`[data-li="${id}"]`), to = $('#tban b')?.getBoundingClientRect(); if (!li || !li.offsetParent || !to || !ugokuka()) return ato();
  const a = li.querySelector('.sc'); tobasu(a.cloneNode(true), a.getBoundingClientRect(), to, .2, ato); a.style.visibility = 'hidden';
  li.animate([{opacity:1, height:li.offsetHeight + 'px'}, {opacity:0, height:li.offsetHeight + 'px', offset:.3}, {opacity:0, height:0}], {duration:600, fill:'forwards', easing:'ease'});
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
