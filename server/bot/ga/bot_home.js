/* ホーム。答えを待っている物・動いている物・届いた返事・このあと動く物を、全部の会話から集めて出す。
   下の書く欄は会話と同じ場所にあり、宛先を選んで送る。iPhone では、動いている物の下にグループと bot の並びを置く。 */
;(() => {
  const {S,q,esc,bun,kao,jobs,isH,dareka,tokoroL,tokoro,heyaL,bots,kikuka,ms,jikan,hiW,bt,roko,keika,now,time} = BZ;
  const ATE = 'bz:ate';
  const saki = (p,x) => '#bot/'+p.id+(x?.oya ? '/s/'+x.oya : x && isH(p) ? '/s/'+x.id : '');
  const target = (p,x) => `data-a="mitsuke" data-p="${p.id}" data-n="${x.id}" data-o="${x.oya || ''}" href="${saki(p,x)}"`;
  /* だれの、どこの話か。グループなら、答えた bot とグループの名前。 */
  const na = (p,x) => `<b>${esc((isH(p) ? dareka(x?.b) : p).na)}</b>${isH(p) ? `<span>${esc(p.na)}</span>` : ''}`;
  const kaoX = (p,x,s = 36) => kao(isH(p) ? dareka(x?.b) : p,s);
  const kuk = (w,l,c = '') => l.length ? `<section class="hm-k ${c}"><h2>${w}</h2><ul>${l.join('')}</ul></section>` : '';

  /* 質問は、その場で答えられる。送る前の確認は、相手と文を見て決めるので会話を開く。 */
  function machiH() {
    const l = tokoroL().flatMap(p => BZ.machiL(p).map(x => ({p,x}))).sort((a,b) => ms(b.x.t) - ms(a.x.t));
    // 新しい順に並べるのは、開いた時だけ。開いている間に届いた分は下に足し、押そうとした物を動かさない。
    const jun = S.machiJ ||= [];
    for (const {x} of l) if (!jun.includes(x.id)) jun.push(x.id);
    l.sort((a,b) => jun.indexOf(a.x.id) - jun.indexOf(b.x.id));
    const yameru = bots().filter(b => jobs(b).some(s => s.yameru)).map(b => `<li class="hm-m">${kao(b,36)}<div><p class="hm-u"><b>${esc(b.na)}</b></p>${BZ.yameruH(b)}</div></li>`);
    return kuk('答えを待っている',[...l.map(({p,x}) => {
      const old = p.machi?.some(y => y.id === x.id), question = old && !BZ.teMachi(x) && x.toi?.w;
      const toi = old ? '' : BZ.toiH(p,x), te = (x.te || []).filter(t => t.st === 'mada' && (t.kiku ?? t.v === 'kiku')).length;
      const source = `${na(p,x)}${x.shigoto && x.na ? `<span class="nr-job">${esc(x.na)}</span>` : ''}`;
      return `<li class="hm-m" data-r="${x.id}">${kaoX(p,x)}<div><p class="hm-u">${IP ? `<span class="nr-source">${source}</span>` : source}<time>${time(x.t)}</time></p>${toi || `<p>${bun(question || x.w)}</p>`}
        <p class="hm-b">${te ? `<a class="bt nr-decide" ${target(p,x)}>${te} 件を確かめて決める${IC.next}</a>` : `<a class="lk" ${target(p,x)}>${question ? '質問に答える' : '会話を開く'}</a>`}</p></div></li>`;
    }),...yameru],'hm-machi');
  }
  /* 動いている物。グループでは 1 つの話を 1 行にまとめ、何体が答えているかを出す。 */
  function ugoH() {
    const l = bots().flatMap(b => { const u = BZ.ugoki(b); return u ? [{p:b,b,u,oya:'',w:BZ.job(u.s,b)?.na || BZ.zenbu(b).findLast(x => x.jibun && !x.oya)?.w || '',ai:BZ.ugoAi(b)}] : []; });
    for (const [k,m] of Map.groupBy((S.data.kai || []).filter(u => u.k !== 'yaru'),u => u.h+'/'+u.oya)) {
      const p = tokoro(k.split('/')[0]), u = m[0], b = u.b ? dareka(u.b) : null;
      if (p) l.push({p,b,u:m.length > 1 ? {...u,w:`${m.length} 体が考えている`} : u,oya:u.oya,w:BZ.zenbu(p).find(x => x.id === u.oya)?.w || '',ai:b?.ai});
    }
    return kuk('動いている',l.map(({p,b,u,oya,w,ai}) => `<li class="hm-g" data-r="g${p.id}${oya}"><a href="#bot/${p.id}${oya ? '/s/'+oya : ''}">${b ? kao(b,36) : BZ.kaoP(p,36)}<div>
      <p class="hm-u"><b>${esc((b || p).na)}</b>${isH(p) && b ? `<span>${esc(p.na)}</span>` : ''}</p>${w ? `<p class="hm-w">${esc(w)}</p>` : ''}</div></a>
      <p class="tk-i">${ai ? roko(ai,'hm'+p.id+oya,18) : ''}<span class="bz-ugo">${esc(u.w || '考えている')}</span>${u.mada ? '' : keika(ms(u.t0) || now()) + bt('tomeru','止める','',`data-kind="b" data-k="${p.id}"${oya ? ` data-o="${oya}"` : ''}`)}</p></li>`));
  }
  /* 一覧に出す 1 行。書式の記号を外して、初めの所だけを出す。 */
  const hira = x => (x.w?.trim() || x.body || '').replace(/^\s*\|?[\s:|-]+\|?\s*$/gm,'').replace(/[*`#>]+/g,'').replace(/\s*\|\s*/g,'　').replace(/\s+/g,' ').trim().slice(0,240);
  /* 届いた返事。話ごとに最後の 1 件。まだ見ていない物を先に、そのあとは新しい順。iPhone は並びにも新しい数が出るので、見ていない物だけ。 */
  function todoitaH() {
    const l = tokoroL().flatMap(p => {
      const midoku = BZ.fu(p).mute ? new Set() : new Set(BZ.midokuL(p).map(x => x.id)), m = new Map();
      for (const x of p.log || []) {
        const k = x.oya || (isH(p) ? x.id : ''), y = m.get(k) || {n:0};
        m.set(k,y);
        if (x.jibun) y.toi = x.w;
        else if (x.owari && x.b !== '' && x.owari !== 'tome') { y.x = x; y.n += midoku.has(x.id); y.t = BZ.henji(x) ? y.toi : ''; }
      }
      return [...m.values()].filter(y => y.x && !kikuka(y.x)).map(y => ({p,...y}));
    }).sort((a,b) => !!b.n - !!a.n || ms(b.x.t) - ms(a.x.t)), atara = l.filter(y => y.n);
    return kuk('届いた返事',(IP ? atara : l.slice(0,Math.max(6,atara.length))).map(({p,x,n,t}) =>
      `<li data-r="t${x.id}"><a class="hm-t${n ? ' hm-atara' : ''}" ${target(p,x)}>${kaoX(p,x)}<div><p class="hm-u">${na(p,x)}${n ? `<em>新しい${n > 1 ? ` ${n} 件` : ''}</em>` : ''}<time>${time(x.t)}</time></p>
      ${t || !BZ.henji(x) ? `<p class="hm-w">${esc(t || x.na)}</p>` : ''}<p class="hm-h">${BZ.nrError(x)}${BZ.ne(hira(x))}</p></div></a></li>`));
  }
  function yoteiH() {
    if (!S.data.jidou) return bots().some(b => jobs(b).some(BZ.auto)) ? kuk('このあと動く',[`<li class="bz-cc">${BZ.offText}</li>`]) : '';
    const l = bots().flatMap(b => jobs(b).filter(s => BZ.auto(s) && s.on).map(s => ({b,s,d:BZ.tsugiD(s.itsu)}))).sort((a,c) => (a.d || Infinity) - (c.d || Infinity));
    return kuk('このあと動く',l.slice(0,6).map(({b,s,d}) => `<li><a class="hm-y" href="#bot/${b.id}/shi/${s.id}">${kao(b,28)}<span><b>${esc(s.na)}</b><small>${d ? `${hiW(+d)} ${jikan(+d)}` : BZ.itsuW(s)}</small></span></a></li>`));
  }
  /* 宛先。前に書いた相手から始める。 */
  function ate() {
    if (!S.ate) try { S.ate = localStorage.getItem(ATE) || ''; } catch { /* 読めないときは、初めの相手にする */ }
    return tokoroL().find(p => p.id === S.ate) || tokoroL()[0];
  }
  function ateKae(v) {
    S.ate = v;
    try { localStorage.setItem(ATE,v); } catch { /* 覚えられなくても、この画面の間は使える */ }
    BZ.yobuTojiru();
    BZ.paint();
  }
  function ateH() {
    const a = ate(), g = (w,l) => l.length ? `<optgroup label="${w}">${l.map(p => `<option value="${p.id}"${p === a ? ' selected' : ''}>${esc(p.na)}</option>`).join('')}</optgroup>` : '';
    return `<label class="hm-ate"><span>宛先</span><select data-c="ate" aria-label="宛先">${g('グループ',heyaL())}${g('bot',bots())}</select>${isH(a) ? `<i>${a.men.length} 体</i>` : ''}</label>`;
  }
  function home(el) {
    const put = BZ.put, aru = tokoroL().length;
    put(el,`<div class="hm${aru ? '' : ' hm-nashi'}"><div class="hm-l" data-sc="w"></div>${aru ? '<div class="bz-write"></div>' : ''}</div>`);
    const kara = aru || S.data.storage ? '' : `<p class="hm-kara">まだ bot がいない。任せたい仕事を書くと、bot の案ができる</p><p>${bt('shin',IC.plus+'bot を作る','teib')}</p>`;
    const ima = machiH() + ugoH(), todoita = todoitaH(), naka = ima + todoita, waki = yoteiH() + BZ.susumeH();
    put(q('.hm-l',el),IP ? `<div class="bz-w"><div class="hm-ue"><h1>ホーム</h1>${BZ.layoutButton()}${BZ.nrFilter()}<a class="bz-maru" href="#bot/sagasu" aria-label="会話を探す">${IC.find}</a></div>${kara}${ima}${BZ.ichiran()}${todoita}${waki}</div>` :
      `<div class="hm-n"><div class="nr-home-head"><h1>ホーム</h1>${BZ.layoutButton()}</div>${kara}<div class="hm-r"><div>${naka || (aru ? '<p class="bz-cc">まだ返事は無い。下の欄に頼むことを書くと始まる</p>' : '')}</div>${waki ? `<aside>${waki}</aside>` : ''}</div></div>`);
    if (!aru) return;
    const w = q('.bz-write',el), a = ate();
    put(w,BZ.writer(a,'home','頼むことを書く','宛先を選んで書く'));
    put(q('.bz-wm',w),ateH());
    q('.bz-ok',w).disabled = BZ.yasumi(a);
    const t = q('.bz-rb',w);
    BZ.bunKae(t,BZ.draft('home'));
    BZ.tatamu();
  }
  Object.assign(BZ,{home,hira,ate,ateKae});
})();
