/* ---------- 大きく見る。1 席 1 枚で、どれのことか (実物)・頼んだこと・いま・どこまで来たか を、同じ順に並べる ---------- */
/* 中身の無い言葉 (「続き」や再起動の知らせ) は、頼んだこととして出さない */
const KARUI = /^(?:続き|続けて|つづけて|つづき|進めて|はい|うん|ok|おｋ|いいね|お願い(?:します)?|了解|それで|どうぞ)[。！!\s]*$|^(?:PC|ＰＣ)?を?再起動しました|^進捗を(?:確認して|教えて)/i;
/* 画面から入れた赤字は、番号と言葉だけにする */
const kotobaMi = w => String(w || '').replace(HARI, '').replace(/^赤字を入れた。番号ごとに[^\n]*\n/, '').replace(/([①-⑳]) [^\n]*\n\s*→ */g, '$1 ').replace(/\n+(?:ファイル「|[①-⑳] の画面を写した画像|元の会話「)[\s\S]*$/, '').replace(/^(?:「[^」\n]*」に|報告の文に)?赤字を入れた。\n?/, '').replace(/([①-⑳])（[^）\n]*(?:の所|目の空の欄)）/g, '$1 ').replace(/\n\nファイル: .*$/s, '').replace(/^\/([a-z][\w:-]*)\s/, (a, n) => { const s = DG.d?.s.find(x => x[0] === n); return `［${s ? s[2] : n}］`; }).trim();
/* その席に頼んだこと [言葉, 分]。ほかのセッションが頼んだ物は、分が無い */
const tanonda = z => { const l = SK[z.id]?.say || [], y = l.findLast(x => x[1] && x[1].trim().length > 7 && !KARUI.test(x[1].trim())) || l.findLast(x => x[1]); return y ? [kotobaMi(y[1]), y[0]] : z.tano ? [z.tano, 0] : ['', 0]; };
/* どれのことか。この番で触った見える物 (画像・成果物・書いている文) の、いちばん新しい物 → 木の成果物の、いまの版 → 前に出した物 → 読んでいる文 の順。[種類, 番号, 名前, 秒, 説明] */
const jitsu = z => {
  const e = z.e && ['e', z.e[0], z.e[2], z.e[1], '見ている'], b = z.b && ['k', z.b[0], z.b[1], z.b[0], z.b[3] ? '書いている' : '読んでいる'], f = (z.sa || []).filter(x => seika(x)).map(x => ['f', x[0], x[1], x[2], x[3] ? '直している' : '見ている'])[0], a = [e, f, z.b?.[3] && b].filter(x => x && x[3] >= (z.h || 0) - 5).sort((p, q) => q[3] - p[3])[0]; if (a) return a;      // 同じ時刻なら e (会話の記録から取り出すので、いつもある)
  const v = z.item && kusariOf(z.item).findLast(x => x[0] === 'v'); if (v && v[3][0] !== 'b' && v[3][0] !== 'ok' && (v[3][0] !== 'f' || SEIKA.test(v[3][2]))) return [v[3][0], v[3][1], v[3][2] || v[2], v[1] * 60 + BASE, 'いまの版'];
  const m = SK[z.id] && kaiwaFairu(SK[z.id]).filter(x => seika([x[1], x[2]])).at(-1); if (m) return ['f', m[1], m[2], m[0] * 60 + BASE, '前に出した物']; if (e || b) return e || b; return ['b', '', '', 0, ''];
};
const jitsuK = z => { const j = jitsu(z); return j[0] + j[1] + (j[0] === 'b' ? (z.sa || []).slice(0, 5).map(x => x[0] + x[2]).join() || tanonda(z)[0] : ''); };
const jitsuHtml = z => { const [k, i, n, t, w] = jitsu(z); const ca = `<span class="kb-ca"><b>${esc(w)}</b><span>${esc(n)}</span><time data-mae="${t}"></time></span>`;
  if (k === 'k') return `<span class="kb-bun"><span>${esc(z.b[2])}</span></span>${ca}`;
  if (k === 'b') return (z.sa || []).length ? `<span class="kb-fa"><small>使っているファイル</small>${saLi(z, 5)}</span>` : `<span class="kb-ji"><q>${esc(tanonda(z)[0].slice(0, 220) || z.t)}</q></span>`;
  return `<img src="${k === 'e' ? `e/${i}.jpg` : k === 'g' ? `g/${i}.jpg` : `T/${i}.jpg`}"${k === 'f' ? ` data-t="${i}" data-ta="T"` : ''} alt="">${k === 'f' ? `<span class="kb-fu"><b>${shu(n)}</b></span>` : ''}${ca}`; };
/* いま。AI が自分で言った、いまの作業。無ければ、手を動かしている所 */
const imaW = z => { const i = z.iu && z.iu[0] >= (z.h || 0) - 5 && z.st !== 'tome' ? z.iu[1].replace(/^途中報告[:：]\s*/, '') : ''; return i; };
const saLi = (z, n) => (z.sa || []).slice(0, n).map(([i, n, t, w]) => `<span><b class="${w ? 'w' : ''}">${w ? '直した' : '読んだ'}</b><span>${esc(n)}</span><time data-mae="${t}"></time></span>`).join('');
/* mycmux の外で開いているセッションに付ける、ターミナルの名前 */
const sotoHtml = z => z.soto && !z.ji ? `<span class="soto">${esc(z.soto)}${z.yomu ? '・見るだけ' : ''}</span>` : '';
/* 絵は、別の物に替わったときだけ入れ替える */
function egakuJz(r = document){ r.querySelectorAll('[data-jz]').forEach(e => { const z = sekiOf(e); if (!z) return; const k = jitsuK(z); if (e._k === k) return; const h = e._k; e._k = k; e.innerHTML = jitsuHtml(z); if (h && !YURU.matches && !TOME) e.animate([{opacity:.6}, {opacity:1}], 320); }); }
/* ---------- 開いているセッション。稼働中は 1 セッション 1 列で、絵の下に、していたことが新しい順にたまる。要確認と止まっている物は、下にまとめて並べる ---------- */
const okiKaku = (() => {
  const BAD = new Set(); setInterval(() => BAD.clear(), 60000);      // 絵の無いファイル。あとからできることがあるので、1 分ごとに試し直す
  const kae = (e, h) => { if (!e || e._z === h) return false; e.innerHTML = h; e._z = h; return true; };
  const atarashii = (p, q) => (q.at || q.s) - (p.at || p.s), itsu = z => { const s = imaS() - z.s; return s < 60 ? 'いま' : maekara(mi(z.s)); };
  const youken = z => z.st === 'toi' ? z.toi?.q?.[0]?.q : zi(z.q) || (honRep(SK[z.id]) ? midashi(honRep(SK[z.id])) : '') || z.w || '';
  const shita = z => (z.te || []).filter(x => x[1] !== 'kan').slice().reverse();
  /* 絵は、いちばん新しい、見える物。無ければ書いている文、それも無ければしていたこと */
  const eH = z => { const j = jitsu(z), l = [], bun = () => `<span class="zq-kami">${esc(z.b[2].split('\n').filter(x => !x.includes('\ufffd')).join('\n').trim())}</span>`;
    if (j[0] === 'k' && z.b[3]) return bun(); if ('efg'.includes(j[0])) l.push([`${j[0] === 'f' ? 'T' : j[0]}/${j[1]}.jpg`, j[2]]);
    (z.sa || []).filter(x => seika(x)).forEach(x => l.push([`T/${x[0]}.jpg`, x[1]])); if (z.e) l.push([`e/${z.e[0]}.jpg`, z.e[2]]);
    const p = l.find(x => !BAD.has(x[0])); return p ? `<img src="${esc(p[0])}" alt="${esc(p[1])}">` : z.b ? bun() : `<span class="zq-te"><b>していること</b>${shita(z).slice(0, 6).map(x => `<i>${esc(x[2])}</i>`).join('')}</span>`; };
  const kiroku = z => { const i = imaW(z); return (z.te || []).filter((x, n, l) => x[1] !== 'kan' && x[2] !== i && !(n === l.length - 1 && x[2] === z.w)).reverse().map(([t, k, w]) => `<li class="${k === 'iu' ? 'iu' : ''}"><time>${hm(mi(t))}</time><span>${esc(w)}</span></li>`).join(''); };
  const imaH = z => hikiW(z.id) ? `<span class="mada">${esc(hikiW(z.id))}</span>` : esc(imaW(z));      /* まだ GoalDesk に移せない理由があれば、いましていることの代わりに出す */
  const gyou = z => `<li data-seat="${z.id}" data-kd="${z.id}"><a class="zq-a" href="#seki/${z.id}"><span class="zq-na">${ai(z.ai)}<b>${esc(z.t)}</b>${sotoHtml(z)}<time>${itsu(z)}</time></span><span class="zq-yo${hikiW(z.id) ? ' mada' : ''}">${esc(hikiW(z.id) || youken(z))}</span></a></li>`;
  const kumi = (w, l, c) => l.length ? `<section class="${c}"><h2>${w}<b>${l.length}</b></h2><ul>${l.map(gyou).join('')}</ul></section>` : '';
  /* 縦に長く並べる見せ方。1 セッション 1 段で、頼んだこと・いま・エージェント・していたこと・使っているファイルを省かずに出す。画面には収めず、スクロールして読む */
  const goru = z => { const g = GN[z.g] && !GN[z.g].log ? short(z.g) : ''; return [g, z.mo, z.ef && `effort ${z.ef}`].filter(Boolean).map(w => `<span>${esc(w)}</span>`).join(''); };
  const ura = z => { const l = z.ag || [], c = z.hc || [], N = 6, li = (ic, n, w, h) => `<li>${ic}<b>${esc(n)}</b><time data-hj="${h}">${agTime(h)}</time>${w ? `<span>${esc(w)}</span>` : ''}</li>`, hoka = x => x.length > N ? `<li class="okt-hoka">ほか ${x.length - N}</li>` : '';
    return (l.length ? `<h3>エージェント<b>${l.length}</b></h3><ul>${l.slice(0, N).map(x => li(ai(x.a, 16, x.u), x.n, x.w, x.h)).join('')}${hoka(l)}</ul>` : '') + (c.length ? `<h3>動いているコマンド<b>${c.length}</b></h3><ul>${c.slice(0, N).map(x => li(IC.ura, x.n, '', x.h)).join('')}${hoka(c)}</ul>` : ''); };
  const tateKaku = (e, z, ugo) => { if (!e.firstChild) { e.className = 'okt'; e.innerHTML = `<div class="okt-m"><a class="zq-a" href="#seki/${z.id}"><span class="zq-na">${ai(z.ai, 20)}<b></b></span></a><p class="okt-me"><span class="okt-go"></span><span class="zq-so"></span><time data-kei></time></p><p class="okt-ta"></p><p class="zq-im"></p><p class="zq-iu" data-say></p><div class="okt-ur"></div></div><div class="okt-r"><ol></ol></div><div class="okt-fa"></div><span class="zq-e"></span>`; }
    const q = x => e.querySelector(x), [w, m] = tanonda(z); e.classList.toggle('tome', z.st === 'tome'); kae(q('.zq-na b'), esc(z.t)); kae(q('.okt-go'), goru(z)); kae(q('.zq-so'), sotoHtml(z)); kae(q('.okt-ta'), w ? `<small>頼んだこと${m ? `<time>${hm(m)}</time>` : ''}</small>${esc(w)}` : ''); kae(q('.zq-im'), imaH(z)); kae(q('.okt-ur'), ura(z));
    const f = saLi(z, 8), g = q('.zq-e'), hajime = g._z === undefined, w0 = eH(z), nai = w0.includes('zq-te'); e.classList.toggle('enashi', nai); kae(q('.okt-fa'), f ? `<h3>使っているファイル</h3>${f}` : ''); if (kae(g, nai ? '' : w0) && !hajime && ugo) g.animate([{opacity:.6}, {opacity:1}], 320); return q('ol'); };
  document.addEventListener('error', e => { const i = e.target; if (i.tagName === 'IMG' && i.closest?.('#zz')) { BAD.add(i.getAttribute('src')); kaku(); } }, true);
  function kaku(){
    const o = $('#zz'); if (!okiku || !o || !o.clientHeight) return; if (!o.firstChild) o.innerHTML = '<ul class="zq-re"></ul><div class="zq-sh"></div>'; const [u, s] = o.children, tate = okiTate(); if (o.classList.contains('oktl') !== tate) { o.classList.toggle('oktl', tate); u.replaceChildren(); o.scrollTop = 0; }
    const zen = [...SK_.values()].filter(z => !SE.includes(z)).sort(atarashii), ban = zen.filter(z => JUN.includes('s-' + z.id)), n = SE.length;
    const a = document.activeElement?.closest?.('.zq-sh [data-kd]')?.dataset.kd; if (kae(s, kumi('要確認', ban, 'ban') + kumi('止まっている', zen.filter(z => !ban.includes(z)), '') || (n ? '' : '<p class="nashi">開いているセッションは無い</p>')) && a) s.querySelector(`[data-kd="${a}"] a`)?.focus({preventScroll:true});
    const dan = Math.ceil(n / Math.max(1, Math.floor(u.clientWidth / 180))) || 1; o.style.setProperty('--n', Math.ceil(n / dan) || 1); o.style.setProperty('--d', dan); u.classList.toggle('dan2', dan > 1 && !tate); u.hidden = !n;
    const mae = new Map([...u.children].map(e => [e.dataset.seat, e]));
    SE.forEach((z, i) => { let e = mae.get(z.id); mae.delete(z.id); if (!e) { e = document.createElement('li'); e.className = 'zq-c'; e.dataset.seat = e.dataset.kd = z.id; if (!tate) e.innerHTML = `<a class="zq-a" href="#seki/${z.id}"><span class="zq-na">${ai(z.ai)}<b></b></span><time data-kei></time><span class="zq-so"></span><span class="zq-e"></span><span class="zq-im"></span><span class="zq-iu" data-say></span><ol></ol></a>`; }
      if (u.children[i] !== e) u.insertBefore(e, u.children[i] || null); const q = x => e.querySelector(x), ugo = !YURU.matches && !TOME;
      if (tate) tateKaku(e, z, ugo); else { e.classList.toggle('tome', z.st === 'tome'); kae(q('.zq-na b'), esc(z.t)); kae(q('.zq-so'), sotoHtml(z)); kae(q('.zq-im'), imaH(z)); const g = q('.zq-e'), hajime = g._z === undefined; if (kae(g, eH(z)) && !hajime && ugo) g.animate([{opacity:.6}, {opacity:1}], 320); }
      const ol = q('ol'), t0 = ol._t, t = z.te?.at(-1)?.[0]; if (kae(ol, kiroku(z)) && t0 && t !== t0 && ugo) ol.animate([{transform:'translateY(-6px)', opacity:.6}, {transform:'none', opacity:1}], 280); ol._t = t; });
    mae.forEach(e => e.remove());
  }
  addEventListener('resize', () => setTimeout(kaku)); return kaku;
})();
/* ---------- mycmux やふつうのターミナルで開いているセッションを、GoalDesk に移す。PC だけ ---------- */
/* HIKI = 移している途中の様子 {n:まだの数, z:始めたときの数, k:移す前に本人が閉じた数, l:[[会話, まだ移せない理由], …]}。HIKN = mycmux の、起動していないタブの数。読んでいない報告がある物 (ne) だけが、この一覧に出ている */
let HIKI = null, HIKN = 0; const hikiNa = () => { const n = IP ? 0 : [...SK_.values()].filter(z => !z.soto && !z.yomenai && !z.ne).length, m = IP ? 0 : HIKN; return n && m ? `mycmux の ${n} 件と、起動していないタブ ${m} 件` : n ? `mycmux の ${n} 件` : m ? `mycmux の、起動していないタブ ${m} 件` : ''; };
const hikiHokaL = () => IP ? [] : [...SK_.values()].filter(z => z.soto && !z.ji && !z.ne && !z.yomu && z.soto !== '場所が分からない'), hikiHoka = () => { const n = hikiHokaL().length; return n ? `ほかのターミナルの ${n} 件` : ''; };
const hikiHtml = () => {
  if (!HIKI?.n) return [['hikkoshi', hikiNa()], ['hikihoka', hikiHoka()]].map(([k, w]) => w && `<button class="bt k" data-act="${k}">${w}を GoalDesk に移す</button>`).join('');
  const a = HIKI.l.filter(x => x[1] === '作業中').length, b = HIKI.l.filter(x => hikiW(x[0])).length;
  return `<span>GoalDesk に移している ${HIKI.z - HIKI.n} / ${HIKI.z} 件${a ? `。作業中の ${a} 件は、終わると移る` : ''}${b ? `。${b} 件は、まだ移せない` : ''}</span><button class="bt k" data-act="hikiyame">移すのをやめる</button>`; };
/* まだ移せない理由。作業中の物は、待てば移るので出さない。一覧の、そのセッションの所に出す */
const hikiW = i => { const w = HIKI?.l.find(x => x[0] === i)?.[1]; return w && w !== '作業中' ? `まだ移せない。${w}` : ''; };
const hikiIre = (h, n) => { HIKN = n || 0; if (HIKI?.n && h && !h.n) { S.note = {w:h.z > h.k ? `${h.z - h.k} 件を GoalDesk に移した${h.k ? `。${h.k} 件は、移す前に閉じられていた` : ''}` : '移す前に、全部閉じられていた'}; drawNote(); } HIKI = h || null; if (okiku) { irekae($('#oki .hkk'), hikiHtml()); okiKaku(); } };
const hikiOkuru = async k => { let r; try { r = await okuruS('api/hikkoshi', {k}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } if (!r.ok || k === 'yameru') { S.note = r.ok ? {w:esc(r.w)} : {w:`セッションを移せなかった。${esc(r.w)}`, dame:1}; drawNote(); } };
const hikiHaji = (na, k, ato = '') => ato5(`${na}を、手の空いた物から順に GoalDesk に移す${ato}`, () => hikiOkuru(k), () => {}, {w:'セッションを移し始める前に、画面が閉じた。まだ移していない', k:'hikkoshi'});
const hikkoshi = () => hikiHaji(hikiNa(), 'hajimeru'), hikihoka = () => hikiHaji(hikiHoka(), 'hoka', hikiHokaL().some(z => z.utsu) ? '。入力欄や質問に書きかけた字は消える' : ''), hikiyame = () => hikiOkuru('yameru');
/* 並べ方は 2 つ。画面に収める (幅をセッションの数で割る) か、縦に長く並べる。選んだほうを端末ごとに残す */
const okiTate = () => ranYomu('oki-narabi') === 'tate';
function okiHtml(){ return `<header><b>開いているセッション <span>${SK_.size}</span></b><span class="sg k" role="group" aria-label="並べ方">${[['', '画面に収める'], ['tate', '縦に長く並べる']].map(([k, w]) => `<button type="button" data-act="okinarabi" data-n="${k}" aria-pressed="${okiTate() === !!k}">${w}</button>`).join('')}</span><span class="hkk">${hikiHtml()}</span><span class="sp"></span><button class="bt k" data-act="oki">${IC.back}元の画面に戻る</button></header><div id="zz"></div>`; }
const drawOki = () => { const d0 = $('#oki'); if (!okiku) { if (d0.contains($('#shita'))) kakiKae(() => shitaHe()); if (d0.open) d0.close(); return; } if (!d0.querySelector('.okin')) d0.innerHTML = '<div class="okin"></div>'; const d = d0.firstElementChild, z = $('#zz'), h = okiHtml(); if (!z) irekae(d, h); else d.querySelector('header b span').textContent = SK_.size; if (!d0.open) { d0.showModal(); kakiKae(() => shitaHe(d0)); } okiKaku(); nagare(); };
