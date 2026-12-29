/* 操作は #bzmen の中だけで受ける。 */
;(() => {
  const {S,men,q,route,go,bot,job,tokoro,post,keep,draft,fail} = BZ, paint = () => BZ.paint();
  const RAN = 'textarea[data-i],input[data-i]';
  /* 画面の行き先が替わったあとに届いた文字も、書いた所の分として扱う。 */
  function edit(t,commit) {
    S.mae = S.page === location.hash ? '' : S.page;
    try { BZ.edit(t,commit); } finally { S.mae = ''; }
  }
  function owaru(t) {
    if (!t.value.trim() && t.dataset.before) t.value = t.dataset.before;
    edit(t,true);
  }
  /* 時刻は、1 文字打つたびに「変わった」と知らせが来る。欄を離れた時に 1 回だけ保存する。 */
  function jikoku(t) {
    if (t.value === t.defaultValue) return;
    if (t.value) t.defaultValue = t.value; // 続けて離れた知らせが来ても、2 回保存しない
    S.mae = S.page === location.hash ? '' : S.page;
    try { change(t); } finally { S.mae = ''; }
  }
  /* 欄を離れずに画面が替わるとき (履歴で戻る・ほかのタブ) に、書いていた文を保存する。 */
  function hanareru() {
    const t = document.activeElement;
    if (S.data && men.contains(t) && t.matches(RAN)) owaru(t);
    else if (S.data && men.contains(t) && t.dataset.c === 'ji') jikoku(t);
  }
  /* 書く欄は、ホーム・会話・スレッドのどれか。押した欄の文だけを送る。 */
  function tanomu(ka) {
    const t = q('.bz-rb',ka), k = t.dataset.k, text = draft(k);
    if (!text.trim()) return t.focus();
    const [b,oya] = k === 'home' ? [BZ.ate()?.id] : k.split('/'), p = tokoro(b);
    if (!p || !BZ.isH(p) && !BZ.hozonMae('')) return;
    if (k === 'home') keep(k,'');
    BZ.yobuTojiru();
    const w = text.trim(), ban = S.banL.get(BZ.dkey(b,oya)+'\n'+w);  // 返事だけ切れた文を直さずに送るときは、同じ番号にする。届いていれば 2 回入らない
    BZ.okuru({k:'tanomu',b,w,...(oya ? {oya} : {}),...(ban ? {ban} : {})},text);
    if (k === 'home') go('bot/'+b);
    else if (!IP) t.focus({preventScroll:true});  // 送るボタンを押したあとも、続けて書ける
  }
  function oboe(b) {
    const k = 'o'+b.id, w = draft(k);
    if (!w.trim()) { q('[data-i="oboe"]')?.focus(); return; }
    post({k:'oboe',b:b.id,w:w.trim()},() => { if (draft(k) === w) keep(k,''); });
  }
  /* 押したボタンに「コピーした」と出し、少ししたら元の字に戻す。 */
  function kopi(el,w) {
    utsusu(w).then(ok => {
      el.dataset.moto ??= el.innerHTML;  // 続けて押しても、元の字を取り違えない
      el.innerHTML = ok ? IC.ok + 'コピーした' : 'コピーできなかった';
      clearTimeout(+el.dataset.toki);
      el.dataset.toki = setTimeout(() => { el.innerHTML = el.dataset.moto; delete el.dataset.moto; },1600);
    });
  }
  function click(el) {
    if (BZ.nrAction(el) || BZ.teOsu(el) || BZ.osuT(el)) return;
    const {a,i,n,v,k,j,kind} = el.dataset, b = tokoro();
    switch (a) {
      case 'replyHere': q('.bz-rb',el.closest('.bz-kw'))?.focus({preventScroll:true}); return;
      case 'threadTop': {
        const lo = q('.bz-lo[data-sc^="th"]');
        if (lo) lo.scrollTop = 0;
        return;
      }
      case 'storage': BZ.storageAction(v); return;
      case 'retry':
        for (const [key,item] of S.mono) if (item === false) S.mono.delete(key);
        el.disabled = true; el.textContent = 'つないでいる';
        BZ.sync(true).finally(() => { if (el.isConnected) { el.disabled = false; el.textContent = 'もう一度つなぐ'; } });
        return;
      case 'close': S.error = ''; S.errorS = null; break;
      case 'undo': post({k:'undo',n},() => { S.undo = S.undo.filter(x => x.n !== n); }); return;
      case 'kouho': S.kouho = i; S.reveal = `[data-kouho="${i}"]`; go('bot/tsukuru'); return;
      case 'kuwashiku': S.kouho = S.kouho === i ? '' : i; break;
      case 'shin': S.tasu = S.kouho = ''; go('bot/tsukuru'); return;
      case 'candidate': BZ.an(i); return;
      case 'an': BZ.an(); return;
      case 'tanomu': tanomu(el.closest('.bz-ka')); return;
      case 'ushi': post({k:a,moto:i}); return;
      case 'tomeru': post({k:a,[kind]:k,...(el.dataset.o ? {oya:el.dataset.o} : {})}); return;
      case 'tasu': S.tasu = b.id; go('bot/tsukuru'); return;
      case 'tsukuru': if (BZ.hozonMae('d')) BZ.decide(true,'d'); return;
      case 'tame': if (BZ.hozonMae(n)) BZ.decide(false,n); return;
      case 'on':
        if (!S.data.jidou) return fail(BZ.offText);
        post({k:a,b:i,s:n,on:!job(n,bot(i)).on}); return;
      case 'ake': S.open = S.open === n ? '' : n; S.choose = ''; break;
      case 'miru': S.choose = S.choose === n ? '' : n; break;
      case 'hani': S.choose = S.choose === 'hani' ? '' : 'hani'; break;
      case 'jihiku': case 'jitasu': BZ.alter(n,a,v,j); return;
      case 'choice':
        if (el.getAttribute('aria-checked') === 'true') return;
        if (k === 'shiraseru') BZ.changeDraft({shiraseru:v});
        else BZ.alter('d',k,v);
        return;
      case 'naosu':
        S.edit = !S.edit; paint();
        if (S.edit) q('[data-i="suru"]')?.focus({preventScroll:true});
        return;
      case 'kao': BZ.openKao(); return;
      case 'hozon': BZ.hozon(n,k,true); return;
      case 'suteru': BZ.suteru(n,k); return;
      case 'utsusu': kopi(el,S.mono.get(n)); return;
      case 'kopi': kopi(el,BZ.kopi(BZ.sagasuG(b,n))); return;
      case 'ugokasu':
        if (!BZ.hozonMae(n)) return;
        // iPhone では、受け付けられたら会話に戻る。断られたときは、直しかけの文がある面に残る。
        BZ.okuru({k:a,b:b.id,s:n},'',() => { if (IP && route().a === b.id && route().b) { S.bottom = 'lo'; go('bot/'+b.id); } });
        return;
      case 'kotae': BZ.kotaeru(el.closest('[data-p]')?.dataset.p || b.id,n,v); return;
      case 'oboe': oboe(b); return;
      case 'wasure': post({k:'oboe',b:b.id,n}); return;
      case 'kesu': S.kesu = !S.kesu; if (S.kesu) S.reveal = '.bz-ak'; break;
      // PC では、読み直したあとに update() が残りの bot を出す。
      case 'shimau': post({k:a,b:el.dataset.p || b.id},() => { if (IP && route().a === b.id) go('bot'); }); return;
      case 'modosu': post({k:a,b:i}); return;
      case 'tsuzukeru': post({k:a,b:el.dataset.p || b.id,s:n}); return;
      case 'hazusu': post({k:a,b:el.dataset.p || b.id,s:n},() => { S.open = ''; }); return;
      case 'model': BZ.openModels(el); return;
      case 'cancelModel': el.closest('dialog').close(); return;
      case 'pick': case 'pickef': el.closest('dialog').close(); BZ.setModel(el.dataset.for,v,a === 'pickef'); return;
    }
    paint();
  }
  function change(el) {
    if (BZ.teKae(el) || BZ.kaeT(el)) return;
    const {c,k,n,j} = el.dataset, v = el.value;
    if (['hi','nichi','ji','itsu','yame'].includes(c)) return BZ.alter(n,c,v,j);
    if (c === 'model' || c === 'effort') return BZ.setModel(el.dataset.for,v,c === 'effort');
    if (c === 'miru') return BZ.miruChange(n,k,v);
    if (c === 'hani') return BZ.haniChange(k,v);
    if (c === 'kaki') return BZ.save('',{kaki:{[k]:v}});
    if (c === 'shiraseru' || c === 'nagai_fun') return BZ.save(n,{[c]:c === 'nagai_fun' ? +v : v});
    if (c === 'ireru') { BZ.form().ireru = v; BZ.invalidate('d'); paint(); }
  }
  /* iPhone では、キーボードの裏に入った欄が、字を打つまで見えない。キーボードが出て画面が縮んだら、見える所へ出す。書く欄 (.bz-rb) は、いつもキーボードの上にある。 */
  function mieruT(t) {
    if (t.matches('.bz-rb')) return;
    const f = () => {
      const r = t.getBoundingClientRect();
      if (document.activeElement === t && document.body.classList.contains('kbd') && (r.bottom > visualViewport.height - 8 || r.top < 120)) t.scrollIntoView({block:'center'});
    };
    for (const ms of [50,500,950]) setTimeout(f,ms);  // 初めは見込みの高さで縮み、キーボードが出きると、本当の高さになる
  }
  function listen() {
    const flush = () => { if (S.pending && !S.ime && !S.pressing) paint(); };
    men.addEventListener('compositionstart',() => { S.ime = true; });
    men.addEventListener('compositionend',e => { S.ime = false; edit(e.target,false); setTimeout(flush,0); });
    men.addEventListener('pointerdown',() => { S.pressing = true; });
    for (const event of ['pointerup','pointercancel','blur']) window.addEventListener(event,() => {
      if (S.pressing) setTimeout(() => { S.pressing = false; flush(); },80);
    });
    men.addEventListener('focusin',e => {
      const t = e.target;
      if (t.matches('[data-i=na],[data-i=suru],[data-i=yaku]')) t.dataset.before = t.value;
      // iPhone の時刻の欄は、キーボードでなく選ぶ面が開く。元の画面に知らせると、キーボードの分だけ画面が一度縮む。
      if (IP && t.matches('[type=time]')) e.stopPropagation();
      if (t.matches('.bz-rb')) BZ.tatamu();
      if (t.matches('[data-i=me]')) t.dataset.before = '';
      S.erabu = IP && t.matches('select,[type=time]') ? Date.now() : 0;
      if (IP && !S.painting && t.matches(RAN)) mieruT(t);  // 描き直しで欄に入り直した時は、見ている所を動かさない
    });
    men.addEventListener('input',e => {
      if (e.target.matches(RAN)) edit(e.target,false);
      if (e.target.matches('.bz-rb')) BZ.yobuMiru(e.target);
    });
    // 履歴で戻った直後は、前の画面がまだ見えていることがある。押した物を、戻った先の bot に入れない。
    const zure = () => { if (S.page === location.hash) return false; S.pressing = false; paint(); return true; };
    men.addEventListener('change',e => {
      S.erabu = 0;
      if (!e.target.dataset.c || e.target.dataset.c === 'ji' || zure()) return;
      S.kimeta = true;  // 一覧が閉じきる前でも、選んだ結果はすぐ出す
      S.jibunde = true;
      try { change(e.target); } finally { S.kimeta = S.jibunde = false; }
    });
    men.addEventListener('focusout',e => {
      const t = e.target;
      // すぐたたむと、書く欄の中のボタンが指の下から動く。押し終わるのを待つ。
      const ka = t.closest('.bz-ka');
      if (ka) setTimeout(() => { BZ.tatamu(); if (!ka.contains(document.activeElement)) q('.tk-yobu',ka)?.remove(); },250);
      if (!S.painting && S.erabu) { S.erabu = 0; setTimeout(flush,0); }
      if (S.painting || !t.matches(RAN+',[data-c=ji]')) return;
      // 欄から欄へ移る途中。いま描き直すと、移った先の欄が消える。
      const mae = S.pressing;
      S.pressing = true;
      try { (t.dataset.c === 'ji' ? jikoku : owaru)(t); } finally { S.pressing = mae; }
      setTimeout(flush,0);
    });
    men.addEventListener('keydown',e => {
      e.stopPropagation();
      if (S.ime || e.isComposing || e.keyCode === 229) return;
      if (BZ.yobuKey(e) || BZ.escKey(e) || eraKey(e)) return;
      if (e.key !== 'Enter' || e.repeat) return;
      if (e.target.dataset.i === 'text' && !IP && (e.ctrlKey || e.metaKey)) { e.preventDefault(); q('.bz-ok',e.target.closest('.bz-ka'))?.click(); }
      if (e.target.dataset.i === 'oboe') { e.preventDefault(); oboe(tokoro()); }
      if (e.target.matches('[data-i="na"],[data-i="folder"],[data-c=ji]')) { e.preventDefault(); e.target.blur(); }
    });
    /* 1 つだけ選ぶ所は、矢印で動かす。 */
    function eraKey(e) {
      const muki = {ArrowDown:1,ArrowRight:1,ArrowUp:-1,ArrowLeft:-1}[e.key], waku = muki && e.target.matches('[role=radio]') && e.target.closest('[role=radiogroup]');
      if (!waku) return false;
      const l = BZ.all('[role=radio]:enabled',waku), t = l[(l.indexOf(e.target) + muki + l.length) % l.length];
      e.preventDefault();
      t.focus();
      t.click();
      return true;
    }
    /* 押すと並びが動いて、同じ所に別のボタンが来ることがある。続けて 2 回押した 2 回目を、そのボタンに入れない。 */
    let mae = {t:-1e9};
    function nido(e) {
      const osu = e.target.closest('a,button,input[type=checkbox]');
      if (!osu || !e.detail || osu.dataset.a === 'shita') return false;  // キーで押した分は、選んでいる物にしか当たらない。「新しい返事」は、続けて押すと次の返事へ進む
      const k = BZ.kagi(osu), x = e.clientX, y = e.clientY;
      const betsu = e.timeStamp - mae.t < 500 && Math.hypot(x - mae.x,y - mae.y) < 24 && k !== mae.k;
      mae = {t:e.timeStamp,x,y,k:betsu ? mae.k : k};
      return betsu;
    }
    // タップとリンクの行き先を揃える。長押し、範囲選択、横スクロール、内部の操作は奪わない。
    let press;
    men.addEventListener('pointerdown',e => {
      const row = e.target.closest('.tk-m[data-thread]');
      press = row && e.isPrimary && e.button === 0 ? {row,x:e.clientX,y:e.clientY,t:e.timeStamp,selected:!getSelection()?.isCollapsed} : null;
    },{passive:true});
    men.addEventListener('pointercancel',() => { press = null; },{passive:true});
    function threadTap(e) {
      const row = e.target.closest('.tk-m[data-thread]'), start = press;
      press = null;
      if (!row || e.defaultPrevented || e.button !== 0 || e.detail > 1 || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || S.ime || zure()) return;
      if (e.target.closest('a,button,input,textarea,select,summary,details,video,audio,pre,code,table,[role=button],[contenteditable],[data-act],.bz-te,.bz-to,.tk-ax')) return;
      if (!getSelection()?.isCollapsed || e.detail && (!start || start.row !== row || start.selected || e.timeStamp-start.t > 550 || Math.hypot(e.clientX-start.x,e.clientY-start.y) > 9)) return;
      const p = tokoro(), key = BZ.id(row.dataset.thread);
      if (!p || !key) return;
      S.pressing = false;
      S.fokasu = true;
      if (row.dataset.r !== key) S.hikaru = row.dataset.r;
      go(`bot/${p.id}/s/${key}`);
    }
    men.addEventListener('click',e => {
      const el = e.target.closest('[data-a]');
      if (nido(e) || el && e.detail && BZ.ugoita(el)) { S.pressing = false; e.preventDefault(); e.stopPropagation(); return; }
      if (!el) { threadTap(e); return; }
      if (el.disabled) return;
      if (el.matches('a[data-a="mitsuke"]')) {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        e.preventDefault();  // 古い発言の読み込みを待ってから、対象を開く。
      }
      e.stopPropagation();
      if (zure() || S.ime) return;
      S.pressing = false;
      if (document.activeElement?.dataset?.c === 'ji') hanareru(); // iPhone は、ボタンを押しても欄から離れないことがある
      S.jibunde = true;
      try { click(el); } finally { S.jibunde = false; }
      flush();
    });
  }
  Object.assign(BZ,{listen,hanareru});
})();
