/* 会話履歴は開いたときの順序を保つ。区切りを変えず、元の発言か返信先を開く。 */
;(() => {
  const {S,men,q,esc,id,ms,time} = BZ;
  const LIMIT = 20;
  // 読み込んだ範囲より前にある返信元も log の先頭に届く。主会話に混ぜず、返信の表題にだけ使う。
  function hanashi(rows,moto,mae) {
    const l = [], sure = new Map();
    let wa = null, tochuu = !!mae;
    for (const x of rows) {
      if ('kiri' in x) {
        if (x.kiri) { wa = null; tochuu = false; }
        continue;
      }
      if (x.oya) {
        const t = sure.get(x.oya) || {oya:x.oya,first:moto.get(x.oya),n:0};
        t.last = x;
        t.n++;
        sure.set(x.oya,t);
      } else {
        if (!wa) { wa = {first:x,tochuu}; l.push(wa); }
        wa.last = x;
        if (!x.jibun) wa.bot = x;
      }
    }
    if (wa) wa.ima = true;
    return l.concat([...sure.values()]).sort((a,b) => ms(b.last.t) - ms(a.last.t));
  }
  function rirekiLabel(p) {
    if (!p?.log?.length || BZ.isH(p)) return '';
    if (p.saki) return '会話履歴';
    const n = hanashi(p.log,new Map(),false).length;
    return n ? `会話履歴　${n}件` : '';
  }

  function gyou(t,i,archive) {
    const {first:x,last:y,oya,ima,bot} = t;
    const kind = oya ? `スレッド · 返信 ${Math.max(x?.hen || 0,t.n)} 件` : (ima ? '今の会話' : '前の会話') + (t.tochuu ? 'の途中から' : '');
    const w = a => a && (BZ.hira(a) || a.toi?.w || a.na || BZ.owari[BZ.jou(a)]);
    const title = w(x) || w(y) || kind, last = x && x !== y ? w(y) : '';
    const reply = !archive && !oya && !ima && bot;
    return `<li><button type="button" class="brk-item" data-brk="open" data-index="${i}">
      <span class="brk-meta"><span>${kind}</span><time>${time(y.t)}</time></span>
      <b>${esc(title)}</b>${last && last !== title ? `<span class="brk-end">${esc(last)}</span>` : ''}${IC.next}</button>
      ${reply ? `<button type="button" class="brk-re" data-brk="reply" data-index="${i}">${IC.talk}最後の返事に返信</button>` : ''}</li>`;
  }
  function rirekiOpen(p,origin) {
    if (!id(p?.id) || BZ.isH(p) || q('dialog[open]')) return;
    const h = p.id, page = location.hash, box = document.createElement('dialog');
    box.className = 'bz-picks bz-rireki';
    box.tabIndex = -1;
    box.setAttribute('aria-label',p.na+' の会話履歴');
    box.innerHTML = `<header>${BZ.kao(p,36)}<div><b>会話履歴</b><small>${esc(p.na)}</small></div>
      <button type="button" data-brk="close" aria-label="閉じる">${IC.x}</button></header>
      <div class="brk-list"><ul></ul><p class="brk-void">まだ会話はありません</p>
      <button type="button" data-brk="more"></button></div><div class="brk-note" role="status"></div>`;
    const ul = q('ul',box), more = q('[data-brk=more]',box), note = q('.brk-note',box);
    const moto = new Map(), ids = new Set(), read = new Set();
    let rows = [], saki = '', l = [], count = LIMIT, loading = null, chose = false;
    const active = () => box.open && location.hash === page && S.live;
    function add(r) {
      const start = r.saki ? r.log.findIndex(x => x.id === r.saki) : 0;
      if (start < 0 || r.saki && read.has(r.saki) || r.log.some(x => !id(x.id) || x.oya && !id(x.oya))) throw Error();
      if (r.saki) read.add(r.saki);
      for (const x of r.log) if (!moto.has(x.id)) moto.set(x.id,x);
      const part = r.log.slice(start).filter(x => !ids.has(x.id));
      for (const x of part) ids.add(x.id);
      rows = part.concat(rows);
      saki = r.saki;
      l = hanashi(rows,moto,saki);
    }
    function show() {
      ul.innerHTML = l.slice(0,count).map((t,i) => gyou(t,i,p.archive)).join('');
      q('.brk-void',box).hidden = !!(l.length || saki);
      more.hidden = count >= l.length && !saki;
      more.textContent = count < l.length ? `さらに ${Math.min(LIMIT,l.length-count)} 件を見る` : '前の記録を読む';
    }
    // 古い会話を表示するまで、本体のスクロール位置・履歴と既読には触れない。
    async function load(path,done) {
      const controller = new AbortController();
      loading = controller;
      const timer = setTimeout(() => controller.abort(),10000);
      box.setAttribute('aria-busy','true');
      note.textContent = '読み込んでいます';
      try {
        const r = await totte(path,{cache:'no-store',signal:controller.signal});
        if (!active()) return;
        if (!Array.isArray(r?.log) || !r.log.length) throw Error();
        note.textContent = '';
        done(r);
      } catch {
        if (active()) note.textContent = '読み込めませんでした。もう一度押してください。';
      } finally {
        clearTimeout(timer);
        loading = null;
        box.removeAttribute('aria-busy');
      }
    }
    function further() {
      const shown = Math.min(l.length,count), top = box.scrollTop, key = more.matches(':focus-visible');
      const update = () => {
        count = shown + LIMIT;
        show();
        box.scrollTop = top;
        if (key || more.hidden) {
          const next = q(`[data-brk=open][data-index="${Math.min(shown,l.length-1)}"]`,box);
          (next || box).focus({preventScroll:!key});
        }
      };
      if (count < l.length) return update();
      if (saki) load(`/api/bot/heya/${h}?mae=${id(saki)}`,r => {
        add(r);
        update();
        if (saki && l.length === shown) note.textContent = time(rows[0].t)+' まで読み込みました。';
      });
    }
    function jump(t,reply) {
      const oya = reply ? t.bot.id : t.oya, n = reply ? oya : oya ? t.last.id : t.first.id;
      const here = BZ.tokoro(h);
      if (!here) { note.textContent = 'この bot は見つかりませんでした。'; return; }
      const go = () => {
        chose = true;
        box.close();
        S.hikaru = n;
        if (reply) S.fokasu = true;
        BZ.go(`bot/${h}${oya ? '/s/'+oya : ''}`);
      };
      if (oya) {
        const a = BZ.zenbu(here).filter(x => x.id === oya || x.oya === oya), x = a.find(x => x.id === oya);
        if (x && a.length > (x.hen || 0) && a.some(y => y.id === n)) return go();
        const v = S.data.v;
        return load(`/api/bot/wa/${h}/${id(oya)}`,r => {
          if (r.log[0].id !== oya || !r.log.some(y => y.id === n)) throw Error();
          S.wa.set(h+'/'+oya,{v,rows:r.log});
          go();
        });
      }
      if (BZ.miete(here,n)) return go();
      load(`/api/bot/heya/${h}?kara=${id(n)}`,r => {
        if (!r.log.some(y => y.id === n)) throw Error();
        S.furui.set(h,{saki:r.saki,rows:r.log});
        go();
      });
    }
    box.addEventListener('click',e => {
      e.stopPropagation();
      const b = e.target.closest('[data-brk]'), k = b?.dataset.brk;
      if (e.target === box || k === 'close') { box.close(); return; }
      if (!b || !active() || loading) return;
      note.textContent = '';
      if (k === 'more') further();
      else jump(l[+b.dataset.index],k === 'reply');
    });
    box.addEventListener('close',() => {
      loading?.abort();
      box.remove();
      BZ.tatamu();
      if (!chose && S.live && location.hash === page && origin?.isConnected) origin.focus({preventScroll:true});
      if (S.pending) BZ.paint();
    });
    try {
      add({log:p.log || [],saki:p.saki});
      show();
    } catch {
      q('.brk-list',box).hidden = true;
      note.textContent = '会話履歴を読み込めませんでした。開き直してください。';
    }
    men.append(box);
    box.showModal();
    box.focus();
  }
  Object.assign(BZ,{rirekiLabel,rirekiOpen});
})();
