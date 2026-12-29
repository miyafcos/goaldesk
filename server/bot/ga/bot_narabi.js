/* ホームの一覧と、行ごとの操作。固定・通知は従来どおり全端末共通。
   非表示・折り畳みは端末ごとに覚え、仕事・宛先・回答待ち・検索からは外さない。 */
;(() => {
  const {S,esc,route,tokoroL,bots,heyaL,isH,fu,shirase,jobs,ms,now,keika,hiW,jikan} = BZ;
  const key = 'bz:narabi:1';
  const yomu = () => {
    try {
      const o = JSON.parse(localStorage.getItem(key) || '{}');
      return {hide:new Set(o.hide),fold:new Set(o.fold || ['hidden'])};
    } catch { return {hide:new Set(),fold:new Set(['hidden'])}; }
  };
  let pref = yomu();
  function nokosu() {
    try { localStorage.setItem(key,JSON.stringify({hide:[...pref.hide],fold:[...pref.fold]})); }
    catch { BZ.fail('この端末に並びを保存できません。開いている間だけ変更します。'); }
  }
  addEventListener('storage',e => { if (e.key === key) { pref = yomu(); BZ.paint(); } });
  const hidden = p => pref.hide.has(p.id);
  const ugoku = p => !isH(p) && BZ.ugoki(p) || (S.data.kai || []).find(u => u.h === p.id && u.k !== 'yaru');
  const unread = p => !fu(p).mute && BZ.midokuL(p).length;
  const filters = [
    ['all','すべて',() => true],['machi','確認待ち',BZ.machi],['new','未読',unread],
    ['active','稼働中',ugoku],['auto','自動の仕事',p => jobs(p).some(BZ.auto)]
  ];
  function current() {
    const r = route();
    return (r.a === 'list' && filters.find(x => x[0] === r.b)) || filters[0];
  }
  const svg = d => `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
  const icons = {
    more:svg('<g fill="currentColor" stroke="none"><circle cx="5" cy="12" r="1.9"/><circle cx="12" cy="12" r="1.9"/><circle cx="19" cy="12" r="1.9"/></g>'),
    filter:svg('<path d="M3 6h18M6.5 12h11M10 18h4"/>'),
    new:svg('<path d="M12 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7M9 15l1-4L19 2l3 3-9 9-4 1z"/>'),
    time:svg('<circle cx="12" cy="12" r="9.3"/><path d="M12 6.5V12h-4"/>'),
    pin:svg('<path d="M6 3h12l-3 4v5l4 3v1H5v-1l4-3V7L6 3zM12 16v6"/>'),
    hide:svg('<path d="M3 3l18 18M9 5.6a10 10 0 0 1 3-.4c5 0 8.5 4 10 6.8a15 15 0 0 1-3 4M6 7a16 16 0 0 0-4 5c1.5 2.8 5 6.8 10 6.8a11 11 0 0 0 4-.7"/><path d="M9.7 9.7a3.25 3.25 0 0 0 4.6 4.6"/>'),
    show:svg('<path d="M2 12c4.7-9 15.3-9 20 0-4.7 9-15.3 9-20 0Z"/><circle cx="12" cy="12" r="3.1"/>'),
    setting:svg('<path d="M4 6h5m4 0h7M4 12h10m4 0h2M4 18h2m4 0h10"/><circle cx="11" cy="6" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>')
  };
  const layoutKey = 'bz:layout:1';
  const layoutChoices = [
    ['a','一覧重視','要約を 1 行に'],
    ['b','本文重視','返事を 2 行まで'],
    ['c','大きな文字','名前と返事を大きく']
  ];
  const accepts = k => layoutChoices.some(([id]) => k === id);
  const root = document.documentElement;
  function applyLayout(k,save=false) {
    root.dataset.gdLayout = accepts(k) ? k : 'b';
    if (save) try { localStorage.setItem(layoutKey,root.dataset.gdLayout); }
    catch { BZ.fail('この端末に表示を保存できません。開いている間だけ変更します。'); }
    const button = document.querySelector('[data-a=nrLayout]');
    if (button) button.title = button.ariaLabel = layoutLabel();
  }
  const layoutLabel = () => '一覧と会話の表示（'+layoutChoices.find(x=>x[0]===root.dataset.gdLayout)[1]+'）';
  let initial = root.dataset.gdLayout;
  if (!accepts(initial)) try { initial = localStorage.getItem(layoutKey); } catch {}
  applyLayout(initial);
  addEventListener('storage',e=>{ if (e.key===layoutKey) applyLayout(e.newValue); });
  const layoutButton = () => `<button type="button" class="nr-layout" data-a="nrLayout" aria-haspopup="dialog" aria-label="${layoutLabel()}" title="${layoutLabel()}">${svg('<path d="M4 4h5M6.5 4v16M4 20h5M12 5h8M12 12h8M12 19h8"/>')}<span>表示</span></button>`;
  const filterButton = () => {
    const [k,w] = current();
    const name = '一覧を絞り込む（'+w+'）';
    return tokoroL().length ? `<button type="button" class="nr-filter${k === 'all' ? '' : ' on'}" data-a="nrFilter" aria-haspopup="dialog" aria-label="${name}" title="${name}">${icons.filter}</button>` : '';
  };
  const filterInfo = () => current()[0] === 'all' ? '' : `<a class="nr-now" href="#bot" aria-label="絞り込みを解除">${current()[1]} ${IC.x}</a>`;
  const count = n => `<em class="bz-kz1" aria-label="知らせ ${n} 件">${n}</em>`;
  const date = t => t ? `<time>${hiW(t) === '今日' ? jikan(t) : hiW(t)}</time>` : '';
  const more = p => `<button type="button" class="nr-more" data-a="nrMore" data-p="${p.id}" aria-label="${esc(p.na)} の操作" aria-haspopup="dialog" title="操作">${icons.more}</button>`;
  /* 返事の長い本文ではなく、一覧用の要約を優先する。最新の返事と未決の仕事は別の記録。 */
  const error = x => !x.jibun && BZ.jou(x) === 'ng' ? `<span class="bz-ow bz-o-ng">${IC.chuui}${BZ.henji(x) ? '回答できず' : '実行失敗'}</span>` : '';
  function preview(p,x,u,mark) {
    if (u) return mark + `<span class="bz-ugo">${esc(u.w || '考えている')}</span>`;
    const group = isH(p), member = group ? `<span class="nr-size">${p.men.length} 体</span>` : '';
    if (!x) return member + esc(group ? p.men.map(i => BZ.dareka(i).na).join('・') : p.yaku);
    const name = x.jibun ? '自分　' : group && x.b ? BZ.dareka(x.b).na+'　' : '';
    const k = !x.jibun && BZ.jou(x);
    const state = k === 'ng' ? error(x) :
      BZ.kikuka(x) ? '<span class="nr-wait">確認待ち</span>' : k === 'tome' ? '<span class="nr-wait">停止</span>' : '';
    return member + state + esc(name + BZ.hira(x));
  }
  function gyou(p) {
    const u = ugoku(p), n = shirase(p), f = fu(p);
    const mute = f.mute ? `<i class="tk-mu" role="img" aria-label="通知を止めている">${BZ.bellX}</i>` : '';
    const x = (p.log || []).findLast(y => !('kiri' in y) && (y.jibun || y.owari && y.b !== ''));
    const ai = u && (isH(p) || u.b ? u.b && BZ.dareka(u.b).ai : BZ.ugoAi(p));
    const mark = ai ? BZ.roko(ai,'li'+p.id,16) : '';
    const title = esc(p.na), link = `href="#bot/${p.id}"${route().a === p.id ? ' aria-current="true"' : ''}`;
    const badge = n ? count(n) : '', face = BZ.kaoP(p,IP ? 40 : 26);
    const time = u ? (u.t0 ? keika(ms(u.t0) || now()) : '') : date(x?.t);
    const right = hidden(p) ? `<button type="button" class="nr-show" data-a="nrShow" data-p="${p.id}" aria-label="${title} を一覧に戻す">戻す</button>` : p.archive ? '' : more(p);
    const main = IP ? `<a class="bz-lb${n ? ' on' : ''}" ${link}>${face}${badge}<span class="bz-l1"><b>${title}</b>${mute}${time}</span><small class="bz-l2">${preview(p,x,u,mark)}</small></a>` :
      `<a class="tk-lb${n ? ' on' : ''}" ${link} title="${title}">${face}<b>${title}</b>${u ? `<span class="tk-ro" role="img" aria-label="動いている">${mark || '<i></i>'}</span>` : ''}${mute}${badge}</a>`;
    const label = hidden(p) || p.archive ? '' : isH(p) ? (p.log?.length ? '話の一覧' : '') : BZ.rirekiLabel(p);
    const number = label.match(/(\d+)件/);
    const short = `<span class="nr-smallhist" aria-hidden="true">${isH(p)?IC.talk:icons.time}${number ? '<span>'+number[1]+'</span>' : ''}</span>`;
    const branch = label ? `<button type="button" class="nr-branch" title="${esc(label)}" data-a="nrHistory" data-p="${p.id}" aria-label="${title} の${esc(label)}"${isH(p) ? '' : ' aria-haspopup="dialog"'}><span class="nr-longhist">${esc(label)}${IC.next}</span>${short}</button>` : '';
    return `<li class="nr-row" data-nr="${p.id}" data-r="nr${p.id}">${main}${IP ? branch+right : right+branch}</li>`;
  }
  function section(k,name,l,add = '') {
    if (!l.length) {
      if (!add) return '';
      return `<section class="tk-ks nr-section nr-empty"><h2>${add}</h2></section>`;
    }
    const folded = pref.fold.has(k), n = folded && l.reduce((s,p) => s + (p.storage ? 0 : shirase(p)),0);
    const button = `<button type="button" class="nr-fold" data-a="nrFold" data-k="${k}" aria-expanded="${!folded}" aria-controls="nr-${k}">${name}<span>${l.length}</span><i></i>${n ? count(n) : ''}${IC.next}</button>`;
    const draw = p => p.storage ? BZ.storageRow() : gyou(p);
    const limit = S.nrLong?.has(k) ? l.length : 20;
    const rest = l.length > limit ? `<li><button type="button" class="nr-rest" data-a="nrRest" data-k="${k}">残り ${l.length-limit} 件を表示</button></li>` : '';
    return `<section class="tk-ks nr-section"><h2>${button}${add}</h2><ul class="bz-li" id="nr-${k}"${folded ? ' hidden' : ''}>${folded ? '' : l.slice(0,limit).map(draw).join('')+rest}</ul></section>`;
  }
  function narabi(tasu,shimauH) {
    const [k,,keep] = current(), all = k === 'all', rows = tokoroL().filter(keep);
    const regular = p => !hidden(p) && !fu(p).tome;
    const pinned = rows.filter(p => !hidden(p) && fu(p).tome);
    const groups = rows.filter(p => isH(p) && regular(p)), list = rows.filter(p => !isH(p) && regular(p));
    const pc = all && S.data.storage && BZ.storageRow;
    const addG = all && tokoroL().length && (!heyaL().length || groups.length) ? tasu('heya',!groups.length) : '';
    const addB = all && (list.length || !bots().length && (!IP || pc)) ? tasu('bot',!list.length) : '';
    const create = all && ((!groups.length && heyaL().length) || (!list.length && bots().length)) ?
      `<div class="nr-add">${!groups.length && heyaL().length ? tasu('heya',true) : ''}${!list.length && bots().length ? tasu('bot',true) : ''}</div>` : '';
    return filterInfo() + section('pin','固定',pinned) + section('group','グループ',groups,addG) +
      section('bot','bot',list,addB) + create + (pc ? section('pc','PC の自動処理',[{storage:true}]) : '') +
      section('hidden','非表示',rows.filter(hidden)) + (all ? shimauH() : rows.length ? '' :
        '<p class="bz-cc">該当する会話はありません</p><a class="nr-reset" href="#bot">すべて表示</a>');
  }
  Object.assign(BZ,{layoutButton,layoutChoices,applyLayout,nrFilter:filterButton,nrList:narabi,nrRow:gyou,nrIcons:icons,
    nrCurrent:current,nrFilters:filters,nrError:error,nrPrefs:() => pref,nrSave:nokosu});
})();
