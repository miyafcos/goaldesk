/* HTML の末尾に足す。見る間は中の操作をそのまま使い、裁定中だけ押した所・選んだ文を渡す。
   この枠は親から中身を読めないため、拡大と読んでいた位置の復元も中で行う */
(() => {
  const root = document.documentElement, s = document.createElement('style'), M = []; let on = false, ue = null, bai = 1;
  s.textContent = `
    .aka-on,.aka-on *{cursor:crosshair!important}
    .aka-ue,.aka-oshi{outline:2px solid #17324f!important;outline-offset:2px!important}
    .aka-oshi{background:rgba(220,233,248,.7)!important}
    .aka-ban,.aka-b{all:initial;position:fixed;left:0;top:0;z-index:2147483646;min-width:22px;height:22px;border-radius:11px;background:#17324f;box-shadow:0 0 0 2px #fff;color:#fff;font:700 13px/22px sans-serif;text-align:center;cursor:pointer!important;user-select:none}
    .aka-b{z-index:2147483647;display:none;padding:0 10px;height:30px;border-radius:15px;font:700 13px/30px "Noto Sans JP","Hiragino Sans",sans-serif;white-space:nowrap}
    @media (pointer:coarse){.aka-b{height:44px;line-height:44px;border-radius:22px}}
    .aka-ori body{width:auto!important}
    .aka-ori body,.aka-ori body :not(.aka-ban,.aka-b){min-width:0!important;max-width:100%!important;overflow-wrap:anywhere!important;box-sizing:border-box!important}
    .aka-ori :is(pre,code){white-space:pre-wrap!important}
    .aka-ori :is(th,td){white-space:normal!important}
    .aka-ori :is(img,video,canvas){height:auto!important}
  `; document.head.append(s);
  const bo = document.createElement('button'); bo.className = 'aka-b'; bo.type = 'button'; bo.textContent = '選んだ所に赤字'; document.body.append(bo);
  const uchi = e => !!e?.closest?.('.aka-b,.aka-ban'), zen = () => [...document.querySelectorAll('*')].filter(e => !uchi(e)), ji = e => (e.innerText || e.alt || '').trim();
  const kore = t => { let e = t; if (uchi(e)) return null; while (e && e !== document.body && !ji(e) && !/^(IMG|SVG|CANVAS|VIDEO)$/i.test(e.tagName)) e = e.parentElement; if (e?.closest) e = e.closest('svg') || e; while (e && e.parentElement && e.parentElement !== document.body && getComputedStyle(e).display === 'inline' && !/^(IMG|SVG)$/i.test(e.tagName)) e = e.parentElement; return e && e !== document.body && e !== document.documentElement ? e : null; };
  /* その所の、すぐ上の見出し。長い HTML で、どこの文かを伝えるため */
  const midashi = e => { let r = ''; for (const h of document.querySelectorAll('h1,h2,h3,h4')) { if (h === e || !(h.compareDocumentPosition(e) & 4)) break; r = ji(h) || r; } return r.replace(/\s+/g, ' ').slice(0, 60); };
  const okuru = (e, t, sel) => parent.postMessage({aka:1, i:zen().indexOf(e), t:(t || ji(e) || '図か画像').replace(/\s+/g, ' ').slice(0, 400), m:midashi(e), sel, y:e.getBoundingClientRect().top}, '*');
  const kesu = () => { ue?.classList.remove('aka-ue'); ue = null; };
  const oku = () => { const n = new Map(); M.forEach(([e, b]) => {
    const r = e.getBoundingClientRect(), k = n.get(e) || 0; n.set(e, k + 1);
    b.style.zoom = 1 / bai;
    b.style.transform = `translate(${Math.max(1, r.left - 11 + k * 22)}px,${r.top - 11}px)`;
  }); };
  /* 上端の文字を追う。段落が長いときは、その先頭と読んでいる行が離れるため */
  function yomi(){
    if (!scrollY) return null;
    for (const y of [3, 12, 24, 40]) for (const p of [.25, .5, .75]) {
      const x = innerWidth * p, r = document.caretRangeFromPoint?.(x, y);
      if (!r || r.startContainer.nodeType !== 3 || uchi(r.startContainer.parentElement)) continue;
      const b = r.getBoundingClientRect(); if (!b.height || b.bottom < 0 || b.top > 45) continue;
      return [r, b.top];
    }
    const e = document.elementFromPoint(innerWidth / 2, 4);
    return !e || uchi(e) || e === root ? null : [e, e.getBoundingClientRect().top];
  }
  const tsuzuki = a => { if (a) scrollBy({top:a[0].getBoundingClientRect().top - a[1], behavior:'instant'}); };
  let hon = null, yoyaku = 0, haba = innerWidth;
  const okuIchi = () => {
    if (yoyaku) return;
    yoyaku = requestAnimationFrame(() => { yoyaku = 0; hon = yomi(); parent.postMessage({aka:6, y:scrollY}, '*'); });
  };
  const moto = root.style.zoom, haide = () => root.scrollWidth > root.clientWidth + 1;
  let oru = false;
  function bairitsu(z, y){
    if (!Number.isFinite(z) || z < .5 || z > 3) return;
    const a = y === null ? yomi() : null;
    if (z !== bai) {
      if (bai === 1) oru = !haide();
      bai = z; root.classList.remove('aka-ori'); root.style.zoom = z === 1 ? moto : z;
      if (z > 1 && oru && haide()) root.classList.add('aka-ori');
      bo.style.zoom = 1 / bai; kakusu();
    }
    if (Number.isFinite(y) && y >= 0 && y <= 1e7) scrollTo({top:y, behavior:'instant'}); else tsuzuki(a);
    oku(); okuIchi();
  }
  addEventListener('scroll', ev => { oku(); kakusu(); if (ev.target === document) okuIchi(); }, {capture:true, passive:true});
  addEventListener('resize', () => { if (innerWidth !== haba) { haba = innerWidth; tsuzuki(hon); } oku(); okuIchi(); });
  addEventListener('wheel', ev => {
    if (!ev.ctrlKey || !Number.isFinite(ev.deltaY) || !ev.deltaY) return;
    ev.preventDefault(); ev.stopImmediatePropagation(); parent.postMessage({aka:7, d:ev.deltaY}, '*');
  }, {capture:true, passive:false});
  /* 元からあるボタンや入力欄の操作と読み上げは変えない */
  let dan = [];
  const kirikae = a => {
    if (a === on) return;
    on = a; root.classList.toggle('aka-on', on); kesu(); kakusu();
    if (!on) { dan.forEach(e => { e.removeAttribute('tabindex'); e.removeAttribute('role'); }); dan = []; return; }
    const q = 'a,button,input,textarea,select,summary,[contenteditable],[tabindex],[role]';
    dan = [...document.querySelectorAll('p,td,th,li,h1,h2,h3,h4,pre,img')].filter(e => !e.closest(q) && !e.querySelector(q) && !uchi(e));
    dan.forEach((e, i) => { e.tabIndex = i ? -1 : 0; e.setAttribute('role','button'); });
  };
  const key = new MessageChannel();
  document.addEventListener('keydown', ev => {
    if (ev.isComposing || ev.keyCode === 229) return;
    if (ev.key === 'Escape' && ev.isTrusted && !ev.repeat && !ev.defaultPrevented) { key.port1.postMessage('Escape'); return; }
    if (!on || !dan.includes(ev.target)) return;
    if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); if (!ev.repeat) okuru(ev.target); return; }
    if (ev.key !== 'ArrowDown' && ev.key !== 'ArrowUp') return;
    const l = dan.filter(e => e.getClientRects().length), n = l[l.indexOf(ev.target) + (ev.key === 'ArrowDown' ? 1 : -1)];
    if (n) { ev.preventDefault(); ev.target.tabIndex = -1; n.tabIndex = 0; n.focus(); }
  });
  addEventListener('pagehide', () => key.port1.close(), {once:true});
  addEventListener('message', ev => {
    const d = ev.data; if (ev.source !== parent || !d) return;
    if (d.fv === 'bai') { bairitsu(d.z, d.y); return; }
    if (!Array.isArray(d.ban) || typeof d.on !== 'boolean') return;
    kirikae(d.on);
    M.forEach(([e, b]) => { e.classList.remove('aka-oshi'); b.remove(); }); M.length = 0;
    if (!d.ban.length) return;
    const z = zen();
    d.ban.forEach(([i, n]) => { const e = z[i]; if (!e) return; e.classList.add('aka-oshi');
      const b = document.createElement('button'); b.type = 'button'; b.className = 'aka-ban'; b.textContent = n; b.title = '押すと、この赤字を消す';
      b.onclick = ev => { ev.stopPropagation(); ev.preventDefault(); parent.postMessage({aka:5, i, n}, '*'); };
      document.body.append(b); M.push([e, b]);
    }); oku();
  });
  let saki = null, erabu = '', tm = 0;
  const kakusu = () => { bo.style.display = 'none'; saki = null; erabu = ''; };
  function eranda(){
    const g = getSelection(), w = g && !g.isCollapsed ? String(g).trim() : '';
    if (!on || !w) { kakusu(); return; }
    const r = g.getRangeAt(0), a = r.startContainer.nodeType === 1 ? r.startContainer : r.startContainer.parentElement, e = kore(a), q = r.getClientRects()[0];
    if (!e || !q) { kakusu(); return; }
    saki = e; erabu = w.slice(0, 400); bo.style.display = 'block';
    const b = bo.getBoundingClientRect(), y = q.top > b.height + 8 ? q.top - b.height - 6 : r.getBoundingClientRect().bottom + 6;
    bo.style.left = Math.max(4, Math.min(innerWidth - b.width - 4, q.left)) + 'px'; bo.style.top = Math.max(4, Math.min(innerHeight - b.height - 4, y)) + 'px';
  }
  document.addEventListener('selectionchange', () => { clearTimeout(tm); if (on) tm = setTimeout(eranda, 160); });
  addEventListener('mousemove', ev => { if (!on || uchi(ev.target) || ev.buttons) return; const e = kore(ev.target); if (e === ue) return; kesu(); ue = e; ue?.classList.add('aka-ue'); }, true);
  root.addEventListener('mouseleave', kesu);
  bo.addEventListener('mousedown', ev => ev.preventDefault());
  document.addEventListener('click', ev => {
    if (!on) return;
    if (ev.target === bo) { ev.preventDefault(); ev.stopPropagation(); if (saki) okuru(saki, erabu, 1); getSelection().removeAllRanges(); kakusu(); return; }
    if (uchi(ev.target)) return;
    ev.preventDefault(); ev.stopPropagation(); if (!getSelection()?.isCollapsed) return;
    const e = kore(ev.target); if (e) okuru(e);
  }, true);
  addEventListener('submit', ev => ev.preventDefault(), true);
  /* 裁定シートなどの「保存」で作ったファイルは、外側の画面に渡す (外側が「ダウンロード」に置き、書く欄に場所を入れる) */
  const B = new Map(), tsukuru = URL.createObjectURL.bind(URL), osu = HTMLAnchorElement.prototype.click; URL.createObjectURL = b => { const u = tsukuru(b); if (b instanceof Blob) B.set(u, b); return u; };
  const modosu = URL.revokeObjectURL.bind(URL); URL.revokeObjectURL = u => { B.delete(u); modosu(u); };
  const watasu = a => { const b = B.get(a.href); if (!b || b.size > 2e6 || !/\.(json|txt|csv|tsv|md)$/i.test(a.download)) return false; b.text().then(w => parent.postMessage({aka:3, n:a.download, w}, '*')); return true; };
  HTMLAnchorElement.prototype.click = function(){ if (!watasu(this)) osu.call(this); }; document.addEventListener('click', ev => { const a = !on && ev.target.closest?.('a[download]'); if (a && watasu(a)) ev.preventDefault(); }, true);
  /* 中を触っている間は、外側に知らせる (読んでいる途中で、ほかの件へ進めないため) */
  let mae = 0; ['pointermove', 'pointerdown', 'wheel', 'touchmove', 'keydown'].forEach(n => addEventListener(n, () => { if (Date.now() - mae < 20000) return; mae = Date.now(); parent.postMessage({aka:2}, '*'); }, {passive:true, capture:true}));
  parent.postMessage({aka:0}, '*', [key.port2]);
})();
