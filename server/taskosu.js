/* ---------- ゴールの画面を描く・押す ---------- */
/* 描き直し。頭・表・右の欄を別々に差し替えて、送った所と書きかけを残す。osu.js の draw から呼ぶ */
function taskEgaku(){
  const on = R().v === 'goal' && !!$('#mzT'), g = on ? gid() : '', bo = g === 'bokan'; document.body.classList.toggle('mz-on', on); document.body.classList.toggle('mz-hiro', on && !IP && (bo || MZ.uke)); document.body.classList.toggle('mz-bokan', bo); document.body.classList.toggle('mz-tsu', bo && MZ.tsu); document.body.classList.toggle('mz-task', on && !bo && !!tkIma()); iuTokei(); if (!on) return;
  const kawari = MZ.url !== location.hash, maeg = MZ.url.split('/')[1]; if (kawari) { if (maeg !== R().a) { MZ.shibo = MZ.shiboru; MZ.shiboru = ''; MZ.uke = MZ.ukeru === g; MZ.ukeru = ''; } if (!bo) MZ.maeg = g; MZ.hen = MZ.tasu = ''; MZ.kaki = {}; MZ.url = location.hash; }
  const f = document.activeElement?.closest?.('.mz-w') && document.activeElement.dataset.f, ire = (q, h) => { const e = $(q); if (irekae(e, h)) { setsu(e); fvZenbu(e); egaku(e, 1); return true; } };
  const h0 = tsukeTakasa(); kakuAida(() => { tkKumu(); ire('#mzH', bo ? IP ? bokanUe() : '' : atamaHtml(GN[g])); if (!tsukeTome(kawari) && ire('#mzT', bo ? IP ? erabuHtml() + shitaObi(eraObi()) : tsukueHtml() : MZ.uke && taskL(g).length ? ukeHtml(g) : taskHyou(g))) ksMigi(); ire('#mzM', (bo ? migiB() : migiG(g)) + shitaObi((tkIma() ? '' : anObi()) + (bo && !IP ? eraObi() : ''))); });
  $$('.mz-w [data-kei]').forEach(e => { const z = sekiOf(e); if (z && !e.textContent) e.textContent = kei(z); });
  if (f && document.activeElement === document.body) $(`.mz-w [data-f="${CSS.escape(f)}"]`)?.focus({preventScroll:true});
  tsukeOkuri(h0, kawari); tsukeUgoku(); iuTokei(); if (kawari && maeg !== R().a) $('#mzT').scrollTop = 0; if (kawari) $('#mzM').scrollTop = 0; if (kawari && tkIma() && !IP) $('#mzT .on')?.scrollIntoView({block:'nearest'});
}
const kakiIre = w => { const b = $('#bun'), m = b.value.trimEnd(); b.value = !m ? w : m.includes(w.trim()) ? m : `${m}\n\n${w}`; w = b.value; b.dispatchEvent(new Event('input', {bubbles:true})); b.focus(); b.setSelectionRange(w.length, w.length); };
/* 自分で組んだ案を、一覧に足して開く。iPhone では、案の出る画面へ移る */
const tsukuru = x => { const y = {...x, id:teiId(x)}; MZ.tsu = false; MZ.jibun = [x, ...MZ.jibun.filter(z => teiId(z) !== y.id)].slice(0, 8); MZ.bk = y.id; MZ.era.clear(); if (tkIma()) go('goal/' + R().a); else draw(1); setTimeout(() => $('.mz-te.on')?.scrollIntoView({block:'nearest'}), 60); };
/* 案の中身で、セッションを 1 本始める。書く欄から始めるのと同じ頼み方なので、「稼働中」にそのまま出る。tid = 受け持つタスク */
async function botHajime(b, tid, moto = b.an){
  if (MZ.hajime.has(moto)) return; MZ.hajime.add(moto); draw(1);
  try { await botHajime1(b, tid); } finally { MZ.hajime.delete(moto); draw(1); }
}
/* 始めた直後は、会話の番号がまだ無いことがある。同じ名前のセッションが新しく一覧に出るのを待つ (45 秒まで)。mae = 頼む前から開いていた会話。「もう一度」では同じ名前が並ぶので、これを除かないと前の会話と取り違える。長い名前は、サーバーが途中で切る */
async function botSeki(n, mae){ for (let k = 0; k < 30; k++) { const i = [...SK_.values()].find(z => !mae.has(z.id) && (z.t === n || z.t?.length > 30 && n.startsWith(z.t)))?.id; if (i) return i; await new Promise(r => setTimeout(r, 1500)); } return ''; }
async function botHajime1(b, tid){
  const g = G.some(x => x.id === b.g) ? b.g : ''; shirase({w:`「${esc(b.n)}」を始めている`, machi:1, task:1});
  const mae = new Set(SK_.keys()); let r; try { r = await okuruS('api/tanomu', {w:b.shiji, g, ...(tid ? {tk:tid.split('/')[1]} : {}), gna:g ? GN[g].name : '', n:b.n, ai:'Claude', mo:b.mo, ef:b.ef}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; }
  if (!r.ok) { shirase({w:`「${esc(b.n)}」を始められなかった。${esc(r.w || '')}`, dame:1, task:1}); return; }
  const y = {...b, id:crypto.randomUUID().slice(0, 8), g, seki:r.id || '', ...(r.mane ? {mane:1} : {})}; MZ.jibun = MZ.jibun.filter(x => teiId(x) !== b.an); if (MZ.bk === b.an) MZ.bk = '';
  await tkOkuru({k:'bot', b:y}, 1);
  if (!r.id && !r.mane) {                              // 番号を待つ間に画面を閉じても残るように、先に記録してから番号を足す
    shirase({w:`「${esc(b.n)}」が動き出した`, task:1}); const i = await botSeki(b.n, mae), z = BOTL().find(z => z.id === y.id); if (!i || !z) return;
    r.id = i; await tkOkuru({k:'bot', b:{...y, jumyo:z.jumyo, seki:i}}, 1);
  }
  if (tid && r.id) { const [h, i] = tid.split('/'); await tkOkuru({k:'tantou', ...tkSaki(h, i), s:r.id, on:1}, 1); }
  shirase({w:`「${esc(b.n)}」${r.mane ? 'を頼んだことにした (検査用で、セッションは開いていない)' : 'が動き出した'}`, miru:r.id ? 'seki/' + r.id : '', task:1, ...(r.id ? {undo(){ torikesu(r.id, true, `「${esc(b.n)}」`, async () => { await tkOkuru({k:'botkesu', i:y.id}, 1); if (tid) { const [h, i] = tid.split('/'); await tkOkuru({k:'tantou', ...tkSaki(h, i), s:r.id, on:0}, 1); } }); }} : {})});
}

/* AI にタスクを分けてもらう。答えは tkYomu が受け取る */
async function aiKiku(g, o){ if (matteru(g)) return; MZ.matsu.set(g, Infinity); draw(1); const r = await tkOkuru(o, 1); if (r.ok) { MZ.matsu.set(g, r.v); await tkYomu(); } else MZ.matsu.delete(g); draw(1); }
const MACT = {
  hiraku:i => { MZ.bk = MZ.bk === i && !MZ.tsu ? '' : i; MZ.tsu = false; draw(1); if (MZ.bk) { const a = YURU.matches ? 'auto' : 'smooth'; if (!IP) $('.mz-ku.on, .mz-kd.hit, tr.hit')?.scrollIntoView({block:'nearest', behavior:a}); $('.mz-te.on')?.scrollIntoView({block:'nearest'}); } },
  tsu:i => { MZ.tsu = !!i; draw(1); $('#men').scrollTop = 0; }, teihe:() => $('#mzM').scrollIntoView({block:'start', behavior:YURU.matches ? 'auto' : 'smooth'}),
  hani:i => { MZ.hani = i; localStorage.setItem('mz-hani', i); draw(1); },
  toji:i => { totsugu(MZ.toji, i); draw(1); }, ake:i => { totsugu(MZ.ake, i); draw(1); }, men:i => { MZ.uke = !!i; MZ.shibo = ''; draw(1); },
  shibo:i => { MZ.shibo = MZ.shibo === i ? '' : i; if (!IP) MZ.uke = !!MZ.shibo; draw(1); }, nai:i => { MZ.ukeru = IP ? '' : i; MZ.shiboru = IP ? 'nai' : ''; go('goal/' + i); },
  era:i => { totsugu(MZ.era, i); draw(1); }, makaseru:(i, b) => tsukuru(makaseruAn(b.dataset.g, i)),
  kaku:(i, b) => kakiIre(b.dataset.w),
  /* タスクを直す */
  hen:i => { MZ.hen = i; MZ.kaki = {}; draw(1); $('.mz-hn input')?.focus(); }, henyame:() => { MZ.hen = MZ.tasu = ''; MZ.kaki = {}; document.activeElement?.blur(); draw(1); }, tasu:i => { MZ.tasu = i; MZ.kaki = {}; draw(1); $('.mz-ta2 input')?.focus(); },
  async kesut(i, b){ const r = await tkOkuru({k:'kesu', ...tkSaki(b.dataset.g, i)}); if (r.ok) go('goal/' + b.dataset.g); },
  /* 名前を書く欄にカーソルがあると、画面は描き直されない (osu.js の draw)。書きかけは MZ.kaki にあるので、外してよい */
  hazusu:(i, b) => { document.activeElement?.blur(); tkOkuru({k:'tantou', ...tkSaki(b.dataset.g, b.dataset.t), s:i, on:0}); }, masu:(i, b) => tkOkuru({k:'tantou', ...tkSaki(b.dataset.g, b.dataset.t), s:i, on:+(b.getAttribute('aria-pressed') !== 'true')}),
  wakeru:g => aiKiku(g, {k:'wake', g}),
  /* 提案を動かす */
  ugokasu(i, b){ const x = teiOf(i); if (!x || MZ.hajime.has(i)) return; const [mo, ef] = moB(x), w = shijiB(x).trim(); if (!w) { shirase({w:'頼む内容が空', dame:1}); return; } botHajime({an:x.id, n:x.bot.n, kata:x.k, g:x.g, shiji:w, mo, ef, yaku:x.bot.yaku, owari:x.bot.owari}, x.tid); },
  ima(i){ const x = teiOf(i), a = junS(x.ka)[0], mae = SHITA['seki:' + a]; const w = `${x.n}。\n${x.mae}。\n${x.ato.map(y => `・${y.n}: ${y.yaku}`).join('\n')}\nこの形にしてよいかを確かめて、残りの仕事を書き出してほしい。ほかのセッションは止めない。`; if (!mae?.[0].includes(w)) SHITA['seki:' + a] = kakiAru(mae) ? [`${mae[0].trimEnd()}\n\n${w}`, ...mae.slice(1)] : [w, [], null, []]; go('seki/' + a); },
  async yaranai(i){ if (MZ.bk === i) MZ.bk = ''; const r = await tkOkuru({k:'sute', i, on:1}, 1); if (r.ok) shirase({w:'この案を見送った。次に作り直すときも出さない', miokuri:1, undo:() => tkOkuru({k:'sute', i, on:0}, 1)}); },
  kesu(i){ MZ.jibun = MZ.jibun.filter(x => teiId(x) !== i); MZ.bk = ''; draw(1); },
  mouichido(i){ const { id, seki, t, mane, ...b } = BOTL().find(x => x.id === i); botHajime({...b, n:naS(b.n), an:''}, '', i); }
};      // ゴールの案と指示の分は、gosei.js が足す
document.addEventListener('click', e => { const b = e.target.closest('[data-mz]'); if (!b || b.disabled) return; e.preventDefault(); const f = b.dataset.f || `${b.closest('#mzT') ? '#mzT' : b.closest('#mzH') ? '#mzH' : b.closest('#mzM') ? '#mzM' : '#men'} [data-mz="${b.dataset.mz}"][data-i="${CSS.escape(b.dataset.i || '')}"]${b.dataset.t ? `[data-t="${CSS.escape(b.dataset.t)}"]` : ''}`; MACT[b.dataset.mz](b.dataset.i, b); if (document.activeElement === document.body) (b.dataset.f ? $(`[data-f="${CSS.escape(b.dataset.f)}"]`) : $(f))?.focus({preventScroll:true}); });
document.addEventListener('input', e => { const {mzs, mzk} = e.target.dataset || {}; if (mzs) MZ.shiji[mzs] = e.target.value; if (mzk) MZ.kaki[mzk] = e.target.value; });
document.addEventListener('toggle', e => { const i = e.target.dataset?.mzd; if (i) e.target.open ? MZ.ake.add(i) : MZ.ake.delete(i); }, true);
document.addEventListener('submit', e => { const h = e.target.dataset?.mzhen, t = e.target.dataset?.mztasu; if (!h && !t) return; e.preventDefault(); const k = {...MZ.kaki}; document.activeElement?.blur(); if (t) { if (!k.tasu?.trim()) return; const o = tkSaki(t, k.oya || ''); MZ.tasu = ''; MZ.kaki = {}; tkOkuru({k:'tasu', g:o.g, oya:o.i, n:k.tasu}); return; }
  MZ.hen = ''; MZ.kaki = {}; if (Object.keys(k).length) tkOkuru({k:'naosu', ...tkSaki(...h.split('/')), t:k}); else draw(1); });
document.addEventListener('change', e => { const {mzmo, mzef, mzk, mztan, mzfu, mzbun, g} = e.target.dataset || {}, v = e.target.value;
  if (mzmo) { const l = moMei('Claude', v); MZ.mo[mzmo] = [v, l?.[3].includes(MZ.mo[mzmo][1]) ? MZ.mo[mzmo][1] : l?.[2] || '']; draw(1); } if (mzef) MZ.mo[mzef] = [MZ.mo[mzef][0], v];
  if (mzk === 'st') { MZ.kaki.st = v; draw(1); } if (mztan && v) { document.activeElement?.blur(); tkOkuru({k:'tantou', ...tkSaki(...mztan.split('/')), s:v, on:1}); } if (mzfu && v) tkOkuru({k:'tantou', ...tkSaki(g, v), s:mzfu, on:1}); if (mzbun) tkOkuru({k:'bunya', g:mzbun, n:v}); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && e.target.closest?.('.mz-hn, .mz-ta2')) { e.stopPropagation(); MACT.henyame(); } }, true);
/* セッションのカードを、別のカードに重ねるとまとめる案になる。箱に重ねたときは、ほかの画面と同じくゴールを移す */
const kasaE = e => { const k = HIKU?.[0] === 'kaiwa' && e.target.closest?.('[data-kasa]'); return k && k.dataset.kasa !== HIKU[1] ? k : null; };
document.addEventListener('dragover', e => { const k = kasaE(e); $$('.mz-no').forEach(x => x !== k && x.classList.remove('mz-no')); if (!k) return; e.preventDefault(); e.stopImmediatePropagation(); $$('.noru').forEach(m => { m.classList.remove('noru'); delete m.dataset.noru; }); e.dataTransfer.dropEffect = 'move'; k.classList.add('mz-no'); }, true);
document.addEventListener('drop', e => { const k = kasaE(e); if (!k) return; e.preventDefault(); e.stopImmediatePropagation(); const a = HIKU[1], b = k.dataset.kasa; setTimeout(() => tsukuru(matomeruAn([a, b])), 30); }, true);
document.addEventListener('dragend', () => $$('.mz-no').forEach(x => x.classList.remove('mz-no')), true);

/* ---------- 新しいセッションを始めたあと。書いた文が「稼働中」の一番上とゴールの並びに入り、付くタスクが決まると、そのタスクへ移る ----------
   付けるタスクを選ぶのはサーバー (kinou/tsuke.py)。TK.tsuke = 選んでいる途中の会話 → ゴール、TK.tsukem = 頼みの文だけでは決められず、最初の報告を待っている会話
   KARI の 1 件 = {n 名前, a AI, mo モデル, ef effort, t 端末時刻 (秒), at サーバー時刻 (秒), w 送信文, g ゴール, tk 開いていたタスク, de 書く欄の場所, mae 頼む前から開いていた会話, id 会話の番号 (決まってから), ok 返事が届いた時刻}
   HAJIMETA = この画面で始めた会話 → {k 行の名前, g ゴール, t 番号が決まった時刻, zumi 付く先が決まった, nari 出たあと}
   TSUITA = 付く先が決まったばかりの会話 → {g ゴール, t タスク (空 = 決められなかった), ri 元の行の場所, deta 動かした} */
const HAJIMETA = new Map(), TSUITA = new Map(), HIKARI = new Map(), TOBUM = 520, HIKARUM = 1900, YOKU = 'cubic-bezier(.4,0,.1,1)';
let TSUT = 0, TSUTM = 0;                                                // この時刻までは、ゴールの並びを描き直さない (描き直すと、動きが途中で切れる)
const tsUgo = () => !YURU.matches && !TOME && !document.hidden && !okiku && !$('dialog[open]');
const tsKey = i => HAJIMETA.get(i)?.k || i, tsGyou = k => $(`.mz-tsk [data-ts="${CSS.escape(k)}"]`), goalKaku = () => { if (R().v === 'goal') draw(1); else if (IP) drawBar(); };

/* ---------- 稼働中の仮の行を、本物のセッションに替える ---------- */
const kariNuku = x => { const n = KARI.indexOf(x); if (n < 0) return false; KARI.splice(n, 1); return true; };
function hajimeta(i, x){
  if (HAJIMETA.has(i)) return;
  HAJIMETA.set(i, {k:'k' + x.t, g:x.g, t:Date.now()});
  const t = x.at ?? x.t + ZURE;
  if (t > (NBS.get(i) || 0) && nbTaisho(x.w, true)) nbOkutta(i, x.w, t, false, true);
}
/* 仮の行のセッションが一覧に届いたら、仮の行を外す。番号の無いうちは、頼んだあとに開いた同じ名前の物を探す。まだ動き出していなければ、8 秒までは仮の行のままにする */
function kariOwari(){
  KARI.filter(x => x.mae).forEach(x => { const z = x.id ? SK_.get(x.id) : [...SK_.values()].find(z => !x.mae.has(z.id) && !HAJIMETA.has(z.id) && (z.t === x.n || x.n?.endsWith('…') && z.t?.startsWith(x.n.slice(0, -1)))); if (!z || (z.st === 'hima' && Date.now() - (x.ok || Date.now()) < 8000)) return; hajimeta(z.id, x);
    if (nbYoyaku?.id === 'kari-' + x.t) nbYoyaku.id = z.id;
    kariNuku(x); });
}
/* 「頼む」の返事が届いた。始まったら、本物の行が出るまで仮の行を残す (90 秒まで) */
function kariKotae(x, r){
  if (r.ok && !r.mane && !r.hajimete) { x.id = r.id || ''; x.ok = Date.now(); if (x.id) hajimeta(x.id, x); kariOwari(); setTimeout(() => { if (kariNuku(x)) { drawIma(); goalKaku(); } }, 9e4); } else {
    if (nbYoyaku?.id === 'kari-' + x.t) nbYoyaku = null;
    kariNuku(x);
  }
  drawIma(); hajimeteDeta(); goalKaku();
}

/* ---------- 動き ---------- */
/* 行が開いて、下の行を押し下げる。字は、飛んできた文と入れ替わりに出る */
function akeru(li, osoku){ const h = li.offsetHeight; li.animate([{height:0}, {height:h + 'px'}], {duration:280, easing:YOKU}); li.firstElementChild.animate(osoku ? [{opacity:0}, {opacity:0, offset:.68}, {opacity:1}] : [{opacity:0}, {opacity:1}], {duration:osoku ? TOBUM + 120 : 280, easing:'ease-out'}); }
/* 書いた文が、書く欄から行へ移り、行のアイコンと名前に重なる。着く手前で薄くなる。b = 行、c = 行のアイコンの場所 (行を開く前に測った物) */
function tsTobasu(x, b, c){
  const a = x.de, f = document.createElement('div'), w = Math.min(320, a.width, Math.max(150, b.width - 24)); f.className = 'mz-tob'; f.setAttribute('aria-hidden', 'true'); f.innerHTML = `${ai(x.a, 16)}<b>${esc(x.n)}</b>`; f.style.cssText = `left:${a.left}px;top:${a.top}px;width:${w}px`; document.body.append(f);
  f.animate([{opacity:0}, {opacity:1, offset:.14}, {opacity:1, offset:.62}, {opacity:0}], {duration:TOBUM, fill:'forwards'});
  f.animate([{transform:'none'}, {transform:`translate(${c.left - 12 - a.left}px,${c.top + (c.height - f.offsetHeight) / 2 - a.top}px)`}], {duration:TOBUM, easing:YOKU, fill:'forwards'}).onfinish = () => f.remove();
}
/* 「頼む」を押したとき。飛ぶ先は 1 つだけ: 稼働中の行。それが見えない iPhone では、ゴールの並びの行 */
function kariUgoku(x){
  if (!tsUgo()) return; const l = $(`#seki [data-kr="${x.t}"]`), g = tsGyou('k' + x.t), li = l?.offsetParent ? l : g, b = li?.getBoundingClientRect(), c = li?.querySelector('.ai')?.getBoundingClientRect(); if (l?.offsetParent) l.firstElementChild.animate([{opacity:0}, {opacity:0, offset:.68}, {opacity:1}], {duration:TOBUM + 120, easing:'ease-out'}); if (g) { TSUT = Date.now() + TOBUM + 140; akeru(g, li === g); }
  if (c && x.de.width) tsTobasu(x, b, c);
}
/* 仮の行が本物に替わった。同じ場所なので、中身だけを静かに入れ替える */
function hajimeteDeta(){ HAJIMETA.forEach((h, i) => { if (h.nari || !SE.some(z => z.id === i)) return; h.nari = 1; const li = $(`#seki [data-li="${i}"]`); if (li?.offsetParent && tsUgo()) li.firstElementChild.animate([{opacity:.3}, {opacity:1}], {duration:360, easing:'ease-out'}); }); }
/* 付いたタスクの地の色が、少しの間だけ付く。描き直されても、続きから出す */
const hikaru = () => HIKARI.forEach((t, q) => { const n = Date.now() - t, e = $(q); if (n > HIKARUM) HIKARI.delete(q); else if (e && !YURU.matches && !TOME && !e._hk) { e._hk = 1; e.animate([{backgroundColor:'#dce9f8'}, {backgroundColor:'#dce9f8', offset:.5}, {backgroundColor:'rgba(220,233,248,0)'}], {duration:HIKARUM}).currentTime = n; } });

/* ---------- ゴールの並びの一番上。始めたばかりの会話と、付く先 ---------- */
const sagashi = (i, g) => TK.tsuke?.[i] === g || (h => !!h && !h.zumi && h.g === g && Date.now() - h.t < 5000)(HAJIMETA.get(i));
const tsukeL = g => hirakiG(g).filter(i => TSUITA.get(i)?.g === g || (taskL(g).length && sagashi(i, g)));
const tsukuW = (g, t) => `「${mei(taskL(g).find(x => x.id === t)?.n || '')}」に付`, ERANDE = '<small class="era1">付けるタスクを選んでいる</small>';
function tsukeHtml(g){
  const li = (k, at, ic, na, w, m) => `<li class="mzi-f" data-ts="${k}"><${at}>${ic}<span><b>${esc(na)}</b>${w}<small class="m">${m}</small></span></${at.split(' ')[0]}></li>`;
  const l = [...KARI.filter(x => x.g === g).map(x => li('k' + x.t, 'div', ai(x.a, 18, 1), x.n, x.tk ? `<small>${tsukuW(g, x.tk)}く</small>` : taskL(g).length ? ERANDE : '', `<span></span><span class="u">始めている <span data-kari="${x.t}"></span></span>`)),
    ...tsukeL(g).map(i => { const s = TSUITA.get(i); return li(tsKey(i), `a href="${s?.t ? `#goal/${g}/t-${s.t}` : kaiL(i)}" data-f="mzs-${i}"`, ai(moOf(i)[0], 18, hata(i) ? 1 : 0), naOf(i), !s ? ERANDE : s.t ? `<small>${tsukuW(g, s.t)}いた</small>` : '<small>頼みの文だけでは決められない。最初の報告が届いたら、もう一度選ぶ</small>', `<span>${moH(i)}</span>${imaKai(i)}`); })];
  return l.length ? `<ul class="mz-tsk">${l.join('')}</ul>` : '';
}
/* タスクの中身を読み直したとき。前は選んでいる途中で、いまは付いている会話を見つける。task.js の tkYomu1 が呼ぶ */
function tsukeMiru(mae){
  const ima = TK.tsuke || {}; new Set([...Object.keys(mae), ...[...HAJIMETA].filter(([, h]) => h.g && !h.zumi).map(x => x[0])]).forEach(i => {
    if (ima[i]) return; const h = HAJIMETA.get(i), g = mae[i] || h.g, l = taskL(g).filter(t => t.ka.includes(i)), t = l.find(t => !koOf(g, t).length) || l[0]; if (!t && !mae[i]) return; if (h) h.zumi = 1;
    if (!t && !TK.tsukem?.includes(i)) return; TSUITA.set(i, {g, t:t?.id || '', ri:tsGyou(tsKey(i))?.getBoundingClientRect()}); setTimeout(() => { if (TSUITA.delete(i) && R().v === 'goal') draw(1); }, 6000); });
}
/* 並びを描く前に呼ぶ。動いている間は描かずに、終わったら描く。ほかのゴールかタスクへ移ったときは、待たない */
const tsukeTome = kawari => { const n = TSUT - Date.now(); if (kawari || n <= 0) return false; clearTimeout(TSUTM); TSUTM = setTimeout(() => { if (R().v === 'goal') draw(1); }, n + 20); return true; };
/* 上の行が増えた・減った分だけ、読んでいる所がずれないようにする。tsukeTakasa = 描く前の高さ */
const tsukeTakasa = () => $('.mz-tsk')?.offsetHeight || 0, tsukeOkuri = (h0, kawari) => { const e = okuriE(), n = tsukeTakasa() - h0; if (e && n && !kawari && e.scrollTop > 60 + h0) e.scrollTop += n; };
/* 並びを描いたあとに呼ぶ。付いたタスクが見えていれば、行がそこへ移る。見えていなければ、上の行に行き先を 6 秒残す */
function tsukeUgoku(){
  const e = okuriE(), g = gid(); if (!e) return;
  TSUITA.forEach((s, i) => { if (s.deta || s.g !== g) return; const li = tsGyou(tsKey(i)); if (!li) return; s.deta = 1; if (!s.t) return;
    const q = `[data-f="mzt-${CSS.escape(s.t)}"]`, to = $(q)?.closest('.mzi-t'), oya = taskL(g).find(t => t.id === s.t)?.oya; if (!to) { HIKARI.set(`.mzi-g>h3:has([data-f="mzo-${CSS.escape(`${g}/${oya || 'hoka'}`)}"])`, Date.now()); return; }
    HIKARI.set(`.mzi-t:has(${q})`, Date.now()); const m = e.getBoundingClientRect(), r = to.getBoundingClientRect(), shita = Math.min(m.bottom, $('#shita').getBoundingClientRect().top || m.bottom); if (r.top < m.top || r.bottom > shita || !tsUgo()) return;
    TSUITA.delete(i); TSUT = Date.now() + TOBUM + 60; const h = li.offsetHeight, k = $(`[data-f="mzk-${CSS.escape(s.t)}-${i}"]`), a = s.ri, b = k?.getBoundingClientRect(); li.firstElementChild.style.visibility = 'hidden'; li.animate([{height:h + 'px'}, {height:0, borderColor:'transparent'}], {duration:300, delay:120, easing:YOKU, fill:'both'});
    if (!k || !a || a.bottom < m.top) return; k.style.cssText += 'position:relative;z-index:5'; k.animate([{transform:`translate(${IP ? 0 : a.left - b.left + 40}px,${a.top + (a.height - b.height) / 2 - b.top}px)`, boxShadow:'0 6px 16px rgba(10,18,28,.18)', backgroundColor:'#fff'}, {boxShadow:'0 6px 16px rgba(10,18,28,.18)', backgroundColor:'#fff', offset:.7}, {transform:'none'}], {duration:TOBUM, easing:YOKU});
  }); hikaru();
}
