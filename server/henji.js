/* ---------- 返信文の提案 (AI)・要確認の分け方・ピン止め・成果物を並べる ----------
   HN = 会話 → {at:どの報告か, machi:質問・指示待ち・操作・報告, youken:30 字の用件, kazu:聞かれている数, han:[[{h:方向, w:送る文, soto, kiita}, …], …], n:出している組}
   作るのはサーバー (api/henji)。画面を開いている間だけ、開いている件をすぐ、ほかの件は届いて 1 分たってから頼む。PC だけ (iPhone は今のまま)。サーバー側は kinou/henji.py */
const HN = new Map(), HNYO = new Map(), PINS = new Map(), HNOYA = 60, HNDAME = new Map();      // HNYO = 作っている途中 (会話 → 頼んだ報告の時刻)。HNDAME = 作れなかった (会話 → その時刻)。1 分は頼み直さない
const HNPIN = '<svg class="ic" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5.500 2.500h5l-.8 4.200 2.300 2.600H4l2.300-2.600zM8 9.300v4.400"/></svg>';
const hnTotte = async (p, o) => { const r = await fetch(p, o ? {method:'POST', headers:{'Content-Type':'application/json', 'X-Aikotoba':AIKOTOBA}, body:JSON.stringify(o), signal:AbortSignal.timeout(2e5)} : {}); if (!r.ok) throw Error(r.status); return r.json(); };
const hnAt = z => Math.round(z.st === 'toi' ? z.toi.t : z.at || 0), hnOf = z => { const x = z && HN.get(z.id); return x && x.at === hnAt(z) ? x : null; };
const hnTaisho = z => !!z && !z.yomu && !z.mita && ['mon', 'hou', 'toi'].includes(z.st) && !(z.st === 'toi' && z.toi.q.length > 1) && REPOK && !!honRep(SK[z.id]);

/* ---------- 分け方。本人が何かしないと先へ進まない物が「質問に答える」 ----------
   文の終わりが「？」の物は、AI の判定が「報告」でも質問に置く。AI の判定が無い間は、今までの判定 (文の形) を使う */
const hnPinDake = k => { const z = sekiN(I[k]?.seki); return !!z && PINS.has(z.id) && !matsuS(z); };
function hnMatsu(k){
  const z = sekiN(I[k]?.seki); if (!z || hnPinDake(k)) return false;
  if (['toi', 'kaku', 'kire'].includes(z.st)) return true;
  const x = hnOf(z), mon = z.st === 'mon'; if (!x?.machi) return mon;
  return x.machi !== '報告' || (mon && /[？?][）)」*\s]*$/.test(zi(z.q)));
}
const hnKazu = () => JUN.filter(k => !hnPinDake(k)).length;
/* 行に出す文。AI が付けた用件があれば、それを使う */
const hnBun = k => hnOf(sekiN(I[k]?.seki))?.youken || '';
const hnShu = k => { const z = sekiN(I[k]?.seki); if (IP || !z || hnPinDake(k)) return ''; const x = hnOf(z), w = shouS(k) || z.st === 'kaku' ? '許可' : z.st === 'kire' ? '止まった' : x?.machi === '操作' ? '操作' : '', n = z.st === 'toi' ? z.toi.q.length : x?.kazu; return (w ? `<b class="hn-s">${w}</b>` : '') + (n > 1 && hnMatsu(k) ? `<b class="hn-s">質問 ${n} 件</b>` : ''); };

/* ---------- ピン止め ---------- */
/* サーバーはピンを付けた順に返す。大きい番号ほど新しく、ピンなしは 0。 */
let hnPinNo = 0;
const hnPinJun = id => PINS.get(id) || 0;
/* 行を開くリンクの外に置く。稼働中は、まだ開いていない会話にも付けられる。 */
const hnPinHtml = (id, key) => {
  if (IP || !SK_.has(id)) return '';
  const on = PINS.has(id), label = on ? 'ピンを外す' : 'ピン止め';
  return `<button type="button" class="hn-pin" data-act="hnpin" data-sid="${esc(id)}" data-f="pin-${esc(key)}" aria-pressed="${on}" aria-label="${label}　${esc(SK_.get(id).t || '')}" title="${label}">${HNPIN}</button>`;
};
ACT.hnpin = async b => {
  const s = b.dataset.sid, k = 's-' + s, before = hnPinJun(s), on = !before;
  const update = pin => {
    // 読み終えた行を外しても、開いている会話と書きかけはそのまま残す。
    if (!pin && R().v === 'ban' && R().a === k && hnPinDake(k)) OKUK = k;
    pin ? PINS.set(s, before || ++hnPinNo) : PINS.delete(s);
    junKumu(); drawIma(); draw(1);
  };
  update(on);
  try { if (!(await hnTotte('api/pin', {s, on})).ok) throw Error(); }
  catch { update(!on); S.note = {w:'ピンを残せなかった。もう一度押す', dame:1, k:'pin'}; drawNote(); }
};

/* ---------- 右の欄 (右の欄を閉じているときは、書く欄の上) のカード ---------- */
/* 送信・公開・削除・課金などを頼む言い方。「公開した URL を見せて」「公開する前に」「公開しないで」は当てない。[報告が聞いているかを見る言葉, 返信文の中の頼む言い方] */
const HNSURU = '(?:も|まで|を|は|だけ)?(?:して|しと|しちゃ|し、|し直|する(?:$|。|、|ところまで)|やって|やっと|進め|行って|実行|かけて|お願い|頼む|でいい|でよい|で OK)|(?:も|を)?(?:$|。)|、(?:よろしく|お願い)';
const HNSOTO = [...['送信|送付', '返信', '連絡', '公開', '投稿', '配信', 'push|プッシュ', 'マージ|merge', 'アップロード|アップ', '格納', '共有', 'デプロイ|deploy', 'リリース|release', '反映', '上書き', '削除', '課金', '購入', '支払い?', '契約|解約', '申し?込み?', '登録', '予約', '再起動', '許可|承認'].map(w => [RegExp(w, 'i'), RegExp(`(?:${w}) ?(?:${HNSURU})`, 'i')]),
  [/送信|送って|送る|送付/, /送っ(?:て(?!もら|くる|き)|と|ちゃ)|送る(?:$|。|、|ところまで)/], [/連絡|伝え|知らせ|返事/, /(?:さん|先生|様|先方|社|課|部)[^。]{0,16}[にへ][^。]{0,24}(?:伝え|知らせ|返事し|返し)[てと]/], [/上げ|アップ/, /[にへ](?:も)?上げ[てと]/], [/本番/, /本番(?:環境)?[にへ]も?(?:入れ(?!る前|ず|ない|た)|出し[てと]|出す(?!前)|上げ[てと]|流し|適用|切り替え[てと])/],
  [/消し|消す|削除|捨て/, /(?:消し|捨て)[てと]/], [/買|購入/, /買っ[てと]/], [/支払|振り?込/, /(?:払っ|振り?込ん)[てで]/], [/申し?込/, /申し?込ん/], [/再起動|起動し直|入れ直/, /(?:起動し|立ち上げ|入れ)直し[てと]/]];
/* 報告が聞いている文だけを集める。「まだ削除していない」のような、済んだ事や断りの文は入れない */
const hnKikareta = (z, k) => (zi(houkoku(k)).slice(-1500).match(/[^。？?\n]*[。？?\n]?/g) || []).filter(w => /[？?]|ほしい|ください|よければ|と言って|と返して/.test(w)).join('\n') + '\n' + zi(z?.q || '') + (z?.st === 'toi' ? hnToi(z) : '');
/* 押すとすぐ届くか。報告が聞いていない送信・公開・削除・課金などを 1 つでも頼む文は、書く欄に入れて、見てから送る。AI の印と、言葉の両方で確かめる */
const hnRan = (x, k) => { const t = hnKikareta(sekiN(I[k]?.seki), k); return !!x.soto && !x.kiita || HNSOTO.some(([a, r]) => r.test(x.w) && !a.test(t)); };
const hnL = z => { const x = hnOf(z); return x ? x.han[x.n] : []; };
function hnHtml(k){
  const z = sekiN(I[k]?.seki), x = hnOf(z); if (IP || !z) return '';
  // 選択肢を押すところに、候補を取得中の行を足したり消したりしない。
  if (!x) return z.st !== 'toi' && HNYO.has(z.id) ? `<p class="hn-m" role="status"><i></i>返信文を考えている</p>` : '';
  const l = hnL(z), matsu = hnMatsu(k), o = z.st === 'toi' ? z.toi.q.flatMap(q => q.o.map(([w]) => osuN(w))) : [], ran = $('#bun').value.trim(), yo = HNYO.has(z.id);
  const nuku = l.map((y, i) => [y, i]).filter(([y]) => !(o.length && y.h === '進める' && o.some(w => y.w.includes(w) || w.includes(y.w.replace(/[。]$/, '')))));
  return `<div class="opts hn">${nuku.map(([y, i], n) => { const r = hnRan(y, k), s = !n && matsu && y.h === '進める' && !r && !o.length; return `<div class="hn-l"><button class="op${s ? ' fill' : ''}" data-hn="${i}" data-hnw="${esc(y.w)}" data-f="hn-${i}"><b><em>${esc(y.h)}</em>${esc(y.w)}</b>${r ? '<i>欄へ</i>' : ''}</button><button class="hn-e" data-hnr="${i}" data-hnw="${esc(y.w)}" title="書く欄に入れて直す" aria-label="「${esc(y.w)}」を書く欄に入れて直す">${IC.pen}</button></div>`; }).join('')}` +
    `<div class="hn-ato"><button class="bt" data-act="hnhoka"${yo ? ' disabled' : ''}>${yo ? '考えている' : ran ? '欄の言葉で作り直す' : 'ほかの文'}</button>${x.n ? '<button class="bt" data-act="hnmae">前の文に戻す</button>' : ''}</div></div>`;
}
/* 報告の終わりに質問がある物と、報告だけの物の決める欄。selectable な質問・許可・通信切れは kimeruHtml が出す */
function hnKimeru(k, z, tj, b){
  const x = hnOf(z), ari = hnL(z).length, m = hnMatsu(k), q = z.st === 'mon' && z.q ? zi(z.q) : '', w = x ? (m && q && !(x.kazu > 1) ? q : x.youken || q) : q || owariN(z), mada = ari ? '' : ktHtml(k) + iiHtml(iikata(houkoku(k)).filter(w => !kotaeL(k).some(y => y[0] === w)));
  return `<h2${w.length > 60 ? ' class="nagai"' : ''}>${esc(w)}</h2>${hnHtml(k) ? hnTatamiB() : ''}${tj}${mada}${hnHtml(k)}${yokoHtml(k, b)}`;
}
/* 書く欄の上に出すか。右の欄を閉じているとき、または成果物を並べていて、右の欄を置く幅が無いとき */
let HNAKE = false;      // 並べている間に、右の欄を開いた
const HNSEMA = matchMedia('(max-width:1800px)'), hnTatamiB = () => { const t = document.body.classList.contains('hn-tatamu'); return `<button type="button" class="hn-t" data-act="hntatamu" aria-expanded="${!t}">${t ? '返信文を出す' : 'たたむ'}</button>`; };
ACT.hntatamu = () => { const t = document.body.classList.toggle('hn-tatamu'); ranOku('hn:tatamu', t ? '1' : '0'); draw(1); }; if (!IP) { document.body.classList.toggle('hn-tatamu', ranYomu('hn:tatamu') === '1'); HNSEMA.addEventListener('change', () => draw(1)); }
const HNHIRO = 2400, hnSema = () => !!S.nara && innerWidth < HNHIRO && !HNAKE, hnShita = () => !IP && (HNSEMA.matches || document.body.classList.contains('t-migi') || hnSema());
function hnShitaKaku(){
  if (IP) return; const a = document.body, k = cur(), s = hnShita(), ki = !!k && JUN.includes(k) && !okuK(k) && !okiku && ['ban', 'seki', 'goal'].includes(R().v) && !!$('#men .mono');
  if (!S.nara) HNAKE = false;
  a.classList.toggle('hn-sema', hnSema()); a.classList.toggle('hn-shita', s); a.style.setProperty('--hnn', S.nara?.l.length || 1); a.style.setProperty('--hnf', (S.nara?.l.length || 1) + 'fr');
  const h = s && ki ? kimeruHtml(k).replace(/<section class="yk">[\s\S]*$/, '') : '';
  const kawari = irekae($('#hnue'), h && /class="(?:op|toi|ii|hn-m|bt)|data-/.test(h) ? `<div class="kimeru"><div class="toidai">${h}</div></div>` : ''); if (kawari) tatamu();
  hnKotaeMachi();
}
/* 画面が切り替わった直後、誤操作防止で押せない間だけ、回答を無効な見た目にする。
   右欄と入力欄の上の両方を対象にし、未回答のため元から無効のボタンには触れない。 */
let hnMachiTimer = 0;
function hnKotaeMachi(){
  clearTimeout(hnMachiTimer);
  const n = 500 - (Date.now() - KAWATTA);
  if (n > 0) {
    const l = $$('[data-ko]:enabled, [data-act=kotaeru]:enabled, [data-hn]:enabled, [data-hnr]:enabled');
    for (const b of l) { b.dataset.hnMachi = ''; b.disabled = true; }
    if (l.length || $('[data-hn-machi]')) hnMachiTimer = setTimeout(hnKotaeMachi, n);
  } else {
    for (const b of $$('[data-hn-machi]')) { delete b.dataset.hnMachi; b.disabled = false; }
  }
}

/* ---------- 頼む・押す ---------- */
const hnToi = z => z.st === 'toi' ? '\n\n' + z.toi.q.map(q => `質問: ${q.q}\n選択肢: ${q.o.map(([w, s]) => `${osuN(w)}${osuN(w) !== w ? ' (おすすめ)' : ''}${s ? ' — ' + s : ''}`).join(' / ')}`).join('\n') : '';
async function hnTanomu(k, o = {}){
  const z = sekiN(I[k]?.seki), at = z && hnAt(z), s = z && SK[z.id]; if (!hnTaisho(z) || HNYO.has(z.id) || (!o.hoka && (hnOf(z) || Date.now() - (HNDAME.get(z.id) || 0) < 6e4))) return;
  const toi = z.toi?.id, onaji = () => { const u = sekiN(z.id); return !!u && hnAt(u) === at && u.toi?.id === toi; };
  HNYO.set(z.id, at); if (k === cur()) draw(1);
  try {
    const y = await hnTotte('api/henji', {s:z.id, at, dai:z.t, rep:zi(honbun(honRep(s))) + hnToi(z), mae:s.say.at(-1)?.[1] || '', goal:GN[z.g]?.log ? '' : GN[z.g]?.name || '', seika:dekitaL(k).slice(0, 6).map(x => naDe(x.n)), ...o});
    // 古い質問の結果や、候補が届かなかっただけの場合は、いまの選択肢を差し替えない。
    if (!onaji()) return;
    if (toi && !y.k?.length && (!y.ok || o.hoka)) {
      HNDAME.set(z.id, Date.now());
      if (o.hoka) { S.note = {w:'ほかの文を作れなかった。もう一度押すか、下の欄に書く', dame:1, k:'hn'}; drawNote(); }
      return;
    }
    await hnMatsuTe(k, onaji);
    if (!onaji()) return;
    const wasQuestion = hnMatsu(k), x = HN.get(z.id); if (y.k?.length) { y.k.ran = o.ran || ''; if (o.hoka && x?.at === at) { x.han.push(y.k); x.n = x.han.length - 1; } else HN.set(z.id, {at, machi:y.machi, youken:y.youken, kazu:y.kazu, han:[y.k], n:0}); } else if (o.hoka) { S.note = {w:'ほかの文を作れなかった。もう一度押すか、下の欄に書く', dame:1, k:'hn'}; drawNote(); } else HN.set(z.id, {at, machi:'', youken:'', kazu:0, han:[[]], n:0});
    if (hnMatsu(k) !== wasQuestion) junKumu(false);   // 見出しが変わったら「次の 1 件」の順もそろえる
  } catch (e) { console.error('henji', e); HNDAME.set(z.id, Date.now()); if (o.hoka) { S.note = {w:'ほかの文を作れなかった。もう一度押すか、下の欄に書く', dame:1, k:'hn'}; drawNote(); } }
  finally { HNYO.delete(z.id); draw(1); }
}
ACT.hnhoka = () => { const k = cur(), z = sekiN(I[k]?.seki); if (z) hnTanomu(k, {hoka:1, ran:$('#bun').value.trim(), dashita:hnOf(z)?.han.flat().map(y => y.w) || []}); };
ACT.hnmae = () => { const x = hnOf(sekiN(I[cur()]?.seki)); if (x?.n) { x.n--; draw(1); } };
const hnNokosu = (z, y, d) => hnTotte('api/henji_era', {s:z.id, at:hnAt(z), h:y.h, w:y.w, d}).catch(() => {});      // どの方向が使われたかの記録
document.addEventListener('click', e => {
  const b = e.target.closest?.('[data-hn],[data-hnr]'); if (!b || e.defaultPrevented) return;
  const k = cur(), z = sekiN(I[k]?.seki), y = z && hnL(z)[+(b.dataset.hn ?? b.dataset.hnr)]; if (!y || y.w !== b.dataset.hnw) { kawattaN(); return; }
  if (b.dataset.hnr !== undefined || hnRan(y, k)) { const t = $('#bun'); kakiKae(() => { K.atarashi = false; }); const mae = t.value.trim(); t.value = mae && mae !== hnL(z).ran ? mae + '\n' + y.w : y.w; t.focus(); nobiru(); drawKaku(); hnNokosu(z, y, 'ran'); return; }
  hnNokosu(z, y, 'osu'); z.st === 'toi' ? kotaeOkuru(z.id, [[0, y.w]]) : todokeru(sekiMuki(z.id, k), ...okuriSaki(z, y.w), y.w, null);
});
$('#bun').addEventListener('input', () => { const b = $('[data-act=hnhoka]'), w = $('#bun').value.trim() ? '欄の言葉で作り直す' : 'ほかの文'; if (b && !b.disabled) $$('[data-act=hnhoka]').forEach(x => { x.textContent = w; }); });
/* 押そうとしている間に行が動かないよう、カードの上でマウスが動いている間は、届いた文に差し替えない。差し替えた直後の 0.5 秒は、押しても受けない */
let HNUGOKI = 0; document.addEventListener('pointermove', e => { HNUGOKI = e.target.closest?.('.toidai') ? Date.now() : 0; });
async function hnMatsuTe(k, onaji){
  // 押したままの間に候補が届いても、そのボタンのクリックが終わるまでは描画を待つ。
  while (k === cur() && onaji() && (OSITERU || Date.now() - HNUGOKI < 900)) await new Promise(r => setTimeout(r, 100));
  if (k === cur() && onaji()) KAWATTA = Date.now();
}
setInterval(() => {
  if (IP || document.hidden || !REPOK) return; const k = cur();
  if (k && JUN.includes(k) && HNYO.size < 3) hnTanomu(k);      // 同時に頼むのは 3 件まで。接続を使い切ると、送信も更新も待たされる
  if (!HNYO.size) { const n = JUN.find(j => { const z = sekiN(I[j]?.seki); return j !== k && hnTaisho(z) && !hnOf(z) && !HNYO.has(z.id) && Date.now() - (HNDAME.get(z.id) || 0) > 6e4 && imaS() - hnAt(z) > HNOYA; }); if (n) hnTanomu(n); }
}, 1500);
if (!IP) hnTotte('api/henji_ari').then(o => { o.pin.forEach(s => PINS.set(s, ++hnPinNo)); Object.entries(o.hn).forEach(([s, x]) => { if (!HN.has(s)) HN.set(s, {...x, han:[x.k], n:0}); }); if (mae) { junKumu(); drawIma(); draw(1); } }).catch(e => console.error('henji_ari', e));

/* ---------- 成果物を並べる。中央の右に、幅に合わせて 1〜3 つ。稼働中と要確認は残す ---------- */
const hnMax = () => innerWidth < 1700 ? 1 : innerWidth < HNHIRO ? 2 : 3, hnNarabi = i => !!S.nara?.l.some(x => x.i === i), hnSet = l => { S.nara = l.length ? {...l[0], l} : null; draw(1); };
function naraberu(i, n){
  if (!IP && innerWidth <= 1240 && $('#naka') && tabHiraku(i, n)) return;
  if (IP || !$('#men .nara')) { taba = ''; fairuMiru(i, n); return; }
  const l = S.nara?.l || []; hnSet(hnNarabi(i) ? l.filter(x => x.i !== i) : [...l, {i, n}].slice(-hnMax()));
}
const hnYame = i => hnSet(S.nara ? i ? S.nara.l.filter(x => x.i !== i) : S.nara.l.slice(0, -1) : []);
/* 1 枚ずつ足し引きする。残る実物は作り直さないので、読んでいる所が変わらない */
function hnNaraKaku(){
  const e = $('#men .nara'); if (!e || naoNaka(e)) return; const l = S.nara?.l || [], ids = l.map(x => x.i), sen = l.length ? dekitaL(cur()) : [];
  [...e.children].forEach(x => { if (!ids.includes(x.dataset.i)) x.remove(); });
  l.forEach((x, n) => {
    let p = [...e.children].find(y => y.dataset.i === x.i); const op = sen.some(y => y.i === x.i) ? sen : [x, ...sen];
    const h = `<select data-hnsel="${x.i}" aria-label="ここに出す成果物">${op.map(y => `<option value="${y.i}"${y.i === x.i ? ' selected' : ''}>${esc(naDe(y.n))}</option>`).join('')}</select>${n === l.length - 1 && l.length < hnMax() && op.length > l.length ? `<button class="bt" data-act="hntasu">もう 1 つ並べる</button>` : ''}<button class="bt" data-act="narayame" data-i="${x.i}" aria-label="「${esc(naDe(x.n))}」を閉じる">${IC.x}</button>`;
    if (p) { irekae(p.firstElementChild, h); return; }
    p = document.createElement('section'); p.className = 'np'; p.dataset.i = x.i; p.innerHTML = `<header></header><div class="naka" data-i="${x.i}">${fvWaku(x.i, x.n)}</div>`; irekae(p.firstElementChild, h); e.append(p); setsu(p); fvZenbu(p); egaku(p, 1); tateru(p); setPins();
  });
}
ACT.hntasu = () => { const n = dekitaL(cur()).find(x => !hnNarabi(x.i)); if (n) naraberu(n.i, n.n); };
document.addEventListener('change', e => { const a = e.target.dataset?.hnsel; if (!a) return; const x = dekitaL(cur()).find(y => y.i === e.target.value); if (x) hnSet(S.nara.l.filter(y => y.i !== x.i || y.i === a).map(y => y.i === a ? {i:x.i, n:x.n} : y)); });
if (!IP) { const mg = ACT.migi; ACT.migi = b => { if (S.nara && innerWidth < HNHIRO && !document.body.classList.contains('t-migi')) { HNAKE = !HNAKE; ranSoroe(); } else mg(b); }; }
