/* 長い文とフォルダの場所の保存。欄を離れた時に保存し、できなければ文を残して知らせる。
   書き始めた時の値 (S.moto) と今の値が違えば、別の端末で変わっている。黙って上書きせず、どちらを使うか選んでもらう。 */
;(() => {
  const {S,esc,tokoro,job,bt,route,go,post,fail} = BZ;
  const NA = {suru:'する事',saki:'自動で動くときの条件',na:'名前',yaku:'bot の説明',me:'グループの決まり',folder:'フォルダの場所'};
  const KARA = ['saki','folder','me'];  // 空にしてよい欄
  const key = (n,i) => i === 'folder' ? BZ.folderId(n) : `${route().a}:${n}:${i}`;
  const folder = n => {
    const m = (n === 'd' ? BZ.form()?.d.shigoto[0] : job(n))?.miru?.find(x => x.id === 'folder');
    return m && ['mai','yobu'].includes(m.v) ? m : null;
  };
  const ima = (n,i) => i === 'folder' ? folder(n)?.saki || '' : (n ? job(n) : tokoro())?.[i] ?? '';
  const butsukaru = (n,i) => S.moto.has(key(n,i)) && S.moto.get(key(n,i)) !== ima(n,i);
  const wasureru = k => { for (const m of [S.edits,S.moto,S.mihozon]) m.delete(k); };
  /* 返事を待っている変更か。断られたときのために、書いた文をまだ捨てない。 */
  const matsu = (n,i) => S.kae.some(o => !o.sunda && o.b === route().a && (o.s || '') === n && (i === 'folder' ? 'miru' : i) in o.to);
  function mi(i,n = '') {
    const o = `data-n="${n}" data-k="${i}"`, f = i === 'folder';
    if (!S.mihozon.has(key(n,i))) return '';
    if (!butsukaru(n,i)) return `<div class="bz-mi" role="alert">${f ? 'フォルダの場所を、' : ''}まだ保存していない${bt('hozon','保存する','',o)}</div>`;
    return `<div class="bz-mi bz-futa" role="alert"><p>書いている間に、別の端末でこう変わった</p><p>${esc(ima(n,i)) || '（空）'}</p>
      <div class="bz-bts">${bt('suteru','変わった方を使う','',o)}${bt('hozon','自分が書いた方を使う','',o)}</div></div>`;
  }
  function hozon(n,i,osu = false) {
    const k = key(n,i), v = S.edits.get(k), w = v?.trim();
    if (v == null || !w && !KARA.includes(i) || w === ima(n,i) && !matsu(n,i)) { wasureru(k); BZ.paint(); return; }
    if (!osu && butsukaru(n,i)) { S.mihozon.add(k); BZ.paint(); return; }
    S.mihozon.delete(k);
    if (i === 'folder') return BZ.miruChange(n,i,w ? S.folderV.get(k) || folder(n)?.v || 'mai' : 'nashi');
    const moto = S.moto.get(k);
    S.moto.set(k,w);
    BZ.save(n,{[i]:w},() => { if (S.edits.get(k) === v) wasureru(k); }).then(r => {
      if (r || !S.edits.has(k)) return;
      S.moto.set(k,moto);
      S.mihozon.add(k);
      BZ.paint();
    });
  }
  /* 動かす前に、まだ保存していない文を保存する。名前と説明も AI に渡る。別の端末で変わっていれば、動かさずにその欄を開く。 */
  function hozonMae(n) {
    const l = [...(n ? [[n,'folder']] : []),...(n && n !== 'd' ? [[n,'suru'],[n,'saki']] : []),...(n === 'd' ? [] : [['','na'],['','yaku']])]
      .filter(([s,i]) => S.mihozon.has(key(s,i)));
    const x = l.find(([s,i]) => butsukaru(s,i));
    if (x) {
      S.reveal = '.bz-futa';
      fail(`していない。「${NA[x[1]]}」が、書いている間に別の端末で変わった。どちらを使うか選んでほしい`);
      go(`bot/${route().a}/${x[0] ? 'shi/' + x[0] : 'set'}`);
      return false;
    }
    for (const [s,i] of l) hozon(s,i);
    return true;
  }
  function edit(e,commit) {
    const {i,n=''} = e.dataset;
    if (i === 'na' && e.value.includes('\n')) e.value = e.value.replace(/\s*\n\s*/g,' ');
    const v = e.value;
    if (i === 'text') return BZ.keep(e.dataset.k,v);
    if (i === 'oboe') return BZ.keep('o'+route().a,v);
    if (i === 'sagasu') return BZ.sagasuKae(v);
    if (route().a === 'gurupu') return BZ.gurupuKae(i,v);
    if (!Object.hasOwn(NA,i)) return;
    if (route().a === 'tsukuru' && i !== 'folder') {
      const {d} = BZ.form();
      if (i === 'na' && d.na !== v) { d.na = v; BZ.invalidate('d'); }
      if (i === 'suru' && d.shigoto[0].suru !== v) BZ.changeDraft({suru:v},false);
      return;
    }
    const k = key(n,i);
    if (!S.edits.has(k)) S.moto.set(k,ima(n,i));
    S.edits.set(k,v);
    if (!commit) return;
    const w = v.trim();
    if (w === ima(n,i) && matsu(n,i)) return;
    if (w === ima(n,i) || !w && !KARA.includes(i)) e.value = ima(n,i);
    hozon(n,i);
  }
  /* 読み直す前に返事の来なかった変更。届いていれば何もしない。別の端末で変わっていれば、前の値に戻さない。 */
  function okurinaosu(l) {
    let kawatta = false;
    for (const o of l) {
      const t = BZ.mato(o);
      if (!t) continue;
      const kaita = Object.entries(o.to).map(([i,v]) => i === 'miru' ? [`folder:s:${o.b}:${o.s}`,v.find(x => x.id === 'folder')?.saki] : [`${o.b}:${o.s || ''}:${i}`,v])
        .filter(([k,v]) => S.edits.has(k) && S.edits.get(k).trim() === v).map(([k]) => [k,S.edits.get(k)]);
      const x = BZ.atai(o.to,t), sumi = x === BZ.atai(o.to,o.to);
      if (!sumi && x !== o.maeno) { kawatta ||= !kaita.length; continue; }
      for (const [k] of kaita) wasureru(k);
      if (!sumi) post(o).then(r => {
        if (r) return;
        for (const [k,w] of kaita) { S.edits.set(k,w); S.mihozon.add(k); }
        BZ.paint();
      });
    }
    if (kawatta) S.error = '読み直す前の変更は、別の端末で変わったので入れていない。いまの設定を確かめてほしい';
  }
  const suteru = (n,i) => { wasureru(key(n,i)); if (i === 'folder') S.folderV.delete(key(n,i)); BZ.paint(); };
  Object.assign(BZ,{mi,hozon,hozonMae,suteru,edit,okurinaosu});
})();
