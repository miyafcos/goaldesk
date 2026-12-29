/* ---------- セッションが動かした子 (サブエージェント・Workflow・別のタブの作業者・別の CLI) ----------
   いま動いている子は api/ima の z.ag、終わった子と Workflow の中身は api/ko から来る (サーバーは ko_yomu.py)。
   出す所は 5 つ: 左の一覧の下 (xkNe)・会話の中 (xkDeki)・書く欄の上の帯 (xkObi)・右の欄 (xkRan)・子の会話 (xkKoKaku)。
   押す物は、data-xk="会話:子" が子、data-xw="会話:番号" が Workflow、data-xa が開け閉め */
const XK = new Map(), XKK = new Map(), XKA = new Map();                 // 会話 → 子の一覧 ／ 会話:子 → 子の会話 ／ 開け閉めした所 → 開いているか
let XKM = null, XKMODO = null, XKDT = 0;                                // 右の欄で開いている子 [会話, 子] ／ 子の画面から戻るときの、元の会話で見ていた所 ／ 帯の高さ
const XKARA = {ko:[], wf:[]}, XNAMI = sv('<circle cx="3.250" cy="8" r="1.750"/><circle cx="12.750" cy="3.500" r="1.750"/><circle cx="12.750" cy="12.500" r="1.750"/><path d="M5 8h2.500M7.500 8c2 0 1.500-4.500 3.500-4.500M7.500 8c2 0 1.500 4.500 3.500 4.500"/>', 16, 'x-nami'), XYAJI = sv('<path d="M3.500 6l4.500 4.500L12.500 6"/>', 16, 'x-yaji');
const XSHU = {s:'サブエージェント', t:'別のタブ', c:'別の CLI', w:'Workflow'};
const xkKei = s => s < 3600 ? arai(Math.max(1, s)) : naga(s / 60), xkT = h => `<time data-xh="${h}"></time>`;
const xkKeiS = s => s < 3600 ? xkKei(s) : Math.floor(s / 3600) + '時間', xkTS = h => `<time data-xhs="${h}"></time>`;      // 左の一覧で、エージェントの数と並べる時間。名前や「していること」に幅を残すため、1 時間からは分を省く
/* 経過時間の字。HTML に入れると毎秒ちがう文字列になり、変わっていない行まで作り直されるので、描いたすぐあとに書き込む */
const xkToki = () => { [['[data-xh]', e => xkKei(imaS() - e.dataset.xh)], ['[data-xhs]', e => xkKeiS(imaS() - e.dataset.xhs)], [':is(#shai,#xsheet) [data-ugk]', e => `動きなし ${arai(imaS() - e.dataset.ugk)}`], [':is(#shai,#xsheet) [data-hj]', e => agTime(+e.dataset.hj)]].forEach(([q, f]) => $$(q).forEach(e => { const w = f(e); if (e.textContent !== w) e.textContent = w; })); };
const xkItsu = t => { const m = mi(t); return HI0(m) === HI0(NOW()) ? hm(m) : dt(m); };                          // 今日でなければ、日付も付ける
const xkAke = (k, d) => XKA.get(k) ?? d, xkO = s => XK.get(s) || XKARA, xkAg = s => SK_.get(s)?.ag || [];
/* 中央に出している子の番号と、いま見ている会話 */
const xkNaka = () => { const r = R(); return ['seki', 'kaiwa'].includes(r.v) && r.b === 'k' ? r.c || '' : ''; };
const xkIma = () => { const k = cur(); return k && $('#men .mono') ? kaiwaNo(k) || '' : ''; };
const xkSaki = (s, i = '') => `${SK_.has(s) ? 'seki' : 'kaiwa'}/${s}${i ? '/k/' + i : ''}`;
/* この会話を別のタブに立てたセッション */
const xkOya = i => { for (const z of SK_.values()) if (z.ag?.some(x => x.se === i)) return z; return null; };
/* AI のアイコン。同じ物は毎回同じ文字列にする (違うと、変わっていない行まで作り直される) */
const xkAi = (x, w, basho = '') => ai(x.a, w, x.u).replace(/agx\d+/g, `agx-${basho}${x.i}`);
const xkMk = (x, basho) => `<span class="x-mk${x.u ? '' : ' x-owa'}">${xkAi(x, 20, basho)}${x.u || x.tm ? '' : `<i>${IC.ok}</i>`}</span>`;                              // 途中で止まった子には、終わった印を付けない

/* 子 1 つ。動いている間は z.ag、終わった物と Workflow の中の物は api/ko から組む。h 始まり・z 終わり (0 = 動いている)・w していることか、返した 1 行 */
function xkHito(s, i){
  const g = xkAg(s).find(x => x.i === i), o = xkO(s), k = o.ko.find(x => x.i === i);
  if (!g?.wf && (g || k)) { const b = k?.rn.at(-1); return {i, a:g?.a || k.a, n:k?.n || g.n, mo:k?.mo || g?.mo || '', ef:k?.ef || '', kd:k?.kd || (g.se ? 't' : /^\d+-\d+$/.test(i) ? 'c' : 's'), se:g?.se || k?.se || '', u:g ? 1 : 0, tm:g ? 0 : b[3] || 0, h:g ? g.h : b[0], z:g ? 0 : b[1] || b[0], w:g ? g.w : b[2], g, rn:k?.rn || []}; }
  for (const w of o.wf) { const m = w.l.find(x => x.i === i); if (m) return {i, a:w.ai || 'Claude', n:m.ta ? `${m.ta}・${m.d}` : m.la || w.n, mo:m.mo || w.mo, ef:'', kd:'w', u:m.u, tm:xkTomari(m) ? 1 : 0, h:m.a, z:m.z, w:m.u ? g?.w || '作業中' : m.k, g, wf:w, rn:[[m.a, m.z, m.k]]}; }
  return g ? {i, a:g.a, n:g.n, mo:g.mo, ef:'', kd:'w', u:1, h:g.h, z:0, w:g.w, g, rn:[]} : null;
}

/* ---------- Workflow。対象 × 段の表か、段ごとの一覧 ---------- */
const xkTa = w => { const m = new Map(); w.l.forEach(x => (m.get(x.ta) || m.set(x.ta, []).get(x.ta)).push(x)); return [...m]; };
const xkKekka = x => x.u ? '' : xkTomari(x) ? '<span class="x-tm">止まった</span>' : x.g < 0 ? `<span class="x-nao">${x.m ? `指摘 ${x.m}` : '不合格'}</span>` : IC.ok + `<span>${x.g > 0 ? '合格' : xkKei(x.z - x.a)}</span>`;
const xkTomari = x => x.k === '途中で止まった';
const xkWn = w => { const u = w.l.filter(x => x.u).length, t = w.l.filter(xkTomari).length, o = w.l.length - u - t, f = [o && `${o} 体が終わった`, t && `${t} 体が止まった`].filter(Boolean).join('・'); return w.u ? `${u} 体が作業中${f ? '・' + f : ''}` : `${w.c ? `${xkTa(w).length} 対象・` : ''}${f}・${xkKei(w.z - w.a)}`; };
function xkHyou(s, w, chibi){
  const cel = (l, d) => { const x = l.find(y => y.d === d), na = x && `${x.ta}・${d}: ${x.u ? '作業中' : x.k}`;
    if (!x) return `<td class="x-nashi"><span class="vh">${w.u ? 'まだ始まっていない' : '要らなかった'}</span></td>`;
    return `<td><button type="button" class="x-ks${x.u ? ' x-ugo' : ''}" data-xk="${s}:${x.i}" data-f="xw-${chibi ? 'm' : ''}${x.i}" title="${esc(na)}" aria-label="${esc(na)}">${x.u ? ai(w.ai || 'Claude', 15, 1) + (chibi ? '' : xkT(x.a)) : chibi ? x.g < 0 ? `<span class="x-nao">${x.m ? x.m + ' 件' : '不合格'}</span>` : xkTomari(x) ? '<span class="x-tm">停止</span>' : IC.ok : xkKekka(x)}</button></td>`; };
  return `<div class="x-wh${chibi ? ' x-chibi' : ''}"><table><thead><tr><th scope="col"><span class="vh">対象</span></th>${w.c.map(d => `<th scope="col">${esc(d)}</th>`).join('')}</tr></thead><tbody>${xkTa(w).map(([t, l]) => `<tr${l.some(x => x.u) ? '' : ' class="x-sumi"'}><th scope="row" title="${esc(t)}">${esc(t)}</th>${w.c.map(d => cel(l, d)).join('')}</tr>`).join('')}</tbody></table></div>`;
}
const xkDanL = (s, w, m) => `<div class="x-wl">${w.dan.map(d => { const l = w.l.filter(x => x.ph === d); return `<section>${w.dan.length > 1 || d ? `<h5>${esc(d)}<b>${l.length}</b></h5>` : ''}<ul>${l.map(x => `<li><button type="button" class="x-wr" data-xk="${s}:${x.i}" data-f="xw-${m}${x.i}">${x.u ? ai(w.ai || 'Claude', 15, 1) : xkTomari(x) ? '<i></i>' : IC.ok}<b>${esc(x.la || w.n)}</b>${x.u ? xkT(x.a) : ''}<span class="${x.g < 0 ? 'x-nao' : ''}">${x.u ? '' : esc(x.k)}</span></button></li>`).join('')}</ul></section>`; }).join('')}</div>`;
const xkWnaka = (s, w, chibi) => w.c ? xkHyou(s, w, chibi) : xkDanL(s, w, chibi ? 'm' : '');
/* 会話の中のカード。たたんでいる間は、進み具合を点の図で見せる */
const xkTen = w => { if (!w.c || xkTa(w).length > 14) return ''; return `<span class="x-wm" aria-hidden="true">${xkTa(w).map(([, l]) => `<i>${w.c.map(d => { const x = l.find(y => y.d === d); return `<u class="${!x ? w.u ? '' : 'x-nashi' : x.u ? 'x-ugo' : xkTomari(x) ? '' : 'x-owa'}"></u>`; }).join('')}</i>`).join('')}</span>`; };
const xkCard = (s, w) => { const a = xkAke('c' + w.i, false); return `<div class="x-wf"><button type="button" class="x-wf-a" data-xa="c${w.i}" aria-expanded="${a}"><span class="x-mk x-wk">${XNAMI}</span><span class="x-kg-t"><span class="x-kg-u"><b class="x-mn">${esc(w.n)}</b>${XYAJI}</span><span class="x-kg-w">${xkWn(w)}</span></span>${a ? '' : xkTen(w)}</button>${a ? xkWnaka(s, w) : ''}</div>`; };

/* ---------- 会話の中。1 往復 (分 a〜b) に、頼んだ・返ってきた・Workflow を時刻の順に入れる。最後の報告 (分 r) より前と後に分けて返す ---------- */
const xkKaeri = (s, k, j) => { const [h, z, w, tm] = k.rn[j]; return `<button type="button" class="x-kr" data-xk="${s}:${k.i}" data-f="xr-${k.i}-${j}">${xkMk({...k, u:0, tm}, 'r')}<span class="x-kg-t"><span class="x-kg-u"><b class="x-mn">${esc(k.n)}</b><small>${xkKei(z - h)}</small><time>${hm(mi(z))}</time></span><span class="x-kr-w">${esc(w)}</span></span>${IC.next}</button>`; };
/* 出来事の並び。[時刻 (分), 種類, 中身…]。一覧が届いたときに 1 回だけ作る */
function xkNarabi(o){
  if (o.nr) return o.nr; const l = [], t = o.ko.flatMap(k => k.rn.map(([h], j) => [mi(h), j, k])).sort((a, b) => a[0] - b[0]);
  for (const [h, j, k] of t) { const m = l.findLast(x => !x[2] === !j); if (m && h - m[0] < .75) m[3].push(k); else l.push([h, 't', j, [k]]); }      // 45 秒の間に続けて頼んだ物は、1 行にまとめる
  o.ko.forEach(k => k.rn.forEach(([, z], j) => { if (z) l.push([mi(z), 'r', j, k]); })); o.wf.forEach(w => l.push([mi(w.a), 'w', w]));
  return o.nr = l.sort((a, b) => a[0] - b[0]);
}
function xkDeki(s, a, b, r = -1e9){
  const o = xkO(s), l = xkNarabi(o).filter(x => x[0] >= a && x[0] < b); if (!l.length) return ['', ''];
  const iro = x => x[1] === 'w' ? xkCard(s, x[2]) : x[1] === 'r' ? xkKaeri(s, x[3], x[2]) : `<p class="x-tn">${x[3].map(k => `<button type="button" data-xk="${s}:${k.i}" data-f="xt-${k.i}-${x[2]}">${xkAi({...k, u:0}, 15, 't' + x[2])}${esc(k.n)}</button>`).join('')}<span>${x[2] ? 'に続きを頼んだ' : 'を頼んだ'}</span><time>${hm(x[0])}</time></p>`;
  return [l.filter(x => x[0] <= r), l.filter(x => x[0] > r)].map((m, n) => { if (!m.length) return ''; return `<div class="x-kw">${m.map(iro).join('')}</div>`; });
}

/* ---------- 右の欄。動いている子・動いている Workflow・終わった物の順。iPhone では、下から出る面にも同じ物を出す ---------- */
const xkGyo = (s, x) => `<li><button type="button" class="x-kg${x.u ? '' : ' x-owa'}" data-xk="${s}:${x.i}" data-f="xk-${x.i}">${xkMk(x, 'g')}<span class="x-kg-t"><span class="x-kg-u"><b class="x-mn">${esc(x.n)}</b>${x.u ? xkT(x.h) : `<time>${xkKei(x.rn.reduce((n, [h, z]) => n + Math.max(0, z - h), 0))}</time>`}</span><span class="x-kg-w">${esc(x.w)}${x.g && !x.g.u && !x.g.ma ? `　<span data-ugk="${x.g.s}"></span>` : ''}</span>${x.g?.p ? `<span class="x-shin">${agShin(x.g.p)}</span>` : ''}</span></button></li>`;
const xkWg = (s, w) => { const k = 'g' + w.i, a = xkAke(k, !!w.u && w.l.length < 25); return `<li class="x-wg" data-xg="${w.i}"><button type="button" class="x-wf-a" data-xa="${k}" data-f="xg-${w.i}" aria-expanded="${a}"><span class="x-mk x-wk">${XNAMI}</span><span class="x-kg-t"><span class="x-kg-u"><b class="x-mn">${esc(w.n)}</b>${XYAJI}</span><span class="x-kg-w">${xkWn(w)}</span></span></button>${a ? xkWnaka(s, w, 1) : ''}</li>`; };
function xkRan(s){
  const o = xkO(s), ag = xkAg(s), ima = new Set(ag.map(x => x.i)), g = ag.filter(x => !x.wf).map(x => xkHito(s, x.i)), wu = o.wf.filter(w => w.u);
  const ow = [...o.ko.filter(k => !ima.has(k.i) && k.rn.at(-1)[1]).map(k => xkHito(s, k.i)), ...o.wf.filter(w => !w.u)].sort((a, b) => b.z - a.z); if (!g.length && !wu.length && !ow.length) return ag.length ? `<h3>${EG}エージェント<b>${ag.length}</b></h3>` : '';
  const a = xkAke('o' + s, ow.length < 6);
  return `<h3>${EG}エージェント${ag.length ? `<b>${ag.length}</b>` : ''}</h3>${g.length || wu.length ? `<ul class="x-kl">${g.map(x => xkGyo(s, x)).join('')}${wu.map(w => xkWg(s, w)).join('')}</ul>` : ''}${ow.length ? `<h4 class="x-oh"><button type="button" data-xa="o${s}" data-f="xo-${s}" aria-expanded="${a}">終わった<b>${ow.length}</b>${XYAJI}</button></h4>${a ? `<ul class="x-kl">${ow.map(x => x.l ? xkWg(s, x) : xkGyo(s, x)).join('')}</ul>` : ''}` : ''}`;
}

/* ---------- 左の一覧。動かしている子を、セッションの下に入れ子で出す。別のタブの作業者は、ここに入れて、単独の行を隠す ---------- */
const XMACHI = {toi:1, kaku:1, mon:1};
function xkNeHtml(z, mini){
  const g = (z.ag || []).filter(x => !x.wf), w = z.wf || [], n = g.length + w.length; if (!n) return '';
  const company = x => x.a || SK_.get(x.se)?.ai || z.ai;
  const name = x => xkO(z.id).ko.find(k => k.i === x.i)?.n || x.n || x.w || '';
  // ワークフローでは配下の作業者から会社を求める。左の一覧に現れる順でまとめる。
  const agents = x => {
    const l = (z.ag || []).filter(y => y.wf && y.wf === x.i);
    return l.length ? l : [x];
  };
  const companies = x => [...new Set(agents(x).map(company))];
  const groups = (gl, wl) => {
    const map = new Map();
    function add(a, label){
      if (!map.has(a)) map.set(a, []);
      if (label) map.get(a).push(label);
    }
    gl.forEach(x => add(company(x), name(x)));
    wl.forEach(x => {
      for (const a of companies(x)) add(a, x.n);
    });
    return [...map];
  };
  const icon = (a, i) => xkAi({a, i, u:0}, 14, 'sum-' + z.id + '-');          // 数や、まとめた行のアイコンは動かさない。動くのは、動いている 1 体につき 1 つ
  if (mini && (n > 1 || mini === 3)) {
    const count = g.length + w.reduce((sum, x) => sum + (Number(x.u) || 1), 0);
    const l = groups(g, w);
    const label = [count + ' 体', ...l.map(([a, names]) => [a, names.join('・')].join(' '))].join('　');
    if (mini === 3) {
      // 会社ごとの数 (2 体から)。時間は、いちばん長く動いている会社にだけ出し、左に置く。Workflow は、1 行で出すときと同じく、Workflow の始まりから数える
      const kazu = new Map(), tasu = (a, k, h) => { const [n, m] = kazu.get(a) || [0, h]; kazu.set(a, [n + k, Math.min(m, h)]); };
      g.forEach(x => tasu(company(x), 1, x.h));
      w.forEach(x => agents(x).forEach(y => tasu(company(y), y === x ? Number(x.u) || 1 : 1, x.h)));
      return `<span class="vh">エージェント</span>` + [...kazu].sort((x, y) => x[1][1] - y[1][1]).map(([a, [k, h]], i) => `<span title="${esc(label)}">${xkAi({a, i, u:0}, 14, 'kazu-' + z.id + '-')}${k > 1 ? `<i>${k}体</i>` : ''}${i ? '' : xkTS(h)}</span>`).join('');
    }
    const content = l.map(([a, names], i) => icon(a, i) + esc(names.join('・'))).join('　');
    return `<button type="button" class="x-ne-k" data-xs="${z.id}" data-f="xs-${z.id}" title="${esc(label)}" aria-label="${esc(label)}"><span><b>${count} 体</b>　${content}</span>${xkTS(Math.min(...[...g, ...w].map(x => x.h)))}</button>`;
  }
  const max = R().a === z.id ? 8 : 4, l = [...g.map(x => { const y = SK_.get(x.se), k = y?.ag?.length; return `<li><button type="button" data-xk="${z.id}:${x.i}" data-f="xn-${z.id}-${x.i}">${xkAi({...x, a:company(x)}, 14, 'n-' + z.id + '-')}<span>${esc(name(x))}${k ? `<i>＋${k} 体</i>` : ''}</span>${y && XMACHI[y.st] ? '<time class="x-machi">答え待ち</time>' : xkT(x.h)}</button></li>`; }), ...w.map(x => `<li><button type="button" data-xw="${z.id}:${x.i}" data-f="xw-${z.id}-${x.i}">${companies(x).map((a, j) => icon(a, 'wf-' + x.i + '-' + j)).join('')}<span>${esc(x.n)}</span><i>${x.u} 体</i>${xkTS(x.h)}</button></li>`)];
  if (mini) return `<ul class="x-ne-1">${l[0]}</ul>`;
  const first = max - 1;
  const more = l.length > max ? groups(g.slice(first), w.slice(Math.max(0, first - g.length))) : [];
  return `<ul>${l.slice(0, l.length > max ? first : max).join('')}${l.length > max ? `<li><button type="button" data-xs="${z.id}" data-f="xs-${z.id}">${more.map(([a], i) => icon(a, i)).join('')}<span>ほかに ${l.length - max + 1} 件</span></button></li>` : ''}${z.ow ? `<li class="x-ne-o">${IC.ok}<span>終わった</span><time>${z.ow}</time></li>` : ''}</ul>`;
}
/* 一覧を並べるときに決めた親子関係と、実際に隠す子をそろえる。
   mini = 0 は全部の子を 1 行ずつ、1 は開いている行だけ全部、2 はどの行も 1 行にまとめる、3 は行を出さず、「していること」の右 (.nb-t) に会社ごとの数と時間を出す。 */
function xkNe(mini){
  const ko = new Set(NBL.flatMap(x => x.l.filter(y => y.oya).map(y => y.z.id)));
  $$('#seki>.se[data-li]').forEach(li => { const z = SK_.get(li.dataset.li), k = ko.has(li.dataset.li); li.hidden = k; if (mini > 2) irekae(li.querySelector('.nb-t'), k || !z ? '' : xkNeHtml(z, 3)); const h = k || !z || mini > 2 ? '' : xkNeHtml(z, mini > 1 || (mini && R().a !== z.id)); let n = li.nextElementSibling?.matches('.x-ne') ? li.nextElementSibling : null;
    if (!h) { n?.remove(); return; } if (!n) { n = document.createElement('li'); n.className = 'x-ne'; li.after(n); } irekae(n, h); });
  xkEra(); xkToki();
}

/* ---------- 書く欄の上の帯。書く相手のセッションが子を動かしている間だけ出す ---------- */
{ const e = document.createElement('div'); e.id = 'xobi'; e.hidden = true; $('#shita').insertBefore(e, $('#dougu')); }
function xkObi(){
  const s = xkIma(), ag = xkAg(s), e = $('#xobi'), g = ag.filter(x => !x.wf), w = SK_.get(s)?.wf || [], n = g.length + w.length;
  const cel = [...g.map(x => { const y = xkHito(s, x.i); return `<button type="button" data-xk="${s}:${x.i}" data-f="xb-${x.i}">${xkAi(x, 18, 'b')}<span class="x-kg-t"><b class="x-mn">${esc(y.n)}</b><span class="x-kg-w">${esc(x.w)}</span></span>${xkT(x.h)}</button>`; }), ...w.map(x => `<button type="button" data-xw="${s}:${x.i}" data-f="xb-${x.i}">${ai('Claude', 18, 1)}<span class="x-kg-t"><b class="x-mn">${esc(x.n)}</b><span class="x-kg-w">${x.u} 体が作業中${x.o ? `・${x.o} 体が終わった` : ''}</span></span></button>`)];
  irekae(e, !n || xkNaka() ? '' : IP ? `<button type="button" data-xsh="1" data-f="xb" aria-haspopup="dialog">${xkAi(ag[0] || {i:'w', a:SK_.get(s)?.ai === 'claude-codex' ? 'claude-codex' : 'Claude', u:1}, 20, 'b')}<span class="x-kg-t">${n === 1 && g.length ? `<b class="x-mn">${esc(xkHito(s, g[0].i).n)}</b><span class="x-kg-w">${esc(g[0].w)}</span>` : `<b class="x-mn">${ag.length || n} 体が作業中</b><span class="x-kg-w">${esc(g.length ? xkHito(s, g[0].i).n : w[0].n)}${n > 1 ? ' ほか' : ''}</span>`}</span>${IC.next}</button>` : `<div style="--n:${Math.min(3, n)}">${cel.slice(0, 3).join('')}</div>${n > 3 ? `<button type="button" class="x-hoka" data-xw="${s}:">ほかに ${n - 3} 件</button>` : ''}`);
  e.hidden = !e._h; if (e.offsetHeight !== XKDT) { XKDT = e.offsetHeight; tatamu(); }
}

/* ---------- 子の会話。頼んだ文・途中の言葉・作業・返した文。右の欄と中央のどちらにも出す ---------- */
const xkMeta = x => `<span>${x.kd === 'w' ? `${XNAMI}${esc(x.wf?.n || XSHU.w)}` : XSHU[x.kd]}</span>${x.mo ? `<span>${esc(x.mo)}${x.ef ? ' ' + esc(x.ef) : ''}</span>` : ''}<span>${x.u ? `作業中 ${xkT(x.h)}` : `${xkItsu(x.z)} に${x.tm ? '止まった' : '終わった'}・${xkKei(x.z - x.h)}`}</span>`;
/* 1 行が、返した文の書き出しと同じか (同じなら、題と本文に同じ文が続けて並ぶ) */
const xkOnaji = (m, w) => { const f = x => x.replace(/[\s*#`_>。.…]/g, ''); return f(w).startsWith(f(m)); };
function xkMichi(s, i){
  const x = XKK.get(s + ':' + i), h = xkHito(s, i), o = [], b = (n, f) => x.b[n < x.g.length ? n : 'wre'] ??= f(); let te = null; if (!x) return o;
  [...x.g, ...x.wre ? [x.wre] : []].forEach(([t, k, w], n) => {
    if (k === 'te') { if (!te) o.push(te = {key:'e' + n, l:[]}); te.l.push([t, w]); return; } te = null; const tm = `<time>${hm(mi(t))}</time>`;
    if (k === 'q') o.push({key:'q' + n, h:b(n, () => `<div class="me x-q"><div class="x-cl">${kumu(honbun(w), 1)}</div>${tm}</div>`)});
    else if (k === 'iu') o.push({key:'i' + n, h:b(n, () => `<div class="x-iu"><div>${kumu(w, 1)}</div>${tm}</div>`)});
    else { const m = h?.kd !== 't' && w.length > 160 && h?.rn.find(r => r[1] && Math.abs(r[1] - t) < 90)?.[2]; o.push({key:'r' + n, re:1, h:(m ? `<p class="x-kk">${xkMk({...h, u:0}, 'k')}<b>${xkOnaji(m, w) ? '返した結果' : esc(m)}</b></p>` : '') + b(n, () => `<div class="an yomu x-re">${kumu(honbun(w), 1)}${tm}</div>`)}); }
  });
  for (const y of o) if (y.l) { const k = `t${s}${i}${y.key}`, a = xkAke(k, false); y.h = `<details class="x-te" data-xt="${k}"${a ? ' open' : ''}><summary>${IC.next}作業 ${y.l.length} 件<span>${esc(y.l.at(-1)[1])}</span></summary>${a ? `<ul>${y.l.map(([t, w]) => `<li><time>${hm(mi(t))}</time><span>${esc(w)}</span></li>`).join('')}</ul>` : ''}</details>`; }
  if (x.dame) o.push({key:'dame', h:'<p class="nai">この会話の記録は見つからない</p>'}); else if (x.mada && !x.g.length) o.push({key:'yomi', h:'<p class="nai">会話を読み込んでいる</p>'});
  if (h?.tm && !x.mada) o.push({key:'tome', h:`<p class="x-ik"><span>${esc(h.w)}</span><time>${hm(mi(h.z))}</time></p>`});
  if (h?.u) o.push({key:'ima', h:`<p class="x-ik">${xkAi(h, 18, 'i')}<span>${esc(h.w)}</span>${xkT(h.h)}</p>`});
  return o;
}
/* e に会話を入れる。変わった所だけを差し替える。hako = スクロールする箱。はじめは、終わった子なら最後に返した文の頭、動いている子ならいちばん下を見せる */
function xkKoKaku(e, s, i, hako, ue = 0){
  if (!e) return; const l = xkMichi(s, i), x = XKK.get(s + ':' + i), m = new Map([...e.children].map(c => [c._k, c])), soko = hako.scrollHeight - hako.scrollTop - hako.clientHeight < 70, hajime = e._s !== 2; let p = null;
  for (const y of l) { let c = m.get(y.key); m.delete(y.key); const shin = !c; if (shin) { c = document.createElement('div'); c.className = 'x-nb'; c._k = y.key; }
    const a = irekae(c, y.h), n = p ? p.nextSibling : e.firstChild; if (c !== n) e.insertBefore(c, n); p = c;
    if (a && !y.l) { setsu(c); tateru(c); c.querySelectorAll('.x-cl').forEach(q => { if (q.scrollHeight > q.clientHeight + 4) q.insertAdjacentHTML('afterend', '<button type="button" class="x-zb">全部読む</button>'); }); }
    if (shin && !hajime) deru(c, 8, 240); }
  m.forEach(c => c.remove()); xkToki(); if (!x) return;
  if (hajime) { const h = xkHito(s, i), r = [...e.children].findLast(c => c._k[0] === 'r'); if (h?.u || !r) hako.scrollTop = hako.scrollHeight; else hako.scrollTop += r.getBoundingClientRect().top - hako.getBoundingClientRect().top - ue + (r.querySelector('.x-kk') ? 10 : 0); /* 結果の上の線は、見出しの線と二重に見えるので隠れる所まで送る */ if (!x.mada && x.g.length) e._s = 2; }
  else if (soko) hako.scrollTop = hako.scrollHeight;
}
/* 中央に子を出す。題とタブの代わりに、元のセッションへ戻るリンクと、子の名前を置く */
function xkNakaKaku(s, mono){
  const i = xkNaka(), x = xkHito(s, i), n = $('#naka'), oya = SK_.get(s)?.t || I['s-' + s]?.name || '元の会話', w = $('#naka>.kwn');
  if (w && w.dataset.id === s) { const h = kwHako(), y0 = h.getBoundingClientRect().top + kwUe(), e = [...w.querySelectorAll('[data-hk],.x-kr,.x-tn,.x-wf')].find(e => e.getBoundingClientRect().bottom > y0 + 20); if (e) XKMODO = {s, n:+e.closest('li[data-n]').dataset.n, m:[...e.closest('li[data-n]').querySelectorAll('[data-hk],.x-kr,.x-tn,.x-wf')].indexOf(e), y:e.getBoundingClientRect().top - y0}; }
  mono(`<div class="ue x-kue">${IP ? '' : `<p class="mzi-kr"><a href="#${xkSaki(s)}">${IC.back}<span>「${mei(oya)}」に戻る</span></a></p>`}<header><h1>${mei(x?.n || 'エージェント')}</h1><p class="x-km">${x ? xkMeta(x) : ''}</p></header></div><div class="naka" id="naka" data-xi="${s}:${i}"><div class="x-soto"><div class="kwn x-kwn"></div></div></div>`);
  const e = $('#naka .x-kwn'), f = () => xkKoKaku(e, s, i, kwHako(), kwUe() + 6); f(); if (!e._r) { e._r = 1; requestAnimationFrame(() => { if (e.isConnected) { e._s = 0; f(); } }); }      // draw が、このあとでいちばん上へ送るので、もう一度合わせる
}
/* 子の画面から戻ったときは、前に見ていた所を出す。kaiwa.js の kwKoko と kwKaku が聞く */
const xkModoN = k => XKMODO && XKMODO.s === kaiwaNo(k) ? XKMODO.n : null;
const xkModoE = (k, ol) => { if (xkModoN(k) === null) return null; const m = XKMODO, e = ol.querySelector(`li[data-n="${m.n}"]`)?.querySelectorAll('[data-hk],.x-kr,.x-tn,.x-wf')[m.m]; XKMODO = null; return e ? [e, -m.y] : null; };
const xkOyaL = i => { const z = ['seki', 'kaiwa'].includes(R().v) && xkOya(i); return z ? `<p class="mzi-kr"><a href="#${xkSaki(z.id)}">${IC.back}<span>「${mei(z.t)}」に戻る</span></a></p>` : ''; };

/* ---------- 右の欄の子の画面。決める欄の上に重ねる。描き直しで消えないように、決める欄の中には入れない ---------- */
const xkSoba = () => { const k = $('.dai>.kimeru'); return !IP && !!k?.offsetWidth && getComputedStyle(k.parentElement).display === 'grid'; };
function xkMigi(){
  const s = xkIma(); if (XKM && (XKM[0] !== s || xkNaka())) XKM = null; const dai = $('.gk .dai'); let e = $('.dai>.xko');
  if (!XKM || !xkSoba()) { if (e) { e.remove(); xkEra(); } return; } const i = XKM[1], x = xkHito(s, i), k = s + ':' + i;
  if (!e) { e = document.createElement('aside'); e.className = 'xko'; e.setAttribute('aria-label', 'エージェントの会話'); dai.append(e); }
  if (e._xk !== k) { e._xk = k; e.innerHTML = `<header><p class="x-mb"><button type="button" data-xt="1">${IC.back}エージェント</button><button type="button" data-xn="${k}">${IC.big}中央で開く</button></p><h2></h2><p class="x-km"></p></header><div class="x-ms"><div class="kwn x-kwn"></div></div>`; if (ugokuka()) e.animate([{transform:'translateX(28px)', opacity:0}, {transform:'none', opacity:1}], {duration:200, easing:'cubic-bezier(.2,.8,.3,1)'}); }
  irekae(e.querySelector('h2'), mei(x?.n || 'エージェント')); irekae(e.querySelector('.x-km'), x ? xkMeta(x) : ''); xkKoKaku(e.querySelector('.x-kwn'), s, i, e.querySelector('.x-ms'), 4); xkEra();
}
/* 開いている子の行に印を付ける */
function xkEra(){ const i = xkNaka(), k = i ? R().a + ':' + i : XKM?.join(':'), t = ['seki', 'kaiwa'].includes(R().v) && !i ? R().a : ''; $$('[data-xk]').forEach(e => { if (e.dataset.xk === k || (t && e.closest('.x-ne') && e.dataset.xk.endsWith(':' + t))) e.setAttribute('aria-current', 'true'); else e.removeAttribute('aria-current'); }); }

/* ---------- iPhone の、下から出る面 ---------- */
if (IP) { document.body.insertAdjacentHTML('beforeend', `<dialog id="xsheet" aria-label="エージェント"><header><h2>エージェント</h2><button type="button" data-xsh="" aria-label="閉じる">${IC.x}</button></header><div></div></dialog>`); $('#xsheet').addEventListener('click', e => { if (e.target.id === 'xsheet') e.target.close(); }); }
const xkSheet = ake => { const d = $('#xsheet'); if (!d) return; if (ake === false) { if (d.open) d.close(); return; } if (!d.open && !ake) return; const s = xkIma(), z = SK_.get(s); irekae(d.lastElementChild, z ? agHtml(z) : xkRan(s)); if (!d.open) d.showModal(); };

/* ---------- 読み込み。見ている会話の分だけを取りに行く ---------- */
/* 子が増えた・終わった・段が進んだら変わる印。変わったときは、すぐに取り直す */
const xkShirushi = s => { const z = SK_.get(s); return z ? xkAg(s).map(x => x.i).join() + '|' + (z.ow || 0) + '|' + (z.wf || []).map(w => w.i + w.u + '.' + w.o).join() : ''; };
async function xkYomu(s){
  const o = XK.get(s) || {...XKARA, v:'', mada:1}; XK.set(s, o); if (o.y) return; o.y = 1; const g = xkShirushi(s);
  try { const r = await totte(`api/ko?s=${s}&v=${o.v}`, {signal:AbortSignal.timeout(2e4)}), kawari = r.v !== o.v; Object.assign(o, {v:r.v, mada:r.mada, g, dame:0}, kawari ? {ko:r.ko, wf:r.wf, nr:null} : {}); o.y = 0; o.t = Date.now(); if (kawari) xkKawatta(s); }
  catch (e) { o.y = 0; o.t = Date.now(); o.dame = (o.dame || 0) + 1; if (!(e instanceof TypeError || e.name === 'TimeoutError' || /^\d+$/.test(e.message))) console.error(e); }
}
async function xkYomuKo(s, i){
  const k = s + ':' + i, x = XKK.get(k) || {g:[], b:[], mada:1}; XKK.set(k, x); if (x.y) return; x.y = 1; const u = xkHito(s, i)?.u;
  try {
    const r = await totte(`api/ko?s=${s}&i=${i}&n=${x.kari ?? x.g.length}`, {signal:AbortSignal.timeout(2e4)});
    if (x.kari != null) { x.g.length = x.kari; x.b.length = x.kari; }
    x.g.push(...r.g); Object.assign(x, {kari:r.kari, mada:r.mada, u, dame:0}); if (r.wre) x.wre = r.wre;
  }
  catch (e) { if (e.message === '404') x.dame = 1; else if (!(e instanceof TypeError || e.name === 'TimeoutError' || /^\d+$/.test(e.message))) console.error(e); x.mada = 0; x.u = u; }
  x.y = 0; x.t = Date.now(); if (xkNaka() === i && R().a === s) xkKoKaku($('#naka .x-kwn'), s, i, kwHako(), kwUe() + 6); else if (XKM?.join(':') === k) xkMigi();
}
/* 一覧が変わった。会話は、読んでいる所が動かないように、変わる前に見えていた物の位置へ合わせ直す (Safari は自分では合わせない) */
function xkKawatta(s){
  if (xkIma() !== s) return; const w = $('#naka>.kwn[data-kw]'), h = kwHako();
  if (w && h) { const q = '[data-hk]', y0 = h.getBoundingClientRect().top, e = [...w.querySelectorAll(q)].find(e => e.getBoundingClientRect().bottom > y0 + kwUe() + 20), k = e?.dataset.hk, y = e?.getBoundingClientRect().top; kwKaku(w.dataset.kw); const f = k && w.querySelector(`[data-hk="${CSS.escape(k)}"]`); if (f) h.scrollTop += f.getBoundingClientRect().top - y; }
  if (xkNaka()) draw(1); else xkEgaku();
}
/* 右の欄・帯・面を、いまの中身に合わせる。draw と、毎秒の更新のあとに呼ぶ */
function xkEgaku(){ const s = xkIma(), e = $('#shai'), z = SK_.get(s); if (e && s) { if (z) agIre(e, z); else irekae(e, xkRan(s)); } xkObi(); xkMigi(); xkSheet(); xkEra(); xkToki(); }
setInterval(() => {
  if (document.hidden) return; const now = Date.now(); xkToki();
  const s = xkIma(); if (!s) return; const o = XK.get(s), ma = o?.dame ? Math.min(3e4, 2000 * o.dame) : o?.mada ? 200 : o?.g !== xkShirushi(s) ? 400 : 15000;
  if (!o || (now - o.t > ma && (ma < 15000 || o.dame || xkAg(s).length))) xkYomu(s);
  const i = xkNaka() || (XKM?.[0] === s ? XKM[1] : ''); if (!i) return; const x = XKK.get(s + ':' + i), u = xkHito(s, i)?.u;
  if (!x || (!x.dame && now - x.t > (x.mada ? 150 : 2000) && (x.mada || u || x.u))) xkYomuKo(s, i);
}, 250);

/* ---------- 押したとき ---------- */
/* 子を開く。別のタブの作業者は、そのセッションの普通の画面へ移る。PC で右の欄が見えていれば右に、無ければ中央に出す */
function xkHiraku(s, i, naka){
  const x = xkHito(s, i); if (x?.se) { go(xkSaki(x.se)); return; }
  if (naka || xkNaka() || xkIma() !== s || !xkSoba()) { XKM = null; go(xkSaki(s, i)); } else { XKM = [s, i]; xkMigi(); }
}
const xkTojiru = () => { const k = XKM?.join(':'); XKM = null; xkMigi(); $(`#shai [data-xk="${k}"]`)?.focus({preventScroll:true}); };
document.addEventListener('click', e => {
  const b = e.target.closest('[data-xk],[data-xw],[data-xa],[data-xs],[data-xsh],[data-xn],[data-xt="1"],.x-zb'); if (!b) return; const d = b.dataset;
  if (b.matches('.x-zb')) { const c = b.previousElementSibling; c.classList.toggle('x-zen'); b.textContent = c.classList.contains('x-zen') ? 'たたむ' : '全部読む'; return; }
  if (d.xsh !== undefined) xkSheet(!!d.xsh);
  else if (d.xt) xkTojiru();
  else if (d.xn) { const [s, i] = d.xn.split(':'); xkHiraku(s, i, 1); }
  else if (d.xk) { const [s, i] = d.xk.split(':'), hidari = !!b.closest('#seki'); if (IP) { xkSheet(false); tojiru(); } xkHiraku(s, i, hidari); if (XKM && !e.detail) $('.xko [data-xt]')?.focus(); }
  else if (d.xs) go(xkSaki(d.xs));
  else if (d.xw !== undefined) { const [s, w] = d.xw.split(':'); if (w) XKA.set('g' + w, true); if (xkIma() !== s || xkNaka()) go(xkSaki(s)); XKM = null; setTimeout(() => { xkEgaku(); if (IP) xkSheet(true); const q = w ? `[data-xg="${w}"]` : 'h3'; $(`${IP ? '#xsheet' : '#shai'} ${q}`)?.scrollIntoView({block:'nearest', behavior:ugokuka() ? 'smooth' : 'auto'}); }, 60); }
  else if (d.xa) { const ake = b.getAttribute('aria-expanded'); XKA.set(d.xa, ake === null ? true : ake !== 'true'); const f = d.f, w = b.closest('.kwn[data-kw]'); if (w) kwKaku(w.dataset.kw); else xkEgaku(); (f ? $(`[data-f="${CSS.escape(f)}"]`) : $(`[data-xa="${CSS.escape(d.xa)}"]`))?.focus({preventScroll:true}); }
});
document.addEventListener('toggle', e => { const k = e.target.dataset?.xt; if (!k || k === '1' || xkAke(k, false) === e.target.open) return; XKA.set(k, e.target.open); const c = e.target.closest('.xko'); if (c) xkMigi(); else xkKoKaku($('#naka .x-kwn'), R().a, xkNaka(), kwHako(), kwUe() + 6); }, true);
document.addEventListener('keydown', e => { if (e.key === 'Escape' && XKM && !$('dialog[open]') && !e.defaultPrevented && !/INPUT|TEXTAREA|SELECT|OPTION/.test(e.target.tagName)) xkTojiru(); });
addEventListener('hashchange', () => { xkSheet(false); if (!xkNaka()) XKMODO = null; });
