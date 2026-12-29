/* 画面の更新は、変わった区画だけ。変換中・押している間は後回しにする。 */
;(() => {
  const {S,men,q,all,esc,bt,route,tokoro} = BZ;
  const html = new WeakMap(), pos = new Map(), saigo = new Map();
  const key = e => ['a','i','k','c','v','n','for','j','kind','p','o'].map(k => e.dataset[k] || '').join('|') + (e.getAttribute('href') || '');
  function put(el,h) {
    if (html.get(el) === h) return;
    html.set(el,h);
    el.innerHTML = h;
    setsu(el);  // iPhone の Safari は、語の区切りの字 (orime.js) が入ると行が増える。スクロールの位置を合わせる前に入れる
  }
  function undo(n,k) {
    const item = {n,k}, w = {oboe:'忘れさせた',hazusu:'仕事を外した',shimau:'アーカイブした',modosu:'一覧に戻した',ushi:'候補から外した'};
    item.text = w[k] || '変更した';
    S.undo.push(item);
    setTimeout(() => { S.undo = S.undo.filter(x => x !== item); BZ.paint(); },8000);
  }
  /* 下に出す知らせ。時間がかかっている間の「〜している」と、終わったあとの「元に戻す」を、同じ所に出す。 */
  function undoH() {
    if (S.sending) return `<div class="bz-md bz-wait" role="status"><span>${esc(S.sending)}</span></div>`;
    const u = S.undo.at(-1);
    if (!u) return '';
    return `<div class="bz-md" role="status"><span>${esc(u.text)}</span>${bt('undo','元に戻す','',`data-n="${esc(u.n)}"`)}</div>`;
  }
  /* 下の知らせが書く欄や「bot を作る」に重なるときは、そのすぐ上に出す。キーボードを出して書いている欄にも重ねない。 */
  function undoBasho() {
    const waku = q('.bz-undo'), md = waku?.firstElementChild, ae = document.activeElement;
    if (!waku) return;
    waku.style.bottom = '';
    if (!md) return;
    // 下にある物から比べる。逃げた先で、その上の物に重なる事がある。
    const l = [...all('.bz-write,.bz-kt,.tk-yobu,.tk-pi button'),...(ae?.matches('.bz-pn :is(textarea,input),.bz-w :is(textarea,input)') ? [ae] : [])];
    for (const el of l.sort((x,y) => y.getBoundingClientRect().bottom - x.getBoundingClientRect().bottom)) {
      const a = el.getBoundingClientRect(), b = md.getBoundingClientRect(), m = men.getBoundingClientRect();
      const kasanaru = a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
      if (kasanaru && a.top - b.height > m.top + 60) waku.style.bottom = m.bottom - a.top + 8 + 'px';  // 長い欄の上へ追い出して、名前の行に重ねない
    }
  }
  /* 知らせが出ている間は、画面の終わりに余白を足す。消えたあとは、見ている所が動かない時に外す。 */
  function yohaku(sugu) {
    const p = q('.bz-page');
    if (q('.bz-undo .bz-md')) p.classList.add('bz-aki');
    else if (sugu || all(IP ? '.bz-lo,.bz-pn,.bz-w' : '.bz-pn,.bz-w',p).every(el => nokori(el) > 90)) p.classList.remove('bz-aki');
  }
  men.addEventListener('scroll',() => { for (const el of all('.bz-lo')) piH(el); undoBasho(); yohaku(); },{capture:true,passive:true});
  /* 選ぶ欄の一覧が開いているか。開いている間に描き直すと一覧が閉じるので、選ぶまで待つ。 */
  const ARU = CSS.supports('selector(select:open)');
  const erabu = () => S.erabu ? Date.now() - S.erabu < 60000 : !IP && !S.kimeta && ARU && !!q('select:open');
  const nokori = el => el.scrollHeight - el.clientHeight - el.scrollTop, owariKa = el => nokori(el) < 24;
  /* 会話の終わりを見ていたら、キーボードが出ても、書く欄が伸びても、終わりが見えたままにする。 */
  const soko = new WeakMap();
  const ro = new ResizeObserver(l => {
    for (const {target:el} of l) {
      const x = soko.get(el), h = el.clientHeight;
      if (x.h !== h && x.owari) el.scrollTop = el.scrollHeight;  // 高さが同じなら (開いた直後の知らせ)、動かさない
      x.h = h;
    }
    undoBasho();
  });
  function sokoMiru() {
    for (const el of all('.bz-lo')) sokoMiru1(el);
  }
  function sokoMiru1(el) {
    // 高さが変わった直後は、上の ro が終わりへ動かす前。広い方の高さで数えないと、終わりを見ていた事や、上へ送った事を取り違える。
    // iPhone の Safari は、キーボードを閉じる途中で、下の余白 (34px) の分だけ手前に止まる。高さが変わっている間は、60px までを終わりとみなす。
    if (!soko.has(el)) { ro.observe(el); el.addEventListener('scroll',() => { const x = soko.get(el); x.owari = el.scrollHeight - el.scrollTop - Math.max(x.h,el.clientHeight) < (x.h === el.clientHeight ? 24 : 60); if (el.scrollTop < 300) BZ.maeYomu(el); },{passive:true}); }
    soko.set(el,{owari:owariKa(el),h:el.clientHeight});
  }
  // iPhone のトークは、スクロール領域の上端が見出しの下に重なる。
  function visibleTop(el,top = el.getBoundingClientRect().top) {
    if (!IP || el.dataset.sc !== 'lo') return top;
    const bar = el.closest('.bz-ipk')?.querySelector('.bz-ih');
    return bar ? Math.max(top,bar.getBoundingClientRect().bottom) : top;
  }
  function savePos() {
    const name = S.page.split('/')[1] || '';
    for (const el of all('[data-sc]')) {
      const k = el.dataset.sc, end = owariKa(el), ue = el.getBoundingClientRect().top, first = visibleTop(el,ue);
      const l = el.scrollTop > 0 ? all('[data-r]',el).map(e => [e.dataset.r,e.getBoundingClientRect()]).filter(x => x[1].bottom > first && x[1].top < ue + el.clientHeight).map(([r,x]) => [r,x.top - ue]) : [];
      pos.set(k === 'ra' ? k : k === 'w' ? S.page : name + ':'+k,{top:el.scrollTop,end,nokori:nokori(el),l});
    }
  }
  /* 読んでいる所より上が伸び縮みしても、見えていた行を同じ高さに置く。 */
  function soroeru(el,l) {
    const ue = el.getBoundingClientRect().top;
    for (const [r,y] of l) {
      const e = q(`[data-r="${r}"]`,el);
      if (e) { el.scrollTop += e.getBoundingClientRect().top - ue - y; return; }
    }
  }
  /* 見えない所に届いた返事。書く欄の上に数を出し、押すとそこへ行く。 */
  const todoita = new Map();
  const tT = el => (S.page.split('/')[1] || '') + ':' + el.dataset.sc;
  function todoku(changed,sameBot) {
    const p = tokoro(), lo = all('.bz-lo'), gyou = lo.length ? BZ.gyouM(p) : null;
    for (const el of lo) {
      const l = all('.tk-m[data-r]:not(.tk-ug)',el).map(e => e.dataset.r), x = todoita.get(tT(el));
      const toki = r => { const y = gyou.get(r); return y ? BZ.ms(y.t) : 0; }, ima = Math.max(0,...l.map(toki));
      if (!x || changed && !sameBot) todoita.set(tT(el),{aru:new Set(l),t:ima,l:new Set(l.filter(r => S.atara.has(r)))});
      else {
        // さかのぼって読んだ古い行と、たたんであった行は数えない。
        for (const r of l) if (!x.aru.has(r)) { x.aru.add(r); if (toki(r) >= x.t && !gyou.get(r)?.jibun && !r.startsWith('kari')) x.l.add(r); }
        x.t = Math.max(x.t,ima);
      }
      piH(el);
    }
  }
  function piH(el) {
    const x = todoita.get(tT(el)), waku = q('.tk-pi',el.parentElement);
    if (!x || !waku) return;
    const w = el.getBoundingClientRect(), top = visibleTop(el,w.top);
    let ue = false, saki = '';
    for (const e of all('.tk-m[data-r]',el)) {
      const r = e.dataset.r, y = x.l.has(r) && e.getBoundingClientRect();
      if (!y) continue;
      if (y.top < w.bottom - 24 && y.bottom > top + 24) x.l.delete(r);
      else if (!saki) { saki = r; ue = y.top < top; }
    }
    if (!saki) x.l.clear();
    put(waku,saki ? `<button type="button" data-a="shita" data-n="${saki}"${ue ? ' class="ue"' : ''}>${IC.next}新しい返事 ${x.l.size} 件</button>` : '');
  }
  function shita(btn) {
    const el = q('.bz-lo',btn.closest('.bz-kw')), e = q(`[data-r="${btn.dataset.n}"]`,el);
    if (e) el.scrollTop += e.getBoundingClientRect().top - visibleTop(el) - 12;
    piH(el);
  }
  /* たたんだ返事の頭を見せる。終わりまで読んでからたたむと、その返事が上へ消える。 */
  function atama(sc,n) {
    const el = all('.bz-lo').find(e => e.dataset.sc === sc), e = el && q(`[data-r="${n}"]`,el), y = e ? e.getBoundingClientRect().top - visibleTop(el) : 0;
    if (y < 0) el.scrollTop += y - 12;
  }
  /* 押すとすぐ決まるボタン。描き直しで動いた物と出たばかりの物は、押した人が見ていた物と違う事があるので、0.5 秒は受けない。 */
  const KIMARU = ['kotae','yaru','yaranai','tomeru','tsuzuki','tsuzukeru','hazusu','shimau','mou','ugokasu','ghazu','storage'].map(a => `[data-a=${a}]`).join();
  let ugoitaT = new Map();
  const basho = () => new Map(all(KIMARU).map(e => { const r = e.getBoundingClientRect(); return [key(e),[r.left,r.top]]; }));
  function kuraberu(mae) {
    const t = performance.now(), n = new Map();
    for (const [k,[x,y]] of basho()) {
      const m = mae?.get(k);
      if (mae && (!m || Math.hypot(m[0] - x,m[1] - y) > 8)) n.set(k,t);
      else if (ugoitaT.has(k)) n.set(k,ugoitaT.get(k));
    }
    ugoitaT = n;
  }
  const ugoita = e => performance.now() - (ugoitaT.get(key(e)) ?? -1e9) < 500;
  /* 会話の中の字を選んでいる間は、描き直すと選びが消えるので待つ。 */
  let eraT = 0;
  document.addEventListener('selectionchange',() => { eraT = Date.now(); });
  function eranda() {
    const s = getSelection(), n = s?.anchorNode;
    return !S.jibunde && !!n && !s.isCollapsed && Date.now() - eraT < 15000 && !!(n.nodeType === 1 ? n : n.parentElement)?.closest('#bzmen :is(.bz-lo,.hm-l)');
  }
  function restorePos(r,changed) {
    const name = r.a || '';
    for (const el of all('[data-sc]')) {
      const k = el.dataset.sc, last = pos.get(k === 'ra' ? k : k === 'w' ? location.hash : name + ':'+k);
      const lo = el.matches('.bz-lo'), gyou = lo ? all('.tk-m',el) : [], n = gyou.at(-1)?.dataset.r, sk = name+':'+k, atarashii = saigo.get(sk) !== n;
      const okutta = S.bottom === (k === 'lo' ? 'lo' : 'th');
      // 終わりを見ていたか、別の画面にいる間に返事が着いたら、新しい方を見せる。途中を読んでいたら、その位置に戻す。
      if (lo && S.maeS?.el === el) el.scrollTop = el.scrollHeight - S.maeS.nokori;  // 前の会話を足した。読んでいた行を動かさない
      else if (lo && (okutta || !last || last.end || changed && atarashii)) {
        // 画面より長い返事が着いたら、終わりでなく始めを見せる。
        const hajime = okutta || !last || atarashii;
        el.scrollTop = el.scrollHeight - el.clientHeight - (hajime ? 0 : last.nokori);  // 描き直すだけのときは、終わりからの距離を変えない
        const e = hajime && gyou.at(-1), ue = e ? e.getBoundingClientRect().top - visibleTop(el) : 0;
        if (ue < 0) el.scrollTop += ue - 12;
        if (!changed && atarashii && e?.matches('.tk-m:not(.tk-ji,.tk-ug)')) e.classList.add('bz-kita');  // 着いた返事だけ、1 回だけ薄い所から出す
        saigo.set(sk,n);
      }
      else if (last && (k !== 'w' || !changed || S.modori)) { el.scrollTop = last.top; soroeru(el,last.l); }
      else if (changed) el.scrollTop = 0;
    }
    S.bottom = false;
    S.maeS = null;
  }
  /* ホームと、作る画面。PC では左の並びを残したまま、右に出す。 */
  function iriguchi(page,r) {
    const naka = r.a === 'storage' && S.data.storage && BZ.storage ? BZ.storage : r.a === 'tsukuru' ? BZ.tsukuru : r.a === 'gurupu' ? BZ.gurupu : IP && r.a === 'sagasu' ? BZ.sagasuP : null;
    if (IP) return naka ? put(page,naka()) : BZ.home(page);
    put(page,'<div class="bz-he bz-he2"><nav class="bz-ra" data-sc="ra" aria-label="グループと bot の一覧"></nav><div class="bz-nk2"></div></div>');
    put(q('.bz-ra'),BZ.ichiran());
    if (naka) put(q('.bz-nk2'),naka());
    else BZ.home(q('.bz-nk2'));
  }
  function paint() {
    if (S.mae || !S.live || route().v !== 'bot') return;
    const changed = S.page !== location.hash;
    // 行き先が替わったら、変換中でも画面を替える。前の画面を残すと、押した物が別の bot に入る。
    const ji = document.activeElement?.dataset?.c === 'ji' && document.activeElement.value !== document.activeElement.defaultValue;  // 時刻を打っている途中
    if (!changed && (S.ime || S.pressing || ji || erabu() || eranda() || q('dialog[open]'))) { S.pending = true; return; }
    S.pending = false;
    // 履歴で戻ると、欄を離れた知らせが来る前に画面が替わる。書いた文を先に保存する。
    if (changed) {
      BZ.hanareru();
      S.ime = S.pressing = false;
      S.erabu = 0;
      for (const d of all('dialog[open]')) d.close();
      S.modori = S.michi.at(-2) === location.hash;
      if (S.modori) S.michi.pop();
      else S.michi = [...S.michi,location.hash].slice(-50);
    }
    BZ.modosuKari();
    const r = route(), b = tokoro();
    // キーで選ぶと、触っているのは欄でなく一覧の中の行 (option)。その欄に戻す。
    const ae = document.activeElement, old = ae?.closest('select') || ae, active = old !== men && men.contains(old);
    const fk = active && key(old), start = active && old.selectionStart, end = active && old.selectionEnd;
    const inner = active && old.scrollTop, sameBot = S.page.split('/')[1] === r.a, migi = active && !!old.closest('.bz-pa');
    const mae = changed || S.jibunde ? null : basho();
    if (changed) {
      S.atara = new Set(b ? BZ.midokuL(b).map(x => x.id) : []);
      S.deta = new Set();
      S.machiJ = null;
      if (!sameBot) S.nrReturn = b && /^#bot\/list\/(machi|new|active|auto)$/.test(S.page) ? S.page.slice(4) : '';
      if (r.a !== 'sagasu' && !sameBot) S.sagasuKara = S.page === '#bot/sagasu' ? r.a : '';
      BZ.yobuTojiru();
      S.edit = S.kesu = false;
      S.choose = '';
      if (r.a !== 'tsukuru') S.tasu = S.kouho = '';
      if (!sameBot) S.open = '';
      if (r.b === 'shi' && r.c) S.open = r.c;
      if (r.a === 'tsukuru' && r.b) S.ready = '';
      if (r.a === 'tsukuru' && !r.b && S.ready) { BZ.go('bot/tsukuru/'+S.ready); return; }
    }
    if (!q('.bz-page')) men.innerHTML = '<div class="bz-page"></div><div class="bz-undo"></div>';
    savePos();
    S.painting = true;
    try {
      document.body.classList.toggle('bz-app',!!b);
      put(q('.bz-undo'),BZ.note() || undoH());
      yohaku(changed || S.bottom);
      const page = q('.bz-page');
      if (!S.data) put(page,S.nashi ? '<p class="bz-loading" role="status">この GoalDesk では bot を動かしていない</p>' :  // 検査用のサーバー
        S.offline ? `<div class="bz-loading" role="alert">GoalDesk につながらない${bt('retry','もう一度つなぐ')}</div>` : '<p class="bz-loading" role="status">bot を読み込んでいる</p>');
      else if (b) BZ.heya(page,b);
      else if (r.a === 'tsukuru' && r.b) put(page,BZ.tsukuru());
      else iriguchi(page,r);
      S.page = location.hash;
      undoBasho();
      if (active && !old.isConnected && (!changed || sameBot)) {
        const next = all('input,textarea,select,button,a').find(el => key(el) === fk && el.getClientRects().length);
        // iPhone では、選ぶ欄に入れ直すと、選び終わった面がまた開く。
        if (next && !(IP && next.matches('select,[type=time]'))) {
          next.focus({preventScroll:true});
          if (start != null && next.setSelectionRange) {
            next.setSelectionRange(start,end,old.selectionDirection || 'none');
            next.scrollTop = inner;
          }
        }
        // 押した物が無くなったら、書く欄へ移す。キーで使う人が、置き場所を失わないように。
        if (!IP && !changed && document.activeElement === document.body) (migi && q('.bz-pa .bz-rb') || q('.bz-rb'))?.focus({preventScroll:true});
      }
      restorePos(r,changed);
      todoku(changed,sameBot);
      kuraberu(mae);
      sokoMiru();
      BZ.hikaraseru();
      if (b && q('.bz-lo') && S.kita !== location.hash) { S.kita = location.hash; BZ.mitaIma(); }
      else if (!q('.bz-lo')) S.kita = '';
      // PC では、bot を選んだらすぐ書ける。ほかの欄に書いている間は、取り上げない。
      // 作ったばかりの bot は、読めてから書く欄が出る。出るまで待って入れる。
      const ima = document.activeElement;
      if (changed) S.kakeru = !IP && !S.reveal;
      const ran = S.kakeru && (q('.bz-pa .bz-rb') || q('.bz-rb') || r.a === 'gurupu' && q('.gr-m button:enabled'));
      if (ran) {
        S.kakeru = false;
        if (!men.contains(ima) && !ima?.matches('input,textarea,select,[contenteditable]')) ran.focus({preventScroll:true});
      }
      if (S.fokasu && !IP) q('.bz-pa .bz-rb')?.focus({preventScroll:true});
      S.fokasu = false;
      if (S.reveal) { q(S.reveal)?.scrollIntoView({block:'nearest'}); S.reveal = ''; }
      if (changed && (r.b === 'shi' || r.b === 'mono') && r.c) q('.bz-pn .bz-sh.on')?.scrollIntoView({block:'nearest'});
    } finally { S.painting = false; }
  }
  function resetSelect() {
    for (const el of all(tokoro() ? '.bz-wm,.bz-pn' : '.bz-page,.bz-nk2,.bz-wm')) html.delete(el);
  }
  Object.assign(BZ,{put,paint,undo,resetSelect,kagi:key,undoBasho,ugoita,shita,atama});
})();
