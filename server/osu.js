/* ---------- 版を見る。左右で前後の版へ、押している間は 1 つ前の版 ---------- */
let zm = null, taba = '';
/* iPhoneの全画面・ターミナル・全セッションでは書く欄を中に移す。開いている間の宛先 (ZS) は、その資料を作った会話 */
let ZS = '';
const SHITAO = $('#shita').parentElement, SHITAT = $('#shita').nextElementSibling, shitaHe = d => { const s = $('#shita'); if (d) { if (s.parentElement !== d) d.append(s); } else if (s.parentElement !== SHITAO) SHITAO.insertBefore(s, SHITAT); };
const tsukutta = i => { let r = '', m = -1; SEKI.forEach(s => { const f = kaiwaFairu(s).findLast(x => x[1] === i); if (f && f[0] > m) { m = f[0]; r = s.id; } }); return r; };
/* PC のファイルは #men と同じ行に置き換える。背後の欄は DOM に残し、キー操作の対象から外す */
let fileMae = null;
function zoomIre(h, s = ''){
  const z = $('#zoom'); akaKaeru(false); hiroModosu(); fvNokosu();
  kakiKae(() => {
    ZS = ''; shitaHe(); z.innerHTML = h;
    if (!IP && !z.querySelector(':scope>.tan')) {
      if (!fileMae) {
        fileMae = {focus:document.activeElement, scroll:[$('#men'), ...$$('#men *')].filter(e => e.scrollTop || e.scrollLeft).map(e => [e, e.scrollLeft, e.scrollTop])};
        $('#men').inert = true; $('#men').after(z); document.body.classList.add('fileMen');
      }
      const b = z.querySelector('[data-act=zx]'); b.removeAttribute('aria-label'); b.innerHTML = IC.back + '戻る'; z.firstElementChild.prepend(b);
      z.setAttribute('aria-label', z.querySelector('header b')?.textContent || '成果物'); if (!z.open) z.show(); b.focus({preventScroll:true});
    } else {
      if (!z.open) z.showModal(); shitaHe(z); if (IP) z.focus();
    }
    setsu(z); fvZenbu(z); kwBan(z); setPins();
    const m = muki(); ZS = s && (SK_.has(s) || SK[s]) && (!m || m.id !== s || m.t !== 'seki') ? s : '';
  });
  tatamu();
}
function fileModosu(){
  if (!fileMae) return;
  const z = $('#zoom'), {focus, scroll} = fileMae; fileMae = null;
  document.body.classList.remove('fileMen'); $('#men').inert = false; $('#oki').after(z); z.setAttribute('aria-label', '大きく見る');
  for (const [e, x, y] of scroll) if (e.isConnected) e.scrollTo(x, y);
  if (focus?.isConnected) focus.focus({preventScroll:true});
}
const ooki = (f, t, s = '') => f[0] === 'f' ? `<div class="fv" data-fv="${f[1]}" data-han="${t}"><p class="nai">開いている</p></div>` : f[0] === 'b' ? `<div class="kwn" data-id="${s}"><div class="an yomu" data-hk="h${t}">${osMd(kumu(f[1], 1))}</div></div>` : f[0] === 'g' ? fvTane('g' + f[1], `<div class="pg" data-pin data-img="g${f[1]}"><img src="g/${f[1]}.jpg" alt=""></div>`) : chibi(f);
function zoomu(k, n){ n = +n; const c = kusariOf(k); if (!c[n]) return; zm = [k, n]; const e = c[n], vs = c.map((_, i) => i).filter(i => c[i][0] === 'v'), i = vs.indexOf(n), y = c.slice(0, n).findLast(x => x[0] === 'y'), p = vs[i - 1], y2 = c[n + 1]?.[0] === 'y' ? c[n + 1] : null, hi1 = p !== undefined && e[3][0] === 'g' && c[p][3][0] === 'g';
  zoomIre(`<header>${taba !== '' ? `<button class="bt" data-taba="${taba}">${IC.back}一覧へ</button>` : ''}<b>${esc(I[k].name)}</b><span>${i + 1} 版　${esc(e[2])}　<time>${dt(e[1])}</time></span><span class="sp"></span><button class="bt" data-act="zx" aria-label="閉じる">${IC.x}</button></header><div class="zb"><button class="ya" data-z="${p ?? ''}" ${p === undefined ? 'disabled' : ''} aria-label="1 つ前の版">${IC.back}</button><div class="zz${e[3][0] === 'g' || e[3][0] === 'ok' ? '' : ' yomi'}">${ooki(e[3], e[1], e[4])}${hi1 ? `<div class="mae2">${chibi(c[p][3])}</div>` : ''}</div><button class="ya" data-z="${vs[i + 1] ?? ''}" ${vs[i + 1] === undefined ? 'disabled' : ''} aria-label="次の版">${IC.next}</button></div>
  <footer>${y && c[n - 1] === y ? `<div><small>この版の前の指示</small>${kotoba(y[2], y[3], y[1], y[4] === '赤字' ? 'aka' : '', y[5])}</div>` : '<div></div>'}${hi1 ? '<button class="bt" id="kura">押している間、1 つ前の版を見る</button>' : ''}${y2 ? `<div><small>この版への指示</small>${kotoba(y2[2], y2[3], y2[1], y2[4] === '赤字' ? 'aka' : '', y2[5])}</div>` : '<div></div>'}</footer>`, e[4]); }
/* ファイル 1 つを大きく見る */
function fairuMiru(k, n){ zm = null; const m = FM[ofK(k)]; zoomIre(`<header>${taba !== '' ? `<button class="bt" data-taba="${taba}">${IC.back}一覧へ</button>` : ''}<b>${esc(n)}</b>${m?.t ? `<span>${dt(mi(m.t))} に保存</span>` : ''}<span class="sp"></span><button class="bt" data-act="zx" aria-label="閉じる">${IC.x}</button></header><div class="zz yomi hitotsu">${ooki(['f', ofK(k), n], 1e9)}</div>`, tsukutta(ofK(k))); }
/* 時間の近い版をまとめて開く */
function tabaMiru(i){ const l = TABA[i]; if (!l) return; taba = i; zm = null; zoomIre(`<header><b>${esc(l[0].k ? short(I[l[0].k].g) : '成果物')}</b><span>${dt(l[0].e[1])} 〜 ${dt(l.at(-1).e[1])} の ${l.length} 個</span><span class="sp"></span><button class="bt" data-act="zx" aria-label="閉じる">${IC.x}</button></header><ul class="dk tabak">${l.slice(-60).reverse().map(x => `<li><button ${hirakuAt(x)}>${chibi(x.e[3])}<b>${esc(x.k ? I[x.k].name : x.e[2])}</b>${x.k ? `<span>${esc(x.e[2])}</span>` : ''}<time>${dt(x.e[1])}</time></button></li>`).join('')}</ul>`); }

/* 広げている間だけ欄をたたむ。端末に保存した欄幅と開閉には触れない */
let hiroMae = null;
function hiroTab(){
  if (!hiroMae || fileMae || hiroMae.yoko) return;
  const a = $('.mono>.ue');
  if (!a || $('#naka .fv,.ue [data-act=hirogeru]')) return;
  const h = `<button class="bt" data-act="hirogeru" title="元の幅に戻す" aria-label="元の幅に戻す">${IC.small}元の幅に戻す</button>`, g = a.querySelector('.gyou>.penb');
  if (g) g.insertAdjacentHTML('beforebegin', h); else a.insertAdjacentHTML('beforeend', h);
}
function hiroHaba(){
  if (!hiroMae) return;
  document.body.classList.toggle('t-hidari', innerWidth < 1800 || hiroMae.hidari);
  for (const k in RAN) ranKaku(k);
}
function hiroKaeru(b){
  if (IP) return; if (hiroMae) return hiroModosu();
  const a = document.body, s = $('#shita'), yoko = !!b.closest('.nara');
  hiroMae = {hidari:a.classList.contains('t-hidari'), yoko};
  a.style.setProperty('--hiro-w', s.offsetWidth + 'px');
  a.style.setProperty('--kw-w', ($('.kwn')?.offsetWidth || $('#naka')?.clientWidth || s.offsetWidth) + 'px');
  a.classList.toggle('hiroNara', yoko); a.classList.add('hiroi'); hiroHaba(); hiroTab(); fvHiroNa();
  hiroAwase();
}
function hiroModosu(){
  if (!hiroMae) return;
  const a = document.body; a.classList.toggle('t-hidari', hiroMae.hidari); hiroMae = null;
  a.classList.remove('hiroi','hiroNara'); a.style.removeProperty('--hiro-w'); a.style.removeProperty('--kw-w');
  $('.ue [data-act=hirogeru]')?.remove(); for (const k in RAN) ranKaku(k); fvHiroNa(); hiroAwase();
}
function hiroAwase(){
  const e = $(fileMae ? '#zoom' : document.body.classList.contains('hiroNara') ? '.nara' : '.mono');
  if (e && ugokuka()) e.animate([{opacity:.82},{opacity:1}], {duration:180, easing:'ease-out'});
  tatamu(); ranIchi(); tateru(); paintPins();
}
function saiteiEsc(){
  if (DG.on || NAO || $('#zoom>.tan') || $('#oki').open) return false;
  if (S.shusei) akaKaeru(false);
  else if (hiroMae) hiroModosu();
  else if (fileMae || $('#zoom').open) ACT.zx();
  else if (S.nara) ACT.narayame();
  else return false;
  return true;
}
addEventListener('keydown', e => {
  if (e.key !== 'Escape') return;
  if (e.isComposing || e.keyCode === 229) { e.stopImmediatePropagation(); return; }
  if (!e.repeat && saiteiEsc()) { e.preventDefault(); e.stopImmediatePropagation(); }
}, true);

/* ---------- 書く欄の裁定ボタン。中身を作り直さずに操作だけ切り替える ---------- */
function saiteiKaku(){
  const b = $('#saitei'), a = $('#zoom').open ? '#zoom .zz' : okiku ? '' : '#naka,.np>.naka';
  b.disabled = !a || !$(`:is(${a}) :is([data-pin],iframe,video,audio):not(.nao *)`);
  b.setAttribute('aria-pressed', S.shusei);
  $$('.penb').forEach(x => { x.disabled = b.disabled; x.setAttribute('aria-pressed', !!S.shusei); });
}
function akaKaeru(on){
  if (S.shusei === on) return;
  S.shusei = on; document.body.classList.toggle('saiteichu', on);
  setPins(); tatamu();
}
/* 押しただけでキーボードを開いたり、開いていた書く欄を閉じたりしない */
document.addEventListener('pointerdown', e => { if (e.target.closest?.('#saitei,.penb')) e.preventDefault(); });
/* タブが 1 行に入りきらないときは、ホイールで横に送る */
if (!IP) document.addEventListener('wheel', e => { const t = e.target.closest?.('.ftab'); if (!t || e.ctrlKey || !e.deltaY || t.scrollWidth <= t.clientWidth) return; e.preventDefault(); t.scrollLeft += e.deltaY; }, {passive:false});

/* ---------- 赤字の番号 ---------- */
/* 空の欄は字で呼べないので、行と列の名前で呼ぶ。列の名前は、欄の数が見出しの行と同じときだけ使う (つないだ欄があると、ずれるため) */
const ranNa = e => { if (e.dataset.ad) return `セル ${e.dataset.ad}`; const r = e.closest('tr'); if (!r) return '空の行'; const h = r.closest('table').rows[0], i = [...r.cells].indexOf(e.closest('td,th')), j = x => x?.textContent.trim().slice(0, 24) || '', a = i > 0 ? j(r.cells[0]) : '', b = h !== r && h.cells.length === r.cells.length ? j(h.cells[i]) : ''; return a || b ? `${a ? `「${a}」の行の` : ''}${b ? `「${b}」の列の` : ''}空のセル` : `表の ${r.rowIndex + 1} 行目、${i + 1} 列目の空のセル`; };
const karaRan = e => !e.dataset.img && !e.dataset.t && !e.textContent.trim() && !e.querySelector('img');

/* ---------- 描き直し ---------- */
/* これまでの流れは、いちばん新しい所 (右の端) を見せておく。古い分は横に送って見る */
const ksMigi = () => $$('.ks').forEach(e => { e.scrollLeft = e.scrollWidth; e.classList.toggle('nagai', e.scrollWidth > e.clientWidth + 4); });
/* 返事の表が幅に入らないときは、1 行を 1 かたまりにして縦に並べる。横へ動かす表は作らない */
const jisu = e => e.textContent.replaceAll('\u200b', '').trim().length;
const semai = t => { const p = t.parentElement, s = getComputedStyle(p); if (t.offsetWidth > p.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) + 1) return true;
  const d = [...t.querySelectorAll('th>div,td>div')], h = d[0] ? parseFloat(getComputedStyle(d[0]).lineHeight) : 1; return d.some(e => { const g = Math.round(e.offsetHeight / h); return g > 2 && jisu(e) / g < 4.5; }); };
const tateru = (r = document) => { let l = [...r.querySelectorAll('.an table')].filter(t => t.offsetWidth);
  l.forEach(t => { t.classList.remove('tate', 'oreru'); if (t.dataset.hyouhaba) return; t.dataset.hyouhaba = 1; const r = [...t.rows]; [...r[0].cells].forEach((_, i) => { const c = r.map(x => x.cells[i]).filter(Boolean), m = Math.max(...c.map(jisu)); if (m <= 10) c.forEach(x => x.classList.add(m <= 5 ? 'tan5' : 'tan10')); }); });
  for (const k of ['oreru', 'tate']) { l = l.filter(semai); l.forEach(t => t.classList.add(k)); }
  l.forEach(t => { if (t.style.getPropertyValue('--mi')) return; const m = [...(t.tHead?.querySelectorAll('th>div') ?? [])]; t.style.setProperty('--mi', Math.min(8, Math.max(2, ...m.map(jisu))) * 13 + 2 + 'px');
    m.forEach((d, i) => [...t.tBodies[0].rows].forEach(r => { const c = r.cells[i]; if (!c) return; c.dataset.h = d.textContent.trim(); c.classList.toggle('ori', d.classList.contains('ori')); })); }); };
document.addEventListener('toggle', e => { if (e.target.open) tateru(e.target); }, true);
const NARA = '<section class="nara" aria-label="前提"></section>', KATA = IP ? {gk2:'<section class="mono" aria-label="中身"></section><aside class="kimeru" aria-label="決める"></aside>', gk1:'<div class="gp"></div>', zen:'<div class="zen1"></div>'} : {gk2:'<div class="gk"><nav class="ki" aria-label="ゴール"></nav><div class="dai"><section class="mono" aria-label="中身"></section>' + NARA + '<aside class="kimeru" aria-label="決める"></aside></div></div>', gk1:'<div class="gk"><nav class="ki" aria-label="ゴール"></nav><div class="gp"></div></div>', zen:'<div class="zen1"></div>'};
let mae = '', MK = 'new', ICHI = 0, LOGT = 0; const SHITA = {}, OKUTTERU = new Map(), mkey = () => {
  const m = muki();
  if (!m) return 'new';
  // 宛先が同じゴールでも、子タスクへの新しい頼みは別の下書きにする。
  const task = m.t === 'goal' && !m.k && R().v === 'goal' && tkHa();
  if (task) return 'goal-task:' + JSON.stringify([m.id, task]);
  return m.t + ':' + (m.k && m.k !== 's-' + m.id ? m.k : m.id);
};   // 書きかけは、宛先ごとに分けて残す。同じ席なら、「あなたの番」と席の画面で同じ書きかけを出す
/* いま見せている物の印。押したときに、画面に出ている物と中身が食い違っていないかを確かめる */
const fudaIma = () => { const k = cur(), z = sekiN(I[k]?.seki); return [k, z?.st, z?.toi?.id, SHOU[z?.id]?.i, SHOU[z?.id]?.b, SHOU[z?.id]?.ci, OKURI.has(k)].join(); };
/* MOTO = 稼働中へ移る直前に開いていた、要確認の件。一覧に点線の枠で残す */
let MOTO = '', HIRA = ['', 0];      // HIRA = いま開いている物と、開いた時刻
function draw(same){
  if (same === 1 && (HIKU || OSITERU || document.activeElement?.matches?.('.hen'))) { KAKUMACHI = 1; return; } KAKUMACHI = 0;      // 名前を書いている間・動かしている間は、描き直さない。終わったら描く
  /* 何も選んでいないとき・選んでいた物が並びから外れたときは、並びの同じ場所の物をアドレスに入れる */
  if (OKUK && (R().v !== 'ban' || R().a !== OKUK)) OKUK = '';      // ほかの物を開いた
  /* 通知やリンクで開いた会話が、要確認にもう無い (ほかの端末で答えたか、読んだ)。まだ開いているセッションなら、並びの隣の物ではなく、その会話を出す。開いたあとに自分で触っていれば、いつものとおり隣へ進む */
  const rt = R(); if (rt.a !== HIRA[0]) HIRA = [rt.a, Date.now()];
  if (!IP && rt.v === 'ban' && /^s-/.test(rt.a) && !JUN.includes(rt.a) && !okuK(rt.a) && SK_.has(rt.a.slice(2)) && SAWATTA < HIRA[1] && Date.now() - HIRA[1] < 15e3) history.replaceState(null, '', '#seki/' + rt.a.slice(2));
  const r0 = R(), kaki = !IP && r0.v === 'ban' && !r0.a && MK === 'new' && !!$('#bun').value.trim(); if (!IP && r0.v === 'ban' && JUN.length && !JUN.includes(r0.a) && !okuK(r0.a)) history.replaceState(null, '', `#ban/${JUN[Math.min(r0.a ? ICHI : 0, JUN.length - 1)]}`); if (!IP && r0.v === 'goal' && !r0.a && G.length) history.replaceState(null, '', `#goal/${goalHajime()}`);
  const r = R(), m = $('#men'), f = document.activeElement?.dataset?.f, key = r.v + '/' + (r.a || '') + (r.v === 'log' || r.v === 'goal' || r.v === 'settei' ? '/' + (r.b || '') + (r.v === 'log' ? '/' + (r.c || '') : '') : '') + (xkNaka() ? '/k/' + r.c : ''), kawaru = mae !== key; if (r.v === 'ban' && !okuK(r.a)) ICHI = Math.max(0, JUN.indexOf(r.a)); if (kawaru) {
    if (fileMae) ACT.zx(); naoTojiru(1); akaKaeru(false); hiroModosu(); kwYomi = null;
    const k = $('#naka')?.dataset.k;
    if (k && tabTsuika.some(f => tabId(k, f) === S.tab[k]?.i)) delete S.tab[k];
    tabTsuika = [];
  }
  if (kawaru && mae && kaki) K.atarashi = true;      // 「あなたの番」が空の間に新しい頼みを書いていて、番の物が来た。書きかけの宛先は、新しい席のままにする
  else if (kawaru && mae) { const b = $('#bun'); SHITA[MK] = kakiIma(); K.atarashi = false; S.motto = {}; S.nara = null; MK = mkey(); [b.value, S.pins, K.dg = null, S.ten = []] = SHITA[MK] || ['', []]; drawTenpu(); if (!S.pins.length && !S.tab[cur()]?.era) delete S.tab[cur()]; }
  if (r.v === 'seki' && SK_.has(r.a) && !I['s-' + r.a]) I['s-' + r.a] = imaKoto(SK_.get(r.a));
  if (r.v === 'kaiwa' && SK[r.a]) I['s-' + r.a] = SK_.has(r.a) ? imaKoto(SK_.get(r.a)) : owaKoto(SK[r.a]);
  if (r.v === 'ban' && okuK(r.a)) { const i = kaiwaNo(r.a); if (!I['s-' + i] && (SK_.has(i) || SK[i])) I['s-' + i] = SK_.has(i) ? imaKoto(SK_.get(i)) : owaKoto(SK[i]); }
  if (r.v === 'ban') MOTO = r.a; else if (r.v !== 'seki') MOTO = ''; if (!IP && kawaru) baKimeru();
  /* bot の画面は #men の外 (#bzmen) に、bot/ga/ のファイルが描く。body の bz の間は #men と書く欄を隠す (bot/ga/bot.css) */
  if (r.v === 'bot' && kawaru) { if (DG.on) dgTojiru(); document.body.classList.add('bz'); }
  else if (r.v !== 'bot' && document.body.classList.contains('bz')) { window.BZ?.leave(); document.body.classList.remove('bz', 'bz-app'); }
  /* PC: ゴールの画面から開いた会話には、ゴールの一覧を残す (gonaka)。欄の位置と幅が動かないように、並べ方 (data-v) もゴールと同じ物を使う。要確認の一覧は左の欄にあるので、要確認と稼働中の並べ方は同じ */
  const gn = !IP && BA === 'goal' && r.v !== 'goal' && !!cur() && (r.v !== 'seki' || SK_.has(r.a)); document.body.classList.toggle('gonaka', gn);
  document.body.dataset.v = gn ? 'goal' : !IP && r.v === 'ban' && cur() ? 'seki' : r.v; document.body.classList.toggle('seichu', seiIma()); document.body.classList.toggle('nashi1', r.v === 'ban' && !JUN.length && !okuK(r.a)); document.body.classList.toggle('task', r.v === 'goal' && !!I[r.b]);
  const k = cur(), fu = fudaIma(); if (fu !== FUDA) { const betsu = fu.split(',')[0] !== FUDA.split(',')[0]; FUDA = fu; if (Date.now() - ERANDA > 400) { KAWATTA = Date.now(); if (betsu) KAWARIS = KAWATTA; } }
  const kata = (r.v === 'ban' || (r.v === 'seki' && SK_.has(r.a)) || (r.v === 'kaiwa' && SK[r.a])) && k ? 'gk2' : r.v === 'goal' ? I[r.b] ? 'gk2' : 'gk1' : 'zen'; if (m.dataset.kata !== kata) { const ki = IP ? null : $('#men .gk>.ki'), y = ki?.scrollTop; m.innerHTML = KATA[kata]; m.dataset.kata = kata; const n = ki && $('#men .gk>.ki'); if (n) { n.replaceWith(ki); ki.scrollTop = y; } }      // ゴールの一覧は、同じ物を使い続ける (スクロールの位置を保つ)
  const sa = (q, h) => { const e = $('#men ' + q); if (!e) return; const sb = (q === '.ki' || (IP && q === '.zen1' && r.v === 'ban')) && e._h && e._h !== h ? suberu(e) : null, c = irekae(e, h); if (sb) sb(); if (c === 2) NOBIL.forEach(x => { setsu(x); egaku(x, 1); }); else if (c) { setsu(e); fvZenbu(e); egaku(e, 1); tateru(e); } if (kawaru && q !== '.ki') e.scrollTop = 0; if (q === '.gp' && c) ksMigi(); };
  /* 中身 (#naka) が同じなら、上の題とタブだけを差し替える。読んでいる所・流れている動画・開いた HTML を、はじめに戻さないため */
  const saMono = h => { const e = $('#men .mono'), i = h.indexOf('<div class="naka"'), a = h.slice(0, i), b = h.slice(i), n = $('#naka'), mada = !!n && e._b !== b && naoNaka(n);
    if (!mada && (e._b !== b || !n)) { if (!kawaru) kwNokosu(); fvNokosu(); e.innerHTML = h; setsu(e); fvZenbu(e); egaku(e, 1); tateru(e); setPins(); }
    else if (e._a !== a) { while (n.previousSibling) n.previousSibling.remove(); n.insertAdjacentHTML('beforebegin', a); setsu(e); egaku(e, 1); }
    e._a = a; if (!mada) e._b = b; if (kawaru) e.scrollTop = 0;
    if (!mada) {
      const b = e.querySelector('.ftab [aria-selected=true]');
      if (IP && !GD_LAYOUT.tablet) ipTabView(b);
      else if (b && b.parentElement.scrollWidth > b.parentElement.clientWidth) {
        const t = b.parentElement, a = t.firstElementChild;
        t.scrollLeft = b.offsetLeft - t.offsetLeft - 8 - (IP || a === b ? 0 : a.offsetWidth + 20);
      }
    }
    hiroTab(); saiteiKaku(); };
  if (!IP) youKaku(kawaru);
  if (kata === 'zen') { const h = r.v === 'bot' ? '' : r.v === 'settei' ? sttHtml(r) : r.v === 'log' ? r.a === 'hi' ? hiHtml(r.b, r.c) : r.a === 'kime' ? kimeHtml(r.b) : r.a === 'kai' ? kaiHtml(r.b) : logHtml() : r.v === 'kaiwa' ? `<div class="kara"><${IP ? 'h2' : 'h1'}>この会話は、ログに無い</${IP ? 'h2' : 'h1'}></div>` : r.v === 'seki' ? tojitaHtml(r.a) : r.v === 'sagasu' ? sagasuHtml(r.a) : r.v === 'ima' ? '' : IP && JUN.length ? ichiHtml() : karaHtml(); sa('.zen1', h); LOGT = Date.now(); }
  else { if (!IP) sa('.ki', gn || r.v === 'goal' ? kiHtml() : ''); if (kata === 'gk1') sa('.gp', goalHtml(gid())); else { if (xkNaka()) xkNakaKaku(r.a, saMono); else { saMono(monoHtml(k)); kwKaku(k); } const ok = r.v === 'ban' && okuK(k), oi = ok ? kaiwaNo(k) : r.a, ki = (r.v === 'ban' && !ok) || JUN.includes(k), n = !!S.nara; sa('.kimeru', (h => IP && I[k]?.seki ? h.replace(/(?=<section class="yk">)|$/, () => teiHtml(I[k].seki)) : h)(ki ? toiDai(kimeruHtml(k)).replace(/(?=<section class="yk">)|$/, () => I[k]?.seki ? '<section id="shai"></section>' : '') : ok || ['seki', 'kaiwa'].includes(r.v) ? SK_.has(oi) ? imaRan(SK_.get(oi)) : owaRan(SK[oi]) : atoHtml(gid(), k))); $('.kimeru').classList.toggle('ato2', !ki && !IP); hnNaraKaku(); if (document.body.classList.contains('narabe') !== n) { document.body.classList.toggle('narabe', n); tatamu(); tateru(); chijimeru(); takasa(); setPins(); } } }
  sttAwase(r, kawaru);
  if (kata !== 'gk2') document.body.classList.remove('narabe'); taskEgaku();
  if (kawaru) { m.scrollTop = 0; $('#men .ki [aria-current]')?.scrollIntoView({block:'nearest'}); }
  if (f && document.activeElement?.dataset?.f !== f) yrMieru($(`[data-f="${CSS.escape(f)}"]`))?.focus({preventScroll:true});
  mae = key; hnShitaKaku(); kakoIru(); if (r.v === 'kaiwa') kakoRep(r.a); nobasuYotei(); drawBar(); drawKaku(); drawNote(); egaku(m, 1); xkEgaku(); nagare(); if (kawaru && r.v === 'bot') window.BZ?.draw(); if (!TANT && $('[data-tan]')) tanMawaru();
  $$('#seki .se').forEach(e => e.classList.toggle('mite', ((r.v === 'seki' || (!IP && r.v === 'kaiwa')) && e.dataset.li === r.a) || (r.v === 'ban' && okuK(r.a) && e.dataset.li === kaiwaNo(r.a)) || (r.v === 'goal' && !!I[r.b] && liveOf(r.b)?.id === e.dataset.li))); if (!IP) hidariKaku(kawaru);
}
/* ---------- コピー。折り返しのために入れた見えない字は混ぜない ---------- */
const nuku = s => s.replace(/[\u200b\u2060]/g, '').replace(/\u00a0|&nbsp;/g, ' ');
document.addEventListener('copy', e => { const s = getSelection(); if (e.target.closest?.('textarea,input') || !s.rangeCount || !/[\u200b\u2060\u00a0]/.test(String(s))) return; const d = document.createElement('div'); d.append(s.getRangeAt(0).cloneContents()); e.clipboardData.setData('text/plain', nuku(String(s))); e.clipboardData.setData('text/html', nuku(d.innerHTML)); e.preventDefault(); });
async function utsusu(t){
  try { await navigator.clipboard.writeText(t); return true; }
  catch { const a = document.createElement('textarea'); a.value = t; a.style.cssText = 'position:fixed;opacity:0'; document.body.append(a); a.select(); const ok = document.execCommand('copy'); a.remove(); return ok; }
}

/* ---------- 押したとき ---------- */
['pointermove', 'pointerdown', 'wheel', 'keydown', 'touchmove'].forEach(n => addEventListener(n, () => { SAWATTA = Date.now(); }, {passive:true, capture:true}));
const ACT = {
  oki(){ if (fileMae) ACT.zx(); akaKaeru(false); hiroModosu(); kakiKae(() => { okiku = !okiku; }); dgYomu(); drawOki(); }, okinarabi(b){ ranOku('oki-narabi', b.dataset.n || null); $$('[data-act=okinarabi]').forEach(x => x.setAttribute('aria-pressed', x === b)); okiKaku(); nagare(); }, shizu(){ go('seki/' + SE.find(shizuka).id); }, zx(){ $('#zoom').close(); zoomShimau(); }, async notej(b){ const ok = await utsusu(NOTES[b.dataset.n].ji); b.textContent = ok ? 'コピーした' : 'コピーできなかった'; }, note(b){ const n = NOTES[b.dataset.n]; if (n?.mi) miSumi(n.mi); noteKesu(x => x === n); drawNote(); }, undo(b){ const n = NOTES[b.dataset.n]; noteKesu(x => x === n); n.undo(); drawNote(); }, nsuru(b){ const n = NOTES[b.dataset.n]; noteKesu(x => x === n); n.suru[1](); },
  hikkoshi, hikihoka, hikiyame,
  atarashi(){ muki2(true); }, modosu(){ muki2(false); }, motto(b){ S.motto[b.dataset.m] = 1; draw(1); },
  toizen(b){ b.classList.toggle('zen'); }, yonda(){ yonda(cur()); }, sunda(){ sunda(cur()); }, tomeru(b){ const id = b.dataset.sid; if (id === kaiwaNo(cur()) && SK_.has(id)) tomeru(id); }, tsuzukeru(b){ const id = b.dataset.sid; if (id === kaiwaNo(cur()) && SK_.has(id)) todokeru(sekiMuki(id, R().v === 'seki' ? undefined : cur()), 'api/okuru', {s:id, w:'続けて'}, '続けて', null); },
  kotaeru(){ const z = sekiN(I[cur()].seki); kotaeOkuru(z.id, z.toi.q.map((_, n) => [n, kotaeNow(z)[n]])); },
  dougu(){ DG.on ? dgTojiru() : dgAkeru(); }, henmiru(){ HS.i = K.dg.hen.i; DG.hi = 'hen'; DG.on ? drawDg() : dgAkeru(); }, henhazusu(){ K.dg = K.dg.k === 'hen' ? null : {...K.dg, hen:undefined}; drawKaku(); $('#bun').focus(); }, dghazusu(){ K.dg = K.dg.hen ? {k:'hen', n:'', na:K.dg.hen.n, s:'この編成に頼むことを書く', hen:K.dg.hen} : null; drawKaku(); $('#bun').focus(); }, dgna(){ naKaeru(); }, tanmatsu(b){ tanmatsu(b.dataset.tm); }, narayame(b){ hnYame(b?.dataset.i); }, saigo(){ const e = kwHako(), y = e.scrollHeight - e.clientHeight; KWSAWA = true; if (y - e.scrollTop > 2400) e.scrollTop = y - 1200; e.scrollTo({top:e.scrollHeight, behavior:YURU.matches ? 'auto' : 'smooth'}); },
  hirogeru(b){ hiroKaeru(b); },
  saitei(){ if (!$('#saitei').disabled) akaKaeru(!S.shusei); },
  vpin(b){ if (!akaOn(b)) return; const v = vOf(b); v.pause(); const p = pinTasu({k:`${akaMae(b)}v${S.pins.length}_${Date.now() % 1e6}`, v:v.currentTime}, b); if (p) bamenUtsusu(v, p).catch(() => {}); },
  vkara(b){ if (!akaOn(b)) return; const o = b.closest('.fv').querySelector('.obi2'), v = vOf(b); if (o._kara === undefined) { o._kara = v.currentTime; obiNaoshi(); return; } const [x, y] = [o._kara, v.currentTime].sort((p, q) => p - q); delete o._kara; v.pause(); if (y - x > .3) kukanAka(o, x, y); obiNaoshi(); }
};
/* 質問の選択肢。1 問で 1 つ選ぶ物は、押すと答えになる */
function erande(b){ const [n, i] = b.dataset.ko.split(':').map(Number), z = sekiN(I[cur()].seki), q = z.toi.q; if (q.length === 1 && !q[0].m) { kotaeOkuru(z.id, [[0, [i]]]); return; }
  const y = kotaeNow(z), a = Array.isArray(y[n]) ? y[n] : []; y[n] = q[n].m ? a.includes(i) ? a.filter(x => x !== i) : [...a, i].sort() : [i]; draw(1); $(`[data-ko="${n}:${i}"]`)?.focus(); }
/* 「止める」は急ぐので、同じセッションの様子が替わっただけなら受ける。断るのは、別のセッションに替わった直後 (KAWARIS) と、送った直後の 0.5 秒 (送るボタンの 2 度押しが当たる) だけ */
let KAWARIS = 0; const tomeHayai = b => Date.now() - KAWARIS < 500 || imaS() - (OKURI.get('s-' + b.dataset.sid)?.[0] || 0) < .5;
/* 答える・送る・外すボタンは、続けて 2 回押したときの 2 回目と、見ている物がひとりでに替わってから 0.5 秒の間は受けない。2 回目は、替わって出てきた次の物に当たる */
const IKKAI = '[data-hn],[data-hnr],[data-ko],[data-kotae],[data-era],' + ['tsuzukeru', 'kotaeru', 'yonda', 'sunda', 'tomeru'].map(a => `[data-act=${a}]`).join(); let FUDA = '', KAWATTA = 0, ERANDA = 0;
document.addEventListener('click', async e => {
  const q = s => e.target.closest(s); let b; if (q('a[href^="#"]')) ERANDA = Date.now(); const tm = q('[data-act=tomeru]'); if (q(IKKAI) && (e.detail > 1 || (tm ? tomeHayai(tm) : Date.now() - KAWATTA < 500))) { e.preventDefault(); return; } if (!tm && q(IKKAI) && FUDA !== fudaIma()) { e.preventDefault(); kawattaN(); return; }
  if (b = q('[data-act]')) { e.preventDefault(); ACT[b.dataset.act](b); }
  else if (b = q('[data-ko]')) erande(b);
  else if (b = q('[data-kotae]')) ktOsu(b);
  else if (b = q('[data-era]')) shouErabu(b);
  else if (b = q('[data-ii]')) { const t = $('#bun'); kakiKae(() => { K.atarashi = false; }); t.value = (t.value.trim() ? t.value.trimEnd() + '\n' : '') + b.dataset.ii; t.focus(); nobiru(); drawKaku(); }
  else if (b = q('[data-tab]')) { const [k, n] = b.dataset.tab.split(':'); tabEra(k, +n); draw(1); }
  else if (b = q('[data-fl]')) {
    const i = b.dataset.fl, n = b.dataset.na || b.querySelector('b')?.textContent || b.textContent;
    if (!(q('#naka,.kwn[data-kw]') && !q('#zoom') && tabHiraku(i, n))) { if (!q('#zoom')) taba = ''; fairuMiru(i, n); }
  }
  else if (b = q('[data-ookii]')) { taba = ''; fairuMiru(b.dataset.ookii, b.dataset.na); }
  else if (b = q('[data-taba]')) tabaMiru(+b.dataset.taba);
  else if (b = q('[data-zoom]')) { if (!b.closest('#zoom')) taba = ''; zoomu(...b.dataset.zoom.split('/')); }
  else if (b = q('[data-z]')) b.dataset.z && zoomu(zm[0], b.dataset.z);
  else if (b = q('[data-sheet]')) { const [j, i] = b.dataset.sheet.split(':'), k = ofK(j); FM[k].i = +i; ofKaku(k, 1); }
  else if (b = q('[data-basho]')) bashoUtsusu(b);
  else if (b = q('[data-fhiraku]')) fairuHiraku(ofK(b.dataset.fhiraku));
  else if (b = q('.bd[data-ban]')) pinKesu(+b.dataset.ban);
  else if ((b = q(`:is(${AKABA}) [data-pin]`)) && akaOn(b) && !q('a,select,summary,button,input,textarea') && !String(getSelection()) && Date.now() - KAKOT > 300 && !b.closest('.nao')) pinSuru(b, e);
  else if (b = q('.tl[data-lane]')) { const r = b.getBoundingClientRect(), [D0, D1] = HABA(); go(`log/hi/${Math.min(D1 / 1440 - 1, Math.floor((D0 + (e.clientX - r.left) / r.width * (D1 - D0)) / 1440))}/${b.dataset.lane}`); }
  if (fileMae && q('#bar a,#ima a')) ACT.zx(); if (q('#oki a')) { okiku = false; drawOki(); } if (q('#zoom a[href^="#"]')) $('#zoom').close();
});
/* 選び直すと欄を描き直すので、フォーカスが外れる。iPhone 版では欄まで閉じるため、開き直してから戻す */
const kakuModosu = s => { $('#kaku').classList.add('ake'); $(s)?.focus({preventScroll:true}); };
document.addEventListener('change', e => { const t = e.target, d = t.dataset;
  if (t.id === 'km') { moErabu(t.value); kakuModosu('#km'); } else if (t.id === 'kq') { moErabu(null, t.value); kakuModosu('#kq'); } else if (t.id === 'kg') K.g = t.value;
  else if (d.shibo) { go(d.shibo + (t.value ? '/' + t.value : '')); setTimeout(() => $('[data-shibo]')?.focus()); } });
document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && e.target.closest?.('#kaku') && !e.isComposing && (e.ctrlKey || e.metaKey)) { e.preventDefault(); if (!e.repeat) okuru(); }
  else if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('[data-pin]') && akaOn(e.target) && !e.target.closest('.nao')) { e.preventDefault(); pinSuru(e.target); }
  else if (['ArrowDown','ArrowUp'].includes(e.key) && e.target.matches?.('[data-pin]') && akaOn(e.target) && !e.target.closest('.nao')) { const l = [...e.target.closest(AKABA).querySelectorAll('[data-pin][role=button]')].filter(x => x.getClientRects().length), n = l[l.indexOf(e.target) + (e.key === 'ArrowDown' ? 1 : -1)]; if (n) { e.preventDefault(); e.target.tabIndex = -1; n.tabIndex = 0; n.focus(); } }
  else if (['ArrowDown','ArrowUp'].includes(e.key) && e.target.matches?.('.ki a')) { const l = [...e.target.closest('.ki').querySelectorAll('a')].filter(x => x.offsetWidth), n = l[l.indexOf(e.target) + (e.key === 'ArrowDown' ? 1 : -1)]; if (n) { e.preventDefault(); n.focus(); } }
  else if (e.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) { e.preventDefault(); $('#sagasu').focus(); }
  else if ($('#zoom').open && !NAO && !e.target.closest?.('textarea,input,select') && ['ArrowLeft','ArrowRight'].includes(e.key)) {
    const b = $$('#zoom .ya')[e.key === 'ArrowLeft' ? 0 : 1]; if (b) { e.preventDefault(); b.click(); }
  }
});
document.addEventListener('pointerdown', e => { if (e.target.closest('#kura')) $('.zz').classList.add('kura'); }); ['pointerup','pointercancel'].forEach(x => document.addEventListener(x, () => $('.zz')?.classList.remove('kura')));
document.addEventListener('keydown', e => { if (e.target.id === 'kura' && e.key === ' ') { e.preventDefault(); $('.zz').classList.add('kura'); } }); document.addEventListener('keyup', () => $('.zz')?.classList.remove('kura'));
document.addEventListener('input', e => { const n = e.target.dataset?.hoka; if (n === undefined) return; const z = sekiN(I[cur()].seki); kotaeNow(z)[n] = e.target.value.trim() || undefined; const c = e.target.selectionStart; draw(1); const i = $(`[data-hoka="${n}"]`); if (i) { i.focus(); i.setSelectionRange(c, c); } });
$('#bun').addEventListener('input', e => { OSUTOKI = 0; nobiru(); awaseru(); const m = /^[/／]([^\s　]*)$/.exec(e.target.value); if (m) dgAkeru(m[1], true); else if (DG.sura) dgTojiru(); drawKaku(); }); $('#kaku').addEventListener('focusin', tatamu); $('#kaku').addEventListener('focusout', () => setTimeout(tatamu, 60)); $('#kaku').addEventListener('submit', e => { e.preventDefault(); okuru(); });
let haba = innerWidth; addEventListener('resize', () => { hiroHaba(); tatamu(); takasa(); yrTakasa(); tateru(); chijimeru(); paintPins(); if (okiku) drawOki(); if (haba !== innerWidth && R().v === 'log') draw(1); haba = innerWidth; });
$('#sagasu').addEventListener('input', e => { const q = e.target.value.trim(); clearTimeout(S.tm); S.tm = setTimeout(() => { if (q || R().v === 'sagasu') { history[R().v === 'sagasu' ? 'replaceState' : 'pushState'](null, '', '#sagasu/' + encodeURIComponent(q)); draw(); } }, 220); });
const zoomShimau = () => {
  if (!$('#zoom').firstChild) return;
  akaKaeru(false); hiroModosu(); fvNokosu();
  kakiKae(() => { taba = ''; ZS = ''; shitaHe(); $('#zoom').innerHTML = ''; fileModosu(); }); setPins();
};
$('#oki').addEventListener('close', () => { if (okiku || $('#oki').contains($('#shita'))) kakiKae(() => { okiku = false; shitaHe(); }); }); $('#zoom').addEventListener('close', () => { if (!$('#zoom').open) zoomShimau(); }); addEventListener('hashchange', () => { if ($('#zoom').open) ACT.zx(); if (okiku) { okiku = false; drawOki(); } const q = $('#sagasu'); if (R().v !== 'sagasu') q.value = ''; else if (q !== document.activeElement) q.value = R().a || ''; draw(); if (R().v === 'kaiwa') repSaki([R().a]).catch(() => {}); });
/* PC: 左の欄 (稼働中と要確認)・ゴールの一覧・右の欄を、閉じる・開く・幅を変える。どれも端末ごとに残す。要確認の欄は、両方を並べたときの幅だけを変えられる */
const RAN = IP ? {} : {hidari:['hidarib', '左の欄', '#ima', 200, 480], you:['', '要確認の欄', '#you', 180, 460], ichiran:['ichib', 'ゴールの一覧', '.gk>.ki', 180, 460], migi:['migib', '右の欄', '.kimeru,#mzM', 240, 620]};
/* いま出ている欄。左に片方だけを出しているときの幅は、稼働中でも要確認でも同じ物を使う */
const ranE = k => $(k === 'hidari' && !HD.ryou && HD.g === 'you' ? '#you' : RAN[k][2]);
const ranOku = (k, v) => { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* 残せない設定でも、開いている間は変わる */ } }, ranYomu = k => { try { return localStorage.getItem(k); } catch { return null; } };
/* ゴールの一覧と右の欄の幅は、画面ごとに合う幅が違うので、ゴールとほかで分け、ゴールは左が 1 列のときと 2 列のときでも分けて残す。'ichiran' は要確認の一覧の幅 */
const ranMei = k => k === 'hidari' ? k : k === 'you' ? 'ichiran' : k + (document.body.dataset.v === 'goal' ? hdYoko() ? '-goal2' : '-goal' : ''), ranKagi = IP ? [] : ['hidari', 'ichiran', 'ichiran-goal', 'ichiran-goal2', 'migi', 'migi-goal', 'migi-goal2'];
const ranHaba = (n, w) => { document.body.classList.toggle('u-' + n, !!w); w ? document.body.style.setProperty('--u-' + n, w + 'px') : document.body.style.removeProperty('--u-' + n); };
const ranKaku = k => { const [i, n] = RAN[k], s = (!!hiroMae && k !== 'hidari') || document.body.classList.contains('t-' + k), b = i && $('#' + i); if (!b) return; b.setAttribute('aria-expanded', !s); b.title = `${n}を${s ? '開く' : '閉じる'}`; b.setAttribute('aria-label', b.title); };
const ranSoroe = () => { draw(1); dispatchEvent(new Event('resize')); ranIchi(); };
const ranToji = (k, s) => { document.body.classList.toggle('t-' + k, s); ranOku('ran:' + k, s ? '1' : '0'); ranKaku(k); ranSoroe(); if (!s && ugokuka()) $$(k === 'hidari' ? '#seki,#you>.ki' : RAN[k][2]).filter(e => e.offsetWidth).forEach(e => e.animate([{opacity:0, transform:`translateX(${k === 'migi' ? 12 : -12}px)`, offset:0}], {duration:200, easing:'ease-out'})); };
/* つまみを、いま出ている欄の境目に重ねる */
function ranIchi(){
  if (IP || document.body.classList.contains('u-hiku')) return; const m = $('#migi').getBoundingClientRect(); hdKazu();
  $$('.tsumami').forEach(e => { const k = e.dataset.ran, p = ranE(k), r = p?.getBoundingClientRect(), ok = !!r?.width && !document.body.classList.contains('t-' + k) && (k !== 'you' || (hdYoko() && !document.body.classList.contains('t-hidari'))); e.hidden = !ok; if (!ok) return;
    e.style.left = Math.round((k === 'migi' ? r.left : r.right) - m.left) + 'px'; e.style.top = Math.max(['hidari', 'you'].includes(k) ? 0 : $('#bar').offsetHeight, Math.round(r.top)) + 'px'; e.setAttribute('aria-valuenow', Math.round(r.width)); });
}
if (!IP) {
  const saiHaba = (k, w) => { const [, , , a, b] = RAN[k], ima = ranE(k).getBoundingClientRect().width, naka = ($('.mono') || $('#mzT') || $('.gp') || $('#men'))?.getBoundingClientRect().width || 0; return Math.round(Math.max(a, Math.min(b, ima + Math.max(0, naka - 400), w))); };   // 中央は 400px より狭くしない
  for (const k in RAN) if (RAN[k][0]) { document.body.classList.toggle('t-' + k, ranYomu('ran:' + k) === '1'); ranKaku(k); ACT[k] = () => {
      const h = !!hiroMae; if (h) hiroModosu();
      if (fileMae && k !== 'hidari') ACT.zx();
      if (!h || document.body.classList.contains('t-' + k)) ranToji(k, !h && !document.body.classList.contains('t-' + k));
    }; }
  ranKagi.forEach(n => { const w = +ranYomu('haba:' + n); if (w > 0) ranHaba(n, w); });
  $$('.tsumami').forEach(e => {
    const k = e.dataset.ran, muki = k === 'migi' ? -1 : 1; let x0 = null, w0 = 0, w = 0; e.setAttribute('aria-valuemin', RAN[k][3]); e.setAttribute('aria-valuemax', RAN[k][4]);
    const kaeru = v => { w = saiHaba(k, v); ranHaba(ranMei(k), w); };
    e.addEventListener('pointerdown', ev => { if (ev.button) return; ev.preventDefault(); e.setPointerCapture(ev.pointerId); x0 = ev.clientX; w = w0 = ranE(k).getBoundingClientRect().width; document.body.classList.add('u-hiku'); e.classList.add('on'); });
    e.addEventListener('pointermove', ev => { if (x0 === null || ev.clientX === x0) return; kaeru(w0 + (ev.clientX - x0) * muki); const r = ranE(k).getBoundingClientRect(); e.style.left = Math.round((k === 'migi' ? r.left : r.right) - $('#migi').getBoundingClientRect().left) + 'px'; });
    const owari = () => { if (x0 === null) return; x0 = null; document.body.classList.remove('u-hiku'); e.classList.remove('on'); if (w !== w0) { ranOku('haba:' + ranMei(k), w); ranSoroe(); } };
    e.addEventListener('pointerup', owari); e.addEventListener('pointercancel', owari); e.addEventListener('lostpointercapture', owari);
    e.addEventListener('dblclick', () => { ranHaba(ranMei(k), 0); ranOku('haba:' + ranMei(k), null); ranSoroe(); });
    e.addEventListener('keydown', ev => { const d = {ArrowLeft:-16, ArrowRight:16}[ev.key]; if (!d) return; ev.preventDefault(); ev.stopPropagation(); kaeru(ranE(k).getBoundingClientRect().width + d * muki); ranOku('haba:' + ranMei(k), w); ranSoroe(); });
  });
  /* 右の欄を閉じたままタスクを選んだら、中身が見えるように開く */
  addEventListener('hashchange', () => { if (/^#goal\/[^/]+\/t-/.test(location.hash) && document.body.classList.contains('t-migi')) ranToji('migi', false); });
}
