/* グループと bot の並び。PC は左の列に 1 行ずつ、iPhone はホームの下に、最後の文と時刻を付けて出す。
   並びは、返事が来ても入れ替えない。固定した物だけを上に出す。 */
;(() => {
  const {S,bot,bots,heyaL,tokoroL,shimauL,isH,dareka,esc,ne,bun,id,jobs,kao,bt,shirase,owa,jou,ms,now,time,jikan,hiW,route,fu} = BZ;
  const kazu = p => { const n = shirase(p); return n ? `<em class="bz-kz1" aria-label="知らせ ${n} 件">${n}</em>` : ''; };
  /* 自動の仕事があるときだけ、次にいつ動くかを出す。 */
  function tsugi(b) {
    const l = jobs(b).filter(BZ.auto), on = S.data.jidou ? l.filter(s => s.on) : [];
    if (!l.length) return '';
    if (!on.length) return '自動は止めている';
    const s = on.filter(x => x.itsu.k === 'jikoku').sort((a,c) => BZ.tsugiD(a.itsu)-BZ.tsugiD(c.itsu))[0];
    return s ? '次 ' + BZ.tsugiW(s) : BZ.itsuW(on[0]);
  }
  /* その所のどこかで動いている物。 */
  const ugoku = p => !isH(p) && BZ.ugoki(p) || (S.data.kai || []).find(u => u.h === p.id && u.k !== 'yaru');
  const roko = (p,u,s) => { const a = isH(p) || u.b ? u.b && dareka(u.b).ai : BZ.ugoAi(p); return a ? BZ.roko(a,'li'+p.id,s) : ''; };
  const koko = p => route().a === p.id ? ' aria-current="true"' : '';
  function gyou(p) {
    if (p.storage === true) return BZ.storageRow();
    const u = ugoku(p), n = kazu(p), mute = fu(p).mute ? `<i class="tk-mu" title="通知を止めている">${BZ.bellX}</i>` : '';
    if (!IP) return `<li><a class="tk-lb${n ? ' on' : ''}" href="#bot/${p.id}"${koko(p)} title="${esc(p.na)}">${BZ.kaoP(p,26)}<b>${esc(p.na)}</b>${u ? `<span class="tk-ro" role="img" aria-label="動いている">${roko(p,u,16) || '<i></i>'}</span>` : ''}${mute}${n}</a></li>`;
    const x = p.log?.findLast(y => y.jibun ? !('kiri' in y) : y.owari && y.b !== ''), k = x && !x.jibun && jou(x), dare = !x ? '' : x.jibun ? '自分　' : isH(p) && x.b ? dareka(x.b).na+'　' : '';
    const w = u ? `${roko(p,u,15)}<span class="bz-ugo">${esc(u.w || '考えている')}</span>` : !x ? ne(isH(p) ? p.men.map(i => dareka(i).na).join('・') : p.yaku) :
      (k === 'kiku' || k === 'ng' ? owa(k) : '') + esc(dare + BZ.hira(x));
    const t = u?.t0 ? BZ.keika(ms(u.t0) || now()) : x ? `<time>${hiW(x.t) === '今日' ? jikan(x.t) : hiW(x.t)}</time>` : '';
    return `<li><a class="bz-lb${n ? ' on' : ''}" href="#bot/${p.id}">${BZ.kaoP(p,46)}${n}<span class="bz-l1"><b>${esc(p.na)}</b>${mute}${t}</span><small class="bz-l2">${w}</small></a></li>`;
  }

  /* 候補の文は「役目。見る所は A、B。作る物は C」と並んで届く。 */
  function wakeru(x) {
    const l = String(x.w || '').split('。').map(w => w.trim()).filter(Boolean), ato = k => l.find(w => w.startsWith(k))?.slice(k.length) || '';
    return {yaku:l[0] || '',miru:ato('見る所は'),dasu:ato('作る物は')};
  }
  const lack = x => (x.tarinai || []).join('、');
  const moto = k => [...S.data.kouho || [],...S.data.kyou || []].find(x => x.id === k);
  const previous = x => !x?.rei?.length ? '' : `<ul class="bz-rei">${x.rei.slice(0,3).map(r =>
    `<li><span>${ne(`「${Array.isArray(r) ? r[1] : r.w ?? r}」`)}</span><time>${time(Array.isArray(r) ? r[0] : r.t)}</time></li>`).join('')}</ul>`;
  const archived = () => S.data.shimau || [];

  /* ホームに出す候補。名前と役目だけを出し、押すと作る画面のその候補を開く。 */
  function osusume(na,l) {
    return !l.length ? '' : `<section class="bz-os"><h2>${na}</h2>${l.map(x =>
      `<button type="button" data-a="kouho" data-i="${id(x.id)}"><span><b>${esc(x.n || x.na)}</b><small>${ne(wakeru(x).yaku)}</small></span>${IC.next}</button>`).join('')}</section>`;
  }
  const susumeH = () => osusume('今日動かした bot',S.data.kyou || []) + osusume('bot にできる仕事',(S.data.kouho || []).filter(x => !lack(x)));
  /* 作る画面の候補。見る所・作る物・前に頼んだ文は、PC では全部、iPhone では名前を押した候補だけに出す。つなぐ物はいつも出す。 */
  function kouhoH(x,kyou) {
    const {yaku,miru,dasu} = wakeru(x), nai = lack(x), i = `data-i="${id(x.id)}"`, on = S.kouho === x.id, na = esc(x.n || x.na);
    const naka = [...(!IP || on ? [['見る所',miru],['作る物',dasu]] : []),['つなぐ物',nai]].filter(y => y[1]).map(([k,v]) => `<dt>${k}</dt><dd>${ne(v)}</dd>`).join('');
    const rei = IP && !on ? '' : (kyou ? '' : `<p>7 日で ${esc(x.kai)} 回、${esc(x.seki)} 本のセッションで頼んだ</p>`) + previous(x);
    return `<li class="bz-kh${on ? ' on' : ''}" data-kouho="${id(x.id)}"><div><h3>${IP ? `<button type="button" data-a="kuwashiku" ${i} aria-expanded="${on}">${na}${IC.next}</button>` : na}</h3><p>${kyou ? owa(x.owari) : ''}${ne(yaku)}</p>${naka ? `<dl>${naka}</dl>` : ''}</div>
      ${IP && !rei ? '' : `<div class="bz-kr">${rei}</div>`}
      <div class="bz-bts">${nai ? '' : bt('candidate',bot(S.tasu) ? '仕事に足す' : kyou ? 'これからも使う' : 'bot にする','',i + (S.an ? ' disabled' : ''))}${kyou ? '' : bt('ushi','もう勧めない','bz-shizu',i)}</div></li>`;
  }
  function candidates() {
    const l = S.data.kouho || [], bl = (na,m,kyou) => m.length ? `<section class="bz-bl"><h2>${na}</h2><ul>${m.map(x => kouhoH(x,kyou)).join('')}</ul></section>` : '';
    return bl('今日動かした bot',S.data.kyou || [],true) + bl('bot にできる仕事',l.filter(x => !lack(x))) + bl('つなぐと動かせる仕事',l.filter(lack)) ||
      '<p class="bz-cc">いまは仕事の候補がない</p>';
  }
  /* アーカイブした物は 1 行にまとめ、押すと並べる。開いて読むのは、戻さなくてもできる。 */
  function shimauH() {
    const l = shimauL();
    return !l.length ? '' : `<section class="tk-ks tk-sma"><button type="button" class="tk-smb" data-a="shimauake" aria-expanded="${S.shimauO}">${IC.next}アーカイブ<b>${l.length}</b></button>${!S.shimauO ? '' :
      `<ul>${l.map(p => `<li class="bz-sm"><a href="#bot/${p.id}"${koko(p)}>${BZ.kaoP(p,26)}<span>${esc(p.na)}</span></a>${bt('modosu','戻す','',`data-i="${p.id}" aria-label="${esc(p.na)} を戻す"`)}</li>`).join('')}</ul>`}</section>`;
  }
  const tasu = k => k === 'heya' ? `<a class="tk-pl" href="#bot/gurupu" aria-label="グループを作る" title="グループを作る">${IC.plus}</a>` : `<a class="tk-pl" href="#bot/tsukuru" data-a="shin" aria-label="bot を作る" title="bot を作る">${IC.plus}</a>`;
  const kukaku = (na,l,k,kara = !l.length) => !l.length && !kara ? `<section class="tk-ks"><h2>${na}${tasu(k)}</h2></section>` : `<section class="tk-ks"><h2>${na}${k ? tasu(k) : ''}</h2>${l.length ? `<ul class="bz-li">${l.map(gyou).join('')}</ul>` : k === 'heya' ?
    '<a class="tk-0" href="#bot/gurupu">bot を集めて、まとめて話す</a>' : '<a class="tk-0" href="#bot/tsukuru" data-a="shin">仕事を任せる bot を作る</a>'}</section>`;
  /* 連絡 bot の入口は、この中の初めの header の直後に入る。 */
  function ichiran() {
    const tome = tokoroL().filter(p => fu(p).tome), nokori = p => !fu(p).tome, narabi = () =>
      (tome.length ? kukaku('固定',tome) : '') + (tokoroL().length ? kukaku('グループ',heyaL().filter(nokori),'heya',!heyaL().length) : '') + kukaku('bot',[...bots().filter(nokori),...(S.data.storage && BZ.storageRow ? [{storage:true}] : [])],'bot',!bots().length) + shimauH();
    if (IP) return '<header hidden></header>' + narabi();
    const r = route();
    return `<header class="tk-hd">${BZ.sagasuI()}<a class="tk-lb tk-ho" href="#bot" data-a="ie"${r.a ? '' : ' aria-current="page"'}>${BZ.ie}<b>ホーム</b></a></header>${S.sagasu.trim() ? BZ.sagasuH() : narabi()}`;
  }
  Object.assign(BZ,{ichiran,kazu,tsugiB:tsugi,candidates,moto,archived,previous,susumeH,gyouP:gyou});
})();
