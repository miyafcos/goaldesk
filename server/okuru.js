/* ---------- 書く欄。いつも同じ場所で、向き先だけが変わる。書いた言葉は、本物のセッションに届く ---------- */
/* AI ごとの、選べるモデルと effort。新しいセッションの初めの値は、それぞれの AI の設定のとおり */
const ERA = {}, AIJUN = ['Claude', 'Codex', 'claude-codex', 'agy', 'Grok'], moL = a => ERA[a]?.mo || [], moMei = (a, mo) => moL(a).find(m => m[0] === mo);
const opt = (l, cur) => l.map(([v, w]) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(w)}</option>`).join('');
/* モデルの選択肢。会社のアイコンを付ける。id を固定するのは、描き直しのたびに HTML が変わって、開いている一覧が閉じるのを防ぐため */
const aiK = (a, id) => ai(a).replace(/agx\d+/g, id), optMo = (l, cur, a) => l.map(([v, w], i) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${aiK(a, 'agxo' + i)}<span>${esc(w)}</span></option>`).join('');
/* mo = 新しいセッションの「AI|モデルの元の名前」。dg = 道具箱で選んだ物 {k:'waza' か 'meirei' か 'hen', n:元の名前, na:画面の名前, s:説明, hen:エージェントの編成}。編成は skill と一緒に付けられる */
const K = {mo:'', ef:'', g:'', atarashi:false, dg:null};
/* 書く前から画面に出ていた質問。書いている間に開いた質問には、知らせてから答えとして送る */
const TOIM = new Set();
/* KAE = 開いている席・閉じた会話で、選び直したモデル。席には少し待ってから伝える (モデルと effort を続けて選んでも、1 回で済むように) */
let KAE = null;
const moIma = m => { if (m?.t === 'seki') { const z = SK_.get(m.id) || SK[m.id]; return KAE?.id === m.id ? [z.ai, KAE.mo, KAE.ef] : [z.ai, z.mid || '', z.ef || '']; } if (m?.t === 'seiri') return sanEra(m.id==='bokan'?'seiri':'kako');
  const [a, mo] = (K.mo || `Claude|${ERA.Claude?.mo0}`).split('|'); return [a, mo, K.ef || moMei(a, mo)?.[2] || '']; };
function moErabu(v, e){
  const m = muki(), [a, mo0, ef0] = moIma(m); if (m?.t === 'seiri') { const [x, y] = v ? v.split('|') : [a, mo0], l = moMei(x, y)?.[3] || []; return sttEraOku(m.id==='bokan'?'seiri':'kako',[x, y, !v ? e : l.includes(ef0) ? ef0 : moMei(x, y)?.[2] || '']); } if (m?.t !== 'seki') { if (v) { K.mo = v; K.ef = ''; } else K.ef = e; return drawKaku(); }
  const mo = v ?? mo0, l = moMei(a, mo), ef = v ? l?.[3].includes(ef0) ? ef0 : l?.[2] || '' : e, z = SK_.get(m.id); clearTimeout(KAE?.tm); const k = KAE = {id:m.id, mo, ef}; drawKaku(); if (!z || z.ne) return;      // 閉じた会話と休止した席は、続きを送るときに一緒に渡す
  const yaru = async () => {
    const na = `「${esc(z.t)}」`; if (z.mid === mo && z.ef === ef) { KAE = null; drawKaku(); return; } S.note = {w:`${na}を ${esc(l?.[1] || mo)}${ef ? '・' + ef : ''} に替えている`, machi:1}; drawNote();
    let r; try { r = await okuruS('api/kaeru', {s:m.id, mo, ef}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; }
    if (KAE !== k) return; KAE = null; S.note = r.ok ? {w:`${na}を ${esc(r.w)}${r.mane ? ' (検査用で、本当には替えていない)' : ''}`} : {w:`${na}のモデルは${r.wakaranai ? '、' : '替わっていない。'}${esc(r.w)}`, dame:1, ...kakiNote(m.id, r, '替える', () => { KAE = k; drawKaku(); yaru(); })}; drawNote(); drawKaku();
  }; k.tm = setTimeout(yaru, 1100);
}
const gid = () => { const a = SAKI[R().a] || R().a; return TOKU.includes(a) ? a : GN[a] && !GN[a].log ? a : gid0(); }, gid0 = () => IP ? '' : G[0]?.id || '', cur = () => { const r = R(); if (r.v === 'goal' && I[r.b]) return r.b; if (['seki', 'kaiwa'].includes(r.v)) return I['s-' + r.a] ? 's-' + r.a : ''; return JUN.includes(r.a) || okuK(r.a) ? r.a : IP ? '' : JUN[0]; };
const sekiMuki = (id, k) => { const z = SK_.get(id), u = z && ugoki(z), ta = $('#zoom').open && $('#zoom>.tan') && (IP ? '選択肢で' : '上の選択肢で'); return {t:'seki', id, k, w:z?.t || SK[id]?.t || '', na:'このセッションに', p1:z?.yomu ? 'ここからは送れない' : z?.st === 'kaku' ? (ta || '「決める」から') + '答える' : '', ph:z?.yomu ? `${z.soto} で開いている。ここからは送れない` : z?.utsu ? sagyou(z) || z.st === 'kaku' ? '元のターミナルで作業中。終わると、ここから送れる' : '送ると、GoalDesk に移して続ける。元のターミナルの方は終わり、そこに書きかけた字は消える' : z ? ['tome', 'kire'].includes(z.st) ? '続きを書くと、また動き出す' : z.st === 'hima' ? '頼むことを書く。このセッションで始まる' : z.st === 'kaku' ? 'AI が確認を求めている。先に、' + (ta ? ta + '答える' : IP ? '「決める」から答える' : '右のボタンで答える') : u ? (IP && !GD_LAYOUT.tablet ? '追加の指示を書く。作業は止まらない' : '途中で伝えることを書く。作業は止まらない') : z.st === 'toi' ? z.toi.q.length > 1 ? `質問には、${ta || (IP ? '「答える」から' : '右の選択肢で')}答える` : 'ほかの答えを書く' : '答えを書く' : '続きを書くと、この会話がまた動き出す'}; };
const muki0 = () => {
  const r = R(), k = cur(); if (K.atarashi || okiku) return null; if (ZS && $('#zoom').open) return {...sekiMuki(ZS), p1:'伝えることを書く', ph:`「${SK_.get(ZS)?.t || SK[ZS]?.t || ''}」に伝えることを書く`};
  const sr = seiriMuki(); if (sr) return sr;
  if ((r.v === 'ban' && k) || (r.v === 'goal' && I[r.b])) { const x = I[k]; if (x.seki) return sekiMuki(x.seki, k); const i = kaiwaOf(k); if (i) return {...sekiMuki(i, k), w:x.name}; return {t:'goal', id:x.g, k, w:x.name, na:'このゴールで', ph:'この成果物について頼むことを書く。新しいセッションが始まる'}; }
  const tm = !IP && r.v === 'goal' && taskMuki(); if (tm) return tm;
  if (r.v === 'goal' && !TOKU.includes(r.a) && gid() && tkHa()) return {t:'goal', id:gid(), w:short(gid()), na:'このタスクで', ph:'このタスクに頼むことを書く。新しいセッションが始まる', phs:'このタスクに頼む'};
  if (r.v === 'goal' && !TOKU.includes(r.a) && gid()) return {t:'goal', id:gid(), w:short(gid()), na:'このゴールで', ph:'このゴールに頼むことを書く。新しいセッションが始まる'};
  if (r.v === 'kaiwa' && SK[r.a]) return SK[r.a].kako ? kakoMuki(SK[r.a]) : sekiMuki(r.a);
  if (r.v === 'seki' && SK_.get(r.a)) return sekiMuki(r.a);
  return null;
};
/* ターミナルを開いている間は、後ろの画面が替わっても、題に出ているセッションに送る。途中で閉じたら、その会話の続きとして頼む */
const muki = () => { const m = muki0(), t = !K.atarashi && $('#zoom').open && $('#zoom>.tan')?.dataset.tan; return t && m?.id !== t ? !SK_.has(t) && !SK[t] ? null : sekiMuki(t, JUN.includes('s-' + t) ? 's-' + t : undefined) : m; };
function drawKaku(){
  /* 画面を移らずに宛先が替わった (一覧が届いた・ゴールを戻した)。書きかけは、書いたときの宛先に残す。控えを欄に戻す前に書き始めた文だけは、まだ宛先が出ていないので、いまの宛先に連れていく */
  if (mkey() !== MK) { const a = MK, x = kakiIma(); MK = mkey(); if (MODOTTA || a !== 'new' || K.atarashi || !kakiAru(x) || kakiAru(SHITA[MK])) { SHITA[a] = x; kaku1(...(SHITA[MK] || [''])); } }
  const m = muki(), t = $('#bun').value.trim(), f = $('#kaku'), sr = m?.t === 'seiri', shin = !m || m.t === 'goal'; f.dataset.m = m ? m.t : 'new'; PH = m ? m.ph : '頼むことを書く。新しいセッションが始まる'; PHS = !m ? '頼むことを書く' : sr ? m.phs : m.kako ? '続きを書く' : m.t === 'goal' ? m.phs || 'このゴールに頼む' : (z => !z || ['tome', 'kire'].includes(z.st) ? '続きを書く' : z.st === 'hima' ? '頼むことを書く' : sagyou(z) ? (IP && !GD_LAYOUT.tablet ? '追加で伝える' : '途中で伝える') : '答えを書く')(SK_.get(m.id));
  const mt = m || (K.atarashi ? (K.atarashi = false, x => (K.atarashi = true, x))(muki()) : null);
  irekae($('#muki'), mt ? `<div class="sg mini" role="group" aria-label="どこに書くか"><button type="button" data-act="modosu" aria-pressed="${!!m}">${mt.na}</button><button type="button" data-act="atarashi" aria-pressed="${!m}">${mt.t === 'goal' && !mt.kako ? 'ゴールを決めずに' : mt.t === 'seiri' ? '新しく頼む' : '新しいセッションに'}</button></div>` : '');
  const [a, mo, ef] = moIma(m), z = m && SK_.get(m.id), l = moMei(a, mo), aku = !shin && !sr, tm = aku && ['toi', 'kaku'].includes(z?.st) ? ' disabled title="質問か確認に答えると、替えられる"' : '', efs = l ? l[3] : ef ? [ef] : [], efk = JSON.stringify([efs, ef]);
  irekae($('#kopt'), `${m ? '' : `<select id="kg" aria-label="ゴール"><option value="">ゴールなし</option>${opt(G.map(g => [g.id, short(g.id)]), K.g)}</select>`}<span class="as">${aiK(a, 'agxk')}<select id="km" aria-label="AI とモデル"${tm}>${aku ? optMo([...(l ? [] : [[mo, z?.mo || SK[m.id]?.mo || '既定']]), ...moL(a)], mo, a) : (sr ? ['Claude', 'Codex'] : AIJUN).filter(x => ERA[x] && (!K.dg?.hen || x === 'Claude')).map(x => `<optgroup label="${x}">${optMo(moL(x).map(y => [`${x}|${y[0]}`, y[1]]), `${a}|${mo}`, x)}</optgroup>`).join('')}</select></span>${efs.length ? `<label class="ef">effort<select id="kq" aria-label="effort"${tm}>${opt([...(efs.includes(ef) ? [] : [['', '既定']]), ...efs.map(e => [e, e])], ef)}</select></label>` : ''}`);
  irekae($('#fuda'), (sr ? seiriF(m) : '') + (K.dg && K.dg.k !== 'hen' ? `<span class="fd">${IC.hako}<b>${esc(K.dg.na)}</b><button type="button" data-act="dghazusu" aria-label="${esc(K.dg.na)} を使うのをやめる">${IC.x}</button></span>` : '') + (K.dg?.hen ? `<span class="fd"><button type="button" class="fdn" data-act="henmiru" aria-label="編成「${esc(K.dg.hen.n)}」の中身を開く">${IC.hen}${esc(K.dg.hen.n)}</button><button type="button" data-act="henhazusu" aria-label="編成「${esc(K.dg.hen.n)}」を使うのをやめる">${IC.x}</button></span>` : '')); if (K.dg) PH = PHS = K.dg.s || '頼むことを書く'; PH1 = !K.dg && m?.p1 || PH.split('。')[0];
  if (z?.st === 'toi' && !t && !K.dg) TOIM.add(z.toi.id); NOKO ||= setTimeout(shitaNokosu, 400);
  const w = K.dg?.k === 'meirei' ? '聞く' : sr ? '案を作る' : shin ? '頼む' : z?.st === 'toi' ? 'この文で答える' : m.k && S.pins.length ? '赤字を返す' : '送る'; $('#okuru').classList.toggle('on', !!t || K.dg?.k === 'waza' || !!S.ten.length); $('#okuru').setAttribute('aria-label', w); tatamu(); irekae($('#nani'), t || K.dg || S.ten.length ? `${w}<kbd>Ctrl+Enter</kbd>` : ''); drawDg();
}
let PH = '', PH1 = '', PHS = '';                                       // 案内の文、その 1 文だけの版、iPhone で欄を閉じている間の短い文
/* iPhone と、書く欄の中にボタンがある PC では、案内の文を 1 行に収める。字の大きさと画面の幅で入る長さが変わるので、欄の幅を測り、入る物のうち前にある文を出す */
const HAKARU = document.createElement('canvas').getContext('2d'), hitogyou = l => { const b = $('#bun'), s = getComputedStyle(b), w = b.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - 4; HAKARU.font = s.font; return l.find(x => HAKARU.measureText(x).width <= w) ?? l.reduce((a, x) => x.length < a.length ? x : a, l[0] || ''); };
const tatamu = () => { const f = $('#kaku'); f.classList.toggle('ake', !IP || DG.on || !!K.dg || !!S.ten.length || !!$('#bun').value.trim() || (f.contains(document.activeElement) && !document.activeElement.closest('#kimeb,#hazu,#saitei'))); if (IP) ktDraw(); else hazuDraw(); saiteiKaku(); const phone = IP && !GD_LAYOUT.tablet;
  const hint = phone ? [PHS, ...({ '続きを書く':['続ける'], '頼むことを書く':['頼む'], '追加で伝える':['伝える'], '答えを書く':['答える'] }[PHS] || [])] : [PHS];
  $('#bun').placeholder = S.shusei ? (phone ? hitogyou(['直したい所をタップ', '場所をタップ', '裁定中']) : '直したい所を押すと、番号が付く') : !IP ? $('#hazu').firstChild ? hitogyou([PH, PH1, PHS].filter(Boolean)) : PH : hitogyou(!f.classList.contains('ake') || document.body.classList.contains('kb1') ? hint : [PH, PH1, ...hint]); nobiru(); document.body.style.setProperty('--kh', Math.min(IP ? 330 : innerHeight * .62, $('#shita').offsetHeight) + 30 + 'px'); };
const nobiru = () => { const b = $('#bun'); b.style.height = 'auto'; b.style.height = Math.min(220, b.scrollHeight) + 'px'; };
/* 書きかけ [文, 赤字, 道具]。宛先ごとに分けて残す */
const kaku1 = (t, pins = [], dg = null, ten = []) => { $('#bun').value = t; S.pins = pins; K.dg = dg; S.ten = ten; nobiru(); paintPins(); drawTenpu(); }, kakiIma = () => [$('#bun').value, S.pins, K.dg, S.ten];
/* 宛先が替わる操作の前後で、書きかけを宛先ごとに入れ替える */
const kakiKae = f => { const a = MK, x = kakiIma(); f(); const b = mkey(); if (a !== b) { SHITA[a] = x; MK = b; kaku1(...(SHITA[b] || [''])); } drawKaku(); };
/* 「このセッションに」「新しいセッションに」を押した。書いた文は、移る先に書きかけが無ければ連れていく。あれば、それぞれの書きかけを出す */
const kakiAru = x => !!x && (!!x[0].trim() || !!x[1]?.length || !!x[2] || !!x[3]?.length), muki2 = on => { const a = MK, x = kakiIma(); K.atarashi = on; const b = mkey(); if (a !== b && kakiAru(x) && !kakiAru(SHITA[b])) { delete SHITA[a]; MK = b; } drawKaku(); $('#bun').focus(); };
const MARU = n => String.fromCodePoint(0x2460 + n);
/* 題を縮めるのは、従来も切っていた最後の「を」の後ろが、短い頼みだけの時。 */
const NAZUKE_O = /^ ?(?:[0-9０-９]+ ?[一-龠]{1,2} ?)?(?:(?:[一-龠]{2,5})?(?:し(?:て|といて)|する)|直して|作って|作る|作成|直す|直しといて|作っといて|書いて|送って|教えて|調べて|確かめて|見直して|見て|まとめて|整理|修正|確認|更新|チェック|お願い)(?:おいて)?(?:(?:ください|下さい|ほしい(?:です)?|欲しい(?:です)?|します)(?: [^を]*)?)?[ね!！]*$/;
const nazuke = t => {
  const s = t.trim().split(/[。\n]/)[0].replace(/\s+/g, ' '), k = s.lastIndexOf('を');
  const n = k > 3 && !/(?:ください|下さい|お願いします) .*を/.test(s) && NAZUKE_O.test(s.slice(k + 1)) ? s.slice(0, k) : s;
  return [...n].length > 30 ? [...n].slice(0, 29).join('') + '…' : n;
};

/* ---------- 送る。押したらすぐに送る。送れたことは会話と左の欄で分かるので、知らせも「取り消す」も出さない。止めたいときは tomeru。
   ato5 だけは、5 秒待ってからする。圧縮・クリア・ログアウト・セッションを閉じる、のように、してしまうと戻せない物に使う ---------- */
let MACHI = null, YOMINAOSU = false; const MATSU5 = 5000;      // YOMINAOSU = サーバーが起動し直したので、画面を読み直している
/* o = 控えに残す物 {mk:宛先, x:書いた言葉, na:相手の名前, k, w:送る前に画面が閉じたときの知らせ} */
function ato5(w, suru, modosu, o){
  MACHI?.ima(); const sumi = () => { clearTimeout(x.tm); if (MACHI === x) MACHI = null; noteKesu(n => n === x.n); }, x = {t:Date.now(), o, n:{w, machi:1, made:Date.now() + MATSU5, undo(){ sumi(); modosu(); }}, ima(){ sumi(); drawNote(); suru(); }};
  x.tm = setTimeout(x.ima, MATSU5); MACHI = x; S.note = x.n; drawNote(); ato(); shitaNokosu();
}
let ATOT = 0; const ato = () => { clearTimeout(ATOT); const l = $$('[data-ato]'); l.forEach(b => { b.textContent = Math.max(1, Math.ceil((b.dataset.ato - Date.now()) / 1000)) + '秒'; }); if (l.length) ATOT = setTimeout(ato, 250); };
/* 送っている間と、送り終えたときの文。画面には出さず、読み上げ用に残す */
function okuriNote(w){ const n = {w, machi:1, shizu:1}; S.note = n; drawNote(); return n; }
/* なかなか届かない文があって、会話の中に出ていない (ほかの画面を見ている) ときだけ、続けて送っていることを出す。届くか、届かないと決まれば消える。新しいセッションを開くのは、ふだんでも 1 分かかることがある */
function okureShirase(){
  const l = [...OKUTTERU].filter(([b, x]) => Date.now() - x.t > (x.p === 'api/tanomu' ? 9e4 : 15e3) && !$(`[data-oku="${b}"]`)).map(([, x]) => x), mae = NOTES.find(n => n.okure), na = [...new Set(l.map(x => x.na))].join('と');
  const w = !na ? '' : AYA ? `mycmux の画面が応答していない。${na}には、戻りしだい送る` : `${na}にまだ届いていない。届くまで続けて送る`;
  if (w === (mae?.w || '')) return; noteKesu(n => n === mae); if (w) S.note = {w, machi:1, okure:1}; drawNote();
}
const okuriSumi = (n, m) => { Object.assign(n, {machi:0}, m); if (!NOTES.includes(n)) S.note = n; };
/* 始めた物を取り消す。使うのは、整理の案から始めたとき (taskosu.js) だけ。tojiru = この送信で開いたセッションなので閉じる。modosu = 書いた文を欄に戻す (選択肢の答えは戻せないので無い) */
/* 始めた直後は、サーバーがまだそのセッションを知らず、開いたままなのに「もう閉じている」と返す。本当に閉じるまで続ける */
async function tojiKiru(id){ let r; for (let i = 0; i < 25; i++) { r = await okuruS('api/tojiru', {s:id}); if (r.w !== 'もう閉じている') return r; await new Promise(ok => setTimeout(ok, 1000)); } return {ok:false, w:'開いた直後で、閉じられなかった。左に出たら、開いて閉じる'}; }
/* 送った文を止める。答え始める前に止めると、文がセッションの入力欄に戻り、サーバーは「止まらなかった」と返す。欄にあるのが送った文なら、止まっているので、欄から消す。
   印を付けずに arau を呼ぶと、消さずに、いまの書きかけと印が返る。
   送った直後は、サーバーが作業の始まりをまだ見ておらず、Esc が 1 回足りずに止まらない。動き出したのを見てから止め、まだ動いていれば、もう 1 回だけ止める */
async function tomeKiru(id, w, mou = 0, modosu = ''){
  const ugoku = () => { const z = SK_.get(id); return (z && sagyou(z)) || MITO.some(x => x.s === id && x.st === 'iku' && x.wa); }; /* 自動でやり直している間は、動き出すのを待たずに止める */ for (let i = 0; i < 16 && !ugoku(); i++) await new Promise(ok => setTimeout(ok, 250));
  const r = await okuruS('api/tomeru', {s:id, modosu, ...(modosu ? {modosuw:w} : {})}); if (!w || r.mane || r.ok && r.w !== 'ちょうど終わった所だった') return r; const c = await okuruS('api/arau', {s:id, mi:'.'}), f = s => s.replace(/\s+/g, ''), t = f((c.w || '').match(/いまは「([\s\S]*)」/)?.[1] || '').replace(/…$/, '');
  return c.ka && t && (f(w).startsWith(t) || t.includes('(貼り付けた長い文)')) ? okuruS('api/arau', {s:id, mi:c.ka, modosu}) : !r.ok && c.ok && !mou && ugoku() ? tomeKiru(id, w, 1, modosu) : r;
}
async function torikesu(id, tojiru, na, modosu, w){
  const n = S.note = {w:modosu ? '取り消している' : `${na}を止めている`, machi:1}; drawNote(); const r = await (tojiru ? tojiKiru(id) : tomeKiru(id, w)); noteKesu(x => x === n);
  if (!r.ok) S.note = {w:`${na}${modosu ? 'への送信を取り消せなかった' : 'を止められなかった'}。${esc(r.w)}`, dame:1, k:id, miru:'seki/' + id, ...(tojiru ? {} : kakiNote(id, r, '止める', () => tomeru(id)))};
  else if (r.w === 'ちょうど終わった所だった') S.note = {w:`${na}は、もう作業を終えていたので、取り消せなかった`, miru:'seki/' + id};
  else { if (tojiru) { TOJITA.set(id, Date.now()); SK_.delete(id); const i = SE.findIndex(x => x.id === id); if (i >= 0) SE.splice(i, 1); junKumu(); drawIma(); } modosu?.(); S.note = {w:modosu ? '取り消した' : `${na}を止めた。答えは届いているので、直すときは下の欄に書く`}; }
  drawNote(); shitaNokosu();
}
/* localStorage は、ブラウザが数秒から 1 分おきにしかディスクへ書かない。急に落ちたときのために、すぐ書かれる IndexedDB にも同じ物を残し、新しい方から戻す */
const SDB = new Promise(ok => { try { const r = indexedDB.open('shita'); r.onupgradeneeded = () => r.result.createObjectStore('s'); r.onsuccess = () => ok(r.result); r.onerror = () => ok(); } catch { ok(); } });
const sdb = (mode, f) => (mode === 'readonly' ? Promise.race([SDB, new Promise(ok => setTimeout(ok, 5e3))]) : SDB).then(d => d && new Promise(ok => { const r = f(d.transaction('s', mode).objectStore('s')); r.onsuccess = () => ok(r.result); r.onerror = () => ok(); })).catch(() => {});
/* 書きかけは、書いている間もこのブラウザに控えておき、画面や PC が急に落ちても、次に開いたときに欄へ戻す。タブごとに分けて残す (TABU)。
   s = 書きかけ、m = 送る前の 5 秒を待っている物、o = 送っている途中の物 (開き直したあとで、同じ番号で頼み直す)、n・f = 直せなかった字と、保存で知らせておくこと、d = 失敗の知らせ (欄の使い方を伝えるだけの物は除く)、x = 欄に戻した文 (MIX) */
let TABU = '', NOKO = 0, NOKOS = '', MODOTTA = false;      // MODOTTA = 控えを欄に戻し終えた
function shitaNokosu(){
  clearTimeout(NOKO); NOKO = 0; SHITA[MK] = kakiIma(); if (!TABU) return;
  const l = [Object.entries(SHITA).map(([k, [t, p, d, e]]) => [k, [t, p, d, (e || []).filter(x => x.p)]]).filter(([, x]) => x[0].trim() || x[2] || x[3].length), MACHI?.o ? [MACHI.o] : [], [...OKUTTERU], [...NOTES.flatMap(n => n.l || []), ...naoMada()], NOTES.flatMap(n => n.f || []), NOTES.filter(n => n.dame && !n.l && !/^ka(ku|gi)/.test(n.k)).map(({w, k, miru, mi}) => ({w, k, miru, mi})), [...MIX].map(([b, {x:[t, p, d, e], ...y}]) => [b, {...y, x:[t, p, d, (e || []).filter(z => z.p)]}])], j = JSON.stringify(Object.fromEntries(['s', 'm', 'o', 'n', 'f', 'd', 'x'].map((k, i) => [k, l[i]])));
  if (j === NOKOS || !NOKOS && !l.some(x => x.length)) return; NOKOS = j; const k = 'shita:' + TABU, w = `{"t":${Date.now()},${j.slice(1)}`;
  sdb('readwrite', s => s.put(w, k)); try { localStorage.setItem(k, w); } catch { /* 残せない設定のブラウザ */ }
}
/* 画面が裏に回ると、iPhone は止まり、そのまま閉じられることがある。待っている物はすぐに送る */
const kakureru = () => { if (!YOMINAOSU) MACHI?.ima(); shitaNokosu(); };
/* 開き直しの途中は、名前のロックが一瞬空く。閉じたタブと取り違えないように、離れた時刻を残す (ato:) */
addEventListener('pagehide', () => { kakureru(); try { if (TABU && localStorage.getItem('shita:' + TABU)) localStorage.setItem('ato:' + TABU, Date.now()); } catch { /* 残せない設定のブラウザ */ } }); document.addEventListener('visibilitychange', () => { if (document.hidden) kakureru(); });
/* 閉じたタブの控えを、名前のロックが空いているかで見分けて引き取る。開いているほかのタブの物には触らない。自分のタブを開き直したときは、前の画面のロックが外れるのを 3 秒まで待つ (複製したタブなら外れないので、新しい名前にする) */
async function hirou(mou){
  const r = [], jou = (k, f) => navigator.locks.request(k, {ifAvailable:true}, f), toru = (k, o = {ifAvailable:true}) => new Promise(ok => { navigator.locks.request(k, o, l => { ok(!!l); return l && new Promise(() => {}); }).catch(() => ok(false)); }), db = new Map(), yomu = k => { let o; for (const w of [localStorage.getItem(k), db.get(k)]) try { const p = JSON.parse(w); if (p?.s && !(o?.t > p.t)) o = p; } catch { /* 壊れた控え */ } if (o) r.push([k, o]); };
  try {
    let t = TABU; if (mou) { if (!t) return r; } else { t = sessionStorage.getItem('tabu'); if (!t || !await toru('shita:' + t, {signal:AbortSignal.timeout(3e3)})) { t = crypto.randomUUID(); await toru('shita:' + t); } sessionStorage.setItem('tabu', t); }
    const [ks, vs] = await Promise.all(['getAllKeys', 'getAll'].map(f => sdb('readonly', s => s[f]()))); ks?.forEach((k, i) => db.set(k, vs?.[i])); if (!mou) { yomu('shita:' + t); localStorage.removeItem('ato:' + t); }
    for (const k of new Set([...Object.keys(localStorage).filter(k => k.startsWith('shita:')), ...db.keys()])) { if (k === 'shita:' + t) continue; const a = IP ? 0 : localStorage.getItem('ato:' + k.slice(6)) - Date.now() + 4e3; if (a > 0) setTimeout(shitaModosu, a + 50, 1); else await jou(k, l => { if (l) yomu(k); }); }      // 離れて 4 秒たたない物は、開き直しの途中かもしれないので、4 秒たってから見る
    TABU = t;
  } catch { /* 残せない設定のブラウザ */ }
  return r;
}
async function shitaModosu(mou){
  const l = await hirou(mou); MODOTTA = true; if (!mou) for (const t of [2e3, 6e3, 15e3]) setTimeout(shitaModosu, t, 1); if (!l.length) return; const [m, n, f, d] = ['m', 'n', 'f', 'd'].map(k => l.flatMap(([, s]) => s[k] || []));      // 閉じたばかりのタブは、まだ名前のロックを持っていることがあるので、2 秒後・6 秒後・15 秒後にもう一度見る
  l.forEach(([, s]) => { s.s.forEach(([k, x]) => kakiModosu(k, x)); s.o.forEach(([ban, x]) => OKUTTERU.set(ban, x)); }); m.forEach(o => kakiModosu(o.mk, o.x)); if (n.length) naoDame(n); if (f.length) fukiDasu(f); d.forEach(x => { S.note = {...x, dame:1}; }); if (d.length) drawNote();
  m.forEach(o => { S.note = {w:o.w || `${o.na}に送る前に、画面が閉じた。まだ送っていない${o.x ? '。書いた文は、欄に戻してある' : ''}`, dame:1, k:o.k}; }); if (m.length) drawNote();
  const mix = new Map(l.flatMap(([, s]) => s.x || [])); mix.forEach((y, b) => MIX.set(b, y));
  new Set([...mix.keys(), ...d.map(n => n.mi).filter(Boolean)]).forEach(async b => { const r = await kekka(b, 0); if (r.ok || r.keshita) { miHazusu(b); drawNote(); shitaNokosu(); } });      // 閉じている間に、届いたと分かったか、ほかの端末で送り直した・消した
  shitaNokosu(); l.forEach(([k]) => { if (k !== 'shita:' + TABU) { localStorage.removeItem(k); localStorage.removeItem('ato:' + k.slice(6)); sdb('readwrite', s => s.delete(k)); } });
  l.flatMap(([, s]) => s.o).forEach(async ([ban, x]) => { const nt = okuriNote(`${x.na}に送っている`), r = await (x.p ? okuruS(x.p, x.o, ban, x.t) : kekka(ban, 0)); OKUTTERU.delete(ban); if (r.ok) okuriSumi(nt, {w:`${x.na}に届いた`}); else { noteKesu(y => y === nt); if (!r.keshita) kakiModosu(x.mk, x.x); if (!r.yame) { miDame(ban, x.k, x.mk, x.x); S.note = {w:todokanai(x.na, r), dame:1, k:x.k, mi:ban}; } } drawNote(); shitaNokosu(); });
}
/* 届かなかった文を、書く欄に戻す。もう次の文を書いていれば、その上に足す (赤字の番号は、続きに振り直す)。文が同じでも、あとから足した画像・赤字・skill は残す。
   列は写して返す (送った物の控えと同じ列を使うと、欄に戻したあとで足した画像が、控えの方にも入る) */
const awaseKaki = ([t, p, d, e = []], [t2 = '', p2 = [], d2, e2 = []] = []) => !t2.trim() && !d2 && !e2.length || t2.trim() === t.trim() ? [t, [...(p.length ? p : p2)], d || d2 || null, [...e, ...e2.filter(x => !e.some(y => y === x || y.p && y.p === x.p))]] : [`${t}\n\n${[...t2].map(c => { const n = c.codePointAt(0) - 0x2460; return p2[n] ? MARU(n + p.length) : c; }).join('')}`, [...p, ...p2], d || d2 || null, [...e, ...e2]];
function kakiModosu(mk, x){ if (!x) return; if (MK === mk) { kaku1(...awaseKaki(x, kakiIma())); drawKaku(); } else SHITA[mk] = awaseKaki(x, SHITA[mk]); }
/* 届かなかった文を、この端末の欄に戻した。会話の中に出る控え (MITO) と結び付けておく */
const miDame = (ban, i, mk, x) => { noteKesu(n => n.mi === ban); if (x) MIX.set(ban, {i, mk, x}); };
/* 欄に戻した文を送り直すときに、前の控えの番号を付ける。サーバーは、前の控えを新しい物に替える */
const miKawari = i => { const l = [...MIX].filter(([, x]) => x.i === i).map(([b]) => b); l.forEach(b => MIX.delete(b)); return l.length ? {kawari:l} : {}; };
/* 会話の中の「もう一度送る」。欄に同じ文が戻してあれば、取り除く */
async function miOkuru(ban){
  const x = MITO.find(y => y.ban === ban), y = MIX.get(ban); if (!x) return; MIX.delete(ban); if (y) kakiNuku(y.mk, y.x); else if (x.s && muki()?.id === x.s && kakiIma()[0].trim() === x.w.replace(HARI, '').trim()) { kaku1(''); drawKaku(); }
  MITO = MITO.filter(y => y !== x); MIJ = ''; noteKesu(n => n.mi === ban); drawNote();
  if (x.s) { todokeru(sekiMuki(x.s, JUN.includes('s-' + x.s) ? 's-' + x.s : undefined), 'api/okuru', {s:x.s, mata:ban}, x.w.replace(HARI, '').trim(), null); return; }
  const n = okuriNote(`「${esc(x.n)}」のセッションを始めている`), r = await okuruS('api/okuru', {mata:ban}); if (r.ok) okuriSumi(n, {w:`「${esc(x.n)}」が動き出した`, miru:r.id ? 'seki/' + r.id : ''}); else noteKesu(z => z === n); drawNote(); isoguMi();      // だめだったときは、新しい控えが届いて知らせが出る
}
document.addEventListener('click', e => { const a = e.target.closest('[data-mio]'), b = e.target.closest('[data-mik]')?.dataset.mik; if (a) { a.disabled = true; miOkuru(a.dataset.mio); } else if (b) { MIX.delete(b); MITO = MITO.filter(x => x.ban !== b); MIJ = ''; noteKesu(n => n.mi === b); drawNote(); draw(1); okuruS('api/mitodoke', {ban0:b}).finally(isoguMi); } });
const todokanai = (na, r) => r.wakaranai ? `${na}に届いたかが分からない。${esc(r.w)}。セッションを見て、届いていなければ、もう一度送る。書いた文は、欄に戻してある` : `${na}に届かなかった。${esc(r.w)}。書いた文は、欄に戻してある`;
/* セッションの入力欄に書きかけが残っていて断られた (r.ka = 書きかけの印)。知らせに、それを消してから続けるボタンを足す。dou = 続けること、f = その処理 */
const kakiNote = (id, r, dou, f) => r.ka && !(SK_.get(id)?.soto && !SK_.get(id).ji) ? {suru:[`書きかけを消して${dou}`, async () => {
  const na = `「${esc(SK_.get(id)?.t || '')}」`; S.note = {w:`${na}の書きかけを消している`, machi:1}; drawNote(); const c = await okuruS('api/arau', {s:id, mi:r.ka}); S.note = null;
  if (c.ok) f(); else S.note = {w:`${na}の書きかけを消していない。${esc(c.w)}`, dame:1, k:id, ...kakiNote(id, c, dou, f)}; drawNote();
}]} : {};
/* 欄に戻した文を、書き直していなければ、もう一度取り出す */
const kakiNuku = (mk, x) => { if (!x) return true; const f = ([t = '', p, d, e]) => JSON.stringify([t.trim(), p?.length || 0, d?.n || '', (e || []).map(y => y.p)]); if (f(MK === mk ? kakiIma() : SHITA[mk] || []) !== f(x)) return false; if (MK === mk) { kaku1(''); drawKaku(); } else delete SHITA[mk]; return true; };
/* 送った文が見えるように、会話のいちばん下へ送る。画面に触ったら、そこで止める */
function okuSue(){ const f = () => { const h = kwHako(); if (h && $('.me.oku') && !KWSAWA) h.scrollTop = 1e9; }; KWSAWA = false; f(); [80, 400].forEach(t => setTimeout(f, t)); }
function okuHikae(m, w, x){
  if (w) OKUBUN.set(m.id, {ban:crypto.randomUUID(), x, w:x ? x[0] || w : w, m:x?.[3]?.length || 0, n:SK[m.id]?.say?.length || 0, t:Date.now()});
}
/* 送る直前に呼ぶ。返す関数を、送ったあとに呼ぶと、会話を開いたまま、カードが「要確認」の列から「稼働中」の列へ動く */
function utsuriMae(m, z, w, x){
  okuHikae(m, w, x); const ban = R().v === 'ban', tk = ban ? R().a === m.k && m.k : !IP && R().v === 'seki' && R().a === m.id && JUN.includes('s-' + m.id) && 's-' + m.id; if (!tk) return null;      // PC は、ゴールの画面から開いた要確認の会話 (#seki/) でも、同じように動かす
  const e = $(`.ki [data-f="r-${CSS.escape(tk)}"] .cb`), a = e?.getBoundingClientRect(), f = a && e.cloneNode(true); if (ban) OKUK = tk;
  return () => {
    if (z && !SE.includes(z)) SE.push(z); drawIma(); draw(1); const b = $('.se.mite'); b?.getAnimations().forEach(a => a.finish()); okuSue(); if (w) nbMiseru(m.id); let s = b?.querySelector('.sc')?.getBoundingClientRect(); if (!f || !a.width || !ugokuka()) return; if (!IP && !s?.width) { s = hdKazuE('ima')?.getBoundingClientRect(); if (s) tobasu(f, a, s, .2); return; } if (!s?.width) return;      // 稼働中の一覧を出していないときは、見出しの件数へ動かす
    b.animate([{opacity:0, offset:0}, {opacity:0, offset:.6}, {opacity:1, offset:1}], 640); tobasu(f, a, s, (s.width / a.width).toFixed(3));
  };
}
/* 決めたあとは、並びの同じ場所に来る次の 1 件へ。ゴールの画面では、その場にとどまる */
const tsugi = i => { if (R().v !== 'ban' || i < 0) { draw(1); return; } go('ban' + (JUN.length && !IP ? '/' + JUN[Math.min(Math.max(0, i), JUN.length - 1)] : '')); };
// 送れなかったときと、送った直後に止めたときは、同じ手順で時刻と行を戻す。
function okuModosu(id, sent, ban, keys){
  if (!nbModosu(id, sent, ban, keys)) { drawIma(); return; }
  const i = SE.findIndex(z => z.id === id && !ugoki(z) && !okuri(id));
  if (i >= 0) SE.splice(i, 1);
  junKumu(); drawIma();
}
/* 席に届ける。届かなければ、書いた言葉を欄に戻す。t = 欄に書いた文。選択肢で答えたときは null で、欄の書きかけには触らない */
function todokeru(m, p, o, w, t, pins = [], todoita){
  akaKaeru(false);
  if (o.s) o.tsu = tsuOf(o.s);      // 押したときの相手に決める。待っている間に一覧が替わっても、替えない
  const z = SK_.get(m.id), i = JUN.indexOf(m.k), keys = [z && 's-' + m.id, m.k].filter(Boolean), at = z?.at, h = location.hash, na = `「${esc(m.w)}」`, mk = MK, dg = t === null ? null : K.dg, x = t === null ? null : [t, pins, dg, S.ten];
  if (x && (p === 'api/okuru' || p === 'api/tanomu')) Object.assign(o, miKawari(m.id));
  // 先の送信が遅れて失敗した場合、後から送った文の時刻を取り消さない。
  let nbIma;
  const nbHajime = () => {
    if (p === 'api/meirei' || !nbTaisho(w) || o.waza && !w.trim() && !x?.[3]?.length) return;
    nbIma = nbOkutta(m.id, nbBun(o, w), imaS(), p === 'api/kotaeru');
    if (o.waza) nbIma.iri = w;
    const bun = OKUBUN.get(m.id), stamp = OKURI.get('s-' + m.id);
    if (stamp && bun?.keys && nbIma.mae?.ban === bun.ban && !nbIma.mae.deta) nbIma.mae.oku = {bun, stamp};
  };
  const narabi = ban => okuModosu(m.id, nbIma, ban, keys);
  const yaru = async () => {
    const ob = OKUBUN.get(m.id), ban = ob && !ob.iku ? ob.ban : crypto.randomUUID(), n = okuriNote(`${na}に送っている${z?.ne ? '。休止したセッションを再開している' : z ? '' : '。閉じた会話を開き直している'}`);
    if (ob?.ban === ban) { ob.iku = 1; ob.keys = keys; }
    if (nbIma) nbIma.ban = ban;
    OKUTTERU.set(ban, {mk, x, na, k:m.id, keys, p, o, t:Date.now()}); okuKaku(); shitaNokosu(); isoguMi(); const r = await okuruS(p, o, ban); OKUTTERU.delete(ban); isoguMi();
    if (nbIma?.dame) noteKesu(y => y === n);
    else if (r.ok) { todoita?.(); keys.forEach(k => { if (OKURI.has(k)) OKURI.set(k, [imaS(), at]); }); if (m.k && !I[m.k]?.seki) kotaeru0(m.k, 1); okuriSumi(n, {w:`${na}に${r.mane ? '送ったことにした (検査用で、本当には送っていない)' : '届いた'}`, miru:SK_.has(r.id || m.id) && !okuK(m.k) ? 'seki/' + (r.id || m.id) : ''}); }
    else if (r.yame) { noteKesu(y => y === n); narabi(ban); if (!r.keshita) kakiModosu(mk, x); }      // 自分で止めた
    else { noteKesu(y => y === n); miDame(ban, m.id, mk, x); const miru = r.wakaranai && z ? 'seki/' + m.id : location.hash === h ? '' : h.slice(1); S.note = {w:x ? todokanai(na, r) : todokanai(na, r).replace('。書いた文は、欄に戻してある', ''), dame:1, k:m.id, mi:ban, miru, ...kakiNote(m.id, r, '送る', () => { if (kakiNuku(mk, x)) { Object.assign(o, o.mata ? {mata:ban} : miKawari(m.id)); nbHajime(); okuHikae(m, p === 'api/meirei' ? null : w, x); keys.forEach(k => OKURI.set(k, [imaS(), at])); const zz = SK_.get(m.id); if (zz && !SE.some(y => y.id === m.id)) SE.push(zz); junKumu(); drawIma(); if (nbIma) nbMiseru(m.id); draw(1); yaru(); } else S.note = {w:`${na}の書きかけを消した。欄の文は書き直してあるので、まだ送っていない`, miru}; })}; narabi(ban); kakiModosu(mk, x); }
    if (KAE?.id === m.id && (!z || z.ne)) KAE = null; junKumu(); drawNote(); draw(1); shitaNokosu(); if (r.ok && dg?.k === 'meirei') tanmatsu(m.id);      // 答えは、ターミナルにだけ出る
  };
  noteKesu(n => n.dame && (n.k === m.id || n.k === 'kaku')); if (x) { kaku1(''); delete SHITA[mk]; } nbHajime(); const iku = utsuriMae(m, z, p === 'api/meirei' ? null : w, x); keys.forEach(k => OKURI.set(k, [imaS(), at])); junKumu(); if (IP) tojiru(); if (iku) iku(); else { if (z && okuri(z.id) && !SE.includes(z)) SE.push(z); drawIma(); if (nbIma) nbMiseru(m.id); tsugi(i); if (location.hash === h) okuSue(); }
  if (!(p === 'api/meirei' && /^compact\b/.test(o.w))) return yaru();
  ato5(`${na}に送る<q>${dg ? `<b>${esc(dg.na)}</b> ` : ''}${esc(w.length > 60 ? w.slice(0, 60) + '…' : w)}</q>`, yaru, () => { narabi(); kakiModosu(mk, x); if (location.hash === h) draw(1); else location.hash = h; }, {mk, x, na, k:m.id});
}
/* 続けて 2 回押したとき・キーを押し続けたときの、2 回目からは受けない。1 回目で欄が次の席に替わり、その席の書きかけまで送られるため。字を打てば、すぐに受ける */
let OSUTOKI = 0;
function okuru(){
  const mada = Date.now() - OSUTOKI < 1200; OSUTOKI = Date.now(); if (mada) return;
  if (mkey() !== MK) { draw(1); return; }      // 画面に出ている宛先と、いまの宛先が違う。描き直して、送らない
  if (suraYomu()) return;
  const b = $('#bun'), t = b.value.trim(), m = muki(), dg = K.dg, wz = {...(dg?.k === 'waza' ? {waza:dg.n} : {}), ...(dg?.hen ? {hen:dg.hen} : {})}; if (S.ten.some(x => x.m)) { S.note = {w:'画像を読み込んでいる。小さい画像が並んでから、もう一度押す'}; drawNote(); OSUTOKI = 0; return; } if (!t && !dg?.n && !S.ten.length) { b.focus(); return; } if (!t && dg?.k === 'meirei') { b.focus(); return; }
  if (m?.t === 'seiri') return seiriOkuru(m, t);
  if (m?.t === 'seki' && SK_.get(m.id)?.yomu) { S.note = {w:`このセッションは ${esc(SK_.get(m.id).soto)} で開いているので、ここからは送れない`, dame:1, k:'kaku'}; drawNote(); return; }
  if (dg?.hen && hsSaki() === null) { S.note = {w:'編成は Claude のセッションが進める。このセッションには渡せないので、新しいセッションに頼むか、編成を外す', dame:1, k:'kaku'}; drawNote(); return; }
  if (dg?.hen && !t && !S.ten.length && dg.k === 'hen') { b.focus(); return; }
  if (dg?.k === 'meirei') return todokeru(m, 'api/meirei', {s:m.id, w:`${dg.n} ${t}`}, t, t);
  if (m && m.t === 'seki') { const z = SK_.get(m.id), w = tenpuBun(akajiBun(t)), q = z?.st === 'toi' && z.toi.q, mate = q && (q.length > 1 ? `質問が ${q.length} つ届いている。${IP ? '「答える」から' : R().v === 'goal' ? '会話を開いて' : '右で'}全部に答えると、送れる` : dg ? `質問が届いている。先に答えると、「${esc(dg.na)}」を使える` : TOIM.has(z.toi.id) ? '' : `書いている間に、質問が届いた。この文は、「${esc(q[0].q.length > 60 ? q[0].q.slice(0, 60) + '…' : q[0].q)}」の答えとして送られる。よければ、もう一度押す`);
    if (mate) { if (q.length < 2 && !dg) TOIM.add(z.toi.id); S.note = {w:mate, dame:1, k:'kaku'}; drawNote(); return; }
    return z?.st === 'toi' ? todokeru(m, 'api/kotaeru', {s:m.id, toi:z.toi.id, k:[[0, w]]}, w, t, S.pins) : z && !z.ne ? todokeru(m, 'api/okuru', {s:m.id, w, ...wz}, w, t, S.pins) : todokeru(m, 'api/tanomu', {w:!dg && TOJIQ.get(m.id)?.toi?.q.length === 1 && JUN.includes('s-' + m.id) ? tojiKotae(TOJIQ.get(m.id).toi.q[0].q, w) : w, tsuzuki:m.id, n:m.w, ...wz, ...(KAE?.id === m.id ? {mo:KAE.mo, ef:KAE.ef} : {})}, w, t, S.pins); }
  tanomu(tenpuBun(m?.kako ? kakoBun(m.kako, akajiBun(t, 1)) : m && m.k ? `「${m.w}」について。\n${akajiBun(t, 1)}` : akajiBun(t, 1)), t, m ? m.id : K.g);
}
/* 閉じた会話の質問に答える文。質問の選択肢は、会話と一緒に閉じているので、どの質問への答えかを書く */
const tojiKotae = (q, w) => `「${zi(q)}」の答え: ${w}`;
/* 質問に、選んだ番号で答える */
function kotaeOkuru(id, k){ const z = sekiN(id), w = k.map(([n, v]) => Array.isArray(v) ? v.map(i => osuN(z.toi.q[n].o[i - 1][0])).join('、') : v).join(' ／ '), j = kotaeK(z); todokeru({...sekiMuki(id, 's-' + id)}, ...(z.toji ? okuriSaki(z, k.map(([n, v]) => tojiKotae(z.toi.q[n].q, Array.isArray(v) ? v.map(i => osuN(z.toi.q[n].o[i - 1][0])).join('、') : v)).join('\n')) : ['api/kotaeru', {s:id, toi:z.toi.id, k}]), w, null, [], () => { if (k.every(([n, v]) => S.kotae[j]?.[n] === v)) delete S.kotae[j]; }); }
/* 新しいセッションを始める。開くまで、左の欄の一番上に出しておく */
function tanomu(w, t, g){
  akaKaeru(false);
  const de = $('#bun').getBoundingClientRect(), tk = g && R().v === 'goal' && R().a === g ? tkHa() : '', dg = K.dg, n = nazuke(t.replace(/[①-⑳]\s*/g, '') || dg?.na || (S.ten.length ? '添付画像' : '')), [a, mo, ef] = moIma(null), o = {w, g:g || '', ...(tk ? {tk} : {}), gna:GN[g] && !GN[g].log ? GN[g].name : '', n, ai:a, mo, ef, ...(dg?.n ? {waza:dg.n} : {}), ...(dg?.hen ? {hen:dg.hen} : {}), ...miKawari('new')}, mk = MK, y = [t, S.pins, dg, S.ten], ban = crypto.randomUUID(), modosu = () => { kakiModosu(mk, y); draw(1); }; noteKesu(x => x.dame && ['new', 'kaku'].includes(x.k)); kaku1(''); delete SHITA[mk]; K.atarashi = false; draw(1);
  (async () => {
    const x = {n, a, mo:moMei(a, mo)?.[1] || mo, ef, t:Date.now() / 1000, at:imaS(), w:nbBun(o, w), g:g || '', tk, de, mae:new Set(SK_.keys())}, nt = okuriNote(`${esc(moMei(a, mo)?.[1] || a)} で「${esc(n)}」のセッションを始めている`); KARI.unshift(x); drawIma(); nbMiseru('kari-' + x.t); goalKaku(); kariUgoku(x); OKUTTERU.set(ban, {mk, x:y, na:'新しいセッション', k:'new', p:'api/tanomu', o, t:Date.now()}); shitaNokosu(); const r = await okuruS('api/tanomu', o, ban); OKUTTERU.delete(ban);
    kariKotae(x, r); if (r.hajimete) { noteKesu(y => y === nt); hajimeteDasu(r.hajimete, a, n); if (!r.ok) { miDame(ban, 'new', mk, y); miSumi(ban); modosu(); } } else if (r.ok) { okuriSumi(nt, {w:`「${esc(n)}」${r.mane ? 'を頼んだことにした (検査用で、セッションは開いていない)' : r.mada ? 'のセッションは開いた。会話が始まると、左に出る' : `が${IP ? '' : '左で'}動き出した`}`, miru:r.id ? 'seki/' + r.id : ''}); }
    else { noteKesu(y => y === nt); miDame(ban, 'new', mk, y); modosu(); S.note = {mi:ban, w:r.wakaranai ? `セッションが始まったかが分からない。${esc(r.w)}。左に「${esc(n)}」が出てこなければ、もう一度頼む。書いた文は、欄に戻してある` : `セッションを始められなかった。${esc(r.w)}。書いた文は、欄に戻してある`, dame:1, k:'new'}; } drawNote(); shitaNokosu();
  })();
}
/* 読んだ報告・済んだ物を、並びから外す。YOMIT より前に頼んだ様子は、押す前の物かもしれないので使わない (hajime.js) */
let YOMIT = 0;
const yomiOkuru = (s, at) => { YOMIT = Date.now() + 3000; okuruS('api/yonda', {s, at}).catch(() => {}).finally(() => { YOMIT = Date.now(); }); };
function yonda(k){ const x = I[k], z = sekiN(x.seki), i = JUN.indexOf(k), at = z.at, h = location.hash; z.mita = true; junKumu(); tsugi(i); yomiOkuru(z.id, at);
  S.note = {w:'要確認から外した', undo(){ S.note = null; (sekiN(z.id) || z).mita = false; if (z.toji && !sekiN(z.id)) TOJIQ.set(z.id, z); yomiOkuru(z.id, 0); junKumu(); location.hash === h ? draw(1) : location.hash = h; drawNote(); }}; drawNote(); }
function sunda(k){ const i = JUN.indexOf(k), h = location.hash; kotaeru0(k, 1); junKumu(); tsugi(i); S.note = {w:'要確認から外した', undo(){ S.note = null; kotaeru0(k, 0); junKumu(); location.hash === h ? draw(1) : location.hash = h; drawNote(); }}; drawNote(); }
/* 送ったばかりで、まだ動き出していないときは、動き出すのを待って止め (tomeKiru)、送った文を欄に戻す */
const tomerareru = z => !!z && !z.yomu && (sagyou(z) || okuri(z.id));
async function tomeru(id){
  const z = SK_.get(id), ob = okuri(id) && !sagyou(z) && OKUBUN.get(id), x = NBW.get(id);
  const sent = ob && (x?.ban ? x.ban === ob.ban : x?.w === ob.w) ? x : null;
  S.note = {w:`「${esc(z.t)}」を止めている`, machi:1}; drawNote(); let r; try { r = await (ob ? tomeKiru(id, ob.w, 0, ob.ban) : okuruS('api/tomeru', {s:id})); } catch { r = {ok:false, w:'サーバーに届かなかった'}; }
  const owata = r.ok && r.w === 'ちょうど終わった所だった';
  if (ob && r.ok && !owata && !sent?.dame) {
    okuModosu(id, sent, ob.ban, ob.keys || ['s-' + id]);
    if (ob.x) kakiModosu(muki()?.id === id ? MK : 'seki:' + id, ob.x);
    draw(1); shitaNokosu();
  }
  if (r.ok && r.modoshi) { const mk = muki()?.id === id ? MK : 'seki:' + id, x = mk === MK ? kakiIma() : SHITA[mk]; if (x?.[0]?.trim() !== r.modoshi.trim()) kakiModosu(mk, [r.modoshi, [], null, []]); shitaNokosu(); }
  S.note = owata ? {w:`「${esc(z.t)}」は、止める前に作業が終わっていた`} : r.ok ? {w:`「${esc(z.t)}」を止めた。${r.modoshi ? '答え始める前だった文は、AI に渡っていないので、欄に戻してある。' : ob?.x ? '送った文は、欄に戻してある。' : ''}続けるときは、下の欄に書くか「続ける」を押す`} : {w:`止められなかった。${esc(r.w)}`, dame:1, ...kakiNote(id, r, '止める', () => tomeru(id))}; drawNote(); }
