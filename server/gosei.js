/* ---------- ゴールの案・指示のやりとり・ゴールの付け方 ----------
   どれもサーバーが持つ (kinou/gosei.py): TK.b.gan = 案、gsumi = 反映したか見送った案の番号、iu = 書いた指示と AI の返事、kimari = 付け方の決まり。
   選んだ案・直した名前・外した会話は、過去の会話から整える画面 (seirian.js) と同じ ERAB に置く。案の番号は s と a で始まるので、重ならない */
const ANK = [['matome', '似たゴールを 1 つにまとめる', 'まとめる'], ['toji', '動いていないゴールを閉じる', '閉じる', '一覧から外れる。会話は消えず、一覧のいちばん下の「閉じたゴール」から開き直せる'], ['namae', 'ゴールの名前を直す', '名前を直す'], ['wake', 'ゴールを 2 つに分ける', '分ける'], ['ireru', '会話をほかのゴールへ移す', '会話を移す'], ['atarashii', '新しいゴールを作る', '新しく作る']];
const iuL = kako => (TK.b.iu || []).filter(x => !!x.doko === !!kako), iuOf = i => (TK.b.iu || []).find(x => x.i === i), iuMachi = x => ['machi', 'yomi'].includes(x?.st);
/* 出せる案。反映したか見送った物・無くなったゴールの物・もう動いているゴールを閉じる物・移し終えた会話を外す。指示で作った「閉じる」は、動いていても出す */
const GANY = {matome:x => ikiG(x.g) && x.moto.every(ikiG), namae:x => ikiG(x.g) && GN[x.g].name !== x.n, toji:x => ikiG(x.g) && (iuOf(x.iu)?.w || saiG(x.g) < NOW() - 2880 && !hirakiG(x.g).length), wake:x => ikiG(x.g) && x.kaiwa.length, ireru:x => ikiG(x.g) && x.kaiwa.length, atarashii:() => 1};
const ganL = () => memo('gan', () => { const s = new Set(TK.b.gsumi); return (TK.b.gan || []).filter(x => !s.has(x.i)).map(x => !x.kaiwa || x.k === 'atarashii' ? x : {...x, kaiwa:x.kaiwa.filter(i => { const z = SK[i] || SK_.get(i); return !z || kaiwaG(z, x.g) === (x.k === 'wake'); })}).filter(x => GANY[x.k]?.(x)); });
const ganG = g => ganL().filter(x => x.g === g || x.moto?.includes(g)), anN = () => ganL().length + teiZen().length;

/* ---------- 案 1 件。薄い字 = いまの名前、太い字 = 反映したあとの名前 ---------- */
const gKazu = g => { const n = nokoT(g).length, s = saiG(g); return `会話 ${seOf(g).length}${n ? `　残り ${n}` : ''}${s > -1e8 ? `　最後 ${dd(s)}` : ''}`; };
/* 閉じてよいかを決める材料。残りの仕事は、タスクに分けたゴールだけに書く */
const gOwari = g => { const n = nokoT(g).length, s = saiG(g); return [n ? `残りの仕事 ${n}` : taskL(g).length ? '残りの仕事なし' : '', s > -1e8 ? `${dd(s)} から動いていない` : ''].filter(Boolean).join('・'); };
function ganLi(x, shu){
  const on = sanOn(x), ake = ERAB.ake.has(x.i), n = mei(sanNa(x)), ka = sanKa(x), gm = g => mei(gnaOf(g)), mae = (w, c = '') => `<span${c}>${w}</span>`, ato = (w, ic = IC.ya) => `<b>${ic}<span>${w}</span></b>`;
  const na = {matome:() => [x.g, ...x.moto].map(g => mae(gm(g), ' class="ko"')).join('') + ato(n), namae:() => mae(gm(x.g)) + ato(n), toji:() => `<b><span>${gm(x.g)}</span></b>`, wake:() => mae(gm(x.g)) + ato(n, IC.plus), atarashii:() => ato(n, IC.plus),
    ireru:() => mae(`会話「${esc(marume(naOf(x.kaiwa[0]), 22))}」${x.kaiwa.length > 1 ? `ほか ${x.kaiwa.length - 1} 件` : ''}`) + ato(gm(x.g))}[x.k]();
  const kai = x.k === 'toji' ? seOf(x.g).slice().reverse() : [], naka = x.kaiwa ? x.kaiwa.length ? `移す会話 ${ka.length} 件` : '' : x.k === 'matome' ? `元の ${x.moto.length + 1} つを見る` : kai.length ? `中の会話 ${kai.length} 件` : '', hen = S.sanh === x.i;
  return `<li class="mz-an${on ? ' on' : ''}"><button class="mz-anb" data-san="${x.i}" data-f="san-${x.i}" aria-pressed="${on}">${ck(on)}<span>${shu ? `<small>${ANK.find(a => a[0] === x.k)[2]}</small>` : ''}${na}</span></button>
  ${'n' in x && !hen ? `<button class="mz-ib" data-sanp="${x.i}" aria-label="反映したあとの名前を直す" title="反映したあとの名前を直す">${IC.pen}</button>` : ''}
  ${hen ? `<form class="teh" data-sanh="${x.i}"><input class="hen" aria-label="ゴールの名前" maxlength="60" value="${esc(sanNa(x))}"><button class="bt">決定</button></form>` : ''}<p class="mz-ang"><span>${x.k === 'toji' && !iuOf(x.iu)?.w ? `${(w => w && `${w}<br>`)(gOwari(x.g))}済ませた仕事: ` : ''}${anata(x.r)}</span>${naka ? `<button class="lk" data-sana="${x.i}" aria-expanded="${ake}">${naka}${IC.mihari}</button>` : ''}</p><button class="mz-mi" data-mz="miokuru" data-i="${x.i}" title="この案を見送る">見送る</button>
  ${!ake || !naka ? '' : x.kaiwa ? `<ul class="seil k1">${[...x.kaiwa].reverse().map(i => SK[i] ? kaiLi(SK[i], !ERAB.hazu[x.i]?.has(i), `data-sank="${x.i}/${i}" data-sankai`) : '').join('')}</ul>` : x.k === 'toji' ? `<ul class="mz-mr">${kai.slice(0, 30).map(s => `<li><a href="${kaiL(s.id)}"><b>${esc(s.t)}</b><small>${dt(s.b)}</small></a></li>`).join('')}</ul>` : `<ul class="mz-mr">${[x.g, ...x.moto].map(g => `<li><a href="#goal/${g}"><b>${gm(g)}</b><small>${gKazu(g)}</small></a></li>`).join('')}</ul>`}</li>`;
}
const zenB = l => l.length > 1 ? `<button class="lk" data-mz="anzen" data-l="${l.map(x => x.i).join(',')}">${l.filter(sanAru).every(sanOn) ? '選ぶのをやめる' : '全部選ぶ'}</button>` : '';
const goruAn = l => `<section class="mz-ts"><h2>ゴールの整理<b>${l.length || ''}</b></h2>${kimariHtml()}${ANK.map(([k, w, , s]) => { const m = l.filter(x => x.k === k), M = KZ('an' + k, 20); return m.length ? `<h3>${w}<b>${m.length}</b>${zenB(m)}</h3>${s ? `<p class="mz-sub">${s}</p>` : ''}<ul>${m.slice(0, M).map(x => ganLi(x)).join('')}</ul>${nokori('an' + k, m.length - M)}` : ''; }).join('')}${l.length || !TK.b.t ? '' : '<p class="mz-sub">直す所は残っていない</p>'}</section>`;
const sekiAn = l => l.length || TK.b.t ? `<section class="mz-ts"><h2>セッションの整理<b>${l.length || ''}</b></h2>${l.length ? `<ul>${l.map(teiLi).join('')}</ul>` : '<p class="mz-sub">直す所は残っていない</p>'}</section>` : '';

/* ---------- ゴールの付け方。AI は、ゴールに名前を付けるたびに、この決まりを読む ---------- */
const kimariL = () => (TK.b.kimari || []).filter(x => !x.yame), naPh = () => kimariL()[0]?.w || 'ゴールの名前';
const kimariHtml = () => { const l = kimariL(), on = MZ.ake.has('kimari'); return `<div class="mz-km"><button data-mz="ake" data-i="kimari" aria-expanded="${on}"><b>ゴールの付け方</b>${on ? '' : `<span>${l.map(x => esc(x.w.replace(/ ?[(（]例.*?[)）]/, ''))).join('・') || '決まりは無い'}</span>`}<em>${on ? 'たたむ' : '変える'}</em></button>${on ? `<p class="mz-sub">これから AI が付ける名前に使う。いまの名前も直すなら、下の「案を全部作り直す」を押す</p><ul>${l.map(x => `<li><span>${esc(x.w)}</span><button class="bt" data-mz="kimari" data-i="${x.i}" data-on="">外す</button></li>`).join('')}</ul><button class="bt" data-mz="kimaritasu">${IC.plus}付け方を足す</button>` : ''}</div>`; };

/* ---------- 指示と返事。いちばん新しい 1 回を上に出し、前の分はたたむ ---------- */
const eraW = s => [['ゴール', 'つ', s?.g], ['セッション', '本', s?.s], ['案', '件', [...(s?.an || []), ...(s?.san || []), ...(s?.kako || [])]]].filter(x => x[2]?.length).map(([w, t, l]) => `${w} ${l.length} ${t}`).join('・');
function iuLi(x){
  const m = iuMachi(x), e = eraW(x.sel), k = i => (TK.b.kimari || []).find(y => y.i === i), mae = x.st === 'machi' && iuL(x.doko).concat(iuL(!x.doko)).some(y => y !== x && iuMachi(y) && y.t <= x.t);
  const km = (i, w, on, b) => k(i) ? `<p class="km">付け方${w}「${esc(k(i).w)}」${!!k(i).yame === !on ? `<button class="lk" data-mz="kimari" data-i="${i}" data-on="${on ? '' : 1}">${b}</button>` : ''}</p>` : '';
  return `<li class="mz-iu"><p class="wa">${x.w ? esc(x.w) : '案を全部作り直す'}</p><small>${dt(mi(x.t))}${e ? `　選んだ${e}` : ''}</small>
  <div class="he">${ai(x.era?.[0] || 'Claude', 16, m ? 1 : 0)}<div>${m ? `<p role="status">${x.st === 'machi' ? mae ? '前の指示が終わるのを待っている' : 'AI に渡している' : x.doko ? '案を直している' : x.dan ? 'ゴールの案は出た。セッションを見ている' : 'ゴールを見ている'}<time data-iut="${x.st === 'yomi' && x.hajime || x.t}"></time></p>` : `<p${x.st === 'dame' ? ' class="mz-dm"' : ''}>${anata(x.kotae)}</p>${x.kesu ? `<p class="km">前の案 ${x.kesu} 件と入れ替えた</p>` : ''}`}${(x.kimari || []).map(i => km(i, 'に足した', 1, '外す')).join('')}${(x.yame || []).map(i => km(i, 'から外した', 0, '戻す')).join('')}${x.st === 'dame' ? `<button class="bt" data-mz="iumata" data-i="${x.i}">もう一度送る</button>` : ''}</div></div></li>`;
}
/* 終わって 1 時間たち、案も残っていない物は、たたむ */
function iuHtml(kako){
  const l = iuL(kako).slice(-12).reverse(), nokoru = new Set([...ganL(), ...teiZen()].map(x => x.iu)), n = Math.max(l.filter(iuMachi).length, l[0] && (imaS() - (l[0].ato || l[0].t) < 3600 || nokoru.has(l[0].i)) ? 1 : 0), k = 'iu' + (kako ? 1 : 0), on = MZ.ake.has(k), m = l.length - n;
  return l.length ? `<section class="mz-ius" aria-label="整理の指示と返事"><ol>${l.slice(0, on ? 99 : n).map(iuLi).join('')}</ol>${m ? `<button class="lk" data-mz="ake" data-i="${k}" aria-expanded="${on}">${IC.mihari}前の指示 ${m} 件</button>` : ''}</section>` : '';
}
/* 待っている間の経過時間。1 秒ごとに書き替える */
let IUT = 0;
const iuTokei = () => { clearTimeout(IUT); const l = $$('[data-iut]'); l.forEach(e => { const s = Math.max(0, Math.floor(imaS() - e.dataset.iut)); e.textContent = s < 60 ? `${s} 秒` : `${Math.floor(s / 60)} 分 ${s % 60} 秒`; }); if (l.length) IUT = setTimeout(iuTokei, 1000); };
/* 返事が届いたら、指示で作った案を選んだ状態にする。ほかの画面を見ているときは、知らせる。iuma = この画面で待っている指示 → 案を選び終えたか */
function iuOwari(){
  (TK.b.iu || []).forEach(x => {
    if (iuMachi(x) && !MZ.iuma.has(x.i)) MZ.iuma.set(x.i, 0); if (!MZ.iuma.has(x.i)) return;
    if (x.an && !MZ.iuma.get(x.i)) { MZ.iuma.set(x.i, 1); if (x.w) x.an.forEach(i => ERAB.on.add(i)); if (x.doko) sanMiru(); } if (iuMachi(x)) return;
    MZ.iuma.delete(x.i); const p = x.doko ? 'seiri' : 'bokan'; if (R().v !== 'goal' || R().a !== p) shirase({w:`${x.st === 'dame' ? '整理の案を作れなかった' : '整理の案ができた'}。${anata(x.kotae)}`, dame:+(x.st === 'dame'), miru:'goal/' + p, task:1});
  });
}
/* 案を全部作り直すボタン。前に全部を見た時刻も出す */
const tsukuriHtml = () => { const t = TK.b.t, m = iuL(0).some(iuMachi); return `<div class="mz-mn3"><button class="bt${t ? '' : ' teib'}" data-mz="minaosu"${m ? ' disabled' : ''}>${IC.ai}${t ? '案を全部作り直す' : 'AI に案を作ってもらう'}</button>${t ? `<small>${anN() ? `いまの ${anN()} 件と入れ替わる。` : ''}前に作ったのは ${dt(mi(t))}</small>` : ''}</div>`; };

/* ---------- 選んだ物と、下の帯 ---------- */
const eraIma = () => ({g:[...MZ.erag].filter(ikiG), s:[...MZ.era].filter(aru), an:ganL().filter(sanOn).map(x => x.i), san:MZ.eran && teiZen().some(x => x.id === MZ.eran) ? [MZ.eran] : []});
/* いまの画面に出ているゴールの案 */
const obiL = () => R().a === 'bokan' ? ganL() : ganG(gid());
const anObi = () => { const l = obiL().filter(sanOn); return l.length ? `<div class="mz-eo"><b>${ANK.map(([k, , w]) => [w, l.filter(x => x.k === k).length]).filter(x => x[1]).map(([w, n]) => `${w} ${n} 件`).join('・')}<small>あとで元に戻せる</small></b><button class="bt teib" data-mz="hanei">${IC.ok}選んだ ${l.length} 件を反映する</button><button class="lk" data-mz="anyame">選ぶのをやめる</button></div>` : ''; };
const shitaObi = h => h && `<div class="mz-eos">${h}</div>`;
const eraObi = () => { const {g, s} = eraIma(), b = (a, w, ic) => `<button class="bt" data-mz="${a}">${ic}${w}</button>`; return g.length + s.length ? `<div class="mz-eo"><b>${eraW({g, s})}を選んだ${s.length ? '' : '<small>中の会話ごと。動いている作業は止まらない。あとで元に戻せる</small>'}</b>${s.length ? '' : `${g.length > 1 ? b('gmatome', '1 つにまとめる', IC.matome) : ''}${b('gtoji', 'ゴールを閉じる', IC.shimau)}`}${g.length ? '' : s.length > 1 ? b('matomeru', 'まとめる案を作る', IC.matome) : b('wakerukado', '分ける案を作る', IC.wake)}<button class="lk" data-mz="erayame">選ぶのをやめる</button></div>` : ''; };

/* ---------- 書く欄。整理の画面では、書いた文が整理の指示になる ---------- */
function seiriMuki(){
  const r = R(), na = '整理の指示'; if (r.v !== 'goal' || I[r.b]) return null;
  if (S.sei?.k === 'wake' && S.sei.g === gid()) return {t:'seiri', id:'wake/' + S.sei.g, w:'分け方', na:'分け方の指示', ph:'どう分けるかを書く。例: 学年ごとに分けて', phs:'どう分けるか書く'};
  if (r.a === 'seiri') return {t:'seiri', id:'seiri', w:'整理', na, ph:sanL().length ? '案をどう直すかを書く。例: 模試は 1 つのゴールに' : 'どう整えるかを書く。例: 模試は 1 つのゴールに', phs:sanL().length ? '案をどう直すか書く' : 'どう整えるか書く'};
  const e = eraIma(); return r.a !== 'bokan' ? null : !e.g.length && !e.s.length && eraW(e) ? {t:'seiri', id:'bokan', w:'整理', na, ph:'選んだ案の直し方を書く。例: 名前の頭に取引先を付けて', phs:'選んだ案の直し方を書く'} : eraW(e) ? {t:'seiri', id:'bokan', w:'整理', na, ph:'選んだ物をどうするかを書く。例: ここら辺を 1 つに', phs:'選んだ物をどうするか書く'} : {t:'seiri', id:'bokan', w:'整理', na, ph:'どう整理するかを書く。例: 同じ取引先のゴールを 1 つに', phs:'どう整理するか書く'};
}
/* 指示に付けて送る物。× で外せる */
const seiriF = m => { const e = m.id === 'bokan' ? eraIma() : {}, kako = m.id === 'seiri' ? kakoEra() : [], x = teiOf(e.san?.[0]), f = (k, w) => `<span class="fd"><b>${w}</b><button type="button" data-mz="fudahazu" data-i="${k}" aria-label="${w}を外す">${IC.x}</button></span>`, na = (l, w, t, n) => l.length === 1 ? `${w}「${esc(marume(n(l[0]), 14))}」` : `${w} ${l.length} ${t}`;
  return (e.g?.length ? f('g', na(e.g, 'ゴール', 'つ', short)) : '') + (e.s?.length ? f('s', na(e.s, 'セッション', '本', naOf)) : '') + (e.an?.length ? f('an', `選んだ案 ${e.an.length} 件`) : '') + (x ? f('san', `案「${esc(marume(x.n, 14))}」`) : '') + (kako.length ? f('kako', `選んだ案 ${kako.length} 件`) : ''); };
/* 過去の会話の案は、作った直後は全部が選ばれている。全部のままなら、選んだとはみなさない */
const kakoEra = () => { const l = sanL(), on = l.filter(sanOn); return on.length < l.filter(x => ['ireru', 'atarashii'].includes(x.k)).length ? on.map(x => x.i) : []; };
const seiriKaku = (w = '') => { if (K.atarashi) kakiKae(() => { K.atarashi = false; }); else drawKaku(); w ? kakiIre(w) : $('#bun').focus(); };
async function iuSuru(w, sel, doko = ''){
  const x = {i:crypto.randomUUID().slice(0, 8), w, sel, doko, era:STT.era[doko==='kako'?'kako':'seiri'], t:Math.round(imaS()), st:'machi', kotae:''}; MZ.iuma.set(x.i, 0); TK.b = {...TK.b, iu:[...(TK.b.iu || []), x]}; draw(1);
  const r = await tkOkuru({k:'minaosu', i:x.i, iu:w, sel, doko, era:x.era}, 1); if (!r.ok) { MZ.iuma.delete(x.i); TK.b = {...TK.b, iu:(TK.b.iu || []).filter(y => y.i !== x.i)}; draw(1); } return r;
}
const seiriUe = () => { [$('#men'), $('#mzM'), $('.gp')].forEach(e => { if (e) e.scrollTop = 0; }); };
/* 書いた文を、整理の指示として送る。届かなければ、文と選んだ物を元に戻す */
async function seiriOkuru(m, t){
  if (S.ten.length || K.dg) { S.note = {w:`整理の指示には、${K.dg ? 'スキルや編成' : '画像'}を付けられない。付けるときは「新しく頼む」に切り替える`, dame:1, k:'kaku'}; drawNote(); OSUTOKI = 0; return; }
  if (m.id === 'seiri' && SAN.st === 'yomi') { S.note = {w:'いま、案を作っている。できてから送る', dame:1, k:'kaku'}; drawNote(); OSUTOKI = 0; return; }
  const mk = MK, x = kakiIma(); kaku1(''); delete SHITA[mk]; if (IP) document.activeElement?.blur?.(); let r;
  if (m.t === 'seiri' && m.id.startsWith('wake/')) r = await ACT.bunkatsu(null, t);
  else if (m.id === 'seiri') { r = sanL().length ? iuSuru(t, {kako:kakoEra()}, 'kako') : ACT.sanhaji(null, t); seiriUe(); r = await r; }
  else { const s = eraIma(); [MZ.era, MZ.erag].forEach(y => y.clear()); MZ.eran = ''; MZ.tsu = false; r = iuSuru(t, s); seiriUe(); r = await r; if (!r.ok) { s.g.forEach(i => MZ.erag.add(i)); s.s.forEach(i => MZ.era.add(i)); MZ.eran = s.san[0] || ''; } }
  if (!r?.ok) { kakiModosu(mk, x); draw(1); }
}

/* ---------- 押したとき ---------- */
/* 選んだ案を、1 回の整理として反映する。「元に戻す」も 1 回で済み、案は選んだ状態で一覧に戻る */
const kakusu = (k, l, on, r = '') => tkOkuru({k, l, on, r}, 1);
/* 反映した 1 回分を元に戻す。そのとき選んでいた案も、選んだ状態で一覧に戻す */
async function hanModo(r){ const l = TK.b.gr?.[r] || []; if (!(await seiru({k:'modosu', r}))?.ok) return; noteKesu(n => n.seiri); TK.b.han = (TK.b.han || []).filter(x => x.r !== r); l.forEach(y => ERAB.on.add(y)); if (l.length) await kakusu('gsumi', l, 0); draw(1); drawNote(); }
/* 反映した整理。サーバーが新しい物から 10 件を渡す。ここから元に戻すと、やり直せない。そのため 5 秒の間は取り消せる */
const hanHtml = () => { const l = TK.b.han || []; return l.length ? `<section class="mz-ts"><h3>反映した整理</h3><ul>${l.map(x => `<li class="mz-bl"><span><b>${mei(x.w)}</b><small>${dt(mi(x.t))}${x.u ? `　${esc(x.u)}` : ''}</small></span><button class="lk" data-mz="hanmodo" data-i="${x.r}"${MACHI?.o?.k === 'han' + x.r ? ' disabled' : ''}>${x.u ? 'この回を' : ''}元に戻す</button></li>`).join('')}</ul></section>` : ''; };
Object.assign(MACT, {
  erag:i => { totsugu(MZ.erag, i); draw(1); }, erayame(){ MZ.era.clear(); MZ.erag.clear(); draw(1); }, anyame(){ obiL().forEach(x => ERAB.on.delete(x.i)); draw(1); },
  anzen:(i, b) => { const s = new Set(b.dataset.l.split(',')), l = ganL().filter(x => s.has(x.i) && sanAru(x)), z = l.every(sanOn); l.forEach(x => z ? ERAB.on.delete(x.i) : ERAB.on.add(x.i)); draw(1); },
  hanei(){ const l = obiL().filter(sanOn), i = l.map(x => x.i), t = sanTanomi(l); if (t.length) seiru({k:'matome', l:t}, (r, note) => { i.forEach(y => ERAB.on.delete(y)); const p = kakusu('gsumi', i, 1, r.r); if (note.undo) note.undo = async () => { await p; await hanModo(r.r); }; }); },
  hanmodo(r){ const x = (TK.b.han || []).find(x => x.r === r), k = 'han' + r; if (!x || MACHI?.o?.k === k) return; const w = `${mei(x.w)}${/た$/.test(x.w) ? 'の' : ''}を、元に戻す`; ato5(w, () => hanModo(r), () => draw(1), {w:`${w}前に、画面が閉じた。まだ戻していない`, k}); draw(1); },
  sekitoji(i){ const z = SK_.get(i); if (z) tojiSeki(z); },
  async miokuru(i){ const on = ERAB.on.delete(i), r = await kakusu('miokuru', [i], 1); if (r.ok) shirase({w:'この案を見送った。次に作り直すときも出さない', miokuri:1, undo(){ if (on) ERAB.on.add(i); kakusu('miokuru', [i], 0); }}); },
  async kimari(i, b){ const on = +!!b.dataset.on, w = (TK.b.kimari || []).find(x => x.i === i)?.w, r = await tkOkuru({k:'kimari', i, on}, 1); if (r.ok) shirase({w:`付け方${on ? 'に戻した' : 'から外した'}「${esc(w)}」`, task:1, undo:() => tkOkuru({k:'kimari', i, on:+!on}, 1)}); },
  kimaritasu:() => seiriKaku('ゴールの付け方: '),
  /* セッションの案を、書いて直してもらう。自分で選んで作った案は AI が知らないので、対象のセッションを選んだ状態にする */
  naosase(i){ const x = teiOf(i), k = R().a === 'bokan'; if (x.jibun) MZ.era = new Set(x.ka); else MZ.eran = i; if (k) return seiriKaku(); MZ.bk = i; go('goal/bokan'); setTimeout(seiriKaku, 120); },
  fudahazu(k){ const a = {g:() => MZ.erag.clear(), s:() => MZ.era.clear(), san:() => { MZ.eran = ''; }, an:() => ganL().forEach(x => ERAB.on.delete(x.i)), kako:() => sanL().forEach(x => ERAB.on.delete(x.i))}[k]; a(); draw(1); $('#bun').focus(); },
  minaosu:() => iuSuru('', {}), iumata(i){ const x = iuOf(i); iuSuru(x.w, x.sel, x.doko); },
  /* 選んだゴールを、その場でまとめる・閉じる。まとめる先は、会話のいちばん多いゴール */
  gmatome(i, b){ const l = eraIma().g.sort((x, y) => seOf(y).length - seOf(x).length), r = b.getBoundingClientRect(); pop(r.left, IP ? 64 : r.top - 230, `選んだ ${l.length} つのゴールを 1 つにまとめる`, GN[l[0]].name, l.slice(0, 5).map(g => GN[g].name), 'まとめる', n => seiru({k:'matomeru', moto:l.slice(1), to:l[0], n}, () => MZ.erag.clear())); },
  gtoji(){ const l = eraIma().g; seiru({k:'matome', l:l.map(g => ({k:'tojiru', g}))}, () => MZ.erag.clear()); },
  matomeru:(i, b) => tsukuru(matomeruAn(i ? i.split(',') : eraIma().s, b.dataset.g)), wakerukado(i){ const x = wakeruAn(i || eraIma().s[0]); if (x.ato.length < 2) shirase({w:'持っている仕事が 1 まとまりなので、分ける所が無い'}); else tsukuru(x); }
});
