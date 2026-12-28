/* ---------- エージェントの編成。skill の欄で、どの工程をどの AI が何体で受け持つかを選び、書く欄に付ける。編成と選べるモデルは hensei.py から来る ---------- */

IC.hen = sv('<circle cx="8" cy="3.750" r="2" fill="currentColor" fill-opacity=".14"/><path d="M8 5.750V8M3.250 10.250V9.500A1.500 1.500 0 0 1 4.750 8h6.500a1.500 1.500 0 0 1 1.500 1.500v.750M8 8v2.250"/><circle cx="3.250" cy="12" r="1.500" fill="currentColor"/><circle cx="8" cy="12" r="1.500" fill="currentColor"/><circle cx="12.750" cy="12" r="1.500" fill="currentColor"/>');
/* i = 選んでいる編成。変えた編成は、少し待ってからサーバーに覚えさせる (PC と iPhone で同じ物が出る)。t = 編成を最後に変えたか覚えさせた時刻。na = 名前の欄 ('atara' 別の編成として残す・'kae' 名前を変える)。hazu = 外した工程の中身。入れ直すと戻る */
const HS = {i:(() => { try { return localStorage.getItem('hensei'); } catch { return ''; } })() || 'kihon', tm:0, t:0, na:'', hazu:{}};
const hsL = () => DG.d?.hen?.l || [], hsIma = () => hsL().find(h => h.i === HS.i) || hsL()[0], hsY = y => DG.d.hen.y.find(x => x[0] === y)[1], hsMo = (a, mo) => DG.d.hen.e[a]?.find(m => m[0] === mo), hsTai = d => d.t.reduce((n, x) => n + x[3], 0);
/* 編成を渡せる、開いているセッション。null = 開いている会話はあるが渡せない (Claude でない)、undefined = 新しいセッションに頼む */
const hsSaki = () => { const m = muki(), z = m?.t === 'seki' && (SK_.get(m.id) || SK[m.id]); return z ? (z.ai || 'Claude') === 'Claude' && !z.yomu ? m : null : undefined; };
/* 進行役 = 編成を受け取るセッションのモデル */
const hsShin = () => { const s = hsSaki(), [a, mo, ef] = moIma(s || null), z = s && SK_.get(s.id); return a === 'Claude' ? [moMei(a, mo)?.[1] || z?.mo || 'Claude', ef] : [moMei('Claude', ERA.Claude.mo0)?.[1], moMei('Claude', ERA.Claude.mo0)?.[2]]; };
/* 視点を担当に分ける。hensei.py の wari と同じ分け方 */
const hsWari = (l, n) => Array.from({length:n}, (_, i) => { const r = l.filter((_, j) => j % n === i); return r.length ? r : [l[i % l.length]]; });
/* 一覧の 2 行目。AI ごとにマークを 1 つと、担当の体数。工程と体数が増えても、マークは 4 つまで */
const hsKazu = h => AIJUN.map(a => [a, h.dan.reduce((n, d) => n + hsTai({t:d.t.filter(x => x[0] === a)}), 0)]).filter(x => x[1]);
const hsB = (k, w, na, on, cl = '') => `<button type="button" data-hs="${esc(k)}"${na ? ` aria-label="${esc(na)}"` : ''}${on === undefined ? '' : ` aria-pressed="${on}"`}${cl}>${w}</button>`;
const hsGyou = (x, on) => { const l = hsKazu(x); return hsB(`era:${x.i}`, `<b>${esc(x.n)}</b><span>${l.map(([a, n]) => `<i>${aiK(a, 'agxn')}${n}</i>`).join('') || '進行役だけ'}</span>`, `${x.n}。${l.map(([a, n]) => `${a} ${n} 体`).join('、') || '進行役だけ'}`, on); };
function hsDan(d, i){
  const na = hsY(d.y), n = hsTai(d), w = DG.d.hen.wa[d.y], hitori = d.t.length < 2;
  const gyou = d.t.map((x, j) => { const [a, mo, ef, k] = x, m = a && hsMo(a, mo), t = `${na}の ${a ? m[1] : '進行役'}`;
    return `<div class="hsr"><span class="as">${aiK(a || 'Claude', `agxr${i}${j}`)}<select class="hsm" data-hs="mo:${i}:${j}" aria-label="${na}の担当"><option value=""${a ? '' : ' selected'}>${aiK('Claude', 'agx0')}<span>進行役がする</span></option>${AIJUN.filter(b => DG.d.hen.e[b]?.length).map(b => `<optgroup label="${b}">${optMo(DG.d.hen.e[b].map(y => [`${b}|${y[0]}`, y[1]]), `${a}|${mo}`, b)}</optgroup>`).join('')}</select></span>${m && m[3].length ? `<select data-hs="ef:${i}:${j}" aria-label="${esc(t)} の effort">${opt(m[3].map(e => [e, e]), ef)}</select>` : '<span></span>'}${a ? `<span class="hsk" role="group" aria-label="${esc(t)} の体数">${hsB(`he:${i}:${j}`, '−', '1 体減らす', undefined, k < 2 ? ' disabled' : '')}<b>${k}体</b>${hsB(`fu:${i}:${j}`, '＋', '1 体増やす', undefined, k > 4 ? ' disabled' : '')}</span>` : '<span></span>'}${hitori ? '<span></span>' : hsB(`kesu:${i}:${j}`, IC.x, `${t} を外す`, undefined, ' class="hsx"')}${j === d.t.length - 1 && j < 3 ? hsB(`nin:${i}`, `${IC.plus}担当`, `${na}の担当を足す`, undefined, ' class="hst"') : ''}</div>`; }).join('');
  const wari = d.y === 'check' && n > 1 ? hsWari(d.shi, n) : null; let p = 0;      // 担当が 2 体以上なら、どの担当がどの視点かを、担当の行ごとに出す
  const shita = [w && n > 1 ? `<span class="sg mini" role="group" aria-label="${na}の分け方">${w.map(([k, s]) => hsB(`wa:${i}:${k}`, s, '', d.wa === k)).join('')}</span>` : '', d.y === 'check' ? `<span class="hsv" role="group" aria-label="チェックの視点">${DG.d.hen.shi.map(s => hsB(`shi:${i}:${s}`, s, '', d.shi.includes(s))).join('')}</span>` : '', wari && !hitori ? `<small>${d.t.map(x => { const s = wari.slice(p, p += x[3]).flat(); return `<span>${esc(x[0] ? hsMo(x[0], x[1])[1] : '進行役')}: ${d.shi.filter(z => s.includes(z)).join('・')}</span>`; }).join('')}</small>` : ''].join('');
  return `<li><h4>${na}</h4><div>${gyou}${shita}</div></li>`;
}
/* 名前の行。変えた編成は、初めに戻すか、別の編成として残せる。自分の編成は、名前を変えるか、消せる */
function hsAtama(h){
  if (HS.na) return `<div class="dgn"><label>編成の名前<input id="hsna" maxlength="20" value="${HS.na === 'kae' ? esc(h.n) : ''}" autocomplete="off"></label>${hsB('namae', HS.na === 'kae' ? '名前を変える' : '残す', '', undefined, ' class="bt"')}</div>`;
  const l = h.j ? [['kae', '名前を変える'], ['kesuh', '消す']] : h.k ? [['modosu', '初めの編成に戻す'], ['atara', '別の編成として残す']] : [];
  return `<h3>${esc(h.n)}</h3>${l.map(([k, w]) => hsB(k, w, '', undefined, ' class="lk"')).join('')}${h.s ? `<p>${esc(h.s)}</p>` : ''}`;
}
function hsHtml(){
  const h = hsIma(); if (!h) return '<p class="nai">編成を読み込めなかった。ページを開き直す</p>'; const s = hsSaki(), [mo, ef] = hsShin(), ch = h.dan.some(d => d.y === 'check'), aru = !!$('#bun').value.trim(), l = hsL(), j = l.filter(x => x.j);
  return `<div class="hsl" role="group" aria-label="編成">${l.filter(x => !x.j).map(x => hsGyou(x, x === h)).join('')}${j.length ? `<p>自分の編成</p>${j.map(x => hsGyou(x, x === h)).join('')}` : ''}</div>
<div class="hsw"><header>${hsAtama(h)}</header>
<ol><li><h4>工程</h4><div><span class="hsv" role="group" aria-label="通す工程">${DG.d.hen.y.map(([y, n]) => { const on = h.dan.some(d => d.y === y); return hsB(`dan:${y}`, n, '', on, on && h.dan.length < 2 ? ' disabled' : ''); }).join('')}</span></div></li><li><h4>進行役</h4><div><p class="hss">${aiK('Claude', 'agx0')}<b>${esc(mo)}</b>${ef ? `<span>${esc(ef)}</span>` : ''}<small>${s ? `「${esc(s.w)}」が進める` : '下の欄で選んだモデル'}</small></p></div></li>${h.dan.map(hsDan).join('')}
${ch ? `<li><h4>直す回数</h4><div><span class="sg mini" role="group" aria-label="チェックで落ちたら直す回数">${[0, 1, 2, 3].map(n => hsB(`nao:${n}`, n ? `${n} 回まで` : '直さない', '', h.nao === n)).join('')}</span></div></li>` : ''}</ol>
<footer>${s === null ? '<small>編成は Claude のセッションが進めるので、新しいセッションで始まる</small>' : ''}${aru ? hsB('tsuke', '書く欄に付ける', '', undefined, ' class="bt"') + hsB('ima', s ? 'この編成で送る' : 'この編成で始める', '', undefined, ' class="bt hsg"') : hsB('tsuke', 'この編成で頼むことを書く', '', undefined, ' class="bt hsg"')}</footer></div>`;
}
const hsCopy = h => ({i:h.i, n:h.n, dan:structuredClone(h.dan), nao:h.nao}), hsDg = hen => K.dg?.k === 'waza' ? {...K.dg, hen} : {k:'hen', n:'', na:hen.n, s:'この編成に頼むことを書く', hen};
const hsEra = i => { HS.i = i; HS.na = ''; HS.hazu = {}; try { localStorage.setItem('hensei', i); } catch { /* 残せない設定のブラウザ */ } };
/* 書く欄に付けてある編成が h なら、付けた方も変える */
const hsFuda = h => { if (K.dg?.hen?.i === h.i) K.dg = hsDg(hsCopy(h)); };
/* 編成を変えた */
function hsKawaru(h){ HS.t = Date.now(); if (!h.j) h.k = 1; hsFuda(h); clearTimeout(HS.tm); HS.tm = setTimeout(() => hsNokosu(h.i, hsCopy(h)), 700); }
/* 編成を覚えさせる。h = null なら、初めの編成に戻す (自分の編成は消す) */
async function hsNokosu(i, h){
  HS.t = Date.now(); let r; try { r = await okuruS('api/hensei', {i, h}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } HS.t = Date.now();
  if (!r.ok) { shirase({w:`編成を覚えられなかった。${esc(r.w)}`, dame:1, k:'hensei'}); return false; }
  const l = hsL(), n = l.findIndex(x => x.i === i); if (n >= 0 && r.h) { if (h) l[n].k = r.h.k; else { l[n] = r.h; hsFuda(r.h); } } drawKaku(); return true;
}
/* 名前の欄を決めた。別の編成として残したときは、元の編成を初めの中身に戻す */
async function hsNamae(){
  const n = $('#hsna').value.trim(), h = hsIma(), l = hsL(), atara = HS.na === 'atara'; if (!n) { $('#hsna').focus(); return; } clearTimeout(HS.tm);
  const y = {...hsCopy(h), n, s:'', j:1, i:atara ? 'j' + Array.from(crypto.getRandomValues(new Uint8Array(3)), b => b.toString(16).padStart(2, '0')).join('') : h.i};
  if (!await hsNokosu(y.i, hsCopy(y))) return;
  if (atara) { l.push(y); if (K.dg?.hen?.i === h.i) K.dg = hsDg(hsCopy(y)); hsEra(y.i); drawKaku(); await hsNokosu(h.i, null); } else { l[l.indexOf(h)] = y; HS.na = ''; hsFuda(y); drawKaku(); }
  const b = $(`#dougu [data-hs="era:${y.i}"]`); b?.scrollIntoView({block:'nearest', inline:'center'}); b?.focus({preventScroll:true});
}
/* 自分の編成を消す。「元に戻す」で、同じ中身を同じ番号で残し直す */
async function hsKesu(h){
  clearTimeout(HS.tm); const l = hsL(), n = l.indexOf(h); if (!await hsNokosu(h.i, null)) return; l.splice(n, 1); hsEra(l[Math.min(n, l.length - 1)].i); drawKaku(); $(`#dougu [data-hs="era:${HS.i}"]`)?.focus({preventScroll:true});
  shirase({w:`編成「${esc(h.n)}」を消した`, undo:async () => { if (await hsNokosu(h.i, hsCopy(h))) { hsL().push(h); hsEra(h.i); drawKaku(); } }});
}
/* 編成を書く欄に付ける。Claude でないセッションを開いているときは、宛先を新しいセッションに替える */
function hsTsukeru(ima){
  const hen = hsCopy(hsIma()); if (hsSaki() === null) muki2(true); if (!hsSaki() && moIma(null)[0] !== 'Claude') { K.mo = ''; K.ef = ''; }
  K.dg = hsDg(hen); dgTojiru(); drawKaku(); if (ima) { OSUTOKI = 0; okuru(); } else $('#bun').focus();
}
function hsSuru(v, a){
  const [k, x, y] = v.split(':'), h = hsIma(), d = h.dan[x], t = d?.t[y], H = DG.d.hen; let f = v;
  if (k === 'era') { hsEra(x); drawDg(); $('#dougu .hsw').scrollTop = 0; const b = $(`#dougu [data-hs="${v}"]`); b.focus({preventScroll:true}); b.scrollIntoView({block:'nearest', inline:'center'}); return; }
  if (k === 'tsuke' || k === 'ima') { hsTsukeru(k === 'ima'); return; }
  if (k === 'modosu') { clearTimeout(HS.tm); HS.hazu = {}; hsNokosu(h.i, null).then(() => $(`#dougu [data-hs="era:${h.i}"]`)?.focus({preventScroll:true})); return; }
  if (k === 'atara' || k === 'kae') { HS.na = k; drawDg(); $('#hsna').select(); return; }
  if (k === 'namae') { hsNamae(); return; }
  if (k === 'kesuh') { hsKesu(h); return; }
  if (k === 'mo') { const [b, mo] = a.split('|'), m = b && hsMo(b, mo); d.t[y] = m ? [b, mo, m[3].includes(t[2]) ? t[2] : m[3].includes('high') ? 'high' : m[2], t[3]] : ['', '', '', 1]; }
  else if (k === 'ef') t[2] = a;
  else if (k === 'he') { t[3]--; if (t[3] < 2) f = `fu:${x}:${y}`; } else if (k === 'fu') { t[3]++; if (t[3] > 4) f = `he:${x}:${y}`; }
  else if (k === 'kesu') { d.t.splice(y, 1); f = `mo:${x}:0`; }
  else if (k === 'nin') { d.t.push([...(H.ta.find(m => !d.t.some(z => z[1] === m[1])) || H.ta[0])]); f = `mo:${x}:${d.t.length - 1}`; }
  else if (k === 'wa') d.wa = y;
  else if (k === 'shi') { const l = d.shi.includes(y) ? d.shi.filter(s => s !== y) : H.shi.filter(s => s === y || d.shi.includes(s)); if (!l.length) return; d.shi = l; }      // 視点は 1 つ以上
  else if (k === 'dan') { const o = h.dan.find(e => e.y === x); if (o) { if (h.dan.length < 2) return; HS.hazu[x] = o; h.dan = h.dan.filter(e => e !== o); } else h.dan = H.y.flatMap(([z]) => z === x ? [HS.hazu[x] || structuredClone(H.h.find(e => e.y === z))] : h.dan.filter(e => e.y === z)); }      // 工程も 1 つ以上
  else if (k === 'nao') h.nao = +x;
  hsKawaru(h); drawKaku(); $(`#dougu [data-hs="${CSS.escape(f)}"]`)?.focus({preventScroll:true});
}
document.addEventListener('click', e => { const b = e.target.closest('button[data-hs]'); if (b) hsSuru(b.dataset.hs); });
document.addEventListener('change', e => { if (e.target.matches('select[data-hs]')) hsSuru(e.target.dataset.hs, e.target.value); });
/* 名前の欄。Enter で決め、Esc は欄だけを閉じる (dougu.js の Esc は、パネルごと閉じる) */
document.addEventListener('keydown', e => {
  if (e.target.id !== 'hsna' || e.isComposing || !['Enter', 'Escape'].includes(e.key)) return; e.preventDefault(); e.stopImmediatePropagation();
  if (e.key === 'Enter') hsNamae(); else { const k = HS.na; HS.na = ''; drawDg(); $(`#dougu [data-hs="${k}"]`)?.focus({preventScroll:true}); }
}, true);
