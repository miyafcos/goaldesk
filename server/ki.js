/* ---------- ゴールの成果物の木と、ゴールの画面の入口。左の並びとタスクの表は gorumen.js ----------
   上の物ができるのに、下の物が要る。同じ物が 2 つの親の下に出てもよい。
   状態は縮小の絵と印で見せる: 動く場面 = いま作っている / 実物 = できた版がある / 点線の空き枠 = まだ無い */
const kiOf = g => { const l = KI[g] || [], ari = new Set(hira(l)); return [...(NARABI[g] || []).filter(k => !ari.has(k)), ...l]; };
const kiAll = g => [...new Set(hira(kiOf(g)))].filter(k => I[k]);
const liveOf = k => SE.find(z => z.item === k);
/* 席の新しい報告が届いている成果物も「要確認」 */
const jou = k => JUN.includes(k) || JUN.some(j => I[j].seki && sekiN(I[j].seki)?.item === k) ? 'you' : liveOf(k) ? 'ai' : ['done', 'aite', 'yame'].includes(I[k].st) ? I[k].st : ['ai', 'you'].includes(I[k].st) ? 'tomari' : 'mada';
const banOf = k => JUN.includes(k) ? k : JUN.find(j => I[j].seki && sekiN(I[j].seki)?.item === k) || k;
const ariE = k => (KUSARI[k] || []).some(e => e[0] === 'v');
const kiE = k => { const z = liveOf(k); return `<span class="eb">${z && jou(k) === 'ai' ? sceneHtml(z) : ariE(k) ? chibi(kaoOf(k)) : '<span class="cb aki" aria-hidden="true"></span>'}</span>`; };
const UGO = '<i class="ugo" aria-hidden="true"><u></u><u></u><u></u></i>';
const kiM = k => { const it = I[k], j = jou(k);
  return j === 'you' ? `<b class="iso" data-itsu="${banOf(k)}"></b>${IC.you}<span class="vh">要確認</span>` : j === 'ai' ? `<time data-kei="${liveOf(k).id}"></time>${IC.ai}<span class="vh">AI が作っている</span>` : j === 'done' ? `${IC.sumi}<span class="vh">済み</span>` : j === 'yame' ? `${IC.yame}<span>やめた</span>` : `<span>${hi(it.when || '')}</span>${IC[j]}<span class="vh">${{aite:'ほかの人を待っている', tomari:'AI が止まっている', mada:'これから'}[j]}</span>`; };
const kiLi = (g, x, d) => { const [k, kids] = Array.isArray(x) ? x : [x, []]; if (!I[k]) return ''; const z = liveOf(k), j = jou(k);
  return `<li class="ke j-${j}" style="--d:${d}"${z ? ` data-seat="${z.id}"` : ''}><a href="#goal/${g}/${k}"${R().b === k ? ' aria-current="page"' : ''} data-f="ki-${g}-${k}">${kiE(k)}<span class="na">${mei(I[k].name)}</span><span class="ji">${kiM(k)}</span>${['mada', 'tomari'].includes(j) && I[k].matsu ? `<small class="ma">${hi(I[k].matsu)}</small>` : j === 'aite' ? `<small class="ma">${esc(I[k].who)}を待っている</small>` : ''}</a>${kids.length ? `<ul>${kids.map(y => kiLi(g, y, d + 1)).join('')}</ul>` : ''}</li>`; };
/* 状態の印と、その名前 */
const MASU = {done:IC.sumi, you:IC.you, ai:IC.ai, aite:IC.aite, tomari:IC.tomari, mada:IC.mada, yame:IC.yame};
/* 稼働中のセッションの数。成果物の印とは別に数える。数え方は左の「稼働中」と同じで、動きなしと止めた物は入れない
   sekiG = そのゴールのセッション (成果物に付いていない物も入れる)、sekiM = ゴール未定のセッション */
const kadou = z => !shizuka(z) && z.st !== 'tome', kadouJun = l => [...l.filter(kadou), ...l.filter(z => !kadou(z))];
const sekiG = g => kadouJun(SE.filter(z => kaiwaG(z, g) || I[z.item]?.g === g)), sekiM = () => kadouJun(SE.filter(z => mitei(z.id)));
const kadouN = l => { const n = l.filter(kadou).length; return n ? `<span class="kdn">稼働中 ${n}</span>` : ''; };
const sekiNa = z => `<a class="nama" href="#seki/${z.id}" data-seat="${z.id}">${sceneHtml(z)}<span><b>${ai(z.ai)}<span class="nmi">${esc(z.t)}</span></b><span data-say></span><small>動き始めて <time data-kei></time>${I[z.item] ? `　${mei(I[z.item].name)}` : ''}</small></span></a>`;
/* ---------- ゴール 1 つ ---------- */
const aida = (s, a, b) => s.seg.reduce((n, [x, y]) => n + Math.max(0, Math.min(y, b) - Math.max(x, a)), 0);
function kusariHtml(id){
  const c = kusariOf(id); let h = '';
  c.forEach((e, n) => { const p = c[n - 1];
    if (e[0] === 'y') h += kotoba(e[2], e[3], e[1], e[4] === '赤字' ? 'aka' : '', e[5]);
    else { const s = p && p[0] === 'y' && SK[p[3]], m = s ? Math.max(1, aida(s, p[1], e[1])) : 0; if (s) { const w = Math.round(Math.min(118, 34 + 16 * Math.log2(m + 1))); h += `<span class="ob2" title="AI の作業 ${naga(m)}">${obi(s, posOf(s, p[1]), Math.max(posOf(s, e[1]), posOf(s, p[1]) + .02), w, 26)}<small>${naga(m)}</small></span>`; }
      h += `<button class="vr" data-zoom="${id}/${n}">${chibi(e[3])}<span>${esc(e[2])}</span><time>${dt(e[1])}</time></button>`; } });
  return h;
}
const imaHtml = k => { const it = I[k], z = liveOf(k), j = jou(k), b = I[banOf(k)], st = it.steps.find(s => s[0] === 'you');
  return `<div class="im">${j === 'you' ? `<a class="you" href="#ban/${banOf(k)}"><b>${hi(b.seki ? b.q || '報告が届いた' : st?.[1] || '見て決める')}</b><span>${IC.you}要確認　<time data-itsu="${banOf(k)}"></time></span></a>` : ''}${z ? `<a class="ai" href="#seki/${z.id}" data-seat="${z.id}">${j === 'you' ? '' : sceneHtml(z)}<span class="l">${ai(z.ai, 14)}<b data-say></b></span></a>` : ''}${j !== 'you' && !z ? j === 'done' ? `<span class="done">${IC.sumi}済み</span>` : `<span class="mada">${IC[j]}${j === 'aite' ? `${esc(it.who)}を待っている` : j === 'yame' ? 'やめた' : j === 'tomari' ? 'AI が止まっている' : 'これから'}<small>${madeH(it.when)}</small></span>` : ''}</div>`; };
/* 中身は taskosu.js の taskEgaku が、頭・表・右の欄に分けて描く。ここで全部を作り直すと、送った所と書きかけが元に戻るため */
const MZWAKU = '<div class="mz-w"><header id="mzH"></header><div class="mz-2"><section id="mzT" aria-label="タスク"></section><aside id="mzM" aria-label="整理の案と、タスクの中身"></aside></div></div>';
function goalHtml(id){
  if (R().a === 'mitei') return miteiHtml(); if (R().a === 'atarashii') return atarashiiHtml(); if (R().a === 'seiri') return seirianHtml(); if (R().a === 'botan') return botanHtml(); if (!id) return IP ? `<div class="mz-ki">${kiHtml()}</div>` : '<div class="goal"><p class="nai">開いているゴールは無い。左の「新しいゴール」か「過去の会話から整える」で作るか、「閉じたゴール」から開く</p></div>'; if (S.sei?.g === id) return seigHtml(GN[id]);
  return MZWAKU;
}
/* ゴールの成果物の一覧。左から、これまで → いま。iPhone では木のまま並べる */
const seikaL = id => IP ? `<ul class="ki2">${kiOf(id).map(y => kiLi(id, y, 0)).join('')}</ul>` : `<ul class="gy">${kiAll(id).map(k => `<li${kusariOf(k).length ? '' : ' class="kara1"'}><div class="nm" data-hiku="mono/${k}" draggable="true"><a href="#goal/${id}/${k}"><b>${mei(I[k].name)}</b></a></div>${imaHtml(k)}<div class="ks" data-k="${k}" role="group" aria-label="${esc(I[k].name)}のこれまで"><div>${kusariHtml(k)}</div></div></li>`).join('')}</ul>`;
const kaiwaL = id => { const ss = seOf(id), n = KZ('kl', 30); return `<div class="kl"><ul>${ss.slice().reverse().slice(0, n).map(s => `<li data-hiku="kaiwa/${s.id}" draggable="${!IP}"><a href="#kaiwa/${s.id}"><b>${esc(s.t)}</b><span>${obi(s, 0, 1, 220, 22)}</span><small>指示 ${s.say.length}　${naga(s.act)}</small><time>${dt(s.b)}</time></a></li>`).join('')}</ul>${nokori('kl', ss.length - n)}</div>`; };

/* ---------- 成果物 1 つ ---------- */
const danIma = it => ([w, x, t]) => { const j = jou(it.id), saki = w !== 'done' && (j === 'mada' || (w === 'you' && j !== 'you') || (w === 'ai' && !liveOf(it.id))); return saki ? [w === 'ai' && j === 'tomari' ? 'tomari' : 'mada', w === 'you' && !x.includes('あなた') ? 'あなたが' + x : x, t] : [w, x, t]; };
const stepsHtml = it => it.steps?.length ? `<ol class="st">${it.steps.map(danIma(it)).map(([w, x, t]) => `<li class="s-${w}">${MASU[w] || IC.mada}<span>${hi(x)}</span><time>${hi(t || '')}</time></li>`).join('')}</ol>` : '';
const kozuku = (g, k) => { let r = []; const f = l => l.forEach(x => { if (Array.isArray(x)) { if (x[0] === k) r = x[1].map(y => Array.isArray(y) ? y[0] : y); f(x[1]); } }); f(kiOf(g)); return r; };
/* 右の欄。いまの様子と、先に要る物、これからの段取り */
function atoHtml(g, k){
  const it = I[k], j = jou(k), z = liveOf(k), saki = kozuku(g, k).filter(x => I[x] && !['done', 'yame'].includes(jou(x)));
  const atama = z ? `<h2>AI が作っている</h2><a class="nama" href="#seki/${z.id}" data-seat="${z.id}">${sceneHtml(z)}<span><b>${ai(z.ai)}${esc(z.t)}</b><span data-say></span><small>動き始めて <time data-kei></time></small></span></a>` : j === 'done' ? `<h2 class="sumi">${IC.sumi}済み</h2>` : j === 'yame' ? '<h2>やめた</h2>' : j === 'aite' ? `<h2 class="sumi">${IC.aite}${esc(it.who)}を待っている</h2><p class="miru">${madeH(it.when)}</p>` : `<h2>${hi(it.matsu || (j === 'tomari' ? 'AI が止まっている' : 'まだ始まっていない'))}</h2>`;
  return `${atama}${saki.length ? `<h3>先に必要な物</h3><ul class="saki2">${saki.map(x => `<li class="ke j-${jou(x)}" style="--d:0"${liveOf(x) ? ` data-seat="${liveOf(x).id}"` : ''}><a href="#goal/${g}/${x}">${kiE(x)}<span class="na">${mei(I[x].name)}</span><span class="ji">${kiM(x)}</span></a></li>`).join('')}</ul>` : ''}${it.steps.length ? `<h3>段取り</h3>${stepsHtml(it)}` : ''}${(([l, n]) => yokoHtml(k, l[n]?.[0] === 'b'))(miruN(k))}`;
}
