/* ---------- ゴールの画面の、タスクの並び。gorumen.js の atamaHtml と taskHyou を、ここで同じ名前の function に書き直す。PC だけの物は gorupc.js ----------
   並びは「タスクに付いていないセッション → まとまり → 済み」。まとまりもタスクも、要確認 → 止まっている → 作っている → これから → 人待ち の順。
   題を押すとタスクの中身、担当の行を押すと会話、「…」を押すと整える面が開く (iPhone は下から、PC はボタンのそばに出る) */
const GJ = ['you', 'tomari', 'ai', 'mada', 'aite', 'done'], GW = {you:'要確認', tomari:'止まっている', ai:'作っている', mada:'これから', aite:'人待ち', done:'済み'};
const gj = t => GJ.indexOf(tj(t)), gjJun = l => l.map((t, i) => [gj(t), i, t]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(x => x[2]);
Object.assign(IC, {ten3: sv('<circle cx="3" cy="8" r="1.250" fill="currentColor" stroke="none"/><circle cx="8" cy="8" r="1.250" fill="currentColor" stroke="none"/><circle cx="13" cy="8" r="1.250" fill="currentColor" stroke="none"/>', 18)});

/* ---------- 開く・閉じる。押した物だけを端末に残す。押していないまとまりは、AI かあなたが動く物があれば開いておく ---------- */
const TTN = 'mz-tatami', TTK = (() => { try { return new Map(JSON.parse(localStorage.getItem(TTN) || '[]')); } catch { return new Map(); } })();
const ttOku = (k, on) => { TTK.delete(k); TTK.set(k, on ? 1 : 0); }, ttNokosu = () => { try { localStorage.setItem(TTN, JSON.stringify([...TTK].slice(-300))); } catch { /* 残せない設定でも、開いている間は効く */ } };
const ttAke = (k, l) => TTK.has(k) ? !!TTK.get(k) : l.some(t => ['you', 'tomari', 'ai'].includes(tj(t)));

/* ---------- 担当の 1 行。押すと会話が開く ---------- */
const maeW = t => { const m = NOW() - t; return t < -1e8 ? '' : m < 1 ? 'たったいま' : m < 60 ? `${Math.round(m)}分前` : m < 1440 ? `${Math.floor(m / 60)}時間前` : `${Math.floor(m / 1440)}日前`; };
const imaKai = i => hata(i) ? `<span class="u" data-seat="${i}">稼働中 <time data-kei></time></span>` : machi(i) ? '<span class="iso">要確認</span>' : `<span>${aru(i) ? '<i class="mzi-tm">止まっている </i>' : ''}${maeW(saigo(i))}</span>`;
/* na = 名前も出す (2 本以上あって、モデルだけでは見分けられないとき)。ti = 載せているタスク */
const kaiGyou = (i, na, ti = '') => { const m = moH(i); return `<a class="mzi-k${hata(i) ? ' ugo1' : aru(i) ? '' : ' toji'}" href="${kaiL(i)}" data-f="mzk-${ti}-${i}"${IP ? '' : ` data-hk1="${i}" title="${aru(i) ? '会話を開く' : '閉じた会話を開く'}: ${esc(naOf(i))}"`} aria-label="会話を開く: ${esc(naOf(i))}">${ai(moOf(i)[0], 20, hata(i) ? 1 : 0)}<span class="w">${na || !m ? `<b>${esc(naOf(i))}</b>` : ''}${m ? `<small>${m}</small>` : ''}</span>${imaKai(i)}${IC.next}</a>`; };
const tantouIp = (g, t) => { const l = junS(t.ka), a = l.filter(aru), d = a.length ? a.slice(0, 3) : l.slice(0, 1), n = l.length - d.length; return d.map(i => kaiGyou(i, d.length > 1, t.id)).join('') + (a.length > 3 ? `<a class="mzi-ho" href="#goal/${g}/t-${t.id}">ほか ${n} 本</a>` : '') || (['mada', 'tomari'].includes(tj(t)) ? `<button class="mzi-k nashi" data-mz="men1" data-v="tsuke" data-g="${g}" data-i="${t.id}">${IC.plus}<span class="w">担当がいない</span><span>会話を付ける</span></button>` : ''); };

/* ---------- 1 行 ---------- */
const tenB = (g, t, v = 'task') => `<button class="mzi-te" data-mz="men1" data-v="${v}" data-g="${g}" data-i="${t.id}" data-f="mze-${t.id}"${IP ? '' : ' title="状態・担当・まとまりを直す"'} aria-label="「${esc(t.n)}」を整える">${IC.ten3}</button>`;
/* 題の右に置く、いちばん新しい成果物の絵。コードと文書の名前は、題を押した先に全部ある */
const miruIp = t => { const l = monoA(t).filter(x => MIRU_.test(x[1])); return l.length ? `<div class="mzi-m">${monoE(...l[0])}${l.length > 1 ? `<small>ほか ${l.length - 1}</small>` : ''}</div>` : ''; };
const taskLi = (g, t, oya) => { const j = tj(t), mo = miruIp(t), o = oya && taskL(g).find(x => x.id === t.oya), w = `${j === 'aite' && t.who ? `${esc(t.who)}を待っている。` : ''}${hi(t.w)}`;
  return `<li class="mzi-t t-${j}${IP ? '' : `${tkIma() === t.id ? ' on' : ''}${hitT(t) ? ' hit' : ''}" data-tk="${g}/${t.id}`}"><div class="mzi-a"><a href="#goal/${g}/t-${t.id}" data-f="mzt-${t.id}">${MASU[j]}<span>${o ? `<small>${mei(o.n)}</small>` : ''}<b><span class="vh">${GW[j]}: </span>${mei(t.n)}</b>${w ? `<small class="w"${IP ? '' : ` title="${w}"`}>${w}</small>` : ''}</span></a>${mo}${tenB(g, t)}</div><div class="mzi-tn">${tantouIp(g, t)}</div></li>`; };
const orime1 = (k, on, na, migi, cls = '') => `<button class="mzi-o ${cls}" data-mz="tatamu1" data-i="${k}" data-f="mzo-${k}" aria-expanded="${on}">${IC.mihari}<b>${na}</b>${migi}</button>`;
const sumiIp = (k, w, ts, f) => { const on = ttAke(k, []); return ts.length ? `<li class="mzi-s1">${orime1(k, on, `${w} ${ts.length}`, on ? '' : `<span class="r">${ts.map(t => mei(t.n)).join('、')}</span>`, 'sumi')}${on ? f() : ''}</li>` : ''; };
/* 稼働中のセッションの、動く会社のアイコン。3 つまで並べ、残りは数で出す */
const ugoI = l => { const a = [...new Set(l)].filter(hata); return kadouA(a, ''); };
/* 動くアイコンが出ているときは、「作っている」の数は出さない (同じ事を 2 回言わない) */
const kazuI = l => ['you', 'tomari', ...(l.some(t => t.ka.some(hata)) ? [] : ['ai'])].map(j => [j, l.filter(t => tj(t) === j).length]).filter(x => x[1]).map(([j, n]) => `<span class="t-${j}" aria-label="${GW[j]} ${n}">${MASU[j]}${n}</span>`).join('');
/* まとまり 1 つ。o = まとまりのタスク。まとまりに入っていないタスクは、o なしで 1 つに集める */
const matoIp = (g, o, l) => { const k = `${g}/${o?.id || 'hoka'}`, on = ttAke(k, l) || (!IP && l.some(hitT)), nk = gjJun(l.filter(t => tj(t) !== 'done')), s = l.filter(t => tj(t) === 'done');
  return `<section class="mzi-g"${IP ? '' : ` data-oy="${g}/${o?.id || ''}"`}><h3>${orime1(k, on, o ? mei(o.n) : 'そのほかのタスク', `<span class="k">${ugoI(l.flatMap(t => t.ka))}${kazuI(l)}</span>`)}${o ? tenB(g, o, 'oya') : ''}</h3>${on ? `<ul>${nk.map(t => taskLi(g, t)).join('')}${sumiIp(`${k}/sumi`, '済み', s, () => `<ul>${s.map(t => taskLi(g, t)).join('')}</ul>`)}</ul>` : ''}</section>`; };
/* PC では、つかんでタスクに重ねると担当に付き、左のゴールに重ねるとそのゴールへ移る */
const HK1 = i => IP ? '' : ` data-hiku="kaiwa/${i}" draggable="true" title="会話を開く。つかんでタスクに重ねると、担当に付く"`;
const seTsuke = (g, i) => { const w = TK.tsukem?.includes(i) ? '最初の報告が届いたら、付けるタスクを選ぶ' : marume(tanonda(SK_.get(i))[0], 60); return `<li class="mzi-f"><a href="#seki/${i}" data-f="mzf-${i}"${HK1(i)}>${ai(moOf(i)[0], 18, hata(i) ? 1 : 0)}<span><b>${esc(naOf(i))}</b>${w && w !== naOf(i) ? `<small>${esc(w)}</small>` : ''}<small class="m">${moH(i) ? `<span>${moH(i)}</span>` : ''}${imaKai(i)}</small></span></a><button class="bt" data-mz="men1" data-v="furi" data-g="${g}" data-i="${i}" aria-label="「${esc(naOf(i))}」をタスクに付ける">付ける</button></li>`; };
const furiIp = g => { const s = tsukeL(g), l = furiL(g).filter(i => !s.includes(i)), k = `${g}/furi`, on = ttAke(k, []); return l.length ? `<section class="mzi-g furi"><h3>${orime1(k, on, 'タスクに付いていないセッション', `<span class="k">${ugoI(l)}<em>${l.length}</em></span>`)}</h3>${on ? `<ul>${l.map(i => seTsuke(g, i)).join('')}</ul>` : ''}</section>` : ''; };

/* ---------- 頭。状態のボタンを押すと、その状態のタスクだけになる ---------- */
const SHIBOF = {kasa:kasaT, nai:naiT}, shiboF = k => SHIBOF[k] || (t => tj(t) === k);
/* 数を縦にそろえるため、iPhone の絞り込みは短い見出しにする。読み上げは短い表示名と件数。 */
const ipGoalHead = {tomari:'停止中', ai:'作成中', kasa:'担当重複'};
const shiboC = g => { const l = haG(g), n = kazuT(g), te = IP ? teiG(g).length : 0, c = (k, w, m) => m || MZ.shibo === k ? `<button class="mzi-c" data-mz="shibo" data-i="${k}" aria-pressed="${MZ.shibo === k}"${IP && !GD_LAYOUT.tablet ? ` aria-label="${ipGoalHead[k] || w} ${m}件"` : ''}>${IP && !GD_LAYOUT.tablet ? ipGoalHead[k] || w : (MASU[k] || '') + w}<b>${m}</b></button>` : '';
  return `<div class="mzi-ch" role="group" aria-label="タスクを絞る">${['you', 'tomari', 'ai', 'aite'].map(k => c(k, GW[k], n[k])).join('')}${c('nai', '担当なし', l.filter(naiT).length)}${c('kasa', '担当の重なり', l.filter(kasaT).length)}${te ? `<button class="mzi-c" data-mz="teihe">整理の案<b>${te}</b></button>` : ''}</div>`; };
function atamaHtml(g){
  const l = haG(g.id);
  return `${seiDai(g)}${gwAtama(g)}${l.length ? shiboC(g.id) : ''}${seiMoto(g)}`;
}
const matoL = g => { const o = oyaL(g), a = o.filter(t => koOf(g, t).length).map(t => [t, koOf(g, t)]), h = o.filter(t => !koOf(g, t).length); return [...a, ...(h.length ? [[null, h]] : [])]; };
function taskHyou(g){
  const ue = gwUe(); if (IP && MZ.gwip && !MZ.shibo) return ue + gwIp(g);
  if (!taskL(g).length) return ue + tsukeHtml(g) + kaiwaIp(g);
  if (MZ.shibo) { const l = gjJun(haG(g).filter(shiboF(MZ.shibo))); return `${ue}<ul class="mzi-sl">${l.map(t => taskLi(g, t, 1)).join('') || '<li class="nai">当たるタスクは無い</li>'}</ul>`; }
  const m = matoL(g), zumi = m.filter(x => x[0] && x[1].every(t => tj(t) === 'done')), nk = m.filter(x => !zumi.includes(x)).map((x, i) => [Math.min(...x[1].map(gj)), x[0] ? i : 1e3, x]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(x => x[2]);
  const ke = nk.map(([o, l]) => [`${g}/${o?.id || 'hoka'}`, l]), aki = ke.some(([k, l]) => ttAke(k, l));
  const zb = ke.length > 1 ? `<button class="lk" data-mz="zenbu1" data-g="${g}" data-i="${aki ? 0 : 1}">${aki ? '全部閉じる' : '全部開く'}</button>` : '';
  const phone = IP && !GD_LAYOUT.tablet;
  const tabs = phone ? `<div class="mzi-h"><h2 class="vh">タスク</h2>${ue}${zb}</div>` : ue;
  return `${tabs}${tsukeHtml(g)}${IP ? furiIp(g) + (phone ? '' : `<div class="mzi-h"><h2>タスク</h2>${zb}</div>`) : `<div class="mzi-h">${zb}<span class="sp"></span>${wakeB(g)}</div>${furiIp(g)}`}
  ${m.length === 1 && !m[0][0] ? `<ul class="mzi-sl">${gjJun(m[0][1].filter(t => tj(t) !== 'done')).map(t => taskLi(g, t)).join('')}${(s => sumiIp(`${g}/sumi`, '済み', s, () => `<ul>${s.map(t => taskLi(g, t)).join('')}</ul>`))(m[0][1].filter(t => tj(t) === 'done'))}</ul>` : nk.map(x => matoIp(g, ...x)).join('')}
  ${zumi.length ? `<ul class="mzi-zu">${sumiIp(`${g}/zen`, '済んだまとまり', zumi.map(x => x[0]), () => zumi.map(x => matoIp(g, ...x)).join(''))}</ul>` : ''}${tasuHtml(g)}${shitaG(g)}`;
}
/* まだタスクに分けていないゴール。会話を並べ、AI に分けてもらうボタンを置く */
const kaiwaIp = g => { if (MZ.yomenu) return `<div class="mz-mb"><p>${IC.chuui}タスクを読めない。自動で読み直している</p></div>${shitaG(g)}`;
  const l = seOf(g).slice().reverse().map(s => s.id), h = hirakiG(g).filter(i => !l.includes(i)), z = [...h, ...l], y = matteru(g), M = KZ('mzk', 30);
  return `<div class="mz-mb"><p>${y ? `${IC.wait}AI が会話を読んで、タスクに分けている` : 'タスクにまだ分けていない'}</p>${y || !l.length ? '' : wakeB(g, 'bt teib')}</div>${z.length ? `<ul class="mzi-sl">${junS(z).slice(0, M).map(i => `<li class="mzi-f"><a href="${kaiL(i)}" data-f="mzf-${i}"${HK1(i)}>${ai(moOf(i)[0], 18, hata(i) ? 1 : 0)}<span><b>${esc(naOf(i))}</b><small class="m">${moH(i) ? `<span>${moH(i)}</span>` : ''}${imaKai(i)}</small></span>${IC.next}</a></li>`).join('')}</ul>${nokori('mzk', z.length - M)}` : ''}${tasuHtml(g)}${shitaG(g)}`; };

/* ---------- 整える面。下から出る。中で選ぶとすぐ反映し、面を閉じる (どれも「元に戻す」が付く) ---------- */
const MEN1 = document.createElement('dialog'); MEN1.id = 'mzS'; MEN1.tabIndex = -1; document.body.append(MEN1);
const men1T = () => taskL(MZ.men1.g).find(t => t.id === MZ.men1.i), okuT = (o, damaru) => { const m = MZ.men1, s = tkSaki(m.g, o.i ?? m.i); men1Shimau(); return tkOkuru({...o, ...s}, damaru); };
const men1Shimau = () => { if (MEN1.open) MEN1.close(); };
const eraGyou = (at, na, shita = '', e = '') => `<li><button ${at}>${e}<span><b>${na}</b>${shita ? `<small>${shita}</small>` : ''}</span></button></li>`;
const eraSe = (w, l) => l.length ? `<h3>${w}</h3><ul>${l.map(i => eraGyou(`data-m1="tsuke" data-s="${i}"`, esc(naOf(i)), `${moH(i)}　${imaKai(i)}`, ai(moOf(i)[0], 18, hata(i) ? 1 : 0))).join('')}</ul>` : '';
const MEN1H = {
  /* タスク 1 つ */
  task(g, t){ const st = [['ugo', '会話に合わせる'], ...['you', 'mada', 'aite', 'tomari', 'done'].map(k => [k, GW[k]])], o = matoL(g).filter(x => x[0] && x[0].id !== t.oya && tkSaki(g, x[0].id).g === tkSaki(g, t.id).g).length || t.oya;
    return [t.n, `<h3>状態</h3><div class="mzi-st" role="group" aria-label="状態">${st.map(([k, w]) => `<button data-m1="st" data-s="${k}" aria-pressed="${t.st === k}">${k === 'ugo' ? IC.ai : MASU[k]}${w}</button>`).join('')}</div>
    ${t.ka.length ? `<h3>担当の会話</h3><ul class="mzi-ka">${junS(t.ka).slice(0, 6).map(i => `<li>${kaiGyou(i, 1)}<button class="lk" data-m1="hazusu" data-s="${i}" aria-label="「${esc(naOf(i))}」を担当から外す">外す</button></li>`).join('')}</ul>` : ''}
    <ul class="mzi-so">${eraGyou('data-m1="v" data-s="tsuke"', '会話を付ける', '', IC.plus)}${o ? eraGyou('data-m1="v" data-s="utsu"', '別のまとまりに移す', '', IC.ya) : ''}${eraGyou('data-m1="hen"', '名前と終わりの条件を直す', '', IC.pen)}${eraGyou('data-m1="kesu" class="ke"', 'タスクを消す', '', IC.x)}</ul>`]; },
  /* まとまり */
  oya(g, t){ const n = koOf(g, t).length; return [t.n, `<ul class="mzi-so">${eraGyou('data-m1="tasu"', 'この中にタスクを足す', '', IC.plus)}${eraGyou('data-m1="hen"', '名前と終わりの条件を直す', '', IC.pen)}${eraGyou('data-m1="kesu" class="ke"', 'まとまりを消す', n ? `中のタスク ${n} 個も消える` : '', IC.x)}</ul>`]; },
  /* タスクに付ける会話を選ぶ */
  tsuke(g, t){ const a = hirakiG(g).filter(i => !t.ka.includes(i)), f = new Set(furiL(g)), b = junS([...SK_.keys()].filter(i => !t.ka.includes(i) && !a.includes(i))), c = seOf(g).filter(s => !SK_.has(s.id) && !t.ka.includes(s.id)).slice(-20).reverse().map(s => s.id);
    return [`「${t.n}」に付ける会話`, eraSe('まだタスクに付いていない', a.filter(i => f.has(i))) + eraSe('ほかのタスクに付いている', a.filter(i => !f.has(i))) + eraSe('ほかのゴールで開いている', b) + eraSe('閉じた会話', c) || '<p class="nai">付けられる会話が無い</p>']; },
  /* 会話を付けるタスクを選ぶ */
  furi(g, _, i){ const gy = t => eraGyou(`data-m1="furi" data-s="${t.id}"`, mei(t.n), '', MASU[tj(t)]);
    return [`「${naOf(i)}」を付けるタスク`, `<ul class="mzi-so">${eraGyou('data-m1="atara"', 'この会話を新しいタスクにする', '', IC.plus)}</ul>${matoL(g).map(([o, l]) => [o, gjJun(l.filter(t => tj(t) !== 'done'))]).filter(x => x[1].length).map(([o, l]) => `<h3>${o ? mei(o.n) : 'そのほかのタスク'}</h3><ul>${l.map(gy).join('')}</ul>`).join('')}`]; },
  utsu(g, t){ const l = matoL(g).filter(x => x[0] && x[0].id !== t.oya && tkSaki(g, x[0].id).g === tkSaki(g, t.id).g); return [`「${t.n}」の移し先`, `<ul class="mzi-so">${l.map(([o, k]) => eraGyou(`data-m1="utsu" data-s="${o.id}"`, mei(o.n), `タスク ${k.length}`)).join('')}${t.oya ? eraGyou('data-m1="utsu" data-s=""', 'まとまりから出す') : ''}</ul>`]; }
};
function men1Kaku(){
  const {v, g, i} = MZ.men1, t = v === 'furi' ? null : men1T(); if (v !== 'furi' && !t) { men1Shimau(); return; }
  const [na, h] = kakuAida(() => MEN1H[v](g, t, i)); MEN1.setAttribute('aria-label', na);
  MEN1.innerHTML = `<div class="mzi-ha"><header><h2>${mei(na)}</h2><button class="lk" data-m1="${MZ.men1.mae ? 'v' : 'yame'}" data-s="${MZ.men1.mae || ''}">${MZ.men1.mae ? '戻る' : '閉じる'}</button></header><div class="mzi-na">${h}</div></div>`;
  MEN1.querySelectorAll('[data-kei]').forEach(e => { const z = sekiOf(e); if (z) e.textContent = kei(z); }); if (!IP && MEN1.open) men1Iti();
}
MACT.men1 = (i, b) => { MZ.men1 = {v:b.dataset.v, g:b.dataset.g, i}; men1Kaku(); if (!MEN1.open) MEN1.showModal(); if (!IP) men1Iti(b); MEN1.focus(); };
MACT.tatamu1 = (i, b) => { const ake = b.getAttribute('aria-expanded') !== 'true'; ttOku(i, ake); ttNokosu(); draw(1); const n = $(`[data-f="mzo-${CSS.escape(i)}"]`); if (!n || n.getAttribute('aria-expanded') !== String(ake) || !ugokuka()) return;
  n.querySelector('.ic')?.animate([{transform:ake ? 'rotate(-90deg)' : 'none', offset:0}], {duration:160, easing:'ease-out'}); if (ake) for (let e = (n.closest('h3') || n).nextElementSibling; e; e = e.nextElementSibling) deru(e, -6, 200); };
MACT.zenbu1 = (i, b) => { const g = b.dataset.g; matoL(g).forEach(([o, l]) => { if (!o || l.some(t => tj(t) !== 'done')) ttOku(`${g}/${o?.id || 'hoka'}`, +i); }); ttNokosu(); draw(1); };
const M1 = {
  yame:men1Shimau, v:s => { const m = MZ.men1; MZ.men1 = {...m, v:s, mae:m.mae ? '' : m.v}; men1Kaku(); },
  st:s => { if (men1T()?.st === s) men1Shimau(); else okuT({k:'naosu', t:{st:s}}); }, utsu:s => { const g = MZ.men1.g; okuT({k:'naosu', t:{oya:s && tkSaki(g, s).i}}); },
  tsuke:s => okuT({k:'tantou', s, on:1}), hazusu:s => okuT({k:'tantou', s, on:0}), kesu:() => okuT({k:'kesu'}),
  furi:s => { const m = MZ.men1; okuT({k:'tantou', i:s, s:m.i, on:1}); }, atara(){ const m = MZ.men1; men1Shimau(); tkOkuru({k:'tasu', g:m.g, oya:'', n:naOf(m.i).slice(0, 60), s:m.i}); },
  hen(){ const {g, i} = MZ.men1; men1Shimau(); go(`goal/${g}/t-${i}`); setTimeout(() => { MACT.hen(`${g}/${i}`); }, 60); },
  tasu(){ const {g, i} = MZ.men1; men1Shimau(); MACT.tasu(g); MZ.kaki.oya = i; draw(1); const e = $('.mz-ta2 select'); if (e) e.value = i; $('.mz-ta2')?.scrollIntoView({block:'center'}); }
};
MEN1.addEventListener('click', e => { if (e.target === MEN1) { men1Shimau(); return; } if (e.target.closest('a')) { men1Shimau(); return; } const b = e.target.closest('[data-m1]'); if (b) M1[b.dataset.m1](b.dataset.s, b); });
addEventListener('hashchange', men1Shimau);

/* ---------- 会話へ行って、同じ場所へ戻る ----------
   MZ.kara = {i 開いた会話, h 元の画面}。会話の左上の「戻る」が、元のゴールかタスクになる (iPhone は iphone3.js の drawBar、PC は gorupc.js の karaL)。MZ.modo = 戻ったときのスクロールの位置 */
const okuriE = () => $(IP ? '#men' : '#mzT');
let lastTaskView;
document.addEventListener('click', e => {
  if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.defaultPrevented) return;
  const link = e.target.closest('a[href^="#"]');
  if (!link) return;
  const m = /^#(?:seki|kaiwa)\/([^/]+)/.exec(link.getAttribute('href'));
  if (!link.closest('.mz-w, #mzS')) {
    // 稼働中やログから入り直したら、その前に開いたタスクを戻り先にしない。
    if (link.closest('#ima, #gd-index, #tabs, #you') || (m && R().v === 'log')) {
      MZ.kara = null;
      lastTaskView = null;
    }
    return;
  }
  const h = location.hash.slice(1), el = okuriE();
  if (m) MZ.kara = {i:m[1], h};
  if (!el) return;
  if (m && tkIma()) lastTaskView = {h, y:el.scrollTop};
  else if (IP ? !tkIma() : m) MZ.modo = {h, y:el.scrollTop};
}, true);
addEventListener('hashchange', () => {
  const h = location.hash.slice(1);
  if (h === 'goal' || !['goal','seki','kaiwa'].includes(R().v)) {
    MZ.modo = lastTaskView = null;
    return;
  }
  const task = lastTaskView?.h === h, m = task ? lastTaskView : MZ.modo;
  if (m?.h !== h) return;
  if (task) lastTaskView = null;
  else MZ.modo = null;
  requestAnimationFrame(() => {
    const el = okuriE();
    if (el && location.hash.slice(1) === h) el.scrollTop = m.y;
  });
});

/* ========== ゴールの「稼働中」の数え方と、このゴールのこと (決まったこと・前提・成果物・使う skill) ==========
   TK.wiki = ゴール → {ima, hi, kime, mae}。タスクを分ける AI が書く / TK.kazu = ゴール → {tok, skill}。会話の記録から数える (どちらも kinou/gowiki.py)
   PC は右の欄、iPhone は「タスク」と切り替えて出す */
const gwW = g => TK.wiki?.[g], gwK = g => TK.kazu?.[g];

/* 稼働中のセッションを、AI の会社ごとにアイコン 1 つと数で出す。動かすアイコンは 1 社 1 つだけ */
const gwKazoe = l => { const m = new Map(); l.forEach(a => m.set(a, (m.get(a) || 0) + 1)); return [...m].sort((a, b) => b[1] - a[1]); };
const gwAi = (m, w, u) => m.map(([a, n]) => `<span>${ai(a, w, u)}<b>${n}</b></span>`).join('');
/* 稼働中のセッションの持ち主。2 つのゴールに付いていても 1 か所でだけ数え、合計を画面の「稼働中」と合わせる。決めたゴールを先に、無ければタスクの担当のゴール */
const gwNushi = () => memo('gwn', () => new Map(SE.filter(z => hata(z.id)).map(z => { const l = G.filter(g => hirakiG(g.id).includes(z.id)); return [z.id, (l.find(g => kaiwaG(z, g.id)) || l[0])?.id || (mitei(z.id) ? 'mitei' : '')]; })));
const gwHata = g => [...gwNushi()].filter(x => x[1] === g).map(x => x[0]);
const kadouA = (l, na = '稼働中') => { const m = gwKazoe(l.filter(hata).map(i => moOf(i)[0])), n = m.reduce((s, x) => s + x[1], 0); return n ? `<span class="gw-kd" role="img" aria-label="稼働中 ${n} (${m.map(x => x.join(' ')).join('、')})">${na}${gwAi(m, 14, 1)}</span>` : ''; };
/* 稼働中のセッションが裏で動かしているエージェント */
const gwUra = l => { const m = gwKazoe(l.filter(hata).flatMap(i => (SK_.get(i)?.ag || []).filter(x => x.u).map(x => x.a))); return m.length ? `<span class="gw-ur" role="img" aria-label="エージェント ${m.map(x => x.join(' ')).join('、')}">エージェント${gwAi(m, 14, 0)}</span>` : ''; };

/* トークン数。この 7 日に、このゴールの会話が新しく読んだ分と書いた分 */
const gwMan = n => n >= 1e8 ? `${(n / 1e8).toFixed(1)}億` : n >= 1e4 ? `${Math.round(n / 1e4).toLocaleString()}万` : n.toLocaleString();
const gwTok = (g, u) => { const t = gwK(g)?.tok, n = t ? Object.values(t).reduce((a, b) => a + b, 0) : 0; return n ? `<span class="gw-tk" title="${Object.entries(t).map(([a, x]) => `${a} ${gwMan(x)}`).join('、')}。新しく読んだ分と書いた分。キャッシュの読み直しと、裏で動かした Codex の分は入っていない">この 7 日 <b>${gwMan(n)}</b>${u ? '' : ' トークン'}</span>` : ''; };

/* ---------- 頭。終わりの条件・いま・稼働中 ---------- */
const gwAtama = (g, migi = '') => { const b = TBM.get(g.id), w = gwW(g.id), l = gwHata(g.id), k = kadouA(l, ''), t = gwTok(g.id, !k), r = (k, v) => v ? `<div><dt>${k}</dt><dd>${v}</dd></div>` : '';
  const h = r('終わりの条件', b?.owari ? mei(b.owari) : '') + r(`いま<small>${w?.hi}</small>`, w?.ima ? hi(w.ima) : '') + r('期日', g.due ? `<b>${hi(g.due)}</b>` : '') + r(k ? '稼働中' : 'トークン', k || t ? `<span class="gw-sj">${k}${gwUra(l)}${t}</span>` : '');
  return h || migi ? `<div class="gw-dw"><dl class="gw-dl">${h}</dl>${migi}</div>` : ''; };

/* ---------- 中身 ---------- */
/* 決まったこと。AI が書いた物が無いゴールは、選択肢で答えた物を出す */
const gwKime = g => { const l = gwW(g)?.kime; if (l?.length) return l.map(x => `<li><a href="#kaiwa/${x.i}/${Math.round(x.t)}" title="「${esc(x.moto)}」"><span>${mei(x.w)}</span><time>${dd(x.t)}</time></a></li>`);
  return seOf(g).flatMap(s => kotaL(s.id)).sort((a, b) => b.t - a.t).slice(0, 5).map(x => `<li><a href="#kaiwa/${x.i}/${Math.round(x.t)}" title="${esc(x.q)}"><span>${esc(marume(x.w, 60))}<small>${esc(marume(x.q, 54))}</small></span><time>${dd(x.t)}</time></a></li>`); };
const gwMae = g => (gwW(g)?.mae || []).map(x => `<li>${x.f ? `<button data-ookii="${x.f}" data-na="${esc(x.na)}"><span>${mei(x.w)}<small>${esc(x.na)}</small></span></button>` : `<span>${mei(x.w)}</span>`}</li>`);
/* 成果物。このゴールの会話が報告に出したファイル。同じ名前の版は、新しい 1 つだけ */
const gwNa = n => naDe(n).replace(/\.[a-z0-9]+$/i, '').replace(/[_ -]?(?:v?\d+(?:\.\d+)*版?|\d{6,8}|最終|確定)$/gi, '');
const gwMonoL = g => memo('gwm' + g, () => { const m = new Map(); [...new Set([...seOf(g).map(s => s.id), ...hirakiG(g)])].forEach(i => SK[i]?.rep && kaiwaFairu(SK[i]).forEach(([t, j, n]) => { if (!seika([j, n])) return; const k = gwNa(n); if (!(m.get(k)?.t >= t)) m.set(k, {i:j, n, t}); })); return [...m.values()].sort((a, b) => b.t - a.t); });
const gwMono = (g, M) => { const l = gwMonoL(g), k = `${g}/gwm`, on = MZ.ake.has(k), h = kiAll(g).length; return l.length ? `<ul class="gw-mo">${l.slice(0, on ? 60 : M).map(x => `<li><button data-ookii="${x.i}" data-na="${esc(x.n)}">${chibi(['f', x.i, x.n])}<span>${esc(naDe(x.n))}</span><time>${maeW(x.t)}</time></button></li>`).join('')}</ul>${l.length > M || h ? `<button class="lk" data-mz="ake" data-i="${k}" aria-expanded="${on}">${on ? '新しい物だけにする' : '全部見る'}</button>` : ''}${on && h ? `<h4>版の経過</h4>${seikaL(g)}` : ''}` : h ? seikaL(g) : ''; };
/* 1 回だけ使った skill は、このゴールの決まった使い方とは言えないので出さない */
const gwSkill = g => (gwK(g)?.skill || []).filter(x => x[1] > 1).slice(0, 6).map(([s, n]) => `<button data-mz="kaku" data-w="/${esc(s)} " title="書く欄に入れる (このゴールで ${n} 回使った)">/${esc(s)}</button>`).join('');
const gwKu = (na, c, h) => h ? `<section class="gw-s ${c}"><h3>${na}</h3>${h}</section>` : '', gwUl = l => l.length ? `<ul class="gw-l">${l.join('')}</ul>` : '';
const gwNaka = (g, M) => gwKu('決まったこと', 'k', gwUl(gwKime(g))) + gwKu('前提', 'z', gwUl(gwMae(g))) + gwKu('成果物', 'm', gwMono(g, M)) + gwKu('使う skill', 's', (h => h && `<div class="gw-sk">${h}</div>`)(gwSkill(g)));

/* ---------- 置き場所 ---------- */
const GWNAI = '<p class="mz-sub">決まったこと・前提・成果物は、まだ無い</p>';
/* iPhone。タスクの上の切り替え */
const gwUe = () => IP ? `<div class="sg gw-ip" role="group" aria-label="出す物"><button data-mz="gwip" data-i="" aria-pressed="${!MZ.gwip || !!MZ.shibo}">タスク</button><button data-mz="gwip" data-i="1" aria-pressed="${!!MZ.gwip && !MZ.shibo}">決まったこと・前提・成果物</button></div>` : '';
const gwIp = g => `<section class="gw gw-b">${gwNaka(g, 4) || GWNAI}</section>`;
MACT.gwip = i => { MZ.gwip = !!i; if (i) MZ.shibo = ''; draw(1); };
/* PC。右の欄 */
const gwMigi = g => `<section class="gw gw-b">${gwNaka(g, innerWidth > 1700 ? 6 : 4) || GWNAI}</section>`;
