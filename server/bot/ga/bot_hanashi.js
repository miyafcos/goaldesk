/* 会話の 1 件ずつ。bot とのトーク・グループ・スレッドを、同じ部品で出す。
   トークは上部に相手を一度だけ示す。グループとスレッドは発言ごとに誰の文かを示す。 */
;(() => {
  const {S,esc,tsunagi,ne,bun,id,kao,jobs,job,tokoro,isH,dareka,kariL,wanaka,kikuka,busy,ms,jikan,hiW,owa,jou,bt,roko,keika,now} = BZ;
  const HITO = '<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><circle cx="8" cy="5.6" r="2.9"/><path d="M2.6 14.2a5.4 5.4 0 0 1 10.8 0z"/></svg>';
  const jibunK = s => `<span class="bz-kao tk-hito" style="--s:${s}px">${HITO}</span>`;
  /* グループのアイコン。決めていなければ、初めの 2 体を重ねて出す。 */
  const kaoP = (p,s) => !isH(p) || p.kao ? kao(p,s) : p.men.length === 1 ? kao(dareka(p.men[0]),s) :
    `<span class="tk-mk" aria-hidden="true" style="--s:${s}px">${p.men.slice(0,2).map(i => kao(dareka(i),Math.round(s*.66))).join('')}</span>`;
  const list = li => li?.length ? `<ul>${li.map(w => `<li>${bun(w)}</li>`).join('')}</ul>` : '';
  /* AI の文は、GoalDesk の報告と同じ部品で組む。表・箇条書き・リンクが、記号のまま出ない。 */
  // グループ内の呼びかけ。本文の文字だけを装飾し、URL・コード・引用中のタグには触れない。
  function mentions(p,markup) {
    if (!p || !Array.isArray(p.men) || !/[@＠]/.test(markup)) return markup;
    const members = p.men.map(dareka).filter(b => b?.na && !b.archive);
    const people = members.filter(b => members.filter(x => x.na === b.na).length === 1)
      .sort((a,b) => b.na.length - a.na.length);
    if (!people.length) return markup;
    const template = document.createElement('template');
    template.innerHTML = markup;
    const walker = document.createTreeWalker(template.content,NodeFilter.SHOW_TEXT);
    const nodes = [];
    for (let t; (t=walker.nextNode());) {
      if (/[@＠]/.test(t.data) && !t.parentElement?.closest('a,pre,code,button,textarea,svg,style,script')) nodes.push(t);
    }
    for (const t of nodes) {
      const w = t.data, parts = document.createDocumentFragment();
      let start = 0;
      for (let i = 0; i < w.length; i++) {
        if ((w[i] !== '@' && w[i] !== '＠') || i && /[\w.+-]/.test(w[i-1])) continue;
        const b = people.find(x => w.startsWith(x.na,i+1));
        if (!b) continue;
        parts.append(w.slice(start,i));
        const badge = document.createElement('span');
        badge.className = 'tk-call';
        badge.innerHTML = kao(b,16) + '<span class="tk-address">'+w[i]+'</span><span class="tk-called">'+esc(b.na)+'</span>';
        parts.append(badge);
        i += b.na.length;
        start = i+1;
      }
      if (start) {
        parts.append(w.slice(start));
        t.replaceWith(parts);
      }
    }
    return template.innerHTML;
  }
  // 長い項目は先頭の記号と本文を分け、折り返しを文頭にそろえる。コピーには元の文を使う。
  function ownText(p,w) {
    const entry = /^((?:\d{1,3}[.．、)]|[•*-])[ \u3000]+|・)(.+)$/u;
    if (!w.includes('\n') || !w.split('\n').some(s => entry.test(s))) return BZ.yobiH(p,w);
    return w.split('\n').map(line => {
      const m = entry.exec(line);
      return m ? `<span class="tk-number"><span>${esc(m[1])}</span><span>${BZ.yobiH(p,m[2])}</span></span>` :
        `<span class="tk-line">${BZ.yobiH(p,line)}</span>`;
    }).join('\n');
  }
  const bodyH = (x,p) => x.body ? `<div class="bz-body an">${mentions(p,BZ.neB(kumu(tsunagi(x.body),1)))}</div>` : '';
  /* 終わり方の名前と同じ文は、2 回並べない。 */
  const wH = x => x.w === BZ.owari[jou(x)] ? '' : bun(x.w);
  /* 会話で頼んだ事の返事か。仕事を動かした回だけ、仕事の名前と終わり方を上に出す。 */
  const henji = x => x.k ? x.k !== 'ugokasu' : !x.shigoto;
  const nakami = x => x.body || x.te?.length || x.toi || x.li?.length || x.mono?.length || x.oboe?.length;

  function toi(p,x) {
    if (!x.toi?.w || BZ.teMachi(x)) return '';
    const ima = [...S.kari.values()].find(y => y.k === 'kotae' && y.n === x.id)?.v, v = ima || x.kotae, off = x.shigoto && !isH(p) && busy(p);
    const buttons = x.sumi || ima ? (v ? `<p class="bz-kota">${IC.ok}${esc(v)}</p>` : '') : x.toi.kotae.map((w,i) =>
      `<button type="button" data-a="kotae" data-n="${id(x.id)}" data-v="${esc(w)}"${off ? ' disabled' : ''}><span>${esc(w)}</span>${i ? '' : '<em>おすすめ</em>'}</button>`).join('');
    return `<div class="bz-to" data-p="${p.id}"><b>${bun(x.toi.w)}</b>${buttons}</div>`;
  }
  const kotaeru = (p,n,v) => {
    const x = sagasuG(tokoro(p),n);
    if (x) sureE(tokoro(p),x,{k:'kotae',b:p,n,v});
  };
  /* その行への答えを送る。最後の区切りより前の行なら、いまの話に混ざらないように、その行のスレッドで続ける (サーバーと同じ決まり)。 */
  function sureE(p,x,o) {
    const l = zenbu(p), oya = x.oya || (isH(p) || l.findIndex(y => y.id === x.id) < l.findLastIndex(y => y.kiri) ? x.id : '');
    BZ.okuru(o,'',null,oya);
    if (oya && !x.oya && !isH(p) && BZ.route().a === p.id && BZ.route().c !== oya) location.hash = `bot/${p.id}/s/${oya}`;
  }
  function yameruH(b) {
    return jobs(b).filter(s => s.yameru).map(s => `<div class="bz-to"><b>「${esc(s.na)}」は、${s.yame.k === 'jouken' ? `やめる条件「${esc(s.yame.w)}」に当てはまった` : `${s.yame.nichi} 日使っていない`}。続ける？</b>
      <button type="button" data-a="tsuzukeru" data-p="${b.id}" data-n="${s.id}"><span>続ける</span></button>${jobs(b).length > 1 ?
      `<button type="button" data-a="hazusu" data-p="${b.id}" data-n="${s.id}"><span>この仕事を外す</span></button>` : `<button type="button" data-a="shimau" data-p="${b.id}"><span>この bot をアーカイブする</span></button>`}</div>`).join('');
  }
  function monoLink(p,l) {
    return (l || []).map(m => typeof m === 'string' ? p.mono.find(z => z.id === m) : m).filter(Boolean).map(m =>
      `<a class="bz-mf" href="#bot/${p.id}/mono/${id(m.id)}">${IC.ichimai}<span><b>${esc(m.na)}</b><small>${bun(m.sho)}</small></span>${IC.next}</a>`).join('');
  }
  function oboe(p,x) {
    return (x.oboe || []).map(item => {
      const w = item.w ?? item, i = p.oboe.findIndex(o => item.id ? o.id === item.id : o.w === w);
      return i < 0 ? '' : `<div class="bz-memory"><span>覚えた　${esc(w)}</span>${BZ.forget(p.oboe[i])}</div>`;
    }).join('');
  }
  /* ほかの bot に頼んだ事と、仕事の結果の確かめ先。 */
  const yobuH = x => (x.yobu || []).map(y => `<p class="tk-y">${kao(dareka(y.b),18)}<span><b>${esc(dareka(y.b).na)}</b> に頼んだ　${bun(y.w)}</span></p>`).join('');
  function kakunin(x) {
    if (!x.kakunin) return '';
    const b = tokoro(x.moto[0]), y = b && BZ.machiL(b).find(z => z.id === x.moto[1]);
    return y ? `<a class="bt" data-a="mitsuke" data-p="${b.id}" data-n="${y.id}" data-o="${y.oya || ''}" href="#bot/${b.id}">確かめて決める</a>` : '';
  }
  /* グループの長い返事は、初めだけを出す。1 つの返事で、ほかの話が見えなくならないように。 */
  const NAGAI = 480, GYOU = 12;
  function honbun(p,x,zen) {
    if (x.jibun) return `<p class="tk-b">${mentions(p,ownText(p,x.w))}</p>`;
    const w = x.hon && x.body ? '' : wH(x), nagai = !zen && ((x.body || '').length > NAGAI || (x.body || '').split('\n').length > GYOU), tatamu = nagai && !S.hiraku.has(x.id), body = bodyH(x,p);
    return `${w ? `<p class="bz-hh${nakami(x) || !henji(x) ? ' on' : ''}">${mentions(p,w)}</p>` : ''}${tatamu ? `<div class="tk-ch">${body}</div>` : body}
      ${nagai ? `<button type="button" class="lk tk-zen" data-a="hiraku" data-n="${id(x.id)}">${tatamu ? '全部見る' : '初めだけにする'}</button>` : ''}
      ${list(x.li)}${monoLink(p,x.mono)}${BZ.teH(p,x)}${toi(p,x)}${kakunin(x)}${oboe(p,x)}${yobuH(x)}`;
  }
  const toki = (x,hi) => `<time>${hi && hiW(x.t) !== hi ? hiW(x.t)+' ' : ''}${jikan(x.t)}</time>`;
  const JIBUN = {na:'自分'};
  const dare = (p,x) => x.jibun ? JIBUN : isH(p) ? (x.b ? dareka(x.b) : null) : p;
  // トークでは発言の下、スレッドでは本文の横に置く。保存前の仮の行は開かない。
  const fork = '<svg class="ic" viewBox="0 0 22 22" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path stroke-width="2.5" d="M11 19.5V15c0-3.5-1.4-5.5-7.8-11.5M11 15c0-3.5 1.4-5.5 7.8-11.5"/><path fill="currentColor" stroke-width=".9" d="M1.3 2h7L2.5 8.4zM20.7 2h-7l5.8 6.4z"/></svg>';
  const copyB = x => x.kari ? '' : `<button type="button" data-a="kopi" data-n="${id(x.id)}" aria-label="この${x.jibun ? '文' : '返事'}をコピー" title="コピー">${IC.copy}</button>`;
  // トークとグループは日付も発言の下に置き、日付だけの行を最初に設けない。
  function sentAt(x) {
    const d = new Date(ms(x.t));
    if (!Number.isFinite(+d) || !x.t) return '';
    const day = (d.getFullYear() === new Date(now()).getFullYear() ? '' : d.getFullYear()+'年') + (d.getMonth()+1)+'月'+d.getDate()+'日';
    return `<time datetime="${d.toISOString()}">${day} ${jikan(x.t)}</time>`;
  }
  function footer(p,x,o) {
    const main = o.toku && !x.kari && !x.oya, time = sentAt(x);
    if (!main) return `<div class="tk-ax">${time}${copyB(x)}</div>`;
    const n = x.hen || 0, rows = n ? zenbu(p).filter(r => r.oya === x.id) : [];
    const unread = n && BZ.midokuL(p).filter(r => r.oya === x.id).length;
    const label = n ? `${n}件の返信` : p.archive ? '' : 'スレッド';
    const stamp = n && rows.length ? `<small>${BZ.time(rows.at(-1).t)}</small>` : '';
    const title = n || p.archive ? 'スレッドを開く' : 'スレッドで返信する';
    const link = label ? `<a class="tk-fork${n ? ' tk-hen' : ''}" data-a="henshin" href="#bot/${p.id}/s/${id(x.id)}"${BZ.route().b === 's' && BZ.route().c === x.id ? ' aria-current="true"' : ''} aria-label="${title}${n ? '、'+label : ''}" title="${title}">${n ? IC.talk : fork}<b>${label}</b>${stamp}${unread ? `<em class="bz-kz1">${unread}</em>` : ''}</a>` : '';
    return `<div class="tk-ax">${time}${copyB(x)}${link}</div>`;
  }
  /* 1 件。o.tsu は、同じ相手が続けて書いた分。o.zen は、長い返事も全部出す所 (bot とのトークとスレッド)。 */
  function gyou(p,x,o = {}) {
    const h = dare(p,x), s = o.s || 36, k = jou(x), kaiwa = henji(x), r = `data-r="${id(x.id)}"`;
    if (!h) return `<div class="tk-m tk-sys" ${r}><p><span>${bun(x.w)}</span>${toki(x,o.hi)}${x.tomari && !x.sumi ? bt('tsuzuki','続ける','',`data-p="${p.id}" data-n="${id(x.id)}"`) : ''}</p></div>`;
    const na = !x.jibun && !kaiwa ? `<span class="tk-sg">${esc(x.na || job(x.shigoto,p)?.na)}</span>` : '';
    const kakuninMachi = k === 'kiku' && BZ.teMachi(x) && kikuka(x);
    const ow = kakuninMachi ? `<span class="bz-ow bz-o-kiku">${IC.you}確認待ち</span>` :
      !x.jibun && (!kaiwa || ['ng','tome','tobashi'].includes(k)) ? owa(k) : '';
    const mou = x.jibun ? x.yomazu && !p.archive ? `<span>止めたので、答えていない</span>${bt('mou','頼む','',`data-p="${p.id}" data-n="${id(x.id)}"`)}` : '' : o.mou?.has(x.id) ? bt('mou','もう一度頼む','',`data-p="${p.id}" data-n="${id(x.id)}"`) : '';
    const root = !x.kari && (o.group || o.toku && (!p.archive || x.hen)) ? id(x.oya || x.id) : '';
    const open = root ? ` data-thread="${root}"` : '';
    const ax = o.th || o.origin ? `<div class="tk-ax">${copyB(x)}</div>` : footer(p,x,o);
    const yoko = mou && !x.jibun && !nakami(x) && !wH(x);  // 出す文が無い「自分で止めた」は、ボタンと同じ行に置く
    const from = o.th || o.origin;
    const compact = o.tsu && !from;
    const showAuthor = from || o.group && !x.jibun;
    const status = (yoko ? '' : ow) + na;
    const byline = showAuthor ? `<p class="tk-u"><b>${esc(h.na)}</b>${from ? toki(x,o.hi) : ''}${status}</p>` :
      status ? `<p class="tk-state">${status}</p>` : '';
    return `<div class="tk-m${x.jibun ? ' tk-ji' : ''}${compact ? ' tk-tsu' : ''}" ${r}${open} style="--k:${s}px">
      ${showAuthor ? `<div class="tk-k">${x.jibun ? jibunK(s) : kao(h,s)}</div>` : ''}
      <div class="tk-n">${byline}
      ${yoko ? '' : `<div class="bz-ha">${honbun(p,x,o.zen)}</div>`}${mou ? `<p class="tk-mou">${yoko ? ow : ''}${mou}</p>` : ''}</div>${ax}</div>`;
  }
  /* もう一度頼める、失敗か停止の行。そのあとに自分で書いた文があれば、出さない。 */
  const mouL = (p,l) => new Set(p.archive ? [] : l.slice(l.findLastIndex(x => x.jibun && !x.yomazu) + 1).filter(x => !x.jibun && !x.mou && x.tazu?.length && ['ng','tome'].includes(x.owari)).map(x => x.id));
  /* 動いている間。グループでは、答えている bot ごとに 1 行。「止める」は、その話を全部止める。 */
  function ugoH(p,u,oya,o = {}) {
    const b = isH(p) ? u.b && dareka(u.b) : p, s = o.s || 36, m = b && (job(u.s,b) || b).ai;
    const showAuthor = isH(p) || !!oya;
    return `<div class="tk-m tk-ug" role="status" data-r="u${id(u.id) || p.id}" style="--k:${s}px">${showAuthor ? `<div class="tk-k">${b ? kao(b,s) : kaoP(p,s)}</div>` : ''}
      <div class="tk-n">${showAuthor ? `<p class="tk-u"><b>${esc((b || p).na)}</b></p>` : ''}<p class="tk-i">${m ? roko(m,'tk'+(id(u.id) || p.id),18) : ''}<span class="bz-ugo">${esc(u.w || '考えている')}</span>${u.mada ? '' : keika(ms(u.t0) || now())}${u.mada || o.nashi ? '' : bt('tomeru',o.zen ? '全員を止める' : '止める','',`data-kind="b" data-k="${p.id}" data-o="${oya}"`)}</p></div></div>`;
  }
  const kaiL = (p,oya) => (S.data.kai || []).filter(u => u.h === p.id && u.oya === oya && u.k !== 'yaru');
  /* 動いている行。頼んだばかりで返事を待っている間も、同じ場所に同じ高さで出す。 */
  function ugokiH(p,oya,o) {
    const l = kaiL(p,oya);
    if (l.length) return l.map((u,i) => ugoH(p,u,oya,{...o,nashi:i < l.length - 1,zen:l.length > 1})).join('');
    return kariL(p.id,oya).length ? ugoH(p,{w:'送っている',mada:1},oya,o) : '';
  }

  /* 読んである行を、古い方から。続けて読んだ前の会話と、いまの記録をつなぐ。 */
  function zenbu(p) {
    const f = S.furui.get(p.id), log = p.log || [];
    if (!f?.rows.length) return log;
    const m = new Map([...(p.machi || []),...log].map(x => [x.id,x])), l = f.rows.map(x => m.get(x.id) || x), aru = new Set(l.map(x => x.id));
    return [...l,...log.filter(x => !aru.has(x.id))];
  }
  const sagasuG = (p,n) => p && (zenbu(p).find(x => x.id === n) || S.wa.get(p.id+'/'+BZ.route().c)?.rows?.find(x => x.id === n));
  const gyouM = p => new Map([...zenbu(p),...(S.wa.get(p.id+'/'+BZ.route().c)?.rows || [])].map(x => [x.id,x]));
  const sakiN = p => { const f = S.furui.get(p.id); return f ? f.saki : p.saki || ''; };
  /* 頼んだばかりの文は、サーバーの記録に入るまでここで足す。先に記録が届いていれば、2 つ並べない。 */
  const kariR = (p,oya,log) => [...S.kari].filter(([,x]) => x.b === p.id && (x.oya || '') === oya && (x.w || x.v) &&
    !log.some(y => x.n0 ? y.id === x.n0 : y.jibun && y.w === (x.w || x.v) && ms(y.t) > x.t - 10000)).map(([i,x]) => ({id:'kari'+i,jibun:true,w:x.w || x.v,t:x.t,oya,kari:1}));

  const hiH = w => `<p class="bz-hi"><span>${w}</span></p>`, ataraH = '<p class="tk-atara" role="separator"><span>ここから未読</span></p>';
  /* 近い時刻に同じ人が続けて書いた短文は間を詰める。 */
  const tsuzuku = (a,b) => a && !nakami(b) && !b.hen && (!IP || b.jibun) && !a.kiri && !!a.jibun === !!b.jibun && a.b === b.b && b.b !== '' && henji(a) && henji(b) && !['ng','tome','tobashi'].includes(b.owari) && !a.hen && ms(b.t) - ms(a.t) < 3e5;
  function narabe(p,l,o) {
    let hi = '', mae = null, atara = false;
    const mou = mouL(p,l);
    return l.map(x => {
      const h = hiW(x.t), k = !hi || h === hi || o.th || x.kiri ? '' : hiH(h), a = !atara && S.atara.has(x.id) ? ataraH : '';
      if (a) atara = true;
      const g = x.kiri ? `<p class="tk-kiri" data-r="${id(x.id)}" role="separator"><span>ここから新しい話</span>${x === l.at(-1) && !p.archive ? bt('kiri','外す','bz-shizu',`data-n="${id(x.id)}"`) : ''}</p>` :
        gyou(p,x,{...o,mou,tsu:!k && !a && tsuzuku(mae,x),hi:o.th ? '今日' : h});
      if (!x.kiri) hi = h;
      mae = x;
      return k + a + g;
    }).join('');
  }
  const hajimariH = p => sakiN(p) ? '<p class="tk-mada">前の会話を読み込んでいる</p>' : '';

  /* bot とのトーク */
  function toukuH(p) {
    const i = (p.log || []).findIndex(x => x.id === p.saki), z = zenbu(p), nuku = new Set(i > 0 && !S.furui.has(p.id) ? p.log.slice(0,i).map(x => x.id) : []);  // 返信のためだけに届いた、離れた所の行
    const l = z.filter(x => !x.oya && !nuku.has(x.id)), u = BZ.ugoki(p);
    const all = [...l,...kariR(p,'',l)];
    if (!all.length && !u) return yameruH(p) + `<div class="bz-kara"><p>${ne(p.yaku) || 'メッセージを書いて、会話を始めましょう。'}</p></div>`;
    return hajimariH(p) + narabe(p,all,{zen:1,toku:1}) + yameruH(p) + (u ? ugoH(p,u,'') : '');
  }
  /* グループの話。始めた順に並べ、返事が付いても場所を動かさない。最後に動いた順は、右の「話」の一覧で出す。 */
  function waL(p) {
    const z = zenbu(p), m = new Map();
    for (const x of [...z,...kariR(p,'',z)]) {
      const k = x.oya || x.id, w = m.get(k) || {id:k,moto:null,re:[]};
      m.set(k,w);
      if (x.oya) w.re.push(x); else w.moto = x;
    }
    for (const w of m.values()) { w.re.push(...kariR(p,w.id,z)); w.t = Math.max(...[w.moto,...w.re].filter(Boolean).map(x => ms(x.t))); }
    return [...m.values()].filter(w => w.moto).sort((a,b) => ms(a.moto.t) - ms(b.moto.t));
  }
  function waH(p,w,hi) {
    const midoku = new Set(BZ.midokuL(p).map(x => x.id)), kazu = Math.max(w.moto.hen || 0,w.re.length);
    // 1 回出した返事は、次の返事が来ても引っ込めない。読んでいる所が動かないように。
    const kesenai = x => S.deta.has(x.id) || S.atara.has(x.id) || midoku.has(x.id) || kikuka(x) || x.kari || x.yomazu || x.tomari && !x.sumi;
    // 3 件までは全部、それより多ければ終わりの 2 件と、まだ見ていない返事・答えを待っている質問だけを出す。
    const l = kazu <= 3 ? w.re : w.re.filter((x,i) => i >= w.re.length - 2 || kesenai(x)), nokori = kazu - l.length;
    for (const x of l) if (!x.kari) S.deta.add(x.id);
    const h = `#bot/${p.id}/s/${w.id}`;
    const mou = mouL(p,[w.moto,...w.re]), atara = [w.moto,...l].find(x => S.atara.has(x.id));  // 未読の始まりは、話ごとに出す
    let mae = null;
    const re = l.map(x => { const g = (x === atara ? ataraH : '') + gyou(p,x,{s:28,hi,mou,group:1,tsu:x !== atara && tsuzuku(mae,x)}); mae = x; return g; }).join('') + ugokiH(p,w.id,{s:28});
    return `<section class="tk-wa" data-w="${w.id}">${w.moto === atara ? ataraH : ''}${gyou(p,w.moto,{hi,mou,group:1})}<div class="tk-re">${nokori > 0 ? `<a class="tk-mae" href="${h}">前の返信 ${nokori} 件</a>` : ''}${re}
      ${w.moto.kari ? '' : `<a class="tk-hs" href="${h}" data-a="henshin">${IC.talk}${kazu ? 'この話の返信 '+kazu+'件' : p.archive ? 'この話を開く' : 'この話に返信'}${IC.next}</a>`}</div></section>`;
  }
  function gurupuH(p) {
    const l = waL(p);
    let hi = '';
    if (!l.length) return `<div class="bz-kara">${kaoP(p,88)}<b>${esc(p.na)}</b><p>${p.men.map(i => esc(dareka(i).na)).join('・')}</p>${p.archive ? '' : '<p>1 つの文が 1 つの話になる。@ で呼ぶと、その bot が答える</p>'}</div>`;
    return hajimariH(p) + l.map(w => {
      const h = hiW(w.moto.t), k = !hi || h === hi ? '' : hiH(h);
      hi = h;
      return k + waH(p,w,h);
    }).join('');
  }
  const waRows = (p,oya) => { const l = zenbu(p).filter(x => wanaka(x,oya)), r = S.wa.get(p.id+'/'+oya)?.rows || []; return r.length > l.length ? r : l; };
  /* いま画面に出ている、bot とのトークの行か。返信のためだけに届いた離れた所の行は、出していない。 */
  const miete = (p,n) => { const z = zenbu(p), i = z.findIndex(x => x.id === n), s = S.furui.has(p.id) ? 0 : z.findIndex(x => x.id === p.saki); return i >= Math.max(0,s); };
  /* スレッド。画面に無い返信があれば、サーバーから全部読む。 */
  function sureL(p,oya) {
    const key = p.id+'/'+oya, l = zenbu(p).filter(x => wanaka(x,oya)), moto = l.find(x => x.id === oya), c = S.wa.get(key);
    if (moto && l.length > (moto.hen || 0)) return l;
    if (!c?.yomi && c?.v !== S.data.v) {
      const v = S.data.v;
      S.wa.set(key,{...c,yomi:true});
      BZ.totteku('/api/bot/wa/'+key).then(r => S.wa.set(key,{v,rows:r.log}),() => S.wa.set(key,{...c,v,ng:!c?.rows})).then(() => BZ.paint());
    }
    if (!c?.rows) return moto ? l : c?.ng ? null : [];
    const m = new Map(l.map(x => [x.id,x])), aru = new Set(c.rows.map(x => x.id));
    return [...c.rows.map(x => m.get(x.id) || x),...l.filter(x => !aru.has(x.id))];
  }
  function sureH(p,oya) {
    const l = sureL(p,oya);
    if (!l) return '<p class="tk-mada">この話は見つからなかった</p>';
    if (!l.length) return '<p class="tk-mada">読み込んでいる</p>';
    const [moto,...re] = l, all = [...re,...kariR(p,oya,l)];
    if (moto.id !== oya || moto.oya || 'kiri' in moto) return '<p class="tk-mada">元の発言を開けませんでした。</p>';
    const count = all.length;
    const label = count ? `${count}件の返信` : 'スレッドで返信する';
    const bar = p.archive ? `<p class="tk-thread-count">${count ? label : '返信はありません'}</p>` :
      `<button type="button" class="tk-thread-count" data-a="replyHere" aria-label="スレッドで返信する">${IC.talk}<b>${label}</b>${count ? '<span>返信する</span>' : ''}</button>`;
    return `<div class="tk-moto">${gyou(p,moto,{zen:1,origin:1,hi:'今日'})}</div>${bar}${narabe(p,all,{zen:1,th:1,s:32})}${ugokiH(p,oya,{s:32})}`;
  }

  /* 上までさかのぼったら、前の 60 行を足す。 */
  let yomi = '';
  function maeYomu(el) {
    const p = tokoro(), n = p && el.dataset.sc === 'lo' && sakiN(p);
    if (!n || yomi || S.offline) return;
    yomi = p.id;
    BZ.totteku(`/api/bot/heya/${p.id}?mae=${n}`).then(r => {
      const f = S.furui.get(p.id), aru = new Set((f?.rows || []).map(x => x.id));
      S.furui.set(p.id,{saki:r.saki,rows:[...r.log.filter(x => !aru.has(x.id)),...(f?.rows || [])]});
      if (el.isConnected && tokoro()?.id === p.id) S.maeS = {el,nokori:el.scrollHeight - el.scrollTop};
    },() => {}).then(() => { yomi = ''; BZ.paint(); });
  }
  /* 読み直すと、いまの記録から古い行が押し出される。前の会話を続けて読んでいる所では、その行を前の会話に移してつなぐ。 */
  function tsunageru(mae,ato) {
    for (const [i,f] of S.furui) {
      const a = [...(mae?.heya || []),...(mae?.bots || [])].find(p => p.id === i), b = [...(ato.heya || []),...ato.bots].find(p => p.id === i);
      const aru = new Set(b?.log.map(x => x.id)), motte = new Set(f.rows.map(x => x.id));
      // 以前の確認に答えたら、未回答のまま残った古いボタンは再利用しない。
      const old = new Set((b?.machi || []).map(x => x.id));
      const resolved = x => !aru.has(x.id) && !old.has(x.id) && kikuka(x);
      if (!a || !b || !a.log.some(x => aru.has(x.id)) || f.rows.some(resolved) || a.log.some(resolved)) S.furui.delete(i);
      else f.rows.push(...a.log.filter(x => !aru.has(x.id) && !motte.has(x.id)));
    }
  }
  /* コピーで渡す文。画面に出ている順に、文・本文・箇条書きをつなぐ。 */
  const kopi = x => [x.hon && x.body ? '' : x.w,x.body,(x.li || []).map(w => '・'+w).join('\n'),x.toi?.w].filter(Boolean).join('\n\n');
  Object.assign(BZ,{list,bodyH,wH,henji,kopi,kaoP,jibunK,kotaeru,sureE,toiH:toi,yameruH,toukuH,gurupuH,sureH,waL,zenbu,kaiL,sagasuG,gyouM,maeYomu,tsunageru,waRows,miete});
})();
