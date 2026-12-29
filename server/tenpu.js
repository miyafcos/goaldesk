/* ---------- 画像を貼る。Ctrl+V・ドラッグ・写真のボタンのどれでも、下の欄に小さく並ぶ。
   画像はこの PC に保存し、送る文の終わりに場所を書く (AI は、その場所のファイルを開いて見る) ---------- */
/* 貼った画像は S.ten = [{na:名前, p:場所, u:見せる絵の URL, m:送っている途中}]。宛先を切り替えると、書きかけの文と一緒に入れ替わる */
const TMAX = 8, TKATA = /^image\/(png|jpeg|gif|webp)$/;
async function gazouOkuru(b){ try { const r = await fetch('api/gazou', {method:'POST', headers:{'X-Aikotoba':AIKOTOBA, 'Content-Type':b.type || 'application/octet-stream'}, body:b}); return r.ok ? await r.json() : {ok:false, w:r.status === 413 ? '大きすぎる (25 MB まで)' : '受け付けられなかった'}; } catch { return {ok:false, w:'サーバーに届かなかった'}; } }
async function tenpuTasu(l){
  const ten = S.ten, l1 = [];      // 保存を待つ間に宛先が替わっても、選んだときの宛先に付ける。先に全部を「読み込み中」として並べ、1 枚ずつ保存する (並べる前の物は、送ると消える)
  for (const f of l) { if (!TKATA.test(f.type)) { S.note = {w:`「${esc(f.name || '貼った物')}」は送れない。PNG・JPEG・GIF・WebP の画像なら送れる`}; drawNote(); continue; } if (ten.length >= TMAX) { S.note = {w:`画像は 1 回に ${TMAX} 枚まで`}; drawNote(); break; }
    const x = {na:'', p:'', u:URL.createObjectURL(f), m:1}; ten.push(x); l1.push([f, x]); }
  drawTenpu(); for (const [f, x] of l1) { if (![ten, S.ten, ...Object.values(SHITA).map(y => y[3] || [])].some(y => y.includes(x))) continue; const r = await gazouOkuru(f); x.m = 0; if (r.ok) { x.na = r.na; x.p = r.p; x.u = `o/${r.na}?w=240`; } else { [ten, S.ten, ...Object.values(SHITA).map(y => y[3] || [])].forEach(y => { const i = y.indexOf(x); if (i >= 0) y.splice(i, 1); }); S.note = {w:`画像を貼れなかった。${esc(r.w || '')}`, dame:1}; drawNote(); } drawTenpu(); }
  if (S.ten === ten) $('#bun').focus();
}
function drawTenpu(){ const e = $('#tenpu'); if (!e) return; irekae(e, S.ten.map((x, n) => `<span class="tp${x.m ? ' machi' : ''}"><button type="button" class="tpe" data-tpm="${n}" aria-label="貼った画像 ${n + 1} を大きく見る"><img src="${x.u}" alt=""></button><button type="button" class="tpx" data-tpx="${n}" aria-label="この画像を外す">${IC.x}</button></span>`).join('')); e.hidden = !S.ten.length; drawKaku(); }
/* 送る文に、画像の場所を足す。行の頭が場所だけだと、ターミナルが別の貼り付けに変えることがあるので、必ず言葉のあとに置く */
const tenpuBun = w => S.ten.length ? `${w}${w ? '\n\n' : ''}${S.ten.map((x, n) => `添付画像 ${n + 1}: \`${x.p}\``).join('\n')}` : w;
document.addEventListener('paste', e => { const l = [...(e.clipboardData?.files || [])]; if (!l.length || e.target.closest?.('#dgq,.nao1')) return; e.preventDefault(); tenpuTasu(l); });
['dragenter', 'dragover'].forEach(t => addEventListener(t, e => { if ([...(e.dataTransfer?.types || [])].includes('Files')) { e.preventDefault(); document.body.classList.add('otosu'); } }));
addEventListener('dragleave', e => { if (!e.relatedTarget) document.body.classList.remove('otosu'); }); addEventListener('drop', e => { document.body.classList.remove('otosu'); const l = [...(e.dataTransfer?.files || [])]; if (l.length) { e.preventDefault(); tenpuTasu(l); } });
document.addEventListener('change', e => { if (e.target.id === 'tpf') { tenpuTasu([...e.target.files]); e.target.value = ''; } });
document.addEventListener('click', e => { let b; if (b = e.target.closest('[data-tpx]')) { S.ten.splice(+b.dataset.tpx, 1); drawTenpu(); $('#bun').focus(); } else if (b = e.target.closest('[data-tpm]')) gazouMiru(S.ten[+b.dataset.tpm].u.replace(/\?w=\d+$/, ''), S.ten.map(x => x.u.replace(/\?w=\d+$/, ''))); else if (b = e.target.closest('[data-e2]')) { const l = [...b.closest('.es,li,.me').querySelectorAll('[data-e2]')]; gazouMiru(b.dataset.e2, l.map(x => x.dataset.e2)); } });
/* 送った画像を大きく見る。左右のキーで前後へ */
function gazouMiru(u, l = [u]){
  zm = null; taba = ''; const n = l.indexOf(u), name = '送った画像';
  const ya = i => `<button class="ya" data-gzou="${i}" ${l[i] ? '' : 'disabled'} aria-label="${i < n ? '前' : '次'}の画像">${i < n ? IC.back : IC.next}</button>`;
  const img = fvTane(u, `<div class="pg"><img src="${esc(u)}" alt="${name}"></div>`, name);
  zoomIre(`<header><b>${name}</b>${l.length > 1 ? `<span>${n + 1} / ${l.length}</span>` : ''}<span class="sp"></span><button class="bt" data-act="zx" aria-label="閉じる">${IC.x}</button></header>${l.length > 1 ? `<div class="zb">${ya(n - 1)}<div class="zz yomi">${img}</div>${ya(n + 1)}</div>` : `<div class="zz yomi hitotsu">${img}</div>`}`);
  $$('#zoom [data-gzou]').forEach(b => { b.onclick = () => gazouMiru(l[+b.dataset.gzou], l); });
}

/* ---------- 会話の中の、送った画像 ---------- */
const OKE = {};                                                        // 会話 → {t:読んだ時刻, n:言葉の数, l:[[分, URL の頭, 枚数], …]}
let okeA;                                                               // 聞いている途中の頼み。別の会話を開いたら、やめる (ブラウザの接続をふさがない)
async function okeYomu(i){ const s = SK[i], o = OKE[i] ||= {t:0, n:-1, l:[], ato:0}; if (!s || o.yomi || Date.now() < o.ato || (o.n === s.say.length && Date.now() - o.t < 6e5)) return;
  okeA?.abort(); okeA = new AbortController(); o.yomi = 1; let r = null; try { r = await totte('api/okutta?s=' + i, {signal:okeA.signal}); } catch { /* 下で、あとから聞き直す */ } o.yomi = 0;
  const w = () => [...$$('#naka>.kwn')].find(e => e.dataset.id === i);
  if (!r) { o.ato = Date.now() + 4000; setTimeout(() => { if (w()) okeYomu(i); }, 4050); return; }      // 記録が大きいと、サーバーが読み終えるまで null が返る
  o.l = r.map(([t, b, , n]) => [mi(t), `o/${i}/${b}`, n]); o.t = Date.now(); o.n = s.say.length; if (o.l.length && w()) kwKaku(w().dataset.kw); }
const HARI = /(?:\n*)添付画像 \d+: `?(gazou_[\w.]+)`?/g;
/* その言葉に付いた画像。記録の中の画像は時刻で、この画面から送った画像は文の中の名前で結び付ける */
const okeOf = (i, n) => { const s = SK[i], x = s?.say[n]; if (!x) return []; const l = (OKE[i]?.l || []).filter(([t]) => { let k = -1, m = 1.5; s.say.forEach((y, j) => { const d = Math.abs(y[0] - t); if (y[2] && d < m) { m = d; k = j; } }); return k === n; }).flatMap(([, u, c]) => Array.from({length:c}, (_, j) => `${u}/${j}`)); return [...l, ...[...String(x[1] || '').matchAll(HARI)].map(m => 'o/' + m[1])]; };
const esHtml = l => l.length ? `<span class="es">${l.map((u, n) => `<button type="button" data-e2="${u}" aria-label="送った画像 ${n + 1} を大きく見る"><img src="${u}?w=480" alt="" loading="lazy"></button>`).join('')}</span>` : '';
