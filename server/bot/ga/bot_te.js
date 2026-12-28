/* する事は記録に付いた番号だけを送る。会話から離れても、外した相手を選び直さない。 */
;(() => {
  const {esc, bun, bt, id:ban, time} = BZ;
  const eranda = () => BZ.S.eranda, hiraita = new Set(), OOI = 8, HAJIME = 5;
  const okuru = 'session_okuru', hajimeru = 'session_hajimeru', tojiru = 'session_tojiru';
  const hitotsu = (l, id) => l.every(x => x.id === id);
  const teL = log => Array.isArray(log?.te) ? log.te : [];
  /* 閉じた相手には「聞かずにする」でも確認が要る。判断は今回の記録の kiku に従う。 */
  const mada = x => x.st === 'mada' && kikuM(x);
  const teMachi = log => teL(log).some(x => x.st === 'mada' || x.st === 'chuu');
  const kikuM = x => (x.kiku ?? (x.v === 'kiku')) === true;
  const OWATTA = ['sumi', 'dame', 'wakaranai', 'furui'];

  function daimei(l) {
    if (hitotsu(l, okuru)) return `${l.length} 本のセッションに続きを頼む`;
    if (hitotsu(l, tojiru)) return `${l.length} 本のセッションを閉じる`;
    if (hitotsu(l, hajimeru)) return '新しいセッションを始める';
    return `する事 ${l.length} 件`;
  }
  function moji(l, all) {
    if (!l.length) return hitotsu(all, okuru) ? '0 本に頼む' : hitotsu(all, tojiru) ? '0 本を閉じる' : '選んだ 0 件を進める';
    if (hitotsu(l, okuru)) return `${l.length} 本に頼む`;
    if (hitotsu(l, tojiru)) return `${l.length} 本を閉じる`;
    if (hitotsu(l, hajimeru)) return '新しく始める';
    return `選んだ ${l.length} 件を進める`;
  }

  /* 送る前だと、ボタンのそばにも書く。 */
  const mae = l => hitotsu(l, okuru) ? 'まだ送っていない' : hitotsu(l, tojiru) ? 'まだ閉じていない' : hitotsu(l, hajimeru) ? 'まだ始めていない' : 'まだ何もしていない';
  const ima = l => hitotsu(l, tojiru) ? '閉じている' : hitotsu(l, hajimeru) ? '始めている' : hitotsu(l, okuru) ? '送っている' : '進めている';

  function dame(b, x) {
    if (!mada(x)) return '';
    const hani = b?.hani?.find(h => h.id === x.id)?.v;
    // 閉じた相手への自動の頼みも、この回だけは確認が必要になる。
    const closed = x.id === okuru && x.tojita && x.kiku && x.v === 'kiku' && hani === 'jibun';
    if (![okuru, tojiru, hajimeru].includes(x.id) || !['kiku','jibun'].includes(hani) || (x.v && hani !== x.v && !closed)) return '任せていないので、していない';
    if (x.id !== hajimeru && !ban(x.s)) return 'セッションが見つからない';
    if (x.dame) return x.dame;
    return '';
  }
  function gyou(b, log) {
    return teL(log).map((item, i) => {
      const x = {...item.aite, ...item};
      const n = x.n ?? i, key = `${b?.id}/${log.id}/${n}/${x.id}/${x.s || ''}`;
      const riyu = dame(b, x), eraberu = mada(x) && !riyu;
      const on = eraberu && (eranda().get(key) ?? (!x.tojita && x.erabu !== false));
      if (!mada(x)) eranda().delete(key);
      return {x, n, key, riyu, eraberu, on};
    });
  }
  function kekka(x, riyu) {
    const toji = x.id === tojiru, haji = x.id === hajimeru;
    const w = {
      chuu:toji ? '閉じている' : haji ? '始めている' : '送っている',
      sumi:toji ? '閉じた' : haji ? '始めた' : '届いた',
      dame:toji ? '閉じられなかった' : haji ? '始められなかった' : '届かなかった',
      wakaranai:toji ? '閉じたか分からない' : haji ? '始めたか分からない' : '届いたか分からない',
      shinai:'しない', furui:'状況が変わった'
    };
    const kotae = riyu || w[x.st] || (x.st === 'mada' && x.v === 'jibun' ? 'これから送る' : '');
    if (!kotae) return '';
    const why = !riyu && ['dame','furui','shinai'].includes(x.st) ? x.kekka || x.dame : '';
    return `<small class="bz-te-kekka${x.st === 'dame' || x.st === 'wakaranai' ? ' bz-te-ng' : ''}">${esc(kotae)}${why ? `（${esc(why)}）` : ''}</small>`;
  }

  function teH(b, log, tameshi = false, yomu = false) {
    const l = teL(log);
    if (!l.length) return '';
    const list = gyou(b, log), n = esc(log.id);
    const fukusuu = list.some(({x}) => x.id !== l[0].id);
    // 最後の 1 件を送っている間も「頼む」の見出しとボタンを残し、全部済んでから「結果」にする。
    const nokoru = l.some(x => mada(x) || x.st === 'chuu' && kikuM(x));
    const kakunin = !tameshi && !yomu && nokoru, korekara = tameshi || nokoru;
    // 同じ文を何本にも送るときは、文を上に 1 回だけ出す。
    const onaji = l.length > 1 && l[0].w && l.every(x => x.w === l[0].w && x.id === l[0].id) ? l[0].w : '';
    const ugoki = kakunin && (tomaru(b, log) || l.some(x => x.st === 'chuu'));
    const selected = list.filter(row => row.on).map(row => row.x);
    // 押してから受け付けの返事が来るまでと、1 件送り終えて次に移る間も含む。確認が 2 つ残っている時と、聞かずに送る分を送っている間は、押していないボタンに出さない。
    const kl = l.filter(kikuM);
    const okutteiru = kakunin && (kl.some(x => x.st === 'chuu') || BZ.S.post?.k === 'yaru' && BZ.S.post.n === log.id ||
      BZ.S.data?.ugo?.[b?.id]?.w === '送っている' && (BZ.S.okutte === log.id || kl.some(x => OWATTA.includes(x.st))));
    // 送り終わった行も、選ぶ欄の列を残す。1 件済むたびに名前が横へ動かない。
    const retsu = kakunin || !tameshi && !yomu && kl.some(x => OWATTA.includes(x.st));
    const gyouH = list.map(({x, on, eraberu, riyu}, i) => {
      const shurui = BZ.S.data?.te?.find(t => t.id === x.id)?.na;
      const name = x.s ? x.na || 'セッション' : x.id === hajimeru ? '新しいセッション' : shurui || x.na;
      const logoId = `bzt${tameshi ? 't' : 'r'}-${ban(b?.id)}-${ban(log.id)}-${ban(x.n)}-${i}`;
      const logo = AIJUN.includes(x.ai) ? `<span role="img" aria-label="${esc(x.ai)}">${aiK(x.ai, logoId)}</span>` : '';
      const title = `${logo}<b>${esc(name)}</b>`;
      const link = ban(x.s) ? `<a class="bz-te-na" href="#seki/${esc(x.s)}">${title}</a>` : `<span class="bz-te-na">${title}</span>`;
      const check = !retsu ? '' : kakunin && eraberu ? `<input class="bz-te-erabu" type="checkbox" data-c="te" data-n="${n}" data-k="${i}" aria-label="${esc(name)}を選ぶ"${on ? ' checked' : ''}${ugoki ? ' disabled' : ''}>` :
        `<i class="bz-te-zumi${x.st === 'sumi' ? '' : ' bz-te-ng'}">${x.st === 'sumi' ? IC.ok : ['dame','wakaranai'].includes(x.st) ? IC.chuui : ''}</i>`;
      const kore = korekara && (tameshi || x.st === 'mada');  // 送り終わった行には「これから」と付けない
      const hosoku = [x.tojita ? (x.id === okuru && korekara ? '閉じてある。頼むと開き直す' : '閉じてある') : '', x.t ? `${time(x.t)} に停止` : '',
        x.shiji ? `最後の指示「${bun(x.shiji)}」` : '',
        x.atarashii?.length ? `同じゴールで「${esc([].concat(x.atarashii).join('」「'))}」が動いている` : ''].filter(Boolean).join('　');
      const action = fukusuu && shurui !== name ? shurui : '';
      return `<div class="bz-te-gy${retsu ? ' retsu' : ''}" role="listitem">${check}<div class="bz-te-aite">${link}${hosoku ? `<small>${hosoku}</small>` : ''}</div>
        <div class="bz-te-bun">${action ? `<b>${esc(action)}</b>` : ''}${x.w && !onaji ? `${kore && [okuru, hajimeru].includes(x.id) ? '<small>これから送る文</small>' : ''}<span>${bun(x.w)}</span>` : ''}
        ${x.naze ? `<small>${bun(x.naze)}</small>` : ''}${tameshi && x.st !== 'shinai' ? '' : kekka(x, riyu)}</div></div>`;
    });
    // 多いときは初めの 5 件だけ出し、見出しとボタンが 1 画面に入るようにする。
    const tatamu = l.length > OOI && !hiraita.has(log.id), nokori = tatamu ? l.slice(HAJIME) : [];
    const ng = nokori.filter(x => ['dame','wakaranai'].includes(x.st)).length;
    const rows = gyouH.slice(0, tatamu ? HAJIME : undefined).join('');
    const ake = l.length > OOI ? bt('teake', tatamu ? `残り ${nokori.length} 件を見る${ng ? `（うち ${ng} 件は、できたか確かめる）` : ''}` : '初めの 5 件だけにする', 'bz-shizu', `data-n="${n}"`) : '';
    const buttons = kakunin ? `<div class="bz-bts">${bt('yaru', okutteiru ? ima(l) : moji(selected, l), 'teib', `data-n="${n}"${!selected.length || ugoki ? ' disabled' : ''}`)}${bt('yaranai', 'しない', '', `data-n="${n}"${ugoki ? ' disabled' : ''}`)}${ugoki ? '' : `<small>${mae(l)}</small>`}</div>` : '';
    return `<section class="bz-te"><h3>${korekara ? bun(daimei(l)) : '結果'}</h3>${onaji ? `<p class="bz-te-w"><small>${korekara ? 'これから送る文' : '送った文'}</small>${bun(onaji)}</p>` : ''}<div role="list">${rows}</div>${ake}${buttons}</section>`;
  }

  /* 記録のある所と、その bot の任せる範囲。グループでは、答えた bot の設定で決まる。 */
  const dareno = (p, x) => p && x && BZ.isH(p) ? {...BZ.dareka(x.b), id:p.id, h:1} : p;
  const tomaru = (b, x) => b.h ? BZ.S.post?.b === b.id && BZ.S.post.n === x.id : BZ.busy(b);
  const koko = e => { const p = BZ.tokoro(e.closest('[data-p]')?.dataset.p), x = p && BZ.sagasuG(p, e.dataset.n); return [dareno(p, x), x]; };
  function teKae(e) {
    if (e.dataset.c !== 'te') return false;
    const [b, log] = koko(e);
    const list = gyou(b, log), row = list[+e.dataset.k];
    if (row?.eraberu) {
      row.on = e.checked;
      eranda().set(row.key, row.on);
      const selected = list.filter(y => y.on).map(y => y.x);
      const btn = e.closest('.bz-te').querySelector('[data-a=yaru]');
      btn.textContent = moji(selected, teL(log));
      btn.disabled = !selected.length || tomaru(b, log);
    }
    return true;
  }
  function teOsu(e) {
    const {a:k, n} = e.dataset;
    if (k === 'teake') {
      // 開くときは、ボタンのあった所から続きを出す。たたむときは、ボタンを押した所に残す。
      const lo = e.closest('[data-sc]'), ue = lo?.scrollTop, y = e.getBoundingClientRect().top, tatamu = hiraita.delete(n);
      if (!tatamu) hiraita.add(n);
      BZ.paint();
      const waku = lo && BZ.q(`[data-sc="${lo.dataset.sc}"]`);
      if (waku) {
        waku.scrollTop = ue;
        const btn = tatamu && BZ.all('[data-a=teake]', waku).find(x => x.dataset.n === n);
        if (btn) waku.scrollTop += btn.getBoundingClientRect().top - y;
      }
      return true;
    }
    if (k !== 'yaru' && k !== 'yaranai') return false;
    const [b, log] = koko(e);
    if (e.disabled || !log || !teL(log).some(mada) || teL(log).some(x => x.st === 'chuu') || tomaru(b, log)) return true;
    const list = gyou(b, log), l = list.filter(row => row.on).map(row => row.n);
    if (k === 'yaru' && !l.length) return true;
    BZ.post({k, b:b.id, n, ...(k === 'yaru' ? {l} : {})}, () => { if (k === 'yaru') BZ.S.okutte = n; });
    return true;
  }
  Object.assign(BZ, {teH:(p, x, ...o) => teH(dareno(p, x), x, ...o), teMachi, teOsu, teKae});
})();
