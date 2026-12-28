/* ---------- ターミナルで開いている承認と選択 ----------
   SHOU = 会話 → {k 's' 承認 / 'e' 選択, q 問い, c 中身, ci 中身の全文の印, s 何のためか, r 注意書き, o [[元の字, キー, 選んでいる, 画面に出す字]], x いくつでも選べる, kire 中身が全部は取れていない, i 中身の印, b 確認の番号, t 開いた秒}。
   本物のサーバーが「確認」(kaku) にするのは、Claude の一部だけ。ターミナルから読み取れた物は、どの CLI でも「確認」に重ね、閉じたら元に戻す */
let SHOU = {}, SHOUJ = '', JUNM = [], SHOUN = new Set();      // SHOUN = 本物のサーバーは「確認」のままだが、ターミナルではもう閉じている会話
const SHOUK = new Map(), SHOUT = new Map();      // 答えたばかりの物 (答える前に取った古いデータが届いても、もう一度出さない) / 会話 → 閉じた時刻
const shouS = k => I[k]?.st0 === 'kaku' && SHOU[I[k].seki]?.k === 's';
/* 届いた分を入れる。描き直しが要るかを返す */
function shouIre(o, n){
  if (!o) return false; SHOUN = new Set(n); SHOUK.forEach(([i, b, t], id) => { if (Date.now() - t > 4000) SHOUK.delete(id); else if (o[id]?.i === i && (o[id].b === b || !b || !o[id].b)) delete o[id]; });
  Object.keys(SHOU).forEach(id => { if (!o[id]) SHOUT.set(id, Date.now()); }); SHOU = o; const j = [...Object.entries(o).map(([id, x]) => [id, x.i, x.b, x.ci, x.t]), ...SHOUN].join(), r = j !== SHOUJ; SHOUJ = j; return r || [...SK_.values()].some(z => z.shou0 && !SHOU[z.id]);
}
/* 閉じたあとも、サーバーの様子は「確認」のままのことがある。8 秒は動いていることにし、それでも変わらなければ、読み取れない確認が開いているとみなして戻す */
function shouKasaneru(){
  for (const z of SK_.values()) { const x = SHOU[z.id], ima = Date.now() - (SHOUT.get(z.id) || 0) < 8000 || SHOUN.has(z.id), moto = () => { z.shou0 ??= {st:z.st, at:z.at, q:z.q, mita:z.mita}; };
    if (x && z.st !== 'toi') { moto(); Object.assign(z, {st:'kaku', at:x.t, q:x.q, mita:false}); }
    else if (ima && (z.shou0 || z).st === 'kaku') { moto(); z.st = 'ugo'; }
    else if (z.shou0) { Object.assign(z, z.shou0); delete z.shou0; } }
}
/* 今回だけ許す物。これだけを塗る */
const SHOU1 = /^(?:Yes|Allow once|Yes, (?:proceed|allow(?: once)?|just this once|I trust this folder|manually approve edits|implement this plan.*))$/;
const shouHtml = z => { const x = SHOU[z.id], f = x.k === 's' ? x.o.findIndex(o => SHOU1.test(o[0])) : -1;
  return `<h2>${esc(x.q)}</h2>${x.s ? `<p class="shs">${esc(x.s)}</p>` : ''}${x.r ? `<p class="shr">${IC.chuui}<span>${esc(x.r)}</span></p>` : ''}<div class="opts">${x.o.map((o, n) => `<button class="op${n === f ? ' fill' : ''}" data-era="${z.id}:${n}" data-i="${esc(x.i)}" data-b="${esc(String(x.b))}" data-c="${esc(x.ci || '')}" title="${esc(o[0])}"${z.yomu ? ' disabled' : ''}><b>${esc(o[3])}</b></button>`).join('')}</div>${z.yomu ? `<p class="miru">${esc(z.soto)} で開いているので、そちらで答える</p>` : ''}`; };
/* 中央に出す、許可する物の中身 */
const shouTab = id => { const q = SHOU[id]?.q || ''; return /コマンド/.test(q) ? 'コマンド' : /書き換え/.test(q) ? '変更' : /読んで/.test(q) ? 'ファイル' : /計画/.test(q) ? '計画' : '中身'; };
const shouNaka = id => { const x = SHOU[id]; if (!x?.c) return '<p class="nai">もう閉じている</p>'; return `<div class="shn">${x.c.split('\n').map(w => `<p${/^\+ /.test(w) ? ' class="ta"' : /^- /.test(w) ? ' class="he"' : ''}>${esc(w) || ' '}</p>`).join('')}</div>${x.kire ? '<p class="miru">ターミナルに出ている分だけ。上が切れている</p>' : ''}`; };
function shouErabu(b){ const [id, n] = b.dataset.era.split(':'), x = SHOU[id]; if (!x || !SK_.has(id) || b.dataset.i !== x.i || b.dataset.b !== String(x.b) || b.dataset.c !== (x.ci || '')) { kawattaN(); return; } SHOUK.set(id, [x.i, x.b, Date.now()]); todokeru(sekiMuki(id, 's-' + id), 'api/erabu', {s:id, i:x.i, b:x.b, c:x.ci || '', n:+n}, null, null); }
/* 押している間に、画面の中身が替わった。答えずに、いまの中身を出す */
const kawattaN = () => { draw(1); S.note = {w:'中身が替わったので、送っていない。いまの中身を見て、もう一度押す', dame:1, k:'kaku'}; drawNote(); };
/* ---------- 答えを待っているセッションの知らせ ----------
   「あなたの番」を見ていない間に増えた分を、下に 1 つだけ出す。見るか、閉じるか、答えが済めば消える。タブの題名には、いつも件数を出す */
const SHOUM = new Set(); let SHOUW = '';
const machiL = () => [...SK_.values()].filter(z => ['toi', 'kaku'].includes(z.st) && !z.mita && !OKURI.has('s-' + z.id));
function shouShirase(){
  const l = machiL(), r = R(), key = z => z.id + (z.toi?.id || SHOU[z.id]?.i || z.at); document.title = `${l.length ? `答え待ち ${l.length} 件・` : ''}GoalDesk`;
  l.forEach(z => { if (r.v === 'ban' && (!IP || !r.a || r.a === 's-' + z.id) || r.v === 'seki' && r.a === z.id) SHOUM.add(key(z)); });
  const n = l.filter(z => !SHOUM.has(key(z))), a = NOTES.find(x => x.k === 'shou'), z = n[0]; if (!z) { SHOUW = ''; if (a) { noteKesu(x => x === a); drawNote(); } return; }
  const w = `「${esc(z.t)}」${n.length > 1 ? `など ${n.length} つ${IP ? '' : 'のセッション'}` : ''}が、${n.every(y => SHOU[y.id]?.k === 's') ? '許可' : '答え'}を待っている`; if (w === SHOUW) { if (!a) n.forEach(y => SHOUM.add(key(y))); return; }
  SHOUW = w; noteKesu(x => x === a); S.note = {w, nokosu:1, ban:1, k:'shou', miru:'ban/s-' + z.id}; drawNote();
}
addEventListener('hashchange', () => setTimeout(shouShirase));
