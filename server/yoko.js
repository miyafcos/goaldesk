/* ---------- 右の欄の下半分。成果物・前提・決めたことを、画面を移らずに見る ---------- */
const YK = {}, ZT = new Map();                                         // 件 → 選んだ見出し / 会話の並び → {t:読んだ時刻, l:前提}
/* その件の会話。席なら 1 つ、木の成果物なら、これまでに関わった全部 */
const kaiwaAll = k => I[k].seki ? [I[k].seki] : [...new Set([kaiwaOf(k), ...kusariOf(k).map(e => e[0] === 'y' ? e[3] : e[4])])].filter(i => SK[i] || SK_.has(i));
/* 見出しは、中身のある物だけを出す。te = 稼働中のセッション */
function yokoHtml(k, b, te){
  const km = kimeL(k), l = [...(te ? [['te', 'していること', 0]] : []), ['dekita', '成果物', dekitaL(k).length], ['zentei', '前提', 0], ...(km.length ? [['kime', '決めたこと', km.length]] : [])], t = l.some(x => x[0] === YK[k]) ? YK[k] : l[0][0];
  return `<section class="yk"><div class="yt" role="tablist" aria-label="この件の資料">${l.map(([i, n, c]) => `<button role="tab" aria-selected="${i === t}" data-yk="${k}:${i}" data-f="yk-${i}">${n}${c ? `<b>${c}</b>` : ''}</button>`).join('')}</div>${t === 'te' ? '<ul id="slog"></ul>' : {dekita:dekitaHtml, zentei:zenteiHtml, kime:kimeYoko}[t](k)}</section>`;
}

/* 成果物。この件の会話で作ったファイルと、木の成果物の版。押すと、会話の横に並ぶ */
const dekitaL = k => { const m = new Map(), z = SK_.get(I[k].seki); kaiwaAll(k).forEach(i => SK[i] && kaiwaFairu(SK[i]).forEach(([t, j, n]) => { if (!BUHIN.has(j) && (SEIKA.test(n) || BUNSHO.test(n)) && !(m.get(j)?.t > t)) m.set(j, {i:j, n, t}); })); (z?.sa || []).forEach(([j, n, t, w]) => { if (w && !BUHIN.has(j) && (SEIKA.test(n) || BUNSHO.test(n))) m.set(j, {i:j, n, t:mi(t), ima:1}); }); return [...m.values()].sort((a, b) => b.t - a.t); };
const hanL = k => I[k].seki ? [] : kusariOf(k).map((e, n) => ({e, n})).filter(x => x.e[0] === 'v').reverse();
const dkLi = x => `<li><button data-nb="${x.i}" data-na="${esc(x.n)}" aria-pressed="${S.nara?.i === x.i}">${SEIKA.test(x.n) ? chibi(['f', x.i, x.n]) : `<span class="zk">文書</span>`}<span><b>${esc(naDe(x.n))}</b><small>${shu(x.n)}　${x.ima ? '作っている途中' : dt(x.t)}</small></span></button></li>`;
function dekitaHtml(k){
  const l = dekitaL(k), a = l.filter(x => SEIKA.test(x.n)), b = l.filter(x => !SEIKA.test(x.n)), h = hanL(k);
  return `${h.length > 1 ? `<h3>これまでの版<b>${h.length}</b></h3><ul class="zt">${h.map(({e, n}, j) => `<li><button data-zoom="${k}/${n}">${chibi(e[3])}<span><b>${esc(e[2])}</b><small>${h.length - j} 版　${dt(e[1])}</small></span></button></li>`).join('')}</ul>` : ''}${a.length ? `<h3>${h.length > 1 ? 'この件で作ったファイル' : '作ったファイル'}<b>${a.length}</b></h3><ul class="zt">${a.map(dkLi).join('')}</ul>` : ''}${b.length ? `<h3>文書<b>${b.length}</b></h3><ul class="zt">${b.map(dkLi).join('')}</ul>` : ''}` || '<p class="nai">まだ無い。できると、ここに出る</p>';
}

/* 決めたこと。選択肢で答えた物と、「決めた」と印の付いた指示だけ。1 行目に決まった中身、その下に、何を聞かれて決めたか */
const kotaL = i => (SK[i]?.kota || []).flatMap(([t, l]) => l.map(([q, a]) => ({t, w:osuN(a), q, i})));
const kimeY = k => (KUSARI[k] || []).filter(e => e[0] === 'y' && e[4] === '決めた' && (e[2] || e[6])).map(e => ({t:e[1], w:(e[6] || e[2]).replace(/^確認の答え[:：]\s*/, ''), q:e[6] && e[2] ? `「${e[2]}」` : '', i:e[3]}));
const kimeL = k => { const ids = kaiwaAll(k), y = I[k].seki ? Object.keys(KUSARI).filter(j => I[j]).flatMap(kimeY).filter(x => x.i === I[k].seki) : kimeY(k), m = new Set(); return [...y, ...ids.flatMap(kotaL)].sort((a, b) => b.t - a.t).filter(x => { const j = x.i + Math.round(x.t) + x.w; return !m.has(j) && m.add(j); }); };
const kimeLi = (x, na = '') => `<li><a href="#kaiwa/${x.i}/${Math.round(x.t)}"><b>${esc(x.w)}</b>${x.q ? `<small>${esc(x.q)}</small>` : ''}<time>${dt(x.t)}${na ? `　${esc(na)}` : ''}</time></a></li>`;
function kimeYoko(k){
  const l = kimeL(k), g = I[k].g, ids = new Set(kaiwaAll(k)), h = NARABI[g] ? SEKI.filter(s => s.g === g && !ids.has(s.id)).flatMap(s => kotaL(s.id).map(x => [x, s.t])).sort((a, b) => b[0].t - a[0].t) : [], M = KZ('sj', 40), H = KZ('sh', 20);
  return `<ol class="kmt">${l.slice(0, M).map(x => kimeLi(x)).join('')}</ol>${nokori('sj', l.length - M)}${h.length && l.length <= M ? `<h3>同じゴールの、ほかのセッションで決めたこと<b>${h.length}</b></h3><ol class="kmt">${h.slice(0, H).map(([x, n]) => kimeLi(x, n)).join('')}</ol>${nokori('sh', h.length - H)}` : ''}`;
}

/* 前提。この件の席が読んだ仕様・もらった物・決まり。押すと、中身の横に並ぶ */
async function zenteiYomu(ids){ const z = ZT.get(ids) || {l:null, t:0}; if (z.yomi) return; z.yomi = 1; ZT.set(ids, z); try { z.l = await totte('api/zentei?k=' + ids); } catch { z.l ??= []; } z.t = Date.now(); z.yomi = 0; draw(1); }
const zenteiLi = ([i, n, f, t, , w]) => { const s = shu(n), e = SEIKA.test(n); return `<li><button data-nb="${i}" data-na="${esc(n)}" aria-pressed="${S.nara?.i === i}">${e ? chibi(['f', i, n]) : `<span class="zk">${s === 'ファイル' ? '文書' : s}</span>`}<span><b>${esc(naDe(n))}</b><small>${esc(f.replace(/^_+/, ''))}　${maekara(t)}${w ? 'に直した' : ''}</small></span></button></li>`; };
function zenteiHtml(k){
  const g = I[k].g, zen = !!S.motto.zz, ids = (zen ? SEKI.filter(s => s.g === g).map(s => s.id) : kaiwaAll(k)).join(), z = ZT.get(ids); if (!z || Date.now() - z.t > 6e4) zenteiYomu(ids); if (!z?.l) return '<p class="nai">前提を読み込んでいる</p>';
  return `${z.l.map(([n, l, m]) => { return `<h3>${esc(n)}<b>${l.length}</b></h3><ul class="zt">${l.map(zenteiLi).join('')}</ul>${m ? `<p class="nai">ほかに、古い物が ${m} 件</p>` : ''}`; }).join('') || '<p class="nai">この成果物のセッションは、まだ何も読んでいない</p>'}${!zen && SEKI.some(s => s.g === g && !ids.includes(s.id)) ? '<button class="bt motto" data-act="motto" data-m="zz">このゴールのほかのセッションが読んだ物も出す</button>' : ''}`;
}

/* ---------- 前提を、中身の横に並べる。幅が足りない画面と iPhone では、大きく見る面で開く ---------- */
function naraberu(i, n){ if (IP || innerWidth <= 1240 || !$('#men .nara')) { taba = ''; fairuMiru(i, n); return; } S.nara = S.nara?.i === i ? null : {i, n}; draw(1); }
const naraHtml = () => S.nara ? `<header><h2>${esc(naDe(S.nara.n))}</h2><button class="bt" data-act="narayame" aria-label="並べるのをやめる">${IC.x}</button></header><div class="naka" id="nara" data-i="${S.nara.i}">${fvWaku(S.nara.i, S.nara.n)}</div>` : '';

/* ---------- 動いているターミナル。「あなたの番」と同じ並べ方で、中央に触っている物、右に頼んだことと段取り ---------- */
const imaKoto = z => ({id:'s-' + z.id, seki:z.id, g:z.g || 'cho', name:z.t, st:'ai', q:'', at:mi(z.at || z.s || z.h || 0), st0:'ima', when:'', steps:[], ima:1});
/* 閉じた会話。ログから開いたときに、同じ並べ方で出す */
const owaKoto = s => ({id:'s-' + s.id, seki:s.id, g:s.g || 'cho', name:s.t, st:'done', q:'', at:s.b, st0:'owa', when:'', steps:[], owa:1});
const owaRan = s => s.kako ? kakoRan(s) : `<h2>${OKUBUN.has(s.id) || MITO.some(x => x.s === s.id && x.st !== 'dame') ? '続きを始めている' : '終わった会話'}</h2><p class="miru">${dt(s.a)} から ${HI0(s.a) === HI0(s.b) ? hm(s.b) : dt(s.b)}。AI の作業 ${naga(s.act)}</p><p class="miru">下の欄に書くと、続きから始まる</p><section id="shai"></section>${yokoHtml('s-' + s.id)}`;
const imaNaka = z => `<div class="skd" data-seat="${z.id}"><span class="kb-e" data-jz></span><p class="iu3" data-iu></p><p class="say"><b data-say></b></p>${obHtml(z)}<p class="jikan"><span></span><span>いま</span></p></div><div class="okl" data-okl="${z.id}"></div>${IP ? '<section id="shai"></section>' : ''}`;   // okl = 送って、まだ読まれていない文 (okuKaku)。iPhone は、裏のエージェントを「詳細」でなくここに出す
function imaRan(z){
  const k = 's-' + z.id, ok = okuri(z.id) && !sagyou(z), u = ugoki(z), ob = OKUBUN.get(z.id), [w, t] = ob ? [ob.w, 0] : tanonda(z), tm = ['tome', 'kire'].includes(z.st);
  return `<h2>${ok ? okuIku(z.id) ? '送っている' : '送った' : z.st === 'tome' ? 'あなたが止めた' : u ? '稼働中' : z.st === 'hima' ? 'まだ何も頼んでいない' : z.yomenai ? 'まだ会話が始まっていない' : 'このセッションは止まっている'}</h2>${(ok || u) && (!tm || ok) && !IP ? '' : ok || u || tm ? `<div class="opts">${tm && !ok ? `<button class="op" data-act="tsuzukeru" data-sid="${z.id}"><b>続ける</b></button>` : `<button class="op" data-act="tomeru" data-sid="${z.id}"><b>${IC.stop}いったん止める</b></button>`}</div>` : '<p class="miru">下の欄に書くと、このセッションで始まる</p>'}
  ${w ? `<h3>${t || ob ? 'あなたの指示' : 'ほかのセッションからの指示'}</h3>${t ? kotoba(w, z.id, t) : `<span class="kt"><q>${esc(w)}</q></span>`}` : ''}<section id="sdan"></section>${IP && $('.mono #shai') ? '' : '<section id="shai"></section>'}${yokoHtml(k, miruN(k)[0][miruN(k)[1]]?.[0] === 'b', u && !z.yomenai)}`;
}
document.addEventListener('click', e => { let b; if (b = e.target.closest('[data-yk]')) { const [k, i] = b.dataset.yk.split(':'); YK[k] = i; draw(1); const c = $('.kimeru'), y = $('.yk'); if (!IP && c && y && c.scrollTop > y.offsetTop - c.offsetTop) c.scrollTop = y.offsetTop - c.offsetTop; } else if (b = e.target.closest('[data-nb]')) naraberu(b.dataset.nb, b.dataset.na); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && S.nara && !$('dialog[open]') && !DG.on && !/INPUT|TEXTAREA|SELECT|OPTION/.test(e.target.tagName)) ACT.narayame(); });
