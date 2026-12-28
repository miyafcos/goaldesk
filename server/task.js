/* ---------- ゴールのタスク。だれが受け持ち、いつ何をして、何を作ったか ----------
   TK = サーバーの中身 {g:ゴール → {t, owari, tasks}, b:整理の案と始めたセッション, yomi:AI が読んでいるゴール, dame:読めなかった理由}。kinou/task.py が持つ
   TB = まとめたゴールの分も合わせた、いま出すタスク。MZ = この画面で選んでいる物 */
let TK = {g:{}, b:{}, yomi:{}, dame:{}, owatta:{}}, TKV = 0, TKYO = 0, TKP = null, TBS = '', KAKI = null;
const TB = new Map(), TBM = new Map(), BUN = new Map();
const MZ = {ake:new Set(), toji:new Set(), bk:'', tsu:false, jibun:[], shiji:{}, mo:{}, era:new Set(), erag:new Set(), eran:'', iuma:new Map(), hani:localStorage.getItem('mz-hani') || 'ugo', shibo:'', uke:false, hen:'', kaki:{}, tasu:'', matsu:new Map(), hajime:new Set(), shiboru:'', yomenu:false, maeg:'', url:''};
/* 1 回描く間だけ、同じ計算を使い回す */
const kakuAida = f => { const o = KAKI; KAKI ||= new Map(); try { return f(); } finally { KAKI = o; } };
const memo = (k, f) => { if (!KAKI) return f(); if (!KAKI.has(k)) KAKI.set(k, f()); return KAKI.get(k); };
Object.assign(IC, {
  junban: sv('<path d="M6.250 4h7.500M6.250 8h7.500M6.250 12h7.500"/><path d="M2.250 3.250l1-.5v2.750M2.250 10.750h1.500l-1.500 2.500h1.500"/><circle cx="3" cy="8" r=".8" fill="currentColor" stroke="none"/>'),
  ichimai: sv('<path d="M3.250 1.750h9.500v12.500h-9.500z" fill="currentColor" fill-opacity=".14"/><path d="M3.250 1.750h9.500v12.500h-9.500zM5.750 5h4.500M5.750 8h4.500M5.750 11h2.500"/>'),
  kuri: sv('<path d="M13.250 6.500a5.500 5.500 0 0 0-10-1.500M2.750 9.500a5.500 5.500 0 0 0 10 1.500"/><path d="M2.750 2.250v3h3M13.250 13.750v-3h-3"/>'),
  bot: sv('<rect x="2.750" y="5.250" width="10.500" height="8" rx="2"/><path d="M8 5.250V2.750M.9 8.500v2M15.100 8.500v2M6 8.600v1.300M10 8.600v1.300"/><circle cx="8" cy="2.200" r=".7" fill="currentColor" stroke="none"/>'),
  ya: sv('<path d="M2.250 8h11M9.500 4.250L13.250 8l-3.750 3.750"/>', 18),
  mihari: sv('<path d="M4 6l4 4 4-4"/>'),
  te: sv('<circle cx="6" cy="4" r=".9" fill="currentColor" stroke="none"/><circle cx="10" cy="4" r=".9" fill="currentColor" stroke="none"/><circle cx="6" cy="8" r=".9" fill="currentColor" stroke="none"/><circle cx="10" cy="8" r=".9" fill="currentColor" stroke="none"/><circle cx="6" cy="12" r=".9" fill="currentColor" stroke="none"/><circle cx="10" cy="12" r=".9" fill="currentColor" stroke="none"/>')
});


/* ---------- 受け取る。中身が変わったとき (版の番号が違うとき) だけ取りに行く ---------- */
const tkIre = o => { if (o.g) Object.entries(o.g).forEach(([g, d]) => { if (d) TK.g[g] = d; else delete TK.g[g]; }); if (o.b) { TK.b = o.b; iuOwari(); } if (o.v === TKV + 1) TKV = o.v; TBS = ''; };
/* 読んでいる途中にまた頼まれたら、終わったあとに 1 回だけ読み直す。matsu = AI の答えを待っているゴール → 頼みが届いたときの版 (それより古い中身では、終わったと見なさない) */
function tkYomu(){ if (TKYO) { TKYO = 2; return TKP; } return TKP = tkYomu1(); }
async function tkYomu1(){
  TKYO = 1;
  try { const o = await totte('api/task', {signal:AbortSignal.timeout(2e4)}); MZ.yomenu = false; const mt = TK.tsuke || {}; TK = o; TKV = o.v; TBS = ''; tkKumu(); tsukeMiru(mt); iuOwari(); MZ.matsu.forEach((v, g) => { if (g in o.yomi || o.v < v) return; MZ.matsu.delete(g); if (o.dame[g]) shirase({w:esc(o.dame[g]), dame:1, task:1}); else if (g && o.owatta[g]) shirase({w:`「${esc(short(g))}」を ${haG(g).length} のタスクに分けた`, miru:R().a === g ? '' : 'goal/' + g, task:1, undo:tkModosu(o.owatta[g])}); }); }
  catch (e) { console.error(e); if (!TKV && !MZ.yomenu) { MZ.yomenu = true; draw(1); } }
  const mata = TKYO === 2; TKYO = 0; if (mata) await tkYomu();
}
const matteru = g => g in TK.yomi || MZ.matsu.get(g) === Infinity;
/* まとめたゴールは、まとめた先に合わせて出す。番号が重ならないように、元のゴールの番号を前に付ける */
function tkKumu(){
  const s = [TKV, G.length, ...Object.entries(SAKI).flat(), ...Object.keys(TK.g)].join(); if (s === TBS) return; TBS = s; TB.clear(); TBM.clear(); BUN.clear();
  [...G, ...TOJIG].forEach(g => { const d = TK.g[g.id], sui = d?.sui || [], moto = (g.moto || []).map(x => x[0]), yoso = moto.filter(i => !sui.includes(i) && TK.g[i]);
    const l = [...(d?.tasks || []).filter(t => !t.moto || moto.includes(t.moto)), ...yoso.flatMap(i => TK.g[i].tasks.map(t => ({...t, id:`${i}.${t.id}`, oya:t.oya && `${i}.${t.oya}`})))], ari = new Set(l.map(t => t.id));
    if (l.length) TB.set(g.id, l.map(t => t.oya && !ari.has(t.oya) ? {...t, oya:''} : t)); if (l.length || d) TBM.set(g.id, d || TK.g[yoso[0]]); });
  (TK.b.bunya || []).forEach(b => b.l.forEach(x => BUN.set(x.g, [b.n, x.ko || '']))); Object.entries(TK.b.bute || {}).forEach(([g, n]) => { if (BUN.get(g)?.[0] !== n) n ? BUN.set(g, [n, '']) : BUN.delete(g); });
}
const TB_K = () => [...TB.keys()];
/* 直す頼み。まとめる前のゴールのタスクは、元のゴールの物として直す */
const tkSaki = (g, i) => { const m = /^(.+)\.(t\d+)$/.exec(i); return m ? {g:m[1], i:m[2]} : {g, i}; };
/* 開いているタスク。アドレスでは t- を付ける (成果物の番号にも t2 などがあるため) */
const tkIma = () => { const b = R().b || ''; return R().v === 'goal' && b.startsWith('t-') ? b.slice(2) : ''; };
/* 開いているタスク。下にタスクのあるまとまりなら空 */
const tkHa = () => { const i = tkIma(), l = taskL(R().a); return i && l.some(t => t.id === i) && !l.some(t => t.oya === i) ? i : ''; };
const shirase = o => { if (o.task || o.miokuri) noteKesu(n => n.task || o.miokuri && n.miokuri); S.note = o; drawNote(); }, tkModosu = r => () => tkOkuru({k:'modosu', r});
async function tkOkuru(o, damaru){
  let r; try { r = await okuruS('api/task', o); } catch { r = {ok:false, w:'サーバーに届かなかった'}; }
  if (!r.ok) { shirase({w:esc(r.w || '直せなかった'), dame:1, task:1}); return r; }
  tkIre(r); draw(1); if (r.w && !damaru) shirase({w:esc(r.w), task:1, ...(r.r ? {undo:tkModosu(r.r)} : {})}); return r;
}

/* ---------- 会話とセッション ---------- */
const KM = new Map(), ss = i => SK[i] || KM.get(i) || (KAKOL.length !== KM.size && (KM.clear(), KAKOL.forEach(s => KM.set(s.id, s))), KM.get(i));
const aru = i => SK_.has(i), hata = i => { const z = SK_.get(i); return !!z && sagyou(z) && kadou(z); }, machi = i => { const z = SK_.get(i); return !!z && matsuS(z); };
const naOf = i => (SK_.get(i) || ss(i))?.t || i, kaiL = i => `#${aru(i) ? 'seki' : 'kaiwa'}/${i}`;
/* 同じ名前のセッションがほかにも開いているときは、最後に動いた時刻を付けて見分ける */
const onajiN = () => memo('onaji', () => { const m = new Set(), d = new Set(); SK_.forEach(z => m.has(z.t) ? d.add(z.t) : m.add(z.t)); return d; });
const saiW = i => { const t = saigo(i); return aru(i) && t > -1e8 && onajiN().has(naOf(i)) ? `(最後 ${HI0(t) === HI0(NOW()) ? '' : `${dd(t)} `}${hm(t)})` : ''; }, naK = i => `${naOf(i)} ${saiW(i)}`.trim();
/* AI が書いた文の中の会話とゴールの番号を、名前に置き換えて出す */
const bg = w => mei(String(w || '').replace(/ゴール ?([0-9a-z]{2,24})(?![0-9A-Za-z_]) ?/g, (m, i) => GN[i] ? `ゴール「${GN[i].name}」` : m).replace(/ ?(?<![0-9a-f])([0-9a-f]{8})(?![0-9a-f]) ?/g, (m, i) => naOf(i) === i ? m : `「${marume(naOf(i), 11)}」${saiW(i)}`));
const moOf = i => { const s = SK_.get(i) || ss(i); return s ? [s.ai, s.mo || '', s.ef || ''] : ['Claude', '', '']; };
const saigo = i => Math.max(ss(i)?.b ?? -1e9, aru(i) && hata(i) ? NOW() : -1e9);
const junS = l => l.slice().sort((a, b) => hata(b) - hata(a) || aru(b) - aru(a) || saigo(b) - saigo(a));
/* ゴールの、開いているセッション。画面の左の「稼働中」と同じ数え方の物が先 */
const hirakiG = g => memo('hi' + g, () => junS([...SK_.values()].filter(z => kaiwaG(z, g) || (ss(z.id) && kaiwaG(ss(z.id), g)) || I[z.item]?.g === g || taskL(g).some(t => t.ka.includes(z.id))).map(z => z.id)));

/* ---------- タスク ---------- */
const taskL = g => TB.get(g) || [], koOf = (g, t) => taskL(g).filter(x => x.oya === t.id), haG = g => memo('ha' + g, () => { const o = new Set(taskL(g).map(t => t.oya)); return taskL(g).filter(t => !o.has(t.id)); }), oyaL = g => taskL(g).filter(t => !t.oya);
/* 状態は、分けたときの判定に、いまのセッションの様子を重ねる。進めていた物でも、セッションが止まっていれば「止まっている」と出す */
/* そのセッションが受け持つ仕事を、1 つの名前で言う。残っていて、担当の少ない (= そのセッションだけの) タスクを選ぶ */
const yakuOf = (i, g) => { const l = TB_K().flatMap(k => haG(k).filter(t => t.ka.includes(i)).map(t => [k === g ? 0 : 1, {ai:0, you:1, tomari:2, mada:3, aite:4, done:5}[tj(t)], t.ka.length, t])).sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]); return l[0]?.[3].n || ''; };
const tj = t => t.st === 'you' && !t.te?.includes('st') && t.ka.some(hata) && !t.ka.some(machi) ? 'ai' : t.st === 'ugo' || (t.st === 'tomari' && !t.te?.includes('st')) ? t.ka.some(hata) ? 'ai' : t.ka.some(machi) ? 'you' : 'tomari' : t.st;
const TJ = {done:'済み', ai:'AI が作っている', you:'要確認', tomari:'AI が止まっている', aite:'ほかの人を待っている', mada:'これから'}, TJJ = ['done', 'ai', 'you', 'tomari', 'aite', 'mada'];
const oyaJ = (g, t) => { const l = koOf(g, t).map(tj); return !l.length ? tj(t) : l.every(x => x === 'done') ? 'done' : ['ai', 'you', 'tomari', 'aite', 'mada'].find(x => l.includes(x)); };
const kazuT = g => { const r = {done:0, ai:0, you:0, tomari:0, aite:0, mada:0}; haG(g).forEach(t => r[tj(t)]++); return r; };
const nokoT = g => haG(g).filter(t => tj(t) !== 'done');
/* 同じタスクに、開いているセッションが 2 本以上付いている / 残っているのに、開いているセッションが 1 本も無い (人を待っている物は除く) */
const kasaT = t => tj(t) !== 'done' && t.ka.filter(aru).length > 1, naiT = t => ['tomari', 'mada'].includes(tj(t)) && !t.ka.some(aru);
/* 進み。1 マス = 1 タスク。済みを左に寄せる */
const susumi = (g, cls = '') => { const n = kazuT(g), s = TJJ.reduce((a, k) => a + n[k], 0); return s ? `<span class="mz-su ${cls}" role="img" aria-label="${TJJ.filter(k => n[k]).map(k => `${TJ[k]} ${n[k]}`).join('、')}">${TJJ.map(k => n[k] ? `<i class="t-${k}" style="flex:${n[k]}"></i>` : '').join('')}</span>` : ''; };
const wari = g => { const l = haG(g); return l.length ? `<b class="mz-wa">${l.filter(t => tj(t) === 'done').length}<small>/${l.length}</small></b>` : ''; };
const hanrei = g => { const n = kazuT(g); return `<ul class="mz-hr">${TJJ.filter(k => n[k] && !(IP && ['done', 'mada'].includes(k))).map(k => `<li class="t-${k}">${MASU[k]}${TJ[k]}<b>${n[k]}</b></li>`).join('')}</ul>`; };

/* ---------- 時間の帯。右端が「いま」、24 時間ぶん。1 本の線 = 1 つのセッション ---------- */
const OBIH = 1440, obiJiku = () => { const n = NOW(), z = HI0(n), x = t => (100 * (t - n + OBIH) / OBIH).toFixed(1); return `<span class="mz-jk" aria-hidden="true">${[z - 720, z, z + 360, z + 720, z + 1080].filter(t => t > n - OBIH + 40 && t < n - 270).map(t => `<i style="left:${x(t)}%">${t === z ? '0時' : hm(t).split(':')[0] + '時'}</i>`).join('')}<i class="ima">いま</i></span>`; };
/* 帯の長さ。PC は、表の 2 列目 (task.css の #mzT>.mz-tb thead th:nth-child(2)) の幅から、左右の余白と線の 22px を引いた値。境の幅もそろえる */
const obiW = () => innerWidth <= 1300 ? 174 : innerWidth <= 1700 ? 190 : 212;
function obi24(ka, w = obiW()){
  const n = Math.floor(NOW() / 2) * 2, a = n - OBIH, l = junS(ka).filter(i => ss(i)?.seg?.some(s => s[1] > a) || hata(i)).slice(0, 4), H = l.length > 1 ? 5 : 8, x = t => ((Math.max(a, t) - a) / OBIH * w).toFixed(1);
  if (!l.length) { const s = Math.max(...ka.map(saigo)); return s > -1e8 ? `<span class="mz-mae">最後 ${dt(s)}</span>` : ''; }
  const h = l.length * (H + 3) + 6, z0 = HI0(n);
  return `<svg class="mz-ob" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${l.map(i => `${esc(naOf(i))}: 最後に動いたのは ${hm(saigo(i))}`).join('、')}">${z0 > a ? `<path class="z0" d="M${x(z0)} 0V${h}"/>` : ''}${l.map((i, k) => { const y = 6 + k * (H + 3), s = ss(i), seg = (s?.seg || []).filter(q => q[1] > a).map(q => [q[0], q[1]]); if (hata(i) && seg.length) seg[seg.length - 1][1] = Math.max(seg.at(-1)[1], n);
    return `<path class="ji" d="M0 ${y + H / 2}H${w}"/>${seg.map(q => `<rect x="${x(q[0])}" y="${y}" width="${Math.max(1.5, x(q[1]) - x(q[0])).toFixed(1)}" height="${H}" rx="1"/>`).join('')}${(s?.say || []).filter(q => q[0] > a).map(q => `<path class="sa" d="M${x(q[0])} ${y - 4}V${y + H}"/>`).join('')}`; }).join('')}<path class="im" d="M${w - .75} 0V${h}"/></svg>`;
}

/* ---------- 作った物 ---------- */
const FNA = new Map(), fna = (id, ka) => { if (!FNA.has(id)) ka.forEach(i => { const s = ss(i); if (s?.rep) kaiwaFairu(s).forEach(([, k, n]) => FNA.set(k, n)); }); return FNA.get(id); };
const monoE = (id, n) => `<button class="mz-mo" data-ookii="${id}" data-na="${esc(n)}" title="${esc(n)}">${chibi(['f', id, n])}<span class="vh">${esc(n)}</span></button>`;
/* 番号の付いた成果物が無いタスクは、そのタスクだけを受け持つ会話が作った物を出す */
const dakeT = (i, t) => TB_K().reduce((n, g) => n + haG(g).filter(x => x.ka.includes(i)).length, 0) === 1;
/* タスクの作った物。報告に出た物が先、次にセッションが書いたファイル (mono.py がタスクに当てた物) */
const monoA = t => { let l = mieruJun(t.mono.map(i => [i, fna(i, t.ka)]).filter(x => x[1])); if (!l.length) l = t.ka.filter(i => ss(i)?.rep && dakeT(i, t)).flatMap(i => kaiwaFairu(ss(i)).map(x => [x[1], x[2]])).filter(seika).reverse(); const h = new Set(l.map(x => x[0])); l = l.concat((t.kaita || []).filter(x => !h.has(x[0]))); return mieruJun(l); };
const MIRU_ = /\.(pdf|html?|xls[xm]?|doc[xm]?|ppt[xm]?|png|jpe?g|gif|webp|svg|mp4|mov)$/i;
const monoN = ([i, n]) => `<button class="mz-mf" data-ookii="${i}" data-na="${esc(n)}" title="${esc(n)}">${esc(n)}</button>`;
/* 表の中: 開いて見る物は絵、コードと文書は名前。詳しい欄: 絵と名前の両方 */
const monoT = t => { const l = monoA(t), e = l.filter(x => MIRU_.test(x[1])), d = (e.length ? e : l).slice(0, innerWidth > 1800 ? 2 : e.length ? 1 : 2), n = l.length - d.length; return d.map(x => e.length ? monoE(...x) : monoN(x)).join('') + (n ? `<small>ほか ${n}</small>` : ''); };
const monoL = t => monoA(t).slice(0, 8).map(x => `<div>${MIRU_.test(x[1]) ? monoE(...x) : `<span class="mz-mk">${esc(x[1].split('.').pop())}</span>`}${monoN(x)}</div>`).join('');

/* ---------- 担当。会社のアイコン・モデル・effort・作業した時間 ---------- */
const moH = i => { const [, m, e] = moOf(i); return `${esc(m)}${e ? ` <em>${esc(e)}</em>` : ''}`; };
const tantou = t => { const l = junS(t.ka), a = l[0], n = l.filter(aru).length; if (!a) return tj(t) === 'mada' || tj(t) === 'tomari' ? '<span class="mz-nai">担当なし</span>' : '';
  return `<span class="mz-ta${hata(a) ? ' u1' : ''}" title="${esc(naOf(a))}">${ai(moOf(a)[0], 16, hata(a) ? 1 : 0)}<b>${moH(a)}</b></span><small>${hata(a) ? `<span data-seat="${a}"><time data-kei></time></span>` : aru(a) ? machi(a) ? '要確認' : '止まっている' : `作業 ${naga(ss(a)?.act || 0)}`}</small>${n > 1 && tj(t) !== 'done' ? `<span class="mz-kasa">担当 ${n} 本</span>` : ''}`; };

/* ---------- タスク 1 つの中身。だれが・いつ・何をして・何を作ったか ---------- */
function rireki(i, m){
  const s = ss(i); if (!s) return ''; const l = [...s.say.filter(x => x[1]).map(x => [x[0], 'y', x[1]]), ...(s.rep || []).filter(x => !x[2]).map(x => [x[0], 'r', x[1]])].sort((a, b) => b[0] - a[0]);
  return `<ol class="mz-ri">${l.slice(0, m).map(([t, k, w]) => { const f = k === 'r' ? mieruJun(fairuOf(w)).slice(0, 3) : []; return `<li class="${k}"><time>${dd(t) === dd(NOW()) ? hm(t) : dt(t)}</time><a href="#kaiwa/${i}/${Math.round(t)}"><small>${k === 'y' ? '指示' : '報告'}</small>${esc(marume(k === 'y' ? kotobaMi(w) : midashi(w), k === 'y' ? 70 : 60))}</a>${f.length ? `<span>${f.map(([a, n]) => monoE(a, n)).join('')}</span>` : ''}</li>`; }).join('')}</ol>`;
}
/* 直しているとき。書きかけは MZ.kaki に置き、ほかの所が描き直されても消えない */
const henK = (g, t) => `${g}/${t.id}`, kakiOf = t => ({n:t.n, owari:t.owari, st:t.st, who:t.who, ...MZ.kaki});
function henHtml(g, t){
  const k = kakiOf(t), oya = koOf(g, t).length, ran = (i, w, na) => `<label><span>${w}</span><input class="hen" data-mzk="${i}" maxlength="${i === 'n' ? 60 : i === 'who' ? 30 : 120}" value="${esc(k[i] || '')}"${na}></label>`;
  const hoka = hirakiG(g).filter(i => !t.ka.includes(i)), yoso = junS([...SK_.keys()].filter(i => !t.ka.includes(i) && !hoka.includes(i))), kako = seOf(g).filter(s => !SK_.has(s.id) && !t.ka.includes(s.id)).slice(-30).reverse(), gr = (w, l) => l.length ? `<optgroup label="${w}">${l.map(i => `<option value="${i}">${esc(marume(naOf(i), 30))}</option>`).join('')}</optgroup>` : '';
  return `<form class="mz-hn" data-mzhen="${henK(g, t)}">${ran('n', '名前', ' required')}${ran('owari', '終わりの条件', '')}
  ${oya ? '' : `<label><span>状態</span><select data-mzk="st">${opt(TJJ.map(j => j === 'ai' ? ['ugo', '担当のセッションの様子に合わせる'] : [j, TJ[j]]), k.st)}</select></label>${k.st === 'aite' ? ran('who', '待っている相手', '') : ''}`}
  <div class="mz-hb"><button class="bt teib">決定</button><button type="button" class="bt" data-mz="henyame">やめる</button><button type="button" class="bt kesu" data-mz="kesut" data-g="${g}" data-i="${t.id}">タスクを消す</button></div>
  <label><span>担当に付ける</span><select data-mztan="${henK(g, t)}"><option value="">セッションを選ぶ</option>${gr('このゴールで開いている', hoka)}${gr('ほかのゴールで開いている', yoso)}${gr('閉じた会話', kako.map(s => s.id))}</select></label></form>`;
}
function taskHtml(g, t){
  const j = oyaJ(g, t), l = IP ? junS(t.ka) : tanSaki(junS(t.ka)), n = l.filter(aru), o = taskL(g).find(x => x.id === t.oya), mo = monoL(t), hen = MZ.hen === henK(g, t), M = MZ.ake.has('ka' + t.id) ? l.length : 5;
  return `${IP ? '' : `<a class="lk mz-mo2" href="#goal/${g}">${IC.back}このゴールの整理へ</a>`}
  <header class="mz-th">${o ? `<small>${mei(o.n)}</small>` : ''}<h2>${mei(t.n)}${hen ? '' : `<button class="tep" data-mz="hen" data-i="${henK(g, t)}" aria-label="タスクを直す" title="名前・状態・担当を直す">${IC.pen}</button>${IP ? tenB(g, t, koOf(g, t).length ? 'oya' : 'task') : ''}`}</h2><p class="t-${j}">${MASU[j]}${j === 'aite' && t.who ? `${esc(t.who)}を待っている` : TJ[j]}</p></header>
  ${hen ? henHtml(g, t) : `<dl class="mz-dl">${t.owari ? `<dt>終わりの条件</dt><dd>${hi(t.owari)}</dd>` : ''}${t.w ? `<dt>いま</dt><dd>${hi(t.w)}</dd>` : ''}${mo ? `<dt>作った物</dt><dd class="mz-mol">${mo}</dd>` : ''}</dl>`}
  ${l.slice(0, M).map((i, k) => `<section class="mz-tn"><a href="${kaiL(i)}" class="mz-tnh">${ai(moOf(i)[0], 18, hata(i) ? 1 : 0)}<span><b>${esc(naOf(i))}</b><small>${moH(i)}　${imaKai(i)}</small></span><span class="mzi-go">会話${IC.next}</span></a>${hen ? `<button type="button" class="bt mz-hz" data-mz="hazusu" data-g="${g}" data-t="${t.id}" data-i="${i}">担当から外す</button>` : (IP ? '' : houP(i)) + rireki(i, k ? 2 : 5)}</section>`).join('')}${l.length > M ? `<button class="lk mz-mot" data-mz="ake" data-i="ka${t.id}">閉じた会話 ${l.length - M} 件も出す</button>` : ''}
  ${hen ? '' : `<div class="mz-bts">${j === 'done' ? '' : n.length > 1 ? `<button class="bt" data-mz="matomeru" data-i="${n.join(',')}" data-g="${g}">${IC.matome}この ${n.length} 本をまとめる</button>` : !n.length && !koOf(g, t).length ? `<button class="bt" data-mz="makaseru" data-g="${g}" data-i="${t.id}">${IC.plus}新しいセッションに任せる</button>` : ''}${!IP && n.length ? '' : `<button class="bt" data-mz="kaku" data-w="${esc(`タスク「${t.n}」について: `)}">${IC.pen}このタスクに書く</button>`}</div>`}`;
}
