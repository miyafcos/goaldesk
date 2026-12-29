/* 「…」と長押し、右クリックの行き先をそろえる。押した行・区切りは名前でなく番号で扱う。 */
;(() => {
  const {S,men,q,esc,tokoro,isH,go,fu,post,nrIcons:ic,nrPrefs:prefs} = BZ;
  function popup(origin,label,body,action) {
    if (q('dialog[open]')) return;
    const box = document.createElement('dialog'), page = location.hash;
    box.className = 'nr-menu';
    box.setAttribute('aria-label',label);
    box.innerHTML = body;
    const vv = window.visualViewport;
    function fit() {
      if (!box.open) return;
      const rect = origin.getBoundingClientRect();
      const width = vv?.width || innerWidth, height = vv?.height || innerHeight;
      const cs = getComputedStyle(box);
      const edge = side => Math.max(12,parseFloat(cs.getPropertyValue('--nr-'+side)) || 0);
      const x0 = (vv?.offsetLeft || 0) + edge('left'), y0 = (vv?.offsetTop || 0) + edge('top');
      const usableW = width - edge('left') - edge('right'), usableH = height - edge('top') - edge('bottom');
      box.style.setProperty('--nr-w',Math.max(1,usableW)+'px');
      box.style.setProperty('--nr-h',Math.max(1,usableH)+'px');
      const w = box.offsetWidth, h = box.offsetHeight;
      const x = IP ? rect.right-w : rect.left;
      const below = rect.bottom+4, above = rect.top-h-4;
      const hi = y0+usableH-h;
      const y = below <= hi ? below : above >= y0 ? above : rect.top-y0 < usableH/2 ? below : above;
      box.style.left = Math.max(x0,Math.min(x0+usableW-w,x))+'px';
      box.style.top = Math.max(y0,Math.min(hi,y))+'px';
    }
    let chosen = false;
    box.addEventListener('click',e => {
      e.stopPropagation();
      const b = e.target.closest('[data-nr-op]');
      if (e.target === box || b?.dataset.nrOp === 'close') { box.close(); return; }
      if (!b || b.disabled || !box.open || page !== location.hash || !S.live) return;
      chosen = true;
      box.close();
      action(b.dataset.nrOp);
    });
    box.addEventListener('close',() => {
      window.removeEventListener('resize',fit);
      vv?.removeEventListener('resize',fit);
      vv?.removeEventListener('scroll',fit);
      box.remove();
      if (!chosen && S.live && location.hash === page && origin.isConnected) origin.focus({preventScroll:true});
      if (S.pending) BZ.paint();
    });
    box.addEventListener('keydown',e => {
      if (!['ArrowUp','ArrowDown','Home','End'].includes(e.key)) return;
      const rows = BZ.all('button:enabled',box), i = rows.indexOf(document.activeElement);
      e.preventDefault();
      rows[e.key === 'Home' ? 0 : e.key === 'End' ? rows.length-1 : (i + (e.key === 'ArrowUp' ? -1 : 1) + rows.length)%rows.length].focus();
    });
    men.append(box);
    box.showModal();
    fit();
    window.addEventListener('resize',fit);
    vv?.addEventListener('resize',fit);
    vv?.addEventListener('scroll',fit);
  }
  const head = (w,kao='') => `<header>${kao}<strong>${esc(w)}</strong><button type="button" aria-label="閉じる" data-nr-op="close">${IC.x}</button></header>`;
  const item = (a,w,icon,off=false) => `<button type="button" data-nr-op="${a}"${off ? ' disabled' : ''}>${icon}<span>${w}</span></button>`;
  function chooseLayout(origin) {
    const current = document.documentElement.dataset.gdLayout;
    const list = BZ.layoutChoices.map(([k,label,tip]) =>
      `<button type="button" data-nr-op="${k}" aria-pressed="${current===k}"><span>${label}</span><small>${tip}</small>${current===k?IC.ok:''}</button>`);
    popup(origin,'一覧と会話の表示',head('一覧と会話の表示')+list.join(''), k=>{
      BZ.applyLayout(k,true);
      origin.focus({preventScroll:true});
    });
  }
  const petIcon = '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M8 7C5 5 4 4 3 4v7a9 9 0 0 0 9 10 9 9 0 0 0 9-10V4l-5 3a15 15 0 0 0-8 0ZM8 12v1m8-1v1m-5 3 1 1 1-1"/></svg>';
  function filter(origin) {
    const rows = BZ.tokoroL();
    const l = BZ.nrFilters.map(([k,w,keep]) => `<button type="button" data-nr-op="${k}" aria-pressed="${k === BZ.nrCurrent()[0]}"><span>${w}</span><small>${rows.filter(keep).length}</small>${k === BZ.nrCurrent()[0] ? IC.ok : ''}</button>`);
    popup(origin,'一覧を絞り込む',head('一覧を絞り込む') + l.join(''),k => {
      BZ.sagasuT();
      go(k === 'all' ? 'bot' : 'bot/list/'+k);
    });
  }
  function show(p,on) {
    const pref = prefs();
    if (on) {
      pref.hide.delete(p.id);
      pref.fold.delete(fu(p).tome ? 'pin' : isH(p) ? 'group' : 'bot');
    } else pref.hide.add(p.id);
    BZ.nrSave();
    BZ.paint();
    const target = q(on ? `[data-nr="${p.id}"] a` : '[data-a="nrFold"][data-k="hidden"]');
    target?.focus({preventScroll:true});
    if (!IP) target?.scrollIntoView({block:'nearest'});
  }
  const last = p => p.kiriLast === undefined ? p.log?.findLast(x => !x.oya) : p.kiriLast;
  /* 画面を見た後に別の端末で区切られても、古い表示から逆の操作をしない。 */
  async function separate(p,n,open=false) {
    const page = location.hash;
    if (!p || isH(p) || p.archive || BZ.busy(p)) return;
    if (n) {
      const r = await post({k:'kiri',b:p.id,n});
      if (!r) { BZ.sync(true); return; }
    }
    if (!S.live || page !== location.hash) return;
    S.bottom = 'lo';
    if (open) { BZ.sagasuT(); go('bot/'+p.id); } else BZ.paint();
  }
  function history(p,origin) {
    if (isH(p)) go('bot/'+p.id+'/wa');
    else BZ.rirekiOpen(p,origin);
  }
  function menu(p,origin) {
    if (!p || p.archive || !origin || S.ime || !S.live || S.page !== location.hash) return;
    const g = isH(p), f = fu(p), prev = last(p), off = !g && BZ.busy(p);
    const h = head(p.na,BZ.kaoP(p,30)) +
      item('new',off ? '実行中は区切れません' : '新しい話を始める',ic.new,off) +
      item('history',g ? '話の一覧' : '会話履歴',IC.talk) +
      (g ? item('men','メンバー',BZ.kaoP(p,20)) : item('shi','仕事と実行予定',ic.time)) +
      (g ? '' : item('pets','アイコンを選ぶ',petIcon)) +
      item('set','設定',ic.setting) + '<hr>' +
      item('pin',f.tome ? '固定を外す' : '上に固定する',ic.pin) +
      item('hide','この端末で非表示にする',ic.hide);
    popup(origin,p.na+' の操作',h,k => {
      const b = tokoro(p.id);
      if (!b || b.archive) return BZ.fail('この会話は一覧にありません。');
      if (k === 'new') {
        if (g) { BZ.sagasuT(); S.bottom = 'lo'; go('bot/'+b.id); return; }
        if (BZ.busy(b)) return BZ.fail('仕事が終わってから新しい話を始めてください。');
        if (last(b)?.id !== prev?.id) return BZ.fail('会話が更新されました。もう一度、操作を選んでください。');
        separate(b,prev && !prev.kiri ? prev.id : '',true);
      } else if (k === 'history') history(b,origin);
      else if (k === 'pets') BZ.openPet(b.id,origin);
      else if (k === 'pin') {
        if (!f.tome) { prefs().fold.delete('pin'); BZ.nrSave(); }
        if (!!fu(b).tome !== !!f.tome) { BZ.paint(); return; }
        BZ.fuChange(b,'tome');
      } else if (k === 'hide') show(b,false);
      else go('bot/'+b.id+'/'+k);
    });
  }
  function act(el) {
    const {a,k,p} = el.dataset;
    switch (a) {
      case 'nrFold': {
        const f = prefs().fold;
        if (!f.delete(k)) f.add(k);
        BZ.nrSave(); BZ.paint(); break;
      }
      case 'nrRest': {
        (S.nrLong ||= new Set()).add(k);
        BZ.paint(); q(`#nr-${k} li:nth-child(21) a`)?.focus({preventScroll:true}); break;
      }
      case 'nrLayout': chooseLayout(el); break;
      case 'nrFilter': filter(el); break;
      case 'nrShow': if (tokoro(p)) show(tokoro(p),true); break;
      case 'nrMore': menu(tokoro(p),el); break;
      case 'nrHistory': if (tokoro(p)) history(tokoro(p),el); break;
      default: return false;
    }
    return true;
  }
  /* 指が動いたらスクロールを優先する。押したまま開いたメニューには、離した瞬間のクリックを渡さない。 */
  let hold, suppress = null;
  const cancel = () => { clearTimeout(hold?.timer); hold = null; };
  function open(row) {
    const origin = q('.nr-more',row);
    if (!origin || !origin.isConnected) return;
    S.pressing = false;
    menu(tokoro(row.dataset.nr),origin);
  }
  men.addEventListener('contextmenu',e => {
    const row = e.target.closest('.nr-row:has(.nr-more)');
    if (!row) return;
    e.preventDefault(); cancel(); open(row);
  });
  men.addEventListener('pointerdown',e => {
    cancel(); suppress = null;
    const row = e.target.closest('.nr-row:has(.nr-more)');
    if (!row || !e.isPrimary || e.button || e.pointerType === 'mouse') return;
    hold = {x:e.clientX,y:e.clientY,timer:setTimeout(() => {
      suppress = {t:performance.now(),x:e.clientX,y:e.clientY};
      cancel(); open(row);
    },480)};
  },{passive:true});
  men.addEventListener('pointermove',e => {
    if (hold && Math.hypot(hold.x-e.clientX,hold.y-e.clientY) > 9) cancel();
  },{passive:true});
  for (const k of ['pointerup','pointercancel','blur','hashchange','scroll']) addEventListener(k,cancel,{capture:true,passive:true});
  men.addEventListener('click',e => {
    if (suppress && e.detail && performance.now()-suppress.t < 1600 && Math.hypot(e.clientX-suppress.x,e.clientY-suppress.y) < 16) {
      e.stopImmediatePropagation(); e.preventDefault(); suppress = null;
    }
  },true);
  Object.assign(BZ,{nrAction:act,nrSeparate:separate,nrLast:last});
})();
