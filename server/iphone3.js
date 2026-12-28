/* iPhone 版だけの並べ方。描く中身と動きは PC 版と同じコード。
   要確認は一覧 → 1 件。決める欄は、下から出る面にする */
/* Safari は、画面の外側 (時計とアドレスの所) の色を、端に固定した部品から取る。部品を作り直さないと、移った後も前の色のまま残る */
let KURO = null;
const hashi = k => { if (k === KURO) return; KURO = k; const c = k ? '#0c1621' : '#ffffff'; document.documentElement.classList.toggle('kuro', k); $('meta[name=theme-color]').content = c; $$('.hashi').forEach(e => e.remove()); ['top', 'bottom'].forEach(s => { const e = document.createElement('i'); e.className = 'hashi'; e.style[s] = 0; e.style.background = c; document.body.append(e); }); };
IC.lognote = IC.lognote;
function drawBar(){
  const r = R(), v = r.v, n = SE.filter(z => !shizuka(z) && z.st !== 'tome').length, on = {ban:'ban', ima:'ima', seki:'ima', goal:'goal', bot:'bot', settei:'settei'}[v] || 'log', onk = ['seki', 'kaiwa'].includes(v) && MZ.kara?.i === r.a ? 'goal' : on;
  const bzKazu = $('#bzcount'); if (irekae($('#tabs'), [['ban','要確認', IC.you, `<b${JUN.length ? '' : ' class="zero"'}>${JUN.length}</b>`], ['ima','稼働中', IC.ai, `<b class="kz2">${n + KARI.length}</b>`], ['goal','ゴール', IC.goal, ''], ['bot','bot', IC.bot, ''], ['log','ログ', IC.lognote, ''], ['settei','設定', IC.settei, '']].map(([k, w, i, b]) => `<a href="#${k}"${onk === k ? ' aria-current="page"' : ''}${k === 'ban' ? ' id="tban"' : k === 'bot' ? ' class="bz-tab"' : ''}><span>${i}${b}</span>${w}</a>`).join(''))) $('#tabs .bz-tab>span').append(bzKazu); kazuKita();
  const i = JUN.indexOf(r.a), okt = v === 'ban' && okuK(r.a), oku = v === 'ban' && (i >= 0 || okt), gk = v === 'goal' && I[r.b] ? r.b : '', s = v === 'kaiwa' && SK[r.a], xk = ['seki', 'kaiwa'].includes(v) && (xkNaka() ? {id:r.a, t:SK_.get(r.a)?.t || I['s-' + r.a]?.name || '元の会話'} : xkOya(r.a)), kr = !xk && ['seki', 'kaiwa'].includes(v) && MZ.kara?.i === r.a && GN[MZ.kara.h.split('/')[1]] ? MZ.kara : null, bk = v === 'settei' && r.b ? ['settei/ai','役目の一覧'] : v === 'settei' && r.a ? ['settei','設定'] : oku ? ['ban','要確認'] : xk ? [xkSaki(xk.id), mei(xk.t)] : kr ? [kr.h, mei(short(kr.h.split('/')[1]))] : v === 'seki' ? ['ima','稼働中'] : gk ? ['goal/' + r.a, mei(short(r.a))] : v === 'goal' && r.b && GN[r.a] ? ['goal/' + r.a, mei(short(r.a))] : v === 'goal' && (GN[r.a] || TOKU.includes(r.a)) ? ['goal','ゴール'] : s ? [(NARABI[s.g] ? 'goal/' : 'log/kai/') + s.g, esc(short(s.g))] : v === 'kaiwa' ? ['log','ログ'] : null;
  irekae($('#ue'), bk ? `<a class="bk" href="#${bk[0]}">${IC.back}<span>${bk[1]}</span></a>${$('#men .kimeru .yk') ? '<button type="button" class="shiryo" data-act="shiryou">成果物・前提</button>' : ''}${okt ? JUN.length ? `<span class="pn"><span>送った</span><a href="#ban/${JUN[Math.min(ICHI, JUN.length - 1)]}" aria-label="次の 1 件">${IC.next}</a></span>` : '' : oku ? `<span class="pn"><a href="#ban/${JUN[(i + JUN.length - 1) % JUN.length]}" aria-label="前の 1 件">${IC.back}</a><span>${i + 1} / ${JUN.length}</span><a href="#ban/${JUN[(i + 1) % JUN.length]}" aria-label="次の 1 件">${IC.next}</a></span>` : ''}` : `<h1>${{ban:'要確認', ima:'稼働中', goal:'ゴール', bot:'bot', settei:'設定'}[v] || 'ログ'}</h1>`);
  document.body.classList.toggle('log1', ['log','sagasu'].includes(v)); document.body.classList.toggle('ima1', v === 'ima'); if (v === 'ima') takasa(); hashi(v === 'ima');
  const it = okt || xkNaka() ? '' : oku ? r.a : gk && JUN.includes(gk) ? gk : ['seki', 'kaiwa'].includes(v) && JUN.includes('s-' + r.a) ? 's-' + r.a : ''; const sho = it ? !!sekiN(I[it].seki) && !['toi', 'kaku', 'mon', 'kire'].includes(sekiN(I[it].seki).st) : !xkNaka() && !!$('#men .kimeru');   // 報告だけの件は、決めることが無いので「詳細」
   $('#kimeb').hidden = !it && !sho; $('#kimeb').classList.toggle('sho', sho); $('#kimeb').classList.toggle('kotae', ['toi', 'kaku'].includes(sekiN(I[it]?.seki)?.st)); if (it && !sho) $('#kimeb').textContent = sekiN(I[it].seki)?.st === 'toi' ? '答える' : '決める'; else if (sho) $('#kimeb').textContent = '詳細'; else tojiru();
}
/* 閉じるときは、コピーを下へ滑らせる。本物はすぐ閉じるので、次の操作を待たせない */
function shimauE(){
  const k = $('#men .kimeru'), y = k?.scrollTop; if (!k?.offsetWidth || k.classList.contains('ato2') || !ugokuka()) return; const c = k.cloneNode(true), h = document.createElement('div'); h.className = 'shimaik'; c.classList.add('shimai');
  [c, ...c.querySelectorAll('[id],[data-f],[data-seat]')].forEach(e => { e.removeAttribute('id'); delete e.dataset.f; delete e.dataset.seat; }); [h, c].forEach(e => { e.inert = true; document.body.append(e); }); c.scrollTop = y;
  h.animate([{opacity:1}, {opacity:0}], {duration:200, fill:'forwards'}); c.animate([{transform:'none'}, {transform:'translateY(100%)'}], {duration:200, easing:'cubic-bezier(.4,0,1,1)', fill:'forwards'}); setTimeout(() => { h.remove(); c.remove(); }, 210);
}
const tojiru = () => { if (document.body.classList.contains('kimeru-on')) shimauE(); document.body.classList.remove('kimeru-on'); $('#kage').hidden = true; };
/* 文字の大きさ。段の px は iphone.css の頭の表 (data-moji) */
const MOJIK = 2, MOJIM = 5, moji = n => { document.documentElement.dataset.moji = n; };
{ const n = apYomu('moji'); moji(n !== null && +n >= 0 && +n <= MOJIM ? +n : MOJIK); }
const setteiAwase = () => { const r = $('#mojir'), n = +document.documentElement.dataset.moji; if (!r) return; if (+r.value !== n) r.value = n; r.setAttribute('aria-valuetext', `${MOJIM + 1} 段のうち ${n + 1} 段目`); $('.ap [role=switch]').setAttribute('aria-checked', !TOME); };
document.addEventListener('input', e => { if (e.target.id !== 'mojir') return; const n = +e.target.value; moji(n); apNokosu('moji', n); setteiAwase(); dispatchEvent(new Event('resize')); });
ACT.tojiru = tojiru; ACT.kimeru = b => { const k = $('.kimeru'); if (!k) return; if ($('#zoom').open) { zoomShimau(); $('#zoom').close(); } document.body.classList.add('kimeru-on'); $('#kage').hidden = false; k.tabIndex = -1; k.focus({preventScroll:true}); k.scrollTop = 0; if (b?.classList?.contains('teho')) k.querySelector('.tei')?.scrollIntoView({block:'start'}); };
/* 上の帯の「成果物・前提」。決める面を開き、資料の所まで送る */
ACT.shiryou = () => { const k = cur(); if (!$('.kimeru .yk')) return; if (!YK[k] || YK[k] === 'te') { YK[k] = dekitaL(k).length || hanL(k).length > 1 ? 'dekita' : 'zentei'; draw(1); } ACT.kimeru(); const m = $('.kimeru'), y = $('.kimeru .yk'); m.scrollTop += y.getBoundingClientRect().top - m.getBoundingClientRect().top - 8; };
/* 書く欄の上の、答えのボタン。書き始めたら引っ込める。
   書いている間は、題の代わりに質問を上に残し (kbq)、書く欄は、質問が隠れない高さまでにする (--kakm) */
function ktDraw(){
  const e = $('#kotae1'), k = cur(), b = $('#bun'), aru = !K.atarashi && !okiku && !$('#zoom').open && !DG.on && !K.dg && !S.ten.length && !S.pins.length && !b.value.trim() && !!$('#men .mono'), l = aru && k ? kotaeL(k) : [], hz = aru && k ? tomeHtml(k) || hazusuHtml(k) : '';
  if (irekae(e, l.map((x, i) => `<button type="button" class="ktb${x[1] ? ' main' : ''}${x[0].length > 22 ? ' naga' : ''}" ${ktAttr(x, i)}><span>${esc(x[0])}</span></button>`).join(''))) e.scrollLeft = 0; e.hidden = !l.length; irekae($('#hazu'), hz);
  const c = document.body, q = c.classList.contains('kbdb') && !!$('#men .toi1') && !S.pins.length && !K.atarashi && !okiku && !$('#zoom').open; c.classList.toggle('kbq', q); c.classList.toggle('toi1q', sekiN(I[k]?.seki)?.toi?.q.length === 1);
  c.style.setProperty('--kakm', '0px'); const kb = c.classList.contains('kbd'), h = innerHeight - (parseFloat(c.style.getPropertyValue('--kb')) || 0), a = h - $('#bar').offsetHeight - (e.hidden ? 0 : e.offsetHeight) - ($('#shirase').classList.contains('uku') ? 0 : $('#shirase').offsetHeight) - 14;
  c.style.setProperty('--uem', Math.max(56, Math.min(h * .34, a - (S.ten.length ? 150 : 104))) + 'px'); const m = Math.max(150, a - (q ? $('.mono>.ue').offsetHeight : 0));
  c.classList.toggle('kb1', q || kb && m < 206); c.style.setProperty('--kakm', kb ? m + 'px' : 'none');
}
/* 要確認の一覧。1 件ごとに、決めることまで見せる */
const ichiHtml = () => { const u = new Set(); return `<div class="ichi">${KUMI.map(([w, f]) => { const l = JUN.filter(k => !u.has(k) && f(k)); l.forEach(k => u.add(k)); return l.length ? `<section><h2>${w}<b>${l.length}</b></h2><ol>${l.map(k => `<li><a href="#ban/${k}" data-f="r-${k}">${chibi(kaoOf(k) || ['b', I[k].name])}<span><b>${ukeAi(k)}${mei(I[k].name)}</b><q>${esc(toiOf(k))}</q><small><time data-itsu="${k}"${isogu(k) ? ' class="iso"' : ''}></time>${ukeMo(k)}<span>${esc(short(I[k].g))}</span></small></span></a></li>`).join('')}</ol></section>` : ''; }).join('')}</div>`; };
addEventListener('hashchange', tojiru);
/* 押すと別の所へ移る物・送る物は、面を閉じる。質問が 2 つ以上のときは、選んでいる間は開いたままにする */
document.addEventListener('click', e => { if (e.target.closest('.kimeru :is(a,[data-zoom],[data-ii],[data-kotae],[data-fl],[data-act=yonda],[data-act=sunda],[data-act=tsuzukeru],[data-act=kotaeru])')) tojiru(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') tojiru(); });
/* キーボードが出ている間は、画面全体をその上に縮める。Safari は出たあとに知らせてくるので、押した時に見込みの高さで先に縮める */
if (window.visualViewport) {
  const v = visualViewport, IOS = CSS.supports('-webkit-touch-callout', 'none'), TXT = '.stt-kaku,#bzmen textarea,#bzmen input:not([type=checkbox],[type=radio]),#bun,#sagasu,.hoka,.nao1 textarea,#dgq,#dgna,#hsna,.hen'; let kh = 0, till = 0, mieta = 0;
  /* 番号を付けた所が、書いている間も欄の上に見えるように中身を寄せる */
  const miseru = () => { const na = document.activeElement?.closest('#men .nao1'); if (na) { const m = $('#men'); m.scrollTop += na.getBoundingClientRect().top - m.getBoundingClientRect().top - 12; return; } if (document.activeElement?.matches('.hen,.stt-kaku')) { document.activeElement.scrollIntoView({block:'center'}); return; } const b = $$('#naka .bd').at(-1), w = $('#naka iframe'), p = S.pins.at(-1), m = $('#men'), r = m.getBoundingClientRect(), y = b ? b.getBoundingClientRect().top : w && p?.fy !== undefined ? w.getBoundingClientRect().top + p.fy : null; if (y !== null) m.scrollTop += y - r.top - (b?.classList.contains('p') ? r.height / 2 : 30); };
  const f = () => { const on = document.activeElement?.matches(TXT) && v.scale < 1.05, up = on && v.height < innerHeight - 80, wait = on && !up && performance.now() < till; if (up) kh = innerHeight - v.height;
    document.body.style.setProperty('--kb', (up ? kh : wait ? kh || Math.round(innerHeight * .53) : 0) + 'px'); document.body.classList.toggle('kbd', up || wait); for (const [c, i] of [['kbdq', '#dgq'], ['kbdb', '#bun'], ['kbdn', '#men .nao1 textarea,.stt-kaku']]) document.body.classList.toggle(c, (up || wait) && document.activeElement.matches(i)); tatamu(); const h = up || wait ? v.height : 0; if (h && h !== mieta) requestAnimationFrame(miseru); mieta = h; if (v.offsetTop || scrollY) scrollTo(0, 0); };
  /* 欄から外れたときは、押し終わってから広げる。その場で広げると、押しているボタンが指の下から逃げる */
  document.addEventListener('focusin', e => { if (!e.target.matches(TXT)) return setTimeout(f, 60); if (IOS) { till = performance.now() + 900; setTimeout(f, 920); } f(); }); document.addEventListener('focusout', () => setTimeout(f, 60)); v.addEventListener('resize', f); v.addEventListener('scroll', f);
}
