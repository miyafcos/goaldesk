/* 見る所は仕事ごと、任せる範囲は bot ごとに決める。案と既存の設定で同じ部品を使う。 */
;(() => {
  const {S,bot,job,jobs,esc,select,q} = BZ;
  const miruW = {mai:'毎回見る',yobu:'会話で頼んだときだけ見る',nashi:'見ない',nai:'まだつないでいない'};
  const haniW = {jibun:'聞かずにする',kiku:'聞いてからする',shinai:'しない'};
  const issho = '手元の内容が検索の言葉に混ざるので、ウェブとほかの所は一緒に選べない';
  const active = x => x.v === 'mai' || x.v === 'yobu';
  const row = (name,form,cl='') => `<div class="bz-gy ${cl}"><div>${name}</div><div>${form}</div></div>`;
  function webReason(b,s) {
    const all = jobs(b).flatMap(x => x.miru || []).filter(active);
    if (all.some(m => m.id !== 'web')) return issho;
    if (b?.id && !all.some(m => m.id === 'web')) return '前の会話を検索に使わないよう、ウェブは新しい bot で選ぶ';
    if ([b,...jobs(b),s].some(x => S.data.era?.[x.ai]?.web !== true)) return 'この AI ではウェブを検索できない';
    return '';
  }
  const context = key => key === 'd' ? [bot(BZ.form().ireru) || BZ.form().d, BZ.form().d.shigoto[0]] : [bot(),job(key)];
  const folderId = key => key === 'd' ? 'folder:d:'+BZ.route().b : 'folder:s:'+BZ.route().a+':'+key;
  function miruH(key) {
    const [b,s] = context(key), seen = (s.miru || []).filter(active);
    const hasWeb = [...jobs(b),s].some(t => t.miru?.some(m => m.id === 'web' && active(m)));
    const zai = S.data.zai || [], web = webReason(b,s), path = s.miru?.find(m => m.id === 'folder');
    const namae = l => l.map(m => zai.find(z => z.id === m.id)?.na).filter(Boolean).join('、');
    const names = namae(seen), open = S.choose === key;
    const rows = zai.filter(z => !z.nai).map(z => {
      const m = (s.miru || []).find(x => x.id === z.id), k = z.id;
      const off = (k === 'web' ? !!web : hasWeb) && !active(m || {});
      const opts = (z.v || ['mai','yobu','nashi']).map(v => [v,miruW[v]]);
      const erabu = select(z.na,'miru',opts,(k === 'folder' && S.folderV.get(folderId(key))) || m?.v || 'nashi',`data-n="${key}" data-k="${esc(k)}" ${off ? 'disabled' : ''}`);
      const fid = folderId(key), folder = k === 'folder' && !off && (active(m || {}) || S.folderV.has(fid) || S.edits.has(fid)) ? `<label class="bz-folder"><span>フォルダの場所</span><input type="text" data-i="folder" data-n="${key}" maxlength="1024" value="${esc(S.edits.get(folderId(key)) ?? path?.saki)}" placeholder="フォルダの場所を書く"></label>${S.folderV.has(folderId(key)) ? '<p class="bz-cc">場所を書くと、見る所に入る</p>' : ''}` : '';
      return row(esc(z.na) + (k === 'web' && off ? `<small>${esc(seen.length ? issho : web)}</small>` : ''),erabu,off ? 'bz-unavailable' : '') + folder;
    }).join('');
    // つないでいない物は 1 行にまとめる。選ばれているのにつないでいない物は、閉じていても出す。
    const nai = namae((s.miru || []).filter(m => m.v === 'nai')), tsunagu = zai.filter(z => z.nai).map(z => z.na).join('、');
    const mada = (l,w) => l ? `<p class="bz-nashi"><b>${w}</b>${esc(l)}</p>` : '';
    return `<div class="bz-sources"><div class="bz-miru"><b>見る所</b><span>${esc(names || '見る所はない')}</span><button type="button" class="lk" data-a="miru" data-n="${key}" aria-expanded="${open}">${open ? '閉じる' : '変える'}</button></div>` +
      (open ? '' : mada(nai,miruW.nai)) + BZ.mi('folder',key) + (open ? `<div class="bz-source-list">${hasWeb ? `<p class="bz-cc">${issho}</p>` : ''}${rows}${mada(tsunagu,miruW.nai)}</div>` : '') + '</div>';
  }
  function miruChange(key,k,v) {
    const [b,s] = context(key), zai = S.data.zai.find(x => x.id === k);
    if (!zai || zai.nai || !zai.v.includes(v)) return BZ.fail('まだつないでいない');
    const miru = structuredClone(s.miru || []);
    let m = miru.find(x => x.id === k);
    if (!m) miru.push(m = {id:k,saki:''});
    m.v = v;
    if (active(m) && k === 'web' && webReason(b,s)) return BZ.fail(webReason(b,s));
    // 案は全体を持ち、作ってある仕事は変えた行だけを送る。
    const to = {miru:key === 'd' ? miru : [m]};
    if (k !== 'folder') return BZ.changeJob(key,to);
    const fk = folderId(key);
    m.saki = active(m) ? (S.edits.get(fk) ?? m.saki ?? '').trim() : '';
    const kaita = S.edits.get(fk);
    if (!active(m)) for (const x of [S.folderV,S.edits,S.mihozon,S.moto]) x.delete(fk);
    else if (!m.saki) {
      S.folderV.set(fk,v);
      BZ.paint();
      q('[data-i="folder"]')?.focus();
      return;
    }
    // 読めない場所なら断られる。選んだ見方と書いた場所は残し、直せるようにする。
    const moto = S.moto.get(fk);
    if (active(m)) { S.folderV.set(fk,v); if (kaita != null) S.moto.set(fk,m.saki); }
    BZ.changeJob(key,to).then(r => {
      if (r) { S.folderV.delete(fk); if (S.edits.get(fk) === kaita) for (const x of [S.edits,S.mihozon,S.moto]) x.delete(fk); }
      else if (S.edits.get(fk)?.trim()) { S.mihozon.add(fk); S.moto.set(fk,moto ?? ''); }
      BZ.paint();
    });
  }
  function haniH(b,create = false) {
    const old = create && bot(BZ.form().ireru);
    const l = (S.data.te || []).map(t => {
      const fixed = old && old.hani?.find(x => x.id === t.id);
      const v = (fixed || b.hani?.find(x => x.id === t.id))?.v || 'shinai';
      const choices = t.v.filter(k => !create || t.id === 'mono' || k !== 'jibun').map(k => [k,haniW[k]]);
      return {t,v,choices:t.nai || fixed || choices.length <= 1 ? null : choices};
    });
    const matome = (w,m) => m.length ? `<p class="bz-nashi"><b>${w}</b><span>${BZ.ne(m.map(x => x.t.na).join('、'))}</span></p>` : '';
    const rows = l.filter(x => x.choices).map(({t,v,choices}) => row(esc(t.na),select(t.na,'hani',choices,v,`data-k="${esc(t.id)}"`))).join('');
    // 選べる物だけを行にする。変えられない物とつないでいない物は、下に 1 行ずつでまとめる。
    if (!create) {
      const kotei = l.filter(x => !x.choices && !x.t.nai);
      return rows + Object.entries(haniW).map(([k,w]) => matome(w,kotei.filter(x => x.v === k))).join('') + matome('まだつないでいない',l.filter(x => x.t.nai));
    }
    const open = S.choose === 'hani';
    return `<dt>任せる範囲</dt><dd><div class="bz-miru"><div>${Object.entries(haniW).map(([k,w]) => matome(w,l.filter(x => x.v === k))).join('')}</div>${rows ? `<button type="button" class="lk" data-a="hani" aria-expanded="${open}">${open ? '閉じる' : '変える'}</button>` : ''}</div>${open ? rows : ''}</dd>`;
  }
  function haniChange(k,v) {
    const d = BZ.route().a === 'tsukuru' && BZ.form()?.d;
    const hani = structuredClone((d || bot()).hani || []);
    let x = hani.find(t => t.id === k);
    if (!x) hani.push(x = {id:k});
    x.v = v;
    if (d) { d.hani = hani; BZ.changeDraft({}); }
    else BZ.save('',{hani:[x]});
  }
  Object.assign(BZ,{row,folderId,miruH,miruChange,haniH,haniChange});
})();
