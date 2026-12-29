/* ---------- 赤字。裁定中に資料・成果物・会話を押すと番号が付き、下の欄に書いた文と一緒に送る。
   番号 1 つ = {o:どの物か, k:その中の場所, …}
     o = {f:ファイルの番号, n:名前, p:場所} か {s:会話, t:報告か言葉の時刻, kao:'me' か 'an'}
     場所 = x・y (点。%)・w・h (四角で囲んだ範囲。%)・v・v2 (動画と音声の秒)・c (表のセル)・t (そこの文)・sel (文を選んだ)・g (動画のその場面を写した画像)
   同じ文の中に、いくつの資料の赤字が混ざってもよい ---------- */
const AKASU = 20, AKABA = '#naka,.np>.naka,#zoom .zz';
const KAIWA_AKA = false;       // true なら、会話だけは「裁定」を押す前から番号を付けられる
const akaOn = e => !!(e?.isConnected && e.closest?.(AKABA) && !e.closest('.nao,[inert]') && (S.shusei || (KAIWA_AKA && e.closest('.kwn') && !e.closest('.fv'))));
/* 場所を表す data-k は、見るときも番号を描くために残す。「ここで直す」の入力用の属性には触らない */
function akaRole(e, n){
  if (e.closest('.nao')) return;
  if (!akaOn(e)) {
    if (e._akaRole) { for (const [a, v] of e._akaRole) v === null ? e.removeAttribute(a) : e.setAttribute(a, v); delete e._akaRole; }
    return;
  }
  e._akaRole ??= ['role', 'tabindex', 'aria-label'].map(a => [a, e.getAttribute(a)]);
  e.tabIndex = n ? -1 : 0; e.setAttribute('role', 'button'); if (karaRan(e)) e.setAttribute('aria-label', ranNa(e));
}
const akaMoto = e => { const v = e.closest('.fv[data-fv]'); if (v) { const m = FM[ofK(v.dataset.fv)] || {}; return {f:v.dataset.fv, n:m.n || '', p:m.p || ''}; } const h = e.closest('[data-hk]'), w = e.closest('.kwn'); if (h && w) return {s:w.dataset.id, t:+h.dataset.hk.slice(1).split('-')[0], kao:h.dataset.hk[0] === 'y' ? 'me' : 'an'}; const g = e.closest('[data-img]'); return g ? {g:g.dataset.img.slice(1)} : {b:1}; };
const akaMae = e => { const v = e.closest('.fv[data-fv]'); return v ? v.dataset.fv + '|' : e.closest('.kwn') ? e.closest('.kwn').dataset.id + '|' : ''; };
/* 押せる所に、場所の番号を付ける。ファイルの番号と会話の番号が頭に付くので、大きく見る画面に移っても、同じ所に出る */
function setPins(){
  if (KAKO && !akaOn(KAKO.e || KAKO.c)) kakoOwari({type:'pointercancel'});
  if (OBI && !akaOn(OBI.o)) obiYame();
  if (!akaOn(erabuB._p?.[0])) { erabuB.hidden = true; erabuB._p = null; }
  if (!S.shusei) $$('.obi2').forEach(o => { delete o._kara; });
  $$(AKABA).forEach(r => { const c = new Map(); r.querySelectorAll('[data-pin]').forEach(e => {
    if (karaRan(e) && !e.closest('tr')) { e.removeAttribute('data-pin'); return; }
    const m = akaMae(e), n = c.get(m) || 0; c.set(m, n + 1);
    if (!e.closest('.kwn')) e.dataset.k = m + (e.dataset.img || (e.dataset.c ? `${hyouNa(e)}!${e.dataset.c}` : 'p' + n));
    akaRole(e, n);
  }); });
  $$('.vp').forEach(e => { e.inert = !S.shusei; });
  paintPins(); saiteiKaku();
}
const akaBasho = p => $$(`:is(${AKABA}) [data-k="${CSS.escape(p.k)}"]`);
function paintPins(){
  $$('.bd,.kako:not(.ima)').forEach(b => b.remove()); $$('.has').forEach(e => e.classList.remove('has'));
  S.pins.forEach((p, n) => { if (p.i !== undefined) return; if (p.v !== undefined) return obiEgaku(p, n);
    akaBasho(p).forEach(e => { const b = document.createElement('span'), g = e.querySelector('.pgi') || e; b.className = 'bd'; b.textContent = n + 1; b.dataset.ban = n; b.title = '押すと、この赤字を消す';
      if (p.x === undefined) { e.classList.add('has'); e.prepend(b); return; } b.classList.add('p'); b.style.left = p.x + '%'; b.style.top = p.y + '%'; if (p.w) { const k = document.createElement('i'); k.className = 'kako'; k.style.cssText = `left:${p.x}%;top:${p.y}%;width:${p.w}%;height:${p.h}%`; g.append(k); } g.append(b); }); });
  obiNaoshi(); akaOkuru();
}
/* 番号を 1 つ足し、下の欄に ① を置いて、すぐ書けるようにする */
function pinTasu(p, e){
  if (!akaOn(e)) return null;
  const b = $('#bun'); if (S.pins.length >= AKASU) { S.note = {w:`赤字は 1 回に ${AKASU} 個まで。送ってから、続きを入れる`}; drawNote(); b.focus(); return null; }
  p = {...p, o:p.o || akaMoto(e)}; S.pins.push(p); b.value = (b.value.trim() ? b.value.trimEnd() + '\n' : '') + MARU(S.pins.length - 1) + ' '; b.focus({preventScroll:true}); b.setSelectionRange(b.value.length, b.value.length); paintPins(); drawKaku(); return p;
}
const marume = (s, n) => { s = (s || '').replace(/[\u200b\u2060]/g, '').replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n) + '…' : s; };
const pct = (v, w) => Math.round(Math.min(100, Math.max(0, v / w * 100)) * 10) / 10;
/* 画像かページの上の点 (x2・y2 があれば四角) を、絵の幅と高さに対する % にする */
function eBasho(e, x, y, x2, y2){ const g = e.querySelector('img'); if (!g) return {}; const r = g.getBoundingClientRect(), a = {x:pct(Math.min(x, x2 ?? x) - r.left, r.width), y:pct(Math.min(y, y2 ?? y) - r.top, r.height)}; return x2 === undefined ? a : {...a, w:Math.round((pct(Math.max(x, x2) - r.left, r.width) - a.x) * 10) / 10, h:Math.round((pct(Math.max(y, y2) - r.top, r.height) - a.y) * 10) / 10}; }
/* その範囲に入っている、ページの中の文 */
const naibun = (e, a) => { const l = [...e.querySelectorAll('.dn')], g = e.querySelector('img'); if (!l.length || !g) return ''; const r = g.getBoundingClientRect(), m = FM[ofK(e.closest('.fv').dataset.fv)]; return marume(l.filter(d => { const q = d.getBoundingClientRect(), x = pct(q.left - r.left, r.width), y = pct(q.top - r.top, r.height), x2 = pct(q.right - r.left, r.width), y2 = pct(q.bottom - r.top, r.height); return a.w ? x < a.x + a.w && x2 > a.x && y < a.y + a.h && y2 > a.y : x <= a.x && x2 >= a.x && y <= a.y && y2 >= a.y; }).map(d => d.textContent || m?.dan?.find(x => x[0] === d.dataset.d)?.[1] || '').join(' / '), 80); };
/* 番地の無い表 (CSV・文書・報告の中の表) は、行の番号と先頭の字、列の見出しで言う */
const cellNa = c => { if (c.dataset.c) return c.dataset.ad || naoMidashi(FM[ofK(c.closest('.fv').dataset.fv)], c); const t = c.closest('table'), q = c.parentElement, h = marume(t.rows[0]?.cells[c.cellIndex]?.textContent, 24), a = marume(q.cells[0]?.textContent, 24); return q.rowIndex ? `${q.rowIndex} 行目${a && c.cellIndex ? ` (${a})` : ''}の「${h || `左から ${c.cellIndex + 1} 番目`}」の欄` : '列の見出し'; };
function pinSuru(e, ev, kako){
  if (!akaOn(e)) return;
  const p = {k:e.dataset.k};
  if (e.dataset.img) { Object.assign(p, kako || (ev?.clientX ? eBasho(e, ev.clientX, ev.clientY) : {}), {u:e.dataset.t || ''}); const w = p.x !== undefined && naibun(e, p); if (w) p.t = w; }
  else if (!karaRan(e) && e.closest('td') && (e.matches('td') || e.dataset.c)) { p.c = cellNa(e); if (kako?.c2) p.c2 = kako.c2; p.t = marume(e.textContent, 60); }
  else if (karaRan(e)) p.ran = ranNa(e); else p.t = marume(jiIn(e), 160);
  if (p.x === undefined && !p.c2 && S.pins.some(x => x.k === p.k && !x.sel)) { $('#bun').focus(); return; } pinTasu(p, e);
}
/* 番号を文から消すと、付けた所の番号も消える。付けた所の番号を押しても消える */
function awaseru(){
  const b = $('#bun'), keep = S.pins.filter((_, n) => b.value.includes(MARU(n))); if (keep.length === S.pins.length) return;
  let v = b.value, k = 0; S.pins.forEach((_, n) => { if (v.includes(MARU(n))) v = v.replace(MARU(n), MARU(k++)); }); S.pins = keep; const c = b.selectionStart; b.value = v; b.setSelectionRange(c, c); paintPins(); }
function pinKesu(n){ const b = $('#bun'), v = b.value, i = v.indexOf(MARU(n)); if (i < 0) return; const j = v.slice(i + 1).search(/[①-⑳]/), z = j < 0 ? v.length : i + 1 + j; if (v.slice(i + 1, z).trim()) { b.focus(); b.setSelectionRange(i, z); return; } b.value = (v.slice(0, i) + v.slice(z)).replace(/\n+$/, ''); awaseru(); drawKaku(); }

/* ---------- 四角で囲む。画像・ページ・動画の上を、押したまま動かす。表は、押したまま動かすとセルの範囲になる ---------- */
let KAKO = null;
document.addEventListener('pointerdown', e => {
  if (e.button || !e.isPrimary || !akaOn(e.target) || e.target.closest('.bd,.obi2,button,a,input,select,textarea')) return;
  const g = e.target.closest('[data-pin][data-img],.vwaku'), c = e.target.closest('td[data-pin]');
  if (!g && !c) return;
  if (g?.matches('.vwaku') && e.clientY > g.querySelector('video').getBoundingClientRect().bottom - (IP ? 64 : 48)) return;
  KAKO = {id:e.pointerId, e:g, c:g ? null : c, x:e.clientX, y:e.clientY, l:[]};
  if (g) e.preventDefault();
});
const cellAida = (a, b) => { const t = a.closest('table'), i = [a.parentElement.rowIndex, b.parentElement.rowIndex].sort((x, y) => x - y), h = e => { const r = e.getBoundingClientRect(); return [r.left + 2, r.right - 2]; }, [x1, x2] = [h(a), h(b)], l = Math.min(x1[0], x2[0]), r = Math.max(x1[1], x2[1]); return [...t.rows].slice(i[0], i[1] + 1).flatMap(q => [...q.cells]).filter(c => { const [p, q] = h(c); return q > l && p < r && c.dataset.pin !== undefined; }); };
document.addEventListener('pointermove', e => {
  if (!KAKO || e.pointerId !== KAKO.id || Math.hypot(e.clientX - KAKO.x, e.clientY - KAKO.y) < 7 && !KAKO.ima) return;
  if (KAKO.c) { const c = document.elementFromPoint(e.clientX, e.clientY)?.closest?.('td[data-pin]'); if (!c || c.closest('table') !== KAKO.c.closest('table') || (c === KAKO.c && !KAKO.l.length)) return; getSelection().removeAllRanges(); KAKO.ima = 1; KAKO.l.forEach(x => x.classList.remove('era2')); KAKO.l = cellAida(KAKO.c, c); KAKO.saki = c; KAKO.l.forEach(x => x.classList.add('era2')); return; }
  const g = KAKO.e.querySelector('img,video').getBoundingClientRect(); if (!KAKO.ima) { KAKO.ima = document.createElement('i'); KAKO.ima.className = 'kako ima'; (KAKO.e.closest('dialog') || document.body).append(KAKO.ima); }
  const X = Math.min(g.right, Math.max(g.left, e.clientX)), Y = Math.min(g.bottom, Math.max(g.top, e.clientY)); KAKO.x2 = X; KAKO.y2 = Y; KAKO.ima.style.cssText = `left:${Math.min(X, KAKO.x)}px;top:${Math.min(Y, KAKO.y)}px;width:${Math.abs(X - KAKO.x)}px;height:${Math.abs(Y - KAKO.y)}px`;
});
let KAKOT = 0;
const kakoOwari = e => { const k = KAKO; if (e.pointerId !== undefined && e.pointerId !== k?.id) return; KAKO = null;
  /* タッチでは動画の再生コントロールが click を受け取ることがある。点は指を離したときに確定する */
  if (!k?.ima) {
    if (IP && e.type === 'pointerup' && e.pointerType === 'touch' && k?.e?.matches('.vwaku') && Math.hypot(e.clientX - k.x, e.clientY - k.y) <= 5) {
      KAKOT = Date.now(); dougaAka(k.e, k.x, k.y);
    }
    return;
  }
  KAKOT = Date.now(); if (k.c) { k.l.forEach(x => x.classList.remove('era2')); if (e.type === 'pointerup' && k.l.length > 1) { const l = k.l; pinSuru(l[0], null, {c2:cellNa(l.at(-1))}); } return; }
  k.ima.remove(); if (e.type !== 'pointerup' || Math.abs(k.x2 - k.x) < 6 || Math.abs(k.y2 - k.y) < 6) return; if (k.e.matches('.vwaku')) dougaAka(k.e, k.x, k.y, k.x2, k.y2); else pinSuru(k.e, null, eBasho(k.e, k.x, k.y, k.x2, k.y2)); };
['pointerup', 'pointercancel'].forEach(t => document.addEventListener(t, kakoOwari));
document.addEventListener('dragstart', e => { if (e.target.tagName === 'IMG' && (akaOn(e.target) || e.target.closest('.pg[data-pin]'))) e.preventDefault(); });

/* ---------- 選んだ文に赤字。長い段落の、直したい所だけを指せる ---------- */
const erabuB = (() => { const b = document.createElement('button'); b.id = 'erabub'; b.type = 'button'; b.hidden = true; b.innerHTML = `${IC.akaji}選んだ所に赤字`; return b; })();
function erabuMiru(){
  const s = getSelection(), r = s.rangeCount && !s.isCollapsed ? s.getRangeAt(0) : null, w = r ? marume(String(s), 400) : '', a = r && (r.startContainer.nodeType === 1 ? r.startContainer : r.startContainer.parentElement), e = a?.closest(':is(' + AKABA + ') [data-pin]');
  if (!w || !akaOn(e) || e.dataset.img) { erabuB.hidden = true; erabuB._p = null; return; } const q = r.getClientRects()[0]; if (!q) return; const h = e.closest('dialog') || document.body; if (erabuB.parentElement !== h) h.append(erabuB);
  erabuB.hidden = false; erabuB.style.left = Math.max(8, Math.min(innerWidth - 170, q.left)) + 'px'; erabuB.style.top = (q.top > 110 ? q.top - 44 : r.getBoundingClientRect().bottom + 8) + 'px'; erabuB._p = [e, w];
}
document.addEventListener('selectionchange', () => { clearTimeout(erabuB._t); erabuB._t = setTimeout(erabuMiru, 160); }); erabuB.addEventListener('pointerdown', e => e.preventDefault());
erabuB.addEventListener('click', e => { e.stopPropagation(); if (!akaOn(erabuB._p?.[0])) return; const [el, w] = erabuB._p; erabuB._p = null; getSelection().removeAllRanges(); erabuB.hidden = true; pinTasu({k:el.dataset.k, t:w, sel:1}, el); });
document.addEventListener('scroll', () => { if (!erabuB.hidden) erabuMiru(); }, {capture:true, passive:true});

/* ---------- 動画と音声。画面を押すと止まり、その時刻のその場所に赤字が付く。下の帯を動かすと、始めから終わりまでの区間になる ---------- */
const jikoku = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const dougaHtml = (m, u) => { const v = m.s === 'v'; return `<div class="${v ? 'vwaku' : 'awaku'}" data-m="${m.k}">${v ? `<video src="${u}" controls preload="metadata" playsinline${IP ? ` poster="t/${m.k}.jpg"` : ''}></video>` : `<audio src="${u}" controls preload="metadata"></audio>`}</div><div class="obi2" data-m="${m.k}"><i class="ima2"></i></div><p class="vp"><button class="bt" data-act="vpin">${IC.akaji}<span class="vt">0:00 に赤字</span></button><button class="bt" data-act="vkara">${IC.akaji}<span class="vk">ここから</span></button><small>${v ? (IP ? '画面の上の方を押すと、その場所に付く' : '<span>動画の上を押すか、四角く囲むと、その場所に付く。</span>') : ''}${IP ? '' : '<span>下の帯を横に動かすと、区間に付く</span>'}</small></p>`; };
const vOf = e => e.closest('.fv')?.querySelector('video,audio');
/* その場面を写して、赤い枠を付けた画像にする。AI は動画を見られないので、送るときに一緒に渡す */
async function bamenUtsusu(v, p){
  if (!v.videoWidth) return; const c = document.createElement('canvas'), k = Math.min(1, 1280 / v.videoWidth), g = c.getContext('2d'); c.width = v.videoWidth * k; c.height = v.videoHeight * k; g.drawImage(v, 0, 0, c.width, c.height); g.strokeStyle = '#e0261c'; g.lineWidth = 4;
  if (p.w) g.strokeRect(p.x / 100 * c.width, p.y / 100 * c.height, p.w / 100 * c.width, p.h / 100 * c.height); else if (p.x !== undefined) { g.beginPath(); g.arc(p.x / 100 * c.width, p.y / 100 * c.height, 26, 0, 7); g.stroke(); }
  const b = await new Promise(ok => c.toBlob(ok, 'image/jpeg', .88)); if (b) { const r = await gazouOkuru(b); if (r.ok) p.g = {na:r.na, p:r.p}; }
}
function dougaAka(w, x, y, x2, y2){
  if (!akaOn(w)) return;
  const v = w.querySelector('video'), r = v.getBoundingClientRect(), s = v.videoWidth ? Math.min(r.width / v.videoWidth, r.height / v.videoHeight) : 0, W = s * v.videoWidth || r.width, H = s * v.videoHeight || r.height, L = r.left + (r.width - W) / 2, T = r.top + (r.height - H) / 2, a = {x:pct(Math.min(x, x2 ?? x) - L, W), y:pct(Math.min(y, y2 ?? y) - T, H)}; if (x2 !== undefined) { a.w = Math.round((pct(Math.max(x, x2) - L, W) - a.x) * 10) / 10; a.h = Math.round((pct(Math.max(y, y2) - T, H) - a.y) * 10) / 10; }
  v.pause(); const p = pinTasu({k:`${akaMae(w)}v${S.pins.length}_${Date.now() % 1e6}`, v:v.currentTime, ...a}, w); if (p) bamenUtsusu(v, p).catch(() => { /* 写せなくても、時刻と場所は送れる */ });
}
/* 動画の上の番号と、下の帯の番号・区間 */
function obiEgaku(p, n){
  $$(`:is(${AKABA}) .fv[data-fv="${CSS.escape(p.o.f)}"]`).forEach(f => { const v = f.querySelector('video,audio'), o = f.querySelector('.obi2'); if (!v || !o) return; const D = v.duration || 1;
    const b = document.createElement('span'); b.className = 'bd o'; b.textContent = n + 1; b.dataset.ban = n; b.style.left = p.v / D * 100 + '%'; b.title = jikoku(p.v); if (p.v2 !== undefined) { const k = document.createElement('i'); k.className = 'kako o'; k.style.left = p.v / D * 100 + '%'; k.style.width = (p.v2 - p.v) / D * 100 + '%'; o.append(k); } o.append(b);
    const w = f.querySelector('.vwaku'); if (!w || p.x === undefined || !v.videoWidth) return; const s = Math.min(v.clientWidth / v.videoWidth, v.clientHeight / v.videoHeight), W = s * v.videoWidth, H = s * v.videoHeight, L = v.offsetLeft + (v.clientWidth - W) / 2, T = v.offsetTop + (v.clientHeight - H) / 2;
    const q = document.createElement('span'); q.className = 'bd p v'; q.dataset.v = p.v; q.dataset.ban = n; q.textContent = n + 1; q.style.cssText = `left:${L + p.x / 100 * W}px;top:${T + p.y / 100 * H}px`; if (p.w) { const k = document.createElement('i'); k.className = 'kako v'; k.dataset.v = p.v; k.style.cssText = `left:${L + p.x / 100 * W}px;top:${T + p.y / 100 * H}px;width:${p.w / 100 * W}px;height:${p.h / 100 * H}px`; w.append(k); } w.append(q); });
}
/* 帯の今の所と、動画の上の番号 (付けた時刻の前後 0.6 秒だけ見せる) */
const obiNaoshi = () => $$('.obi2').forEach(o => { const v = vOf(o); if (!v) return; const t = v.currentTime; o.querySelector('.ima2').style.left = t / (v.duration || 1) * 100 + '%'; const f = o.closest('.fv'); f.querySelectorAll('.vwaku [data-v]').forEach(x => { x.hidden = Math.abs(x.dataset.v - t) > .6; }); const w = f.querySelector('.vt'), k = f.querySelector('.vk'); if (w) w.textContent = `${jikoku(t)} に赤字`; if (k) k.textContent = o._kara === undefined ? 'ここから' : `${jikoku(o._kara)} からここまでに赤字`; });
['timeupdate', 'seeked', 'loadedmetadata'].forEach(t => document.addEventListener(t, e => { if (!e.target.closest?.(AKABA)) return; if (t === 'loadedmetadata') paintPins(); else obiNaoshi(); }, true));
let OBI = null;
const obiYame = () => { OBI?.k?.remove(); OBI = null; };
document.addEventListener('pointercancel', e => { if (OBI?.id === e.pointerId) obiYame(); });
document.addEventListener('pointerdown', e => { const o = e.target.closest('.obi2'); if (!o || e.button || !e.isPrimary || !akaOn(o) || e.target.closest('.bd')) return; e.preventDefault(); const v = vOf(o), r = o.getBoundingClientRect(), t = x => Math.min(1, Math.max(0, (x - r.left) / r.width)) * (v.duration || 0); o.setPointerCapture(e.pointerId); OBI = {id:e.pointerId, o, v, t, a:t(e.clientX), b:t(e.clientX), x:e.clientX}; v.pause(); v.currentTime = OBI.a; });
document.addEventListener('pointermove', e => { if (!OBI || e.pointerId !== OBI.id || Math.abs(e.clientX - OBI.x) < 6 && !OBI.k) return; const {o, v, t} = OBI; if (!OBI.k) { OBI.k = document.createElement('i'); OBI.k.className = 'kako o ima'; o.append(OBI.k); } OBI.b = t(e.clientX); v.currentTime = OBI.b; const [a, b] = [OBI.a, OBI.b].sort((x, y) => x - y), D = v.duration || 1; OBI.k.style.left = a / D * 100 + '%'; OBI.k.style.width = (b - a) / D * 100 + '%'; OBI.k.dataset.w = `${jikoku(a)}〜${jikoku(b)}`; });
document.addEventListener('pointerup', e => { const x = OBI; if (e.pointerId !== x?.id) return; OBI = null; if (!x?.k) return; x.k.remove(); const [a, b] = [x.a, x.b].sort((p, q) => p - q); if (b - a < .3) return; kukanAka(x.o, a, b); });
const kukanAka = (o, a, b) => { const v = vOf(o), p = pinTasu({k:`${akaMae(o)}v${S.pins.length}_${Date.now() % 1e6}`, v:a, v2:b}, o); if (p && v.videoWidth) { v.addEventListener('seeked', () => bamenUtsusu(v, p).catch(() => {}), {once:true}); v.currentTime = a; } };
document.addEventListener('click', e => { const w = e.target.closest('.vwaku'); if (e.target.tagName !== 'VIDEO' || !akaOn(w)) return; const v = e.target, r = v.getBoundingClientRect(); if (e.clientY > r.bottom - (IP ? 64 : 48)) return; e.preventDefault(); if (IP && e.pointerType === 'touch' || Date.now() - KAKOT < 300) return; dougaAka(w, e.clientX, e.clientY); }, true);

/* ---------- 送る文。AI が場所を読み取れるように、番号ごとに場所を書く ---------- */
const motoNa = (o, p) => o.f ? `「${o.n}」${p.md ? `の「${p.md}」の章` : ''}` : o.s ? `${dt(o.t)} の${o.kao === 'me' ? '私の指示' : '報告'}` : '';
const jikanBa = p => p.v2 !== undefined ? `${jikoku(p.v)}〜${jikoku(p.v2)} の区間` : `${jikoku(p.v)} の${/\.(?:mp3|wav|m4a|aac|ogg|flac)$/i.test(p.o?.n || '') ? '所' : '画面'}`;
function pinBa(p){
  const o = p.o || {}, a = p.x === undefined ? '' : p.w ? `左から ${Math.round(p.x)}〜${Math.round(p.x + p.w)}%、上から ${Math.round(p.y)}〜${Math.round(p.y + p.h)}% の範囲` : `左から ${Math.round(p.x)}%、上から ${Math.round(p.y)}% の所`, t = p.t ? `「${p.t}」` : '';
  const b = p.v !== undefined ? [jikanBa(p), a].filter(Boolean).join('の、') : p.c ? (p.c2 ? `${p.c} から ${p.c2} までのセル` : `${p.c}${t}`) : p.ran ? p.ran : a ? `${p.u ? p.u + 'の、' : ''}${a}${t ? `。そこの文は${t}` : ''}` : p.u && !t ? p.u : `${t}${p.sel ? 'の部分' : ''}`;
  return [motoNa(o, p), b].filter(Boolean).join('の、');
}
/* shin = 新しいセッションに送る。元の会話を知らないので、会話の名前と記録の場所も付ける */
function akajiBun(t, shin){
  if (!S.pins.length) return t; const l = t.split(/(?=[①-⑳])/).map(x => x.trim()).filter(Boolean), ps = S.pins, F = new Map(ps.filter(p => p.o?.f).map(p => [p.o.f, p.o])), kw = [...new Set(ps.filter(p => p.o?.s).map(p => p.o.s))];
  const ashi = [...[...F.values()].map(o => `ファイル「${o.n}」: ${o.p}`), ...ps.flatMap((p, n) => p.g ? [`${MARU(n)} の画面を写した画像: \`${p.g.p}\``] : []), ...(shin ? kw.map(i => `元の会話「${SK[i]?.t || ''}」の記録: ${claudeGata(SK[i]?.ai) ? `${window.IE}/${SK[i].ai === 'claude-codex' ? '.claude-codex/config' : '.claude'}/projects/*/${i}-*.jsonl` : `セッション ${i}`}`) : [])];
  return `赤字を入れた。番号ごとに、場所と直してほしいことを書く。\n${l.map(x => { const p = ps[x.codePointAt(0) - 0x2460]; return p ? `${x[0]} ${pinBa(p)}\n   → ${x.slice(1).trim() || 'ここを見てほしい'}` : x; }).join('\n')}${ashi.length ? '\n\n' + ashi.join('\n') : ''}`;
}
