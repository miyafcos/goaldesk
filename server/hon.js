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
  for (const x of mae) if (!ari.has(x.ban)) { NBYAME.delete(x.ban); miHazusu(x.ban); }      // ほかの端末で送り直したか、届いていたと分かった
  drawNote(); okuKaku(); return true;
}

/* ---------- あなたの番の並び ---------- */
/* 触っている間 (最後に触ってから 3 分)・書きかけがある間・大きく見ている間・動画を流している間は、見ている物を勝手に入れ替えない */
let SAWATTA = 0; const miteru = k => { const r = R(); return (r.a === k || r.b === k || (r.v === 'seki' && 's-' + r.a === k)) && (Date.now() - SAWATTA < 180000 || !!$('#bun').value.trim() || $('#zoom').open || !!NAO || $$('#naka video,#naka audio').some(v => !v.paused)); };
/* 開いている席の質問と報告が先。木の物は、期日の近い順。席の報告が木より前なら、木の方で見せる (同じ事を 2 回出さない) */
function junKumu(seiri = true){
  if (seiri) okuriOwari();
  const mae = JUN.join(), l = [];
  for (const z of [...SK_.values(), ...nokoL()]) {
    const k = 's-' + z.id; if (!matsuS(z) && !(PINS.has(z.id) && !ugoki(z))) { if ((R().v === 'seki' && R().a === z.id) || okuK(k)) { I[k] = imaKoto(z); continue; } if (I[k] && miteru(k) && !z.mita && !OKURI.has(k)) { I[k].mata = 1; l.push(k); } else delete I[k]; continue; }
    I[k] = {id:k, seki:z.id, g:z.g || 'cho', name:z.t, st:'you', q:z.q || '', at:mi(z.at || z.s || 0), st0:z.st, when:'', steps:[]};
    if (OKURI.has(k) || (mi(z.at) <= KIT && !['toi', 'kaku', 'kire'].includes(z.st) && Object.keys(KUSARI).some(i => I[i]?.st === 'you' && !kotaeta(i) && kaiwaOf(i) === z.id))) continue;
    l.push(k);
  }
  // PC は「何分前」と同じ時刻の新しい順。質問から報告に移った行にも以前の分類を持ち越さない。
  const s = k => shouS(k) ? -1 : ({toi:0, kaku:0, mon:1, kire:2, hou:3}[I[k].st0] ?? 4);
  l.sort((a, b) => (IP ? s(a) - s(b) : 0) || I[b].at - I[a].at);
  /* 同じ用件が、席の新しい報告として上に出ているときは、木の方を重ねて出さない */
  const m = Object.keys(KUSARI).filter(k => I[k].st === 'you' && !TOJIG.some(g => g.id === I[k].g) && !OKURI.has(k) && !KOTAE.has(k) && (miteru(k) || (!kotaeta(k) && !(l.includes('s-' + kaiwaOf(k)) && SK_.get(kaiwaOf(k))?.st !== 'kire' && itemOf(kaiwaOf(k)) === k)))), t = k => { const x = kigen(I[k].when); return x < Infinity ? x : 1e6 - (KUSARI[k].at(-1)?.[1] || 0); };
  const keys = l.concat(m.sort((a, b) => t(a) - t(b)));
  JUN.length = 0;
  if (IP) JUN.push(...keys);
  else {
    // 画面と同じ見出し順で「次の 1 件」へ進む。未固定の会話は時刻順、期限のある物は期限順を保つ。
    const pin = k => hnPinJun(I[k].seki || kaiwaOf(k));
    for (const [, rows] of yrKumi(keys)) {
      if (PINS.size) rows.sort((a, b) => pin(b) - pin(a));
      JUN.push(...rows);
    }
  }
  okukMiru(l); return mae !== JUN.join();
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
  // 送信待ちの終了と配達失敗を反映してから、同じ状態で両方の一覧を作る。
  function ichiran(rows){
    okuriOwari();
    r.retsu = nbNarabe(rows.filter(z => z && (ugoki(z) || okuri(z.id))));
    r.jun = junKumu(false);
    return r;
  }
  if (o.sv) SVER = o.sv;
  if (!o.jun && !sh && !o.kaiwa?.length && !o.seki?.length) { VER = o.v; return ichiran(SE); }
  r.shou = sh; VER = o.v; if (o.jun) AYA = o.aya || '';
  (o.kaiwa || []).forEach(s => { kaiwaIre(s); r.kaiwa.push(s.id); });
  if (o.noko) { TOJIQ.clear(); o.noko.forEach(z => TOJIQ.set(z.id, {...z, toji:1})); }
  Object.entries(o.rep || {}).forEach(([k, [n, l, teisei]]) => { const s = SK[k]; if (!s) return; if (!REPOK) OKURE.push([k, n, l, teisei]); if (!REPOK && !s.rep.length) s.rep = l; else repTasu(k, n, l, teisei); });
  const mae = new Map([...SK_].map(([k, z]) => [k, ugoki(z)]));
  (o.seki || []).forEach(z => { if (Date.now() - (TOJITA.get(z.id) || 0) < 8000) return; z.item = ''; SK_.set(z.id, z); r.seki.push(z.id); (z.fs || []).forEach(([i]) => fvKawatta(i, z.at)); });
  shouKasaneru(); [...SK_.keys()].forEach(k => { if (!JUNM.includes(k) && (TOJIQ.has(k) || !(I['s-' + k] && miteru('s-' + k)))) SK_.delete(k); });
  SK_.forEach(z => { z.item = itemOf(z.id); if (mae.get(z.id) && !ugoki(z)) r.owari.push(z.id); if (ugoki(z) && mae.get(z.id) === false) r.hajimari.push(z.id); });
  kariOwari();
  return ichiran(JUNM.map(i => SK_.get(i)));
}

/* ---------- 左の欄の並び。ゴールごとに分け、本人が最後に話しかけた順に、新しい物を上にする。ゴールどうしも、ゴールの中も同じ ---------- */
/* ほかのセッションが送ってきた連絡。会話の記録では、本人の言葉と同じ形で届く */
const NB_REN = /^(?:急ぎです[。、] ?)?(?:[^\n]{0,80}?(?:席|会話|母艦|セッション)[ (（]*(?:会話 ?)?[0-9a-f]{8}(?![0-9a-f])(?: ?(?:[)）]|[(（][^)）\n]{0,40}[)）])? ?から(?:$|[)）】\]。、・:：]|です|送っています|追補|の続き|[^。\s]{1,12}の(?:席へ|相談)|の?(?:連絡|相談|返事|知らせ|頼み|引き渡し|受け渡し)(?=$|[。・:：、\s]|です))| の問いの画面(?:への自由記入|で[^。\n]{1,24}(?:選んだ|答えた)))|[^\n。]{0,40}?(?:席|母艦|セッション|」のタブ)(?: ?[(（][^)）\n]{0,40}[)）])? ?から(?:$|[\s。、・:：]|\d* ?件|です|の?(?:連絡|相談|知らせ|お知らせ|自動の知らせ|引き継ぎ|引き渡し|受け渡し|取り次ぎ|頼み|依頼|返事|伝言)(?=$|[。・:：、\s]|です))|[^\n]{0,90}?本人の(?:指示|依頼|答え|発言|言葉)(?:で|です|を足|では|の取り次ぎ| ?[(（「])|[^\n]{0,30}からの自動の知らせ|母艦です。)/;
/* 時刻はサーバーの秒。送信中は送信時刻と文を組にして、同じ文の記録が遅れても順を保つ。 */
const NBS = new Map(), NBW = new Map(), NBK = new WeakMap(), NBYAME = new Set();
let NBT = new Map(), NBL = [], nbYoyaku = null;
// 名前だけの skill も、新しく頼んだ会話の最初の言葉なら記録に残る。
const nbTaisho = (w, saisho = false) => !NB_REN.test((w || '').trim()) &&
  !/^\s*[/／](?:compact|model|effort)(?:\s|$)/i.test(w || '') && (saisho || !/^\s*[/／][a-z][\w:-]*\s*$/i.test(w || ''));
const nbBun = (o, w) => o.waza ? ('/' + o.waza + ' ' + (o.w ?? w)).trim() : o.w ?? w;
function nbKiroku(s){
  if (!s) return null;
  const m = NBK.get(s);
  const ns = s.say?.length || 0, nk = s.kota?.length || 0;
  if (m && m.say === s.say && m.kota === s.kota && m.ns === ns && m.nk === nk && m.base === BASE) return m;
  const a = {say:s.say, kota:s.kota, ns, nk, base:BASE, t:0};
  // 遅れて追加された記録が末尾にあるとは限らない。
  s.say?.forEach(([t, w], i) => {
    const at = BASE + t * 60;
    if (at >= a.t && nbTaisho(w, i === 0)) { a.t = at; a.w = w; }
  });
  s.kota?.forEach(([t]) => {
    const at = BASE + t * 60;
    if (at >= a.t) { a.t = at; a.w = null; }
  });
  NBK.set(s, a);
  return a;
}
// mitodoke.py の tsumeru・onaji と同じく、空白と記号の全角・半角をそろえる。
// 短い文は行単位で比べる。長い文は一緒に記録された別の文や、末尾の切れた記録にも対応する。
const nbTsume = w => w.replace(/[\s\x1c-\x1f\x85]+/g, '').replace(/！/g, '!').replace(/？/g, '?').replace(/／/g, '/');
const nbGyou = w => w.replace(/^\s*([/／][a-z][\p{L}\p{N}_:-]*)[ \u3000]+/u, '$1\n')
  .split(/[\r\n\v\f\x1c-\x1e\x85\u2028\u2029]/).map(nbTsume).filter(Boolean);
function nbOnaji(w, y){
  const t = nbTsume(w), u = nbTsume(y);
  if (!t || t === u) return !!t;
  const atama = [...t.slice(0, 40)].slice(0, 20);
  if (atama.length === 20 && u.includes(t)) return true;
  const a = nbGyou(w), b = nbGyou(y);
  if (b.some((_, i) => a.every((s, j) => b[i + j] === s))) return true;
  // 閉じた会話への答えは、画面で選んだ文に質問を添えて記録する。
  if (/^「[\s\S]*?」の答え[:：]/.test(y) && t === nbTsume(y.replace(/^「[\s\S]*?」の答え[:：]/, ''))) return true;
  const n = atama.length === 20 && y.length > 550 && [...y].length > 550 ? u.indexOf(atama.join('')) : -1;
  return n >= 0 && t.startsWith(u.slice(n));
}
const nbAtaru = (x, k) => k.w == null ? x.kota : !!x.w && nbOnaji(x.w, k.w);
// 一つの記録に対応する控えは一つ。記録を時刻順に照合し、同文のうち先に送った分から除く。
// 記録の丸めは 6 秒。送信前からあった記録と、3 分以上後の同文は照合しない。
function nbShougou(sent, k){
  const mada = new Set(sent), rows = [];
  if (!sent.length || !k) return {mada, t:k?.t || 0};
  const first = sent[0].t - 6;
  if (k.t < first) return {mada, t:k.t};
  const add = (sec, w, i) => { if (sec >= first) rows.push({t:sec, w, i}); };
  k.say?.forEach(([t, w], i) => { if (BASE + t * 60 >= first && nbTaisho(w, i === 0)) add(BASE + t * 60, w, i); });
  k.kota?.forEach(([t], i) => add(BASE + t * 60, null, i));
  if (!k.say && !k.kota) add(k.t, k.w, 0);
  // 送信時点で既にあった記録は、丸めで時刻が先に見えても後続の発言ではない。
  const last = sent[sent.length - 1];
  let t = 0;
  for (const r of rows.sort((a, b) => a.t - b.t)) {
    let match;
    for (const x of mada) {
      if (r.t < x.t - 6) break;
      if (r.i < (r.w == null ? x.nk : x.ns) || r.t >= x.t + 180) continue;
      if (nbAtaru(x, r) || (!x.w && r.w != null)) { match = x; break; }
    }
    if (match) mada.delete(match);
    else if (r.i >= ((r.w == null ? last.nk : last.ns) ?? 0)) t = r.t;
  }
  return {mada, t};
}
function nbOkuri(a){
  const l = [];
  for (let x = a; x; x = x.mae) if (!x.dame) l.push(x);
  return l.reverse();
}
function nbToki(a, k, sent){
  if (!a) return k?.t || 0;
  if (!k || k.t <= a.t) return a.t;
  if (k.t >= a.t + 180) return k.t;
  return Math.max(a.t, nbShougou(sent || nbOkuri(a), k).t);
}
function nbOkutta(id, w, t, kota = false, hajime = false){
  const mae = NBW.get(id), k = nbKiroku(SK[id]);
  // 取り消し用に直前の送信は残す。既に照合が終わった分や古い控えは連結から外す。
  if (mae) mae.deta = !nbShougou(nbOkuri(mae), k).mada.size;
  if (mae && (mae.deta || t >= mae.t + 180)) {
    delete mae.mae;
    delete mae.oku;
  }
  const x = {w, t, kota, mae, ns:hajime ? 0 : k?.ns || 0, nk:hajime ? 0 : k?.nk || 0};
  NBS.set(id, t); NBW.set(id, x);
  return x;
}
// 送る前の記録を残す。後から送った文があれば、その文の時刻は取り消さない。
function nbModosu(id, x, ban, keys){
  if (ban) {
    // 停止より先に取得を始めた控えが遅れて届いても、元に戻した順を保つ。取得の上限は 20 秒。
    NBYAME.add(ban);
    // 一覧に残る番号は miIre で消滅を確認するまで除く。
    setTimeout(() => { if (!MITO.some(x => x.ban === ban)) NBYAME.delete(ban); }, 30000);
  }
  let a = x?.mae;
  if (x) {
    x.dame = true;
    if (NBW.get(id) !== x) return false;
    while (a?.dame) a = a.mae;
    if (a) { NBW.set(id, a); NBS.set(id, a.t); }
    else { NBW.delete(id); NBS.delete(id); }
  }
  const ob = OKUBUN.get(id);
  if (ban && ob && ob.ban !== ban) return false;
  if (nbYoyaku?.id === id) nbYoyaku = null;
  OKUBUN.delete(id);
  (keys || ob?.keys || ['s-' + id]).forEach(k => OKURI.delete(k));
  // 先の送信がまだ動き出す前なら、その送信待ちの行も戻す。
  if (a?.oku) {
    const {bun, stamp} = a.oku;
    delete a.oku;
    if ((imaS() - stamp[0] < 60 || OKUTTERU.has(bun.ban)) && (SK[id]?.say?.length || 0) <= bun.n) {
      OKUBUN.set(id, bun);
      bun.keys.forEach(k => OKURI.set(k, stamp));
    }
  }
  return true;
}
const nbMada = x => x.s && x.st !== 'dame' && !NBYAME.has(x.ban) && nbTaisho(x.w);
// 会話の記録より新しい頼みだけを返す。同じ送信の控えが端末とサーバーにあれば端末の文を使う。
function nbSouShin(id){
  const l = nbOkuri(NBW.get(id));
  const bans = new Set(l.map(x => x.ban).filter(Boolean));
  for (const x of MITO) if (x.s === id && !bans.has(x.ban) && nbMada(x)) l.push(x);
  return l.sort((a, b) => a.t - b.t);
}
function nbIrai(id){
  const {mada, t} = nbShougou(nbSouShin(id), nbKiroku(SK[id]));
  return [...mada].reverse().filter(x => x.t >= t && !x.deta).map(x => x.iri ?? x.w).filter(Boolean);
}
const nbG = (g, id) => {
  const h = HAJIMETA.get(id);
  if (g && h) h.gMita = true;
  const a = g || (!h?.gMita && h?.g) || '', x = SAKI[a] || a;
  return NARABI[x] && GN[x] && !GN[x].log ? x : '';
};
const nbKazu = l => l.filter(z => !shizuka(z) && z.st !== 'tome').length;
const nbId = (a, b) => a === b ? 0 : a < b ? -1 : 1;
const nbKey = y => y.z ? y.z.id : 'kari-' + y.x.t;
const nbJun = () => JSON.stringify(NBL.map(x => [x.g, x.l.map(y => [nbKey(y), !!y.oya])]));
/* ゴールの時刻には閉じた会話も含める。記録の時刻は丸めてあるので、同時刻は端末や更新履歴に依存しない ID 順。 */
function nbNarabe(l = SE.slice()){
  const mae = nbJun(), oku = new Map(), toki = new Map(), gt = new Map(), groups = new Map();
  // 送信の応答のあとで、配達の失敗が控えに出ることもある。
  let dame = false;
  for (const x of MITO) {
    if (!x.s || !x.ban || x.st !== 'dame') continue;
    let a = NBW.get(x.s);
    while (a && a.ban !== x.ban) a = a.mae;
    if (!a || a.dame || OKUTTERU.has(x.ban)) continue;
    if (nbModosu(x.s, a, x.ban)) l = l.filter(z => z.id !== x.s || ugoki(z) || okuri(z.id));
    dame = true;
  }
  NBS.forEach((t, id) => oku.set(id, NBW.get(id)?.t === t ? NBW.get(id) : {t}));
  for (const x of MITO) {
    if (!nbMada(x) || (oku.get(x.s)?.t || 0) >= x.t) continue;
    let a = NBW.get(x.s);
    while (a && (!x.ban || a.ban !== x.ban)) a = a.mae;
    if (!a) oku.set(x.s, x);
  }
  const time = id => {
    if (!toki.has(id)) toki.set(id, nbToki(oku.get(id), nbKiroku(SK[id]), oku.has(id) && MITO.length ? nbSouShin(id) : null));
    return toki.get(id);
  };
  const ue = (g, t) => gt.set(g, Math.max(gt.get(g) || 0, t));
  const tasu = (g, y) => {
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g).push(y); ue(g, y.t);
  };
  // 親子関係が循環していても、必ず 1 本は表示する。
  const rows = new Map(l.map(z => [z.id, z])), oya = new Map(), kumi = new Map();
  rows.forEach(z => z.ag?.forEach(a => {
    if (a.se && rows.has(a.se) && a.se !== z.id && (!oya.has(a.se) || z.id < oya.get(a.se))) oya.set(a.se, z.id);
  }));
  rows.forEach(z => {
    let root = z.id;
    const path = [];
    while (oya.has(root)) {
      const at = path.indexOf(root);
      if (at !== -1) { root = path.slice(at).sort()[0]; break; }
      path.push(root); root = oya.get(root);
    }
    if (!kumi.has(root)) kumi.set(root, []);
    if (z.id !== root) kumi.get(root).push(z);
  });
  // 子の最初の言葉は親が渡した指示。別のゴールに付いた子や、親の一覧に残る終了済みの子も除く。
  const koId = new Set(oya.keys());
  SK_.forEach(z => z.ag?.forEach(a => {
    if (a.se && a.se !== z.id && !rows.has(a.se)) koId.add(a.se);
  }));
  SEKI.forEach(s => {
    if (!koId.has(s.id)) ue(nbG(SK_.get(s.id)?.g ?? s.g, s.id), time(s.id));
  });
  kumi.forEach((ko, id) => {
    const z = rows.get(id), t = time(id);
    ko.sort((a, b) => time(b.id) - time(a.id) || nbId(a.id, b.id));
    tasu(nbG(z.g, id), {z, ko, t});
  });
  KARI.forEach(x => tasu(nbG(x.g), {x, t:x.at ?? x.t + ZURE}));
  NBT = toki;
  // 「話しかけた順」では、見出しの無い 1 つのまとまり (g が null) にする。
  NBL = (nbEra('narabi') === 'hira' && groups.size ? [[null, [...groups.values()].flat()]] : [...groups]).map(([g, a]) => {
    // 見出しの順は変えず、同じゴール内だけで最後にピンを付けた会話を先頭にする。
    a.sort((x, y) => hnPinJun(y.z?.id) - hnPinJun(x.z?.id) || y.t - x.t || nbId(nbKey(x), nbKey(y)));
    return {g, t:gt.get(g), l:a.flatMap(y => y.x ? [y] : [y, ...y.ko.map(z => ({z, oya:y.z.id, t:time(z.id)}))])};
  }).sort((a, b) => b.t - a.t || nbId(a.g, b.g));
  SE.length = 0;
  for (const x of NBL) for (const y of x.l) if (y.z) SE.push(y.z);
  return dame || mae !== nbJun();
}

/* 自分のゴール、着手済み、タスク番号の順に選ぶ。統合前のゴール名に含まれる数字は除く。 */
const nbTB = id => String(id).split('.').at(-1);
// 対象が残るかを調べる。未知の語があれば、以前の仕事に戻さず、今の頼みを表示する。
const NB_HENJI = 'わかった オーケー おっけー おけ 了解 りょうかい 承知 了承 承認 許可 いいね よい 良い いい ええ 大丈夫 よさそう よくなり ありがとう ありがと お任せ おまかせ あってる 思い なるほど 理解 そう やっほー おん 微妙 むり いや じゃない だめ 十分 ええよ ごめん なし いえ おお 間違い 違和感 わかり 分かり 合っ ちがう';
const NB_AISATSU = 'よろしく 宜しく すみません よろ お願い おねがい 引き続き ひきつづき';
const NB_SHIJI = 'これ それ あれ ここ そこ そっち そちら こちら じゃあ えっと 同じよう 同じ おなじ くらい 少し もっと やっぱり すぐ この その あの そのまま さっき 今 いま もう もう一度 もう一回 もっかい 一回 いちど 先に 一度 一旦 いったん 続き つづき 提案 推し 推奨 次の版 最新 きりいいところ 区切りのいいところ 前 あと おすすめ 通り とおり どおり 全部 すべて 全て ぜんぶ 両方 適宜 やり方 順番 順 感じ かんじ 方針 方向 形 一括 詳しく 詳細 短く 最速 正しく 良きよう ほか 君 きみ あなた とりあえず もうちょい やっぱ ちょっと どれ どっち どの どんな ほう また 次 どれくらい なんか なんとか 一緒 一つずつ これ以外 以外 本当 なんで やつ 真ん中 ところ こっち そういう そんなん 先 念のため はず 一番下 隣 最後 逆 半分 結局 ついで';
// 同じ活用の語幹をまとめる。漢字の直後に別の漢字が来る「入試」「直近」などには一致しない。
const NB_DOUSHI = [
  ['進め すすめ 直せ なおせ 変え かえ 見 み 見せ みせ 調べ しらべ 確かめ たしかめ 教え おしえ まとめ 触れ 入れ いれ 替え かえ 差し替え さしかえ 置き換え 上げ あげ 閉じ とじ 考え かんがえ 立て 付け つけ 載せ のせ 始め はじめ 止め とめ 続け つづけ やめ 片付け 任せ まかせ 出 壊れ でき 出来 いけ 行け 済ませ 聞かせ 忘れ 含め やれ 外せ', 'る て た よう ろ れば ず ない られ れ'],
  ['直 なお 消 け 出 だ 外 はず 足 た 通 とお 戻 もど 試 ため 流 なが 回 まわ 渡 わた 話 はな 探 さが 残 のこ', 'す し せ さ そう'],
  ['作 つく 送 おく 終わ おわ 止ま とま や 取 と かえ な かか 変わ かわ 触 助か 知 入 あ あが', 'る り れ ら っ ろう'],
  ['進 すす 頼 たの 読 よ 済', 'む み め ま ん もう'],
  ['書 か 置 お 開 ひら 動 うご 行 い 聞 き', 'く き い け か こう'],
  ['急 いそ', 'ぐ ぎ い げ が ごう'],
];
const NB_TANOMU = 'やっちゃ しなおし いれかえ 入れ替え 開きなおし そしたら どこ くだし だっ こと なっ なら いこう かくにん した する すれ すれば しよっ しよう ちゃっ ちゃい きて みて おけてる 入替 サシカエ 徹底 復活 させ せ もらえ もらっ もらい くれ くれる いただい いただけ 頂い 頂け いただき 頂き ください 下さい くださっ 下さっ し いたし 致し しと とい とっ とく とこ ておい でおい ていっ 言っ 思っ てたの てたっけ てたより いこっ';
const NB_SAGYOU = '修正 作成 さくせい 追加 変更 入力 確認 点検 調査 整理 更新 削除 作業 対応 実行 解決 採用 送信 送付 チェック 検討 用意 登録 予約 格納 投稿 公開 配信 展開 再開 続行 反映 はんえい 上書き 同梱 図解 片付け 書き込み 再起動 起動しなおし 起動し直して 記録 テスト通ったら';
const NB_SHINCHOKU = '進捗 リライト あげれてる つないだ かえってきた でてこん どうなっている 進み具合 完了 まだ いつ ごろ はいった いけとる あがっ なおっ なおり 待っ お待ち おまち まっ どう どういう意味 なぜ どない';
const NB_GOBI = 'ほしい 願い できます 欲しい 必要 ません ませ です でしょう ます まし ましょう いる て た ず たい しまう おります いらん いらない 要らなすぎる 不要 ない 違う 早く はよ かった ら ろ いって いく いて います いまし る ぽい っぽい じゃ なく くなる がち だけど っけ あり や けば くて';
const NB_JOSHI = 'を の に は と から ので まで が も へ か よ ね な で だ について かな かね って なら うえ 上 ん だけ では とも けど より';
const NB_OKIBA = 'キャビネット きゃびねっと 棚 本番 github box dropbox slack スラック line 下書き したがき 下空き dm';
const NB_NUKU = [NB_HENJI, NB_AISATSU, NB_SHIJI, NB_TANOMU, NB_SAGYOU, NB_SHINCHOKU, NB_GOBI, NB_JOSHI,
  '本番go pcを再起動 pc再起動 アプリを再起動 アプリ再起動'].join(' ').split(' ');
const nbKana = w => w.replace(/[ァ-ヶ]/g, c => String.fromCharCode(c.charCodeAt(0) - 96));
const NB_GOSAKI = new Map();
function nbGoi(w){
  if (!NB_GOSAKI.has(w[0])) NB_GOSAKI.set(w[0], []);
  NB_GOSAKI.get(w[0]).push(w);
}
NB_NUKU.forEach(nbGoi);
for (const [stems, ends] of NB_DOUSHI) for (const stem of stems.split(' ')) {
  // 一段動詞は連用形にもなる。「入れ直して」「見せて」など。
  if (ends.startsWith('る て')) nbGoi(stem);
  for (const end of ends.split(' ')) nbGoi(stem + end);
}
const NB_SAKI = NB_OKIBA.split(' ');
// 置き場だけでは除かない。「下書き見せて」は下書き自体が対象。
function nbKaruI(w, tsuzuki = false){
  if (!w || !nbTaisho(w) || /^「[\s\S]*」の答え[:：]/.test(w)) return true;
  const text = w.normalize('NFKC').toLowerCase().trim();
  const raw = text.replace(/[\p{P}\p{S}\s]/gu, '');
  const s = /^[ァ-ヶー]+$/.test(raw) && !NB_NUKU.includes(raw) ? nbKana(raw) : raw;
  if (tsuzuki && /^(?:\d+|[ぁ-ん]|っけ|すわ|てい[ぁ-ん]|るの)$/.test(s)) return true;
  // 対象を示す助詞が続く名詞や短い語は、返事や動詞に分割しない。
  if (/(?:順番|形|記録|予約|配信|送信|前|上)を./u.test(s) || /^(?:え|go|ok|おk|した|わたし)[をの]/.test(s)) return false;
  if (/(?:^|\s)試し(?:$|は|を|の)/.test(text) || /(?:(?:配信|予約|送信|記録)の|ではなく)/.test(s)) return false;
  if (/下書き[はを](?:サシカエ|差し替|やり直|見|消|直)/.test(s)) return false;
  const okiba = /(?:[上あ]げ|[入い]れ|[置お]い|[送お]く?っ|[出だ]し|格納|投稿|公開|配信|反映|展開|[作つ]く?っ|書いて|書き込み|用意|お願い|頼|たの|下書きし|とれる|おけ|[にへ]$)/.test(s);
  // 同じ位置を二度調べない。「してください」のように複数の区切り方があっても処理量は文字数に比例する。
  const pos = new Set([0]);
  const an = /^(?:案[a-z0-9]|[a-z0-9ア-エ]案?で|[a-z0-9](?=おk|ok|$))/.exec(s);
  if (an) pos.add(an[0].length);
  const modifier = /^(?:(?:昨日|今日|明日|明後日|本日|今週|来週)中?(?=に|まで|で|の|じゃ)|[一二三四五六七八九]つ目?|(?:多|少な|細か|やわらか|柔らか)(?:い|く|かった))/;
  const reply = /^(?:え|go|ok|おk|はい|りょ|うん)(?=$|[\s\p{P}\p{S}]|はい|ok|おk|了解|承知|です)/u.exec(text);
  if (reply) pos.add(reply[0].length);
  if (tsuzuki && s.startsWith('しい')) pos.add(2);
  // 返事に続けて書いた承認・指示は、助詞で対象を示す場合と区別する。
  if (/^(?:はい|おk|ok)(?:理解|承認)/.test(s)) pos.add(2);
  if (/^(?:はい|おk|ok)/.test(s)) for (const verb of NB_GOSAKI.get(s[2]) || []) {
    if (s.startsWith(verb + 'て', 2) || s.startsWith(verb + 'まし', 2)) pos.add(2 + verb.length);
  }
  if (/^(?:あ|んー|じゃ)[、,]/.test(text)) pos.add(text.search(/[、,]/));
  for (const i of pos) {
    if (i === s.length) return true;
    // 「進めてOK」「公開OK」は文末の許可。短い返事として途中の文字を除かない。
    if (i > 0 && /^(?:ok|おk)(?:です|だ|進め|$)/.test(s.slice(i, i + 5))) pos.add(i + 2);
    const m = modifier.exec(s.slice(i, i + 10));
    if (m) pos.add(i + m[0].length);
    if (i && i === s.length - 1 && 'わえあ'.includes(s[i])) return true;
    for (const w of NB_GOSAKI.get(s[i]) || []) {
      if (!s.startsWith(w, i)) continue;
      if (w === 'た' && !/[いしっんけれえせげめきみじ]/.test(s[i-1] || '') && !s.startsWith('てたら', i - 1)) continue;
      if (/^(?:出|上)$/.test(w) && /\p{Script=Han}/u.test(s[i+1] || '')) continue;
      pos.add(i + w.length);
    }
    if (okiba && s.startsWith('メール', i) && /^メールの?下書き/.test(s.slice(i, i + 8))) pos.add(i + 'メール'.length);
    if (okiba) for (const w of NB_SAKI) {
      if (!s.startsWith(w, i)) continue;
      const j = i + w.length;
      // 条件と対象の環境を明記した依頼では環境名を残す。
      if (w === '本番' && s.endsWith('たら', i)) continue;
      pos.add(j);
      if (s.startsWith('からとれるように', j)) pos.add(j + 'からとれるように'.length);
    }
  }
  return false;
}
function nbKen(z){
  const own = nbG(z.g, z.id), tasks = [];
  for (const g of TB_K()) for (const t of haG(g)) {
    if (!t.ka.includes(z.id)) continue;
    const st = tj(t);
    if (st !== 'done' && t.n) tasks.push({g, t, mada:Number(st === 'mada' || st === 'aite')});
  }
  tasks.sort((a, b) => Number(b.g === own) - Number(a.g === own) || a.mada - b.mada ||
    nbTB(b.t.id).localeCompare(nbTB(a.t.id), 'en', {numeric:true}) || nbId(a.g, b.g));
  const task = tasks[0]?.t.n, title = (z.t || '').replace(/…$/, '').trim();
  if (task && task !== z.t && task !== title) return [task, 0];
  const usable = w => nbTaisho(w) && !nbKaruI(kotobaMi(w));
  let y = nbIrai(z.id).find(usable);
  if (!y) {
    let at = -Infinity;
    const say = SK[z.id]?.say || [];
    for (let i = say.length - 1; i >= 0; i--) {
      const [t, w] = say[i];
      if (t > at && usable(w)) { at = t; y = w; }
    }
  }
  const w = kotobaMi(y || z.tano || '');
  if (!y && nbKaruI(w)) return ['', 0];
  const b = title && w.startsWith(title) ? w.slice(title.length).replace(/^[\s。、．,]+/, '') : w;
  if (!b || (b !== w && nbKaruI(b, true))) return ['', 0];
  return [marume(b === w ? b : '…' + b, 160), y ? 1 : 0];
}
