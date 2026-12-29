/* 始まり。データを受け取って描き、あとは 1 秒ごとに変わった所だけを取りに行く */
let TSUNAGARU = true, BOOT = '';
const tsunagari = ok => { if (ok === TSUNAGARU) return; TSUNAGARU = ok; $('#michi').innerHTML = ok ? '' : '<b>更新が止まっている。</b>サーバーにつながらない'; document.body.classList.toggle('kire', !ok); };
/* 届いた分を画面に反映する。席が止まったときは、左から抜けるアニメーションのあとに描き直す。ただし、書く欄の宛先か、いま見ている物が替わるときは、待たずに描き直す (待つ間に押すと、画面に出ていない席に渡る) */
function hanei(o){
  const r = ireru(o), v = R().v; hikiIre(o.hiki, o.hikn); shouShirase(); const kaku = () => { drawIma(); hajimeteDeta(); r.hajimari.forEach(hairu); draw(1); if (okiku) drawOki(); };
  if (o.tk && o.tk !== TKV) tkYomu().then(() => { if (R().v === 'goal') draw(1); });
  if (r.owari.length) { if (mkey() !== MK || fudaIma() !== FUDA) draw(1);      // 左から抜けるアニメーションの間も、宛先の欄は新しい並びに合わせておく
    let n = r.owari.length; r.owari.forEach(i => owaru(i, () => { if (!--n) kaku(); })); return; }
  if (r.retsu) { kaku(); return; }
  if (r.seki.length || r.kaiwa.length || r.mi || (!SE.length && r.jun)) { const c = nbKaku(0)[0]; egaku(); if (c) nagare(); if (okiku) drawOki(); }
  if (r.jun || r.shou || r.teian || r.mi || ((r.seki.length || r.kaiwa.length) && (['ban', 'goal', 'seki', 'kaiwa'].includes(v) || (r.kaiwa.length && Date.now() - LOGT > 60000 && v === 'log')))) draw(1); else drawBar();
}
/* 送っている間は、短い間隔で取りに行く。届いたこと・動き出したことが、すぐ画面に出る。MIMAT = 次の読み込みの予約 (0 なら読み込み中) */
let MIMAT = 0; const tsugiMi = ms => { MIMAT = setTimeout(mimawari, ms); }, isoguMi = () => { if (MIMAT) { clearTimeout(MIMAT); tsugiMi(60); } };
const isogiMi = () => OKUTTERU.size || OKURI.size || MITO.some(x => x.st === 'iku' || (x.st === 'todoita' && imaS() - x.t2 < 15));
async function mimawari(){
  MIMAT = 0;
  try {
    const t0 = Date.now(), f = ofMiru(), o = await totte(`api/ima?v=${VER}&e=${EVER}&s=${SVER}${f ? '&m=' + f : ''}${IP || document.hidden || window.KAKURE ? '' : '&mie=1'}`, {signal:AbortSignal.timeout(2e4)}); if (BOOT && o.boot !== BOOT && (OKUCHU.length || naoMachi() || sttMachi())) { tsugiMi(1000); return; } ofKawatta(o.mt); if (BOOT && o.boot !== BOOT) { YOMINAOSU = true; clearTimeout(MACHI?.tm); shitaNokosu(); location.reload(); return; }      // まだ送っていない言葉は、送らずに控えに残し、開き直したあとで欄に戻す
    BOOT = o.boot; sttIma(o); tsunagari(true); if (t0 <= YOMIT) { tsugiMi(200); return; } hanei(o);
  } catch (e) { if (e instanceof TypeError || e.name === 'TimeoutError' || /^\d+$/.test(e.message)) tsunagari(false); else console.error(e); }
  tsugiMi(document.hidden ? 5000 : isogiMi() ? 300 : IP ? 2000 : 1000);
}
(async () => {
  if (!location.pathname.endsWith('/')) { location.replace(location.pathname + '/' + location.search + location.hash); return; }
  /* 最初の読み込みは、途中で止まったら打ち切ってやり直す。3 回続けてだめなら知らせを出し、つながるまで 5 秒ごとに試す */
  for (let n = 1; ; n++) {
    try { await hajimeru0(Math.min(3, n) * 2e4); const o = await totte(`api/ima?v=0&e=${EVER}&s=0`, {signal:AbortSignal.timeout(2e4)}); BOOT = o.boot; ireru(o); sttIma(o); break; }
    catch (e) { console.error(e); if (n > 2) $('#men').innerHTML = '<div class="kara"><h1>サーバーにつながらない</h1><p>PC で GoalDesk のサーバーが動いていれば、つながりしだい始まる。</p></div>'; await new Promise(r => setTimeout(r, n > 2 ? 5000 : 1000)); }
  }
  await tkYomu(); drawIma(); draw(); shitaModosu(); shouShirase();
  tsugiMi(1000); setInterval(() => { okureShirase(); if (!document.hidden) nagare(); }, 1000); sanMiru();
  for (;;) { try { await repYomu(); break; } catch (e) { console.error(e); await new Promise(r => setTimeout(r, 5000)); } } draw(1); setTimeout(kakoIru, 3000); sakiYomu();
})();
