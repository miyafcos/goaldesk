/* HTML の成果物の末尾に足す。指した所に小さな「赤字」が出て、押すと、その所の文を外側の画面へ渡す (iPhone は、押した所に出る)。
   文を選んだときは「選んだ所に赤字」になる。「押した所に続けて赤字を入れる」にしている間は、押すだけで付く。
   開き直さずに切り替えるので、読んでいた所は変わらない。番号は外側から受け取って、押した所の左上に出す */
(() => {
  const s = document.createElement('style'), M = []; let on = false, ue = null;
  /* iPhone の Safari は、押した字に cursor:pointer があり、document に click の処理が付いているときだけ click を出す (window に付けると出ない) */
  s.textContent = '.aka-on,.aka-on *{cursor:pointer!important}.aka-ue{outline:2px solid #1f6fd1!important;outline-offset:2px!important}.aka-oshi{outline:2px solid #1f6fd1!important;outline-offset:2px!important;background:rgba(31,111,209,.12)!important}.aka-ban{all:initial;position:fixed;left:0;top:0;z-index:2147483646;min-width:22px;height:22px;border-radius:11px;background:#17324f;box-shadow:0 0 0 2px #fff;color:#fff;font:700 13px/22px sans-serif;text-align:center;cursor:pointer}.aka-b{all:initial;position:fixed;z-index:2147483647;display:none;padding:0 10px;height:28px;border-radius:14px;background:#17324f;color:#fff;font:700 12.5px/28px "Noto Sans JP","Hiragino Sans",sans-serif;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.28);white-space:nowrap;user-select:none}'; document.head.append(s);
  const bo = document.createElement('b'); bo.className = 'aka-b'; bo.textContent = '赤字'; document.body.append(bo);
  const uchi = e => !!e?.closest?.('.aka-b,.aka-ban'), zen = () => [...document.querySelectorAll('*')].filter(e => !uchi(e)), ji = e => (e.innerText || e.alt || '').trim();
  const kore = t => { let e = t; if (uchi(e)) return null; while (e && e !== document.body && !ji(e) && !/^(IMG|SVG|CANVAS|VIDEO)$/i.test(e.tagName)) e = e.parentElement; if (e?.closest) e = e.closest('svg') || e; while (e && e.parentElement && e.parentElement !== document.body && getComputedStyle(e).display === 'inline' && !/^(IMG|SVG)$/i.test(e.tagName)) e = e.parentElement; return e && e !== document.body && e !== document.documentElement ? e : null; };
  /* その所の、すぐ上の見出し。長い HTML で、どこの文かを伝えるため */
  const midashi = e => { let r = ''; for (const h of document.querySelectorAll('h1,h2,h3,h4')) { if (h === e || !(h.compareDocumentPosition(e) & 4)) break; r = ji(h) || r; } return r.replace(/\s+/g, ' ').slice(0, 60); };
  const okuru = (e, t, sel) => parent.postMessage({aka:1, i:zen().indexOf(e), t:(t || ji(e) || '図か画像').replace(/\s+/g, ' ').slice(0, 400), m:midashi(e), sel, y:e.getBoundingClientRect().top}, '*');
  const kesu = () => { ue?.classList.remove('aka-ue'); ue = null; };
  const oku = () => { const n = new Map(); M.forEach(([e, b]) => { const r = e.getBoundingClientRect(), k = n.get(e) || 0; n.set(e, k + 1); b.style.transform = `translate(${Math.max(1, r.left - 12 + k * 20)}px,${r.top - 12}px)`; }); };
  addEventListener('message', ev => { const d = ev.data; if (ev.source !== parent || !d || !Array.isArray(d.ban)) return;
    on = !!d.on; document.documentElement.classList.toggle('aka-on', on); if (!on) kesu(); kakusu();
    M.forEach(([e, b]) => { e.classList.remove('aka-oshi'); b.remove(); }); M.length = 0; const z = zen();
    d.ban.forEach(([i, n]) => { const e = z[i]; if (!e) return; e.classList.add('aka-oshi'); const b = document.createElement('b'); b.className = 'aka-ban'; b.textContent = n; b.title = '押すと、この赤字を消す'; b.onclick = ev => { ev.stopPropagation(); ev.preventDefault(); parent.postMessage({aka:5, n}, '*'); }; document.body.append(b); M.push([e, b]); }); oku(); });
  addEventListener('scroll', () => { oku(); kakusu(); }, {capture:true, passive:true}); addEventListener('resize', oku);
  /* 指した所に出る小さなボタン。文を選んでいる間は、選んだ文のそばに出す */
  let saki = null, erabu = '', tm = 0; const kakusu = () => { bo.style.display = 'none'; saki = null; erabu = ''; };
  const dasu = (e, x, y, w) => { saki = e; erabu = w || ''; bo.textContent = w ? '選んだ所に赤字' : '赤字'; bo.style.display = 'block'; const b = bo.offsetWidth; bo.style.left = Math.max(4, Math.min(innerWidth - b - 4, x)) + 'px'; bo.style.top = Math.max(4, Math.min(innerHeight - 32, y)) + 'px'; };
  const eranda = () => { const g = getSelection(), w = g && !g.isCollapsed ? String(g).trim() : ''; if (!w) return false; const r = g.getRangeAt(0), a = r.startContainer.nodeType === 1 ? r.startContainer : r.startContainer.parentElement, e = kore(a), q = r.getClientRects()[0]; if (!e || !q) return false; dasu(e, q.left, q.top > 40 ? q.top - 34 : r.getBoundingClientRect().bottom + 6, w.slice(0, 400)); return true; };
  document.addEventListener('selectionchange', () => { clearTimeout(tm); tm = setTimeout(() => { if (!eranda() && erabu) kakusu(); }, 160); });
  const yubi = matchMedia('(hover:none)').matches;
  addEventListener('mousemove', ev => { if (uchi(ev.target) || ev.buttons) return; const e = kore(ev.target); if (on) { if (e === ue) return; kesu(); ue = e; ue?.classList.add('aka-ue'); return; } if (yubi || erabu || e === saki) return; if (!e) return; const r = e.getBoundingClientRect(); if (r.width * r.height > innerWidth * innerHeight * .7 && !/^(IMG|SVG|CANVAS|VIDEO)$/i.test(e.tagName)) { kakusu(); return; } dasu(e, r.right - 52, r.top - 14); }, true);
  document.documentElement.addEventListener('mouseleave', () => { if (!erabu) kakusu(); });
  bo.addEventListener('mousedown', ev => ev.preventDefault());
  document.addEventListener('click', ev => {
    if (ev.target === bo) { ev.preventDefault(); ev.stopPropagation(); if (saki) okuru(saki, erabu, erabu ? 1 : 0); getSelection().removeAllRanges(); kakusu(); return; } if (uchi(ev.target)) return;
    if (!on) { if (yubi && !ev.target.closest('a,button,input,select,textarea,label,summary')) { const e = kore(ev.target); if (e) dasu(e, ev.clientX - 20, ev.clientY - 44); } return; }
    ev.preventDefault(); ev.stopPropagation(); const e = kore(ev.target); if (e) okuru(e); }, true);
  addEventListener('submit', ev => ev.preventDefault(), true);
  /* 裁定シートなどの「保存」で作ったファイルは、外側の画面に渡す (外側が「ダウンロード」に置き、書く欄に場所を入れる) */
  const B = new Map(), tsukuru = URL.createObjectURL.bind(URL), osu = HTMLAnchorElement.prototype.click; URL.createObjectURL = b => { const u = tsukuru(b); if (b instanceof Blob) B.set(u, b); return u; };
  const watasu = a => { const b = B.get(a.href); if (!b || b.size > 2e6 || !/\.(json|txt|csv|tsv|md)$/i.test(a.download)) return false; b.text().then(w => parent.postMessage({aka:3, n:a.download, w}, '*')); return true; };
  HTMLAnchorElement.prototype.click = function(){ if (!watasu(this)) osu.call(this); }; document.addEventListener('click', ev => { const a = !on && ev.target.closest?.('a[download]'); if (a && watasu(a)) ev.preventDefault(); }, true);
  /* 中を触っている間は、外側に知らせる (読んでいる途中で、ほかの件へ進めないため) */
  let mae = 0; ['pointermove', 'pointerdown', 'wheel', 'touchmove', 'keydown'].forEach(n => addEventListener(n, () => { if (Date.now() - mae < 20000) return; mae = Date.now(); parent.postMessage({aka:2}, '*'); }, {passive:true, capture:true}));
  parent.postMessage({aka:0}, '*');
})();
