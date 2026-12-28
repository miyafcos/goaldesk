/* bot とのトークか、グループを開いた所。PC は左に並び・中央に会話・右に設定かスレッド、iPhone は 1 画面ずつ。
   記録が変わっても、書く欄と右の設定まで入れ替えない。 */
;(() => {
  const {S,q,all,esc,ne,kao,jobs,route,busy,isH,dareka,bt,dkey} = BZ;
  const ten = '<svg width="18" height="18" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><circle cx="3" cy="8" r="1.5"/><circle cx="8" cy="8" r="1.5"/><circle cx="13" cy="8" r="1.5"/></svg>';
  const sv = d => `<svg class="ic" width="17" height="17" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
  const BELL = '<path d="M8 2a3.7 3.7 0 0 0-3.7 3.7c0 3.4-1.5 4.6-1.5 5.3h10.400c0-.7-1.500-1.900-1.500-5.300A3.700 3.700 0 0 0 8 2zM6.600 13.300a1.500 1.500 0 0 0 2.800 0"/>';
  const bell = sv(BELL), bellX = sv(BELL + '<path d="M2.300 1.900l11.400 12"/>'), hoshi = '<path d="M8 1.900l1.850 3.900 4.250.55-3.120 2.950.8 4.250L8 11.450l-3.780 2.100.8-4.250L1.900 6.350l4.250-.55z"';
  const hoshiO = sv(hoshi + '/>'), hoshiX = sv(hoshi + ' fill="currentColor"/>');
  /* 仕事のボタン。会話の終わりに置き、押すと 1 回動く。モデルが書く欄と違うときは名前も、聞かずに送る bot ならその事も出す。 */
  function chip(b) {
    if (b.archive || BZ.ugoki(b)) return '';  // 動いている間は、同じ所に「止める」の行が出る
    const off = busy(b) ? ' disabled' : '';  // 送る前の確認を送っている間は、場所を空けずに押せなくするだけ
    const kikazu = (b.hani || []).some(x => x.id !== 'mono' && x.v === 'jibun');
    return `<div class="bz-ch${jobs(b).length < 3 ? ' bz-2' : ''}" role="group" aria-label="仕事を動かす">${kikazu ? '<p>押すと、聞かずに送る</p>' : ''}${jobs(b).map(s =>
      `<button type="button" data-a="ugokasu" data-n="${s.id}" aria-label="「${esc(s.na)}」を動かす"${off}>${IC.go}<span>${esc(s.na)}</span>${s.ai === b.ai && s.mo === b.mo ? '' : `<small>${esc(BZ.moNa(s))}</small>`}</button>`).join('')}</div>`;
  }
  const ie = sv('<path d="M2.200 7.300L8 2.200l5.800 5.100M3.700 6.200v7h3v-3.700h2.600v3.700h3v-7"/>');
  /* アーカイブした所は、読むだけ。設定は、戻してから変える。 */
  const TAB = p => p.archive ? [['mono','作った物',p.mono?.length],...(isH(p) ? [] : [['ki','記録']])] : isH(p) ? [['wa','話'],['men','メンバー',p.men.length],['mono','作った物',p.mono?.length],['set','設定']] :
    [['shi','仕事',jobs(p).length > 1 && jobs(p).length],['mono','作った物',p.mono?.length],['ki','記録'],['set','設定']];
  const tabs = (p,k) => TAB(p).map(([i,w,c]) => `<a href="#bot/${p.id}/${i}"${i === k ? ' aria-current="true"' : ''}>${w}${c ? `<b>${c}</b>` : ''}</a>`).join('');
  /* 固定と通知。PC は会話の上、iPhone は設定に出す。 */
  function fuB(p) {
    const f = BZ.fu(p), b = (k,on,w,ic) => `<button type="button" class="tk-fu" data-a="fu" data-p="${p.id}" data-k="${k}" aria-pressed="${on}" aria-label="${w}" title="${w}">${ic}</button>`;
    return b('tome',!!f.tome,f.tome ? '一覧の上の固定を外す' : '一覧の上に固定する',f.tome ? hoshiX : hoshiO) + b('mute',!!f.mute,f.mute ? '通知を受ける' : '通知を止める。質問だけは数に出る',f.mute ? bellX : bell);
  }
  function fuH(p) {
    if (!IP) return '';
    const f = BZ.fu(p), sui = (k,on,w) => `<button type="button" class="bz-sui" role="switch" aria-checked="${on}" aria-label="${w}" data-a="fu" data-p="${p.id}" data-k="${k}"><i></i></button>`;
    return BZ.row('一覧の上に固定する',sui('tome',!!f.tome,'一覧の上に固定する')) + BZ.row('<b>通知を止める</b><small>質問だけは数に出る</small>',sui('mute',!!f.mute,'通知を止める'));
  }
  const kaiwa = (sc,na) => `<section class="bz-kw"><div class="bz-lo" data-sc="${sc}" tabindex="-1" aria-label="${na}"></div><div class="tk-pi"></div><div class="bz-write"></div></section>`;
  const pn = '<nav class="bz-tb1" aria-label="設定など"></nav><div class="bz-pn"></div>';
  const ue = p => isH(p) ? `<a class="tk-men" href="#bot/${p.id}/men" aria-label="メンバー ${p.men.length} 体">${p.men.slice(0,5).map(i => kao(dareka(i),24)).join('')}<span>${p.men.length}</span></a>` : `<p>${ne(p.yaku)}</p>`;
  /* 書く欄の左下。bot はモデルと「新しい話」、グループは @ と、だれが答えるか。 */
  function shita(p,oya) {
    if (isH(p)) return `<button type="button" class="tk-at" data-a="yobi" aria-label="bot を呼ぶ" title="bot を呼ぶ">@</button><small class="tk-dare">${BZ.kotaeruW(p,oya,BZ.draft(dkey(p.id,oya)))}</small>`;
    const l = (p.log || []).filter(x => !x.oya);
    return oya ? '' : BZ.models(p,'b') + (l.length && !l.at(-1).kiri && !BZ.ugoki(p) ? `<button type="button" class="tk-atarashi" data-a="kiri" title="ここから前の会話を読まずに答える">${IC.plus}<span>新しい話</span></button>` : '');
  }
  const shitaKae = (ka,p,oya) => BZ.put(q('.bz-wm',ka),shita(p,oya));
  function kaku(el,p,oya,label) {
    if (p.archive) return BZ.put(el,`<div class="tk-ark"><span>アーカイブしてある</span>${bt('modosu','一覧に戻す','',`data-i="${p.id}"`)}</div>`);
    BZ.put(el,BZ.writer(p,dkey(p.id,oya),label,p.na+(oya ? ' の話に返信' : 'に書く')));
    BZ.put(q('.bz-wm',el),shita(p,oya));
    q('.bz-ok',el).disabled = BZ.yasumi(p);
    const t = q('.bz-rb',el), w = BZ.draft(dkey(p.id,oya));
    BZ.bunKae(t,w);
  }
  function sureshi(el,p,oya) {
    const lo = q('.bz-lo',el);
    if (lo.dataset.sc !== 'th'+oya) lo.dataset.sc = 'th'+oya;
    BZ.put(lo,BZ.sureH(p,oya));
    kaku(q('.bz-write',el),p,oya,'返信を書く');
  }
  function heya(el,p) {
    const put = BZ.put, r = route(), sure = r.b === 's' && r.c, hajime = TAB(p)[0][0];
    const k = TAB(p).some(t => t[0] === r.b) ? r.b : IP ? '' : hajime, panel = IP && !!k, ima = isH(p) ? '新しい話を書く' : '頼むことを書く';
    if (IP) {
      put(el,`<div class="${panel ? 'bz-ipn' : 'bz-ipk'}"><header class="bz-ih"></header>${panel ? pn : kaiwa('lo','会話')}</div>`);
      const tsugi = panel || isH(p) ? '' : BZ.tsugiB(p);  // iPhone の会話からは仕事の設定が見えないので、名前の下に出す
      const shitaW = sure ? esc(p.na) : isH(p) && !panel ? p.men.map(i => esc(dareka(i).na)).join('・') : tsugi;
      put(q('.bz-ih'),`<a class="bz-maru" href="#bot${panel || sure ? '/'+p.id : S.sagasuKara === p.id ? '/sagasu' : ''}" aria-label="${panel || sure ? '会話に戻る' : S.sagasuKara === p.id ? '検索に戻る' : 'ホームに戻る'}">${IC.back}</a>${sure ? '' : BZ.kaoP(p,36)}<div><b>${sure ? 'スレッド' : esc(p.na)}</b>${shitaW ? `<small>${shitaW}</small>` : ''}</div>${panel || sure ? '' : `<a class="bz-maru" href="#bot/${p.id}/${hajime}" aria-label="${isH(p) ? '話・メンバー・作った物・設定' : '仕事・作った物・記録・設定'}">${ten}</a>`}`);
    } else {
      put(el,`<div class="bz-he"><nav class="bz-ra" data-sc="ra" aria-label="グループと bot の一覧"></nav><div class="bz-nk1"><header></header>${kaiwa('lo','会話')}</div><aside class="bz-pa"></aside></div>`);
      put(q('.bz-ra'),BZ.ichiran());
      put(q('.bz-nk1>header'),`${BZ.kaoP(p,36)}<b>${esc(p.na)}</b>${ue(p)}${p.archive ? '' : `<div class="tk-fus">${fuB(p)}</div>`}`);
      put(q('.bz-pa'),sure ? `<header class="tk-sh"><b>スレッド</b><small>${esc(p.na)}</small><a href="#bot/${p.id}" aria-label="スレッドを閉じる" title="閉じる">${IC.x}</a></header>${kaiwa('th'+sure,'スレッド')}` : pn);
    }
    const mannaka = q('.bz-nk1') || el;
    if (IP && sure) sureshi(el,p,sure);
    else if (!panel) {
      const lo = q('.bz-lo',mannaka);
      if (lo.dataset.sc !== 'lo') lo.dataset.sc = 'lo';  // iPhone では、スレッドと会話が同じ要素を使う。sureshi が付けた名前を戻す
      put(lo,isH(p) ? BZ.gurupuH(p) : BZ.toukuH(p) + chip(p));
      kaku(q('.bz-write',mannaka),p,'',ima);
      if (sure) sureshi(q('.bz-pa'),p,sure);
    }
    BZ.tatamu();
    if (k && !sure) {
      put(q('.bz-tb1'),tabs(p,k));
      const e = q('.bz-pn'), u = panel && !isH(p) && BZ.ugoki(p);
      if (e.dataset.sc !== 'pn-'+k) e.dataset.sc = 'pn-'+k;
      put(e,(u && !(k === 'shi' && BZ.testing(BZ.hiraita(p))) ? BZ.ugo(u,'b',p.id,BZ.ugoAi(p)) : '') + BZ.panel(p,k));
    }
  }
  /* 探して開いた行を、真ん中に出して 1 回だけ色を付ける。 */
  function hikaraseru() {
    const e = S.hikaru && all(`[data-r="${S.hikaru}"]`).at(-1);
    if (!e) return;
    S.hikaru = '';
    e.scrollIntoView({block:'center'});
    e.classList.add('tk-hikaru');
  }
  Object.assign(BZ,{heya,fuH,hikaraseru,ie,bellX,shitaKae});
})();
