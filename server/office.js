/* ---------- Word・Excel・PowerPoint。そのソフトが組んだ紙面で見て、段落かセルを押してその場で直す ---------- */
/* 番号 → {v:見せ方 (kami・ji), n:直している, w:保存の様子, m:{段落かセル: 直したばかりの字}, q:これから保存する直し, iku:送っている, yo:読み直している, mata:あとで読み直す, ng:読めなかった版, tn:紙面を待った回数,
   nt:いちばん後の直しの記録, ft:ここで保存した版, modo:戻している, atm:戻したあとの版 (読み直すまで), l:送っている途中の直し, dm:いちばん後の直しが断られた, sai:いちばん後に保存した直し [記録, 番号, 元の字]} */
const OV = {}, OFK = new Set(['hyou', 'docx', 'pptx', 'kami']), OFU = {};      // OFU = 共有の場所の物 → 手元のコピー
let NAO = null, UTENAI = null;                                         // 開いている入力欄 {k, e:押した所, i:段落かセル, t:元の字, at:出ていた版} / 選んでいるが打てない欄 {k, i, o:表の終わり, r:続けて打って着いた, u:そこで打った字, n:知らせ}
const ofv = k => OV[k] ??= {v:'', n:false, w:'', m:{}, q:[], iku:0, yo:0, mata:0, ng:0, tn:0, nt:0, ft:0, modo:0, atm:0, l:[], dm:0, sai:null}, ofK = k => OFU[k] || k;
/* 表が、いまどのシートを出しているか。枠に付けた名前で見る (何番目かは、席がシートを足すと変わる)。表でなければ null */
const hyouNa = e => (e.closest('.kami') || e.querySelector('.kami'))?.dataset.s ?? null;
/* 直している間と、保存を待っている間は、中身を入れ替えない。画面に出ている実物と FM は、いつも同じ版にしておく */
const ofChuu = k => NAO?.k === k || !!ofv(k).iku || ofv(k).q.length > 0, naoMachi = () => !!NAO || Object.values(OV).some(o => o.iku || o.q.length);
const naoNaka = e => { if (!NAO || !e?.contains(NAO.e)) return false; NAO.mata = 1; return true; };      // この中で入力欄を開いている。描き直しは、閉じたあとにする
const ofNa = m => /\.(xls[xm]?|csv|tsv)$/i.test(m.n) ? 'Excel' : /\.ppt[xm]?$/i.test(m.n) ? 'PowerPoint' : 'Word';
const naoseru = m => /\.(docx|pptx|xlsx)$/i.test(m.n) && !m.nai && !m.aya;
const ofMise = m => { const v = ofv(m.k).v; return m.s === 'kami' ? 'kami' : v === 'ji' || !m.pg ? 'ji' : v === 'kami' || m.s !== 'hyou' ? 'kami' : 'ji'; };
const ofHoshii = m => { const v = ofv(m.k).v; return v === 'kami' || (!v && m.s !== 'hyou'); };      // 紙面で見たいか。表と、「文字」を選んだ物は、紙面を待たない
/* 変わった所だけを、前後を少し付けて出す */
function chigai(a, b){ let i = 0, j = 0; while (i < a.length && i < b.length && a[i] === b[i]) i++; while (j < a.length - i && j < b.length - i && a.at(-1 - j) === b.at(-1 - j)) j++; const p = Math.max(0, i - 8), k = Math.max(0, j - 8), s = x => `${p ? '…' : ''}${x.slice(p, x.length - k)}${k ? '…' : ''}`; return [s(a), s(b)]; }
const naoUl = (l, n = 3) => `<ul>${l.slice(-n).reverse().map(naoLi).join('')}</ul>`;
/* 直したのに、いまのファイルに無い所。見て閉じたら、同じ物は出さない */
const kieAru = m => { const l = m.kie || []; if (!l.length) return false; try { return +localStorage.getItem('kie:' + m.k) !== l.at(-1)[0]; } catch { return true; } };
const naoLi = ([, b, a, c]) => { const [x, y] = chigai(a, c); return `<li>${b ? `<small>${esc(b)}</small>` : ''}<del>${esc(x) || '空'}</del><ins>${esc(y) || '消した'}</ins></li>`; };
/* 上の並び: 見せ方・ここで直す・ソフトで開く。その下に、ここで直した所 */
function ofUe(m){
  const o = ofv(m.k), v = ofMise(m), h = m.s === 'hyou', csv = /\.(csv|tsv)$/i.test(m.n), l = m.nao || [];
  return `<div class="fvt oft">${m.s === 'kami' || csv ? '' : `<div class="sg" role="group" aria-label="見方">${(h ? [['ji', '表'], ['kami', '紙面']] : [['kami', '紙面'], ['ji', '文字']]).map(([i, n]) => `<button data-ofv="${m.k}:${i}" aria-pressed="${v === i}">${n}</button>`).join('')}</div>`}${naoseru(m) ? `<button class="bt" data-nao="${m.k}" aria-pressed="${o.n}">${o.n ? `${IC.ok}直すのを終える` : `${IC.naosu}ここで直す`}</button>` : ''}${IP || document.body.dataset.hoka || csv ? '' : `<button class="bt" data-sofuto="${m.k}">${ofNa(m)} で開く</button>`}<span class="nst" role="status">${o.w}</span></div>${m.ko ? '<p class="nai">会社の共有の場所にある物なので、手元のコピーを出している。直すのもこのコピーで、共有の方は変わらない</p>' : ''}${m.moto ? `<p class="nai">共有の場所にある元のファイルは、このコピーを作ったあとに書き換わっている${Object.values(OFU).includes(m.k) ? `<button class="lk" data-ofmoto="${m.k}">いまの元のファイルを見る</button>` : ''}</p>` : ''}${m.mae ? `<p class="nai">前の版を直した手元のコピーがある (${dt(mi(m.mae[1]))})<button class="lk" data-ofmae="${m.k}">直したコピーを見る</button></p>` : ''}${kieAru(m) ? `<div class="naol kieta"><p><b>ここで直した ${m.kie.length} か所が、いまのファイルには無い</b><button class="lk" data-naotsu="${m.k}" data-kie>直した所をセッションに送る</button><button class="lk" data-naokie="${m.k}">閉じる</button></p>${naoUl(m.kie, 1e9)}</div>` : ''}${l.length ? `<div class="naol"><p><b>ここで直した ${l.length} か所</b><button class="lk" data-naomo="${m.k}">1 つ戻す</button><button class="lk" data-naotsu="${m.k}">直した所をセッションに送る</button></p>${naoUl(l)}</div>` : ''}`;
}
/* 紙面の上に、段落の場所を重ねる。ふだんは赤字の宛先、直すときは押せる欄になる。ページをまたぐ段落の 2 つ目からの囲み (j) は、直した字を重ねて出さない */
const dnHtml = (m, [i, t, z], [n, a, b, c, d], j) => { const w = ofv(m.k).m[i], p = x => (x * 100).toFixed(2), h = (z / m.pg[n][0]).toFixed(5); return `<i class="dn${w === undefined ? '' : ' ato'}" data-d="${i}"${ofv(m.k).n ? ` role="button" tabindex="0" aria-label="${esc((w ?? t).slice(0, 40))}"` : ''} data-fz="${h}" style="left:${p(a)}%;top:${p(b)}%;${w === undefined || j ? `width:${p(c - a)}%;height:${p(d - b)}%` : `min-width:${p(c - a)}%;max-width:${p(1 - a)}%;min-height:${p(d - b)}%;font-size:calc(${h}*100cqw)`}">${w === undefined || j ? '' : esc(w)}</i>`; };
const ofDan = (m, n) => (m.dan || []).map(d => d[3].map((r, j) => r[0] === n ? dnHtml(m, d, r, j) : '').join('')).join('');
function ofHtml(m){
  const o = ofv(m.k), v = ofMise(m), i = Math.min(m.i || 0, (m.h || []).length - 1), c = o.n ? ' nao' : '';
  const machi = m.ts && ofHoshii(m) ? `<p class="nai">${ofNa(m)} が使用中なので、紙面はあとで出る。先に文字だけを出している</p>` : m.dame ? `<p class="nai">${ofNa(m)} で開けなかったので、文字だけを出している</p>` : o.v === 'kami' && !m.pg ? '<p class="nai">紙面を作っている</p>' : '';
  if (v === 'kami' && m.pg) return `${ofUe(m)}<div class="pgr of${c}">${m.pg.slice(0, m.zen ? 1e9 : NJ).map((_, n) => pageHtml(m, n)).join('')}</div>${m.pg.length > NJ && !m.zen ? `<i class="tsugi" data-pgm="${m.k}" aria-hidden="true"></i>` : ''}`;
  return `${ofUe(m)}${machi}${(m.h || []).length > 1 ? `<div class="sg sheet">${m.h.map(([n], j) => `<button data-sheet="${m.k}:${j}" aria-pressed="${j === i}">${esc(n)}</button>`).join('')}</div>` : ''}${m.h ? `<div class="kami ${m.s}${c}"${m.s === 'hyou' ? ` data-s="${esc(m.h[i]?.[0] || '')}"` : ''}>${osHtml(m.h[i]?.[1] || '<p>中身が無い</p>')}</div>` : ''}`;
}

/* ---------- 読み直し ---------- */
const ofE = k => $$(`.fv[data-fv="${k}"]`), brJi = t => esc(t).replace(/\n/g, '<br>');
/* 中身を枠に入れる。直している間は、キーボードでも欄に届くようにする */
function fvIreru(e, m){ e.innerHTML = fvHtml(m); chijimeru(e); if (!OFK.has(m.s)) return; naoKasane(m.k); if (ofv(m.k).n) { const l = e.querySelectorAll('.kami.nao [data-d]'), c = e.querySelector('.kami.nao td[data-c]'); l.forEach(x => { x.tabIndex = 0; }); if (c) c.tabIndex = 0; } }
/* 直したばかりの字を、読み直すまで実物の上に出しておく */
function naoKasane(k){
  const m = FM[k], l = Object.entries(ofv(k).m); if (l.length) ofE(k).forEach(e => { const s = hyouNa(e); l.forEach(([i, w]) => {
    if (s !== null) { const x = i.startsWith(s + '!') && e.querySelector(`td[data-c="${i.slice(s.length + 1)}"]`); if (x) { x.innerHTML = brJi(w); delete x.dataset.v; } return; }
    const d = m.dan?.find(x => x[0] === i), x = e.querySelector(`.kami [data-d="${CSS.escape(i)}"]`); if (x) x.innerHTML = brJi(w); if (d) e.querySelectorAll(`.dn[data-d="${i}"]`).forEach((y, j) => { y.outerHTML = dnHtml(m, d, d[3][j], j); });
  }); });
}
/* 直せなかった所は、読み直すのを待たずに、元の字に戻して見せる */
function naoMoto(k, i){
  const m = FM[k], d = m.dan?.find(z => z[0] === i), t = document.createElement('template');
  ofE(k).forEach(e => { const s = hyouNa(e), q = s === null ? `[data-d="${CSS.escape(i)}"]` : i.startsWith(s + '!') && `td[data-c="${i.slice(s.length + 1)}"]`, y = q && e.querySelector(`.kami ${q}`); if (y && NAO?.e !== y) { t.innerHTML = m.h?.find(([n]) => s === null || n === s)?.[1] || ''; const x = t.content.querySelector(q); if (x) { y.innerHTML = x.innerHTML; if (x.dataset.v !== undefined) y.dataset.v = x.dataset.v; } } if (d) e.querySelectorAll(`.dn[data-d="${i}"]`).forEach((z, j) => { z.outerHTML = dnHtml(m, d, d[3][j], j); }); });
}
/* 中身を入れ替える。出ている枠の全部を描き直し、見ている位置と、キーボードで選んでいる所は変えない。shin = 別のシートに替えた */
function ofKaku(k, shin){
  const m = FM[k]; ofE(k).forEach(e => { const s = e.closest('.mono,.nara,.zz,main'), t = s?.scrollTop, x = shin ? 0 : e.querySelector('.kami')?.scrollLeft, a = document.activeElement, f = e.contains(a) && ['d', 'c', 'sheet', 'ofv', 'nao', 'sofuto', 'naomo', 'naotsu'].find(i => a.dataset[i] !== undefined), q = f && `[data-${f}="${CSS.escape(a.dataset[f])}"]`; e.style.minHeight = e.offsetHeight + 'px'; fvIreru(e, m); if (s) s.scrollTop = t; const y = e.querySelector('.kami'); if (y && x) y.scrollLeft = x; e.style.minHeight = ''; if (f === 'd' || f === 'c') naoErabu(e.querySelector(q)); else if (q) e.querySelector(q)?.focus({preventScroll:true}); });
  setPins();
}
/* 新しい紙面の絵を先に読んでから入れ替えるので、白くならない */
async function ofYomu(k){
  const o = ofv(k), sumi = {...o.m}; if (o.yo || ofChuu(k)) { o.mata = 1; return; } o.yo = 1; o.mata = 0;      // sumi = いま頼む中身に、もう入っている直し
  let m; try { m = await totte(`api/mono/${k}${ofHoshii(FM[k]) ? `?matsu=1${o.v === 'kami' ? '&kami=1' : ''}` : ''}`); } catch { /* 届かなければ、次の見回りで読み直す */ }
  if (m?.pg && !ofChuu(k) && ofMise(m) === 'kami') await Promise.race([Promise.all(ofE(k).flatMap(e => [...e.querySelectorAll('.pg img')].filter(g => { const r = g.getBoundingClientRect(); return r.bottom > -300 && r.top < innerHeight + 300; })).map(g => { const n = +g.dataset.n; if (!m.pg[n]) return 0; const x = new Image(); x.src = pgSrc(m, n); return x.decode().catch(() => {}); })), new Promise(r => setTimeout(r, 4000))]);
  o.yo = 0; const a = FM[k]; if (ofChuu(k)) { o.mata = 1; return; } if (!m) return;      // 待っている間に、直し始めた
  if (m.u) { Object.assign(ofv(m.u), {v:o.v, n:o.n}); OFU[k] = m.u; ofKae(k, m.u); return; }      // ほかの画面で、手元のコピーを作って直してある
  if (m.aya && a && !a.aya) { o.ng = m.t; return; }                      // 席が書いている途中を読んだ。前の中身を残し、書き終わったら読み直す
  if (m.ts && a?.pg && ofHoshii(m) && ++o.tn < 4) { setTimeout(ofYomu, 1500, k); return; } o.tn = 0;      // 紙面がまだ組めていない。1 分ほどは、前の紙面のまま待つ
  const hoka = !(o.ft && Math.abs(m.t - o.ft) <= .002); shiitoAwase(a, m); m.zen = a?.zen; m.at0 = a?.at0; FM[k] = m; o.atm = 0; for (const i in o.m) if (o.m[i] === sumi[i]) delete o.m[i];
  if (!o.mata) { o.nt = m.nao?.at(-1)?.[0] || 0; if (o.ft && Math.abs(m.t - o.ft) > .002) { o.ft = 0; o.w = 'ほかで書き換わったので、読み直した'; } }
  const kie = (m.kie || []).filter(x => !a?.kie?.some(y => y[0] === x[0] && y[4] === x[4])).length;      // 前に読んだときには無かった分
  if (a && kie) { S.note = {w:`「${esc(m.n)}」がほかで書き換わり、ここで直した ${kie} か所が消えている`, dame:1}; drawNote(); }
  hoka ? gyouMiru(k) : ofKaku(k); if (o.mata) ofYomu(k); else ofMatsu(m);
}
/* 表を入れ替える。上に行が足されると、同じ番地でも別の行になる。選んでいたセルの行の、ほかのセルの中身が替わっていたら、選んだままにしないで知らせる */
function gyouMiru(k){
  const gyou = x => [...x.parentElement.cells].filter(c => c !== x && c.dataset.f === undefined).map(jiIn).join('\t'), a = document.activeElement, c = !NAO && ofE(k).some(e => e.contains(a)) ? a.dataset.c : '', mae = c && gyou(a);
  ofKaku(k); const b = document.activeElement; if (!c || b?.dataset?.c !== c || gyou(b) === mae) return;
  b.blur(); S.note = {w:`「${esc(FM[k].n)}」がほかで書き換わり、選んでいたセル ${c} の行の中身が替わった。直すセルを選び直してほしい`, nokosu:1}; drawNote();
}
/* 見ていたシートを、名前で引き継ぐ。席が前にシートを足すと、同じ何番目でも別のシートになる */
function shiitoAwase(a, m){
  const n = a?.h?.[Math.min(a.i || 0, a.h.length - 1)]?.[0]; if (n === undefined || !m.h?.length) return; const j = m.h.findIndex(x => x[0] === n); m.i = j < 0 ? Math.min(a.i || 0, m.h.length - 1) : j;
  if (j < 0) { S.note = {w:`見ていたシート「${esc(n)}」が、いまのファイルには無い。「${esc(m.h[m.i][0])}」を出している`, nokosu:1}; drawNote(); }
}
/* 手元のコピーを直している間に、共有の場所の元が書き換わったか。直した物を出したまま、知らせだけを足す */
async function motoMiru(k){
  let r; try { r = await totte(`api/mono/${k}?moto=1`); } catch { return; } const m = FM[k]; if (!m || !r.moto || m.moto) return;
  m.moto = 1; if (ofChuu(k)) ofv(k).mata = 1; else ofKaku(k); S.note = {w:`「${esc(m.n)}」の、共有の場所にある元のファイルが書き換わった。画面には、ここで直した手元のコピーを出したままにしている`, nokosu:1}; drawNote();
}
/* 枠の中身を、番号 j のファイルに替える */
const ofKae = (k, j) => ofE(k).forEach(e => { e.dataset.fv = j; delete e.dataset.yomi; fvYomu(e); });
/* 紙面があとで出る物は、出ている間、できたかを聞き直す */
const ofMatsu = m => { if (m.ts) setTimeout(() => { if (FM[m.k] === m && ofE(m.k).length && ofHoshii(m)) ofYomu(m.k); }, 4000); };
/* Office で保存し直したとき・席が作り直したとき。1 秒ごとの更新に時刻が付いて来る */
function ofKawatta(t){ for (const k in t || {}) { const m = FM[k], o = ofv(k); if (m && OFK.has(m.s) && !o.yo && [m.t, o.ng].every(x => Math.abs(x - t[k]) > .002)) ofYomu(k); } }
const ofMiru = () => [...new Set($$('.fv[data-fv]').map(e => e.dataset.fv))].filter(k => OFK.has(FM[k]?.s)).slice(0, 3).join();

/* ---------- 直す ---------- */
const naoMidashi = (m, e) => { const g = e.closest('.pg'), h = e.closest('.kami')?.querySelectorAll('h2'); if (e.dataset.c) return `${m.h.length > 1 ? hyouNa(e) + ' の ' : ''}${e.dataset.c}`; if (g) return `${+g.querySelector('img').dataset.n + 1} ${m.s === 'pptx' ? '枚目' : 'ページ'}`; return m.s === 'pptx' && h ? [...h].findLast(x => x.compareDocumentPosition(e) & 4)?.textContent || '' : ''; };
const naoBan = (m, e) => e.dataset.c ? `${hyouNa(e)}!${e.dataset.c}` : e.dataset.d, jiOf = (m, e) => ofv(m.k).m[naoBan(m, e)] ?? (e.dataset.c ? e.dataset.v ?? jiIn(e) : m.dan?.find(d => d[0] === e.dataset.d)?.[1] ?? jiIn(e));
const jiIn = e => { const c = e.cloneNode(true); c.querySelectorAll('.bd').forEach(x => x.remove()); c.querySelectorAll('br').forEach(x => x.replaceWith('\n')); return c.textContent; };
/* 表は、選んでいる 1 マスだけに Tab で止まる */
function naoErabu(e){ if (!e) return; if (e.dataset.c) { e.closest('table').querySelectorAll('td[tabindex="0"]').forEach(x => { x.tabIndex = -1; }); } e.tabIndex = 0; e.focus({preventScroll:true}); }
const KEISAN = 'ここは計算式のセル。元の数を直すと、計算し直す', naoIu = (k, w) => { ofv(k).w = w; ofE(k).forEach(e => { const s = e.querySelector('.nst'); if (s) s.innerHTML = w; }); };
function naoAkeru(k, e){
  if (NAO) { if (NAO.e === e) { NAO.f.firstChild.focus({preventScroll:true}); return; } naoTojiru(1); } UTENAI = null;
  const m = FM[k]; if (!e.isConnected) return; if (e.dataset.f !== undefined) { naoIu(k, KEISAN); return; }
  const i = naoBan(m, e), t = jiOf(m, e), c = !!e.dataset.c, g = e.closest('.pg');
  const f = document.createElement('div'); f.className = 'nao1' + (c ? ' c' : ''); f.innerHTML = `<textarea rows="1" aria-label="${c ? `セル ${e.dataset.c}` : 'この文'}を直す"></textarea>${c && !IP ? '' : `<p><button class="bt" data-naoi>${c ? 'この字に直す' : 'この文に直す'}</button><button class="bt" data-naoy>やめる</button><small>${IP ? '' : 'Ctrl+Enter でも直せる'}</small></p>`}`;
  const a = f.firstChild; a.value = t; NAO = {k, e, i, t, f, b:naoMidashi(m, e), at:ofv(k).atm || m.t};
  if (g) { const p = e.closest('.pgi'), w = p.clientWidth, l = [...p.querySelectorAll(`[data-d="${CSS.escape(e.dataset.d)}"]`)].map(x => [x.offsetLeft, x.offsetTop, x.offsetLeft + x.offsetWidth]), x0 = Math.min(...l.map(x => x[0])), y0 = Math.min(...l.map(x => x[1])), h = Math.max(IP ? 280 : 340, Math.max(...l.map(x => x[2])) - x0 + 18); f.style.cssText = `left:${Math.max(4, Math.min(x0 - 9, w - h - 4))}px;top:${y0 - 7}px;width:${Math.min(h, w - 8)}px`; a.style.fontSize = Math.max(IP ? 16 : 13, e.dataset.fz * w) + 'px'; p.append(f); }
  else if (c) { const s = e.closest('.kami').getBoundingClientRect(), r = e.getBoundingClientRect(), z = r.width / e.offsetWidth || 1, w = Math.min(Math.max(e.offsetWidth, IP ? 260 : 90), s.width / z - 8); f.style.minWidth = w + 'px'; f.style.maxWidth = s.width / z - 8 + 'px'; f.style.left = Math.max((s.left - r.left) / z + 4, Math.min(-1, (s.right - r.left) / z - w - 6)) + 'px'; e.append(f); e.classList.add('na'); } else { e.after(f); e.hidden = true; }
  naoTakasa(a); a.focus(); a.setSelectionRange(a.value.length, a.value.length); if (c) a.select();
  if (g) f.scrollIntoView({block:'nearest'});
}
const naoTakasa = a => { a.style.height = 'auto'; a.style.height = a.scrollHeight + 2 + 'px'; }, naoIreru = w => { const a = NAO?.f.firstChild; if (a) { a.value = w; naoTakasa(a); } };
const naoKaita = () => !!NAO && NAO.f.firstChild.value !== NAO.t, SEIGYO = /[\x00-\x08\x0e-\x1f\ufffe\uffff]/g;      // SEIGYO = 貼り付けた文に混ざる、目に見えない制御用の字
/* ho=直した字を保存する。0 なら元のまま。実物は描き直さないので、続けて次の所を押せる */
function naoTojiru(ho){
  const n = NAO; if (!n) return; NAO = null; const v = n.f.firstChild.value.replace(/\r\n?|[\v\f\u2028\u2029]/g, '\n').replace(SEIGYO, ''); n.f.remove(); n.e.classList.remove('na'); n.e.hidden = false; NOKO ||= setTimeout(shitaNokosu, 400);
  if (ho && v !== n.t) naoHozon(n, v); else if (ofv(n.k).mata) ofYomu(n.k); if (n.mata) setTimeout(() => { if (NAO) NAO.mata = 1; else draw(1); });
}
/* 保存は 1 つずつ。送っている間に直した分は、次にまとめて送る。直しごとに、欄を開いたときの版を付ける */
function naoHozon(n, v){ const o = ofv(n.k); o.m[n.i] = v; o.q.push([n.i, n.t, v, n.b, n.at]); naoKasane(n.k); naoIu(n.k, '保存している'); if (!o.iku && !o.modo) o.p = naoOkuru(n.k); }
async function naoOkuru(k){
  const o = ofv(k); let w = ''; o.iku = 1;
  while (o.q.length && !o.modo) {
    const l = o.l = o.q.splice(0), na = [...new Set(l.map(x => x[0]))]; let r; try { r = await okuruS('api/naosu', {k, t:l[0][4], l}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } if (r.ok && r.k !== k) { naoUtsusu(k, r); k = r.k; }
    const d = r.ok ? r.dame : l.map((_, i) => [i, r.wakaranai ? `保存できたかが分からない。${r.w}。入っていなければ、もう一度直してほしい` : r.w]); o.l = []; if (r.ok) { o.nt = r.nt; o.ft = r.t; } o.dm = d.some(([i]) => i === l.length - 1); o.sai = o.dm ? null : [r.nt, l.at(-1)[0], l.at(-1)[1]]; d.forEach(([i]) => { const [x, , y] = l[i]; if (o.m[x] === y) { delete o.m[x]; naoMoto(k, x); } }); if (d.length) naoDame(d.map(([i, y]) => [y, naoDoko(k, l[i][3]), l[i][2]]));
    if (d.length < l.length) w = `保存した ${new Date().toTimeString().slice(0, 5)}`; if (r.ok) naoFuki(k, na, r.fuki);
  }
  o.iku = 0; naoIu(k, w); NOKO ||= setTimeout(shitaNokosu, 400); ofYomu(k);
}
/* まだ保存していない字 [理由, 見出し, 字]。控えに入れておき、画面が急に落ちても、次に開いたときに出す (okuru.js) */
const naoMada = () => [...Object.entries(OV).flatMap(([k, o]) => [...o.l.map(x => [k, x, '保存している途中で、画面が閉じた。入っていなければ、もう一度直してほしい']), ...o.q.map(x => [k, x, '保存する前に、画面が閉じた'])]).map(([k, x, w]) => [w, naoDoko(k, x[3]), x[2]]), ...(naoKaita() ? [['保存する前に、画面が閉じた', naoDoko(NAO.k, NAO.b), NAO.f.firstChild.value]] : [])];
const naoDoko = (k, b) => `${FM[k].n}${b ? ` の ${b}` : ''}`;
/* 保存はできたが、知らせておくこと [ファイルの番号, セル, 文]。1 枚にまとめ、閉じるまで残す。同じセルを直し直したら消す */
const naoFuki = (k, na, l) => fukiDasu([...NOTES.flatMap(n => n.f || []).filter(x => x[0] !== k || (x[1] && !na.includes(x[1]))), ...l.map(([i, w]) => [k, i, `${naoDoko(k, i && FM[k].h?.length > 1 ? i.slice(0, i.lastIndexOf('!')) : '')} の${/^\w/.test(w) ? ' ' : ''}${w}`])]);
function fukiDasu(f){ const a = NOTES.find(n => n.f); if (a) noteKesu(n => n === a); if (f.length) S.note = {w:f.map(x => esc(x[2])).join('<br>'), nokosu:1, f}; if (a || f.length) drawNote(); }
/* 直せなかった所 [理由, 見出し, 打った字]。打った字は消えないように、知らせ 1 枚にまとめて残す */
function naoDame(l, mae){ const a = NOTES.find(n => n.l); if (a) { l = [...a.l.filter(x => x !== mae), ...l]; noteKesu(n => n === a); } S.note = {w:[...new Set(l.map(x => x[0]))].map(y => `${esc(y)}。${l.filter(x => x[0] === y).map(([, b, t]) => `<span class="uchi"><small>打った字${b ? ` (${esc(b)})` : ''}</small>${esc(t) || '空'}</span>`).join('')}`).join(''), dame:1, l, ji:l.map(x => x[2]).join('\n')}; drawNote(); }
/* 会社の Dropbox などの物は、手元のコピーを直す。画面も、そのコピーに切り替える */
function naoUtsusu(k, r){ OFU[k] = r.k; OV[r.k] = OV[k]; delete OV[k]; FM[r.k] = {...FM[k], k:r.k, p:r.p, ko:1, mae:0}; ofE(k).forEach(e => { e.dataset.fv = r.k; }); if (NAO?.k === k) NAO.k = r.k; if (UTENAI?.k === k) UTENAI.k = r.k; S.note = {w:`共有の場所にある物なので、手元にコピーを作って直した。<small>${esc(r.p)}</small>`}; drawNote(); }
async function naoModosu(k){
  const o = ofv(k), ato = w => { naoIu(k, w); if (o.q.length) o.p = naoOkuru(k); else ofYomu(k); }; if (NAO?.k === k && naoKaita()) { naoTojiru(0); naoIu(k, '書きかけの文を取り消した'); return; } if (o.modo) return;      // 返事を待っている間は、もう 1 回押しても足さない
  naoTojiru(1); const q = o.q.pop(); if (q) { o.m[q[0]] = q[1]; naoKasane(k); naoIu(k, '1 つ戻した'); return; }      // まだ送っていない直しは、送らずに取り消す
  const iku = o.iku; o.modo = 1; naoIu(k, '戻している'); await o.p; k = ofK(k); if (iku && o.dm) { o.modo = 0; ato(''); return; }      // 送っている途中だった直しが断られた。その前の直しは戻さない
  o.iku = 1; const nt = o.nt || FM[k].nao?.at(-1)?.[0]; let r; try { r = await okuruS('api/modosu', {k, nt}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } o.iku = o.modo = 0;
  if (r.ok) {
    const s = FM[k].nao?.at(-1), x = o.sai?.[0] === nt ? o.sai.slice(1) : s?.[0] === nt ? [s[4], s[2]] : null; o.nt = r.nt; o.ft = o.atm = r.t; o.sai = null; if (s?.[0] === nt) FM[k].nao.pop();
    for (const i in o.m) if (!o.q.some(x => x[0] === i)) delete o.m[i]; o.q.forEach(x => { x[4] = r.t; }); if (NAO?.k === k) NAO.at = r.t; naoFuki(k, [], r.fuki);      // 待っている間に直した分は、戻したあとの版に付け替える
    if (x && NAO?.k !== k) { o.m[x[0]] ??= x[1]; ofKaku(k); }      // 紙面を組み直すまでの間も、戻した字を見せておく
  } else { S.note = {w:esc(r.w), dame:1}; drawNote(); } ato(r.ok ? '1 つ戻した' : '');
}
/* 席が作り直すときに、ここで直した所が消えないように伝える。書く欄に入れるだけで、送るのは人 */
function naoTsutaeru(k, kie){ const m = FM[k], b = $('#bun'); kakiKae(() => { K.atarashi = false; }); b.value = `${b.value.trim() ? b.value.trimEnd() + '\n' : ''}「${m.n}」の次の所を、直接直した。${kie ? 'いまのファイルでは、この直しが消えている。入れ直してほしい' : '作り直すときも、この直しを残してほしい'}。\n${(kie ? m.kie : m.nao).map(([, w, x, y]) => { const [p, q] = chigai(x, y); return `・${w ? w + ' ' : ''}「${p}」→「${q}」`; }).join('\n')}\nファイル: ${m.p}`; nobiru(); drawKaku(); b.focus(); }
async function sofuto(k){ naoTojiru(1); await ofv(k).p; k = ofK(k); const n = ofNa(FM[k]); let r; try { r = await okuruS('api/hiraku', {k}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } S.note = !r.ok ? {w:esc(r.w), dame:1} : r.kyou ? {w:`共有の場所にある元のファイルを、${n} で開いた。保存すると、共有の方が書き換わる`, nokosu:1} : {w:`${n} で開いた。保存すると、この画面の中身も入れ替わる`}; drawNote(); }

/* ---------- 表で、続けて打つ ---------- */
const retsuBan = c => [...c.replace(/\d+/, '')].reduce((n, x) => n * 26 + x.charCodeAt(0) - 64, 0);
/* 隣の欄。上下は、番地の列で探す。つないだ欄のある行では、「左から何番目か」が同じでも、別の列になる */
function naoTonari(td, x, y){
  if (x) return td[x > 0 ? 'nextElementSibling' : 'previousElementSibling']; const n = retsuBan(td.dataset.c), yoko = y > 0 ? 'nextElementSibling' : 'previousElementSibling';
  for (let r = td.parentElement[yoko]; r; r = r[yoko]) { const z = [...r.cells].find(c => { const a = retsuBan(c.dataset.c); return a <= n && n < a + c.colSpan; }); if (z) return z; } return null;
}
const naoSuberu = e => { naoErabu(e); e.scrollIntoView({block:'nearest', inline:'nearest'}); };
/* Enter と Tab で、次の欄を開く。計算式の欄は選ぶだけで、もう一度押すと次へ進む。表の終わりでは、そこにとどまる */
function naoSusumu(k, td, x, y){
  const z = naoTonari(td, x, y); if (z && z.dataset.f === undefined) { naoAkeru(k, z); z.scrollIntoView({block:'nearest', inline:'nearest'}); return; }
  naoSuberu(z || td); UTENAI = {k, i:naoBan(FM[k], z || td), o:!z, r:1};
}
/* 欄か段落を選んでいて、入力欄は開いていないとき。字を打つと、その字で欄を開く。打てない欄では、入れずに知らせる */
function naoKey(e, x){
  const k = x.closest('.fv').dataset.fv, c = x.dataset.c, i = naoBan(FM[k], x), f = x.dataset.f !== undefined, ya = c && {ArrowLeft:[-1, 0], ArrowRight:[1, 0], ArrowUp:[0, -1], ArrowDown:[0, 1]}[e.key], tome = () => { e.preventDefault(); e.stopPropagation(); };
  if (UTENAI?.k !== k || UTENAI.i !== i) UTENAI = null; const t = UTENAI;
  if (ya) { tome(); UTENAI = null; const z = naoTonari(x, ...ya); if (z) naoSuberu(z); return; }
  if (e.key === 'Escape') { UTENAI = null; return; } const o = ofv(k);
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'z') { tome(); if (!e.repeat) o.nt || o.iku || o.q.length || FM[k].nao?.length ? naoModosu(k) : naoIu(k, '戻す直しは無い'); return; }
  if (e.ctrlKey || e.metaKey || e.altKey) { if (e.key === 'Enter') tome(); return; }      // Ctrl+Enter で保存したあと、続けて押した分。書く欄へは送らない
  if (c && ['Delete', 'Backspace'].includes(e.key)) { tome(); if (f || t?.o) naoIu(k, f ? KEISAN : '表の終わり'); else { naoAkeru(k, x); naoIreru(''); } return; }      // 空にした入力欄を開く。Enter で保存、Esc でやめる
  if (e.key === 'Tab') { if (t?.r && !t.o) { tome(); naoSusumu(k, x, e.shiftKey ? -1 : 1, 0); } return; }
  if (e.key === 'Enter' || e.key === ' ') { tome(); if (t?.u) t.u += '\n'; if (t?.o) naoIu(k, '表の終わり'); else if (!f) naoAkeru(k, x); else { naoIu(k, KEISAN); if (t?.r && e.key === 'Enter') naoSusumu(k, x, 0, 1); } return; }
  if (!c || (e.key.length !== 1 && e.key !== 'Process')) return;
  if (!f && !t?.o) { e.stopPropagation(); naoAkeru(k, x); return; }
  tome(); const u = UTENAI ??= {k, i, o:false, r:0}, mae = u.l; u.u = (u.u || '') + (e.key.length === 1 ? e.key : ''); naoDame([u.l = naoIrenai(k, x, u.u || '(日本語入力で打った字)')], mae);
}
const naoIrenai = (k, x, w) => [x.dataset.f !== undefined ? '計算式のセルなので、入れていない' : '表が終わっているので、入れていない', naoDoko(k, naoMidashi(FM[k], x)), w];
/* 選んだだけのセルへの貼り付け。入力欄を開いて入れる。保存するのは、Enter を押したとき */
document.addEventListener('paste', e => {
  const x = document.activeElement, w = !NAO && x?.matches('.nao td[data-c]') && e.clipboardData?.getData('text/plain').replace(/\r?\n$/, ''); if (!w) return; e.preventDefault(); const k = x.closest('.fv').dataset.fv;
  if (x.dataset.f !== undefined || (UTENAI?.k === k && UTENAI.o && UTENAI.i === naoBan(FM[k], x))) naoDame([naoIrenai(k, x, w)]); else { naoAkeru(k, x); naoIreru(w); }
});
/* 紙面の字は小さいので、押した所に段落が無ければ、近くの段落を開く */
const chikai = (b, e) => { const m = IP ? 26 : 9, l = [...b.querySelectorAll('.dn')].map(d => { const r = d.getBoundingClientRect(); return [d, Math.hypot(Math.max(r.left - e.clientX, 0, e.clientX - r.right), Math.max(r.top - e.clientY, 0, e.clientY - r.bottom))]; }).filter(x => x[1] < m).sort((x, y) => x[1] - y[1]); return l[0]?.[0]; };
/* 直している間は、赤字の番号でなく、入力欄を開く。入力欄の字をなぞって外で離すと、外を押したことになって届くので、押し始めが欄の中なら受けない */
let OSHIN = null; document.addEventListener('pointerdown', e => { OSHIN = e.target; }, true);
document.addEventListener('click', e => {
  const q = s => e.target.closest(s); let b;
  if (NAO && e.detail && OSHIN && NAO.f.contains(OSHIN) && !q('.nao1')) { e.stopPropagation(); e.preventDefault(); return; }
  if (b = q('[data-naoi]')) { naoTojiru(1); return; } if (b = q('[data-naoy]')) { naoTojiru(0); return; } if (q('.nao1')) { e.stopPropagation(); return; }
  if (b = q('[data-ofv]')) { const [i, v] = b.dataset.ofv.split(':'), k = ofK(i); naoTojiru(1); ofv(k).v = v; ofKaku(k); if (v === 'kami' && !FM[k].pg) ofYomu(k); }
  else if (b = q('[data-nao]')) { const k = ofK(b.dataset.nao), o = ofv(k); naoTojiru(1); o.n = !o.n; if (!o.iku) o.w = o.n ? '直す所を押す' : ''; ofKaku(k); }
  else if (b = q('[data-sofuto]')) sofuto(ofK(b.dataset.sofuto)); else if (b = q('[data-naomo]')) naoModosu(ofK(b.dataset.naomo)); else if (b = q('[data-naotsu]')) { naoTojiru(1); naoTsutaeru(ofK(b.dataset.naotsu), b.dataset.kie !== undefined); }
  else if (b = q('[data-naokie]')) { const k = b.dataset.naokie; try { localStorage.setItem('kie:' + k, FM[k].kie.at(-1)[0]); } catch { FM[k].kie = []; } naoTojiru(1); ofKaku(k); }
  else if (b = q('[data-ofmoto]')) { const j = b.dataset.ofmoto, k = Object.keys(OFU).find(i => OFU[i] === j); naoTojiru(1); delete OFU[k]; delete FM[k]; ofKae(j, k); }
  else if (b = q('[data-ofmae]')) { const k = b.dataset.ofmae, j = FM[k].mae[0]; naoTojiru(1); OFU[k] = j; ofKae(k, j); }
  else if (b = q('.nao')) { e.stopPropagation(); e.preventDefault(); const k = b.closest('.fv').dataset.fv, x = q('[data-d],td[data-c]') || chikai(b, e); if (x) naoAkeru(k, x); else { naoTojiru(1); if (q('.pg')) naoIu(k, `ここは、紙面では直せない。上の「${FM[k].s === 'hyou' ? '表' : '文字'}」に替えると直せる`); } }
  else if (NAO) naoTojiru(1);
}, true);
document.addEventListener('keydown', e => {
  const c = NAO && e.target.closest?.('.nao1'); if (!c) { if (e.target.matches?.('.nao [data-d],.nao td[data-c]')) naoKey(e, e.target); return; }
  if (e.isComposing || e.target.tagName !== 'TEXTAREA') { if (e.key === 'Escape') { e.stopPropagation(); naoTojiru(0); } return; } const ce = c.classList.contains('c'), td = NAO.e;
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); naoTojiru(0); naoErabu(td); }
  else if (e.key === 'Enter' && (e.ctrlKey || e.metaKey || (ce && !e.altKey && !e.shiftKey)) || (ce && e.key === 'Tab')) { e.preventDefault(); e.stopPropagation(); const n = NAO, g = td.closest('.fv'); naoTojiru(1); if (IP) return; if (ce) naoSusumu(g.dataset.fv, td, e.key === 'Tab' ? (e.shiftKey ? -1 : 1) : 0, e.key === 'Tab' ? 0 : 1); else naoErabu(g.querySelector(`[data-d="${n.i}"]`)); }
  else if (ce && e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); e.target.setRangeText('\n', e.target.selectionStart, e.target.selectionEnd, 'end'); naoTakasa(e.target); }
}, true);
document.addEventListener('input', e => { if (e.target.closest?.('.nao1')) { naoTakasa(e.target); NOKO ||= setTimeout(shitaNokosu, 400); } });
addEventListener('beforeunload', e => { if (Object.values(OV).some(o => o.iku || o.q.length) || naoKaita()) e.preventDefault(); });
