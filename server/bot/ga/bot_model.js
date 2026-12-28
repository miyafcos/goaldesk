/* モデルと書く欄。一覧の元は GoalDesk の /api/hajime。bot で選べるかどうかだけを /api/bot から取る。 */
;(() => {
  const {S,q,esc,select,bot,job,bt,draft,fail} = BZ;
  const UEYA = '<svg class="ic" width="19" height="19" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 13V3M3.5 7.5 8 3l4.5 4.5"/></svg>';
  const model = (a,m) => ERA[a]?.mo?.find(y => y[0] === m);
  /* モデルの一覧は本体が読む。bot の設定より後に届くことがあり、それまでは名前を空けておく。 */
  const eraAru = () => AIJUN.some(a => ERA[a]?.mo?.length);
  const moNa = x => model(x.ai,x.mo)?.[1] || (eraAru() ? x.mo : '');
  const reason = a => S.data.era?.[a]?.dame || '';
  /* PC は選ぶ欄の中にロゴを描く。iPhone と、それを描けないブラウザでは、ボタンを押すと一覧の面が出る。 */
  const picker = !IP && CSS.supports('appearance','base-select');
  const groups = AIJUN.filter(a => ['Claude','Codex','agy','Grok'].includes(a));
  const efL = (l,ef) => [...(l.includes(ef) ? [] : [['','既定']]),...l.map(e => [e,e])];
  function models(x,kind) {
    const {ai:a,mo,ef} = x, cur = a + '|' + mo, m = model(a,mo), l = m?.[3] || [], attr = `data-for="${kind}"`;
    const logo = aiK(a,'bzlogo' + kind), na = moNa(x), dame = reason(a) ? `<small class="bz-disabled">${esc(reason(a))}</small>` : '';
    if (!picker) {
      const e = l.length ? ef || '既定' : '';
      return `<div class="bz-model">${bt('model',`${logo}<span>${esc(na)}</span>${e ? `<small>${esc(e)}</small>` : ''}`,'bz-pick',`${attr} aria-label="AI とモデル　${esc([a,na,e].join(' '))}" aria-haspopup="dialog"`)}</div>${dame}`;
    }
    const opts = groups.map(k => {
      const err = reason(k), label = esc(k + (err ? '　' + err : ''));
      const html = optMo((ERA[k]?.mo || []).map(([v,w]) => [k + '|' + v,w]),cur,k).replace(/agxo(\d+)/g,`bzopt${kind}${k}$1`);
      return `<optgroup label="${label}"${err ? ' disabled' : ''}>${html}</optgroup>`;
    }).join('');
    const unknown = !m ? `<option value="${esc(cur)}" selected disabled>${esc(na)}</option>` : '';
    return `<div class="bz-model"><span class="as bz-as">${logo}<select class="bz-mos" aria-label="AI とモデル" data-c="model" ${attr}>${unknown}${opts}</select></span>${l.length ? select('effort','effort',efL(l,ef),ef,attr) : ''}</div>${dame}`;
  }
  const target = kind => kind === 'd' ? BZ.form().d.shigoto[0] : kind === 'b' ? bot() : job(kind);
  function setModel(kind,v,isEffort = false) {
    const x = target(kind);
    if (!x) return;
    let to;
    if (isEffort) to = {ef:v};
    else {
      const [a,mo] = v.split('|'), m = model(a,mo);
      if (reason(a) || !m) return fail(reason(a) || 'モデルを選び直してほしい');
      to = {ai:a,mo,ef:m[3].includes(x.ef) ? x.ef : m[2] || ''};
    }
    if (kind === 'd') {
      Object.assign(BZ.form().d,to);
      BZ.changeDraft(to);
    } else BZ.save(kind === 'b' ? '' : kind,to);
  }
  /* モデルと effort を選ぶ面。iPhone では下から出る。選ぶか、面の外を押すと閉じる。 */
  function openModels(el) {
    const kind = el.dataset.for, x = target(kind), l = model(x.ai,x.mo)?.[3] || [], box = document.createElement('dialog');
    box.className = 'bz-picks';
    box.tabIndex = -1;
    box.setAttribute('aria-label','AI とモデル');
    const ef = !l.length ? '' : `<div class="bz-ef"><b>effort</b><div role="radiogroup" aria-label="effort">${efL(l,x.ef).map(([v,w]) =>
      `<button type="button" role="radio" aria-checked="${v === (l.includes(x.ef) ? x.ef : '')}" data-a="pickef" data-for="${kind}" data-v="${esc(v)}">${esc(w)}</button>`).join('')}</div></div>`;
    box.innerHTML = `<header><b>モデル</b>${bt('cancelModel','閉じる','bz-shizu')}</header>${ef}<div class="bz-picklist">` + groups.map(k =>
      `<h3>${k}${reason(k) ? '　' + esc(reason(k)) : ''}</h3>` + (ERA[k]?.mo || []).map(([m,w],i) =>
        bt('pick',aiK(k,'bzpick'+k+i) + `<span>${esc(w)}</span>` + (k === x.ai && x.mo === m ? IC.ok : ''),'',`data-for="${kind}" data-v="${k}|${esc(m)}" aria-pressed="${k === x.ai && x.mo === m}"${reason(k) ? ' disabled' : ''}`)).join('')
    ).join('') + '</div>';
    BZ.men.append(box);
    box.addEventListener('click',e => { if (e.target === box) box.close(); });
    box.addEventListener('close',() => { box.remove(); tatamu(); if (S.pending) BZ.paint(); });
    box.showModal();
    box.focus();
    q('[aria-pressed=true]',box)?.scrollIntoView({block:'nearest'});
  }
  const yasumi = b => !BZ.isH(b) && !!reason(b.ai);
  /* 書く欄。モデルと送るボタンの状態はあとから入れる。書いている間に欄ごと作り直さない。k は書きかけの文の置き場。 */
  function writer(b,k = b?.id || 'an',label = b ? '頼むことを書く' : '任せたい仕事を書く',na = b ? b.na + ' に頼む' : '案を作る') {
    const an = k === 'an';
    return `<div class="bz-ka${!an && IP ? '' : ' ake'}" role="group" aria-label="${esc(na)}">
      <textarea rows="${an ? 3 : 1}" class="bz-rb" data-i="text" data-k="${k}" aria-label="${esc(label)}" placeholder="${esc(label)}${IP ? '' : '　Ctrl+Enter で送る'}">${an ? esc(draft(k)) : ''}</textarea>
      <div class="bz-wm">${an ? '<small>送ると、仕事の案ができる</small>' : ''}</div>
      <button type="button" class="bz-ok" data-a="${an ? 'an' : 'tanomu'}" aria-label="送る"${an && S.an ? ' disabled' : ''}>${UEYA}</button></div>`;
  }
  /* iPhone の書く欄は、書いていない間は 1 段にたたむ (GoalDesk の書く欄と同じ)。モデルの面が出ている間は動かさない。 */
  function tatamu() {
    const f = IP && q('.bz-write .bz-ka');
    // 開くのは文の欄に入った時だけ。モデルのボタンを押した時に開くと、ボタンが指の下から動いて押せない。
    const t = f && q('.bz-rb',f);
    if (t && !q('dialog[open]')) f.classList.toggle('ake',!!t.value.trim() || t === document.activeElement);
  }
  Object.assign(BZ,{eraAru,models,moNa,setModel,openModels,writer,yasumi,tatamu});
})();
