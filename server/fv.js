/* 実物を見せる。画像・PDF・HTML・Excel・Word・文・動画・音声。押した所に赤字の番号が付く */
const FM = {}, FVV = {};                                               // 番号 → 中身の情報 / 番号 → 読み直した回数
const furl = (k, n) => `f/${k}/${encodeURIComponent(n)}`;
const fvWaku = (k0, n) => { const k = ofK(k0); return `<div class="fv" data-fv="${k}" data-v="${FVV[k] || 0}"><div class="fv0">${chibi(['f', k, n])}<p class="nai">開いている</p></div></div>`; };
/* 席が書き直したファイルは、次に開くときに読み直す。いま出ている Word などは、時刻を見て読み直す (ofKawatta) ので、ここでは消さない。C: と D: のほかは、時刻が届かないので、ここで読み直す */
const fvKawatta = (k, t) => { const u = ofK(k), m = FM[u]; if (!m || m.at0 === t || ofChuu(u)) return; m.at0 = t; if (u !== k && m.nao?.length) { motoMiru(u); return; } if (u === k && OFK.has(m.s) && ofE(k).length) { if (!/^[CD]:/i.test(m.p)) ofYomu(k); return; } delete FM[k]; delete OFU[k]; FVV[k] = (FVV[k] || 0) + 1; };
const ookisa = b => b < 1e6 ? `${Math.max(1, Math.round(b / 1000))} KB` : `${(b / 1e6).toFixed(1)} MB`;
const pgTasu = b => { const m = FM[ofK(b.dataset.pgm)]; m.zen = 1; b.previousElementSibling.insertAdjacentHTML('beforeend', m.pg.slice(NJ).map((_, n) => pageHtml(m, n + NJ)).join('')); b.remove(); setPins(); };      // 続きのページ。下の端が近づいたら、ひとりでに足す
const NJ = 24;                                                         // PDF を初めに出すページ数
const pgSrc = (m, n) => `p/${m.k}/${n}.jpg?${Math.round(m.t * 1000)}`;
const pageHtml = (m, n) => { const u = m.s === 'pptx' ? '枚目' : 'ページ'; return `<figure class="pg" data-pin data-img="${m.k}p${n}" data-t="${n + 1} ${u}"><span class="pgi"><img src="${pgSrc(m, n)}" data-n="${n}" alt="${n + 1} ${u}" loading="lazy" style="aspect-ratio:${m.pg[n][0]}/${m.pg[n][1]}">${m.dan ? ofDan(m, n) : ''}</span><figcaption>${n + 1} / ${m.pg.length} ${m.s === 'pptx' ? '枚' : 'ページ'}</figcaption></figure>`; };
/* 表と文の、押せる単位に印を付ける。サーバーの中で字だけにしてある (HTML は表の部品だけ) */
const osHtml = h => h.replace(/<(td|p|h[1-3])(?=[ >])/g, '<$1 data-pin');
const osMd = h => h.replace(/<(td|li|p|div(?= class="waku"))(?=[ >])/g, '<$1 data-pin');
/* HTML の中で選んだ答えやメモ。ファイルごとに、このブラウザが預かる (tana.js) */
const tanaYomu = k => { try { return localStorage.getItem('tana:' + k) || '{}'; } catch { return '{}'; } };
const akaNa = () => S.shusei ? `${IC.ok}ふつうの操作に戻す` : `${IC.akaji}押した所に続けて赤字を入れる`;
function fvNaka(m){
  const u = furl(m.k, m.n);
  if (m.nai) return `<p class="nai">この場所に、もう無い。名前か置き場所が変わっている。</p>`;
  if (m.aya || m.omoi) return `<p class="nai">${m.omoi ? `大きいので、画面には出さない (${ookisa(m.z)})` : 'この種類のファイルは、画面では開けなかった'}</p>`;
  switch (m.s) {
    case 'e': case 'svg': return `<div class="pg" data-pin data-img="${m.k}"><img src="${u}" alt="${esc(m.n)}"></div>`;
    case 'pdf': return `<div class="pgr${m.pg.length > 1 && m.pg[0][0] < m.pg[0][1] ? ' tatepg' : ''}">${m.pg.slice(0, NJ).map((_, n) => pageHtml(m, n)).join('')}</div>${m.pg.length > NJ ? `<i class="tsugi" data-pgm="${m.k}" aria-hidden="true"></i>` : ''}`;
    case 'html': return `<div class="fvt"><button class="bt${S.shusei ? ' aka1' : ''}" data-act="htmlaka">${akaNa()}</button>${IP ? ookiB(m) : ''}</div><div class="wh"><iframe src="${u}?aka=1" name="${esc(tanaYomu(m.k))}" sandbox="allow-scripts allow-popups allow-forms allow-modals allow-downloads" allow="clipboard-write *" referrerpolicy="no-referrer" title="${esc(m.n)}"></iframe><p>開いている</p></div>`;
    case 'v': case 'a': return dougaHtml(m, u);
    case 'hyou': case 'docx': case 'pptx': case 'kami': return ofHtml(m);
    case 'ji': return /\.md$/i.test(m.n) ? `<div class="an yomu kami">${osMd(kumu(m.b.replace(/^\uFEFF?---\r?\n[\s\S]*?\r?\n---\r?\n/, ''), 1))}</div>` : `<div class="kami moji${/\.(txt)$/i.test(m.n) ? '' : ' kodo'}">${m.b.slice(0, 120000).split('\n').map(x => x.trim() ? `<p data-pin>${esc(x)}</p>` : '<p></p>').join('')}</div>`;
    default: return `<p class="nai">画面には出せない種類 (${shu(m.n)}・${ookisa(m.z)})</p>`;
  }
}
/* 「大きく見る」。iPhone の HTML だけは、枠の下まで送らずに押せるように、枠の上に置く */
const ookiB = m => `<button class="bt" data-ookii="${m.k}" data-na="${esc(m.n)}">${IC.big}大きく見る</button>`;
/* 下に付ける「大きく見る」と、ファイルの場所。iPhone では場所を使わないので、「大きく見る」だけにする */
const fvHtml = m => { const o = m.nai || m.aya || m.omoi || ['v', 'a', '', IP && 'html'].includes(m.s) ? '' : ookiB(m); return fvNaka(m) + (IP ? o && `<p class="bashoy">${o}</p>` : `<p class="bashoy"><span>${esc(m.p)}</span>${o}<button class="bt" data-basho="${m.k}">${IC.copy}<span>場所をコピー</span></button></p>`); };
/* 枠だけ置いた所に、中身を読んで入れる */
async function fvYomu(e){
  let k = e.dataset.fv; if (e.dataset.yomi) return; e.dataset.yomi = 1; const k0 = k;
  let m = FM[k]; if (!m) { try { m = await totte('api/mono/' + k); if (m.u) { OFU[k0] = k = e.dataset.fv = m.u; m = FM[k] || await totte('api/mono/' + k); } if (m.ts && m.s !== 'hyou') { const p = e.querySelector('.nai'); if (p) p.textContent = `${ofNa(m)} で紙面を作っている`; m = await totte(`api/mono/${k}?matsu=1`); } m = FM[k] ??= m; m.at0 = [...SK_.values()].find(z => z.fs?.some(f => f[0] === k0))?.at; } catch { e.innerHTML = '<p class="nai">開けなかった。もう一度押すと、読み直す。</p>'; return; } }
  if (!e.isConnected) return; fvIreru(e, m); ofMatsu(m); if (e.closest(AKABA)) setPins();
}
/* 幅の広い表は、欄に入る大きさに縮める。横へ動かさずに全体が見える */
const chijimeru = (r = document) => r.querySelectorAll('.kami.hyou>table').forEach(t => { t.style.zoom = ''; const w = t.parentElement.clientWidth; if (t.offsetWidth > w + 1) t.style.zoom = Math.max(IP ? .62 : .3, w / t.offsetWidth * .995).toFixed(3); });
/* 「あなたの番」の実物は、押す前に中身を読んでおく */
async function sakiYomu(){ for (const k of [...JUN]) { const f = miru(k)[0]; if (f?.[0] !== 'f' || FM[f[1]]) continue; try { const m = await totte(`api/mono/${f[1]}?saki=1`); if (!m.ts && !m.u) FM[f[1]] ??= m; } catch { /* 読めない物は、開いたときに理由を出す */ } } }
const fvZenbu = r => r.querySelectorAll('.fv[data-fv]').forEach(fvYomu);
/* HTML の中で押した所。中の画面は切り離してあるので、押した所の文だけを受け取り、番号を渡して、その場所に出してもらう */
const akaOkuru = () => $$('.fv[data-fv] iframe').forEach(f => { const k = f.closest('.fv').dataset.fv; f.contentWindow?.postMessage({on:S.shusei, ban:S.pins.flatMap((p, n) => p.i === undefined || p.o?.f !== k ? [] : [[p.i, n + 1]])}, '*'); });
let OSHITA = 0; ['pointerdown', 'pointerup', 'touchend', 'keydown', 'click'].forEach(n => addEventListener(n, () => { OSHITA = Date.now(); }, {passive:true, capture:true}));      // この画面を最後に押した時刻
addEventListener('message', e => { const d = e.data, f = $$('iframe').find(x => x.contentWindow === e.source); if (!f || !d) return; if (d.aka === 2) SAWATTA = Date.now(); /* 保存は、本人がその HTML の中を押した直後だけ。開いただけで保存を始める HTML は受けない。
     iPhone は、枠の中を押しても焦点が移らないので、この画面 (枠の外) を最後に押してから、その「押した」扱いが消える 5 秒より長くたっているかで見分ける */
  if (d.aka === 3 && navigator.userActivation?.isActive !== false) { if (IP ? Date.now() - OSHITA > 5500 : document.activeElement === f) hozon(String(d.n), String(d.w)); else if (IP) { S.note = {w:'保存していない。もう一度「保存」を押す', dame:1, k:'hozon'}; drawNote(); } }
 if (d.aka === 4) try { localStorage.setItem('tana:' + f.closest('.fv').dataset.fv, JSON.stringify(d.m)); } catch { /* 預かれなくても、開いている間は残る */ }
  if (!f.closest(AKABA)) return; if (d.aka === 0) akaOkuru(); if (d.aka === 5) { pinKesu(Number(d.n) - 1); return; } if (d.aka !== 1) return;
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
