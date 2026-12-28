/* ---------- 過去の会話から整える (#goal/seiri) ----------
   AI が過去の会話を読んで、ゴールの整理案を作る。選んで「反映する」を押すまで、何も変わらない。反映したあとも、1 回で元に戻せる
   SAN = サーバーの整理案 {st, haba, n, m, l, sumi}。SANY = 読み込み終わった (それまでは、いまある案を消してしまうので、作り直せないようにする)。ERAB = この画面で選んだ物 {on:案, hazu:案 → 外した会話, na:案 → 直した名前, ake:開いた案} */
let SAN = {}, SANT = 0, SANY = 0, HABAS = '30'; const ERAB = {on:new Set(), hazu:{}, na:{}, ake:new Set(), t:0};
const SKUMI = [['ireru', 'いまのゴールに入れる', 'ゴールの決まっていない会話を、いまのゴールに足す'], ['atarashii', '新しいゴールを作る', ''], ['sumi', '済んだ仕事', '閉じたゴールとして残し、ログと検索で見られるようにする'], ['matome', 'まとめる', ''], ['wake', '分ける', ''], ['toji', '閉じる', ''], ['namae', '名前を直す', '']];
const sanK = x => x.k === 'atarashii' && x.toji ? 'sumi' : x.k, ikiG = g => G.some(x => x.id === g);
/* 出せる案。もう反映したか見送った物・無くなったゴールの物・ほかで決めた会話を外す */
const sanL = () => { const s = new Set(SAN.sumi || []); return (SAN.l || []).filter(x => !s.has(x.i) && ({ireru:() => ikiG(x.g), wake:() => ikiG(x.g), toji:() => ikiG(x.g), namae:() => ikiG(x.g), matome:() => ikiG(x.g) && x.moto.every(ikiG)}[x.k] || (() => true))()).map(x => !x.kaiwa ? x : {...x, kaiwa:x.kaiwa.filter(i => (SK[i] || KAKOY < 2) && (x.k === 'wake' ? !SK[i] || kaiwaG(SK[i], x.g) : !KETTEI[i])), ...(x.mono ? {mono:x.mono.filter(k => I[k]?.g === x.g)} : {})}).filter(x => !x.kaiwa || x.kaiwa.length > (x.k === 'atarashii' ? 1 : 0) || x.mono?.length); };
const seiriNokori = () => SAN.st === 'dekita' ? sanL().length : 0;
function sanIre(a){ const kawari = a.t !== ERAB.t && a.st === 'dekita'; SAN = a; if (a.st === 'yomi') HABAS = a.haba; if (!kawari) return; const s = i => i[0] === 's', f = o => Object.fromEntries(Object.entries(o).filter(([i]) => s(i))); Object.assign(ERAB, {on:new Set([...[...ERAB.on].filter(s), ...(a.l || []).filter(x => ['ireru', 'atarashii'].includes(x.k)).map(x => x.i)]), hazu:f(ERAB.hazu), na:f(ERAB.na), ake:new Set([...ERAB.ake].filter(s)), t:a.t}); }      // s で始まる番号は、ゴールの案 (gosei.js) の物
/* 作っている間は 2 秒ごとに進みを読む。ほかの画面を見ていてもよい */
async function sanMiru(){ clearTimeout(SANT); try { sanIre(await totte('api/seirian')); SANY = 1; } catch { SANT = setTimeout(sanMiru, 8000); return; } if (SAN.st === 'yomi') SANT = setTimeout(sanMiru, 2000); if (R().v === 'goal') draw(1); }
const miteiKako = h => { const k = +h ? NOW() - h * 1440 : -1e9; return ZEN().filter(s => s.b >= k && !tameshi(s) && !KETTEI[s.id] && !(NARABI[s.g] && GN[s.g] && !GN[s.g].log)).length; };
/* 画面と書く欄が同じ役目を見て、選んだ時に保存する。 */
const sanEra = (y='kako') => STT.era[y] || ['Claude','opus','high'];
function sanEraHtml(d){ const [a, mo, ef] = sanEra(), efs = moMei(a, mo)?.[3] || [];
  return `<span class="as">${aiK(a, 'agxs')}<select id="sanm" aria-label="案を作る AI とモデル"${d}>${['Claude', 'Codex'].filter(x => ERA[x]).map(x => `<optgroup label="${x}">${optMo(moL(x).map(y => [`${x}|${y[0]}`, y[1]]), `${a}|${mo}`, x)}</optgroup>`).join('')}</select></span>${efs.length ? `<label class="ef">effort<select id="sane" aria-label="案を作る effort"${d}>${opt([...(efs.includes(ef) ? [] : [['', '既定']]), ...efs.map(e => [e, e])], ef)}</select></label>` : ''}`; }
/* かかる時間。同じモデルと effort で前に作ったときの速さから出す。作ったことが無ければ出さない */
const kakaru = n => { const e = sanEra(), s = SAN.ji?.[e.join('|')]; return s ? `。約 ${Math.max(1, Math.ceil(s * (Math.ceil(n / 90) + G.filter(g => ZEN().filter(x => kaiwaG(x, g.id)).length >= 30).length + 1) / 60))} 分` : ''; };
const sanNa = x => ERAB.na[x.i] ?? (x.k === 'matome' && x.n === x.n0 ? gnaOf(x.g) : x.n), sanKa = x => (x.kaiwa || []).filter(i => !ERAB.hazu[x.i]?.has(i)), sanAru = x => !x.kaiwa?.length || sanKa(x).length > 0 || x.mono?.length > 0, sanOn = x => ERAB.on.has(x.i) && sanAru(x);      // 中身を全部外した案は、選んでいないとみなす
const hataN = n => `<b class="gnm">${IC.hata}<span>${mei(n)}</span></b>`, gnaOf = id => GN[id]?.name || short(id), YA = '<i class="yaj" aria-hidden="true">→</i>', kikan = l => { const t = l.map(i => SK[i]).filter(Boolean); if (!t.length) return ''; const a = Math.min(...t.map(s => s.a)), b = Math.max(...t.map(s => s.b)); return HI0(a) === HI0(b) ? hiW(b) : `${hiW(a)} 〜 ${hiW(b)}`; };
function sanLi(x){
  const on = sanOn(x), ake = ERAB.ake.has(x.i), ka = sanKa(x), hen = S.sanh === x.i, n = sanNa(x), naE = hen ? `<form class="teh" data-sanh="${x.i}"><input class="hen" aria-label="ゴールの名前" maxlength="60" value="${esc(n)}"><button class="bt">決定</button></form>` : '', pen = 'n' in x && !hen ? `<button type="button" class="tep" data-sanp="${x.i}" aria-label="名前を直す" title="名前を直す">${IC.pen}</button>` : '';
  const w = {ireru:() => `<span>会話 ${ka.length} 件</span>${YA}${hataN(gnaOf(x.g))}`, atarashii:() => hataN(n), matome:() => `${[x.g, ...x.moto].map(g => hataN(gnaOf(g))).join('<i class="yaj">＋</i>')}${YA}${hataN(n)}`, wake:() => `${hataN(gnaOf(x.g))}${YA}${hataN(n)}`, toji:() => hataN(gnaOf(x.g)), namae:() => `${hataN(gnaOf(x.g))}${YA}${hataN(n)}`}[x.k]();
  const s = [x.k === 'ireru' ? '' : x.kaiwa ? `会話 ${ka.length} 件${x.mono?.length ? `・成果物 ${x.mono.length}` : ''}` : x.k === 'toji' ? seiKazu(x.g) : '', x.kaiwa ? kikan(ka) : '', esc(x.r)].filter(Boolean).join('　') + (x.iu && x.iu === iuL(1).at(-1)?.i ? '　<b class="kdn">指示で直した</b>' : '');
  return `<li class="san${on ? ' on' : ''}${ake ? ' ake' : ''}"><div class="sanu"><button class="sanb" data-san="${x.i}" data-f="san-${x.i}" aria-pressed="${on}">${ck(on)}<span>${hen ? '' : `<span class="sanw">${w}</span>`}<small>${s}</small></span></button>${pen}${x.kaiwa ? `<button class="bt" data-sana="${x.i}" aria-expanded="${ake}">${ake ? '閉じる' : '中身'}</button>` : ''}<button class="bt sanx" data-sanx="${x.i}" aria-label="この案を見送る" title="この案を見送る">${IC.x}</button></div>${naE}${ake ? `<ul class="seil k1">${[...x.kaiwa].reverse().map(i => SK[i] ? kaiLi(SK[i], !ERAB.hazu[x.i]?.has(i), `data-sank="${x.i}/${i}" data-sankai`) : '').join('')}</ul>` : ''}</li>`;
}
function seirianHtml(){
  const l = sanL(), yomi = SAN.st === 'yomi', on = l.filter(sanOn), H = [['30', 'この 1 か月'], ['90', 'この 3 か月'], ['0', KAKOL[0] ? `${dd(KAKOL[0].a)} から全部` : '全部']], nh = miteiKako(HABAS);
  return `<div class="goal seig sanz"><header><h1>過去の会話から整える</h1><p>ゴールの決まっていない会話を AI が読み、ゴールの案を作る。選んで反映するまで、何も変わらない</p></header>
  ${iuHtml(1)}${kimariHtml()}
  <div class="wai"><div class="sg" role="group" aria-label="さかのぼる期間">${H.map(([h, w]) => `<button type="button" data-haba="${h}" aria-pressed="${HABAS === h}"${yomi ? ' disabled' : ''}>${w}<b>${KAKOY === 2 ? miteiKako(h) : ''}</b></button>`).join('')}</div>${sanEraHtml(yomi || !SANY ? ' disabled' : '')}
  ${yomi ? `<span class="sanyo">${IC.wait}AI が読んでいる<progress max="${SAN.m || 1}" value="${SAN.n || 0}"></progress><span>${SAN.n || 0} / ${SAN.m || '…'}</span></span>` : !SANY ? `<span class="sanyo">${IC.wait}案を読み込んでいる</span>` : `<button class="bt${l.length ? '' : ' teib'}" data-act="sanhaji"${KAKOY === 2 && nh ? '' : ' disabled'}>${IC.ai}${l.length ? '作り直す' : 'AI に案を作らせる'}</button><small>会話 ${nh} 件${kakaru(nh)}</small>`}</div>
  ${SAN.st === 'dame' ? `<p class="nai">${esc(SAN.w || '')}</p>` : ''}${SAN.st === 'dekita' && !l.length ? '<p class="nai">案は残っていない</p>' : ''}
  ${SKUMI.map(([k, w, s]) => { const m = l.filter(x => sanK(x) === k), z = m.length && m.filter(sanAru).every(sanOn), M = KZ('san' + k, 40); return m.length ? `<h2>${w}<b>${m.length}</b><small>${s}</small><span class="sp"></span><button class="bt" data-sanz="${k}">${z ? '選ぶのをやめる' : '全部選ぶ'}</button></h2><ul class="sanl">${m.slice(0, M).map(sanLi).join('')}</ul>${nokori('san' + k, m.length - M)}` : ''; }).join('')}
  ${l.length ? seiObi(on.length ? `${on.length} 案を選んだ<small>会話 ${on.reduce((a, x) => a + sanKa(x).length, 0)} 件</small>` : '選んでいない', `<span class="sp"></span><button class="bt teib" data-act="sanhan"${on.length ? '' : ' disabled'}>${IC.ok}選んだ案を反映する</button>`, 1) : ''}</div>`;
}
/* 選んだ案を、サーバーへの頼みに直す。同じ名前を 1 つに合わせるのと、いまある名前のゴールに入れるのは、名前の変更を当てたあとでサーバーがする (seiri.py の tsukuru) */
function sanTanomi(l){
  const r = [], jun = ['namae', 'ireru', 'wake', 'atarashii', 'matome', 'toji'];
  [...l].sort((a, b) => jun.indexOf(a.k) - jun.indexOf(b.k)).forEach(x => { const ka = sanKa(x), n = sanNa(x);
    if (x.k === 'namae') r.push({k:'namae', g:x.g, n}); else if (x.k === 'toji') r.push({k:'tojiru', g:x.g}); else if (x.k === 'matome') r.push({k:'matomeru', moto:x.moto, to:x.g, ...(n === gnaOf(x.g) ? {} : {n})});
    else if (x.k === 'wake') { if (ka.length + x.mono.length) r.push({k:'wakeru', g:x.g, n, kaiwa:ka, mono:x.mono}); }
    else if (ka.length || !x.kaiwa.length) r.push(x.k === 'ireru' ? {k:'wakeru', to:x.g, kaiwa:ka} : {k:'tsukuru', n, kaiwa:ka, ...(x.toji ? {toji:1, kumi:'済んだ仕事'} : {})}); });
  return r;
}
/* 案を一覧から外す・戻す。t = 案を作った時刻。作り直したあとの、同じ番号の別の案には触らない */
const sanKesu = async (k, l, t = SAN.ato) => { let r; try { r = await okuruS('api/seirian', {k, l, t}); } catch { r = {ok:false}; } if (r.ok) SAN = r.a; draw(1); return !!r.ok; };
const sanDame = w => { S.note = {w, dame:1}; drawNote(); };
Object.assign(ACT, {
  async sanhaji(b, iu = ''){ let r; try { r = await okuruS('api/seirian', {k:'hajime', haba:HABAS, era:STT.era.kako, iu}); } catch { r = {ok:false, w:'サーバーに届かなかった'}; } if (r.ok) { SAN = r.a; sanMiru(); } else { S.note = {w:`始められなかった。${esc(r.w || '')}`, dame:1}; drawNote(); } draw(1); return r; },
  sanhan(){ const l = sanL().filter(sanOn), i = l.map(x => x.i), t = sanTanomi(l), at = SAN.ato; if (!t.length) return; seiru({k:'matome', l:t}, (r, note) => { const p = sanKesu('kesu', i, at), u = note.undo; if (u) note.undo = async () => { await p; const modo = async () => { if (await sanKesu('modosu', i, at)) return; S.note = {w:'整理は元に戻したが、案を一覧に戻せなかった', dame:1, suru:['案を一覧に戻す', modo]}; drawNote(); }; if ((await u())?.ok) await modo(); }; p.then(ok => { if (!ok) sanDame('整理は反映したが、反映した案が一覧に残っている'); }); }); }
});
/* 案の名前を、その場で直す欄に替える。ペンか、案を続けて 2 回押したとき */
const sanHen = i => { S.sanh = i; draw(1); const e = $('[data-sanh] input'); e?.focus(); e?.select(); };
document.addEventListener('click', e => { let b;
  if (b = e.target.closest('[data-haba]')) { HABAS = b.dataset.haba; draw(1); }
  else if (b = e.target.closest('[data-san]')) { const i = b.dataset.san; if (niKai(i) && $(`[data-sanp="${CSS.escape(i)}"]`)) { ERAB.on.add(i); sanHen(i); } else { totsugu(ERAB.on, i); draw(1); } }
  else if (b = e.target.closest('[data-sana]')) { totsugu(ERAB.ake, b.dataset.sana); draw(1); }
  else if (b = e.target.closest('[data-sank]')) { const [i, k] = b.dataset.sank.split('/'); totsugu(ERAB.hazu[i] ||= new Set(), k); draw(1); }
  else if (b = e.target.closest('[data-sanz]')) { const m = sanL().filter(x => sanK(x) === b.dataset.sanz), z = m.filter(sanAru).every(sanOn); m.forEach(x => z || !sanAru(x) ? ERAB.on.delete(x.i) : ERAB.on.add(x.i)); draw(1); }
  else if (b = e.target.closest('[data-sanx]')) { const i = b.dataset.sanx, at = SAN.ato; SAN.sumi = [...(SAN.sumi || []), i]; const p = sanKesu('kesu', [i], at), n = {miokuri:1, w:'この案を見送った', async undo(){ await p; if (!await sanKesu('modosu', [i], at)) { S.note = {w:'見送った案を、一覧に戻せなかった', dame:1, undo:n.undo}; drawNote(); } }}; noteKesu(y => y.miokuri); S.note = n; draw(1); drawNote(); p.then(ok => { if (ok) return; SAN.sumi = SAN.sumi.filter(y => y !== i); noteKesu(y => y === n); draw(1); sanDame('案を見送れなかった。もう一度押す'); }); }
  else if (b = e.target.closest('[data-sanp]')) sanHen(b.dataset.sanp); });
document.addEventListener('change', e => { const [a, mo, ef] = sanEra(), v = e.target.value;
  if (e.target.id === 'sanm') { const [x, y] = v.split('|'), l = moMei(x, y); sttEraOku('kako',[x, y, l?.[3].includes(ef) ? ef : l?.[2] || '']); } else if (e.target.id === 'sane') { sttEraOku('kako',[a, mo, v]); } });
document.addEventListener('submit', e => { const f = e.target.closest?.('[data-sanh]'); if (!f) return; e.preventDefault(); const n = f.querySelector('input').value.trim(); if (n) { ERAB.na[f.dataset.sanh] = n; ERAB.on.add(f.dataset.sanh); } S.sanh = ''; document.activeElement?.blur(); draw(1); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && e.target.closest?.('[data-sanh]')) { e.stopPropagation(); S.sanh = ''; e.target.blur(); draw(1); } }, true);
