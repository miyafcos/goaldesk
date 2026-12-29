/* ---------- 道具箱。skill と、席のコマンド。欄の頭で「/」を打つか、「道具箱」を押すと開く ---------- */

const HIE = {'連絡':'tegami', '教材を作る':'hon', '点検と検収':'ten', '資料と文章':'kami', '調べる・相談':'talk', '案件とお金':'yen', '印刷・動画・音声':'suru', 'セッションと PC':'pc'};
/* d = 一覧。初めの分はページに入っている (haishin.py の dgmoto) ので、押したらすぐ出る。t = 新しくした時刻・ato = 開いている間に届いた、次に開いたときに出す分・tm = もう一度聞くタイマー */
const DG = {d:window.DGMOTO ?? null, t:window.DGMOTO && !DGMOTO.tochuu ? Date.now() : 0, ato:null, tm:0, on:false, sura:false, hi:'yoku', q:'', n:-1, waku:false, na:false};
/* 一覧が出ている間は替えない (押そうとした物が動く)。いま変えている編成は、届いた物で上書きしない */
const dgMada = () => !DG.d || DG.d.tochuu && !DG.d.s.length;
const dgIreru = () => { const a = DG.ato; if (!a || DG.on && !dgMada()) return; DG.ato = null; if (DG.d?.hen && HS.t > a.at - 1500) a.d.hen = DG.d.hen; DG.d = a.d; drawDg(); };
const dgYomu = async () => { if (DG.d && Date.now() - DG.t < 3e5) return; clearTimeout(DG.tm); const at = Date.now();
  try { const d = await totte('api/dougu'); DG.t = d.tochuu ? 0 : Date.now(); DG.ato = {d, at}; if (d.tochuu) DG.tm = setTimeout(dgYomu, d.s.length ? 1e4 : 1e3); dgIreru(); } catch { if (!DG.d) { DG.d = {hi:[], s:[], c:{}}; drawDg(); } } };
const dgSeki = () => { const m = muki(); return m?.t === 'seki' ? SK_.get(m.id) : null; };
/* 言葉で絞る。画面の名前・元の名前・説明の、どれかに入っていればよい */
const dgAu = q => { const g = q.toLowerCase().split(/[\s　]+/).filter(Boolean), f = l => g.every(w => l.join(' ').toLowerCase().includes(w)); return [...dgMeirei().filter(c => f([c[0], c[1], c[2]])).map(c => ({k:'c', c})), ...(DG.d?.s || []).filter(s => f([s[0], s[2], s[3]])).sort((a, b) => (b[0].toLowerCase().startsWith(q) - a[0].toLowerCase().startsWith(q)) || b[4] - a[4]).map(s => ({k:'s', s}))]; };
/* 席の操作。止める・閉じるなどは画面の機能で、ほかは席のコマンド [元の名前, 名前, 説明, 組] */
const dgMeirei = () => { const z = dgSeki(), m = muki(); if (!z) return m?.t === 'seki' ? [['@na', '名前を変える', 'ログと一覧に出る名前を変える', '会話']] : [];
  const l = DG.d?.c[z.ai] || [], u = sagyou(z); return [...l.filter(c => c[3] === '会話').map(c => c[0] === 'compact' && z.bu ? [c[0], c[1], `${c[2]}。context は上限の ${z.bu}%`, c[3]] : c), ...(z.soto && !z.ji ? [] : [['@na', '名前を変える', z.ji ? 'ログと一覧に出る名前を変える' : 'GoalDesk と mycmux の、両方の名前が変わる', '会話']]),
    ...(z.utsu ? [] : [['@gamen', 'ターミナルを見て操作する', '確認や一覧が開いたときに、キーで選ぶ', 'セッション']]), ...(u ? [['@tome', 'いったん止める', 'いまの作業を止める。続きから始められる', 'セッション']] : []), ...(z.soto && !z.ji ? [] : [['@toji', 'セッションを閉じる', '会話はログに残り、続きから開ける', 'セッション']]), ...l.filter(c => c[3] !== '会話')]; };
const dgS = ([n, h, na, s]) => `<button type="button" class="dg" data-dg="s:${esc(n)}"><b>${esc(na)}</b><i>${esc(n)}</i><small>${esc(s)}</small></button>`, dgC = c => `<button type="button" class="dg" data-dg="c:${esc(c[0])}"><b>${esc(c[1])}</b>${c[0][0] === '@' || c[1][0] === '/' ? '' : `<i>/${esc(c[0])}</i>`}<small>${esc(c[2])}</small></button>`;
const wakuHtml = () => `<div class="stt-usage">${sttHyou(STT.waku,true)}<a href="#settei/akaunto">アカウントと枠を開く${IC.next}</a></div>`;
function dgHtml(){
  const z = dgSeki(), m = muki(), q = DG.q.trim(), d = DG.d, hs = [['yoku', 'よく使う', 'hoshi'], ['hen', IP ? '編成' : 'エージェント編成', 'hen'], ...(d?.hi || []).map(h => [h, h, HIE[h] || 'hako']), ...(m?.t === 'seki' ? [['seki', IP ? 'コマンド' : z ? 'このセッションのコマンド' : 'この会話のコマンド', 'sousa']] : []), ['waku', 'usage', 'hari']], hi = q ? '' : hs.some(x => x[0] === DG.hi) ? DG.hi : 'yoku';
  const naka = dgMada() ? '<p class="nai">skill を読み込んでいる</p>' : q ? (l => l.length ? `<div class="dgs">${l.map(x => x.k === 's' ? dgS(x.s) : dgC(x.c)).join('')}</div>` : `<p class="nai">「${esc(q)}」に合う skill は無い</p>`)(dgAu(q).slice(0, 24)) : hi === 'waku' ? wakuHtml() : hi === 'hen' ? hsHtml()
    : hi === 'seki' ? (DG.na ? `<div class="dgn"><label>新しい名前<input id="dgna" maxlength="60" value="${esc(m.w)}" autocomplete="off"></label><button type="button" class="bt" data-act="dgna">名前を変える</button></div>` : Object.entries(Object.groupBy(dgMeirei(), c => c[3])).map(([g, l]) => `<h3>${esc(g)}</h3><div class="dgs">${l.map(dgC).join('')}</div>`).join(''))
    : `<div class="dgs">${(hi === 'yoku' ? [...d.s].sort((a, b) => b[4] - a[4]).slice(0, 10) : d.s.filter(s => s[1] === hi)).map(dgS).join('')}</div>`;
  return `<nav aria-label="skill の分類">${hs.map(([k, w, i], n) => `<button type="button" data-hi="${esc(k)}"${k === hi ? ' aria-current="true"' : ''}${k === 'seki' || (k === 'waku' && m?.t !== 'seki') ? ' class="kugi"' : ''}>${IC[i]}<span>${esc(w)}</span></button>`).join('')}</nav><section><header>${IC.find}<input id="dgq" type="search" value="${esc(DG.q)}" placeholder="${['seki', 'waku', 'hen'].includes(hi) ? 'skill とコマンドを探す' : 'skill を探す。選ぶと、下の欄に入る'}" aria-label="skill とコマンドを探す" autocomplete="off"><button type="button" class="nx" data-act="dougu" aria-label="skill の一覧を閉じる">${IC.x}</button></header><div class="dgb">${naka}</div></section>`;
}
/* 選んでいる所。矢印で動き、Enter で決まる */
const dgErande = n => { const l = $$('#dougu .dg'); DG.n = l.length ? Math.max(0, Math.min(l.length - 1, n)) : -1; l.forEach((e, i) => e.classList.toggle('era', i === DG.n)); l[DG.n]?.scrollIntoView({block:'nearest'}); };
function drawDg(){
  const w = sttUsage(), yomu = w && !DG.waku;
  DG.waku = w;
  if (yomu) sttKiku('hiraita');
  const e = $('#dougu'), b = $('#hakob'); if (!b._h) irekae(b, `${IC.hako}<span>skill</span>`); b.setAttribute('aria-expanded', DG.on); e.hidden = !DG.on; document.body.classList.toggle('dgon', DG.on); if (!DG.on) return;
  const f = document.activeElement?.id, c = ['dgq', 'dgna', 'hsna'].includes(f) ? [document.activeElement.selectionStart, document.activeElement.value] : null, sc = () => $('#dougu .hsw') || $('#dougu .dgb'), y = sc()?.scrollTop, x = $('#dougu .hsl')?.scrollLeft, s = e._s === DG.hi + DG.q;
  if (irekae(e, dgHtml())) { e._s = DG.hi + DG.q; if (c) { const i = $('#' + f); if (i) { i.value = c[1]; i.focus(); i.setSelectionRange(c[0], c[0]); } } if (s && y) sc().scrollTop = y; if (s && x) $('#dougu .hsl').scrollLeft = x; if (x === undefined) $('#dougu .hsl [aria-pressed=true]')?.scrollIntoView({block:'nearest', inline:'center'}); if (DG.q) dgErande(0); }
}
function dgAkeru(q = '', sura = false){ dgIreru(); DG.on = true; DG.sura = sura; DG.q = q; DG.na = false; dgYomu(); drawDg(); if (!sura && !IP) $('#dgq')?.focus(); }
function dgTojiru(){ if (!DG.on) return; DG.on = DG.sura = false; DG.q = ''; drawDg(); }
/* 道具を選ぶ。skill と、言葉の要るコマンドは名札にして欄の上に付け、ほかはその場で動かす */
function dgSuru(v){
  const [k, n] = [v[0], v.slice(2)], b = $('#bun'), m = muki(), z = dgSeki(), nuku = () => { if (DG.sura) b.value = b.value.replace(/^[/／]\S*\s?/, ''); };
  if (k === 's') { const s = DG.d.s.find(x => x[0] === n); nuku(); K.dg = {k:'waza', n, na:s[2], s:s[3], hen:K.dg?.hen}; dgTojiru(); drawKaku(); b.focus(); return; }
  if (n === '@na') { DG.hi = 'seki'; DG.q = ''; DG.na = true; nuku(); drawDg(); $('#dgna').select(); return; }
  const c = dgMeirei().find(x => x[0] === n); nuku(); dgTojiru(); drawKaku(); if (!c) return;
  if (n === 'btw') { K.dg = {k:'meirei', n, na:c[1], s:c[2]}; drawKaku(); b.focus(); }
  else if (n === '@gamen') tanmatsu(z.id); else if (n === '@tome') tomeru(z.id); else if (n === '@toji') tojiSeki(z); else utsu(z, n, c[1]);
}
/* コマンドを席に打つ。会話が変わる物は、5 秒の間は取り消せる */
function utsu(z, n, na){
  const tsu = tsuOf(z.id), suru = async () => { S.note = {w:`「${esc(z.t)}」に「${esc(na)}」を伝えている`, machi:1}; drawNote(); let r; try { r = await okuruS('api/meirei', {s:z.id, w:n, tsu}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; }
    S.note = r.ok ? {w:`「${esc(z.t)}」に「${esc(na)}」が届いた`} : {w:`「${esc(na)}」はできなかった。${esc(r.w)}`, dame:1, ...kakiNote(z.id, r, '続ける', suru)}; drawNote(); if (r.ok) tanmatsu(z.id); };
  if (!['compact', 'clear', 'new', 'logout'].includes(n)) return suru(); ato5(`「${esc(z.t)}」で「${esc(na)}」をする`, suru, () => { draw(1); }, {w:`「${esc(z.t)}」で「${esc(na)}」をする前に、画面が閉じた。まだしていない`, k:z.id});
}
async function tojiSeki(z){ const tsu = tsuOf(z.id); let g; try { g = await totte('api/gamen?s=' + z.id); } catch { /* 書きかけがあるかを読めなくても、閉じられる */ }
  ato5(`「${esc(z.t)}」のセッションを閉じる${sagyou(z) ? '。いまの作業は止まる' : ''}${g?.ka ? `。セッションの入力欄の書きかけ「${esc(g.ka.length > 40 ? g.ka.slice(0, 40) + '…' : g.ka)}」は消える` : ''}`, async () => { let r; try { r = await okuruS('api/tojiru', {s:z.id, tsu}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } if (r.ok) { TOJITA.set(z.id, Date.now()); SK_.delete(z.id); const n = SE.findIndex(x => x.id === z.id); if (n >= 0) SE.splice(n, 1); junKumu(); drawIma(); draw(1); } S.note = r.ok ? {w:`「${esc(z.t)}」のセッションを閉じた。会話はログに残っている`, miru:SK[z.id] ? 'kaiwa/' + z.id : ''} : {w:`セッションを閉じられなかった。${esc(r.w)}`, dame:1}; drawNote(); }, () => { draw(1); }, {w:`「${esc(z.t)}」を閉じる前に、画面が閉じた。セッションは開いたまま`, k:z.id}); }
async function naKaeru(){ const m = muki(), n = $('#dgna').value.trim(); if (!n || n === m.w) { DG.na = false; drawDg(); return; } dgTojiru(); let r; try { r = await okuruS('api/nazukeru', {s:m.id, n}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } S.note = r.ok ? {w:`「${esc(m.w)}」の名前を「${esc(n)}」に変えた`} : {w:`名前を変えられなかった。${esc(r.w)}`, dame:1}; drawNote(); }
/* 欄に「/名前 文」と自分で打って送ったときも、道具箱から選んだのと同じにする。一覧をまだ読んでいなければ、読み終えてから送る */
function suraYomu(){ const b = $('#bun'), m = /^[/／]([a-zA-Z][\w:-]*)(?:\s+([\s\S]*))?$/.exec(b.value.trim()); if (!m || K.dg && K.dg.k !== 'hen') return; if (!DG.d) { const w = b.value, k = MK; dgYomu().then(() => { if (!YOMINAOSU && DG.d && MK === k && b.value === w) { OSUTOKI = 0; okuru(); } }); return true; } const n = m[1].toLowerCase(), s = DG.d.s.find(x => x[0] === n), c = dgMeirei().find(x => x[0] === n); if (s) K.dg = {k:'waza', n, na:s[2], s:s[3], hen:K.dg?.hen}; else if (c && n === 'btw') K.dg = {k:'meirei', n, na:c[1], s:c[2]}; else if (c) { const a = (m[2] || '').trim(), z = dgSeki(), t = b.value.trim();
    if (a && n === 'compact' && claudeGata(z.ai)) todokeru(muki(), 'api/meirei', {s:z.id, w:`${n} ${a}`}, t, t);
    else if (a) { S.note = {w:`「${esc(c[1])}」のうしろに書いた文は、セッションに送れない。文を消すと送れる`, dame:1, k:'kaku'}; drawNote(); } else { b.value = ''; drawKaku(); utsu(z, n, c[1]); } return true; } else return; b.value = m[2] || ''; }

/* ---------- ターミナル。mycmux の画面をそのまま映し、キーを 1 つずつ送る ---------- */
/* 記号は、書体によって幅が違う。1 字ずつ列の幅に縮めて、隣の字と重ならないようにする */
const TGH = new Map(), TGC = document.createElement('canvas').getContext('2d');
const TGF = IP ? 'Menlo,"Hiragino Sans",monospace' : '"UDEV Gothic NF","UDEV Gothic","BIZ UDGothic","Cascadia Mono",Consolas,monospace';
/* 罫線は字でなく線で描く。書体や行の高さが変わっても、つながって見える。上・右・下・左 に線が出るか */
const KEI = {'─':'h', '━':'h', '╌':'h', '│':'v', '┃':'v', '╎':'v', '╭':'rb', '┌':'rb', '╮':'bl', '┐':'bl', '╰':'tr', '└':'tr', '⎿':'tr', '╯':'tl', '┘':'tl', '├':'tb r', '┤':'tb l', '┬':'rl b', '┴':'rl t', '┼':'tb rl'}, KEIR = new RegExp(`([${Object.keys(KEI).join('')}])\\1*|[^${Object.keys(KEI).join('')}]+`, 'g');
const tgHaba = c => { if (!TGH.has(c)) { TGC.font = `100px ${TGF}`; TGH.set(c, TGC.measureText(c).width / TGC.measureText('0').width); } return TGH.get(c); };
/* 桁の単位と、字を桁に合わせて縮める割合。PC は「0」の幅が 1 桁。iPhone には 1 字が半分の幅の等幅書体が無いので、1 桁を 0.5em にし、英数字だけを横に縮める (日本語は 1em のまま 2 桁に収まる) */
const tgU = n => IP ? `${n / 2}em` : `${n}ch`, tgK = () => { tgHaba('0'); return IP ? 50 / TGC.measureText('0').width : 1; };
const tgSp = ([c, w, i, b, h = 1]) => { const st = i ? `;color:${esc(i)}` : '', k = b ? ' b' : ''; let n = 0, r = '';
  for (const [t, m] of w.matchAll(KEIR)) { const l = [...t].length, x = c + n * h; n += l;
    if (m) r += KEI[m] === 'h' || l === 1 ? `<i class="kei k-${KEI[m].replace(' ', ' k-')}" style="left:${tgU(x)};width:${tgU(l * h)}${st}"></i>` : [...t].map((_, j) => `<i class="kei k-${KEI[m].replace(' ', ' k-')}" style="left:${tgU(x + j * h)};width:${tgU(h)}${st}"></i>`).join('');
    else if (!/[^\x20-\x7e\u3000-\u30ff\u3400-\u9fff\uff01-\uff60]/.test(t)) r += `<span class="t${k}" style="left:${tgU(x)}${st}${IP && h === 1 ? `;transform:scaleX(${tgK().toFixed(3)})` : ''}">${esc(t)}</span>`;
    else r += [...t].map((y, j) => { const q = h * tgK() / tgHaba(y); return y === ' ' ? '' : `<span class="t${k}" style="left:${tgU(x + j * h)}${st}${q < .98 ? `;transform:scale(${Math.max(.62, q).toFixed(2)})` : ''}">${esc(y)}</span>`; }).join(''); }
  return r; };
/* 字の大きさ。横の桁数がちょうど収まる大きさにする (13〜17px) */
const tgOoki = w => Math.max(13, Math.min(17, Math.floor((Math.min(1180, innerWidth * .94) - 60) / w * 2)));
const tgHtml = (l, w) => `<div class="tg" style="--w:${w};width:${tgU(w)}${IP ? '' : `;font-size:${tgOoki(w)}px`}">${l.map(x => `<p>${x.map(tgSp).join('')}</p>`).join('')}</div>`;
/* iPhone は、桁のまま縮めると 80 桁で 9px になって読めず、30 桁では横が余る。ターミナルが桁数で折った行をつなぎ直し、読む字の大きさで、画面の幅に折り返す。
   表・枠・棒は、桁がずれると読めないので桁のまま出し、入らない分はその中だけを横に送る。つなぐのは、次の語が入りきらずに折れた所だけ。コマンドの結果と、いちばん下の状態の行はつながない */
const TNM = /^(?:[❯›>●⏺•·∙∷*✻✶✳✢✽⎿○◉◯☐☑☒□■✓✔✗✘※⏵⏸]+|[-–+]|\d{1,3}[.)])(?= |$)/, TNK = /[│┃]|\S {3,}\S/, TNB = /^[│┃╭╮╰╯┌┐└┘├┤]|[┬┴┼├┤▀-▟]/, TNS = /^[─━╌]{3}/;
const tnMoji = l => { const m = []; let c = 0; for (const [a, w, i, b, h = 1] of l) { for (; c < a; c++) m.push([' ', '', 0]); for (const y of w) { m.push([y === '\u00a0' ? ' ' : y, i, b]); c += h; } } while (m.length && m.at(-1)[0] === ' ') { m.pop(); c--; } const s = Math.max(0, m.findIndex(x => x[0] !== ' ')); return {l, m, s, e:c, t:m.slice(s).map(x => x[0]).join('')}; };
const tnHaba = w => [...w].reduce((n, c) => n + (/[\u1100-\u115f\u2e80-\ua4cf\uac00-\ud7a3\uf900-\ufaff\ufe30-\ufe6f\uff00-\uff60\uffe0-\uffe6]/.test(c) ? 2 : 1), 0);
const tnIro = m => { let r = '', k = null, w = ''; const f = () => { if (w) r += k === '|' ? esc(w) : `<span${k.endsWith('|b') ? ' class="b"' : ''}${k[0] === '|' ? '' : ` style="color:${esc(k.split('|')[0])}"`}>${esc(w)}</span>`; w = ''; }; for (const [y, i, b] of m) { const n = `${i || ''}|${b ? 'b' : ''}`; if (y !== ' ' && n !== k) { f(); k = n; } else k ??= '|'; w += y; } f(); return r; };
function tnHtml(g){
  const G = g.l.map(tnMoji), W = Math.max(g.w * .8, ...G.filter(x => x.t && !TNB.test(x.t) && !TNS.test(x.t)).map(x => x.e)), r = [], AKI = '<p class="g"></p>'; let sen = G.findLastIndex(x => TNS.test(x.t)), p = null, hyo = [], de = false, ko = false;
  if (G.slice(sen + 1).filter(x => x.t).length > 6) sen = -1; const shita = n => sen >= 0 && n > sen;      // 書く欄の下の、状態の行
  const owaru = () => { if (p) r.push(`<p class="${p.c}" style="--h:${Math.min(14, p.h)}">${!p.a ? '' : p.a === '⎿' ? `<i class="kei k-tr" style="--s:${p.s}"></i>` : `<i style="--s:${Math.min(12, p.s)}">${tnIro(p.am)}</i>`}${tnIro(p.m)}</p>`); if (hyo.length) r.push(`<div class="tgk">${tgHtml(hyo.map(x => x.l), Math.max(...hyo.map(x => x.e)))}</div>`); p = null; hyo = []; };
  G.forEach((x, n) => {
    if (!x.t) { owaru(); de = ko = false; if (r.length && r.at(-1) !== AKI) r.push(AKI); return; }
    if (TNS.test(x.t)) { owaru(); de = ko = false; r.push(`<p class="s">${esc(x.t.replace(/^[─━╌]+ ?| ?[─━╌]+$/g, ''))}</p>`); return; }
    if (TNB.test(x.t)) { if (p) owaru(); hyo.push(x); return; }
    const a = TNM.exec(x.t)?.[0] || '', go = /^\S*/.exec(x.t)[0], aki = p ? W - p.e : 0;
    if (p && !a && !de && !shita(n) && !p.k && !TNK.test(x.t) && (p.d ? x.s > p.s : x.s === p.h) && aki <= 1 + tnHaba(go) && !(aki > 1 && /[。．：:！？!?]$/.test(p.t))) {
      /* 語の途中で折れた所は詰め、語の間で折れた所と、日本語と英数字の境は空ける */
      const ei = /[\x21-\x7e]$/.test(p.t) && /^[\x21-\x7e]/.test(x.t) ? /[;,]$/.test(p.t) || tnHaba(/\S*$/.exec(p.t)[0]) + tnHaba(go) <= W - x.s : /[a-z\d]\|[ぁ-ヿ一-鿿]|[ぁ-ヿ一-鿿]\|[a-z\d]/i.test(p.t.at(-1) + '|' + x.t[0]);
      if (aki > 1 || ei) p.m.push([' ', '', 0]); p.m.push(...x.m.slice(x.s)); p.e = x.e; p.t = x.t; p.k = /…$/.test(x.t); return;
    }
    const d = /^(?:[●⏺] +)?[A-Z][\w.]*(?: \w+)?\(/.test(x.t), nk = x.s + a.length, h = a ? nk + (/^ */.exec(x.t.slice(a.length))[0].length || 1) : x.s;
    owaru(); if (a === '⎿') de = true; else if (a && x.s < 2) de = ko = false; ko ||= d;      // de = コマンドの結果の中、ko = コマンドの行の続き
    p = {c:shita(n) ? 'f' : ko || de ? 'd' : 'n', a, am:x.m.slice(x.s, nk), m:x.m.slice(h), s:x.s, h:d ? x.s + 2 : h, e:x.e, t:x.t, d, k:TNK.test(x.t) || /…$/.test(x.t)};
  });
  owaru(); while (r.at(-1) === AKI) r.pop(); return `<div class="tn">${r.join('')}</div>`;
}
const tanHtml = g => IP ? tnHtml(g) : tgHtml(g.l, g.w);
const KAGI = [['up', '↑', '上へ'], ['down', '↓', '下へ'], ['left', '←', '左へ'], ['right', '→', '右へ'], ['enter', 'Enter', '決める'], ['esc', 'Esc', '戻る・閉じる'], ['tab', 'Tab', '次へ'], ['space', 'Space', '付ける・外す']];
const kagiB = ([k, w, s]) => `<button type="button" data-kagi="${k}" aria-label="${s} (${w})"><kbd>${w}</kbd></button>`;
/* 番号のキーは、ターミナルに番号つきの選択肢が出ているときだけ、その文と一緒に出す (tanEraHtml) */
const kagiHtml = id => `<div class="kgi" role="group" aria-label="セッションに送るキー" data-tk="${id}"><span class="ya4">${KAGI.slice(0, 4).map(kagiB).join('')}</span>${KAGI.slice(4).map(kagiB).join('')}</div>`;
/* 休んでいるセッション (手が空いたので、プロセスを止めてある物) は、ターミナルを開いたときに、続きから起動する */
const OKOSI = new Map(), tanOkosu = async id => { const o = OKOSI.get(id); if (Date.now() - (o?.t || 0) < 2e4) return; const n = {t:Date.now(), w:o?.w}; OKOSI.set(id, n); let r; try { r = await okuruS('api/okosu', {s:id}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } n.w = r.ok ? '' : 'セッションを起動できなかった。' + r.w; };
const TANG = new Map(), KAWA = new Map(), OSU = new Map(); let TANT = 0, TANR = false;      // 席 → いちばん新しい画面 / 確認の中身が替わった時刻 / 送っている途中のキー
/* 画面の終わりにある「1. はい 2. いいえ」のような並びを、押せる形で取り出す */
const tanEra = id => { const g = TANG.get(id); if (!g) return []; const l = g.l.map(x => { let w = '', c = 0; x.forEach(([a, t, , , h = 1]) => { w += ' '.repeat(Math.max(0, a - c)) + t; c = a + [...t].length * h; }); return w; }).slice(-26); let r = [], e = false, n = -1; l.forEach((w, i) => { const m = /^[\s│┃|]*([❯›>●◉○])?\s*(\d)[.)]\s+(\S.*?)[\s│┃|]*$/.exec(w); if (!m) return; if (m[2] === '1') { r = []; e = false; } if (+m[2] === r.length + 1) { r.push(m[3]); e ||= !!m[1]; n = i; } });
  /* 選んでいる印か、すぐ下のキーの案内がある物だけ。会話の中の箇条書きは拾わない */
  const a = l.slice(n + 1).filter(w => w.trim()); return a.length < 7 && !a.some(w => /\bto interrupt\b/i.test(w)) && (e || a.some(w => /\b(?:esc|enter|tab|space)\b.*\b(?:to|cancel|confirm|select|navigate)\b|[↑↓←→].*\b(?:navigate|scope|select|move|more lines?)\b/i.test(w))) ? r : []; };
async function tanMawaru(){
  if (TANR) return; clearTimeout(TANT); TANT = 0; const l = [...new Set($$('[data-tan]').map(e => e.dataset.tan))]; if (!l.length) return; TANR = true;
  for (const id of l) { let g; try { g = await totte('api/gamen?s=' + id); } catch { g = null; } if (g?.ne) tanOkosu(id); if (!OSU.has(id)) tanIre(id, g); }
  TANR = false; TANT = setTimeout(tanMawaru, document.hidden ? 4000 : 900);
}
function tanIre(id, g){
  if (g?.ne) { TANG.delete(id); $$(`[data-tan="${id}"]`).forEach(e => irekae(e, `<p class="nai">${esc(OKOSI.get(id)?.w || 'セッションを起動している')}</p>`)); const o = $(`[data-tane="${id}"]`); if (o) irekae(o, ''); return; }
  if (g) { if (TANG.get(id)?.mo !== g.mo || !$(`[data-tan="${id}"] :is(.tg,.tn)`)) KAWA.set(id, Date.now()); TANG.set(id, g); }
  $$(`[data-tan="${id}"]`).forEach(e => { if (!g && !(SK_.has(id) && TANG.has(id))) irekae(e, `<p class="nai">${SK_.get(id)?.utsu ? `確認は ${esc(SK_.get(id).soto)} に出ている。そこで答えるか、「止める」を押して GoalDesk に移す` : SK_.has(id) ? 'ターミナルを読めない。続けて読み直している' : 'このセッションは、もう閉じている'}</p>`); else if (g && irekae(e, tanHtml(g)) && !e._ue) e.scrollTop = 1e6; }); const o = $(`[data-tane="${id}"]`); if (o) irekae(o, tanEraHtml(id));
}
/* ログインの画面が出ているときだけ、ページを開くリンクと、コードを貼る欄を出す */
const loginHtml = id => { const g = TANG.get(id); return (g?.url ? `<a class="op lgi" href="${esc(g.url)}" target="_blank" rel="noopener noreferrer"><b>ログインのページを開く</b></a>` : '') + (g?.moji ? `<form class="lgf" data-moji="${id}"><input name="w" autocomplete="off" autocapitalize="off" spellcheck="false" aria-label="ログインのコード" placeholder="ページに出たコードを貼る"><button class="bt">入れる</button></form>` : ''); };
document.addEventListener('submit', async e => { const id = e.target.dataset?.moji; if (!id) return; e.preventDefault(); const i = e.target.elements.w, w = i.value.trim(), b = $('button', e.target); if (!w || b.disabled) return; b.disabled = true; let r; try { r = await okuruS('api/moji', {s:id, w}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } b.disabled = false; if (r.ok) i.value = ''; S.note = r.ok ? {w:'ログインのコードを入れた'} : {w:esc(r.w), dame:1}; drawNote(); });
const tanEraHtml = id => loginHtml(id) + tanEra(id).map((w, n) => `<button class="op" data-kagi="${n + 1}"><b>${esc(w)}</b></button>`).join('');
const tanFol = z => String(z.cwd || '').replace(/\\/g, '/').replace(/^[A-Z]:\/Users\/[^/]+/i, '~');
/* 初めて使う AI は、確認とログインが済むまで会話が無い。その間は一覧に出ないので、知らせから開き直せるようにする */
const hajimeteDasu = (id, a, n) => { const z = {ai:a, t:n, mo:'初めて使うための確認。済ませると、頼みが始まる', ef:''}, f = () => tanmatsu(id, z); S.note = {w:`${esc(a)} を初めて使うための確認かログインが出ている。済ませると、「${esc(n)}」が始まる`, dame:1, k:'hajimete' + id, suru:['画面を開く', f]}; drawNote(); f(); };
function tanmatsu(id, z = SK_.get(id)){ if (!z) return; zm = null; taba = ''; zoomIre(`<header class="tanh">${ai(z.ai, 18)}<b>${esc(z.t)}</b><span>${esc([z.mo, z.ef && 'effort ' + z.ef].filter(Boolean).join('　'))}</span><span class="sp"></span><button class="bt" data-act="zx" aria-label="閉じる">${IC.x}</button></header><div class="tan" data-tan="${id}" tabindex="0" aria-label="ターミナル。キーボードの矢印・Enter・Esc・数字は、そのままセッションに送られる"><p class="nai">ターミナルを読み込んでいる</p></div><footer class="tanf"><div class="tane tan1" data-tane="${id}" data-tk="${id}"></div>${kagiHtml(id)}</footer>`, id); const t = $('#zoom .tan'); new ResizeObserver(() => { if (!t._ue) t.scrollTop = 1e6; }).observe(t); t.focus(); tanMawaru(); }
/* 押したキーは、見ていた画面の印と一緒に送る。前のキーが済む前と、確認の中身が替わったすぐあとは送らない (2 回押しの 2 回目が、次の確認の答えにならないように)。
   矢印のすぐあとに押したキーだけは 1 つ待たせ、同じ一覧のままなら、動いたあとの画面を見たことにして送る。ni = 続けて 2 回押したときの 2 回目 */
const TSUGIK = new Map(), YAJI = ['up', 'down', 'left', 'right', 'tab'];
async function kagi(id, k, ni){
  const g = TANG.get(id), n0 = 'kagi' + id, iu = w => { noteKesu(n => n.k === n0); if (w) S.note = {w, dame:1, k:n0}; drawNote(); }; if (!g || ni && !YAJI.includes(k)) return;
  if (OSU.has(id)) { if (YAJI.includes(OSU.get(id)) && !TSUGIK.has(id)) TSUGIK.set(id, k); else iu('前のキーを送っている途中なので、いま押したキーは送っていない。画面が変わってから、もう一度押す'); return; }
  if (Date.now() - KAWA.get(id) < 600) { iu('画面が変わったばかりなので、いま押したキーは送っていない。中身を見て、もう一度押す'); return; }
  OSU.set(id, k); const tm = setTimeout(() => { noteKesu(n => n.k === n0); S.note = {w:'押したキーをセッションに送っている', machi:1, k:n0}; drawNote(); }, 700), r = await okuruS('api/kagi', {s:id, k, mi:g.mi, mo:g.mo, tsu:g.tsu || ''}); clearTimeout(tm); OSU.delete(id); const t = TSUGIK.get(id); TSUGIK.delete(id); if (r.g) tanIre(id, r.g); iu(r.ok ? '' : esc(r.w)); if (!t || !r.ok) return;
  if (r.g?.mo === g.mo) kagi(id, t); else iu('画面が変わったので、続けて押したキーは送っていない。中身を見て、もう一度押す');
}
const KEYNA = {ArrowUp:'up', ArrowDown:'down', ArrowLeft:'left', ArrowRight:'right', Enter:'enter', Escape:'esc', Tab:'tab', ' ':'space', Backspace:'backspace'};
document.addEventListener('keydown', e => {
  const t = e.target.closest?.('[data-tan]'); if (t && !e.ctrlKey && !e.metaKey && !e.altKey) { const k = KEYNA[e.key] || (/^[1-9yn]$/.test(e.key) ? e.key : ''); if (k) { e.preventDefault(); e.stopPropagation(); if (!e.repeat) kagi(t.dataset.tan, k); } return; }
  if (!DG.on || e.isComposing) return; const i = e.target.id, l = i === 'dgq' || (i === 'bun' && DG.sura);
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); dgTojiru(); $('#bun').focus(); }
  else if (i === 'dgna' && e.key === 'Enter') { e.preventDefault(); naKaeru(); }
  else if (l && !e.ctrlKey && !e.metaKey && ['ArrowDown', 'ArrowUp', 'Enter', 'Tab'].includes(e.key)) { const n = $$('#dougu .dg'); if (!n.length) return; e.preventDefault(); e.stopPropagation(); const r = getComputedStyle(n[0].parentElement).gridTemplateColumns.split(' ').length; if (e.key === 'Enter' || e.key === 'Tab') dgSuru(n[Math.max(0, DG.n)].dataset.dg); else dgErande(DG.n < 0 ? 0 : DG.n + (e.key === 'ArrowDown' ? r : -r)); }
}, true);
$('#zoom').addEventListener('cancel', e => { if (e.target.querySelector?.('[data-tan]')) e.preventDefault(); });
/* 上へ送って読んでいるか (_ue)。いちばん下にいる間だけ、新しい行に付いていく */
document.addEventListener('scroll', e => { const t = e.target; if (t.dataset?.tan) t._ue = t.scrollHeight - t.scrollTop - t.clientHeight > 40; }, {capture:true, passive:true});
/* ターミナルは暗い画面。開いている間は、iPhone の時計の字が白くなるように theme-color を暗くし、閉じたら元の画面の色に戻す */
if (IP) new MutationObserver(() => { $('meta[name=theme-color]').content = KURO || $('#zoom').matches('[open]:has(>.tan)') ? '#0c1621' : '#ffffff'; }).observe($('#zoom'), {childList:true, attributes:true, attributeFilter:['open']});
document.addEventListener('click', e => { let b; if (e.target.closest('.stt-usage a')) dgTojiru(); else if (b = e.target.closest('[data-dg]')) dgSuru(b.dataset.dg); else if (b = e.target.closest('[data-hi]')) { DG.hi = b.dataset.hi; DG.q = ''; DG.na = false; drawDg(); $(`#dougu [data-hi="${CSS.escape(DG.hi)}"]`)?.focus(); } else if (b = e.target.closest('[data-kagi]')) kagi(b.closest('[data-tk]').dataset.tk, b.dataset.kagi, e.detail > 1); else if (DG.on && e.target.isConnected && !e.target.closest('#dougu,#kaku,#shirase')) dgTojiru(); });
/* 書く欄に打っている途中で候補を押しても、キーボードを閉じない */
$('#dougu').addEventListener('mousedown', e => { if (e.target.closest('[data-dg]') && document.activeElement?.id === 'bun') e.preventDefault(); });
document.addEventListener('input', e => { if (e.target.id === 'dgq') { DG.q = e.target.value; drawDg(); } });
