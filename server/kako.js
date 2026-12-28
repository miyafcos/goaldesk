/* ---------- 12/8 より前の会話 ----------
   本体の並び (SEKI) には混ぜず、ログ・検索・ゴールの中だけで見せる。画面が出たあとで読む (iPhone は、要る画面を開いたとき)
   KAKOL = 古い順。KAKOM = ゴールか案件 → 会話、KAKOD = 日 → 会話 */
const KAKOL = [], KAKOM = new Map(), KAKOD = new Map(); let KAKOY = 0;
const ZEN = () => [...KAKOL, ...SEKI], tasuM = (m, k, x) => { const l = m.get(k); if (l) l.push(x); else m.set(k, [x]); };
const kakoNarabe = () => { KAKOM.clear(); KAKOL.forEach(s => { tasuM(KAKOM, s.g, s); (s.gs || []).forEach(g => { if (g !== s.g) tasuM(KAKOM, g, s); }); }); };
async function kakoYomu(){
  if (KAKOY) return; KAKOY = 1; let l; try { l = await totte('api/kako', {signal:AbortSignal.timeout(6e4)}); } catch (e) { console.error(e); setTimeout(() => { KAKOY = 0; }, 30000); return; }
  const N0 = '0'.repeat(220);
  l.forEach(([id, t, g, ai, a, b, cwd, p, say, gs]) => { if (SK[id]) return; const seg = []; say.forEach(([x]) => { const z = seg.at(-1); if (z && x - z[1] <= 10) z[1] = x; else seg.push([x, x]); });
    const s = SK[id] = {id, t, g, ai, a, b, cwd, p, say:say.map(([x, w]) => [x, w, 0, 0]), rep:[], kota:[], seg, act:Math.max(1, seg.reduce((n, [x, y]) => n + Math.max(1, y - x), 0)), w:N0, r:N0, n:[0, 0, 0], wk:say.map(() => [0, 0, 0, 0]), kako:1, ...(gs ? {gs} : {})};
    s.mk = s.say.map(x => Math.round(posOf(s, x[0]) * 1000)); KAKOL.push(s); new Set(seg.flatMap(([x, y]) => [HI0(x) / 1440, HI0(y) / 1440])).forEach(d => tasuM(KAKOD, Math.round(d), s)); });
  KAKOY = 2; kakoNarabe(); LOGT = 0; draw(1);
}
const kakoIru = () => { const r = R(); if (!KAKOY && ((REPOK && !IP) || ['log', 'sagasu', 'kaiwa', 'goal'].includes(r.v))) kakoYomu(); };
/* 会話の記録がこの PC に残っている物は、開いたときに AI の返事も読む */
async function kakoRep(i){ const s = SK[i]; if (!s?.kako || !s.p || s.saki) return; s.saki = 1; try { s.rep = await totte('api/kakorep?i=' + i); } catch { s.saki = 0; return; } draw(1); }
/* 続きを頼む。前のセッションは開けないので、そのときの指示を添えて、新しいセッションを始める */
const kakoMuki = s => ({t:'goal', id:G.some(g => g.id === s.g) ? s.g : '', k:'k-' + s.id, kako:s.id, w:s.t, na:'この会話の続き', ph:'続きを書く。そのときの指示を添えて、新しいセッションが始まる'});
const kakoBun = (i, t) => { const s = SK[i], l = s.say.filter(x => x[1]).slice(-8); return `前の会話「${s.t}」(${hiW(s.a)} 〜 ${hiW(s.b)}) の続き。${s.p ? `会話の記録: ${s.p}` : 'AI の返事の記録は、この PC に残っていない。'}\n${s.cwd ? `作業フォルダ: ${s.cwd}\n` : ''}そのときの指示 (新しい ${l.length} 件):\n${l.map(x => `- ${dt(x[0])} ${x[1].replace(/\s+/g, ' ').slice(0, 300)}`).join('\n')}\n\n今回の指示:\n${t}`; };
const kakoRan = s => `<h2>終わった会話</h2><p class="miru">${dt(s.a)} から ${HI0(s.a) === HI0(s.b) ? hm(s.b) : dt(s.b)}。指示 ${s.say.length}</p>${s.p ? '' : '<p class="miru">この PC に残っているのは、あなたの指示だけ。AI の返事は残っていない</p>'}<p class="miru">下の欄に書くと、そのときの指示を添えて、新しいセッションが始まる</p>${s.p ? yokoHtml('s-' + s.id) : ''}`;
