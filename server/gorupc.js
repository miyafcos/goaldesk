/* ---------- PC のゴールの画面だけの物。並びは goruhyou.js と同じ。PC では、右の欄で報告を読み、下の欄でそのまま返事ができる ----------
   つかんで重ねる: セッション → タスク = 担当に付ける / タスク → まとまり = 移す。キー: ↑↓ で選ぶと右の欄が替わり、Enter で会話、←→ で閉じる・開く、Esc で選ぶのをやめる */

/* ---------- 頭。題・終わりの条件・状態のボタン、の 3 段。進みの帯は、頭の下の線を兼ねる ---------- */
function atamaHtml(g){
  const ari = haG(g.id).length;
  return `${seiDai(g)}${gwAtama(g, bunSel(g.id))}${seiMoto(g)}${ari ? `<div class="mzi-hd">${shiboC(g.id)}<div class="sg" role="group" aria-label="並べ方"><button data-mz="men" data-i="" aria-pressed="${!MZ.uke}">進み</button><button data-mz="men" data-i="1" aria-pressed="${MZ.uke}">受け持ち</button></div></div>` : ''}`;
}
/* 状態で絞っても、進みと受け持ちは替えない。どちらの並びでも、同じように絞れる */
MACT.shibo = i => { MZ.shibo = MZ.shibo === i ? '' : i; draw(1); };
MACT.men = i => { MZ.uke = !!i; draw(1); $('#mzT').scrollTop = 0; };
/* 開いている提案に出てくるタスクは、まとまりを開いて色を付ける */
function hitT(t){ const k = MZ.bk && teiZen().find(x => x.id === MZ.bk); return !!k && tj(t) !== 'done' && t.ka.some(i => k.ka.includes(i)); }
const hiraku0 = MACT.hiraku; MACT.hiraku = i => { hiraku0(i); if (MZ.bk) $('.mzi-t.hit')?.scrollIntoView({block:'nearest', behavior:YURU.matches ? 'auto' : 'smooth'}); };

/* ---------- 整える面は、押したボタンのそばに出す ---------- */
let MENB = null;
function men1Iti(b){
  if (b) MENB = b.getBoundingClientRect(); if (!MENB) return; MEN1.style.left = MEN1.style.top = '0px'; const r = MEN1.getBoundingClientRect(), y = MENB.bottom + 4;
  MEN1.style.left = Math.max(12, Math.min(MENB.right - r.width, innerWidth - r.width - 12)) + 'px'; MEN1.style.top = (y + r.height <= innerHeight - 12 ? y : Math.max(12, Math.min(MENB.top - r.height - 4, innerHeight - r.height - 12))) + 'px';
}
MEN1.addEventListener('keydown', e => { const d = {ArrowDown:1, ArrowUp:-1}[e.key]; if (!d) return; const l = [...MEN1.querySelectorAll('.mzi-na :is(button,a)')], n = l[Math.max(0, Math.min(l.length - 1, l.indexOf(document.activeElement) + d))]; if (n) { e.preventDefault(); n.focus(); } });

/* ---------- 選んだタスクの会話に、下の欄から返事をする ---------- */
/* 返事の相手。開いている担当のうち、要確認の会話を先にする */
function henjiSaki(t){ const l = junS(t.ka).filter(aru); return l.find(machi) || l[0] || ''; }
function tanIma(){ if (R().v !== 'goal' || !tkIma()) return ''; const t = taskL(gid()).find(t => t.id === tkIma()); return t ? henjiSaki(t) : ''; }
/* okuru.js の muki0 が呼ぶ。null なら、前と同じ「このゴールで」になる */
function taskMuki(){
  const i = tanIma(); if (!i) return null; const z = SK_.get(i), m = sekiMuki(i, JUN.includes('s-' + i) ? 's-' + i : undefined), n = `「${marume(naOf(i), 24)}」`, q = z.st === 'toi' ? z.toi.q.length : 0;
  return {...m, na:'担当の会話に', ph:z.yomu ? m.ph : z.st === 'kaku' ? `${n}が確認を求めている。会話を開いて答える` : q > 1 ? `${n}から質問が ${q} つ届いている。会話を開いて答える` : q ? `${n}への答えを書く` : sagyou(z) ? `${n}に、途中で伝えることを書く。作業は止まらない` : `${n}に返事を書く`};
}
/* 「新しいセッションに」に替えたときは、いま見ているゴールを選んでおく */
const atarashi0 = ACT.atarashi; ACT.atarashi = b => { if (tanIma() && !TOKU.includes(gid())) K.g = gid(); atarashi0(b); };
/* 担当の並び。返事の相手を先頭に出す */
function tanSaki(l){ const i = henjiSaki({ka:l}); return i ? [i, ...l.filter(x => x !== i)] : l; }
/* 右の欄に出す、その会話の「いま」。質問・確認・報告のどれか。送ったばかりの文も出す */
function houP(i){
  const z = SK_.get(i), ob = okubunHtml(i), a = w => `<a class="bt" href="#seki/${i}">${w}</a>`; if (!z) return ''; if (ob || !machi(i)) return ob ? `<div class="mzi-hk">${ob}</div>` : '';
  if (z.st === 'toi') return `<div class="mzi-hk"><h3>質問</h3>${z.toi.q.map(x => `<p>${hi(x.q)}</p>`).join('')}${a('会話を開いて答える')}</div>`;
  if (z.st === 'kaku') return `<div class="mzi-hk"><h3>AI が確認を求めている</h3>${z.q ? `<p>${hi(z.q)}</p>` : ''}${a('会話を開いて答える')}</div>`;
  const w = honbun(honRep(SK[i])); return w ? `<div class="mzi-hk"><h3>届いている報告</h3><div class="an yomu">${kumu(w, 0, 420)}</div></div>` : '';
}
/* 報告の中のファイル名は、右の欄では大きい画面で開く (osu.js の処理は、「要確認」で選んでいる件のファイルを探すため) */
document.addEventListener('click', e => { const b = e.target.closest?.('#mzM [data-fl]'); if (!b) return; e.preventDefault(); e.stopPropagation(); taba = ''; fairuMiru(b.dataset.fl, b.dataset.na || b.textContent); }, true);

/* ---------- 会話から、元のゴールへ戻る。gamen.js の monoHtml と drawBar が呼ぶ ---------- */
function karaIma(){ const r = R(), k = MZ.kara; return ['seki', 'kaiwa'].includes(r.v) && k?.i === r.a && GN[k.h.split('/')[1]] ? k : null; }
function karaL(){ const k = karaIma(); if (!k) return ''; const [, g, b] = k.h.split('/'), t = b?.startsWith('t-') && taskL(g).find(t => t.id === b.slice(2)); return `<p class="mzi-kr"><a href="#${k.h}">${IC.back}<span>${t ? `タスク「${mei(t.n)}」に戻る` : gid1(R().a) === g ? 'ゴールに戻る' : `ゴール「${mei(short(g))}」に戻る`}</span></a></p>`; }
/* 会話の題の下に出ているゴール */
function gid1(i){ return I['s-' + i]?.g || ''; }

/* ---------- キー ---------- */
const GYO1 = '#mzT :is(a[data-f^="mzt-"],.mzi-o,.mzi-f>a)'; let ERAT = 0;
/* 選んだタスクを右の欄に出す。続けて押している間は描かない。戻るボタンに 1 つずつ積まないように、アドレスだけ替える */
const eraT = a => { clearTimeout(ERAT); ERAT = setTimeout(() => { if (!a.isConnected || R().v !== 'goal') return; history.replaceState(null, '', a.getAttribute('href')); draw(); }, 130); };
document.addEventListener('keydown', e => {
  if (e.isComposing || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || R().v !== 'goal') return; const a = e.target.closest?.(GYO1), l = a && $$(GYO1), task = a?.matches('a[data-f^="mzt-"]'), ake = a?.getAttribute('aria-expanded');
  if (a && ['ArrowDown', 'ArrowUp'].includes(e.key)) { const n = l[l.indexOf(a) + (e.key === 'ArrowDown' ? 1 : -1)]; e.preventDefault(); if (!n) return; n.focus({preventScroll:true}); n.scrollIntoView({block:'nearest'}); if (n.matches('a[data-f^="mzt-"]')) eraT(n); else clearTimeout(ERAT); }
  else if (task && e.key === 'Enter') { const k = a.closest('.mzi-t').querySelector('.mzi-k[href]'); if (k) { e.preventDefault(); clearTimeout(ERAT); if (location.hash !== a.getAttribute('href')) history.replaceState(null, '', a.getAttribute('href')); k.click(); } }
  else if (a && e.key === 'ArrowLeft') { e.preventDefault(); if (ake === 'true') a.click(); else if (ake === null) a.closest('.mzi-g')?.querySelector('h3 .mzi-o')?.focus(); }
  else if (a && e.key === 'ArrowRight' && ake === 'false') { e.preventDefault(); a.click(); }
  else if (e.key === 'Escape' && tkIma() && !e.defaultPrevented && !$('dialog[open]') && !$('#gpop') && !e.target.closest?.('input,textarea,select,#kaku')) { const i = tkIma(); go('goal/' + R().a); setTimeout(() => $(`#mzT [data-f="mzt-${CSS.escape(i)}"]`)?.focus({preventScroll:true})); }
});

/* ---------- つかんで重ねる。HIKUT = つかんでいる物 {k:'se' か 'task', g, i} ---------- */
let HIKUT = null;
/* 重ねられる所。[要素, 出す言葉] */
const hikuT = e => { if (!HIKUT) return null; const {k, g, i} = HIKUT;
  if (k === 'se') { const s = e.target.closest?.('.mzi-t[data-tk]'); if (!s) return null; const [h, t] = s.dataset.tk.split('/'); return taskL(h).find(x => x.id === t)?.ka.includes(i) ? null : [s, 'ここに置くと、担当に付く']; }
  const s = e.target.closest?.('.mzi-g[data-oy]'); if (!s) return null; const [h, o] = s.dataset.oy.split('/'), t = taskL(g).find(x => x.id === i); return h !== g || !t || o === (t.oya || '') || (o && tkSaki(g, o).g !== tkSaki(g, i).g) || (!o && !t.oya) ? null : [s, o ? 'ここに置くと、このまとまりに移る' : 'ここに置くと、まとまりから出る']; };
const hikuNashi = () => $$('.mzi-nr').forEach(m => { m.classList.remove('mzi-nr'); delete m.dataset.nr; });
document.addEventListener('dragstart', e => {
  const q = s => e.target.closest?.(s), k = q('[data-hk1]'), s = q('#ima .se[data-seat]'), t = q('#mzT .mzi-t[data-tk] a[data-f^="mzt-"]'), h = q('.mz-w [data-hiku^="kaiwa/"]');
  HIKUT = k ? {k:'se', i:k.dataset.hk1} : s && !IP ? {k:'se', i:s.dataset.seat} : h ? {k:'se', i:h.dataset.hiku.slice(6)} : t ? {k:'task', g:t.closest('.mzi-t').dataset.tk.split('/')[0], i:t.closest('.mzi-t').dataset.tk.split('/')[1]} : null; if (!HIKUT || h) return;      // h は seiri.js が絵を付ける
  const n = HIKUT.k === 'se' ? naOf(HIKUT.i) : taskL(HIKUT.g).find(x => x.id === HIKUT.i)?.n || '', f = document.createElement('div'); e.dataTransfer.effectAllowed = 'copyMove'; e.dataTransfer.setData('text/plain', n);
  f.className = 'hikuf'; f.textContent = marume(n, 30); document.body.append(f); e.dataTransfer.setDragImage(f, 14, 18); setTimeout(() => f.remove(), 0);
});
document.addEventListener('dragover', e => { const s = hikuT(e), m = $('.mzi-nr'); if (m && m !== s?.[0]) hikuNashi(); if (!s) return; e.preventDefault(); e.dataTransfer.dropEffect = HIKUT.k === 'task' || HIKU ? 'move' : 'copy'; if (m !== s[0]) { s[0].classList.add('mzi-nr'); s[0].dataset.nr = s[1]; } });
document.addEventListener('drop', e => { const s = hikuT(e), h = HIKUT; if (!s) return; e.preventDefault(); hikuNashi(); HIKUT = null;
  if (h.k === 'se') { const [g, t] = s[0].dataset.tk.split('/'); tkOkuru({k:'tantou', ...tkSaki(g, t), s:h.i, on:1}); } else { const o = s[0].dataset.oy.split('/')[1]; tkOkuru({k:'naosu', ...tkSaki(h.g, h.i), t:{oya:o && tkSaki(h.g, o).i}}); } });
document.addEventListener('dragend', () => { HIKUT = null; hikuNashi(); });

/* ---------- いまの場所 BA。会話を、上のどのタブの中で開いているか ----------
   ゴールの画面から開いた会話は、稼働中か要確認に入っていれば「ゴール」のまま。ゴールの一覧が残り、左の欄がその会話のある側に替わる。
   どちらにも入っていない会話 (過去の会話と、確認が済んで止まっている会話) は「ログ」。
   決めるのは移動したときだけで、開いている間に会話の状態が変わっても、画面は動かさない。履歴にも残すので、戻る・読み込み直しでも同じ場所になる。
   BAG = 一覧で印を付けるゴール (ゴールの画面から開いたときは元のゴール、左の欄から開いたときは会話が入っているゴール)。
   BAS = 「セッション」で最後に見ていた会話。BAH = 最後に決めたときのアドレス */
let BA = 'seki', BAG = '', BAS = ranYomu('hd:bas') || '', BAH = '';
const KAIWAV = ['ban', 'seki', 'kaiwa'];
/* 要確認の、どの行に出ているか。会話の行が無く、同じ用件が成果物の行で出ている会話 (junKumu が 2 回出さない) は、その成果物の行 */
const youNo = k => JUN.includes(k) ? k : k.startsWith('s-') && (z => z && matsuS(z) && JUN.find(x => kaiwaOf(x) === z.id))(SK_.get(k.slice(2))) || '';
/* 開いている物が、左の欄のどちらに入っているか。'you' 要確認・'ima' 稼働中・'' どちらでもない */
function gawaIma(){ const k = cur(); return !KAIWAV.includes(R().v) || !k ? '' : youNo(k) ? 'you' : SE.some(z => z.id === kaiwaNo(k)) ? 'ima' : ''; }
const basOku = () => { BAS = cur(); ranOku('hd:bas', BAS); };
function baKimeru(){
  const {v} = R(), s = history.state, g = gawaIma();
  if (v === 'goal') { BA = 'goal'; BAG = gid(); }
  else if (!KAIWAV.includes(v)) BA = ['bot', 'settei'].includes(v) ? v : 'log';
  else if (s?.ba) { BA = s.ba; BAG = s.bag; }
  else {
    const x = I[cur()]; BA = !g ? v === 'ban' ? 'seki' : 'log' : BA === 'goal' ? 'goal' : v === 'kaiwa' ? 'log' : 'seki';
    if (BA === 'goal' && !karaIma() && x.g !== BAG && !kaiwaG(x, BAG)) BAG = G.some(y => y.id === x.g) ? x.g : 'mitei';
  }
  if (BA === 'seki' && g) basOku();
  BAH = location.hash; history.replaceState({...s, ba:BA, bag:BAG}, '');
}
/* タブの行き先。「ゴール」は、その中で会話を開いているなら、元のゴールの画面。「セッション」は、最後に見ていた会話 (左の欄から消えていたら、要確認の 1 件目) */
const goalSaki = () => karaIma()?.h || (BA === 'goal' && R().v !== 'goal' && BAG ? 'goal/' + BAG : 'goal');
const sekiSaki = () => { const i = BAS && kaiwaNo(BAS); return JUN.includes(BAS) ? 'ban/' + BAS : i && (youNo(BAS) || SE.some(z => z.id === i)) ? 'seki/' + i : 'ban'; };
/* 「セッション」のタブ。稼働中か要確認の会話を開いているときは、その会話のまま、ゴールの一覧だけを外す。ほかの画面からは、リンクの先 (sekiSaki) を「セッション」として開く */
document.addEventListener('click', e => {
  if (!e.target.closest?.('#tabs [data-ba=seki]') || e.ctrlKey || e.metaKey || e.shiftKey) return;
  if (!gawaIma()) { BA = 'seki'; return; }
  e.preventDefault(); if (BA === 'seki') return; BA = 'seki'; basOku(); history.pushState({ba:BA, bag:BAG}, '', location.hash); draw(1);
}, true);
addEventListener('popstate', () => { const s = history.state; if (location.hash === BAH && s?.ba && s.ba !== BA) { BA = s.ba; BAG = s.bag; draw(1); } });

/* ---------- 左の欄。見出しのタブで「稼働中」と「要確認」を切り替え、「両方」で並べる ----------
   HD = {ryou 両方を並べている, g 片方だけのときに出す側}。別の会話を開くと、その会話が入っている側に替わり、行に枠が付いて見える所まで動く */
const HDW = matchMedia('(max-width:1800px)');
const HD = {ryou:(ranYomu('hd:ryou') ?? (HDW.matches ? '0' : '1')) === '1', g:ranYomu('hd:g') === 'you' ? 'you' : 'ima'}, HDMEI = {ima:'稼働中', you:'要確認'};
/* 両方を、横に 2 列で並べているか。幅 1800px までは、左の 1 列の中で上下に分ける */
function hdYoko(){ return HD.ryou && !HDW.matches; }
const hdKazuE = g => $$(`.hd-t[data-gawa=${g}] b`).find(e => e.offsetWidth);
let HDT = null;      // 最後に描いたとき、左の欄が細い帯だったか
function hdKaku(){
  const tojita = HDT = document.body.classList.contains('t-hidari');
  document.body.dataset.hd = HD.ryou ? hdYoko() ? 'ryou yoko' : 'ryou tate' : HD.g;      // CSS が見る。両方を横に 2 列・両方を上下・片方 (you か ima)
  $$('.hd-t').forEach(e => { const g = e.dataset.gawa, on = HD.ryou || g === HD.g, b = e.firstElementChild; e.classList.toggle('on', on); b.disabled = HD.ryou && !tojita; b.setAttribute('aria-pressed', on); b.title = b.disabled ? '' : tojita ? `${HDMEI[g]}を開く` : on ? '' : `${HDMEI[g]}に切り替える`; });
  $$('.hd-r').forEach(b => { b.setAttribute('aria-pressed', HD.ryou); b.title = HD.ryou ? '片方だけにする' : '稼働中と要確認を並べる'; });
}
function hdKae(ryou, g){
  const f = document.activeElement?.closest?.('.hd-t,.hd-r'), na = f && (f.matches('.hd-r') ? '.hd-r' : `.hd-t[data-gawa=${f.dataset.gawa}] button`);
  Object.assign(HD, {ryou, g}); ranOku('hd:ryou', ryou ? '1' : '0'); ranOku('hd:g', g); hdKaku(); ranSoroe(); hdMiseru(); if (na) $$(na).find(e => e.offsetWidth && !e.disabled)?.focus();
}
/* 両方をやめるときは、開いている会話のある側を残す */
ACT.ryou = () => hdKae(!HD.ryou, (HD.ryou && gawaIma()) || HD.g);
document.addEventListener('click', e => {
  const t = e.target.closest?.('.hd-t'), g = t?.dataset.gawa; if (!t || e.target.closest('.iro')) return;
  if (document.body.classList.contains('t-hidari')) { HD.g = g; ranToji('hidari', false); hdKae(HD.ryou, g); } else if (!HD.ryou && g !== HD.g) hdKae(false, g);
});
HDW.addEventListener('change', () => { hdKaku(); ranSoroe(); });
/* 見出しの件数。1 秒ごとに ranIchi からも呼ばれる */
function hdKazu(){
  if (HDT !== document.body.classList.contains('t-hidari')) hdKaku();      // 閉じた・開いた・「広げる」で帯になった
  $$('.kazu').forEach(e => { irekae(e, kazuHtml()); irekae(e.previousElementSibling, `<i>${IC.ai}</i>稼働中`); });
  $$('.hd-t[data-gawa=you]').forEach(e => { const b = e.lastElementChild, w = String(hnKazu()); if (b.textContent !== w) b.textContent = w; b.classList.toggle('zero', !hnKazu()); irekae(e.firstElementChild, IC.you + '要確認'); });
  kazuKita();
}
const hdMiseru = () => { $('#you>.ki [aria-current]')?.scrollIntoView({block:'nearest'}); $('#ima .se.mite')?.scrollIntoView({block:'nearest'}); };
/* 要確認の一覧。draw の途中で、フォーカスを戻す処理と時刻を入れる処理より前に呼ぶ。kawaru = 別の物を開いた。
   見えていた「開いている行」が、あとから来た件に押されて外へ出るときは、見える所まで戻す */
function youKaku(kawaru){
  const g = kawaru ? gawaIma() : ''; if (g && !HD.ryou && g !== HD.g) { HD.g = g; ranOku('hd:g', g); hdKaku(); takasa(); }
  const e = $('#you>.ki'), h = retsuHtml() || '<p class="nai">いまは無い</p>'; if (e._h === h) return;
  const a = e.querySelector('[aria-current]')?.getBoundingClientRect(), u = e.getBoundingClientRect(), mie = !!a && a.top >= u.top && a.bottom <= u.bottom, sb = e._h ? suberu(e) : null, y = e.scrollTop;
  irekae(e, h); yrTakasa(); if (mie) e.querySelector('[aria-current]')?.scrollIntoView({block:'nearest'}); if (sb && e.scrollTop === y) sb(); setsu(e); fvZenbu(e); egaku(e, 1); tateru(e);
}
/* draw の最後に呼ぶ */
function hidariKaku(kawaru){
  const gn = document.body.classList.contains('gonaka'); $$('#men .ki :is(.mz-g,.mz-mt)').forEach(x => x.classList.toggle('gokoko', gn && (x.dataset.gd || 'mitei') === BAG));
  if (kawaru) { hdMiseru(); $('#men .ki .gokoko')?.scrollIntoView({block:'nearest'}); } ranIchi();
}
hdKaku();
