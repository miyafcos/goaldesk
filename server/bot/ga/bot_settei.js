/* 仕事、作った物、記録、設定。長い文は欄を離れた時、選択はその場で変更する。 */
;(() => {
  const {S,esc,bun,id,bot,job,jobs,bt,select,route,time,jikan,hiW,owa,jou,post,busy,draft,mi} = BZ;
  const field = (k,x,s = '') => S.edits.get(`${route().a}:${s}:${k}`) ?? x;
  const text = (label,k,x,n='',rows=1,max=1000,kara='') => `<textarea rows="${rows}" class="bz-1" data-i="${k}" data-n="${n}" aria-label="${label}" maxlength="${max}" placeholder="${kara}">${esc(field(k,x,n))}</textarea>`;
  /* 開いている仕事の番号。仕事が 1 つの bot では、いつも開いておく。 */
  const hiraita = b => jobs(b).length === 1 ? jobs(b)[0].id : S.open;
  function shi(b,s) {
    const hitotsu = jobs(b).length === 1, open = hiraita(b) === s.id, o = `data-n="${s.id}"`, t = BZ.tsugiW(s);
    // 仕事が 1 つで呼んだときだけ動くなら、下の「いつ動かす」と同じ事を 2 回書かない。
    const na = `<span><b>${esc(s.na)}</b>${hitotsu && !BZ.auto(s) ? '' : `<small>${BZ.itsuW(s)}${t ? '　' + (/\d/.test(t) ? '次は ' : '') + t : ''}</small>`}</span>`;
    const head = `<div class="bz-sr">${hitotsu ? `<div class="bz-st">${na}</div>` : `<button type="button" class="bz-st" data-a="ake" ${o} aria-expanded="${open}">${IC.next}${na}</button>`}${BZ.sui(b,s)}</div>`;
    if (!open) return `<div class="bz-sh">${head}</div>`;
    const gyou = (label,k,l,v) => BZ.row(label,select(label,k,l.map(x => x.slice(0,2)),v,o)), hoso = w => w ? `<p class="bz-gh">${esc(w)}</p>` : '';
    const nagai = [...new Set([15,30,60,s.nagai_fun])].sort((a,c) => a-c).map(m => [m,m+' 分で止めて知らせる']);
    const yame = BZ.yameL(s,s.id).map(([k,w]) => [k,k === 'jouken' ? '条件を満たしたら' : w]);
    return `<div class="bz-sh on">${head}<div class="bz-sb">
      <label class="bz-ran"><span>する事</span>${text('する事','suru',s.suru,s.id,3,8000)}</label>${mi('suru',s.id)}
      <div class="bz-bts">${bt('ugokasu',IC.go+'いま動かす','',o+(busy(b) ? ' disabled' : ''))}${bt('tame','送らずに試す','',o+(busy(b) || BZ.testing(s.id) ? ' disabled' : ''))}</div>${BZ.testH(s.id)}
      <div class="bz-gl">${BZ.miruH(s.id)}
      ${gyou('いつ動かす','itsu',BZ.itsuL,BZ.mode(s.itsu))}${s.itsu.k === 'jikoku' ? BZ.jikoku(s.itsu,s.id) : hoso(BZ.itsuL.find(x => x[0] === BZ.mode(s.itsu))?.[2])}
      ${BZ.auto(s) ? `<label class="bz-ran"><span>自動で動くときの条件</span>${text('自動で動くときの条件','saki',s.saki,s.id,1,1000,'書かなければ、毎回動かす')}</label>${mi('saki',s.id)}` : ''}
      ${gyou('知らせる','shiraseru',BZ.shiraL,s.shiraseru)}${dasuH(b,s)}${gyou('長くかかったら','nagai_fun',nagai,s.nagai_fun)}
      ${gyou('いつやめる','yame',yame,s.yame.k)}${s.yame.k === 'jouken' ? hoso(s.yame.w) : ''}
      ${BZ.row('モデル',BZ.models(s,s.id))}</div>
      ${hitotsu ? '' : `<div class="bz-bts">${bt('hazusu','この仕事を外す','bz-shizu',o)}</div>`}</div></div>`;
  }
  const forget = item => bt('wasure','忘れさせる','bz-shizu',`data-n="${esc(item.id)}"`);
  const oboeH = b => `<h3>覚えた事</h3>${b.oboe.map(x => BZ.row(`<b>${esc(x.w)}</b><small>${esc(x.moto)}　${time(x.t)}</small>`,forget(x),'oboe')).join('')}
      <div class="bz-ob"><input data-i="oboe" maxlength="500" value="${esc(draft('o'+b.id))}" aria-label="覚えさせる事" placeholder="覚えさせる事">${bt('oboe','覚えさせる')}</div>`;
  function settings(b) {
    const service = {gmail:'社外のメール',slack:'社内の Slack',line:'LINE'};
    const kaki = Object.entries(b.kaki || {}).map(([k,v]) =>
      BZ.row(esc(service[k]),select(service[k],'kaki',[['mijikai','短い'],['futsu','ふつう'],['teinei','ていねい']],v,`data-k="${esc(k)}"`))).join('');
    return `<div class="bz-nh"><button type="button" class="bz-kb" data-a="kao" aria-haspopup="dialog">${BZ.kao(b,60)}<small>アイコンを変える</small></button>
      <div>${text('bot の名前','na',b.na,'',1,16)}${mi('na')}${text('bot の説明','yaku',b.yaku)}${mi('yaku')}</div></div>
      ${BZ.fuH(b)}<h3>任せる範囲</h3>${BZ.haniH(b)}${kaki ? '<h3>文の長さ</h3>'+kaki : ''}
      ${oboeH(b)}
      <div class="bz-ak">${S.kesu ? `<div class="bz-tm"><p>動かなくなる。仕事・覚えた事・記録は残り、一覧から戻せる。</p><div class="bz-bts">${bt('shimau','アーカイブする')}${bt('kesu','そのまま使う','bz-shizu','data-v="0"')}</div></div>` : bt('kesu','この bot をアーカイブする','bz-shizu')}</div>`;
  }
  /* 日ごとにまとめ、新しい順に並べる。 */
  function records(b) {
    const l = b.log.filter(x => !x.jibun && x.owari).reverse();
    if (!l.length) return '<p class="bz-cc">まだ動いていない</p>';
    const hiL = Map.groupBy(l,x => hiW(x.t));
    return [...hiL].map(([hi,m]) => `<h3>${hi}</h3><ul class="bz-kil">` + m.map(x => {
      const naka = BZ.bodyH(x) + BZ.list(x.li) + BZ.teH(b,x,false,true) + (x.toi?.w ? `<p>${esc(x.toi.w)}${x.kotae ? `　<b>${esc(x.kotae)}</b>` : ''}</p>` : '');
      // 会話の返事には「問題なし」「できた」を付けない。仕事が 1 つだけの bot では、仕事の名前を書かない。
      const on = S.open === 'k'+x.id, k = jou(x), kaiwa = BZ.henji(x), s = job(x.shigoto,b);
      const na = kaiwa ? '会話' : s && jobs(b).length === 1 ? '' : x.na || s?.na;
      const w = `<span><b>${bun(x.w)}</b><small class="bz-kig">${kaiwa && ['nashi','deki'].includes(k) || !BZ.wH(x) ? '' : owa(k)}${na ? `<span>${esc(na)}</span>` : ''}</small></span><time>${jikan(x.t)}${x.byou ? `<small>${BZ.nagasa(Math.ceil(x.byou))}</small>` : ''}</time>`;
      return `<li class="${on ? 'on' : ''}">${naka ? `<button type="button" class="bz-st" data-a="ake" data-n="k${id(x.id)}" aria-expanded="${on}">${IC.next}${w}</button>` : `<div class="bz-st">${w}</div>`}${on && naka ? `<div class="bz-ha">${naka}</div>` : ''}</li>`;
    }).join('') + '</ul>').join('');
  }
  function monoH(b) {
    const a = route().c;
    if (!b.mono?.length) return '<p class="bz-cc">まだ無い</p>';
    return b.mono.map(m => {
      const open = a === m.id, key = b.id+'/'+id(m.id), w = S.mono.get(key);
      if (open && !S.mono.has(key)) {
        S.mono.set(key,null);
        totte('/api/bot/mono/'+key,{signal:AbortSignal.timeout(10000)}).then(x => {
          if (x.ok === false) throw Error();
          S.mono.set(key,x.w);
          BZ.paint();
        }).catch(() => { S.mono.set(key,false); S.offline = true; BZ.paint(); });
      }
      return `<div class="bz-sh${open ? ' on' : ''}"><a class="bz-st" href="#bot/${b.id}/mono${open ? '' : '/'+id(m.id)}" aria-expanded="${open}">
        ${IC.next}<span><b>${esc(m.na)}</b><small>${esc(m.sho)}　${time(m.t)}</small></span></a>
        ${open ? `<div class="bz-sb">${w === false ? bt('retry','もう一度読む') : w == null ? '<p class="bz-cc">読み込んでいる</p>' : `<div class="bz-bn an">${BZ.neB(kumu(w,1))}</div>${bt('utsusu','コピー','',`data-n="${esc(key)}"`)}`}</div>` : ''}</div>`;
    }).join('');
  }
  /* 仕事の結果を出す所。この bot が入っているグループがあるときだけ出す。 */
  function dasuH(b,s) {
    const l = BZ.heyaL().filter(h => h.men.includes(b.id));
    return !l.length ? '' : BZ.row('結果を出す所',select('結果を出す所','dasu',[['',b.na+' とのトーク'],...l.map(h => [h.id,h.na])],BZ.fu(b).dasu?.[s.id] || '',`data-n="${s.id}"`));
  }
  function panel(b,k) {
    if (BZ.isH(b)) return BZ.gurupuP(b,k) ?? monoH(b);
    if (k === 'mono') return monoH(b);
    if (k === 'ki') return records(b);
    if (k === 'set') return settings(b);
    return (!S.data.jidou && jobs(b).some(BZ.auto) ? `<p class="bz-cc">${BZ.offText}</p>` : '') +
      jobs(b).map(s => shi(b,s)).join('') + bt('tasu',IC.plus+'仕事を足す','bz-ts');
  }
  function save(n,to,done) {
    const b = BZ.tokoro();
    if (!b) return Promise.resolve(null);
    if (n) BZ.invalidate(n);
    const o = {k:'kaeru',b:b.id,to};
    if (n) o.s = n;
    return post(o,done);
  }
  function changeJob(key,to) {
    if (key !== 'd') return save(key,to);
    BZ.changeDraft(to);
    return Promise.resolve(true);
  }
  Object.assign(BZ,{oboeH:b => oboeH(b),panel,forget,save,changeJob,hiraita});
})();
