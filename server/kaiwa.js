/* ---------- 会話を中央に。言ったことと報告を、古い順に続けて出す。開いたときは、いちばん新しい所
   (木の成果物なら、いまの版を出した所) が見える。先にその近くだけを描き、残りはすぐあとに足すので、上へも下へもそのまま読める ---------- */
const kaiwaNo = k => I[k]?.seki || kaiwaOf(k), kaiwaAru = k => !!SK[kaiwaNo(k)]?.say.length;
const kwKoko = k => { const xm = xkModoN(k); if (xm !== null) return xm; const s = SK[kaiwaNo(k)], r = R(), v = !I[k].seki && kusariOf(k).findLast(e => e[0] === 'v' && e[4] === s.id), t = r.v === 'kaiwa' && r.b ? +r.b : v ? v[1] : 0; return t ? Math.max(0, s.say.findLastIndex(x => x[0] <= t + 1)) : s.say.length - 1; };
/* 1 列の画面 (iPhone)。会話だけでなく、題やほかの欄と一緒に送る */
const kwIchi = () => IP;
/* 会話を送る箱。PC は会話の欄だけが動き、題とタブは上に残る */
const kwHako = () => $(IP ? '#men' : '#naka'), kwUe = () => kwIchi() ? $('.mono>.ue')?.offsetHeight || 0 : 0;
/* 会話のタブは、いつも先頭に置く (稼働中は、次が「いま」)。はじめに開く物 (haji) は、要確認・稼働中・ログでは記録のある会話。ゴールでは選んだ成果物 */
const kwJun = (l, k = cur()) => { const b = l.findIndex(x => x[0] === 'b'); if (b < 0) return Object.assign(l, {haji:0}); const f = l[l[0][0] === 's' || ['kaiwa', 'seki'].includes(R().v) || (R().v === 'ban' && kaiwaAru(k)) ? b : 0], r = l.filter((_, n) => n !== b); r.unshift(l[b]); return Object.assign(r, {haji:r.indexOf(f)}); };
const kwSay = x => { const w = String(x[1] || '').replace(HARI, '').trim(), n = 420; return !w ? '' : /^赤字を入れた。番号ごとに/.test(w) ? kwAka(w) : w.length < n * 1.3 ? `<p data-pin>${esc(w)}</p>` : `<p data-pin>${esc(w.slice(0, n))}…</p><details class="yomato"><summary>続きを読む</summary><p data-pin>${esc(w.slice(n))}</p></details>`; };
/* 自分が入れた赤字は、番号・場所・言葉に分けて出す */
const kwAka = w => { const l = w.split('\n').slice(1).join('\n').replace(/\n+(?:ファイル「|[①-⑳] の画面を写した画像|元の会話「)[\s\S]*$/, '').split(/(?=^[①-⑳])/m).map(x => x.trim()).filter(Boolean); return `<ol class="akal">${l.map(x => { const m = /^([①-⑳])\s*([\s\S]*?)\n\s*→\s*([\s\S]*)$/.exec(x); return m ? `<li><b>${m[1].codePointAt(0) - 0x245f}</b><span><small>${esc(m[2])}</small><p data-pin>${esc(m[3])}</p></span></li>` : `<li><span><p data-pin>${esc(x)}</p></span></li>`; }).join('')}</ol>`; };
const kwRep = r => `<div class="an yomu" data-hk="h${r[0]}" data-t="${r[0]}">${osMd(kumu(honbun(r[1]), 1))}<time>${dt(r[0])}</time></div>`;
/* 1 往復ずつの HTML */
const kwKumi = k => { const s = SK[kaiwaNo(k)], L = s.say.length; return s.say.map((x, n) => {
  const t1 = s.say[n + 1]?.[0] ?? 1e9, ra = s.rep.filter(r => r[0] >= x[0] && r[0] < t1), rs = ra.filter(r => !r[2]), kr = ra.at(-1)?.[2] && ra.at(-1), w = s.wk[n]?.[3], d = n && HI0(x[0]) !== HI0(s.say[n - 1][0]),
    ko = (s.kota || []).filter(y => y[0] >= x[0] - 1 && y[0] < t1 - 1), e = okeOf(kaiwaNo(k), n), me = `${esHtml(e)}${x[2] && !e.length ? `<small>画像 ${x[2]} 枚</small>` : ''}${x[3] ? `<small>${x[3]} 行の貼り付け</small>` : ''}${kwSay(x)}`;
  const xk = xkDeki(kaiwaNo(k), x[0], t1, rs.at(-1)?.[0]);              // 子に頼んだ・返ってきた
  return `<li data-n="${n}">${d ? `<p class="kwd">${dd(x[0])}(${wd(x[0])})</p>` : ''}${me || !ko.length ? `<div class="me" data-hk="y${x[0]}">${me || '<p>選択肢か画像で答えた</p>'}<time>${dt(x[0])}</time></div>` : ''}${w ? `<p class="kws">作業 ${naga(w)}</p>` : ''}${rs.length > 1 ? `<details class="tochu"><summary>途中の報告 ${rs.length - 1} 件</summary>${rs.slice(0, -1).map(kwRep).join('')}</details>` : ''}${ko.map(([t, l]) => `<div class="me">${l.map(([q, b]) => `<small class="q">${esc(q)}</small><p>${esc(osuN(b))}</p>`).join('')}<time>${dt(t)}</time></div>`).join('')}${xk[0]}${rs.length ? kwRep(rs.at(-1)) : n === L - 1 && !REPOK ? '<p class="nai">報告を読み込んでいる</p>' : ''}${kr ? `<p class="nai">${esc(kr[1])}　${hm(kr[0])}</p>` : ''}${xk[1]}</li>`; }); };
const kaiwaNaka = k => `<div class="kwn" data-kw="${k}" data-id="${kaiwaNo(k)}"><ol></ol><div class="kwz"></div><button class="bt saigo" data-act="saigo" hidden>${IC.back}${IP && !GD_LAYOUT.tablet ? '<span class="vh">最新へ</span>' : '最新へ'}</button></div>`;
/* KW = いま開いている会話。KWSUE = いちばん下を見ている。KWSAWA = 開いてから、人が画面に触った */
let KW = '', KWSUE = false, KWSAWA = false, KWO = null;
/* 報告の中の赤字の番号は、報告の時刻と、その中の何番目か。会話が増えても、付けた所がずれない */
const kwBan = r => r.querySelectorAll('[data-hk]').forEach(a => a.querySelectorAll('[data-pin]').forEach((e, n) => { e.dataset.k = (a.closest('.kwn')?.dataset.id || '') + '|' + a.dataset.hk + '-' + n; if (!karaRan(e) || e.closest('tr')) akaRole(e, n); }));
const kwSoroe = l => { l.forEach(x => { setsu(x); kwBan(x); }); tateru({querySelectorAll:q => l.flatMap(x => [...x.querySelectorAll(q)])}); if (S.pins.length) paintPins(); };
const kwTasu = (ol, doko, h) => { const t = document.createElement('template'); t.innerHTML = h.join(''); const l = [...t.content.children]; doko === 'ue' ? ol.prepend(...l) : ol.append(...l); kwSoroe(l); return l; };
/* タブから戻るときは、上端にあった発言とその中の位置を復元する。あとで上に足す発言は kwMitasu で調整する */
let kwYomi = null;
function kwNokosu(){
  const e = kwHako(), ol = $('#naka>.kwn>ol'); if (!ol || !ol.offsetWidth) return;
  const y = e.getBoundingClientRect().top + kwUe(), a = [...ol.children].find(x => x.getBoundingClientRect().bottom > y);
  if (a) kwYomi = {key:KW, n:+a.dataset.n, dy:a.getBoundingClientRect().top - y, open:[...ol.querySelectorAll('details')].flatMap((x, i) => x.open ? [i] : []), start:ol._a};
}
/* 会話を、いまの中身に合わせる。変わった往復だけを差し替えるので、読んでいる所も、開いた「途中の報告」も動かない */
function kwKaku(k){
  const w = $('#naka>.kwn'); if (!w || !kaiwaAru(k)) { KW = ''; return; }   // 画面を移っている途中は、k の会話がもう無いことがある
  okeYomu(kaiwaNo(k)); const ol = w.firstElementChild, l = kwKumi(k), c = kwKoko(k), L = l.length, z = SK_.get(kaiwaNo(k)), key = k + '|' + (R().v === 'kaiwa' ? location.hash : ''); let hajime = !ol._l, tasu = 0;
  if (!hajime && L < ol._l.length) { ol.textContent = ''; hajime = true; }
  const yomi = hajime && kwYomi?.key === key && kwYomi.n < L ? kwYomi : null;
  if (hajime) { const n = yomi?.n ?? c; ol._a = yomi?.start ?? Math.max(0, n - 1); ol._z = Math.min(L, Math.max(c, n) + 6); kwTasu(ol, 'shita', l.slice(ol._a, ol._z)); }
  else { for (let n = ol._a; n < ol._z; n++) if (l[n] !== ol._l[n]) { const o = ol.children[n - ol._a], t = document.createElement('template'), ak = [...o.querySelectorAll('details')].map(d => d.open); t.innerHTML = l[n]; const x = t.content.firstElementChild; o.replaceWith(x); x.querySelectorAll('details').forEach((d, i) => { d.open = !!ak[i]; }); kwSoroe([x]); const y = [...x.querySelectorAll('.an')]; if (y.length > o.querySelectorAll('.an').length) deru(y.at(-1), 6, 240); }
    if (ol._z === ol._l.length && L > ol._z) { tasu = L - ol._z; kwTasu(ol, 'shita', l.slice(ol._z)); ol._z = L; } }
  ol._l = l; const okm = hajime || !!w.children[1].querySelector('.me.oku:not(.todokazu)'); const ob = okubunHtml(kaiwaNo(k)), iku = okuri(kaiwaNo(k)) && !(z && sagyou(z)); irekae(w.children[1], ob + (iku ? ob ? '' : `<p class="kwi">${IC.wait}<span>${okuW(kaiwaNo(k))}</span></p>` : z && ugoki(z) ? `<p class="kwi${sagyou(z) ? '' : ' kwt'}" data-seat="${z.id}">${sagyou(z) ? IC.ai : ''}<span data-say></span></p>` : '')); okuKaku(); if (!okm) deru(w.children[1].querySelector('.me.oku:not(.todokazu)'), 10, 220);
  if (yomi) {
    const l = ol.querySelectorAll('details'); for (const i of yomi.open) if (l[i]) l[i].open = true;
    kwAwase(ol.children[yomi.n - ol._a], yomi.dy); KWSAWA = true; kwYomi = null;
  } else if (hajime || KW !== key || (KWR !== REPOK && !KWSAWA) || (tasu && KWSUE)) { const li = ol.children[(tasu ? L - 1 : c) - ol._a], r = R(), an = !tasu && r.v === 'kaiwa' && r.b && li?.querySelector(r.c === 'r' ? `.an[data-t="${+r.b}"]` : '.me'); if (KW !== key || hajime) KWSAWA = false; if (an) { const d = an.closest('details'); if (d) d.open = true; an.classList.add('koko2'); } const xm = xkModoE(k, ol); if (xm) kwAwase(xm[0], xm[1]); else if (li) kwAwase(an && r.c === 'r' ? an : li); }
  KW = key; KWR = REPOK; if (ol._a > 0 || ol._z < L) setTimeout(kwMitasu, 20, ol);
}
let KWR = false;
/* 残りの往復を、下、上の順に足す。上に足した分は、見ている所が動かないように送る */
function kwMitasu(ol){
  if (!ol.isConnected || ol._yo) return; const l = ol._l, e = kwHako(), f = ol.firstElementChild;
  if (ol._z < l.length) { const z = Math.min(l.length, ol._z + 24); kwTasu(ol, 'shita', l.slice(ol._z, z)); ol._z = z; }
  else if (ol._a > 0) { const a = Math.max(0, ol._a - 24), y = f.getBoundingClientRect().top; kwTasu(ol, 'ue', l.slice(a, ol._a)); ol._a = a; e.scrollTop += f.getBoundingClientRect().top - y; }
  else return; ol._yo = setTimeout(() => { ol._yo = 0; kwMitasu(ol); }, 16);
}
/* li を、題の下に合わせる。表の折り返しや絵は描いたあとで高さが決まるので、1.5 秒の間は、高さが変わるたびに合わせ直す。人が触ったら、すぐにやめる */
const kwAwase = (li, ue = 6) => { KWO?.disconnect(); const e = kwHako(), y = () => { e.scrollTop += li.getBoundingClientRect().top - e.getBoundingClientRect().top - kwUe() - ue; }, o = KWO = new ResizeObserver(() => li.isConnected && !KWSAWA ? y() : o.disconnect()); y(); o.observe(li.closest('ol')); setTimeout(() => o.disconnect(), 1500); };
['wheel', 'pointerdown', 'keydown', 'touchmove'].forEach(t => addEventListener(t, () => { KWSAWA = true; }, {passive:true, capture:true}));
document.addEventListener('scroll', e => { const w = $('.kwz'), x = e.target; if (w && x === kwHako()) { const y = w.getBoundingClientRect().bottom - x.getBoundingClientRect().bottom; KWSUE = y < 90; $('.saigo').hidden = y < 500; } }, true);

/* ---------- 長い一覧の続き。下の端が近づいたら、ひとりでに足す。「残り N 件を出す」のボタンは置かない ---------- */
const nokori = (m, n) => n > 0 ? `<i class="tsugi" data-tsugi="${m}" aria-hidden="true"></i>` : '', KZ = (m, a, b = 60) => a + b * (S.motto[m] || 0);
let NOBI = '', NOBIL = null;
/* 前と同じ所は触らず、うしろに増えた分だけを足す。前の所も変わっていたら、false を返して全部を描き直す */
function tasuDake(e, h){
  const s = e.querySelector(`[data-tsugi="${NOBI}"]`), i = e._h?.indexOf(`<i class="tsugi" data-tsugi="${NOBI}"`) ?? -1; if (!s || i < 0 || !h.startsWith(e._h.slice(0, i - 15))) return false;
  const t = document.createElement('template'), p = s.parentElement, m = []; t.innerHTML = h; for (let x = p; x !== e; x = x.parentElement) m.unshift([...x.parentElement.children].indexOf(x)); let q = t.content; for (const n of m) q = q.children[n]; if (!q) return false;
  const ato = [...p.children].slice([...p.children].indexOf(s) + 1), l = []; s.remove(); ato.forEach(x => x.remove());
  const f = (a, b) => { const n = a.children.length, y = [...b.children].slice(n); if (n && b.children.length >= n && !a.matches('li')) f(a.children[n - 1], b.children[n - 1]); a.append(...y); l.push(...y); }; f(p, q); e._h = h; NOBIL = l; return true;
}
let NOBIT = 0;
function nobasu(){ NOBIT = 0; const s = $$('[data-tsugi],[data-pgm]').find(x => { const r = x.getBoundingClientRect(); return x.offsetParent && r.top < innerHeight + 1400 && r.bottom > -3000; }); if (!s) return;
  if (s.dataset.pgm) pgTasu(s); else { NOBI = s.dataset.tsugi; S.motto[NOBI] = (S.motto[NOBI] || 0) + 1; draw(1); NOBI = ''; } nobasuYotei(); }
const nobasuYotei = () => { NOBIT ||= setTimeout(nobasu, 40); };
document.addEventListener('scroll', nobasuYotei, {capture:true, passive:true}); addEventListener('resize', nobasuYotei);
