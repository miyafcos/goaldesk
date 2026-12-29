/* 本物のデータ。サーバーから受け取って持ち、1 秒ごとに変わった所だけを足す */
let AIKOTOBA = document.querySelector('meta[name=aikotoba]').content;
const G = [], I = {}, KUSARI = {}, NARABI = {}, KI = {}, GN = {}, SEKI = [], SK = {}, AN = {};
/* 席。SK_ = 開いている席の全部、SE = そのうち左の欄に出す物 */
const SK_ = new Map(), SE = [], JUN = [], TOJITA = new Map();          // TOJITA = この画面から閉じた席 → 時刻
let VER = 0, EVER = 0, REPOK = false, MANE = false, AYA = '', KIT = 0;
/* 閉じた会話に残っている、答えていない質問 (サーバーの noko.py)。開いている席と同じ持ち方にして、「要確認」に並べる。toji = 会話が閉じている。答えは、会話の続きを始めて渡す */
const TOJIQ = new Map(), sekiN = id => SK_.get(id) || TOJIQ.get(id);
const nokoL = () => [...TOJIQ.values()].filter(z => SK[z.id] && !SK_.has(z.id)).map(z => { const {t, g, ai, mo, ef} = SK[z.id]; return Object.assign(z, {t, g, ai, mo, ef, item:itemOf(z.id)}); });
const totte = async (p, o) => { const r = await fetch(p, o); if (!r.ok) throw new Error(r.status); return r.json(); };
/* 画面を閉じても送り終える (keepalive)。ブラウザの決まりで 64 KB までなので、長い物と、頼み直すときには付けない。
   ban = 頼みの番号。サーバーは、同じ番号の頼みを 1 回しか動かさず、起動し直しても覚えている。返事が来なければ、同じ番号で頼み直す。前の頼みが届いていれば、その結果が返り、届いていなければ、そこで初めて動く。
   t0 = 押した時刻。6 分 (止めるときは 30 秒) を過ぎたら、あとから動き出さないように、頼み直さずに結果だけを聞く。
   OKUCHU = 返事を待っている頼みを、押した順に並べた物 {s:セッション, mou:頼み直している}。この間は、サーバーが起動し直しても、画面を読み直さない (hajime.js)。
   先に押した頼みが頼み直しに入っていれば、同じセッションへの次の頼みは、それが終わるまで待つ。待たないと、頼み直す時刻しだいで、あとに押した文が先に届く。
   「止める」だけは待たない。先に押した頼みがまだサーバーに届いていなければ、結果を聞いた時に「届かなかった」と決まり、あとから届いても動かない。届いていれば、「止める」で止まる。
   ponytail: 電波が切れて、失敗にもならずに止まっている頼みは待たない。そこまで順番を守るには、前の頼みの番号を一緒に送り、サーバーで待たせる */
const OKUCHU = [];
/* tsu = その会話を、どのターミナルで開いているか (mycmux の物は空)。送るまでに開いている所が替わったら、サーバーが断る */
const tsuOf = id => ((TANG.has(id) && $(`[data-tan="${id}"]`) ? TANG.get(id) : SK_.get(id))?.tsu) || '';      // ターミナルを出している間は、そこに映っている方。一覧とは別々に新しくなる
async function okuruS(p, o, ban = crypto.randomUUID(), t0 = 0){
  const x = {s:o.s || o.tsuzuki || ban, mou:!!t0, p, ban}, tome = p === 'api/tomeru'; t0 ||= Date.now(); const oshita = x.t = t0 / 1000 + ZURE, body = JSON.stringify({...(o.s ? {tsu:tsuOf(o.s)} : {}), ...o, ban, itsu:oshita}); let ai; OKUCHU.push(x);      // ai = この頼みに付けた合い言葉
  try {
    for (let n = 0; Date.now() - t0 < (tome ? 3e4 : 36e4); n++) {
      const mae = OKUCHU.slice(0, OKUCHU.indexOf(x)).filter(y => y.s === x.s && y.mou && !(tome && y.p === p));
      if (tome || !mae.length) try { if (tome) await Promise.all(mae.map(y => totte(`api/kekka?ban=${y.ban}&t=${y.t}`))); ai = AIKOTOBA; const r = await totte(p, {method:'POST', keepalive:!n && body.length < 2e4, headers:{'Content-Type':'application/json', 'X-Aikotoba':ai}, body}); if (!r.uketenai) return r; }
      catch (e) {
        x.mou = true; let k = e.message;      // 403 = サーバーが起動し直して、合い言葉が替わった。比べるのは、この頼みに付けた物。同時に送った別の頼みが、先に AIKOTOBA を新しくしていることがある
        if (k === '403') try { const h = await fetch(location.pathname + location.search), a = (await h.text()).match(/name="aikotoba" content="([^"]+)"/)?.[1]; if (a && a !== ai) { AIKOTOBA = a; continue; } if (h.status > 499) k = ''; } catch { k = ''; }
        if (/^4\d\d$/.test(k)) return {ok:false, w:k === '403' ? 'サーバーが再起動したので、画面を開き直してほしい' : '受け付けられなかった'};
      }
      x.mou = true; await new Promise(ok => setTimeout(ok, n ? 1500 : 300));
    }
    return await kekka(ban, oshita);
  } finally { OKUCHU.splice(OKUCHU.indexOf(x), 1); }
}
async function kekka(ban, oshita){
  for (let n = 0; n < 20;) { try { const k = await totte(`api/kekka?ban=${ban}&t=${oshita}`); if (k.r) return k.r; } catch { n++; } await new Promise(ok => setTimeout(ok, 1500)); }
  return {ok:false, wakaranai:1, w:'サーバーから応答が無い'};
}

const hira = l => l.flatMap(x => Array.isArray(x) ? [x[0], ...hira(x[1])] : [x]);
/* 会話を 1 つ足すか、差し替える。返事の全文は別に届くので、前に持っている物を残す */
function kaiwaIre(s){ const o = SK[s.id]; s.rep = o?.rep || []; if (o) Object.assign(o, s); else { SK[s.id] = s; SEKI.push(s); } }
function kiIre(ki){
  KIT = mi(ki.t); G.length = 0; [KUSARI, NARABI, KI].forEach(o => Object.keys(o).forEach(k => delete o[k])); Object.keys(I).forEach(k => { if (!I[k].seki) delete I[k]; });
  Object.entries(ki.items).forEach(([k, x]) => { I[k] = {...x, id:k}; KUSARI[k] = x.kusari; });
  goruNarabe(ki.goals);
}
async function hajimeru0(ms){
  const o = await totte('api/hajime', {signal:AbortSignal.timeout(ms)}); BASE = o.base; ZURE = o.now - Date.now() / 1000; MANE = !!o.mane; EVER = o.e; o.bu.forEach(i => BUHIN.add(i)); AIJUN.forEach(a => { if (o.erabu[a]) ERA[a] = o.erabu[a]; });
  Object.assign(AN, o.an); Object.entries(AN).forEach(([k, n]) => { GN[k] = {id:k, name:n, mi:n, log:1}; });
  if (o.jou) JOU = o.jou; if (o.kettei) Object.assign(KETTEI, o.kettei); if (o.teian) teianIre(o.teian); o.kaiwa.forEach(kaiwaIre); kiIre(o.ki);
}
/* 返事の全文。全部で 15 MB (縮めて 4.5 MB) あるので、いま要る会話の分を先に取る。取っている間に増えた分 (OKURE) は、届いてから足し直す。
   iPhone は、残りを小さく分けて 1 つずつ取る (一度に取ると、その間の更新が遅れ、読み込みで画面も止まる)。1 日以上動いていない会話は、始めた日ごとの同じ組で頼む。
   中身が前と同じなら、サーバーは「変わっていない」とだけ返し、iPhone に残っている物を使う (ETag)。組の分け方を変えると、全部を取り直すことになる */
const OKURE = [], repTasu = (k, n, l, teisei) => { const s = SK[k]; if (s && n <= s.rep.length && (teisei || n + l.length >= s.rep.length)) s.rep = [...s.rep.slice(0, n), ...l]; };
const repIre = o => { Object.entries(o).forEach(([k, l]) => { if (SK[k]) SK[k].rep = l; }); OKURE.forEach(x => { if (o[x[0]]) repTasu(...x); }); };
const repSaki = async l => { const k = [...new Set(l)].filter(i => SK[i] && !SK[i].saki); if (REPOK || !k.length) return; k.forEach(i => { SK[i].saki = 1; }); let o; try { o = await totte('api/rep?k=' + k.join(), {signal:AbortSignal.timeout(6e4)}); } catch (e) { k.forEach(i => { SK[i].saki = 0; }); throw e; } if (!REPOK) repIre(o); draw(1); };
const repKumi = () => { const m = new Map(), t = mi(imaS()); SEKI.forEach(s => { if (s.kako) return; const a = t - s.b < 1440; if (a && s.saki) return; const d = a ? 1e6 : Math.floor(s.a / 1440); if (!m.has(d)) m.set(d, []); m.get(d).push(s.id); });
  return [...m].sort((x, y) => y[0] - x[0]).flatMap(([, l]) => { l.sort(); return Array.from({length:Math.ceil(l.length / 25)}, (_, n) => l.slice(n * 25, n * 25 + 25)); }); };
async function repYomu(){
  if (IP) { await repSaki([R().a, ...JUN.map(k => I[k].seki || kaiwaOf(k)), ...SK_.keys()]); for (const l of repKumi()) repIre(await totte('api/rep?k=' + l.join(), {signal:AbortSignal.timeout(6e4)})); }
  else repIre(await totte('api/rep', {signal:AbortSignal.timeout(12e4)}));
  REPOK = true; OKURE.length = 0;
}

/* ---------- 報告の中のファイル ---------- */
const FL = /⟦([0-9a-f]{10})\|([^⟧]*)⟧/g, SEIKA = /\.(pdf|html?|xls[xm]?|doc[xm]?|ppt[xm]?|mp4|mov|png|jpe?g|webp|svg)$/i, BUNSHO = /\.(md|txt|csv|tsv)$/i;
const fairuOf = w => { const r = [], a = new Set(); for (const m of String(w || '').matchAll(FL)) if (!a.has(m[1])) { a.add(m[1]); r.push([m[1], m[2]]); } return r; };
/* 台本や skill のフォルダにある HTML・画像 (テンプレートなど) は、作るための部品なので、成果物として先に見せない */
const BUHIN = new Set(), seika = f => SEIKA.test(f[1]) && !BUHIN.has(f[0]);
/* 見せる順: 成果物の形の物 → 文 → ほか。同じ仲間の中では、報告に出てきた順 */
const mieruJun = l => { const f = x => seika(x) ? 0 : BUNSHO.test(x[1]) ? 1 : 2; return l.map((x, i) => [x, i]).sort((a, b) => f(a[0]) - f(b[0]) || a[1] - b[1]).map(x => x[0]); };
/* 会話の報告に付いたファイル [分, 番号, 名前]。報告が増えたときだけ数え直す */
/* いちばん新しい返事。止まった知らせ (3 つめに印がある物) は返事に数えない */
const honRep = s => s?.rep.findLast(y => !y[2])?.[1];
const kaiwaFairu = s => { if (s._n !== s.rep.length) { const a = new Set(); s._n = s.rep.length; s._f = []; s.rep.forEach(([t, w]) => fairuOf(w).forEach(([i, n]) => { if (!a.has(i)) { a.add(i); s._f.push([t, i, n]); } })); } return s._f; };

/* ---------- 席の様子 ---------- */
const TOMARI = 600;                                                    // これだけ何も動かなければ「動きが無い」と出す (秒)
/* sagyou = いま作業している。ugoki は、止めて 1 時間以内の物も含む (続きを頼みやすいように、左に残してある) */
const sagyou = z => z.st === 'ugo' || z.st === 'mat', ugoki = z => sagyou(z) || (z.st === 'tome' && imaS() - z.s < 3600), matsuS = z => ['toi', 'kaku', 'mon', 'hou', 'kire'].includes(z.st) && !z.mita;
/* JOU = ターミナルに出ている様子。会話 → ['a' 圧縮中 か 'k' 考え中, 始まりの秒]。記録は、考えている間も圧縮している間も増えないので、ここで見分ける */
let JOU = {};
const shizuka = z => z.st === 'ugo' && !!z.kan && !z.hai?.length && !JOU[z.id] && imaS() - z.s > TOMARI;
/* その成果物の会話。返事は、ここに届く */
const kaiwaOf = k => { const c = KUSARI[k] || [], y = c.findLast(e => e[0] === 'y' && SK[e[3]]), v = c.findLast(e => e[0] === 'v' && SK[e[4]]); return y && (!v || y[1] >= v[1] - 5) ? y[3] : v ? v[4] : y ? y[3] : ''; };
/* 席が作っている成果物。木の中で、この会話の言葉がいちばん新しく付いている物 */
const itemOf = id => { let r = '', m = -1; for (const [k, c] of Object.entries(KUSARI)) { if (!I[k] || ['done', 'yame'].includes(I[k].st)) continue; const e = c.findLast(e => (e[0] === 'y' ? e[3] : e[4]) === id); if (e && e[1] > m) { m = e[1]; r = k; } } return r; };
/* 木をまとめたあとに、その会話で本人が何か言った物は、もう答えた物として「あなたの番」から外す */
const KOTAE = new Map(JSON.parse(localStorage.getItem('kotae') || '[]').filter(([, t]) => Date.now() - t < 864e5 * 14));
const kotaeta = k => { const s = SK[kaiwaOf(k)]; return !!s && s.say.some(x => x[0] > KIT + .5) || KOTAE.has(k); };
const kotaeru0 = (k, on) => { on ? KOTAE.set(k, Date.now()) : KOTAE.delete(k); try { localStorage.setItem('kotae', JSON.stringify([...KOTAE])); } catch { /* 残せなくても、開いている間は外れる */ } };
/* 送っている途中の物 (「あなたの番」の番号 → [送った秒, そのときの報告の時刻])。席が動き出すか、新しい報告が出るまで、並びから外しておく */
const okuChuu = k => [...OKUTTERU.values()].some(x => x.k === k || x.keys?.includes(k));      // まだ送っている途中か (k = 会話か、並びの番号)
const OKURI = new Map(), okuriOwari = () => OKURI.forEach(([t, at], k) => { const z = k.startsWith('s-') && SK_.get(k.slice(2)); if (z?.st === 'ugo' || (z?.at && z.at !== at) || (imaS() - t > 60 && !okuChuu(k) && !okuIku(k.slice(2)))) OKURI.delete(k); });
/* 木をまとめたあとの分。その会話で言った言葉と、ファイルの付いた報告を、版として足す */
const midashi = w => { const l = zi(w).split('\n').map(x => x.trim()).filter(x => x && !/^『|引き?継ぎ?メモ|^[|>-]/.test(x)); const b = l.slice(0, 3).flatMap(x => x.split(/(?<=。)/)).map(x => x.trim()).filter(Boolean), s = b.find(x => x.length > 8) || b[0] || '報告'; return s.length > 44 ? s.slice(0, 43) + '…' : s; };   // 「直した。」のように短い文は、次の文を使う
const kusariOf = k => { const c = KUSARI[k] || [], i = kaiwaOf(k), s = SK[i]; if (!s || itemOf(i) !== k) return c;
  const a = s.say.filter(x => x[0] > KIT + .5).map(x => ['y', x[0], x[1], i, '聞いた', x[3], '']), r = s.rep.filter(x => x[0] > KIT + .5 && !x[2]); r.forEach(([t, w], n) => { const f = mieruJun(fairuOf(w))[0]; if (f || n === r.length - 1) a.push(['v', t, midashi(w), f ? ['f', ...f] : ['b', w], i]); });
  return a.length ? [...c, ...a.sort((x, y) => x[1] - y[1])] : c; };
const hanKazu = k => kusariOf(k).filter(e => e[0] === 'v').length;

/* ---------- 送ったあと ----------
   「あなたの番」から送っても、会話は開いたままにする。カードは「稼働中」へ移り、選んだ印もそこへ付いていく。報告が届くと、また「あなたの番」に戻る
   OKUK = 送って、まだ開いている物。OKUBUN = この端末で送った文。会話の記録に出るまで、いちばん下に出しておく (会話 → {w, n:送る前の指示の数, t, ban})
   MITO = サーバーが持つ、送った文の控え (mitodoke.py)。st = iku (送っている途中)・todoita (届いて、まだ読まれていない)・dame (届かなかった)。どの端末にも同じ物が届くので、別の端末やあとから開いた画面でも、届いていないと分かる
   MIS = 届かなかったのを、この端末でもう見た番号 (会話の中に見えたか、知らせを閉じた)。MIX = この端末の欄に戻した文 (番号 → {i:会話, mk, x}) */
let OKUK = '', MITO = [], MIJ = '[]'; const OKUBUN = new Map(), MIX = new Map(), MIS = new Set(JSON.parse(localStorage.getItem('mis') || '[]')), okuK = k => !!k && k === OKUK, okuri = i => OKURI.has('s-' + i);
const okuIku = i => [...OKUTTERU.values()].some(x => x.k === i) || MITO.some(x => x.s === i && x.st === 'iku'), okuW = i => okuIku(i) ? '送っている' : '届いた。動き出すのを待っている';
const miSumi = b => { if (MIS.has(b)) return; MIS.add(b); try { localStorage.setItem('mis', JSON.stringify([...MIS].slice(-200))); } catch { /* 残せなくても、開いている間は 1 回だけになる */ } };
/* 送った文の下に出す様子。b = 頼みの番号 */
function okuJi(b){
  const x = MITO.find(y => y.ban === b), [i, o] = x ? [x.s] : [...OKUBUN].find(([, y]) => y.ban === b) || [], z = SK_.get(i); if (!x && !o) return ''; const s = x ? imaS() - x.t : (Date.now() - o.t) / 1000, byou = n => n < 3 ? '' : ' ' + arai(n);
  if (x ? x.st === 'iku' : OKUTTERU.has(b)) return `${z ? '送っている' : '会話を開き直している'}${byou(s)}${x?.wa ? '。' + x.wa : ''}`;
  if (z && sagyou(z) && z.h < (x ? x.t : o.t / 1000 + ZURE)) return '届いた。いまの作業の区切りで読まれる'; const m = x ? imaS() - x.t2 : 0; return m < 4 ? '届いた' : `届いた。動き出すのを待っている${byou(m)}`;
}
/* 会話の中で見えている失敗は、同じ物を知らせに出さない。この端末で送った文の知らせ (書きかけを消すボタンなどが付く) が出ている間は、会話の側の理由を隠す */
function okuKaku(){
  $$('.okl').forEach(e => irekae(e, okubunHtml(e.dataset.okl))); $$('[data-oku]').forEach(e => { const w = okuJi(e.dataset.oku); if (e.textContent !== w) e.textContent = w; }); let k = 0;
  $$('[data-mio]').forEach(e => { const b = e.dataset.mio, n = NOTES.find(x => x.mi === b), t = e.closest('.me'), y = t.getBoundingClientRect(); if (y.height && y.top < innerHeight - 120 && y.bottom > 0 && !document.hidden) { miSumi(b); if (n?.yoso) { noteKesu(x => x === n); k = 1; } } t.classList.toggle('riyuu0', !!n && !n.yoso); }); if (miShira() || k) drawNote();
}
/* 届かなかった文を知らせる。見るか閉じるまで、ほかの知らせに押し出されても、空いたらまた出す (できなかった知らせは、一度に 3 つまで。gamen.js の S.note) */
function miShira(){
  let k = 0; if (!MODOTTA) return k;      // 開き直した直後は、欄に文が戻ってから知らせる (okuru.js の shitaModosu)
  for (const x of MITO) { if (x.st !== 'dame' || MIS.has(x.ban) || OKUTTERU.has(x.ban) || NOTES.some(n => n.mi === x.ban)) continue; if (NOTES.filter(n => n.dame && !n.l).length > 2) break; k = 1; const na = `「${esc(SK_.get(x.s)?.t || SK[x.s]?.t || x.n)}」`;
    S.note = {w:x.s ? `${na}に${x.waka ? '届いたかが分からない' : '届かなかった'}。${esc(x.wa)}` : `${na}のセッションを${x.waka ? '始められたかが分からない' : '始められなかった'}。${esc(x.wa)}`, dame:1, k:x.s || 'new', mi:x.ban, yoso:1, ...(x.s ? {miru:(SK_.has(x.s) ? 'seki/' : 'kaiwa/') + x.s} : {suru:['もう一度頼む', () => miOkuru(x.ban)]})}; }
  return k;
}
const miHtml = x => { const n = [...x.w.matchAll(HARI)].length, w = x.w.replace(HARI, '').trim(), e = n ? `<small>画像 ${n} 枚</small>` : ''; return x.st !== 'dame' ? `<div class="me oku">${e}<p>${esc(w)}</p><time data-oku="${x.ban}"></time></div>`
  : `<div class="me oku todokazu">${e}<p>${esc(w)}</p><p class="mid">${IC.chuui}<span><b>${x.waka ? '届いたかが分からない' : '届いていない'}</b><span class="riyuu">。${esc(x.wa)}</span></span></p><p class="mib"><button class="bt" data-mio="${x.ban}">もう一度送る</button><button class="bt" data-mik="${x.ban}">消す</button></p></div>`; };
function okubunHtml(i){
  const say = SK[i]?.say || [], n = say.length, tsume = s => s.replace(/\s+/g, ''), o = OKUBUN.get(i), l = MITO.filter(x => x.s === i && !(x.st === 'todoita' && say.slice(x.kazu).some(y => tsume(y[1]).includes(tsume(x.w))))); if (o && (n > o.n || (o.mita && !MITO.some(x => x.ban === o.ban)) || (Date.now() - o.t > 180000 && !okuIku(i)))) OKUBUN.delete(i);
  const p = OKUBUN.get(i), ji = () => `<div class="me oku">${p.m ? `<small>画像 ${p.m} 枚</small>` : ''}<p>${esc(p.w)}</p><time data-oku="${p.ban}"></time></div>`; return l.map(x => x.ban === p?.ban && x.st !== 'dame' ? ji() : miHtml(x)).join('') + (p && !l.some(x => x.ban === p.ban) ? ji() : '');
}
/* 失敗の知らせを消し、欄に戻した文も、書き直していなければ取り除く */
const miHazusu = b => { noteKesu(n => n.mi === b); const y = MIX.get(b); if (y) { MIX.delete(b); kakiNuku(y.mk, y.x); } };
/* 控えが届いた。変わったら true */
function miIre(l){
  const j = JSON.stringify(l); if (j === MIJ) return false; MIJ = j; const mae = MITO, ari = new Set(l.map(x => x.ban)); MITO = l; OKUBUN.forEach(o => { if (ari.has(o.ban)) o.mita = 1; });
  for (const x of mae) if (!ari.has(x.ban)) miHazusu(x.ban);      // ほかの端末で送り直したか、届いていたと分かった
  drawNote(); okuKaku(); return true;
}

/* ---------- あなたの番の並び ---------- */
/* 触っている間 (最後に触ってから 3 分)・書きかけがある間・大きく見ている間・動画を流している間は、見ている物を勝手に入れ替えない */
let SAWATTA = 0; const miteru = k => { const r = R(); return (r.a === k || r.b === k || (r.v === 'seki' && 's-' + r.a === k)) && (Date.now() - SAWATTA < 180000 || !!$('#bun').value.trim() || $('#zoom').open || !!NAO || $$('#naka video,#naka audio').some(v => !v.paused)); };
/* 開いている席の質問と報告が先。木の物は、期日の近い順。席の報告が木より前なら、木の方で見せる (同じ事を 2 回出さない) */
function junKumu(){
  const mae = JUN.join(), l = []; okuriOwari();
  for (const z of [...SK_.values(), ...nokoL()]) {
    const k = 's-' + z.id; if (!matsuS(z)) { if ((R().v === 'seki' && R().a === z.id) || okuK(k)) { I[k] = imaKoto(z); continue; } if (I[k] && miteru(k) && !z.mita && !OKURI.has(k)) { I[k].mata = 1; l.push(k); } else delete I[k]; continue; }
    I[k] = {id:k, seki:z.id, g:z.g || 'cho', name:z.t, st:'you', q:z.q || '', at:mi(z.at), st0:z.st, when:'', steps:[]};
    if (OKURI.has(k) || (mi(z.at) <= KIT && !['toi', 'kaku', 'kire'].includes(z.st) && Object.keys(KUSARI).some(i => I[i]?.st === 'you' && !kotaeta(i) && kaiwaOf(i) === z.id))) continue;
    l.push(k);
  }
  const s = k => shouS(k) ? -1 : ({toi:0, kaku:0, mon:1, kire:2, hou:3}[I[k].st0]); l.sort((a, b) => s(a) - s(b) || I[b].at - I[a].at);
  /* 同じ用件が、席の新しい報告として上に出ているときは、木の方を重ねて出さない */
  const m = Object.keys(KUSARI).filter(k => I[k].st === 'you' && !TOJIG.some(g => g.id === I[k].g) && !OKURI.has(k) && !KOTAE.has(k) && (miteru(k) || (!kotaeta(k) && !(l.includes('s-' + kaiwaOf(k)) && SK_.get(kaiwaOf(k))?.st !== 'kire' && itemOf(kaiwaOf(k)) === k)))), t = k => { const x = kigen(I[k].when); return x < Infinity ? x : 1e6 - (KUSARI[k].at(-1)?.[1] || 0); };
  JUN.length = 0; JUN.push(...l, ...m.sort((a, b) => t(a) - t(b))); okukMiru(l); return mae !== JUN.join();
}
/* 送った物を、まだ開いているか。報告が届いて「あなたの番」に戻ったら、そこで終わり */
function okukMiru(l){
  if (!OKUK) return; const i = kaiwaNo(OKUK), s = 's-' + i, r = R(); if (r.v !== 'ban' || r.a !== OKUK || JUN.includes(OKUK)) { OKUK = ''; return; }
  if (OKUK !== s && l.includes(s)) { const m = 'seki:' + OKUK; if (MK === m && !kakiAru(SHITA['seki:' + i])) { delete SHITA[m]; MK = 'seki:' + i; } OKUK = ''; history.replaceState(null, '', '#ban/' + s); return; }      // 成果物から送った物の報告は、会話の方に届く
  if (OKUK === s && !SK_.has(i)) { if (SK[i]) I[s] = owaKoto(SK[i]); else OKUK = ''; }
}
/* サーバーから届いた分を足す。何が変わったかを返す */
let SVER = 0;                                                         // mycmux の外のセッションの版
function ireru(o){
  const r = {seki:[], owari:[], kaiwa:[], jun:false, hajimari:[]}; ZURE = o.now - Date.now() / 1000; r.mi = !!o.mi && miIre(o.mi); if (o.jou) JOU = o.jou; const sh = shouIre(o.shou, o.shoun); if (o.jun) JUNM = o.jun; if (o.teian) { teianIre(o.teian); r.teian = true; } if (o.dekita) { EVER = o.e; eDekita(o.dekita); }
  if (o.sv) SVER = o.sv; if (!o.jun && !sh) { VER = o.v; r.jun = junKumu(); const n = SE.length, l = SE.filter(z => ugoki(z) || okuri(z.id)); if (l.length < n) { SE.length = 0; SE.push(...l); r.retsu = true; } return r; }
  r.shou = sh; VER = o.v; if (o.jun) AYA = o.aya || '';
  (o.kaiwa || []).forEach(s => { kaiwaIre(s); r.kaiwa.push(s.id); });
  if (o.noko) { TOJIQ.clear(); o.noko.forEach(z => TOJIQ.set(z.id, {...z, toji:1})); }
  Object.entries(o.rep || {}).forEach(([k, [n, l, teisei]]) => { const s = SK[k]; if (!s) return; if (!REPOK) OKURE.push([k, n, l, teisei]); if (!REPOK && !s.rep.length) s.rep = l; else repTasu(k, n, l, teisei); });
  const mae = new Map([...SK_].map(([k, z]) => [k, ugoki(z)]));
  (o.seki || []).forEach(z => { if (Date.now() - (TOJITA.get(z.id) || 0) < 8000) return; z.item = ''; SK_.set(z.id, z); r.seki.push(z.id); (z.fs || []).forEach(([i]) => fvKawatta(i, z.at)); });
  shouKasaneru(); [...SK_.keys()].forEach(k => { if (!JUNM.includes(k) && (TOJIQ.has(k) || !(I['s-' + k] && miteru('s-' + k)))) SK_.delete(k); });
  SK_.forEach(z => { z.item = itemOf(z.id); if (mae.get(z.id) && !ugoki(z)) r.owari.push(z.id); if (ugoki(z) && mae.get(z.id) === false) r.hajimari.push(z.id); });
  okuriOwari(); const jun = JUNM.map(i => SK_.get(i)).filter(z => z && (ugoki(z) || okuri(z.id))), a = SE.map(z => z.id).join();
  /* 左の並びは、動き出した順に固定する。描き直すたびに順が入れ替わると、目で追えなくなる */
  kariOwari(); const mo = new Map(SE.map((z, n) => [z.id, n])); jun.forEach(z => { if (!mo.has(z.id)) mo.set(z.id, hajimeNo(z)); }); jun.sort((x, y) => mo.get(x.id) - mo.get(y.id) || y.h - x.h); SE.length = 0; SE.push(...jun);
  r.retsu = a !== SE.map(z => z.id).join(); r.jun = junKumu(); return r;
}
