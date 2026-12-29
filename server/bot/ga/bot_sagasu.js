/* 会話を探す。名前は手元で、中身はサーバーで探す。PC は左の列、iPhone は 1 画面に出す。 */
;(() => {
  const {S,esc,tokoroL,shimauL,tokoro,isH,dareka,kao,time,go,fail} = BZ;
  const narasu = w => w.normalize('NFKC').toLowerCase();
  let toki = 0;
  function sagasuKae(v) {
    S.sagasu = v;
    clearTimeout(toki);
    const w = v.trim();
    if (!w) S.sl = null;
    else toki = setTimeout(() => {
      BZ.totteku('/api/bot/sagasu?w='+encodeURIComponent(w)).then(r => r.l,() => null).then(l => {
        if (S.sagasu.trim() !== w) return;  // 遅れて着いた前の言葉の結果
        S.sl = {w,l};
        BZ.paint();
      });
    },250);
    BZ.paint();
  }
  const sagasuI = () => `<label class="tk-sq">${IC.find}<input type="search" data-i="sagasu" value="${esc(S.sagasu)}" maxlength="100" aria-label="会話を探す" placeholder="会話を探す" enterkeyhint="search" autocomplete="off"></label>`;
  /* 当たった所を太くする。全角と半角・大文字と小文字は、1 字ずつそろえて比べる。 */
  function hikari(w,kotoba) {
    const ji = [...w], doko = [];
    let bun = '', out = '', mae = false;
    ji.forEach((c,i) => { for (const _ of narasu(c)) { doko.push(i); bun += _; } });
    const hit = new Set();
    for (const k of narasu(kotoba).split(/\s+/).filter(Boolean)) for (let i = bun.indexOf(k); i >= 0; i = bun.indexOf(k,i + k.length)) for (let j = i; j < i + k.length; j++) hit.add(doko[j]);
    ji.forEach((c,i) => { const ima = hit.has(i); if (ima !== mae) out += ima ? '<mark>' : '</mark>'; out += esc(c); mae = ima; });
    return out + (mae ? '</mark>' : '');
  }
  function sagasuH() {
    const w = S.sagasu.trim(), sl = S.sl?.w === w ? S.sl : null, na = [...tokoroL(),...shimauL()].filter(p => narasu(p.na).includes(narasu(w)));
    const l = (sl?.l || []).filter(x => tokoro(x.h)).map(x => {
      const p = tokoro(x.h), d = x.jibun ? '自分' : isH(p) ? dareka(x.b).na : '';
      return `<li><button type="button" class="tk-mt" data-a="mitsuke" data-p="${p.id}" data-n="${x.n}" data-o="${x.oya}">${isH(p) && !x.jibun ? kao(dareka(x.b),26) : BZ.kaoP(p,26)}<span><span class="hm-u"><b>${esc(p.na)}</b><time>${time(x.t)}</time></span><small>${d ? esc(d)+'　' : ''}${hikari(x.w,w)}</small></span></button></li>`;
    });
    const nai = !sl ? '<p class="bz-cc">探している</p>' : !sl.l ? '<p class="bz-cc">探せなかった。もう一度書いてほしい</p>' : l.length ? '' : '<p class="bz-cc">見つからなかった</p>';
    const toji = IP ? '' : `<p class="tk-toji"><span>「${esc(w)}」を探した結果</span><button type="button" class="tk-pl" data-a="sagasuT" aria-label="探すのをやめて、一覧に戻る" title="一覧に戻る">${IC.x}</button></p>`;
    return `${toji}${na.length ? `<section class="tk-ks"><h2>名前</h2><ul class="bz-li">${na.map(BZ.gyouP).join('')}</ul></section>` : ''}<section class="tk-ks"><h2>会話の中</h2>${nai}<ul>${l.join('')}</ul>${l.length === 40 ? '<p class="bz-cc">新しい 40 件まで出している</p>' : ''}</section>`;
  }
  const sagasuP = () => `<div class="bz-w tk-sp" data-sc="w"><div class="tk-su"><a class="bz-maru" href="#bot" aria-label="ホームに戻る">${IC.back}</a>${sagasuI()}</div>${S.sagasu.trim() ? sagasuH() : ''}</div>`;
  /* 見つけた行を開く。まだ読んでいない古い会話は、その行の少し前から読む。 */
  let jump = 0;
  function mitsuke(h,n,oya) {
    const p = tokoro(h), seq = ++jump, from = location.hash;
    const active = () => seq === jump && S.live && from === location.hash && tokoro(h);
    if (!p) return;
    const wa = oya || (isH(p) ? n : ''), hiraku = () => { S.hikaru = n; go(`bot/${h}${wa ? '/s/'+wa : ''}`); };
    if (wa || BZ.miete(p,n)) return hiraku();
    BZ.totteku(`/api/bot/heya/${h}?kara=${n}`).then(r => {
      if (!active()) return;
      if (!r.log?.some(x => x.id === n)) return fail('発言が見つかりません');
      S.furui.set(h,{saki:r.saki,rows:r.log});
      hiraku();
    },() => { if (active()) fail('会話を読めなかった。もう一度押してほしい'); });
  }
  const sagasuT = () => { clearTimeout(toki); S.sagasu = ''; S.sl = null; };
  Object.assign(BZ,{sagasuT,sagasuKae,sagasuI,sagasuH,sagasuP,mitsuke});
})();
