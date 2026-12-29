/* 実物を見せる。画像・PDF・HTML・Excel・Word・文・動画・音声。裁定中だけ、押した所に番号を付ける */
const FM = {}, FVV = {};                                               // 番号 → 中身の情報 / 番号 → 読み直した回数
const furl = (k, n) => `f/${k}/${encodeURIComponent(n)}`;
const fvWaku = (k0, n) => { const k = ofK(k0); return `<div class="fv" data-fv="${k}" data-v="${FVV[k] || 0}"><div class="fv0">${chibi(['f', k, n])}<p class="nai">開いている</p></div></div>`; };
/* 席が書き直したファイルは、次に開くときに読み直す。いま出ている Word などは、時刻を見て読み直す (ofKawatta) ので、ここでは消さない。C: と D: のほかは、時刻が届かないので、ここで読み直す */
const fvKawatta = (k, t) => { const u = ofK(k), m = FM[u]; if (!m || m.at0 === t || ofChuu(u)) return; m.at0 = t; if (u !== k && m.nao?.length) { motoMiru(u); return; } if (u === k && OFK.has(m.s) && ofE(k).length) { if (!/^[CD]:/i.test(m.p)) ofYomu(k); return; } delete FM[k]; delete OFU[k]; FVV[k] = (FVV[k] || 0) + 1; };
const ookisa = b => b < 1e6 ? `${Math.max(1, Math.round(b / 1000))} KB` : `${(b / 1e6).toFixed(1)} MB`;
const pgTasu = b => { const m = FM[ofK(b.dataset.pgm)]; m.zen = 1; b.previousElementSibling.insertAdjacentHTML('beforeend', m.pg.slice(NJ).map((_, n) => pageHtml(m, n + NJ)).join('')); const q = b.closest('.fvmen'); b.remove(); if (!q._fv.ip) fvAwase(q); setPins(); };      // 続きのページ。下の端が近づいたら、ひとりでに足す
const NJ = 24;                                                         // PDF を初めに出すページ数
const pgSrc = (m, n, sei = false) => `p/${m.k}/${n}.jpg?${sei ? 'w=2800&' : ''}${Math.round(m.t * 1000)}`;
const pageHtml = (m, n) => { const u = m.s === 'pptx' ? '枚目' : 'ページ'; return `<figure class="pg" data-pin data-img="${m.k}p${n}" data-t="${n + 1} ${u}"><span class="pgi"><img src="${pgSrc(m, n)}" data-n="${n}" alt="${n + 1} ${u}" loading="lazy" style="aspect-ratio:${m.pg[n][0]}/${m.pg[n][1]}">${m.dan ? ofDan(m, n) : ''}</span><figcaption>${n + 1} / ${m.pg.length} ${m.s === 'pptx' ? '枚' : 'ページ'}</figcaption></figure>`; };
/* 表と文の、押せる単位に印を付ける。サーバーの中で字だけにしてある (HTML は表の部品だけ) */
const osHtml = h => h.replace(/<(td|p|h[1-3])(?=[ >])/g, '<$1 data-pin');
const osMd = h => h.replace(/<(td|li|p|div(?= class="waku"))(?=[ >])/g, '<$1 data-pin');
/* HTML の中で選んだ答えやメモ。ファイルごとに、このブラウザが預かる (tana.js) */
const tanaYomu = k => { try { return localStorage.getItem('tana:' + k) || '{}'; } catch { return '{}'; } };
function fvNaka(m){
  const u = furl(m.k, m.n);
  if (m.nai) return `<p class="nai">この場所に、もう無い。名前か置き場所が変わっている。</p>`;
  if (m.aya || m.omoi) return `<p class="nai">${m.omoi ? `大きいので、画面には出さない (${ookisa(m.z)})` : 'この種類のファイルは、画面では開けなかった'}</p>`;
  switch (m.s) {
    /* 同じ名前の画像を更新したら、前の画像がブラウザに残っていても取り直す */
    case 'e': case 'svg': return `<div class="pg" data-pin data-img="${m.k}"><img src="${esc(u)}${FVV[m.k] ? '?v=' + FVV[m.k] : ''}" alt="${esc(m.n)}"></div>`;
    case 'pdf': return `<div class="pgr">${m.pg.slice(0, m.zen ? 1e9 : NJ).map((_, n) => pageHtml(m, n)).join('')}</div>${!m.zen && m.pg.length > NJ ? `<i class="tsugi" data-pgm="${m.k}" aria-hidden="true"></i>` : ''}`;
    case 'html': return `<div class="wh"><iframe src="${esc(u)}?aka=1" name="${esc(tanaYomu(m.k))}" sandbox="allow-scripts allow-popups allow-forms allow-modals allow-downloads" allow="clipboard-write *" referrerpolicy="no-referrer" title="${esc(m.n)}"></iframe><p>開いている</p></div>`;
    case 'v': case 'a': return dougaHtml(m, u);
    case 'hyou': case 'docx': case 'pptx': case 'kami': return ofHtml(m);
    case 'ji': return /\.md$/i.test(m.n) ? `<div class="an yomu kami">${osMd(kumu(m.b.replace(/^\uFEFF?---\r?\n[\s\S]*?\r?\n---\r?\n/, ''), 1))}</div>` : `<div class="kami moji${/\.(txt)$/i.test(m.n) ? '' : ' kodo'}">${m.b.slice(0, 120000).split('\n').map(x => x.trim() ? `<p data-pin>${esc(x)}</p>` : '<p></p>').join('')}</div>`;
    default: return `<p class="nai">画面には出せない種類 (${esc(shu(m.n))}・${ookisa(m.z)})</p>`;
  }
}
/* 「大きく見る」。iPhone の HTML だけは、枠の下まで送らずに押せるように、枠の上に置く */
const ookiB = m => `<button class="bt" data-ookii="${m.k}" data-na="${esc(m.n)}">${IC.big}${IP && !GD_LAYOUT.tablet && m.s === 'html' ? '<span>大きく見る</span>' : '大きく見る'}</button>`;
/* 操作の段。PC は実物の上、iPhone は全画面の中だけに置く */
const fvBotan = (a, icon, w) => `<button type="button" class="bt" ${a} title="${w}" aria-label="${w}">${icon}<span>${w}</span></button>`;
const fvHiro = () => document.body.classList.contains('hiroi');
const fvHiroNa = () => $$('.fvbar [data-act=hirogeru]').forEach(b => {
  const h = fvHiro(), w = h ? '元の幅に戻す' : '広げる';
  if (b.title === w) return;
  b.title = w; b.setAttribute('aria-label', w); b.innerHTML = (h ? IC.small : IC.big) + `<span>${w}</span>`;
});
const fvHabaE = sv('<path d="M1.5 3v10M14.5 3v10M4 8h8M6 6L4 8l2 2M10 6l2 2-2 2"/>'), fvZenE = sv('<rect x="2" y="3" width="12" height="10" rx="1"/><path d="M5 6h6v4H5z"/>');
const fvE = m => ['e','svg'].includes(m.s), fvKami = m => !!m.pg && (m.s === 'pdf' || ofMise(m) === 'kami');
const fvKano = m => !m.nai && !m.aya && !m.omoi && (fvE(m) || fvKami(m) || ['html','ji'].includes(m.s) || !!m.h);
/* 赤いペン。書く欄の「裁定」と同じ操作。成果物の行の右端に置く (12/29 4:28「ペンマークで赤色にして、右ぞろいにして」)。押せるかと、押した状態は saiteiKaku が合わせる */
const penHtml = () => IP ? '' : `<button type="button" class="bt penb" data-act="saitei" title="裁定 (押した所に赤字を入れる)" aria-label="裁定" aria-pressed="false">${IC.akaji}</button>`;
/* 「開く」で、この PC のいつものソフトに渡せる種類。動くファイル (.py・.js・.bat など) は入れない。haishin.py の HIRAKU と同じ物にする。CSV は Excel で開くと文字が化けるので入れない */
const HIRAKU = /\.(html?|pdf|png|jpe?g|gif|webp|bmp|svg|md|txt|log|json|mp4|mov|m4v|webm|mp3|wav|m4a)$/i, hirakuE = sv('<path d="M7 3.250H4.250a1.500 1.500 0 0 0-1.500 1.500v7a1.500 1.500 0 0 0 1.500 1.500h7a1.500 1.500 0 0 0 1.500-1.500V9M9.750 2.250h4v4M13.500 2.500L7.750 8.250"/>');
const hirakuB = m => {
  if (m.nai || !m.p || document.body.dataset.hoka) return '';
  const of = OFK.has(m.s) && !/\.(csv|tsv)$/i.test(m.n), w = of ? `${ofNa(m)} で開く` : 'いつものソフトで開く';
  return of || HIRAKU.test(m.n) ? `<button type="button" class="bt" data-${of ? 'sofuto' : 'fhiraku'}="${esc(m.k)}" title="${w}" aria-label="${w}">${hirakuE}<span>開く</span></button>` : '';
};
async function fairuHiraku(k){
  let r; try { r = await okuruS('api/hiraku', {k}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; }
  if (!r.ok) { S.note = {w:esc(r.w || '開けなかった'), dame:1}; drawNote(); }
}
/* ファイルのコピーと取り違えないように、写しの紙にパスの区切りの斜線を入れる (12/29 5:09「コピーは、fileコピーみたいだから、パスコピーにしよう」) */
const pasuE = sv('<rect x="5.500" y="5.500" width="8" height="8" rx="1.500"/><path d="M3.500 10.500h-1v-8h8v1M8.250 7.750l2.500 3.500"/>');
/* 押した印は、アイコンを 2 秒だけ「済み」に替えて見せる。字を替えないので、並びは動かない */
async function bashoUtsusu(b){
  const ok = await utsusu(FM[ofK(b.dataset.basho)].p.replace(/\//g, '\\')), e = b.querySelector('svg');
  if (!ok) { S.note = {w:'パスをコピーできなかった', dame:1}; drawNote(); return; }
  e.outerHTML = IC.ok; b.setAttribute('aria-label', 'パスをコピーした');
  setTimeout(() => { b.querySelector('svg').outerHTML = pasuE; b.setAttribute('aria-label', b.title); }, 2000);
}
function fvBar(m, of){
  const bai = fvKano(m), h = fvHiro();
  const ookisa = bai ? `<div class="fvbai"><button type="button" class="bt" data-bai="minus" title="縮小" aria-label="縮小">−</button><button type="button" class="bt" data-bai="reset" title="はじめの大きさ" aria-label="はじめの大きさ">100%</button><button type="button" class="bt" data-bai="plus" title="拡大" aria-label="拡大">＋</button></div>${fvE(m) || fvKami(m) ? fvBotan('data-bai="haba"', fvHabaE, '幅に合わせる') : ''}` : '';
  if (IP) { const y = fvE(m) || fvKami(m) ? '' : ookisa; return y || of ? `<div class="fvbar">${y}${of}</div>` : ''; }
  const basho = m.p ? `<button type="button" class="bt" data-basho="${esc(m.k)}" title="パスをコピー" aria-label="パスをコピー">${pasuE}<span>パスコピー</span></button>` : '';
  return `<div class="fvbar">${ookisa}${basho}${hirakuB(m)}${fvBotan('data-act="hirogeru"', h ? IC.small : IC.big, h ? '元の幅に戻す' : '広げる')}${penHtml()}</div>${of}`;
}
function fvHtml(m, zen){
  const of = OFK.has(m.s) && fvKano(m) ? ofUe(m) : '', ip = IP && !zen, o = ip && fvKano(m) ? ookiB(m) : '';
  const above = ip && o && (m.s === 'html' || GD_LAYOUT.split());
  const ue = ip ? (above ? of + `<div class="fvt">${o}</div>` : of) : fvBar(m, of);
  return `${ue}<div class="fvmen">${fvNaka(m)}</div>${o && !above ? `<p class="bashoy">${o}</p>` : ''}`;
}
/* 版の絵と添付画像。ファイルの番号や保存場所の無い絵にも同じ操作を付ける */
const fvTane = (id, html, name = '') => `<div class="fv" data-tane="${esc(id)}" data-na="${esc(name)}">${IP ? '' : fvBar({s:'e'}, '')}<div class="fvmen">${html}</div></div>`;
/* 枠だけ置いた所に、中身を読んで入れる */
async function fvYomu(e){
  let k = e.dataset.fv; if (e.dataset.yomi) return; e.dataset.yomi = 1; const k0 = k;
  let m = FM[k]; if (!m) { try { m = await totte('api/mono/' + k); if (m.u) { OFU[k0] = k = e.dataset.fv = m.u; m = FM[k] || await totte('api/mono/' + k); } if (m.ts && m.s !== 'hyou') { const p = e.querySelector('.nai'); if (p) p.textContent = `${ofNa(m)} で紙面を作っている`; m = await totte(`api/mono/${k}?matsu=1`); } m = FM[k] ??= m; m.at0 = [...SK_.values()].find(z => z.fs?.some(f => f[0] === k0))?.at; } catch { e.innerHTML = '<p class="nai">開けなかった。もう一度押すと、読み直す。</p>'; return; } }
  if (!e.isConnected) return; fvIreru(e, m); ofMatsu(m); if (e.closest(AKABA)) setPins();
}
/* ファイル別の倍率と位置。記録に DOM 要素を残さない。画面が変わったときは、手で変えた倍率だけを引き継ぐ */
const FVBASHO = new Map();
const fvKioku = b => {
  const a = b?._fv;
  if (!a || !a.deki || !b.clientWidth) return;
  FVBASHO.set(a.id, {z:a.jibun ? a.z : 0, x:b.scrollLeft, y:a.f ? a.sy : a.ip ? $('#men').scrollTop : b.scrollTop, w:a.w, h:a.h});
};
const fvNokosu = () => $$('.fvmen').forEach(fvKioku);
const fvWakuBai = (a, y = null) => a.f?.contentWindow?.postMessage({fv:'bai', z:a.z, y}, '*');
const fvMaru = z => Math.round(z * 10000) / 10000;
function fvHajime(b, m){
  const a = b._fv = {m, ip:IP && !b.closest('#zoom'), f:b.querySelector('iframe'), g:b.querySelector(':scope>.pg img'), t:b.querySelector('.kami.hyou>table'), p:b.querySelector('.pgr'), ji:b.querySelector('.kami'), bar:b.parentElement.querySelector('.fvbar')};
  a.id = (a.ip ? 'ip:' : '') + (b.parentElement.dataset.tane ? 'g:' + b.parentElement.dataset.tane : m.k) + (a.p ? ':p' : a.t ? ':t' : '');
  const o = FVBASHO.get(a.id);
  a.sy = o?.y || 0; a.jibun = !!o?.z; a.z = o?.z || 1;
  if (a.p && a.jibun) { a.w = o.w; a.h = o.h; }
  if (a.g) { a.g.draggable = false; if (!a.g.complete) a.g.addEventListener('load', () => fvAwase(b), {once:true}); }
  if (a.p || a.g) b.classList.add('fve');
  if (a.f) b.classList.add('fvweb');
  if (a.ip) {
    if (a.g || a.p) b.addEventListener('touchstart', e => { const pg = e.touches.length === 2 && !S.shusei && e.target.closest('.pg'); if (pg && e.cancelable) { e.preventDefault(); fvZenkai(b, pg); } }, {passive:false});
    const modo = () => { if (b.isConnected && !a.f && o) $('#men').scrollTop = o.y; };
    requestAnimationFrame(modo);
    if (a.g && !a.g.complete) a.g.addEventListener('load', modo, {once:true});
    if (!a.t) { a.deki = true; return; }
  }
  fvAwase(b);
  if (IP && !a.ip && (a.g || a.p || a.t)) fvSawaru(b);
  new ResizeObserver(() => { if (b.isConnected) fvAwase(b); }).observe(b);
}
/* 縦長の画像は上から、横長の紙面はキャプションまで見せる。スクロールバーが出たらその幅を引いて合わせ直す */
function fvAwase(b){
  const a = b._fv;
  if (!a || a.ip && !a.t || !b.clientWidth || !b.clientHeight || a.g && !a.g.naturalWidth) return;
  const o = !a.deki && FVBASHO.get(a.id);
  for (let i = 0; i < 3; i++) {
    const w = b.clientWidth, h = b.clientHeight;
    a.haji = 1; a.min = .5; a.max = 3;
    if (a.g) {
      const x = w / a.g.naturalWidth, y = h / a.g.naturalHeight;
      a.haji = Math.min(1, a.g.naturalHeight > a.g.naturalWidth && y < x / 2 ? x : Math.min(x, y)); a.haba = x; a.zen = Math.min(x, y);
      a.min = Math.min(.1, a.haji / 2, a.zen); a.max = Math.max(4, x);
    } else if (a.p) {
      if (!a.jibun || !a.w) { a.w = w; a.h = h; }
      a.min = .25; a.max = 4;
    } else if (a.t) {
      if (!a.jibun || !a.tw) { a.t.style.zoom = ''; a.tw = Math.max(1, a.t.offsetWidth); }
      a.haji = Math.min(1, w / a.tw); a.min = Math.min(.1, a.haji / 2);
    }
    /* iPhone は、面に収まる大きさより小さくしない */
    if (IP && (a.g || a.p || a.t)) { a.min = a.haji; a.max = Math.max(a.haji * 5, a.g ? 1 : 3); if (a.jibun) a.z = fvHasami(a, a.z); }
    if (!a.jibun) a.z = a.haji;
    fvKaku(b);
    if (w === b.clientWidth && h === b.clientHeight) break;
  }
  a.deki = true;
  if (o && !a.f && !a.ip) { b.scrollLeft = o.x; b.scrollTop = o.y; }
  if (a.p) fvKossai(b);
}
const chijimeru = (r = document) => r.querySelectorAll('.fvmen').forEach(fvAwase);
const fvPgHaba = (a, n) => {
  const [w, h] = a.m.pg[n];
  return w > h || a.m.s === 'pptx' ? Math.min(a.w, Math.max(1, a.h - 26) * w / h) : Math.min(a.w, 1000);
};
/* 幅と全体の切り替えは、いま見ているページの縦横比で決める */
function fvHaba(b, n){
  const a = b._fv;
  if (IP || !a?.bar || !a.p && !a.g) return;
  if (a.p) {
    if (n == null) {
      const top = b.getBoundingClientRect().top;
      n = Math.max(0, [...a.p.children].findIndex(e => e.getBoundingClientRect().bottom > top + 1));
    }
    a.n = n;
    const [w, h] = a.m.pg[n], k = fvPgHaba(a, n);
    a.haba = b.clientWidth / k; a.zen = Math.min(a.haba, Math.max(1, b.clientHeight - 26) * w / (h * k));
    a.max = Math.max(4, a.haba); a.min = Math.min(.25, a.zen);
  }
  const x = a.bar.querySelector('[data-bai=haba],[data-bai=zentai]'), zen = a.z >= a.haba - .001 && (a.haba > a.zen + .001 || a.fit === 'haba'), k = zen ? 'zentai' : 'haba';
  if (!x || x.dataset.bai === k) return;
  x.dataset.bai = k; x.title = zen ? '全体を見る' : '幅に合わせる'; x.setAttribute('aria-label', x.title);
  x.innerHTML = (zen ? fvZenE : fvHabaE) + `<span>${x.title}</span>`;
}
function fvKaku(b){
  const a = b._fv, z = a.z;
  if (a.g) a.g.parentElement.style.width = a.g.naturalWidth * z + 'px';
  else if (a.p) {
    a.p.classList.toggle('fvret', z < 1);
    [...a.p.children].forEach((e, n) => { e.style.width = fvPgHaba(a, n) * z + 'px'; });
  } else if (a.ji) {
    const e = a.t || a.ji;
    e.style.zoom = z; e.style.setProperty('--fvsuu', z);
  }
  b.classList.toggle('fvooki', z > a.haji + .001);
  if (!a.bar) return;
  const x = a.bar.querySelector('[data-bai=reset]');
  if (!x) return;
  fvHaba(b);
  const w = Math.round(z * 100) + '%';
  if (x.textContent !== w) x.textContent = w;
  a.bar.querySelector('[data-bai=minus]').disabled = z <= a.min + .00001;
  a.bar.querySelector('[data-bai=plus]').disabled = z >= a.max - .00001;
}
/* 拡大後に足りない絵だけを先に復号し、表示中の絵と取り替える */
function fvKossai(b){
  if (b._fv.yotei) return;
  b._fv.yotei = requestAnimationFrame(() => {
    const a = b._fv, r = b.getBoundingClientRect(); a.yotei = 0;
    if (!r.width || !b.isConnected) return;
    fvHaba(b);
    for (const g of a.p.querySelectorAll('img[data-n]:not([data-kossai])')) {
      const u = g.getBoundingClientRect();
      if (u.width * devicePixelRatio <= 1400 || u.bottom <= r.top || u.top >= r.bottom || u.right <= r.left || u.left >= r.right) continue;
      const x = new Image(); g.dataset.kossai = '1';
      x.src = pgSrc(a.m, +g.dataset.n, true);
      x.decode().then(() => { if (g.isConnected && x.naturalWidth > 1400) g.src = x.src; }).catch(() => { delete g.dataset.kossai; });
    }
  });
}
document.addEventListener('scroll', e => {
  const b = e.target, a = b._fv;
  if (!a) return;
  fvKioku(b); if (a.p && !a.ip) fvKossai(b);
}, {capture:true, passive:true});

/* ポインタの位置を、絵・ページ内の割合で覚え、倍率を変えてから同じ位置へ戻す */
function fvBai(b, z, x, y, x2 = x, y2 = y, fit = ''){
  const a = b._fv;
  if (!a?.deki || !fvKano(a.m) || a.ip) return;
  const r = b.getBoundingClientRect(), cx = x ?? r.left + b.clientWidth / 2, cy = y ?? r.top + b.clientHeight / 2;
  const at = document.elementFromPoint(cx, cy);
  const pg = a.p && (fit ? a.p.children[a.n] : at?.closest('.pg') || a.p.children[a.n]);
  const t = a.g || pg?.querySelector('img') || a.t || a.ji;
  const u = t?.getBoundingClientRect(), i = u && (cx - u.left) / u.width, j = u && (cy - u.top) / u.height;
  a.jibun = z !== null; a.fit = fit;
  if (a.jibun) { a.z = Math.max(a.min, Math.min(z, a.max)); fvKaku(b); }
  else fvAwase(b);
  if (fit) {
    /* 幅に合わせると縦のスクロールバーの有無が変わることがある */
    fvAwase(b); if (pg) fvHaba(b, +pg.querySelector('img').dataset.n);
    a.z = fit === 'haba' ? a.haba : a.zen; fvKaku(b);
  }
  if (a.f) fvWakuBai(a);
  if (t) {
    const w = t.getBoundingClientRect();
    b.scrollLeft += w.left + w.width * i - (x2 ?? cx); b.scrollTop += w.top + w.height * j - (y2 ?? cy);
    if (fit && pg) b.scrollTop += pg.getBoundingClientRect().top - r.top;
    if (fit === 'zentai' && a.g) b.scrollTop = 0;
  }
  if (a.p) fvKossai(b);
  fvKioku(b);
}
const fvKizami = (b, d, x, y) => fvBai(b, fvMaru(b._fv.z * (d > 0 ? 1 / 1.2 : 1.2)), x, y);
function fvTen(b, x, y){
  const a = b._fv;
  fvBai(b, a.jibun && a.z > a.haji + .001 ? null : a.g ? (1 / a.haji < 1.5 ? 2 * a.haji : 1) : 2, x, y);
}
document.addEventListener('wheel', e => {
  const b = e.target.closest?.('.fvmen');
  if (!e.ctrlKey || !e.deltaY || !b?._fv || b._fv.ip || !fvKano(b._fv.m)) return;
  e.preventDefault(); fvKizami(b, e.deltaY, e.clientX, e.clientY);
}, {passive:false});
/* iPhone の中央で押したページから全画面を開く */
function fvZenkai(b, pg){
  const e = b.parentElement, m = b._fv.m, n = pg.querySelector('img')?.dataset.n;
  if (e.dataset.tane) {
    zoomIre(`<header><b>${esc(e.dataset.na)}</b><span class="sp"></span><button class="bt" data-act="zx" aria-label="閉じる">${IC.x}</button></header><div class="zz yomi hitotsu">${fvTane(e.dataset.tane, pg.outerHTML, e.dataset.na)}</div>`);
  } else {
    fairuMiru(m.k, m.n);
    if (n !== undefined) requestAnimationFrame(() => {
      const q = $('#zoom .fvmen'); if (!q?._fv) return;
      fvAwase(q); q.querySelector(`.pg img[data-n="${n}"]`)?.scrollIntoView({block:'start'});
    });
  }
}
document.addEventListener('click', e => {
  const c = e.target.closest?.('[data-bai]'), k = c?.dataset.bai;
  if (c) {
    const b = c.closest('.fv').querySelector('.fvmen'), a = b._fv;
    if (!a?.deki) return;
    if (k === 'minus' || k === 'plus') fvKizami(b, k === 'plus' ? -1 : 1);
    else if (k === 'reset') fvBai(b, null);
    else fvBai(b, k === 'haba' ? a.haba : a.zen, undefined, undefined, undefined, undefined, k);
    return;
  }
  const pg = e.target.closest?.('.pg'), b = pg?.closest('.fvmen'), a = b?._fv;
  if (!a || !b.classList.contains('fve') || S.shusei || e.target.closest('.bd,.nao,button,a,figcaption')) return;
  if (a.ip) fvZenkai(b, pg);
  else if (!IP && !a.hiki) fvTen(b, e.clientX, e.clientY);
});
/* 5px 以内の動きはクリック。画像そのものをドラッグしない */
let FVOSU = null;
document.addEventListener('pointerdown', e => {
  const b = e.target.closest?.('.fvmen.fve');
  if (!b || IP || e.button || S.shusei || e.target.closest('.nao,.bd,button,a')) return;
  b._fv.hiki = false;
  if (b.scrollWidth <= b.clientWidth && b.scrollHeight <= b.clientHeight) return;
  FVOSU = {b, i:e.pointerId, x:e.clientX, y:e.clientY, l:b.scrollLeft, t:b.scrollTop};
});
document.addEventListener('dragstart', e => { if (e.target.closest('.fvmen.fve')) e.preventDefault(); });
function fvHiku(e){
  if (FVOSU?.i !== e.pointerId) return;
  const {b, i, x, y, l, t} = FVOSU, dx = e.clientX - x, dy = e.clientY - y;
  if (!b._fv.hiki && Math.hypot(dx, dy) <= 5) return;
  if (!b._fv.hiki) {
    b._fv.hiki = true; b.classList.add('fvhiki');
    if (e.buttons && b.isConnected) b.setPointerCapture(i);
  }
  b.scrollLeft = l - dx; b.scrollTop = t - dy;
}
document.addEventListener('pointermove', fvHiku);
['pointercancel','pointerup'].forEach(k => document.addEventListener(k, e => {
  if (FVOSU?.i !== e.pointerId) return;
  if (k === 'pointerup') fvHiku(e);
  FVOSU.b.classList.remove('fvhiki'); FVOSU = null;
}));
/* iPhone の全画面の指の操作。2 本指の間は transform だけを動かし、大きさは指を離したときに 1 回だけ決める (動くたびに幅を変えると、レイアウトの計算で引っかかる)。
   1 本指の移動はブラウザのスクロールに任せるので、慣性が付く。受け口は実物の面だけに付ける (document に付けると、ほかの画面のスクロールまで待たせる) */
const fvYubi = t => {
  const [a, b] = t;
  return b ? {x:(a.clientX + b.clientX) / 2, y:(a.clientY + b.clientY) / 2, d:Math.max(1, Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY))} : {x:a.clientX, y:a.clientY};
};
const fvNakami = a => a.p || a.t || a.g.closest('.pg');
const fvHasami = (a, z) => Math.max(a.min, Math.min(z, a.max));
/* 端を超えて縮めた・広げた分は、少しだけ付いてくる */
const fvGomu = (a, z) => z < a.min ? a.min * (z / a.min) ** .35 : z > a.max ? a.max * (z / a.max) ** .25 : z;
/* 表は CSS の zoom で大きさを変えるので、移動の px も zoom の分だけ割る */
const fvUgokasu = (a, x, y, k) => { const s = a.t ? 1 / a.z : 1; return `translate(${x * s}px,${y * s}px) scale(${k})`; };
/* 指した点に一番近い絵 */
function fvChikai(a, x, y){
  if (!a.p) return a.g || a.t;
  let e = null, m = Infinity;
  for (const g of a.p.querySelectorAll('.pg img[data-n]')) {
    const r = g.getBoundingClientRect(), d = Math.hypot(Math.max(r.left - x, 0, x - r.right), Math.max(r.top - y, 0, y - r.bottom));
    if (d < m) { m = d; e = g; }
  }
  return e;
}
/* 倍率 z を確定し、いまの見え方から確定後の見え方までを短い動きでつなぐ。(x, y) にある点は、端で動かせない分を除いて、その場に残る */
function fvKettei(b, z, x, y){
  const a = b._fv, c = fvNakami(a), q = fvChikai(a, x, y);
  if (!q) return;
  const u = q.getBoundingClientRect(), i = (x - u.left) / u.width, j = (y - u.top) / u.height;
  c.style.transform = ''; b.classList.remove('fvtsumami');
  a.z = fvHasami(a, z); a.jibun = a.z > a.haji + .001; a.fit = '';
  fvKaku(b);
  const w = q.getBoundingClientRect();
  b.scrollLeft += w.left + w.width * i - x; b.scrollTop += w.top + w.height * j - y;
  const f = q.getBoundingClientRect(), r = c.getBoundingClientRect(), k = u.width / f.width;
  const tx = u.left - r.left - (f.left - r.left) * k, ty = u.top - r.top - (f.top - r.top) * k;
  if (!document.documentElement.classList.contains('tomeu') && (Math.abs(k - 1) > .002 || Math.hypot(tx, ty) > 1))
    c.animate([{transform:fvUgokasu(a, tx, ty, k)}, {transform:fvUgokasu(a, 0, 0, 1)}], {duration:240, easing:'cubic-bezier(.2,.8,.2,1)'});
  if (a.p) fvKossai(b);
  fvKioku(b);
}
function fvSawaru(b){
  const a = b._fv, c = fvNakami(a);
  let t = null, tap = null, yotei = 0;                                    // いまの指・1 回目に押した所・次の描画の予約
  const kaku = () => {
    yotei = 0; if (!t?.d) return;
    const {u} = t, k = fvGomu(a, t.z * u.d / t.d) / t.z;
    c.style.transform = fvUgokasu(a, u.x - t.x + (t.x - t.l) * (1 - k), u.y - t.y + (t.y - t.t) * (1 - k), k);
  };
  const owaru = () => { cancelAnimationFrame(yotei); kaku(); const {u, d, z} = t; t = tap = null; fvKettei(b, z * u.d / d, u.x, u.y); };
  const uke = e => {
    if (!a.deki) return;
    const n = e.touches.length, k = e.type;
    if (n > 1 && e.cancelable) e.preventDefault();
    if (k === 'touchstart') {
      if (t?.d) return;                                                   // 3 本目の指
      if (n === 1 && e.target.closest('.nao,.bd,button,a')) { t = tap = null; return; }
      const u = fvYubi(e.touches);
      if (n === 1) { t = {...u, at:Date.now()}; return; }
      kakoOwari({type:'pointercancel'});                                  // 裁定で、1 本目の指が描き始めた四角をやめる
      tap = null; c.getAnimations().forEach(x => x.finish()); b.classList.add('fvtsumami');      // 慣性で動いている途中でも、ここで止める
      const r = c.getBoundingClientRect(); t = {...u, u, z:a.z, l:r.left, t:r.top};
    } else if (k === 'touchmove') {
      if (!t) return;
      if (t.d) { if (n > 1) { t.u = fvYubi(e.touches); yotei ||= requestAnimationFrame(kaku); } }
      else if (Math.hypot(e.touches[0].clientX - t.x, e.touches[0].clientY - t.y) > 8) t.ido = true;
    } else {
      if (t?.d) { if (n < 2) owaru(); return; }
      const o = t; t = null;
      if (k === 'touchcancel' || !o || n || o.ido || a.t || S.shusei || Date.now() - o.at > 350) { tap = null; return; }
      if (tap && o.at - tap.at < 400 && Math.hypot(tap.x - o.x, tap.y - o.y) < 30) {
        if (e.cancelable) e.preventDefault();
        tap = null; fvKettei(b, a.z > a.haji + .001 ? a.haji : fvNibai(b), o.x, o.y);
      } else tap = o;
    }
  };
  ['touchstart', 'touchmove', 'touchend', 'touchcancel'].forEach(k => b.addEventListener(k, uke, {passive:false}));
}
/* 2 回続けて押したときの倍率。横長の画像は、面の高さいっぱいまで広げる */
const fvNibai = b => { const a = b._fv; return Math.max(a.haji * 2.5, a.g ? Math.min(b.clientHeight / a.g.naturalHeight, a.haji * 5) : 0); };

/* 「あなたの番」の実物は、押す前に中身を読んでおく */
async function sakiYomu(){ for (const k of [...JUN]) { const f = miru(k)[0]; if (f?.[0] !== 'f' || FM[f[1]]) continue; try { const m = await totte(`api/mono/${f[1]}?saki=1`); if (!m.ts && !m.u) FM[f[1]] ??= m; } catch { /* 読めない物は、開いたときに理由を出す */ } } }
const fvZenbu = r => {
  r.querySelectorAll('.fv[data-fv]').forEach(fvYomu);
  r.querySelectorAll('.fv[data-tane]').forEach(e => {
    const b = e.querySelector('.fvmen');
    if (b._fv) return;
    if (IP && e.closest('#zoom')) b.insertAdjacentHTML('beforebegin', fvBar({s:'e'}, ''));
    fvHajime(b, {s:'e', n:e.dataset.na});
  });
};
/* HTML の中で押した所。中の画面は切り離してあるので、押した所の文だけを受け取り、番号を渡して、その場所に出してもらう */
const akaOkuru = () => $$('.fv[data-fv] iframe').forEach(f => { const k = f.closest('.fv').dataset.fv; f.contentWindow?.postMessage({on:S.shusei, ban:S.pins.flatMap((p, n) => p.i === undefined || p.o?.f !== k ? [] : [[p.i, n + 1]])}, '*'); });
let OSHITA = 0; ['pointerdown', 'pointerup', 'touchend', 'keydown', 'click'].forEach(n => addEventListener(n, () => { OSHITA = Date.now(); }, {passive:true, capture:true}));      // この画面を最後に押した時刻
/* Esc のみ、HTML に組み込んだ処理が開いた専用のポートで受ける。ほかのメッセージからモードは変えない */
function fvEsc(port, ref){
  port.onmessage = ev => {
    const f = ref.deref();
    if (!f?.isConnected) { port.close(); return; }
    if (ev.data === 'Escape' && document.activeElement === f && !f.closest('[inert]')) saiteiEsc();
  };
}
addEventListener('message', e => {
  const d = e.data;
  if (!d || !Number.isInteger(d.aka)) return;
  const f = $$('.fvmen iframe').find(x => x.contentWindow === e.source);
  if (!f || f.closest('[inert]') || !f.closest(AKABA)) return;
  const b = f.closest('.fvmen'), a = b._fv, key = f.closest('.fv').dataset.fv;
  if (!a) return;
  if (d.aka === 0) {
    if (e.ports[0] && !f._akaKey) {
      /* 読み込み中に複数届いた場合は末尾の初期化を使う。確定後の差し替えは禁止 */
      f._akaMachi?.close(); f._akaMachi = e.ports[0];
      const tsunagu = () => setTimeout(() => {
        if (f._akaMachi !== e.ports[0] || !f.isConnected) return;
        f._akaKey = f._akaMachi; delete f._akaMachi; fvEsc(f._akaKey, new WeakRef(f));
      }, 0);
      if (f.parentElement.classList.contains('yonda')) tsunagu();
      else f.addEventListener('load', tsunagu, {once:true});
    }
    akaOkuru(); fvWakuBai(a, a.sy); return;
  }
  if (d.aka === 6) {
    if (Number.isFinite(d.y) && d.y >= 0 && d.y <= 1e7) { a.sy = d.y; fvKioku(b); }
    return;
  }
  if (d.aka === 7) {
    if (Number.isFinite(d.d) && d.d && Math.abs(d.d) <= 4096) fvKizami(b, d.d);
    return;
  }
  if (d.aka === 2) SAWATTA = Date.now(); /* 保存は、本人がその HTML の中を押した直後だけ。開いただけで保存を始める HTML は受けない。
     iPhone は、枠の中を押しても焦点が移らないので、この画面 (枠の外) を最後に押してから、その「押した」扱いが消える 5 秒より長くたっているかで見分ける */
  if (d.aka === 3 && typeof d.n === 'string' && typeof d.w === 'string' && d.w.length <= 2e6 && navigator.userActivation?.isActive !== false) { if (IP ? Date.now() - OSHITA > 5500 : document.activeElement === f) hozon(String(d.n), String(d.w)); else if (IP) { S.note = {w:'保存していない。もう一度「保存」を押す', dame:1, k:'hozon'}; drawNote(); } }
  if (d.aka === 4) try { localStorage.setItem('tana:' + key, JSON.stringify(d.m)); } catch { /* 預かれなくても、開いている間は残る */ }
  if (d.aka === 5) {
    const p = Number.isInteger(d.n) && S.pins[d.n - 1];
    if (p?.o?.f === key && Number.isInteger(p.i) && d.i === p.i) pinKesu(d.n - 1);
    return;
  }
  if (d.aka !== 1 || !S.shusei || !Number.isInteger(d.i) || d.i < 0 || d.i > 1e7 || typeof d.t !== 'string' || typeof d.m !== 'string' || !Number.isFinite(d.y) || Math.abs(d.y) > 1e7) return;
  const k = akaMae(f) + 'h' + Number(d.i), sel = !!d.sel; if (!sel && S.pins.some(p => p.k === k && !p.sel)) $('#bun').focus(); else pinTasu({k, i:Number(d.i), t:marume(String(d.t || ''), sel ? 400 : 160), md:marume(String(d.m || ''), 60), fy:Math.max(0, Number(d.y) || 0), ...(sel ? {sel:1} : {})}, f); });
/* 裁定シートの「保存」。この PC の「ダウンロード」に置き、席に渡す言葉を書く欄に入れる */
async function hozon(n, w){
  /* 保存を待つ間に、ほかの会話へ移ることがある。入れる先は、押したときに決める。ZS = 大きく見る画面の中に、その会話あての欄が出ている */
  const nai = $('#zoom').open && !ZS, a = K.atarashi; K.atarashi = false; const at = nai ? '' : mkey(), na = muki()?.w || ''; K.atarashi = a;
  noteKesu(x => x.k === 'hozon'); let r; try { r = await okuruS('api/hozon', {n, w}); } catch { r = {ok:false}; } if (!r.ok) { S.note = {w:`「${esc(n)}」を保存できなかった`, dame:1}; drawNote(); return; }
  if (nai && $('#zoom').open && !ZS) $('#zoom').close(); const t = '答えのファイル: ', kae = w => [...w.split('\n').filter(x => x.trim() && !x.startsWith(t)), t + r.p].join('\n');
  if (K.atarashi) kakiKae(() => { K.atarashi = false; }); const koko = !at || at === MK, x = koko ? kakiIma() : SHITA[at] || ['', [], null, []];
  x[0] = kae(x[0]); if (koko) { kaku1(...x); drawKaku(); } else SHITA[at] = x; shitaNokosu();
  S.note = {w:`「${esc(r.n)}」を${IP ? 'PC の' : ''}「ダウンロード」に保存した。${koko ? '下の欄から送ると、セッションに届く' : `「${esc(na)}」の欄に書き足してある。まだ送っていない`}`}; drawNote();
}
document.addEventListener('load', e => { if (e.target.tagName === 'IFRAME') e.target.parentElement.classList.add('yonda'); }, true);
