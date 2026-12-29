/* ---------- ゴールの整理。まとめる・分ける・閉じる・新しく作る ----------
   PC: ゴールを別のゴールに重ねるとまとまり、会話か成果物をゴールに重ねると移る。「新しいゴール」に重ねると分かれる
   iPhone とキーボード: ゴールの題の横のボタンから、選んで決める
   S.sei = {k:'matome'|'wake', g:いまのゴール, sel:選んだゴール, ka:会話, mo:成果物, n:名前, q:絞る言葉} */
Object.assign(IC, {
  matome: sv('<path d="M2.250 3.250h2.250l4 4.750h5.250M2.250 12.750h2.250l4-4.750M11.250 5.500L13.750 8l-2.500 2.500"/>'),
  wake: sv('<path d="M2.250 8h4.250l3.250-4.250h3.500M6.500 8l3.250 4.250h3.500M11.250 1.750l2 2-2 2M11.250 10.250l2 2-2 2"/>'),
  shimau: sv('<path d="M2.750 2.750h10.500a1 1 0 0 1 1 1v2h-12.500v-2a1 1 0 0 1 1-1z" fill="currentColor" fill-opacity=".14"/><path d="M2.750 5.750v6a1.500 1.500 0 0 0 1.500 1.500h7.500a1.500 1.500 0 0 0 1.500-1.500v-6M6.500 8.750h3"/>')
});
/* ゴールの番号ではないアドレス。bokan = 整理、botan = bot を作る。seiIma = 書く欄を隠す画面。「分ける」と「過去の会話から整える」は、整理の指示を書くので隠さない */
const TOKU = ['mitei', 'atarashii', 'seiri', 'bokan', 'botan'], seiIma = () => { const r = R(); return r.v === 'goal' && (r.a === 'atarashii' || S.sei?.g === gid() && S.sei.k !== 'wake'); };
const seiKazu = g => `会話 ${seOf(g).length}　${(n => n ? '残り ' + n : NARABI[g]?.length ? '全部済み' : '成果物なし')(kiAll(g).filter(k => !['done', 'yame'].includes(jou(k))).length)}`;
const ck = on => `<i class="ck">${on ? IC.ok : ''}</i>`;
/* 左の一覧の上。会話か成果物を重ねると、分けて新しいゴールになる */
const seiUe = () => `<div class="git"><a class="bt" href="#goal/atarashii" data-shin${R().a === 'atarashii' ? ' aria-current="page"' : ''}>${IC.plus}<span>新しいゴール</span></a><a class="bt" href="#goal/seiri"${R().a === 'seiri' ? ' aria-current="page"' : ''}>${IC.hon}<span>過去の会話から整える</span>${(n => n ? `<b class="nk">${n}</b>` : '')(seiriNokori())}</a></div>`;
const seiShita = () => TOJIG.length ? `<details class="tojig"${S.tojiake ? ' open' : ''}><summary>閉じたゴール<b>${TOJIG.length}</b></summary><ul>${TOJIG.map(g => `<li><span><b>${mei(g.name)}</b><small>${seiKazu(g.id)}</small></span><button class="bt" data-hiraku="${g.id}">開く</button></li>`).join('')}</ul></details>` : '';
/* ゴールの題。続けて 2 回押すか、ペンで名前を直せる */
const seiDai = g => { const id = g.id, hen = S.gna === id; return `<div class="gh"><h1>${IC.hata}${hen ? `<form class="gnh" data-gnh="${id}"><input class="hen" aria-label="ゴールの名前" maxlength="60" value="${esc(g.name)}"><button class="bt teib">決定</button></form>` : `<span data-gna="${id}">${mei(g.name)}</span><button class="tep" data-gnp="${id}" aria-label="名前を直す" title="名前を直す (名前を続けて 2 回押しても直せる)">${IC.pen}</button>`}</h1>${IP ? '' : seiBt(g)}</div>`; };
const seiBt = g => { const id = g.id; return `<div class="ghb"><button class="bt" data-sei="matome">${IC.matome}まとめる</button><button class="bt" data-sei="wake"${seOf(id).length + kiAll(id).length > 1 ? '' : ' disabled'}>${IC.wake}分ける</button>${TOJIG.includes(g) ? `<button class="bt" data-hiraku="${id}">もう一度開く</button>` : `<button class="bt" data-gtoji="${id}">${IC.shimau}閉じる</button>`}</div>`; };
const seiMoto = g => g.moto?.length ? `<p class="gmo">まとめた物${g.moto.map(([i, n]) => `<span>${esc(n)}<button data-modoshi="${i}" aria-label="「${esc(n)}」を元に分ける">元に分ける</button></span>`).join('')}</p>` : '';
/* 下の帯。決める所 */
const seiObi = (n, naka, nomi) => `<div class="seib" role="group" aria-label="決める"><b class="sek">${n}</b>${naka}${nomi ? '' : '<button class="bt" data-act="seiyame">やめる</button>'}</div>`;
const seiNa = (v, ph) => `<input class="hen sein" data-sein aria-label="ゴールの名前" maxlength="60" placeholder="${ph}" value="${esc(v || '')}">`;

/* まとめる: ほかのゴールから選ぶ */
function matomeHtml(g){
  const s = S.sei, l = G.filter(x => x.id !== g.id).sort((a, b) => (b.kumi === g.kumi) - (a.kumi === g.kumi)), na = [g, ...l.filter(x => s.sel.has(x.id))];
  return `<header><h1>「${mei(g.name)}」に、どれをまとめる？</h1></header><ul class="seil gl2">${l.map((x, n) => `${n && x.kumi !== l[n - 1].kumi && (l[n - 1].kumi === g.kumi) ? '<li class="kiri" aria-hidden="true"></li>' : ''}<li><button class="ser" data-f="ser-${x.id}" data-sel="${x.id}" aria-pressed="${s.sel.has(x.id)}">${ck(s.sel.has(x.id))}<span><b>${mei(x.name)}</b><small>${seiKazu(x.id)}</small></span></button></li>`).join('')}</ul>
  ${seiObi(s.sel.size ? `${s.sel.size} つを選んだ` : '選んでいない', `${s.sel.size ? `<span class="naer">名前${na.slice(0, 4).map(x => `<button class="nab" data-nae="${esc(x.name)}" aria-pressed="${(s.n || g.name) === x.name}">${esc(marume(x.name, 18))}</button>`).join('')}</span>` : ''}${seiNa(s.n || g.name, 'まとめたあとの名前')}<button class="bt teib" data-act="seimatome"${s.sel.size ? '' : ' disabled'}>${IC.matome}まとめる</button>`)}`;
}
/* 分ける: 会話と成果物を選ぶ。多いゴールは、AI に分け方を聞くか、言葉で絞ってまとめて選ぶ */
const wakeL = g => { const q = kugiri(S.sei?.q || ''); return seOf(g).slice().reverse().filter(s => q.every(x => (s.t + ' ' + s.say.slice(0, 3).map(y => y[1]).join(' ')).toLowerCase().includes(x))); };
/* 選んだ成果物を作った会話のうち、まだ選んでいない物 */
const tsunagaru = g => { const s = S.sei, i = new Set([...s.mo].flatMap(k => [kaiwaOf(k), ...kusariOf(k).map(e => e[0] === 'y' ? e[3] : e[4])])); return seOf(g).filter(x => i.has(x.id) && !s.ka.has(x.id)); };
const kaiLi = (s, on, at = 'data-ka') => `<li><button class="ser" data-f="ser-${s.id}" ${at}="${s.id}" aria-pressed="${on}">${ck(on)}<span><b>${ai(s.ai, 14)}${esc(s.t)}</b><small>${esc(marume(kotobaMi(s.say.find(x => x[1])?.[1] || ''), 74))}</small></span><time>${dt(s.b)}</time></button></li>`;
function wakeHtml(g){
  const s = S.sei, l = wakeL(g.id), M = KZ('wake', 60), n = s.ka.size + s.mo.size, an = bunL(g.id), zen = l.length && l.every(x => s.ka.has(x.id)), ts = tsunagaru(g.id).length, soto = [...s.ka].filter(i => !l.some(x => x.id === i)).length;
  return `<header><h1>「${mei(g.name)}」から、どれを分ける？</h1></header>
  <div class="wai"><button class="bt" data-act="bunkatsu"${an === 1 ? ' disabled' : ''}>${an === 1 ? `${IC.wait}AI が読んでいる` : `${IC.ai}AI に分け方を聞く`}</button>${Array.isArray(an) ? an.length ? an.map((x, i) => !(x.kaiwa.length + x.mono.length) ? '' : `<button class="nab" data-bun="${i}" aria-pressed="${s.bun === i}">${esc(x.n)}<b>${x.kaiwa.length + x.mono.length}</b></button>`).join('') : '<small>1 つのゴールのままでよさそう</small>' : ''}</div>
  ${kiAll(g.id).length ? `<h2>成果物</h2><ul class="seil">${kiAll(g.id).map(k => `<li><button class="ser" data-f="ser-${k}" data-mo="${k}" aria-pressed="${s.mo.has(k)}">${ck(s.mo.has(k))}<span><b>${mei(I[k].name)}</b><small class="kij">${kiM(k)}</small></span></button></li>`).join('')}</ul>` : ''}
  <h2>会話<b>${seOf(g.id).length}</b><span class="sp"></span>${ts ? `<button class="bt" data-act="seitsuna">選んだ成果物の会話 ${ts} 件も選ぶ</button>` : ''}<input type="search" class="hen seiq" data-seiq aria-label="会話を絞る" placeholder="言葉で絞る" value="${esc(s.q || '')}"><button class="bt" data-act="seizen"${l.length ? '' : ' disabled'}>${zen ? '選ぶのをやめる' : s.q ? `この ${l.length} 件を選ぶ` : '全部選ぶ'}</button></h2>
  <ul class="seil k1">${l.slice(0, M).map(x => kaiLi(x, s.ka.has(x.id))).join('') || '<li class="nai">当たる会話が無い</li>'}</ul>${nokori('wake', l.length - M)}
  ${seiObi(n ? `${n} 件を選んだ${soto ? `<small>うち ${soto} 件は、絞り込みで隠れている</small>` : ''}` : '選んでいない', `${seiNa(s.n, '新しいゴールの名前')}<button class="bt teib" data-act="seiwake"${n ? '' : ' disabled'}>${IC.wake}新しいゴールに分ける</button><select data-seito aria-label="ほかのゴールに移す"${n ? '' : ' disabled'}><option value="">ほかのゴールに移す</option>${G.filter(x => x.id !== g.id).map(x => `<option value="${x.id}">${esc(short(x.id))}</option>`).join('')}</select>`)}`;
}
const BUNKATSU = {};      // ゴール → 1 (聞いている) / AI が出した分け方 [{n, kaiwa, mono}]
/* 聞いたあとで、ほかのゴールに移した物を外す */
const bunL = g => { const l = BUNKATSU[g]; return Array.isArray(l) ? l.map(x => ({...x, kaiwa:x.kaiwa.filter(i => !SK[i] || kaiwaG(SK[i], g)), mono:x.mono.filter(k => I[k]?.g === g)})) : l; };
/* 新しいゴール: 名前を書くだけでよい。いまある会話から作るなら、選んで入れる */
const ATA = {n:'', q:'', ka:new Set()};
function atarashiiHtml(){
  const q = kugiri(ATA.q), a = ZEN().filter(s => !tameshi(s) && q.every(x => (s.t + ' ' + short(s.g)).toLowerCase().includes(x))), f = s => ATA.ka.has(s.id) ? 0 : SK_.has(s.id) && mitei(s.id) ? 1 : mitei(s.id) ? 2 : 3, l = a.map(s => [f(s), s]).sort((x, y) => x[0] - y[0] || y[1].b - x[1].b).map(x => x[1]), M = KZ('ata', 40), n = ATA.ka.size;
  return `<div class="goal seig"><header><h1>${IC.hata}新しいゴール</h1></header><div class="atn">${seiNa(ATA.n, esc(naPh()))}</div>
  <h2>入れるセッション<small>選ばなくても作れる</small><span class="sp"></span><input type="search" class="hen seiq" data-seiq aria-label="セッションを絞る" placeholder="言葉で絞る" value="${esc(ATA.q)}"></h2>
  <ul class="seil k1">${l.slice(0, M).map(s => { const on = ATA.ka.has(s.id), g = mitei(s.id) ? '' : short(s.g); return `<li><button class="ser" data-f="ser-${s.id}" data-ka="${s.id}" aria-pressed="${on}">${ck(on)}<span><b>${ai(s.ai, 14)}${esc(s.t)}</b><small>${SK_.has(s.id) ? '開いている　' : ''}${g ? `いまは「${esc(marume(g, 24))}」` : 'ゴール未定'}</small></span><time>${dt(s.b)}</time></button></li>`; }).join('')}</ul>${nokori('ata', l.length - M)}
  ${seiObi(n ? `${n} セッションを入れる` : '', `<button class="bt teib" data-act="seitsukuru">${IC.plus}ゴールを作る</button>`)}</div>`;
}
const seigHtml = g => `<div class="goal seig">${S.sei.k === 'matome' ? matomeHtml(g) : wakeHtml(g)}</div>`;

/* ---------- 押したとき ---------- */
const seiAke = (k, g) => { S.sei = {k, g, sel:new Set(), ka:new Set(), mo:new Set(), n:'', q:''}; draw(1); $('.gp').scrollTop = 0; };
/* いま出している面の編集。「新しいゴール」の面では、別のゴールで選びかけた物に触らない */
const seiE = () => R().a === 'atarashii' ? ATA : S.sei || ATA;
const seiMei = () => { const e = $('[data-sein]'); if (e) seiE().n = e.value.trim(); return seiE().n; };
const okure = (t, f) => { const e = $('[data-sein]'); if (f) return true; e?.focus(); S.note = {w:t, dame:1}; drawNote(); return false; };
Object.assign(ACT, {
  seiyame(){ if (seiE() !== ATA) { S.sei = null; draw(1); } else { ATA.n = ATA.q = ''; ATA.ka.clear(); history.length > 1 ? history.back() : go('goal'); } },
  seimatome(){ const s = S.sei, n = seiMei() || GN[s.g].name; seiru({k:'matomeru', moto:[...s.sel], to:s.g, n}); },
  seiwake(){ const s = S.sei, n = seiMei(); if (okure('新しいゴールの名前を書く', n)) seiru({k:'wakeru', g:s.g, n, kaiwa:[...s.ka], mono:[...s.mo]}, r => go('goal/' + r.g)); },
  seizen(){ const s = S.sei, l = wakeL(s.g), z = l.every(x => s.ka.has(x.id)); l.forEach(x => z ? s.ka.delete(x.id) : s.ka.add(x.id)); draw(1); },
  seitsuna(){ tsunagaru(S.sei.g).forEach(x => S.sei.ka.add(x.id)); draw(1); },
  seitsukuru(){ const n = seiMei(); if (okure('ゴールの名前を書く', n)) seiru({k:'tsukuru', n, kaiwa:[...ATA.ka]}, r => { ATA.n = ATA.q = ''; ATA.ka.clear(); go('goal/' + r.g); }); },
  async bunkatsu(b, iu = ''){ const g = S.sei.g; BUNKATSU[g] = 1; draw(1); let r; try { r = await okuruS('api/bunkatsu', {g, iu}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } if (r.ok) BUNKATSU[g] = r.l; else { delete BUNKATSU[g]; S.note = {w:`分け方を聞けなかった。${esc(r.w || '')}`, dame:1}; drawNote(); } draw(1); return r; }
});
const goHen = id => { S.gna = id; draw(1); const e = $('[data-gnh] input'); e?.focus(); e?.select(); };
const totsugu = (s, k) => s.has(k) ? s.delete(k) : s.add(k);
document.addEventListener('click', e => { let b;
  if (b = e.target.closest('[data-sei]')) seiAke(b.dataset.sei, gid());
  else if (b = e.target.closest('[data-sel]')) { totsugu(S.sei.sel, b.dataset.sel); draw(1); }
  else if (b = e.target.closest('[data-ka]')) { totsugu(seiE().ka, b.dataset.ka); draw(1); }
  else if (b = e.target.closest('[data-mo]')) { totsugu(S.sei.mo, b.dataset.mo); draw(1); }
  else if (b = e.target.closest('[data-nae]')) { S.sei.n = b.dataset.nae; draw(1); }
  else if (b = e.target.closest('[data-bun]')) { const s = S.sei, n = +b.dataset.bun, x = bunL(s.g)[n]; if (s.bun === n) { s.bun = -1; s.ka.clear(); s.mo.clear(); s.n = ''; } else { s.bun = n; s.ka = new Set(x.kaiwa); s.mo = new Set(x.mono); s.n = x.n; } draw(1); }
  else if (b = e.target.closest('[data-gtoji]')) { const g = b.dataset.gtoji, n = G.findIndex(x => x.id === g); seiru({k:'tojiru', g}, () => { if (!IP) history.replaceState(null, '', '#goal/' + (G[Math.min(n, G.length - 1)]?.id || '')); else go('goal'); }); }
  else if (b = e.target.closest('[data-hiraku]')) seiru({k:'hiraku', g:b.dataset.hiraku}, r => go('goal/' + r.g));
  else if (b = e.target.closest('[data-modoshi]')) seiru({k:'modoshiwake', g:b.dataset.modoshi});
  else if (b = e.target.closest('[data-gnp]')) goHen(b.dataset.gnp);
  else if ((b = e.target.closest('[data-gna]')) && niKai('gna' + b.dataset.gna)) goHen(b.dataset.gna); });
document.addEventListener('input', e => { if (e.target.matches('[data-sein]')) seiE().n = e.target.value; else if (e.target.matches('[data-seiq]')) { seiE().q = e.target.value; const p = e.target.selectionStart; clearTimeout(SEIQ); SEIQ = setTimeout(() => { draw(2); const i = $('[data-seiq]'); if (i && document.activeElement !== i) { i.focus(); i.setSelectionRange(p, p); } }, 180); } });
let SEIQ = 0;
document.addEventListener('change', e => { if (e.target.matches('[data-seito]') && e.target.value) { const s = S.sei; seiru({k:'wakeru', g:s.g, to:e.target.value, kaiwa:[...s.ka], mono:[...s.mo]}); } });
document.addEventListener('submit', e => { const f = e.target.closest?.('[data-gnh]'); if (!f) return; e.preventDefault(); const g = f.dataset.gnh, n = f.firstChild.value.trim(); S.gna = ''; f.firstChild.blur(); if (n && n !== GN[g].name) seiru({k:'namae', g, n}); else draw(1); });
document.addEventListener('keydown', e => { if (e.isComposing) return; const t = e.target;
  if (e.key === 'Escape' && t.closest?.('[data-gnh]')) { e.stopPropagation(); S.gna = ''; t.blur(); draw(1); }
  else if (e.key === 'Enter' && t.matches?.('[data-sein]')) { e.preventDefault(); $('.seib .teib:not(:disabled)')?.click(); }
  else if (e.key === 'Escape' && $('#gpop')) { e.stopPropagation(); popTojiru(); }
  else if (e.key === 'Escape' && S.sei && R().v === 'goal' && seiE() !== ATA && !t.closest?.('#kaku,dialog')) { S.sei = null; draw(1); } }, true);
document.addEventListener('toggle', e => { if (e.target.matches?.('.tojig')) S.tojiake = e.target.open; }, true);

/* ---------- 重ねて動かす (PC) ---------- */
let HIKUG = '';         // つかんだカードが入っていた、整理の画面のゴールの箱。2 つのゴールに入った会話を動かすとき、この箱の分だけを替える
let HIKU = null;      // 動かしている物 ['goal', 番号] / ['kaiwa', 番号] / ['mono', 番号]
const hikuNa = ([k, i]) => k === 'goal' ? GN[i].name : k === 'kaiwa' ? SK[i]?.t || SK_.get(i)?.t || i : I[i].name;
const hikuSaki = e => { const s = e.target.closest?.('[data-gd]'), n = e.target.closest?.('[data-shin]'); return !HIKU ? null : s && s.dataset.gd !== (HIKU[0] === 'goal' ? HIKU[1] : HIKUG || gid()) ? s : n && HIKU[0] !== 'goal' ? n : null; };
document.addEventListener('dragstart', e => { const a = e.target.closest?.('[data-hiku]'); if (!a || IP) return; HIKU = a.dataset.hiku.split('/'); HIKUG = HIKU[0] === 'kaiwa' && a.closest('.mz-hk')?.dataset.gd || ''; e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', hikuNa(HIKU));
  const f = document.createElement('div'); f.className = 'hikuf'; f.textContent = marume(hikuNa(HIKU), 30); document.body.append(f); e.dataTransfer.setDragImage(f, 14, 18); setTimeout(() => { f.remove(); document.body.dataset.hiku = HIKU?.[0] || ''; }, 0); });
document.addEventListener('dragover', e => { if (!HIKU) return; const s = hikuSaki(e), m = $('.noru'); if (m && m !== s) { m.classList.remove('noru'); delete m.dataset.noru; } if (!s) return; e.preventDefault(); e.dataTransfer.dropEffect = 'move'; if (m !== s) { s.classList.add('noru'); s.dataset.noru = HIKU[0] === 'goal' ? 'ここにまとめる' : s.matches('[data-shin]') ? 'ここに置くと、新しいゴールになる' : 'ここに移す'; } });
/* 長い一覧の端に近づいたら送る */
document.addEventListener('dragover', e => { if (!HIKU) return; const k = $('.gk .ki') || (IP && $('.ki')), r = k?.getBoundingClientRect(); if (r && e.clientX > r.left && e.clientX < r.right) k.scrollTop += e.clientY < r.top + 70 ? -14 : e.clientY > r.bottom - 70 ? 14 : 0; });
document.addEventListener('dragend', () => { HIKU = null; delete document.body.dataset.hiku; $$('.noru').forEach(m => { m.classList.remove('noru'); delete m.dataset.noru; }); setTimeout(() => draw(1), 0); });
document.addEventListener('drop', e => { const s = hikuSaki(e), h = HIKU; if (!s) return; e.preventDefault(); const to = s.dataset.gd, o = {g:HIKUG || (NARABI[gid()] ? gid() : ''), ...(h[0] === 'kaiwa' ? {kaiwa:[h[1]]} : {mono:[h[1]]})};
  if (h[0] === 'goal') pop(e.clientX, e.clientY, `「${GN[h[1]].name}」を「${GN[to].name}」にまとめる`, GN[to].name, [GN[to].name, GN[h[1]].name], 'まとめる', n => seiru({k:'matomeru', moto:[h[1]], to, n}, () => go('goal/' + to)));
  else if (to) seiru({k:'wakeru', to, ...o}); else pop(e.clientX, e.clientY, `「${marume(hikuNa(h), 26)}」を新しいゴールにする`, '', [], '作る', n => seiru({k:'wakeru', n, ...o}, r => go('goal/' + r.g))); });
/* 置いた所に出す、小さい面。名前を決めて Enter */
const popTojiru = () => $('#gpop')?.remove();
function pop(x, y, w, v, l, b, f){
  popTojiru(); const p = document.createElement('form'); p.id = 'gpop'; p.innerHTML = `<b>${esc(w)}</b>${l.length > 1 ? `<span class="naer">${l.map(n => `<button type="button" class="nab" aria-pressed="${n === v}">${esc(marume(n, 22))}</button>`).join('')}</span>` : ''}<input class="hen" aria-label="ゴールの名前" maxlength="60" placeholder="${esc(naPh())}" value="${esc(v)}"><span class="ashi2"><button class="bt teib">${b}</button><button type="button" class="bt">やめる</button></span>`;
  document.body.append(p); const r = p.getBoundingClientRect(), i = p.querySelector('input'); p.style.left = Math.max(12, Math.min(x - 40, innerWidth - r.width - 12)) + 'px'; p.style.top = Math.max(12, Math.min(y + 10, innerHeight - r.height - 12)) + 'px'; if (!IP) { i.focus(); i.select(); }
  p.querySelectorAll('.nab').forEach((e, n) => { e.onclick = () => { i.value = l[n]; p.querySelectorAll('.nab').forEach(z => z.setAttribute('aria-pressed', z === e)); i.focus(); }; });
  p.querySelector('.ashi2 [type=button]').onclick = popTojiru; p.onsubmit = e => { e.preventDefault(); const n = i.value.trim(); if (!n) { i.focus(); return; } popTojiru(); f(n); };
}
document.addEventListener('pointerdown', e => { if ($('#gpop') && !e.target.closest('#gpop')) popTojiru(); });
