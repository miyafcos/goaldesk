/* iPhone 版だけの並べ方。描く中身と動きは PC 版と同じコード。
   要確認は一覧 → 1 件。決める欄は、下から出る面にする */
/* Safari は、画面の外側 (時計とアドレスの所) の色を、端に固定した部品から取る。部品を作り直さないと、移った後も前の色のまま残る */
let KURO = null;
const hashi = k => { if (k === KURO) return; KURO = k; const c = k ? '#0c1621' : '#ffffff'; document.documentElement.classList.toggle('kuro', k); $('meta[name=theme-color]').content = c; $$('.hashi').forEach(e => e.remove()); ['top', 'bottom'].forEach(s => { const e = document.createElement('i'); e.className = 'hashi'; e.style[s] = 0; e.style.background = c; document.body.append(e); }); };
IC.lognote = IC.lognote;
/* iPad の一覧は、ゴール・要確認・稼働中の画面が使っているデータとリンクをそのまま使う。 */
const gdPad = (() => {
  if (!GD_LAYOUT.tablet) return null;
  document.documentElement.classList.add('gd-pad');
  const body = document.body, app = $('#migi'), box = $('#bar');
  const make = (name, id, label, host) => {
    const el = document.createElement(name);
    el.id = id;
    el.setAttribute('aria-label', label);
    if (name === 'button') { el.type = 'button'; el.title = label; }
    host.prepend(el);
    return el;
  };
  const pane = make('aside', 'gd-index', 'ゴール一覧', app);
  pane.hidden = true;
  const toggle = make('button', 'gd-toggle', '一覧をたたむ', box);
  toggle.innerHTML = '<svg width="23" height="23" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><rect x="2" y="4" width="20" height="16" rx="3"/><path d="M9 4v16M5 8h1M5 11h1M5 14h1" stroke-linecap="round"/></svg>';
  const grip = make('div', 'gd-divider', '一覧の幅', app);
  grip.setAttribute('role', 'separator');
  grip.setAttribute('aria-orientation', 'vertical');
  grip.tabIndex = 0;
  const close = make('button', 'gd-close', '詳細を閉じる', app);
  close.innerHTML = '<svg width="21" height="21" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="m4 4 12 12M16 4 4 16"/></svg>';
  close.addEventListener('click', () => {
    tojiru();
    if (!$('#kimeb').hidden) $('#kimeb').focus({preventScroll:true});
  });
  let kind = '', selection = '', folded = false, preferred, dragging = null;
  const positions = new Map();
  const limits = () => {
    const w = app.clientWidth, min = kind === 'ima' ? 288 : 252;
    const right = body.matches('.kimeru-on:has(#men .kimeru:not(.ato2))') && innerWidth >= 1120;
    const spare = right ? Math.min(400, Math.max(300, Math.round(w * .29))) : 0;
    const max = Math.max(min, Math.min(460, Math.floor(w * .45), w - spare - 426));
    const initial = Math.round(Math.max(min, Math.min(kind === 'ima' ? 390 : 364, w * (kind === 'ima' ? .33 : .30))));
    return {min, max, initial};
  };
  const size = (n = preferred) => {
    if (!kind || !GD_LAYOUT.split()) return;
    const {min, max, initial} = limits();
    const v = Math.max(min, Math.min(max, Math.round(n || initial)));
    if (app.style.getPropertyValue('--gd-width') !== v + 'px') {
      app.style.setProperty('--gd-width', v + 'px');
      grip.setAttribute('aria-valuenow', v);
      grip.setAttribute('aria-valuetext', v + ' ピクセル');
    }
    grip.setAttribute('aria-valuemin', min);
    grip.setAttribute('aria-valuemax', max);
    return v;
  };
  const remember = (n) => {
    preferred = n;
    apNokosu('gd-list-width', String(n));
    size();
  };
  grip.addEventListener('pointerdown', e => {
    if (!e.isPrimary || e.button !== 0) return;
    grip.setPointerCapture(e.pointerId);
    dragging = {id:e.pointerId, x:e.clientX, start:size()};
    grip.classList.add('gd-drag');
  });
  grip.addEventListener('pointermove', e => {
    if (dragging?.id === e.pointerId) size(dragging.start + e.clientX - dragging.x);
  });
  const finish = e => {
    if (dragging?.id !== e.pointerId) return;
    dragging = null;
    grip.classList.remove('gd-drag');
    if (e.type === 'pointerup') remember(+grip.getAttribute('aria-valuenow'));
    else size();
  };
  for (const event of ['pointerup','pointercancel','lostpointercapture']) grip.addEventListener(event, finish);
  grip.addEventListener('dblclick', () => remember(0));
  grip.addEventListener('keydown', e => {
    if (e.isComposing || e.ctrlKey || e.altKey || e.metaKey) return;
    const n = size(), {min, max} = limits();
    const next = {ArrowLeft:n - 16, ArrowRight:n + 16, Home:min, End:max, Enter:0}[e.key];
    if (typeof next !== 'number') return;
    e.preventDefault(); e.stopPropagation();
    remember(next ? size(next) : 0);
  });
  const visibleRow = (row, host) => {
    if (!row || !host?.offsetWidth) return;
    const r = row.getBoundingClientRect(), b = host.getBoundingClientRect();
    if (r.top < b.top || r.bottom > b.bottom) host.scrollTop += r.top - b.top - 12;
  };
  const showRail = () => {
    const open = kind && GD_LAYOUT.split() && !folded;
    body.dataset.gdSide = open ? kind : '';
    toggle.hidden = !kind;
    toggle.setAttribute('aria-expanded', String(!!open));
    toggle.setAttribute('aria-controls', kind === 'ima' ? 'ima' : 'gd-index');
    toggle.title = folded ? '一覧を開く' : '一覧をたたむ';
    toggle.setAttribute('aria-label', toggle.title);
    grip.setAttribute('aria-controls', toggle.getAttribute('aria-controls'));
    pane.hidden = !open || kind === 'ima';
    if (open) {
      size();
      if (kind === 'ima') takasa();
      else if (positions.has(kind)) pane.scrollTop = positions.get(kind);
    }
  };
  pane.addEventListener('scroll', () => {
    if (!pane.hidden && pane.offsetWidth) positions.set(kind, pane.scrollTop);
  }, {passive:true});
  toggle.addEventListener('click', () => {
    if (pane.offsetWidth) positions.set(kind, pane.scrollTop);
    folded = !folded;
    showRail();
  });
  const show = (r, from) => {
    if (preferred === undefined) preferred = Number(apYomu('gd-list-width')) || 0;
    const g = r.v === 'goal' ? r.a : from?.h.split('/')[1];
    const next = g && GN[g] ? 'goal' :
      r.v === 'ban' && r.a && (JUN.includes(r.a) || okuK(r.a)) ? 'ban' :
      r.v === 'seki' && SK_.has(r.a) ? 'ima' : '';
    const goal = next === 'goal', id = goal ? g : r.a;
    const key = next + '/' + id, moved = selection !== key;
    if (pane.offsetWidth) positions.set(kind, pane.scrollTop);
    if (next !== kind || toggle.hidden !== !next || body.dataset.gdSide === undefined) {
      kind = next;
      showRail();
    }
    selection = key;
    if (!kind) {
      // 一覧そのものを開いた時は要確認の #yr などを二重に持たない。
      if (pane.childElementCount) { pane.replaceChildren(); pane._h = null; }
      return;
    }
    if (kind === 'ima') {
      if (moved) requestAnimationFrame(() => {
        if (kind === 'ima') visibleRow($('#seki a[href="#seki/' + CSS.escape(id) + '"]'), $('#seki'));
      });
      return;
    }
    // 仕事を選んだ後に絞り込みや折り畳みを変えても、今読んでいるゴールを見失わない。
    pane.setAttribute('aria-label', goal ? 'ゴール一覧' : '要確認の一覧');
    let html = goal ? '<div class="mz-ki">' + kiHtml() + '</div>' : ichiHtml();
    if (goal && !html.includes('href="#goal/' + id + '"'))
      html = '<div class="mz-ki gd-current"><h2>開いているゴール</h2><ul>' + gyouG(GN[g]) + '</ul></div>' + html;
    const old = pane.contains(document.activeElement) && document.activeElement.dataset.f;
    const changed = irekae(pane, html);
    if (changed || moved) {
      if (old) pane.querySelector('[data-f="' + CSS.escape(old) + '"]')?.focus({preventScroll:true});
      const active = pane.querySelector('a[href="#' + kind + '/' + CSS.escape(id) + '"]');
      for (const a of pane.querySelectorAll('a[aria-current]')) a.removeAttribute('aria-current');
      active?.setAttribute('aria-current', 'page');
      if (pane.offsetWidth) {
        pane.scrollTop = positions.get(kind) || 0;
        if (moved) visibleRow(active, pane);
      } else if (moved) positions.delete(kind);
    }
  };
  const arrows = e => {
    if (e.isComposing || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || !kind || !GD_LAYOUT.split()) return;
    const a = e.target.closest('a[href^="#"]');
    if (!a || !['ArrowDown','ArrowUp','Home','End'].includes(e.key)) return;
    const rows = [...e.currentTarget.querySelectorAll('a[href^="#' + (kind === 'ima' ? 'seki' : kind) + '/"]')].filter(el => el.offsetWidth);
    const i = rows.indexOf(a);
    if (i < 0) return;
    const j = {Home:0, End:rows.length - 1, ArrowDown:i + 1, ArrowUp:i - 1}[e.key];
    e.preventDefault(); e.stopPropagation();
    if (rows[j]) { rows[j].focus({preventScroll:true}); rows[j].scrollIntoView({block:'nearest'}); }
  };
  for (const host of [pane, $('#seki')]) host?.addEventListener('keydown', arrows);
  GD_LAYOUT.room.addEventListener('change', () => {
    showRail();
    if (pane.offsetWidth && !positions.has(kind)) visibleRow(pane.querySelector('a[aria-current]'), pane);
  });
  // 画面の回転・分割・キーボードの開閉で、表示中の会話や入力欄を作り直さない。
  addEventListener('resize', () => { if (!dragging) size(); });
  const geometry = new ResizeObserver(() => {
    if (!GD_LAYOUT.split()) return;
    app.style.setProperty('--gd-tabs', $('#tabs').offsetHeight + 'px');
    if (!dragging) size();
  });
  geometry.observe($('#tabs'));
  geometry.observe(box);
  return show;
})();
function drawBar(){
  const r = R(), v = r.v, n = SE.filter(z => !shizuka(z) && z.st !== 'tome').length, on = {ban:'ban', ima:'ima', seki:'ima', goal:'goal', bot:'bot', settei:'settei'}[v] || 'log', onk = ['seki', 'kaiwa'].includes(v) && MZ.kara?.i === r.a ? 'goal' : on;
  const bzKazu = $('#bzcount'); if (irekae($('#tabs'), [['ban','要確認', IC.you, `<b${JUN.length ? '' : ' class="zero"'}>${JUN.length}</b>`], ['ima','稼働中', IC.ai, `<b class="kz2">${n + KARI.length}</b>`], ['goal','ゴール', IC.goal, ''], ['bot','bot', IC.bot, ''], ['log','ログ', IC.lognote, ''], ['settei','設定', IC.settei, '']].map(([k, w, i, b]) => `<a href="#${k}"${onk === k ? ' aria-current="page"' : ''}${k === 'ban' ? ' id="tban"' : k === 'bot' ? ' class="bz-tab"' : ''}><span>${i}${b}</span>${w}</a>`).join(''))) $('#tabs .bz-tab>span').append(bzKazu); kazuKita();
  const i = JUN.indexOf(r.a), okt = v === 'ban' && okuK(r.a), oku = v === 'ban' && (i >= 0 || okt), gk = v === 'goal' && I[r.b] ? r.b : '', s = v === 'kaiwa' && SK[r.a], xk = ['seki', 'kaiwa'].includes(v) && (xkNaka() ? {id:r.a, t:SK_.get(r.a)?.t || I['s-' + r.a]?.name || '元の会話'} : xkOya(r.a)), kr = !xk && ['seki', 'kaiwa'].includes(v) && MZ.kara?.i === r.a && GN[MZ.kara.h.split('/')[1]] ? MZ.kara : null, bk = v === 'settei' && r.b ? ['settei/ai','役目の一覧'] : v === 'settei' && r.a ? ['settei','設定'] : oku ? ['ban','要確認'] : xk ? [xkSaki(xk.id), mei(xk.t)] : kr ? [kr.h, mei(short(kr.h.split('/')[1]))] : v === 'seki' ? ['ima','稼働中'] : gk ? ['goal/' + r.a, mei(short(r.a))] : v === 'goal' && r.b && GN[r.a] ? ['goal/' + r.a, mei(short(r.a))] : v === 'goal' && (GN[r.a] || TOKU.includes(r.a)) ? ['goal','ゴール'] : s ? [(NARABI[s.g] ? 'goal/' : 'log/kai/') + s.g, esc(short(s.g))] : v === 'kaiwa' ? ['log','ログ'] : null;
  irekae($('#ue'), bk ? `<a class="bk" href="#${bk[0]}">${IC.back}<span>${bk[1]}</span></a>${$('#men .kimeru .yk') ? '<button type="button" class="shiryo" data-act="shiryou">成果物・前提</button>' : ''}${okt ? JUN.length ? `<span class="pn"><span>送った</span><a href="#ban/${JUN[Math.min(ICHI, JUN.length - 1)]}" aria-label="次の 1 件">${IC.next}</a></span>` : '' : oku ? `<span class="pn"><a href="#ban/${JUN[(i + JUN.length - 1) % JUN.length]}" aria-label="前の 1 件">${IC.back}</a><span>${i + 1} / ${JUN.length}</span><a href="#ban/${JUN[(i + 1) % JUN.length]}" aria-label="次の 1 件">${IC.next}</a></span>` : ''}` : `<h1>${{ban:'要確認', ima:'稼働中', goal:'ゴール', bot:'bot', settei:'設定'}[v] || 'ログ'}</h1>`);
  document.body.classList.toggle('log1', ['log','sagasu'].includes(v)); document.body.classList.toggle('ima1', v === 'ima'); if (v === 'ima') takasa(); const kuro = v === 'ima' || (v === 'ban' && !!$('#men .ichi')); document.body.classList.toggle('kuro1', kuro); hashi(kuro);
  gdPad?.(r, kr);
  const it = okt || xkNaka() ? '' : oku ? r.a : gk && JUN.includes(gk) ? gk : ['seki', 'kaiwa'].includes(v) && JUN.includes('s-' + r.a) ? 's-' + r.a : ''; const sho = it ? !!sekiN(I[it].seki) && !['toi', 'kaku', 'mon', 'kire'].includes(sekiN(I[it].seki).st) : !xkNaka() && !!$('#men .kimeru');   // 報告だけの件は、決めることが無いので「詳細」
   $('#kimeb').hidden = !it && !sho; $('#kimeb').classList.toggle('sho', sho); $('#kimeb').classList.toggle('kotae', ['toi', 'kaku'].includes(sekiN(I[it]?.seki)?.st)); if (it && !sho) $('#kimeb').textContent = sekiN(I[it].seki)?.st === 'toi' ? '答える' : '決める'; else if (sho) $('#kimeb').textContent = '詳細'; else tojiru();
}
/* 閉じるときは、コピーを下へ滑らせる。本物はすぐ閉じるので、次の操作を待たせない */
function shimauE(){
  if (GD_LAYOUT.split()) return;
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
/* iPhone の入力欄。iPad と共用の部品はそのまま使い、組み替えは最初の一度だけ。 */
const ipKakuIcon = (() => {
  const shape = {
    photo:'<path d="M1.9 8.8v8.8a4.1 4.1 0 0 0 4.1 4.1h10.2" stroke-width="1.85"/><g fill="currentColor" stroke="none"><rect x="5.35" y="2.15" width="17.5" height="16.3" rx="4.2" opacity=".17"/><path d="M5.35 14.6 9.4 10.6a1.64 1.64 0 0 1 2.38 0l1.99 2.03 3.95-4a1.75 1.75 0 0 1 2.46.02l2.67 2.71v2.89a4.2 4.2 0 0 1-4.2 4.2h-9.1a4.2 4.2 0 0 1-4.2-3.85Z"/><circle cx="11.2" cy="7.04" r="1.86"/></g>',
    skill:'<g fill="currentColor" stroke="none"><rect x="2.2" y="2.6" width="8.35" height="8.35" rx="2.7"/><rect x="2.2" y="13.25" width="8.35" height="8.35" rx="2.7" opacity=".46"/><rect x="12.85" y="13.25" width="8.35" height="8.35" rx="2.7"/><rect x="13.6" y="2.2" width="8.25" height="8.25" rx="2.5" transform="rotate(32 17.725 6.325)" opacity=".68"/></g>',
    flag:'<path d="M5 21.2V3" stroke-width="2.25"/><path d="M6 3.1h13.8q1.6 0 .67 1.43L17.2 9.15l3.27 4.48q.95 1.45-.67 1.45H6Z" stroke="none" fill="currentColor"/>',
    send:'<path d="M5.3 18.7 18.7 5.3m-11 0h11v11" stroke-width="2.35"/>'
  };
  return name => '<svg class="ip-k-icon" aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">' + shape[name] + '</svg>';
})();
if (!GD_LAYOUT.tablet) {
  const box = $('#kakiba'), photo = $('#kaku .tpb'), skill = $('#hakob');
  const media = document.createElement('div');
  media.className = 'ip-k-media';
  box.prepend(media);
  media.append($('#fuda'), $('#tenpu'));
  // 写真の input は残す。書きかけや選択状態を保つため、本文と送信ボタンは移動しない。
  box.before($('#kaku .ashi'), photo, skill);
  photo.querySelector('svg').outerHTML = ipKakuIcon('photo');
  skill.setAttribute('aria-label','skill');
  skill.title = 'skill';
  irekae(skill, ipKakuIcon('skill'));
  $('#okuru').innerHTML = ipKakuIcon('send');
  // 検索欄は小さい画面で文字を大きくしても読める長さにする。
  const tools = $('#dougu');
  if (tools) new MutationObserver(() => {
    const field = tools.querySelector('#dgq');
    if (field?.placeholder.startsWith('skill を探す。')) field.placeholder = 'skill を探す';
  }).observe(tools, {childList:true});
  // 入力欄が拡大画面へ移っても、開いた写真の位置を見失わないようにする。
  const tray = $('#tenpu');
  let currentPhoto = null;
  function revealPhoto(){
    if (!currentPhoto || !tray.contains(currentPhoto)) return;
    const bounds = tray.getBoundingClientRect(), item = currentPhoto.getBoundingClientRect();
    if (item.right > bounds.right - 12) tray.scrollLeft += item.right - bounds.right + 12;
    else if (item.left < bounds.left + 1) tray.scrollLeft += item.left - bounds.left - 1;
  }
  $('#zoom').addEventListener('close', () => {
    if (currentPhoto) requestAnimationFrame(() => { revealPhoto(); currentPhoto = null; });
  });
  // 送信前のプレビューだけを区別する。前後の写真に切り替えたときも同じ見出しにする。
  document.addEventListener('click', e => {
    const photo = e.target.closest('#tenpu [data-tpm]');
    const step = e.target.closest('#zoom [data-gzou]');
    if (!photo && !(step && $('#zoom>header b[data-ip-attachment]'))) return;
    currentPhoto = photo || tray.querySelector('[data-tpm="' + step.dataset.gzou + '"]');
    requestAnimationFrame(() => {
      const title = $('#zoom[open]>header b');
      if (!title || title.textContent !== '送った画像') return;
      title.dataset.ipAttachment = '';
      revealPhoto();
      title.textContent = '添付画像（送信前）';
      const viewer = $('#zoom .fv');
      if (viewer) viewer.dataset.na = title.textContent;
      for (const image of $$('#zoom .pg img')) image.alt = title.textContent;
    });
  }, true);
}
function ipKakuChoices(){
  if (!K.dg && $('#kaku').dataset.m === 'new') PH1 = '新しいセッションに頼む';
  // 詳しい案内が1行に収まらないときも、質問に答える欄だと伝える。
  if (K.dg?.s) PHS = $('#okuru').getAttribute('aria-label') === 'この文で答える' ? '答えを書く' : '内容を書く';
  const tag = K.dg && $('#fuda [data-act=dghazusu]')?.parentElement.firstElementChild;
  if (tag?.classList.contains('ic')) tag.outerHTML = ipKakuIcon('skill');
  const row = $('#kopt');
  if (!row.firstElementChild || row.firstElementChild.classList.contains('ip-k-pick')) return;
  // 表示だけを整え、ポップアップと読み上げは元の select を使う。
  for (const select of row.querySelectorAll('select')) {
    let box = select.parentElement;
    if (select.id === 'kg') {
      box = document.createElement('span');
      box.innerHTML = ipKakuIcon('flag');
      row.insertBefore(box, select);
      box.append(select);
    }
    box.classList.add('ip-k-pick');
    if (select.id === 'kq') {
      if (box.firstChild?.nodeType === Node.TEXT_NODE) box.firstChild.textContent = '';
      box.insertAdjacentHTML('afterbegin','<svg class="ip-k-level" viewBox="0 0 16 16" aria-hidden="true" fill="currentColor"><rect x="1" y="10" width="3.1" height="5" rx="1.45"/><rect x="6.3" y="6" width="3.1" height="9" rx="1.45"/><rect x="11.6" y="2" width="3.1" height="13" rx="1.45"/></svg>');
    }
    const value = document.createElement('span');
    value.setAttribute('aria-hidden', 'true');
    box.insertBefore(value, select);
    const display = () => {
      const text = select.selectedOptions[0]?.textContent || '';
      if (select.id === 'km') {
        value.innerHTML = text.split(' ').map(w => '<span>' + esc(w) + '</span>').join(' ');
        box.classList.toggle('ip-k-long', text.length > 11);
      } else value.textContent = text;
      if (select.id === 'kq') {
        const e = select.value;
        box.dataset.level = !e ? 0 : ['minimal','low'].includes(e) ? 1 : e === 'medium' ? 2 : 3;
      }
    };
    display();
    select.addEventListener('change', display);
  }
}
function ktDraw(){
  if (!GD_LAYOUT.tablet) ipKakuChoices();
  const e = $('#kotae1'), k = cur(), b = $('#bun'), aru = !K.atarashi && !okiku && !$('#zoom').open && !DG.on && !K.dg && !S.ten.length && !S.pins.length && !b.value.trim() && !!$('#men .mono'), l = aru && k ? kotaeL(k) : [], hz = aru && k ? tomeHtml(k) || hazusuHtml(k) : '';
  if (irekae(e, l.map((x, i) => `<button type="button" class="ktb${x[1] ? ' main' : ''}${x[0].length > 22 ? ' naga' : ''}" ${ktAttr(x, i)}><span>${esc(x[0])}</span></button>`).join(''))) e.scrollLeft = 0; e.hidden = !l.length; irekae($('#hazu'), hz);
  const c = document.body, q = c.classList.contains('kbdb') && !!$('#men .toi1') && !S.pins.length && !K.atarashi && !okiku && !$('#zoom').open; c.classList.toggle('kbq', q); c.classList.toggle('toi1q', sekiN(I[k]?.seki)?.toi?.q.length === 1);
  c.style.setProperty('--kakm', '0px'); const kb = c.classList.contains('kbd'), h = innerHeight - (parseFloat(c.style.getPropertyValue('--kb')) || 0), a = h - $('#bar').offsetHeight - (e.hidden ? 0 : e.offsetHeight) - ($('#shirase').classList.contains('uku') ? 0 : $('#shirase').offsetHeight) - 14;
  c.style.setProperty('--uem', Math.max(56, Math.min(h * .34, a - (S.ten.length ? 150 : 104))) + 'px'); const m = Math.max(150, a - (q ? $('.mono>.ue').offsetHeight : 0));
  c.classList.toggle('kb1', q || kb && m < 206); c.style.setProperty('--kakm', kb ? m + 'px' : 'none');
}
/* 要確認の一覧。行は PC と同じ (gamen.js の retsuHtml)。1 件ごとに、決めることまで見せる */
const ichiHtml = () => `<div class="ichi">${retsuHtml()}</div>`;
addEventListener('hashchange', tojiru);
/* 押すと別の所へ移る物・送る物は、面を閉じる。質問が 2 つ以上のときは、選んでいる間は開いたままにする */
document.addEventListener('click', e => { if (e.target.closest('.kimeru :is(a,[data-zoom],[data-ii],[data-kotae],[data-fl],[data-act=yonda],[data-act=sunda],[data-act=tsuzukeru],[data-act=kotaeru])')) tojiru(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape') tojiru(); });
/* キーボードが出ている間は、画面全体をその上に縮める。Safari は出たあとに知らせてくるので、押した時に見込みの高さで先に縮める */
if (window.visualViewport) {
  // iPad は外付けキーボードでも入力できる。候補の帯だけ出る場合も、見える高さに合わせる。
  const pad = document.documentElement.classList.contains('gd-pad');
  const v = visualViewport, IOS = CSS.supports('-webkit-touch-callout', 'none'), TXT = '.stt-kaku,#bzmen textarea,#bzmen input:not([type=checkbox],[type=radio]),#bun,#sagasu,.hoka,.nao1 textarea,#dgq,#dgna,#hsna,.hen'; let kh = 0, till = 0, mieta = 0;
  /* 番号を付けた所が、書いている間も欄の上に見えるように中身を寄せる */
  const miseru = () => { const na = document.activeElement?.closest('#men .nao1'); if (na) { const m = $('#men'); m.scrollTop += na.getBoundingClientRect().top - m.getBoundingClientRect().top - 12; return; } if (document.activeElement?.matches('.hen,.stt-kaku')) { document.activeElement.scrollIntoView({block:'center'}); return; } const b = $$('#naka .bd').at(-1), w = $('#naka iframe'), p = S.pins.at(-1), m = $('#men'), r = m.getBoundingClientRect(), y = b ? b.getBoundingClientRect().top : w && p?.fy !== undefined ? w.getBoundingClientRect().top + p.fy : null; if (y !== null) m.scrollTop += y - r.top - (b?.classList.contains('p') ? r.height / 2 : 30); };
  const f = () => { const on = document.activeElement?.matches(TXT) && v.scale < 1.05, up = on && v.height < innerHeight - 80, wait = on && !up && performance.now() < till; if (up) kh = innerHeight - v.height;
    const inset = on && pad ? Math.max(0, Math.ceil(innerHeight - v.height)) : 0;
    const height = pad ? inset : up ? kh : wait ? kh || Math.round(innerHeight * .53) : 0;
    document.body.style.setProperty('--kb', height + 'px'); document.body.classList.toggle('kbd', up || wait); for (const [c, i] of [['kbdq', '#dgq'], ['kbdb', '#bun'], ['kbdn', '#men .nao1 textarea,.stt-kaku']]) document.body.classList.toggle(c, (up || wait) && document.activeElement.matches(i)); tatamu(); const h = up || wait ? v.height : 0; if (h && h !== mieta) requestAnimationFrame(miseru); mieta = h; if (v.offsetTop || scrollY) scrollTo(0, 0); };
  /* 欄から外れたときは、押し終わってから広げる。その場で広げると、押しているボタンが指の下から逃げる */
  document.addEventListener('focusin', e => { if (!e.target.matches(TXT)) return setTimeout(f, 60); if (IOS && !pad) { till = performance.now() + 900; setTimeout(f, 920); } f(); }); document.addEventListener('focusout', () => setTimeout(f, 60)); v.addEventListener('resize', f); v.addEventListener('scroll', f);
}

/* iPhone では、名前を直す鉛筆と、場所を指す裁定のペンを区別する。 */
if (!GD_LAYOUT.tablet) {
  const pen = $('#saitei');
  pen.title = '裁定（押した所に赤字を入れる）';
  pen.setAttribute('aria-label', pen.title);
  pen.innerHTML = sv('<path d="m3 10 7.7-7.7a1.45 1.45 0 0 1 2 0l1 1a1.45 1.45 0 0 1 0 2L6 13l-4 1zM9.5 3.5l3 3M9 14h5"/>', 17) + '<span>裁定</span>';
}
/* 選んだタブを見せたまま、左の「会話」「いま」も入るだけ残す。
   実物を読み込んで「大きく見る」が入るときも幅を測り直す。指で動かした後には引き戻さない。 */
const ipTabSeen = new WeakSet();
const ipTabSize = new ResizeObserver(() => {
  const b = $('#men .mono .ftab [aria-selected=true]');
  if (!b?.isConnected) return;
  const t = b.parentElement;
  t.scrollLeft = Math.max(0, b.offsetLeft - t.offsetLeft + b.offsetWidth - t.clientWidth + 10);
});
function ipTabView(b){
  if (!b || ipTabSeen.has(b)) return;
  ipTabSize.disconnect();
  ipTabSeen.add(b);
  ipTabSize.observe(b.parentElement);
  ipTabSize.observe(b);
}
/* 文書タブではファイル名の前に紙の印を置く。 */
const ipFKind = name => shu(name) === '文書'
  ? sv('<path d="M3 1.75h6.25L13 5.5v8.75H3zM9 2v4h3.75M5.75 8.5h4.5M5.75 11h3.5"/>', 15) + '<span class="vh">文書</span>'
  : shu(name);

/* 会話の上は候補の名前と決定だけ。ほかの案の選択・改名はこれまでどおり詳細で行う。
   確定する名前は省略しない。ボタンの照合には共通の teiB を使う。 */
function ipTeian(i){
  const chosen = teiOn(i), other = teiL(i).length - chosen.length;
  const names = chosen.map(x => `<span>${mei(teiKu(x)[1])}</span>`).join('') || 'ゴールを選ぶ';
  return `<div class="tei ipTei">${IC.goal}<div class="tew">${names}</div><div class="teg"><button type="button" class="bt teho" data-act="kimeru">${!chosen.length ? '候補を見る' : other ? `ほか${other}案` : '選び直す'}</button>${teiB(i)}</div></div>`;
}
