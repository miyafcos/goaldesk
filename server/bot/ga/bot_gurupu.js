/* グループを作る画面と、右の面 (話・メンバー・設定)。 */
;(() => {
  const {S,q,esc,kao,bots,dareka,tokoro,isH,select,bt,back,post,go,fail,time,shimauL} = BZ;
  const MEN = 8, KAI = [[0,'しない'],[3,'3 回まで'],[6,'6 回まで'],[10,'10 回まで']];
  /* 検索の言葉に、グループの中身が混ざらないようにする (サーバーでも断る)。 */
  const web = b => b.shigoto?.some(s => s.miru.some(m => m.id === 'web' && ['mai','yobu'].includes(m.v)));
  const KOTAERU = men => [['erabu','内容に合う bot','1〜3 体を選んで答えさせる'],['zen','全員','同時に答える'],...men.map(i => [i,dareka(i).na,'いつもこの bot が答える']),['yobu','@ で呼んだときだけ','呼ばなければ、だれも答えない']];
  const form = () => S.gf ||= {na:'',me:'',men:[],kotaeru:'erabu',kai:6};
  /* 書かなければ、メンバーの名前。入らない分は、言葉の途中で切らずに数で出す (サーバーの bot_heya.py と同じ)。 */
  function jidouNa(men) {
    const l = men.map(i => dareka(i).na.replace(/\s*bot$/i,''));
    for (let n = l.length; n; n--) {
      const w = l.slice(0,n).join('・') + (n < l.length ? ` ほか ${l.length - n} 体` : '');
      if ([...w].length <= 16) return w;
    }
    return [...l[0] || ''].slice(0,24).join('');
  }

  function gurupu() {
    const f = form(), l = bots();
    f.men = f.men.filter(i => l.some(b => b.id === i));
    const ueH = `<header class="bz-hd">${IP ? back('bot','ホーム') : ''}<h1>グループを作る</h1></header>`;
    if (!l.length) return `<div class="bz-w" data-sc="w">${ueH}<p class="bz-cc">まだ bot がいない。先に bot を作ってほしい</p><p>${bt('shin',IC.plus+'bot を作る','teib')}</p></div>`;
    const men = l.map(b => {
      const n = f.men.indexOf(b.id), w = web(b), dame = w || n < 0 && f.men.length >= MEN;
      return `<li><button type="button" role="checkbox" aria-checked="${n >= 0}" data-a="gmen" data-i="${b.id}"${dame ? ' disabled' : ''}>${kao(b,36)}<span><b>${esc(b.na)}</b><small>${w ? 'ウェブを見る仕事があるので、入れられない' : esc(b.yaku)}</small></span><i>${n >= 0 ? IC.ok : ''}</i></button></li>`;
    }).join('');
    const kotaeru = KOTAERU(f.men.length > 1 ? f.men : []).filter(x => f.men.length > 1 || x[0] !== 'zen');
    if (!kotaeru.some(x => x[0] === f.kotaeru)) f.kotaeru = 'erabu';
    return `<div class="bz-w" data-sc="w">${ueH}<div class="gr">
      <section><h2>メンバー${f.men.length ? `<small>${f.men.length} 体</small>` : ''}</h2><ul class="gr-m">${men}</ul></section>
      <section><h2>名前</h2><textarea rows="1" class="bz-1" data-i="na" maxlength="24" aria-label="グループの名前" placeholder="${esc(jidouNa(f.men)) || '書かなければ、メンバーの名前になる'}">${esc(f.na)}</textarea>
      <h2>グループの決まり</h2><textarea rows="3" class="bz-1" data-i="me" maxlength="1000" aria-label="グループの決まり" placeholder="例　返事は 3 行まで。数字には、見た所を書く">${esc(f.me)}</textarea>
      ${f.men.length < 2 ? '' : `<h2>だれが答える？</h2><div role="radiogroup" aria-label="だれが答える？" class="bz-er">${kotaeru.map(([v,w,s]) => `<div class="${v === f.kotaeru ? 'on' : ''}"><button type="button" role="radio" aria-checked="${v === f.kotaeru}" tabindex="${v === f.kotaeru ? 0 : -1}" data-a="gerabu" data-v="${v}"><i></i><span><b>${esc(w)}</b><small>${s}</small></span></button></div>`).join('')}</div>
      <div class="gr-k">${BZ.row('bot どうしのやりとり',select('bot どうしのやりとり','gkai',KAI,f.kai))}</div>`}
      <div class="bz-bts bz-kt">${bt('gtsukuru',f.chuu ? '作っている' : 'グループを作る','teib',f.men.length && !f.chuu ? '' : 'disabled')}${f.men.length ? '' : '<small>メンバーを 1 体以上選ぶ</small>'}</div></section></div></div>`;
  }
  function gurupuKae(i,v) {
    if (i !== 'na' && i !== 'me') return;
    if (i === 'na') v = v.replace(/\s*\n\s*/g,' ');
    form()[i] = v;
  }
  function tsukuru() {
    const f = form();
    if (!f.men.length) return fail('メンバーを選んでほしい');
    f.chuu = 1;
    BZ.paint();
    // 読み直してから移る。先に移ると、まだ無いグループなのでホームが出て、すぐ書いた字がそちらに入る。
    post({k:'heya',d:{na:f.na.trim(),me:f.me.trim(),men:f.men,kotaeru:f.kotaeru,kai:+f.kai}}).then(r => {
      f.chuu = 0;
      if (r) S.gf = null;
      if (r && BZ.route().a === 'gurupu') go('bot/'+r.b); else BZ.paint();
    });
  }

  /* 右の面。話の一覧は、最後に動いた順。押すとスレッドが開く。 */
  function waP(p) {
    const l = BZ.waL(p).sort((a,b) => b.t - a.t);
    if (!l.length) return '<p class="bz-cc">まだ話は無い</p>';
    return `<ul class="gr-w">${l.map(w => {
      const re = w.re.filter(x => !x.jibun && x.b), dare = [...new Set([w.moto,...re].filter(x => x.b && !x.jibun).map(x => x.b))].slice(0,4), n = Math.max(w.moto.hen || 0,w.re.length);
      const u = BZ.kaiL(p,w.id).length, kiku = [w.moto,...w.re].some(BZ.kikuka), atara = BZ.midokuL(p).filter(x => (x.oya || x.id) === w.id).length;
      return `<li><a href="#bot/${p.id}/s/${w.id}"><b>${BZ.bun(w.moto.jibun ? w.moto.w : w.moto.na || w.moto.w)}</b><small>${dare.map(i => kao(dareka(i),18)).join('')}${u ? '<span class="bz-ugo">動いている</span>' : kiku ? BZ.owa('kiku') : `<span>返信 ${n} 件</span>`}${atara ? `<em class="bz-kz1">${atara}</em>` : ''}<time>${time(w.t)}</time></small></a></li>`;
    }).join('')}</ul>`;
  }
  function menP(p) {
    const hoka = bots().filter(b => !p.men.includes(b.id));
    return `<ul class="gr-l">${p.men.map(i => { const b = dareka(i); return `<li>${kao(b,32)}<a href="#bot/${b.id}"><b>${esc(b.na)}</b><small>${esc(b.yaku || '')}</small></a>${p.men.length > 1 ? bt('ghazu','外す','bz-shizu',`data-i="${i}" aria-label="${esc(b.na)} を外す"`) : ''}</li>`; }).join('')}</ul>
      ${hoka.length ? `<h3>足す</h3><ul class="gr-l">${hoka.map(b => `<li>${kao(b,32)}<span><b>${esc(b.na)}</b><small>${web(b) ? 'ウェブを見る仕事があるので、入れられない' : esc(b.yaku)}</small></span>${bt('gtasu','足す','',`data-i="${b.id}" aria-label="${esc(b.na)} を足す"${web(b) || p.men.length >= MEN ? ' disabled' : ''}`)}</li>`).join('')}</ul>` : ''}`;
  }
  const atai = (k,v) => S.edits.get(`${p0()}::${k}`) ?? v, p0 = () => BZ.route().a;
  const text = (label,k,x,rows,max,kara = '') => `<textarea rows="${rows}" class="bz-1" data-i="${k}" data-n="" aria-label="${label}" maxlength="${max}" placeholder="${kara}">${esc(atai(k,x))}</textarea>`;
  function setP(p) {
    const f = KOTAERU(p.men);
    return `<div class="bz-nh"><button type="button" class="bz-kb" data-a="kao" aria-haspopup="dialog">${BZ.kaoP(p,60)}<small>アイコンを変える</small></button><div>${text('グループの名前','na',p.na,1,24)}${BZ.mi('na')}</div></div>
      ${BZ.fuH(p)}${BZ.row('だれが答える',select('だれが答える','kotaeru',f.map(x => x.slice(0,2)),p.kotaeru))}${BZ.row('bot どうしのやりとり',select('bot どうしのやりとり','kai',KAI,p.kai))}
      <label class="bz-ran"><span>グループの決まり</span>${text('グループの決まり','me',p.me,3,1000,'書いた事は、メンバー全員が読む')}</label>${BZ.mi('me')}
      ${BZ.oboeH(p)}
      <div class="bz-ak">${S.kesu ? `<div class="bz-tm"><p>一覧から外れる。会話は残り、戻せる。</p><div class="bz-bts">${bt('shimau','アーカイブする')}${bt('kesu','そのまま使う','bz-shizu','data-v="0"')}</div></div>` : bt('kesu','このグループをアーカイブする','bz-shizu')}</div>`;
  }
  const gurupuP = (p,k) => k === 'wa' ? waP(p) : k === 'men' ? menP(p) : k === 'set' ? setP(p) : null;

  /* グループ・スレッド・ホームで押した物。 */
  function osu(el) {
    const {a,i,k,n,p,o,v} = el.dataset, ka = el.closest('.bz-ka'), h = tokoro(p || undefined);
    switch (a) {
      case 'kiri': post({k:'kiri',b:h.id}); S.bottom = 'lo'; return true;
      case 'fu': {
        // 先に画面を替える。続けて押しても、同じ向きを 2 回送らない。
        const f = {...BZ.fu(h),[k]:!BZ.fu(h)[k]};
        S.data.fu = {...S.data.fu,[h.id]:f};
        post({k:'fu',b:h.id,[k]:f[k]}).then(r => { if (!r) BZ.sync(true); });
        BZ.paint();
        return true;
      }
      case 'tsuzuki': post({k:'tsuzukeru',b:h.id,n}); return true;
      case 'mou': { const x = BZ.sagasuG(h,n); if (x) BZ.sureE(h,x,{k:'mou',b:h.id,n}); return true; }
      case 'shita': BZ.shita(el); return true;
      case 'ie': if (S.sagasu) { BZ.sagasuT(); BZ.paint(); } return true;
      case 'sagasuT': BZ.sagasuT(); BZ.paint(); return true;
      case 'hiraku': {
        const sc = el.closest('[data-sc]')?.dataset.sc, tojita = S.hiraku.delete(n);
        if (!tojita) S.hiraku.add(n);
        BZ.paint();
        if (tojita) BZ.atama(sc,n);
        return true;
      }
      case 'henshin': S.fokasu = true; return true;
      case 'yobi': BZ.yobi(ka); return true;
      case 'yobuE': BZ.yobuErabu(ka,v); return true;
      case 'mitsuke': BZ.mitsuke(p,n,o); return true;
      case 'shimauake': S.shimauO = !S.shimauO; BZ.paint(); return true;
      case 'gmen': { const f = form(); if (f.men.includes(i)) f.men = f.men.filter(x => x !== i); else f.men.push(i); BZ.paint(); return true; }
      case 'gerabu': form().kotaeru = v; BZ.paint(); return true;
      case 'gtsukuru': tsukuru(); return true;
      case 'gtasu': BZ.save('',{men:[...h.men,i]}); return true;
      case 'ghazu': BZ.save('',{men:h.men.filter(x => x !== i)}); return true;
    }
    return false;
  }
  function kae(el) {
    const {c,n} = el.dataset, v = el.value;
    if (c === 'ate') BZ.ateKae(v);
    else if (c === 'gkai') form().kai = +v;
    else if (c === 'kai') BZ.save('',{kai:+v});
    else if (c === 'kotaeru') BZ.save('',{kotaeru:v});
    else if (c === 'dasu') post({k:'fu',b:tokoro().id,s:n,dasu:v}).then(r => { if (!r) BZ.resetSelect(); BZ.paint(); });
    else return false;
    return true;
  }
  /* スレッドの欄か面で Esc を押すと、スレッドを閉じる。書きかけの文は残る。 */
  function esc_(e) {
    if (e.key !== 'Escape') return false;
    if (e.target.matches('[data-i=sagasu]')) { e.target.value = ''; BZ.sagasuKae(''); return true; }
    const r = BZ.route();
    if (IP || r.b !== 's' || !e.target.closest('.bz-pa')) return false;
    go('bot/'+r.a);
    return true;
  }
  Object.assign(BZ,{gurupu,gurupuKae,gurupuP,osuT:osu,kaeT:kae,escKey:esc_});
})();
