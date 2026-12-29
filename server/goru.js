/* ---------- ゴール未定のセッションと、AI の提案。始めるときに決めなくてよい。最初の報告のあとで AI が 1〜3 個を提案する。
   はじめの 1 つが選んであるので、そのままなら 1 回押すだけ。2 つ以上も選べる。名前は、続けて 2 回押すか、ペンで直せる ---------- */
const TEIAN = {}, KETTEI = {}, TEE = {}, SAKI = {}, TOJIG = [];      // TEE = 会話 → {on:選んでいる番号, na:直した名前} / SAKI = まとめたゴール → まとめた先 / TOJIG = 閉じたゴール
let TEIT = 0;      // 受け取った提案のうち、いちばん新しい時刻
const teianIre = o => { Object.assign(TEIAN, o); TEIT = Math.max(TEIT, ...Object.values(o).map(x => x.t || 0)); }, kaiwaG = (s, g) => s.g === g || !!s.gs?.includes(g);
const teiL = i => { const t = TEIAN[i], na = TEE[i]?.na || {}; return (t?.l || (t?.k ? [t] : [])).map((y, ix) => { const x = {...y, ix, g:SAKI[y.g] || y.g}; if (na[ix]) { x.k = 'atarashii'; x.n = na[ix]; x.r = ''; } const g = x.k === 'atarashii' && G.find(g => g.name === x.n || short(g.id) === x.n); if (g) { x.k = 'musubu'; x.g = g.id; } return x; }).filter(x => x.k !== 'musubu' || G.some(g => g.id === x.g)); };
const teiOn = i => { const l = teiL(i), on = TEE[i]?.on; return on ? l.filter(x => on.has(x.ix)) : l.slice(0, 1); }, teiHa = i => new Set(teiOn(i).map(x => x.ix));
const tameshi = s => !s.say.length || /ツールは(?:使わない|一切)|ask_?user_?question|とだけ(?:返|答)|だけ(?:を)?(?:返|答え)|返事は「[^」]*」だけ|^(?:はい|テスト|PING)$/i.test(s.say.find(x => x[1])?.[1].slice(0, 160) || '') || /^試し|seat_request/.test(s.t);
const mitei = i => { const s = SK[i] || SK_.get(i); return !!s && !(NARABI[s.g] && GN[s.g] && !GN[s.g].log) && !KETTEI[i]; };
/* 未定の一覧。稼働中の物が先 (始めたばかりで会話の記録がまだ無い物も出す)。次に、開いている物と、この 3 日に動いた会話 */
const miteiL = () => { const l = sekiM(), a = new Set(l.map(z => z.id)); return [...l, ...SEKI.filter(s => !a.has(s.id) && !s.kako && mitei(s.id) && (SK_.has(s.id) || s.b > NOW() - 4320) && !tameshi(s)).sort((a, b) => b.b - a.b)]; };
const teiKu = x => x.k === 'musubu' ? ['結び付ける', short(x.g)] : x.k === 'atarashii' ? ['新しく作る', x.n] : ['ゴールに入れない', '単発の仕事'];
const teiO = (i, x, on) => { const [ku, na] = teiKu(x), hen = TEE[i]?.hen === x.ix; return `<li class="teo${on ? ' on' : ''}">${hen ? `<form class="teh" data-teh="${i}/${x.ix}"><input class="hen" aria-label="ゴールの名前" maxlength="60" value="${esc(TEE[i].kaki ?? na)}"><button class="bt">決定</button></form>` : `<button type="button" class="teb" data-tee="${i}/${x.ix}" aria-pressed="${on}"><i class="ck">${on ? IC.ok : ''}</i><span><small>${ku}</small><b>${esc(na)}</b></span></button>${x.k === 'tanpatsu' ? '' : `<button type="button" class="tep" data-tep="${i}/${x.ix}" aria-label="${x.k === 'musubu' ? '別の名前にする' : '名前を直す'}" title="${x.k === 'musubu' ? '別の名前にする。いまあるゴールの名前なら結び付け、無い名前なら新しく作る' : '名前を直す'} (名前を続けて 2 回押してもよい)">${IC.pen}</button>`}`}${x.r ? `<small class="ri">${esc(x.r)}</small>` : ''}</li>`; };
const goruSel = i => `<select data-gs="${i}" aria-label="ゴールを選ぶ"><option value="">${teiL(i).length ? 'ほかのゴールに決める' : 'ゴールを選ぶ'}</option>${G.map(g => `<option value="${g.id}">${esc(short(g.id))}</option>`).join('')}<option value="@">新しいゴールを作る…</option>${teiL(i).some(x => x.k === 'tanpatsu') ? '' : '<option value="-">単発 (ゴールに入れない)</option>'}</select>`;
const teiErabi = i => { const l = teiL(i), on = teiHa(i); return l.length ? `<ul class="tel">${l.map(x => teiO(i, x, on.has(x.ix))).join('')}</ul>` : ''; };
/* 決めるボタンに、出ている中身を持たせる。押している間に提案が替わったら、決めずに描き直す */
const teiNaka = i => JSON.stringify(teiOn(i).map(({k, g, n}) => [k, g, n]));
const teiB = i => { const n = teiOn(i).length; return teiL(i).length ? `<button class="bt teib" data-tek="${i}" data-naka="${esc(teiNaka(i))}"${n ? '' : ' disabled'}>${n > 1 ? `${n} つに決める` : 'この案に決める'}</button>` : ''; };
/* 会話の題の下に出す。S.kaeg = 「ゴールを変える」を押した会話 */
const teiHtml = (i, compact = false) => { if (!i || !(S.kaeg === i || (mitei(i) && (TEIAN[i] || SK_.has(i) || SK[i]?.b > NOW() - 4320) && !(SK[i] && tameshi(SK[i]))))) return '';
  if (compact) return teiL(i).length ? ipTeian(i) : '';
  const e = teiErabi(i);
  return `<div class="tei">${IC.goal}<div class="tew">${e ? `<small>AI の提案${teiL(i).length > 1 ? '。2 つ以上も選べる' : ''}</small>${e}` : `<b>${S.kaeg === i ? 'ゴールを変える' : 'ゴール未定'}</b><small class="ri">${S.kaeg === i ? '' : SK[i]?.rep.length ? 'AI の提案を待っている。自分で選んでもよい' : '最初の報告が届くと、AI が結び付け先を提案する'}</small>`}</div><div class="teg">${teiB(i)}${goruSel(i)}${IP && teiL(i).length ? `<button class="bt teho" data-act="kimeru">${(n => n ? `ほか ${n} 案` : '選び直す')(teiL(i).length - teiOn(i).length)}</button>` : ''}</div></div>`; };
const miteiLi = s => { const z = SE.find(z => z.id === s.id); return `<li><div class="mitn">${z ? sekiNa(z) : `<a href="#${SK_.has(s.id) ? 'seki' : 'kaiwa'}/${s.id}">${ai(s.ai)}<b>${esc(s.t)}</b></a>`}<small>${z ? '' : dt(s.b) + '　'}${esc(marume(tanonda(z || s)[0], 60))}</small></div>${teiErabi(s.id) || '<small class="nai">提案はまだ無い</small>'}<div class="teg">${teiB(s.id)}${goruSel(s.id)}</div></li>`; };
function miteiHtml(){
  const l = miteiL(), n = sekiM().filter(kadou).length, bu = (w, l) => l.length ? `<h2>${w}<b>${l.length}</b></h2><ul class="mitl">${l.map(miteiLi).join('')}</ul>` : ''; return `<div class="goal mit"><header><h1>ゴール未定<b>${l.length}</b></h1><p>選んである物でよければ「この案に決める」を押す。何もしなくても、作業は止まらない</p></header>${l.length ? bu('稼働中', l.slice(0, n)) + bu('止まっている', l.slice(n)) : '<p class="nai">未定のセッションは無い</p>'}</div>`; }

/* 決めた物を画面に反映する。r = サーバーが返す、重ねたあとの並び */
function goruNarabe(gs){
  G.length = TOJIG.length = 0; Object.keys(SAKI).forEach(k => delete SAKI[k]);
  gs.forEach(g => { GN[g.id] = g; KI[g.id] = g.ki; (g.moto || []).forEach(([i]) => { SAKI[i] = g.id; }); (g.toji ? TOJIG : G).push(g); });
  Object.keys(SAKI).forEach(i => { if (AN[i]) GN[i] = {id:i, name:AN[i], mi:AN[i], log:1}; else delete GN[i]; delete NARABI[i]; delete KI[i]; });
  gs.forEach(g => { NARABI[g.id] = [...new Set([...hira(g.ki), ...Object.keys(I).filter(k => !I[k].seki && I[k].g === g.id)])].filter(k => I[k]); });
}
function seiriIre(r){
  Object.entries(r.items).forEach(([k, g]) => { if (I[k]) I[k].g = g; }); const nai = [...G, ...TOJIG].map(g => g.id).filter(i => !r.goals.some(g => g.id === i));
  [...SEKI, ...SK_.values(), ...KAKOL].forEach(s => { if (s.id in r.kaiwa) { s.g = r.kaiwa[s.id]; if (HAJIMETA.has(s.id)) HAJIMETA.get(s.id).g = s.g; } if (r.gs[s.id]) s.gs = r.gs[s.id]; else delete s.gs; if (I['s-' + s.id]) I['s-' + s.id].g = s.g || 'cho'; });
  nai.forEach(i => { delete NARABI[i]; delete KI[i]; if (AN[i]) GN[i] = {id:i, name:AN[i], mi:AN[i], log:1}; else delete GN[i]; }); goruNarabe(r.goals);
  Object.keys(KETTEI).forEach(k => delete KETTEI[k]); Object.assign(KETTEI, r.kettei); kakoNarabe(); junKumu(); tkKumu(); drawIma();
}
/* 整理を 1 つ頼む。どれも、元に戻せる */
async function seiru(o, ato){
  let r; try { r = await okuruS('api/seiri', o); } catch { r = {ok:false, w:'サーバーに届かなかった'}; }
  if (!r.ok) { S.note = {w:`整理できなかった。${esc(r.w || '')}`, dame:1}; if (r.goals) { seiriIre(r); draw(1); } drawNote(); return r; }
  seiriIre(r); S.sei = null; if (r.r) noteKesu(n => n.seiri); const note = {w:esc(r.w), miru:r.g && !(R().v === 'goal' && R().a === r.g) ? 'goal/' + r.g : '', ...(r.r ? {seiri:1, undo:() => seiru({k:'modosu', r:r.r})} : {})}; S.note = note; if (ato) ato(r, note); draw(1); drawNote(); return r;
}
const goruKimeru = (i, l) => seiru({k:'musubu', s:i, l:l.map(({k, g, n}) => ({k, g, n}))}, () => { delete TEE[i]; if (S.kaeg === i) S.kaeg = ''; if (IP) tojiru(); });

/* 名前を直す欄が開いている間は、描き直さない (字が消えないように)。閉じたら描く */
let OSITERU = 0, KAKUMACHI = 0; addEventListener('pointerdown', () => { OSITERU = 1; }, true);      // KAKUMACHI = 押している間に届いて、描くのを待たせた
['pointerup', 'pointercancel', 'dragend'].forEach(t => addEventListener(t, () => { OSITERU = 0; if (KAKUMACHI) setTimeout(() => { if (KAKUMACHI && !OSITERU) draw(1); }, 60); }, true));
document.addEventListener('focusout', e => { const f = () => OSITERU ? setTimeout(f, 60) : document.activeElement?.matches?.('.hen') ? 0 : draw(1); if (e.target.matches?.('.hen')) setTimeout(f, 60); });      // ボタンを押している途中で描き直すと、押したことにならない
const teeOf = s => { const [i, n] = s.split('/'); return [i, +n, TEE[i] ||= {on:null, na:{}}]; };
const teeHen = s => { const [i, n, t] = teeOf(s); t.hen = n; delete t.kaki; draw(1); const l = $$(`[data-teh="${CSS.escape(s)}"] input`), e = l.find(x => x.closest('.kimeru-on .kimeru')) || l.find(x => x.offsetParent) || l[0]; e?.focus(); e?.select(); };
let OSITA = ['', 0];      // 続けて 2 回押したか。iPhone は dblclick が届かないことがあるので、自分で数える
const niKai = k => { const n = Date.now(), r = OSITA[0] === k && n - OSITA[1] < 420; OSITA = r ? ['', 0] : [k, n]; return r; };
document.addEventListener('click', e => { let b;
  if (b = e.target.closest('[data-tee]')) { const [i, n, t] = teeOf(b.dataset.tee), x = teiL(i).find(x => x.ix === n), mae = teiHa(i); if (niKai(b.dataset.tee) && x.k !== 'tanpatsu') { mae.add(n); t.on = mae; teeHen(b.dataset.tee); return; }
    if (mae.has(n)) mae.delete(n); else { if (x.k === 'tanpatsu') mae.clear(); else teiL(i).filter(x => x.k === 'tanpatsu').forEach(x => mae.delete(x.ix)); mae.add(n); } t.on = mae; draw(1); }
  else if (b = e.target.closest('[data-tep]')) teeHen(b.dataset.tep);
  else if (b = e.target.closest('[data-tek]')) { const i = b.dataset.tek; if (b.dataset.naka === teiNaka(i)) goruKimeru(i, teiOn(i)); else kawattaN(); }
  else if (b = e.target.closest('[data-kaeg]')) { S.kaeg = S.kaeg === b.dataset.kaeg ? '' : b.dataset.kaeg; draw(1); } });
document.addEventListener('input', e => { const f = e.target.closest?.('[data-teh]'); if (f) teeOf(f.dataset.teh)[2].kaki = e.target.value; });
/* iPhone は、ボタンを押しても欄から外れない。描き直せるように外す */
document.addEventListener('pointerdown', e => { const a = document.activeElement; if (a?.matches?.('.hen') && !e.target.closest('.hen,form')) a.blur(); }, true);
document.addEventListener('submit', e => { const f = e.target.closest?.('[data-teh]'); if (!f) return; e.preventDefault(); const [i, n, t] = teeOf(f.dataset.teh), w = f.querySelector('input').value.trim(), x = teiL(i).find(x => x.ix === n); if (w && x && w !== teiKu(x)[1]) t.na[n] = w; delete t.hen; t.on = new Set([...teiOn(i).filter(y => y.k !== 'tanpatsu').map(y => y.ix), n]); document.activeElement?.blur(); draw(1); });
document.addEventListener('keydown', e => { const f = e.key === 'Escape' && e.target.closest?.('[data-teh]'); if (f) { e.stopPropagation(); delete teeOf(f.dataset.teh)[2].hen; e.target.blur(); draw(1); } }, true);
document.addEventListener('change', e => { const i = e.target.dataset?.gs, v = e.target.value; if (!i || !v) return; if (v !== '@') { goruKimeru(i, [v === '-' ? {k:'tanpatsu'} : {k:'musubu', g:v}]); return; }
  const f = document.createElement('form'); f.className = 'gna'; f.innerHTML = `<input class="hen" aria-label="新しいゴールの名前" placeholder="できあがりの形で書く (例: 報告書が先方に届いている)" maxlength="60" value="${esc(teiL(i).find(x => x.k === 'atarashii')?.n || '')}"><button class="bt teib">作る</button><button type="button" class="bt">やめる</button>`; e.target.replaceWith(f); f.firstChild.focus(); f.lastChild.onclick = () => { f.firstChild.blur(); draw(1); }; f.onsubmit = ev => { ev.preventDefault(); const n = f.firstChild.value.trim(); if (n) { f.firstChild.blur(); goruKimeru(i, [{k:'atarashii', n}]); } }; });
