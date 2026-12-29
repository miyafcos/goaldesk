/* ペットの画像は 6 コマを横に並べた絵を使う。設定には p/ と作品の番号だけを渡す。 */
;(() => {
  const {S,q,all,men,esc,jiL} = BZ;
  let previous, pets, byId;
  const normalize = w => String(w || '').normalize('NFKC').toLowerCase().replace(/[ァ-ヶ]/g,c=>String.fromCharCode(c.charCodeAt(0)-96));
  // カタログはこのファイルの後に入る。見本に埋め込んだ絵も、会話の行数分は複製しない。
  function catalog() {
    if (!pets || previous !== BZ.petCatalog) {
      previous = BZ.petCatalog;
      byId = new Map();
      for (const x of previous || []) {
        if (!/^[a-zA-Z0-9_-]+$/.test(x.id) || byId.has(x.id)) continue;
        if (x.src !== '/bot_kao/pets/'+x.id+'.webp' && !/^data:image\/webp;base64,[a-zA-Z0-9+/]+={0,2}$/.test(x.src)) continue;
        byId.set(x.id,{...x, label:x.ja || x.name, terms:normalize([x.ja,x.name,x.tags].join(' '))});
      }
      pets = [...byId.values()];
    }
    return pets;
  }
  function src(x) {
    if (!x.src.startsWith('data:')) return x.src;
    if (x.blob) return x.blob;
    try {
      const bytes = Uint8Array.from(atob(x.src.split(',')[1]),c=>c.charCodeAt(0));
      return x.blob = URL.createObjectURL(new Blob([bytes],{type:'image/webp'}));
    } catch { return ''; }
  }
  function face(x,s,na,live=false,lazy=false) {
    const letter = jiL(String(na || x.label || '').trim())[0] || 'b';
    const url = src(x);
    return `<span class="bz-kao gd-pet${live?' gd-pet-live':''}" style="--s:${s}px" aria-hidden="true" data-letter="${esc(letter)}">${url?`<img class="gd-pet-sheet" alt="" src="${esc(url)}"${lazy?' loading="lazy"':''} decoding="async" draggable="false">`:''}</span>`;
  }
  function petFace(key,size,na,id) {
    catalog();
    const x = byId.get(key);
    if (!x) return '';
    const live = id && (S.data?.ugo?.[id] || S.data?.kai?.some(a => a.k !== 'yaru' && (a.h === id || a.b === id)));
    return face(x,size,na,live);
  }
  // 通信切れや壊れたシートでも、読めるまでは名前の頭文字を出す。
  const loaded = e => {
    const img=e.target;
    if (!img.matches?.('img.gd-pet-sheet')) return;
    const ok=e.type==='load' && img.naturalHeight && img.naturalWidth === 6*img.naturalHeight;
    img.parentElement?.classList.add(ok?'gd-pet-loaded':'gd-pet-error');
  };
  for (const type of ['load','error']) men.addEventListener(type,loaded,true);

  const play = '<path d="m7 4 12 8-12 8z"/>';
  const pause = '<path d="M8 5v14M16 5v14"/>';
  function petPicker(box,aite) {
    const items=catalog(), $=s=>q(s,box);
    const saved = /^p\/(.+)$/.exec(aite.kao || '')?.[1];
    let current=byId.get(saved) || items[0], paused=false, built=false;
    const pane=$('[data-p="p"]'), preview=$('.gd-pet-preview');
    if (!current) {
      pane.innerHTML='<p class="bz-cc">ペットの一覧を読み込めませんでした。</p>';
      return {show(){},key:()=>''};
    }
    pane.innerHTML=`<div class="gd-pet-search"><input type="search" aria-label="名前や種類でペットを探す" placeholder="名前や種類で探す" autocomplete="off" autocapitalize="none" spellcheck="false"><output aria-live="polite"></output></div>
      <div class="gd-pet-options" role="radiogroup" aria-label="ペット"></div>
      <details class="gd-pet-info"><summary>作品情報・利用条件</summary><div></div></details>`;
    const search=$('.gd-pet-search input'), grid=$('.gd-pet-options'), info=$('.gd-pet-info'), apply=$('[data-a="kd-kimeru"]');
    const credit=x => {
      const link=typeof x.url==='string' && /^https:\/\/[^\s]+$/.test(x.url) ?
        `<a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer" title="${esc(x.url)}">作品のページを開く</a>` : '';
      const rows=[['作品名',esc(x.name)],['作者',esc(x.author)],['ライセンス',esc(x.license)],['配布元',link]];
      q('div',info).innerHTML = `<dl>${rows.filter(([,v])=>v).map(([n,v])=>`<dt>${n}</dt><dd>${v}</dd>`).join('')}</dl>${BZ.petNotice?`<p>${esc(BZ.petNotice)}</p>`:''}`;
      info.scrollTop=0;
    };
    function motion() {
      const b=q('button',preview);
      preview.classList.toggle('gd-pet-paused',paused);
      const label=paused?'動きを見る':'動きを止める';
      b.title=label;
      b.setAttribute('aria-label',label);
      b.innerHTML=`<svg viewBox="0 0 24 24" width="18" height="18" stroke="currentColor" stroke-linejoin="round" stroke-linecap="round" stroke-width="2.3" fill="none" aria-hidden="true">${paused?play:pause}</svg>`;
    }
    function selected() {
      const layout=document.documentElement.dataset.gdLayout;
      const k=layout==='a'?0:layout==='c'?2:1;
      const home=IP?(innerWidth<360?[32,34,40]:[32,38,44])[k]:[24,30,36][k];
      const chat=[28,32,36][k];
      preview.innerHTML=`<div class="gd-pet-hero">${face(current,104)}</div><strong>${esc(current.label)}</strong>
        <button type="button"></button><div class="gd-pet-real">${[['ホーム',home],['チャット',chat]].map(([n,s])=>`<div>${face(current,s)}<small>${n}</small></div>`).join('')}</div>`;
      motion();
      const picture=q('.gd-pet-hero img',preview);
      const sync = () => {
        if (!box.open || !picture?.isConnected) return;
        const error=picture.parentElement.classList.contains('gd-pet-error');
        q('.gd-pet-warning',preview)?.remove();
        if (error) preview.insertAdjacentHTML('beforeend','<span class="gd-pet-warning" role="alert">絵を読み込めませんでした。</span>');
        if (box.classList.contains('kd-pet') && !box.hasAttribute('aria-busy')) apply.disabled = !key();
      };
      for (const e of ['load','error']) picture?.addEventListener(e,sync,{once:true});
      apply.disabled=!key();
      if (picture?.complete) sync();
      credit(current);
    }
    function choices() {
      const words=normalize(search.value).trim().split(/[\s,、]+/).filter(Boolean);
      const list=items.filter(p=>words.every(w=>p.terms.includes(w)));
      const focus=list.includes(current)?current:list[0];
      $('.gd-pet-search output').textContent=list.length+' 件';
      grid.innerHTML = list.map(x=>`<button type="button" role="radio" aria-checked="${x===current}" aria-label="${esc(x.label)}" tabindex="${x===focus?0:-1}" data-gd-pet="${esc(x.id)}" title="${esc(x.label)}">${face(x,60,x.label,false,true)}<span>${esc(x.label)}</span>${IC.ok}</button>`).join('') ||
        '<p class="gd-pet-empty">該当するペットはありません。</p>';
      grid.scrollTop=0;
      apply.disabled=!key();
      if (!words.length) q('[aria-checked=true]',grid)?.scrollIntoView({block:'nearest'});
    }
    function choose(b) {
      if (!b || b.disabled || !box.open || box.hasAttribute('aria-busy')) return;
      current=byId.get(b.dataset.gdPet);
      if (document.activeElement===search) search.blur();
      for (const el of all('[data-gd-pet]',grid)) {
        el.setAttribute('aria-checked',el===b);
        el.tabIndex=el===b?0:-1;
      }
      selected();
    }
    search.addEventListener('input',choices);
    search.addEventListener('keydown',e=>{
      if (e.isComposing || e.keyCode===229 || !['ArrowDown','Enter'].includes(e.key)) return;
      e.preventDefault();
      q('button',grid)?.focus();
    });
    grid.addEventListener('click',e=>choose(e.target.closest('[data-gd-pet]')));
    grid.addEventListener('keydown',e=>{
      const l=all('[data-gd-pet]',grid), idx=l.indexOf(e.target);
      if (idx<0 || e.isComposing || e.keyCode===229) return;
      const cols=getComputedStyle(grid).gridTemplateColumns.split(' ').length;
      const move={ArrowRight:1,ArrowLeft:-1,ArrowDown:cols,ArrowUp:-cols,Home:-idx,End:l.length-1-idx}[e.key];
      if (move===undefined) return;
      e.preventDefault();
      const b=l[Math.min(l.length-1,Math.max(0,idx+move))];
      b.focus(); choose(b);
    });
    preview.addEventListener('click',e=>{ if(e.target.closest('button')) { paused=!paused; motion(); } });
    const key=()=>q('[aria-checked=true]',grid) && q('.gd-pet-hero .gd-pet-loaded',preview)?'p/'+current.id:'';
    return {
      show() { if (!built) {built=true; choices(); selected();} },
      key
    };
  }
  function openPet(id,origin) {
    if (id && S.live && S.page===location.hash && !S.ime) BZ.openKao(id,origin);
  }
  men.addEventListener('click',e=>{
    const b=e.target.closest('[data-gd-icon]');
    if (!b || b.disabled) return;
    e.stopPropagation();
    queueMicrotask(()=>{
      if (!e.defaultPrevented && b.isConnected && !(e.detail && BZ.ugoita(b))) openPet(b.dataset.gdIcon,b);
    });
  });
  Object.assign(BZ,{petFace,petPicker,openPet});
})();
