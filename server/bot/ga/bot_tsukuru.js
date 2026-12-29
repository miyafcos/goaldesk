/* 入口から頼んだ案と、試した結果を、サーバーの番号で引く。 */
;(() => {
  const {S,route,go,bot,bots,job,esc,kao,bt,select,back,post,now,ugo,owa} = BZ;
  const key = k => k === 'd' ? 'd:'+route().b : 's:'+route().a+':'+k;
  /* 「何を任せる？」の画面か。 */
  const onEntry = () => !route().b && route().a === 'tsukuru';
  function form() {
    const id = route().b;
    if (!id) return null;
    if (S.forms.has(id)) return S.forms.get(id);
    const a = S.data.an?.[id], d = a?.d || a;
    if (!d?.shigoto?.[0] || a.ima || a.ok === false) return null;
    const sent = S.added.get(id);
    const moto = sent?.moto || a.moto || '';
    const f = {d:structuredClone(d),ireru:sent?.ireru || '',moto,w:a.w || '',okutta:sent?.w || ''};
    S.forms.set(id,f);
    return f;
  }
  /* 読み直しても、作りかけの案・待っている案・試した結果・直しかけの文を続きから出す。 */
  const TSUZUKI = 'bz:tsuzuki', MAPS = ['forms','added','tests','edits','folderV','eranda','moto'];
  function nokosu() {
    // 返事の来ていない変更は、読み直したあとに同じ番号で送り直す。
    const d = {an:S.an,ready:S.ready,tasu:S.tasu,gf:S.gf,t:Date.now(),kae:S.kae.filter(x => !x.sunda)};
    for (const k of MAPS) d[k] = [...S[k]];
    try { BZ.kura().setItem(TSUZUKI,JSON.stringify(d)); } catch { /* 保存できないときも、開いている間は残る */ }
  }
  function modoru() {
    let d;
    try { d = JSON.parse(BZ.kura().getItem(TSUZUKI)); } catch { return; }
    if (!d) return;
    S.an = d.an || null;
    S.ready = d.ready || '';
    S.tasu = d.tasu || '';
    S.gf = d.gf || null;
    for (const k of MAPS) S[k] = new Map(d[k] || []);
    // 欄を離れる前に読み直した文は、まだ保存していない。
    for (const k of S.edits.keys()) S.mihozon.add(k);
    // 前に閉じた画面の古い変更は送らない。いまの設定を読んでから、送ってよい物だけを送り直す。
    if (Date.now() - d.t < 60000) S.okuri = d.kae || [];
  }
  const nai = t => now() - t.t0 > 20000;
  function update() {
    if (S.okuri.length) { const l = S.okuri; S.okuri = []; BZ.okurinaosu(l); }
    // 開いていた bot かグループが無くなったら (別の端末でアーカイブしたときなど)、ホームに戻る。
    if (S.live && S.page === location.hash && route().a && !['tsukuru','gurupu','sagasu','list'].includes(route().a) && !(route().a === 'storage' && S.data?.storage && BZ.storage) && !BZ.tokoro()) history.replaceState(null,'','#bot');
    const a = S.an;
    if (a) {
      const r = S.data.an?.[a.id];
      if (!r && nai(a)) { S.an = null; S.error = '頼んだ案が残っていない。もう一度頼んでほしい'; }
      if (r && !r.ima) {
        S.an = null;
        if (r.ok === false || !(r.d || r).shigoto?.length) S.error = r.w || '案を作れなかった';
        else if (onEntry() && !S.ime && !S.pressing) go('bot/tsukuru/'+a.id);
        else S.ready = a.id;
      }
    }
    for (const [k,t] of S.tests) {
      const r = S.data.tame?.[t.id];
      if (!r && nai(t)) S.tests.delete(k);
      if (r && !r.ima && !t.done) { t.done = true; if (t.hash === location.hash) S.reveal = '.bz-tm[data-result]'; }
    }
  }
  function an(moto = '') {
    if (S.an) return;
    const w = BZ.draft('an').trim();
    if (!moto && !w) return BZ.q('[data-i="text"]')?.focus();
    const ireru = S.tasu;
    post(moto ? {k:'an',moto} : {k:'an',w}, r => {
      S.an = {id:r.an,t0:now(),ireru,moto,w:moto ? '' : w};
      S.ready = '';
      S.added.set(r.an,S.an);
      S.reveal = '.bz-iri .bz-ug';
      if (route().v === 'bot' && route().a !== 'tsukuru') go('bot/tsukuru');
    });
  }
  function testH(k) {
    const t = S.tests.get(key(k));
    if (!t) return '';
    const r = S.data.tame?.[t.id];
    const b = k === 'd' ? form().d : bot(), s = k === 'd' ? b.shigoto[0] : job(k);
    if (!r || r.ima) return ugo({t0:t.t0,w:'試している',...r},'tame',t.id,s.ai);
    const x = r.kekka || r;
    const shirasu = r.shirasu ?? (['ng','kiku'].includes(x.owari) || s.shiraseru === 'mai' || s.shiraseru === 'deki' && x.owari === 'deki');
    const w = BZ.wH({...x,w:x.w || r.w});  // 「自分で止めた」のように、結果の種類と同じ文は 2 回書かない
    return `<div class="bz-tm" data-result role="status"><p><b>試した結果</b>${owa(x.owari)}</p>
      ${w ? `<p class="bz-hh${x.body || x.li?.length || x.te?.length ? ' on' : ''}">${w}</p>` : ''}${BZ.bodyH(x)}${BZ.list(x.li)}
      ${BZ.teH(b,x,true)}${x.toi?.w ? `<p>${BZ.bun(x.toi.w)}</p>` : ''}
      ${r.ok === false ? '' : `<p class="bz-shi">${shirasu ? 'この設定なら、bot のタブに数が出る' : 'この設定なら、知らせない'}</p>`}</div>`;
  }
  const testing = k => { const t = S.tests.get(key(k)); return !!(t && !t.done); };
  function changeDraft(to,draw = true) {
    Object.assign(form().d.shigoto[0],to);
    invalidate('d');
    if (draw) BZ.paint();
  }
  function invalidate(k) {
    const t = S.tests.get(key(k));
    if (!t) return;
    S.tests.delete(key(k));
    if (!t.done) post({k:'tomeru',tame:t.id});
    BZ.q('[data-result]')?.remove();
  }
  function decide(create,k) {
    const f = k === 'd' && form(), s = f ? f.d.shigoto[0] : job(k);
    // 書いていない欄があれば、そこへ移るだけにする。知らせを出すと、iPhone ではその欄に重なる。
    if (!s?.suru.trim()) {
      S.edit = true;
      BZ.paint();
      return BZ.q('[data-i="suru"]')?.focus();
    }
    if (f && !f.d.na.trim() && !f.ireru) return BZ.q('[data-i="na"]')?.focus();
    const d = f && structuredClone(f.d);
    const hash = location.hash;
    if (create) return post({k:'tsukuru',d,ireru:f.ireru,moto:f.moto}, r => {
      f.created = r.b;
      if (f.okutta && BZ.draft('an').trim() === f.okutta) BZ.keep('an','');  // できたので、書いた文は片付ける。書き直していれば残す
      if (hash === location.hash) go(IP && !f.ireru ? 'bot/'+r.b : `bot/${r.b}/shi/${r.s}`);
    });
    const name = key(k);
    post(f ? {k:'tame',d} : {k:'tame',b:bot().id,s:k}, r => {
      S.tests.set(name,{id:r.tame,t0:now(),hash});
      if (hash === location.hash) S.reveal = ':is(.bz-pn,.bz-ki) .bz-ug';
    });
  }
  function entry() {
    const a = S.an, b = bot(S.tasu);
    // 案を作るのは、いつも Claude。
    const pending = a ? ugo({t0:a.t0,w:'案を作っている',...S.data.an?.[a.id]},'an',a.id,'Claude') :
      S.ready ? `<a class="bt" href="#bot/tsukuru/${S.ready}">できた案を開く</a>` : '';
    const modoru = b ? back('bot/'+b.id+'/shi','仕事に戻る') : IP ? back('bot','ホーム') : '';
    return `${modoru ? `<header class="bz-hd">${modoru}</header>` : ''}<div class="bz-iri"><h1>${b ? esc(b.na)+' に' : ''}何を任せる？</h1>${BZ.writer(null)}${pending}</div>${BZ.candidates()}`;
  }
  function choices(name,k,l,cur,extra = '') {
    return `<h2>${name}</h2><div role="radiogroup" aria-label="${name}" class="bz-er">${l.map(([v,w,small]) =>
      `<div class="${v === cur ? 'on' : ''}"><button type="button" role="radio" aria-checked="${v === cur}" tabindex="${v === cur || !l.some(x => x[0] === cur) && v === l[0][0] ? 0 : -1}" data-a="choice" data-k="${k}" data-v="${v}"><i></i>
      <span><b>${BZ.ne(w)}</b>${small ? `<small>${esc(small)}</small>` : ''}</span></button>${v === cur && extra ? `<div class="bz-na">${extra}</div>` : ''}</div>`).join('')}</div>`;
  }
  function setup(s) {
    const i = s.itsu;
    return choices('いつ動かす？','itsu',BZ.itsuL,BZ.mode(i),i.k === 'jikoku' ? BZ.jikoku(i,'d') : '') +
      (BZ.auto(s) && s.saki ? `<p class="bz-sk">自動で動くときの条件<b>${esc(s.saki)}</b></p>` : '') +
      (BZ.auto(s) && !S.data.jidou ? `<p class="bz-cc">${BZ.offText}</p>` : '') +
      choices('何があったら知らせる？','shiraseru',BZ.shiraL,s.shiraseru) + choices('いつやめる？','yame',BZ.yameL(s,'d'),s.yame.k);
  }
  function decideH(f) {
    const existing = b => b.id === f.created || f.moto && BZ.jobs(b).some(s => s.moto === f.moto);
    const old = BZ.archived().find(existing), b = bots().find(existing);
    // iPhone では、この段を画面の下に固定する。
    const dan = w => `<div class="bz-bts bz-kt">${w}</div>`;
    if (old) return dan(bt('modosu',esc(old.na)+' を戻す','',`data-i="${old.id}"`));
    if (b) return dan(`<a class="bt" href="#bot/${b.id}">${esc(b.na)} を開く</a>`);
    // iPhone では、上の「いつ動かす？」を見ないまま押せるので、ボタンの上にも出す。
    return dan((IP ? `<p>いつ動かす　<b>${BZ.itsuW(f.d.shigoto[0])}</b></p>` : '') + bt('tame','送らずに試す','','data-n="d"'+(testing('d') ? ' disabled' : '')) + bt('tsukuru',f.ireru ? '仕事を足す' : 'bot を作る','teib')) + testH('d');
  }
  function detail(f) {
    const {d} = f, s = d.shigoto[0], b = bot(f.ireru), x = BZ.moto(f.moto);
    const face = b ? kao(b,72) : `<button type="button" class="bz-kb" data-a="kao" aria-haspopup="dialog">${kao(d,72)}<small>アイコンを変える</small></button>`;
    const name = b ? `<b class="bz-nn">${esc(b.na)}</b>` : `<textarea rows="1" class="bz-1" data-i="na" aria-label="bot の名前" placeholder="bot の名前" maxlength="16">${esc(d.na)}</textarea>`;
    return `<div class="bz-ta"><header class="bz-hd">${back('bot/tsukuru','選び直す')}<h1>${esc(s.na)}</h1><p>${BZ.ne(d.yaku)}</p></header>
      <section class="bz-nk"><div class="bz-nh">${face}<div>${name}
      ${select('入れる先','ireru',[['','新しい bot にする'],...bots().map(y => [y.id,y.na+' の仕事に足す'])],f.ireru)}</div></div>
      ${f.w ? `<p class="bz-ho">${BZ.ne(f.w)}</p>` : ''}
      <h3>する事<button type="button" class="lk" data-a="naosu">${S.edit ? '直し終える' : '直す'}</button></h3>
      ${S.edit ? `<textarea data-i="suru" data-n="d" rows="3" aria-label="する事" maxlength="8000">${esc(s.suru)}</textarea>` : `<div class="bz-bu"><p>${BZ.ne(s.suru)}</p></div>`}
      <dl class="bz-dl"><dt>見る所</dt><dd>${BZ.miruH('d')}</dd>${BZ.haniH(d,true)}
      <dt>モデル</dt><dd>${BZ.models(s,'d')}</dd></dl>
      ${x?.rei?.length ? `<div class="bz-mae"><h3>前に頼んだ文</h3>${BZ.previous(x)}</div>` : ''}</section>
      <aside class="bz-ki">${setup(s)}${decideH(f)}</aside></div>`;
  }
  function tsukuru() {
    const id = route().b, f = id && form(), a = S.data.an?.[id];
    const empty = () => back('bot/tsukuru','選び直す') + (a?.ima ? ugo(a,'an',id,'Claude') : `<p>${esc(a?.w || '案が見つからなかった')}</p>`);
    return `<div class="bz-w bz-tk" data-sc="w">${f ? detail(f) : id ? empty() : entry()}</div>`;
  }
  Object.assign(BZ,{form,an,update,testH,testing,changeDraft,invalidate,decide,tsukuru,nokosu,modoru});
})();
