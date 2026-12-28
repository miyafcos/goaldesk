/* @ で bot を呼ぶ。候補は書く欄の上に出し、選ぶと名前が入る。だれが答えるかは、書いている間も欄の下に出す。 */
;(() => {
  const {S,q,all,esc,kao,isH,dareka,tokoro,zenbu} = BZ;
  const ZENIN = '全員';
  /* サーバーと同じ決まりで、文の中の呼ばれた bot を書いた順に返す。長い名前から見て、似た名前と取り違えない。
     @ で呼んだ相手が決まらないときは dame。本文にある名前で補わない。 */
  function yobareta(w,men) {
    const hoka = [...(S.data?.bots || []),...(S.data?.shimau || [])].filter(b => !men.includes(b)), na = b => b.na.toLowerCase();
    let nokori, dame = '';
    const sagasu = mae => {
      nokori = w.toLowerCase();
      const hit = [];
      for (const n of [...new Set([...men,...hoka].map(na))].sort((a,c) => c.length - a.length)) for (const m of mae) {
        const k = m + n, aru = men.filter(b => na(b) === n);
        for (let i = nokori.indexOf(k); i >= 0; i = nokori.indexOf(k)) {
          if (aru.length === 1) hit.push([i,aru[0]]);
          else if (m) dame ||= aru.length ? `同じ名前の bot が ${aru.length} 体いる` : `「${[...hoka].find(b => na(b) === n).na}」は、ここでは答えられない`;
          nokori = nokori.slice(0,i) + '\0'.repeat(k.length) + nokori.slice(i + k.length);
        }
      }
      return [...new Set(hit.sort((a,c) => a[0] - c[0]).map(x => x[1]))];
    };
    const l = sagasu(['@','＠']);
    if (dame) return {l:[],dame};
    nokori = nokori.replace(/[0-9a-z._%+-]+@[0-9a-z-]+(?:\.[0-9a-z-]+)+/g,'\0');  // メールアドレスの @ は数えない
    if (/[@＠](?:全員|みんな)/.test(nokori)) return {l:men,zen:true};
    return {l:l.length || /[@＠][^\s@＠]/.test(nokori) ? l : sagasu([''])};
  }
  const menB = p => p.men.map(dareka).filter(b => b.id && !b.archive);
  function kotaeruW(p,oya,w = '') {
    const men = menB(p), {l,zen,dame} = yobareta(w,men), na = l => esc(l.map(b => b.na).join(' → ')) + ' が答える';
    if (dame) return esc(dame);
    if (zen) return '全員が答える';
    if (l.length) return na(l);
    const kotaeta = oya ? [...new Set(BZ.waRows(p,oya).filter(x => x.b && !x.jibun).map(x => x.b))].map(dareka).filter(b => men.includes(b)) : [];
    if (kotaeta.length === 1) return na(kotaeta);
    return p.kotaeru === 'zen' ? '全員が答える' : p.kotaeru === 'yobu' ? '@ で呼んだ bot が答える' : p.kotaeru === 'erabu' ? '内容に合う bot が答える' : na([dareka(p.kotaeru)]);
  }
  /* 自分の文の中の @名前 に、色を付ける。 */
  function yobiH(p,w) {
    const na = isH(p) ? [ZENIN,'みんな',...p.men.map(i => dareka(i).na)].sort((a,b) => b.length - a.length).map(x => x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')) : [];
    return !na.length ? BZ.bun(w) : BZ.tsunagi(w).split(new RegExp(`([@＠](?:${na.join('|').replaceAll(' ','[ \\u00a0]')}))`,'i')).map((x,i) => i % 2 ? `<span class="tk-at1">${esc(x)}</span>` : esc(x)).join('');
  }
  const dokoP = t => t.dataset.k === 'home' ? BZ.ate() : tokoro(t.dataset.k.split('/')[0]);
  let en = 0;
  const tojiru = () => { for (const e of all('.tk-yobu')) e.remove(); };
  /* カーソルの前の「@」から後ろを、探す言葉にする。 */
  function kotoba(t) {
    const m = /[@＠]([^\s@＠]{0,20})$/.exec(t.value.slice(0,t.selectionStart));
    return m && {w:m[1].toLowerCase(),i:t.selectionStart - m[0].length};
  }
  function miru(t) {
    const p = dokoP(t), ka = t.closest('.bz-ka');
    if (!p || !isH(p)) return;
    if (t.dataset.k !== 'home') BZ.shitaKae(ka,p,t.dataset.k.split('/')[1] || '',t.value);
    const k = kotoba(t), l = !k ? [] : [...menB(p).filter(b => b.na.toLowerCase().includes(k.w)),...(ZENIN.includes(k.w) && p.men.length > 1 ? [null] : [])];
    tojiru();
    if (!l.length) return;
    en = Math.min(en,l.length - 1);
    const e = document.createElement('div');
    e.className = 'tk-yobu';
    e.setAttribute('role','listbox');
    e.setAttribute('aria-label','呼ぶ bot');
    e.innerHTML = l.map((b,i) => `<button type="button" role="option" aria-selected="${i === en}" data-a="yobuE" data-v="${esc(b ? b.na : ZENIN)}">${b ? kao(b,26) : BZ.kaoP({...p,kao:''},26)}<b>${esc(b ? b.na : ZENIN)}</b><small>${esc(b ? b.yaku : '同時に答える')}</small></button>`).join('');
    e.addEventListener('mousedown',x => x.preventDefault());  // 押しても、書く欄から離れない
    ka.append(e);
    BZ.undoBasho();
  }
  function erabu(ka,na) {
    const t = q('.bz-rb',ka), k = kotoba(t);
    if (!k) return tojiru();
    const ato = t.value.slice(t.selectionStart), w = t.value.slice(0,k.i) + '@' + na + ' ';
    t.value = w + ato.replace(/^ /,'');
    t.setSelectionRange(w.length,w.length);
    kaita(t);
  }
  function kaita(t) {
    en = 0;
    t.focus({preventScroll:true});
    BZ.keep(t.dataset.k,t.value);
    tojiru();
    miru(t);
  }
  /* 「@」のボタン。いまの所に @ を入れて、候補を出す。 */
  function yobi(ka) {
    const t = q('.bz-rb',ka), i = t.selectionStart, mae = t.value.slice(0,i);
    if (kotoba(t)) { t.focus({preventScroll:true}); return miru(t); }
    const w = mae + (mae && !/\s$/.test(mae) ? ' ' : '') + '@';
    t.value = w + t.value.slice(i);
    t.focus({preventScroll:true});
    t.setSelectionRange(w.length,w.length);
    kaita(t);
  }
  function key(e) {
    const l = all('.tk-yobu button');
    if (!l.length || !e.target.matches('.bz-rb')) return false;
    if (e.key === 'Escape') tojiru();
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { en = (en + (e.key === 'ArrowDown' ? 1 : l.length - 1)) % l.length; l.forEach((x,i) => x.setAttribute('aria-selected',i === en)); l[en].scrollIntoView({block:'nearest'}); }
    else if (e.key === 'Enter' && !e.ctrlKey && !e.metaKey || e.key === 'Tab') erabu(e.target.closest('.bz-ka'),l[en].dataset.v);
    else return false;
    e.preventDefault();
    return true;
  }
  Object.assign(BZ,{yobareta,kotaeruW,yobiH,yobuMiru:t => { en = 0; miru(t); },yobuTojiru:tojiru,yobuErabu:erabu,yobi,yobuKey:key});
})();
