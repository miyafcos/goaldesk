/* アイコンを決めるダイアログ。「決める」を押すまで保存しない。開いているタブの中身を使う。 */
;(() => {
  const {S,q,all,esc,bot,bt,route,post,kao,jiL,emoji} = BZ;
  const IRO = ['eaf0f6','ffffff','17324f','1f6fd1','2f7d4f','c4211a','b45309','6d4aa8'], K = 256;
  const hiru = c => { // 地の色に対して、白と濃い字の読みやすい方
    const [r,g,b] = [0,2,4].map(i => parseInt(c.slice(i,i+2),16)/255).map(x => x <= .04045 ? x/12.92 : ((x+.055)/1.055)**2.4);
    return .2126*r + .7152*g + .0722*b > .3 ? '17324f' : 'ffffff';
  };
  let ichiran;  // 絵文字の一覧は、開いたときに 1 回だけ読む
  const yomu = () => ichiran ||= fetch('/bot_kao/emoji.json',{signal:AbortSignal.timeout(15000)}).then(r => r.ok ? r.json() : Promise.reject()).catch(e => { ichiran = null; throw e; });

  function openKao(target,origin=document.activeElement) {
    if (q('dialog[open]')) return;
    const f = !target && route().a === 'tsukuru' ? BZ.form() : null, aite = f ? f.d : BZ.tokoro(target);
    if (!aite || aite.archive) return;
    const page = location.hash, pet = !!(BZ.petCatalog?.length && BZ.petPicker);
    const tabs = [['w','絵文字・文字'],['e','画像']];
    if (pet) tabs.unshift(['p','ペット']);
    const w = /^w\/([0-9a-f]{6})\/([0-9a-f]{6})\/(.+)$/su.exec(aite.kao || ''), e = /^e\//.test(aite.kao || '');
    const c = {tab:pet ? 'p' : e ? 'e' : 'w',w:w ? w[3] : '',ao:w ? w[1] : e ? 'ffffff' : '17324f',ji:w && w[2] !== hiru(w[1]) ? w[2] : '',img:null,x:0,y:0,z:0,kaeta:false,machi:false};
    const box = document.createElement('dialog'), $1 = s => q(s,box);
    box.className = 'bz-kd';
    box.setAttribute('aria-label','アイコン');
    box.innerHTML = `<header><b>アイコン</b><span class="kd-owner">${esc(aite.na)}</span>${bt('kd-toji','キャンセル','bz-shizu')}</header>
      <div class="kd-n"><div class="kd-z"><div class="gd-pet-preview" hidden></div><div class="kd-m"></div><canvas width="${K}" height="${K}" tabindex="0" aria-label="切り抜く所。矢印キーでも動かせる" hidden></canvas><div class="kd-s" aria-hidden="true"></div></div>
      <div class="kd-t"><div class="kd-g" role="tablist" aria-label="アイコンの種類">${tabs.map(([k,l]) => `<button type="button" role="tab" data-t="${k}" id="kd-tab-${k}" aria-controls="kd-pane-${k}">${l}</button>`).join('')}</div>
        <div data-p="p" class="gd-pet-panel" hidden></div>
        <div data-p="w"><div class="kd-w"><label><span>アイコンの字　<span class="bz-ne">3 文字まで</span></span><input data-k="w" value="${esc(c.w)}" aria-label="絵文字か文字" placeholder="絵文字か文字" autocomplete="off"></label><label><span>絵文字を探す</span><input type="search" data-k="sagasu" aria-label="絵文字を探す" placeholder="例: 請求書" autocomplete="off"></label></div>
          <div class="kd-e" tabindex="-1"><p class="bz-cc">読み込んでいる</p></div></div>
        <div data-p="e"><div class="kd-f"><label class="bt"><input type="file" accept="image/*" data-k="file">画像を選ぶ</label>${IP ? '' : '<span class="bz-cc">ここに落とすか、コピーした画像を貼り付けてもよい</span>'}</div>
          <label class="kd-o2" hidden><span>大きさ</span><input type="range" min="0" max="100" data-k="z"></label></div>
        <div class="kd-i2"><div class="kd-r" role="group" aria-label="地の色"><span>地の色</span>${IRO.map(x => `<button type="button" data-c="${x}" style="background:#${x}" aria-label="#${x}"></button>`).join('')}<label class="kd-hoka" title="ほかの色"><input type="color" data-k="ao" aria-label="地の色を自由に選ぶ"></label></div>
          <label class="kd-r kd-j"><span>字の色</span><input type="color" data-k="ji" aria-label="字の色"></label></div></div></div>
      <p class="kd-x" role="alert" hidden></p>
      <footer>${bt('kd-nashi','名前の 1 文字にする','bz-shizu')}${bt('kd-kimeru','決める','teib')}</footer>`;
    const cv = $1('canvas'), cx = cv.getContext('2d'), kesu = new AbortController(), on = {signal:kesu.signal};
    const picker = pet && BZ.petPicker(box,aite);
    let emojis = false;
    for (const p of all('[data-p]',box)) {
      p.setAttribute('role','tabpanel');
      p.setAttribute('aria-labelledby','kd-tab-'+p.dataset.p);
      p.id = 'kd-pane-'+p.dataset.p;
    }
    const ng = t => { const p = $1('.kd-x'); p.textContent = t; p.hidden = !t; };
    const moji = () => jiL(c.w.trim()).slice(0,3).join('');
    const ji = () => c.ji || hiru(c.ao);
    /* 何も入れなければ名前の 1 文字目。色も替えていなければ、名前を変えたときに付いてくる形で残す。 */
    const jika = w => w || c.ao !== '17324f' || c.ji ? `w/${c.ao}/${ji()}/${w || jiL((aite.na || '').trim())[0] || '・'}` : '';
    const bai = () => { // 0 は余白つきで全体、100 は 6 倍
      const {naturalWidth:W,naturalHeight:H} = c.img, a = K/Math.max(W,H)*.6, b = K/Math.min(W,H)*6;
      return a*(b/a)**(c.z/100);
    };
    function egaku() {
      const wT = c.tab === 'w', pT = c.tab === 'p';
      for (const t of all('[role=tab]',box)) {
        t.setAttribute('aria-selected',t.dataset.t === c.tab);
        t.tabIndex = t.dataset.t === c.tab ? 0 : -1;
      }
      for (const p of all('[data-p]',box)) p.hidden = p.dataset.p !== c.tab;
      box.classList.toggle('kd-pet',pT);
      $1('.gd-pet-preview').hidden = !pT;
      $1('.kd-i2').hidden = pT;
      $1('.kd-s').hidden = pT;
      cv.hidden = c.tab !== 'e' || !c.img;
      $1('.kd-m').hidden = pT || !cv.hidden;
      box.classList.toggle('kd-gazou',!cv.hidden);
      const use = $1('[data-a=kd-kimeru]');
      if (!c.machi) use.textContent = pT ? '使う' : '決める';
      if (pT) picker.show();
      use.disabled = c.machi || (pT && !picker.key());
      if (pT) return;
      if (wT && !emojis) { emojis = true; sagasu(); }
      for (const x of all('[data-c]',box)) x.setAttribute('aria-pressed',x.dataset.c === c.ao);
      const hoka = !IRO.includes(c.ao); $1('.kd-hoka').classList.toggle('on',hoka); $1('.kd-hoka').style.setProperty('--c',hoka ? '#'+c.ao : '#fff');
      $1('[data-k=ao]').value = '#' + c.ao; $1('[data-k=ji]').value = '#' + ji();
      $1('.kd-j').hidden = !wT || !!moji() && emoji(moji());
      $1('.kd-o2').hidden = !c.img;
      const x = {na:aite.na,kao:wT ? jika(moji()) : e && !c.img ? aite.kao : ''};
      if (cv.hidden) {
        $1('.kd-m').innerHTML = wT || x.kao ? kao(x,120) : '<span class="bz-kao kd-ara2" style="--s:120px">画像なし</span>';
        $1('.kd-s').innerHTML = wT || x.kao ? kao(x,48) + kao(x,32) : '';
        return;
      }
      const s = bai(), W = c.img.naturalWidth*s, H = c.img.naturalHeight*s;
      const osa = (v,n) => { const a = K-n; return Math.min(Math.max(v,Math.min(0,a)),Math.max(0,a)); };
      c.x = osa(c.x,W); c.y = osa(c.y,H);
      cx.fillStyle = '#' + c.ao; cx.fillRect(0,0,K,K);
      cx.imageSmoothingQuality = 'high';
      cx.drawImage(c.img,c.x,c.y,W,H);
      if (all('canvas',$1('.kd-s')).length !== 2) $1('.kd-s').innerHTML = [48,32].map(n => `<canvas class="bz-kao" width="${n*2}" height="${n*2}" style="--s:${n}px"></canvas>`).join('');
      for (const t of all('canvas',$1('.kd-s'))) { const g = t.getContext('2d'); g.imageSmoothingQuality = 'high'; g.drawImage(cv,0,0,t.width,t.height); }
    }
    /* 見ている所の真ん中を動かさずに、大きさだけを変える。 */
    function zoom(z,px = K/2,py = K/2) {
      const a = bai();
      c.z = Math.min(100,Math.max(0,z));
      const b = bai()/a;
      c.x = px-(px-c.x)*b; c.y = py-(py-c.y)*b; c.kaeta = true;
      $1('[data-k=z]').value = c.z;
      egaku();
    }
    let ban = 0;
    async function gazou(file) {
      if (c.machi) return;
      const n = ++ban;
      ng('');
      const url = URL.createObjectURL(file), img = new Image();
      try {
        img.src = url;
        await img.decode();
        if (n !== ban) return;
        if (!img.naturalWidth || !box.open) throw 0;
        c.img = img; c.tab = 'e'; c.kaeta = true;
        const {naturalWidth:W,naturalHeight:H} = img, a = K/Math.max(W,H)*.6, b = K/Math.min(W,H)*6, s = K/Math.min(W,H);
        c.z = 100*Math.log(s/a)/Math.log(b/a);
        c.x = (K-W*s)/2; c.y = (K-H*s)/2;
        $1('[data-k=z]').value = c.z;
        egaku();
      } catch { if (box.open && n === ban) { c.tab = 'e'; egaku(); ng('この画像は開けない。別の画像を選んでほしい'); } }
      finally { URL.revokeObjectURL(url); }
    }
    async function dashi() {
      const l = await yomu(), t = $1('[data-k=sagasu]').value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      const e1 = $1('.kd-e');
      if (!e1) return;
      let h = l;
      if (t.length) { // ぴったり合う言葉を持つ物を先に、分けずに並べる
        const au = l.flatMap(x => x[1]).filter(x => t.every(y => x.toLowerCase().includes(y))), pi = x => +t.every(y => x.toLowerCase().split(/[| ]/).includes(y));
        h = au.length ? [['',au.sort((a,b) => pi(b)-pi(a))]] : [];
      }
      e1.innerHTML = h.map(([k,m]) => `${k && `<h3>${k}</h3>`}<div>${m.map(x => { const [a,b] = x.split('|'); return `<button type="button" data-e="${a}" tabindex="-1" title="${esc(b.split(' ')[0])}" aria-label="${esc(b.split(' ')[0])}">${a}</button>`; }).join('')}</div>`).join('') || '<p class="bz-cc">見つからない</p>';
      e1.scrollTop = 0;
      q('button',e1)?.setAttribute('tabindex',0);
    }
    const sagasu = () => dashi().catch(() => { const e1 = $1('.kd-e'); if (e1) e1.innerHTML = '<p class="bz-cc">一覧を読めなかった。上の欄に直接入れてほしい</p>'; });
    const machi = on1 => { // 保存している間は、閉じるのほかは押せない
      c.machi = on1;
      for (const x of all('button:not([data-a=kd-toji]),input',box)) x.disabled = on1;
      if (on1) box.setAttribute('aria-busy','true'); else box.removeAttribute('aria-busy');
      $1('[data-a=kd-kimeru]').textContent = on1 ? '保存している' : c.tab === 'p' ? '使う' : '決める';
      $1('[data-a=kd-toji]').textContent = on1 ? '閉じる' : 'キャンセル';
    };
    const riyuu = () => { const t = S.error; S.error = ''; machi(false); ng(t || '保存できなかった。もう一度押してほしい'); };
    /* 相手は、開いた時の bot。いま見えている画面からは決めない。保存できてから閉じる。 */
    async function ireru(k) {
      if (f) { f.d.kao = k; box.close(); BZ.paint(); return; }
      const ima = BZ.tokoro(aite.id);
      if (ima && k === (ima.kao || '')) return box.close();
      machi(true);
      const r = await post({k:'kaeru',b:aite.id,to:{kao:k}});
      if (!box.open) return;
      if (r) box.close(); else riyuu();
    }
    async function kimeru() {
      if (c.machi) return;
      if (c.tab === 'p') {
        const code = picker.key();
        return code ? ireru(code) : ng('絵を読み込めませんでした。別のペットを選んでください。');
      }
      if (c.tab === 'w') {
        if (jiL(c.w.trim()).length > 3) { ng('3 文字までにしてほしい'); $1('[data-k=w]').focus(); return; }
        return ireru(jika(c.w.trim()));
      }
      if (!c.img || !c.kaeta) return e && !c.kaeta ? box.close() : ng('画像を選んでほしい');
      let url;
      try { url = [cv.toDataURL('image/webp',.92),''].find(x => x.startsWith('data:image/webp')) || cv.toDataURL('image/jpeg',.92); }
      catch { return ng('この画像は使えない。別の画像を選んでほしい'); } // 中に HTML を持つ SVG は、ブラウザが書き出しを断る
      machi(true);
      const r = await post({k:'kaoire',e:url.split(',')[1]});
      if (!box.open) { S.error = ''; return; } // 待つ間に閉じたら、保存しない
      if (r?.kao) ireru(r.kao); else riyuu();
    }
    /* ダイアログの中の操作は、後ろの画面の処理に渡さない。 */
    for (const t of ['click','input','change','keydown','focusin','focusout','pointerdown','compositionstart','compositionend']) box.addEventListener(t,ev => ev.stopPropagation());
    let soto = false;
    box.addEventListener('pointerdown',ev => { soto = ev.target === box; });
    box.addEventListener('click',ev => {
      const t = ev.target.closest('button');
      if (ev.target === box && !soto) return; // 字をなぞって外ではなした
      if (ev.target === box) { const r = box.getBoundingClientRect(); if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) box.close(); return; }
      if (!t || c.machi && t.dataset.a !== 'kd-toji') return;
      const {a,t:tab,c:iro,e:em} = t.dataset;
      if (t.closest('.gd-pet-panel,.gd-pet-preview')) return;
      if (a === 'kd-toji') return box.close();
      if (a === 'kd-nashi') return ireru('');
      if (a === 'kd-kimeru') return kimeru();
      ng('');
      if (tab) { c.tab = tab; ++ban; }
      if (iro) { c.ao = iro; c.kaeta = !!c.img; }
      if (em) {
        if (!c.w.trim() && c.ao === '17324f') c.ao = 'eaf0f6';
        c.w = em; $1('[data-k=w]').value = em;
      }
      egaku();
    });
    box.addEventListener('input',ev => {
      if (ev.target.closest('.gd-pet-panel')) return;
      const {k} = ev.target.dataset, v = ev.target.value;
      if (k === 'sagasu') return sagasu();
      if (k === 'z') return zoom(+v);
      if (k === 'w') { c.w = v; ng(''); }
      if (k === 'ao') { c.ao = v.slice(1); c.kaeta = !!c.img; }
      if (k === 'ji') c.ji = v.slice(1);
      egaku();
    });
    box.addEventListener('change',ev => { if (ev.target.dataset.k === 'file' && ev.target.files[0]) { gazou(ev.target.files[0]); ev.target.value = ''; } });
    box.addEventListener('keydown',ev => {
      if (ev.target.matches('[role=tab]') && !c.machi && ['ArrowLeft','ArrowRight','Home','End'].includes(ev.key)) {
        const l = all('[role=tab]',box), i = l.indexOf(ev.target);
        const b = l[ev.key === 'Home' ? 0 : ev.key === 'End' ? l.length-1 : (i + (ev.key === 'ArrowLeft' ? -1 : 1) + l.length)%l.length];
        ev.preventDefault(); b.click(); b.focus(); return;
      }
      if (ev.key === 'Enter' && !ev.isComposing && ev.keyCode !== 229 && ev.target.dataset.k === 'w') { ev.preventDefault(); kimeru(); }
      const d = {ArrowLeft:[-4,0],ArrowRight:[4,0],ArrowUp:[0,-4],ArrowDown:[0,4]}[ev.key];
      if (d && ev.target.dataset.e) {
        const l = all('.kd-e button',box), retsu = getComputedStyle(ev.target.parentNode).gridTemplateColumns.split(' ').length;
        ev.preventDefault();
        l[Math.min(l.length-1,Math.max(0,l.indexOf(ev.target) + Math.sign(d[0]) + Math.sign(d[1])*retsu))].focus();
      }
      if (d && ev.target === cv) { ev.preventDefault(); c.x += d[0]; c.y += d[1]; c.kaeta = true; egaku(); }
    });
    const yubi = new Map(), tooi = () => { const [a,b] = [...yubi.values()]; return Math.hypot(a.x-b.x,a.y-b.y) || 1; };
    cv.addEventListener('pointerdown',ev => { cv.setPointerCapture(ev.pointerId); yubi.set(ev.pointerId,{x:ev.clientX,y:ev.clientY}); });
    cv.addEventListener('pointermove',ev => {
      const m = yubi.get(ev.pointerId);
      if (!m) return;
      const b = K/cv.clientWidth, mae = yubi.size === 2 && tooi();
      c.x += (ev.clientX-m.x)*b/yubi.size; c.y += (ev.clientY-m.y)*b/yubi.size; c.kaeta = true;
      yubi.set(ev.pointerId,{x:ev.clientX,y:ev.clientY});
      const {naturalWidth:W,naturalHeight:H} = c.img;
      if (mae) zoom(c.z + 100*Math.log(tooi()/mae)/Math.log(10*Math.max(W,H)/Math.min(W,H))); else egaku();
    });
    for (const t of ['pointerup','pointercancel']) cv.addEventListener(t,ev => yubi.delete(ev.pointerId));
    cv.addEventListener('wheel',ev => { ev.preventDefault(); const r = cv.getBoundingClientRect(); zoom(c.z - ev.deltaY/25,(ev.clientX-r.left)*K/r.width,(ev.clientY-r.top)*K/r.height); },{passive:false});
    /* 貼り付けと落とすのは、ダイアログのどこでも受ける。後ろの「書く」欄に入れない。 */
    const uke = (ev,l) => { const m = [...l || []], x = m.find(y => y.type.startsWith('image/')) || m[0]; if (x) { ev.preventDefault(); gazou(x); } ev.stopImmediatePropagation(); };
    window.addEventListener('paste',ev => uke(ev,ev.clipboardData?.files),{capture:true,...on});
    for (const t of ['dragenter','dragover']) window.addEventListener(t,ev => { ev.preventDefault(); ev.stopImmediatePropagation(); },{capture:true,...on});
    window.addEventListener('drop',ev => { ev.preventDefault(); uke(ev,ev.dataTransfer?.files); },{capture:true,...on});
    /* iPhone のキーボードは画面の高さを変えずに重なる。見えている高さに合わせる。 */
    const vv = window.visualViewport, takasa = () => {
      const n = innerHeight-vv.height > 100 && vv.scale < 1.05;
      box.classList.toggle('kd-kb',n); box.style.setProperty('--vv',vv.height + 'px'); box.style.marginBottom = n ? Math.max(0,innerHeight-vv.height-vv.offsetTop) + 'px' : '';
    };
    if (IP && vv) for (const t of ['resize','scroll']) vv.addEventListener(t,takasa,on);
    BZ.men.append(box);
    box.addEventListener('close',() => {
      kesu.abort(); box.remove();
      if (S.pending) BZ.paint();
      if (page !== location.hash || !S.live || q('dialog[open]')) return;
      const again = origin?.isConnected ? origin : all('button[data-gd-icon],button[data-a=nrMore],button[data-a=kao]').find(t =>
        origin?.hasAttribute('data-gd-icon') ? t.dataset.gdIcon === aite.id :
        origin?.dataset?.a === 'nrMore' ? t.dataset.a === 'nrMore' && t.dataset.p === aite.id : t.dataset.a === 'kao');
      again?.focus({preventScroll:true});
    });
    if (IP) { box.tabIndex = -1; box.autofocus = true; } // 最初のボタンに枠を付けない
    box.showModal();
    egaku();
    if (!IP) $1(`[role=tab][data-t=${c.tab}]`).focus();
    if (e) { // いまの画像も、大きさと位置を直せる
      const img = new Image();
      img.src = '/bot_kao/' + aite.kao.slice(2);
      img.decode().then(() => { if (box.open && !c.img) { c.img = img; const n = img.naturalWidth; c.z = 100*Math.log(1/.6)/Math.log(10); c.x = c.y = 0; $1('[data-k=z]').value = c.z; if (n) egaku(); } }).catch(() => {});
    }
  }
  Object.assign(BZ,{openKao});
})();
