/* GoalDesk の同じ script に入る。外に出すのは BZ だけ。 */
const BZ = (() => {
  const men = document.getElementById('bzmen');
  const q = (s, e = men) => e.querySelector(s), all = (s, e = men) => [...e.querySelectorAll(s)];
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
  /* 画面に出す文。「3 件」「12 GB」を、数と単位の間で折らない。送る値や書く欄には使わない。 */
  const tsunagi = s => tani(s ?? '').replace(/(\d) (?=[KMGT]?B(?![a-z])|[%秒分行人円台個]|時間|か所)/g,'$1\u00a0');
  /* 終わりの 4 字ほどは離さず、最後の行に 1 字だけ残らないようにする。離さない字は、近くに語の頭があれば、そこから数える。頭とみるのは、かなや区切りのあとの漢字・カタカナ・英数字と、助詞のあとのかな。 */
  const ATAMA = /^(?:[\p{sc=Hiragana}\s、。・：；？！」』）][^\p{sc=Hiragana}ー\s\p{P}]|[、。：；？！はをがにて](?![っゃゅょんはがをにへもでとのてらりるれろ])\p{sc=Hiragana})/u;
  function shimai(w) {
    const l = jiL(w.slice(-60)), n = l.length;
    const k = [4,3,5,6,7].find(k => n > k && ATAMA.test(l[n-k-1] + l[n-k]) && (k > 3 || !/\p{P}/u.test(l[n-1]))) ?? 4;
    return l.slice(-k).join('').length;
  }
  const tojiru = (w,k = shimai(w)) => esc(w.slice(0,-k)) + `<span class="bz-ne">${esc(w.slice(-k))}</span>`;
  /* 改行のある文は、段落ごとに同じ事をする。 */
  const ne = s => String(s ?? '').split('\n').map(w => w.length < 10 || jiL(w.slice(-60)).length < 10 ? esc(w) : tojiru(w)).join('\n');
  const bun = s => ne(tsunagi(s));
  /* 組み終わった本文にも、段落と箇条書きごとに同じ事をする。 */
  const neB = h => h.replace(/[^<>&;\s\p{M}\u200d]{4,8}(?=<\/(?:p|li)>)/gu,w => tojiru(w));
  const id = x => /^[a-zA-Z0-9]+$/.test(String(x || '')) ? String(x) : '';
  const route = () => {
    const [v, a, b, c] = (S.mae || location.hash).slice(1).split('/');
    return {v, a:id(a), b:id(b), c:id(c)};
  };
  const go = h => { if (location.hash === '#' + h) BZ.paint(); else location.hash = h; };
  const S = {
    raw:null, kae:[], data:null, live:false, offline:false, error:'', sending:'', post:null,
    forms:new Map(), added:new Map(), tests:new Map(), mono:new Map(), edits:new Map(),
    an:null, tasu:'', kouho:'', undo:[], open:'', kesu:false, edit:false, bottom:false,
    mihozon:new Set(), folderV:new Map(), eranda:new Map(), moto:new Map(), okuri:[],
    mae:'',  // 前の画面で書いた文を保存する間だけ、その画面の行き先を入れる
    kari:new Map(),  // 頼んだばかりで、まだサーバーの記録に入っていない事
    furui:new Map(), wa:new Map(),  // 続けて読んだ前の会話と、全部読んだスレッド
    hiraku:new Set(), hikaru:'', atara:new Set(), deta:new Set(),  // 全部見ている長い返事、探して開いた行、開いたときに未読だった行、もう出した行
    fokasu:false, shimauO:false,
    sagasu:'', sl:null, gf:null, ate:'',  // 探している言葉と結果、作りかけのグループ、ホームの宛先
    okutte:'',  // 「頼む」を押した確認の番号
    okureta:[], uketa:new Set(), todoiteta:[], banL:new Map(), banO:null, errorS:null,  // 返事の来なかった文、受け付けられた行、届いていたと分かった文、同じ番号で送り直す文と操作、どの会話の失敗か
    michi:[], modori:false,  // 通ってきた画面と、いま「戻る」で来たか
    jibunde:false, machiJ:null, sagasuKara:'',  // 押した事で描いているか、ホームの質問の並び、検索から開いた所
    ime:false, pressing:false, pending:false, offset:0, page:'', choose:'',
    erabu:0, kimeta:false  // iPhone の選ぶ面が開いた時刻と、いま選んだ所か
  };
  /* 保存の返事が来ていない変更は、サーバーから読んだ設定に重ねて見せる。続けて変えたときは、重ねた後の設定から作る。
     失敗したら外すだけなので、画面と保存がずれない。 */
  const awase = (a = [],l) => [...a.map(x => l.find(y => y.id === x.id) || x),...l.filter(y => !a.some(x => x.id === y.id))];
  /* 任せる範囲・見る所・文の長さは、変えた行だけを送る。もう片方の端末で変えた行を、前の値に戻さない。 */
  function ireru(o,to) {
    for (const [k,v] of Object.entries(structuredClone(to))) o[k] = ['hani','miru'].includes(k) ? awase(o[k],v) : k === 'kaki' ? {...o[k],...v} : v;
  }
  function kasane() {
    if (!S.raw) return;
    const kasaneta = l => (l || []).map(b => {
      const l = S.kae.filter(x => x.b === b.id);
      if (!l.length) return b;
      const c = structuredClone(b);
      for (const {s,to} of l) {
        const x = s ? c.shigoto.find(y => y.id === s) || {} : c;
        if (to.itsu && x.itsu && (to.itsu.k === 'yobu') !== (x.itsu.k === 'yobu')) x.on = to.itsu.k !== 'yobu';  // サーバーと同じ決まり
        ireru(x,to);
      }
      return c;
    });
    S.data = !S.kae.length ? S.raw : {...S.raw,bots:kasaneta(S.raw.bots),heya:kasaneta(S.raw.heya)};
  }
  const bots = () => S.data?.bots || [];
  /* 話す所。グループ (men がある) か、bot とのトーク。番号は重ならない。 */
  const heyaL = () => S.data?.heya || [];
  const isH = p => Array.isArray(p?.men);
  const tokoroL = () => [...heyaL(),...bots()];
  /* アーカイブした所も、番号で開けば読める。 */
  const shimauL = () => [...(S.data?.shimauh || []),...(S.data?.shimau || [])];
  const tokoro = (i = route().a) => [...tokoroL(),...shimauL()].find(p => p.id === i);
  const dareka = i => bots().find(b => b.id === i) || (S.data?.shimau || []).find(b => b.id === i) || {id:'',na:'いまは無い bot',kao:'w/e4e8ee/546272/–'};
  /* 変更の相手と、変える欄のいまの値。もう届いたか、別の端末で変わったかを見分ける。 */
  const mato = o => { const b = tokoro(o.b); return o.s ? b?.shigoto.find(s => s.id === o.s) : b; };
  const atai = (to,o) => JSON.stringify(Object.entries(to).map(([k,v]) => ['hani','miru'].includes(k)
    ? v.map(({id:i}) => { const x = o?.[k]?.find(y => y.id === i); return [i,x?.v || (k === 'hani' ? 'shinai' : 'nashi'),x?.saki || '']; })
    : k === 'kaki' ? Object.keys(v).map(i => [i,o?.kaki?.[i] ?? '']) : o?.[k] ?? ''));
  const bot = (i = route().a) => bots().find(b => b.id === i);
  const jobs = b => b?.shigoto || [];
  const job = (n, b = bot()) => jobs(b).find(s => s.id === n);
  /* 書きかけの文と、頼んだばかりの事の置き場。スレッドは、元の行の番号で分ける。 */
  const dkey = (b,oya) => oya ? b+'/'+oya : b;
  const kariL = (b,oya = '') => [...S.kari.values()].filter(x => x.b === b && (x.oya || '') === oya);
  /* bot とのトークの仕事が動いているか。文は動いている間も書けるので、ボタンだけに使う。 */
  const busy = b => !!(S.data?.ugo?.[b.id] || kariL(b.id).length || (S.post?.b === b.id && !['kaeru','tanomu','fu'].includes(S.post.k)));
  const bt = (a, w, c = '', o = '') => `<button type="button" class="bt ${c}" data-a="${a}" ${o}>${w}</button>`;
  const select = (na, c, l, v, o = '') => `<select aria-label="${esc(na)}" data-c="${c}" ${o}>${l.map(([k,w,off]) => `<option value="${esc(k)}"${String(v) === String(k) ? ' selected' : ''}${off ? ' disabled' : ''}>${esc(w)}</option>`).join('')}</select>`;
  const back = (h,w) => `<a class="bz-bk" href="#${h}">${IC.back}${w}</a>`;
  /* アイコンは 1 本の文字列。空は名前の 1 文字目、w/地の色/字の色/文字、e/切り抜いた画像。 */
  const KG = new Intl.Segmenter('ja',{granularity:'grapheme'});
  const jiL = w => [...KG.segment(w)].map(x => x.segment);
  const emoji = w => /\p{Extended_Pictographic}|\p{Regional_Indicator}|\u20e3/u.test(w);
  function kao({kao:k,na,id},s) {
    if (typeof k === 'string' && k.startsWith('p/')) {
      const pet = BZ.petFace?.(k.slice(2),s,na,id);
      if (pet) return pet;
    }
    const e = /^e\/([0-9a-f]{16}\.(?:webp|png|jpg))$/.exec(k || '');
    if (e) return `<img class="bz-kao" src="/bot_kao/${e[1]}" style="--s:${s}px" alt="">`;
    const m = /^w\/([0-9a-f]{6})\/([0-9a-f]{6})\/(.+)$/su.exec(k || '') || [0,'17324f','ffffff',jiL(String(na || '').trim())[0] || 'b'];
    const n = jiL(m[3]).length, f = emoji(m[3]) ? [.62,.42,.29] : [.5,.38,.28];
    return `<span class="bz-kao" aria-hidden="true" style="--s:${s}px;--f:${f[Math.min(n,3)-1]};background:#${m[1]};color:#${m[2]}">${esc(m[3])}</span>`;
  }
  const ms = t => !t ? 0 : Number.isFinite(+t) ? +t * (+t < 1e11 ? 1000 : 1) : Date.parse(t);
  const now = () => Date.now() + S.offset;
  const clock = d => `${d.getHours()}:${('0' + d.getMinutes()).slice(-2)}`;
  function time(t) {
    if (!t) return '';
    const n = ms(t), d = new Date(n);
    if (!n || isNaN(+d)) return esc(t);
    return (new Date(now()).toDateString() === d.toDateString() ? '' : `${d.getMonth()+1}/${d.getDate()} `) + clock(d);
  }
  /* かかった時間。1 分を超えたら分と秒、1 時間を超えたら時間と分で出す。 */
  const nagasa = s => s < 60 ? `${s} 秒` : s < 3600 ? `${Math.floor(s/60)} 分 ${('0' + s%60).slice(-2)} 秒` : `${Math.floor(s/3600)} 時間 ${('0' + Math.floor(s%3600/60)).slice(-2)} 分`;
  const byou = t => nagasa(Math.max(0, Math.floor((now() - t) / 1000)));
  /* 会話の区切りと一覧に出す日。今日と昨日は言葉で、それより前は曜日つきの日付で出す。 */
  const jikan = t => clock(new Date(ms(t)));
  function hiW(t) {
    const d = new Date(ms(t)), n = Math.round((new Date(now()).setHours(0,0,0,0) - new Date(+d).setHours(0,0,0,0)) / 864e5);
    return n === 0 ? '今日' : n === 1 ? '昨日' : n === -1 ? '明日' : `${d.getMonth()+1}/${d.getDate()}(${'日月火水木金土'[d.getDay()]})`;
  }
  /* 動いている間は、使っている AI のロゴを GoalDesk の稼働中と同じ動きで出す。描き直しても動きが始めに戻らないよう、番号は毎回同じにする。 */
  const roko = (a,k,w = 20) => AIJUN.includes(a) ? ai(a,w,1).replace(/agx\d+/g,'bzu'+k) : '';
  const keika = t => `<time data-t0="${t}">${byou(t)}</time>`;
  const ugo = (u,kind,key,a) =>
    `<div class="bz-ug" role="status"><p>${roko(a,kind+key)}<span class="bz-ugo">${esc(u.w || '考えている')}</span>${u.mada ? '' : keika(ms(u.t0) || now())}${bt('tomeru','止める','',u.mada ? 'disabled style="visibility:hidden"' : `data-kind="${kind}" data-k="${esc(key)}"${u.w === '止めている' ? ' disabled' : ''}`)}</p></div>`;
  /* いま動いている事。頼んだばかりで返事を待っている間も、同じ場所に同じ高さで出す。 */
  const ugoki = b => { const x = kariL(b.id).at(-1); return S.data?.ugo?.[b.id] || x && {w:doing[x.k],s:x.s,mada:true}; };
  /* いま動いている仕事の AI。会話で頼んだ事は bot のモデルで動く。 */
  const ugoAi = b => { const u = ugoki(b); return u && (job(u.s,b) || b).ai; };
  const owari = {nashi:'問題なし', deki:'できた', kiku:'質問あり', ng:'失敗', tome:'自分で止めた', sumi:'回答済み', tobashi:'始めなかった'};
  const jou = x => x.sumi && x.owari === 'kiku' ? 'sumi' : x.owari;
  const owa = k => Object.hasOwn(owari,k) ? `<span class="bz-ow bz-o-${k}">${({kiku:IC.you,ng:IC.chuui,tome:IC.stop})[k] || IC.ok}${owari[k]}</span>` : '';
  const kikuka = x => !x.jibun && (x.te?.some(t => t.st === 'mada' && (t.kiku ?? t.v === 'kiku')) || (!x.sumi && !!x.toi?.w));
  const machiL = p => [...(p.machi || []),...(p.log || [])].filter(kikuka);
  const machi = b => machiL(b).length + jobs(b).filter(s => s.yameru).length;
  /* その行が、開いている話の行か。グループでは、文 1 つと返信が 1 つの話になる。 */
  const wanaka = (x,oya) => (x.oya || '') === oya || !!oya && x.id === oya;
  /* 仕事の「知らせるとき」のとおりに、まだ会話で見ていない結果を選ぶ。失敗と、会話で頼んだ事の返事は、いつも知らせる。 */
  const midokuL = b => {
    const mita = new Set();
    return (b.log || []).toReversed().filter(x => {
      const k = x.oya || (isH(b) ? x.id : '');
      if (x.yonda || x.jibun || mitaS.has(b.id+':'+x.id)) mita.add(k);  // 自分が書いた文より前は、見ている
      if (mita.has(k) || x.jibun || !x.owari || x.b === '' || x.owari === 'tome' || kikuka(x)) return false;  // b が空の行は「6 回続いたので止めた」など。返事ではない
      if (x.dashita && heyaL().some(p => p.id === x.dashita)) return false;  // グループに出した結果は、グループで数える
      const s = !isH(b) && x.shigoto && job(x.shigoto,b);
      return x.owari === 'ng' || !s || s.shiraseru === 'mai' || s.shiraseru === 'deki' && x.owari === 'deki';
    }).reverse();
  };
  /* 通知を止めた所は、返事が届いても数えない。質問と確認だけを数える。 */
  const fu = p => S.data?.fu?.[p.id] || {};
  const shirase = b => machi(b) + (fu(b).mute ? 0 : midokuL(b).length);
  const mitaS = new Set();
  /* 会話を開いたか、開いている会話に触ったら、どこまで見たかをサーバーに残す。もう片方の端末の数も減る。
     開いたまま席を外している間に届いた結果は、触るまで見たことにしない。 */
  /* 話ごとに、最後の 1 件を見たと送る。サーバーは、その話の前の返事もまとめて既読にする。 */
  function mita(b,oya) {
    if (document.hidden || S.offline) return;
    const m = new Map();
    for (const x of midokuL(b)) if (oya ? wanaka(x,oya) : isH(b) || !x.oya) m.set(x.oya || (isH(b) ? x.id : ''),x);
    for (const x of m.values()) {
      const k = b.id+':'+x.id;
      if (mitaS.has(k)) continue;
      mitaS.add(k);
      request(JSON.stringify({k:'mita',b:b.id,n:x.id,ban:crypto.randomUUID().replaceAll('-','')})).then(() => sync(),() => { mitaS.delete(k); });
    }
  }
  /* いま見えている会話。PC でスレッドを開いているときは、中央の会話も見えている。 */
  function mitaIma() {
    const p = S.live && q('.bz-lo') && tokoro(), r = route();
    if (!p || p.archive) return;
    if (r.b === 's') mita(p,r.c);
    if (r.b !== 's' || !IP) mita(p);
  }
  const written = new Map();
  /* 書きかけの控え。ブラウザはタブごとに分ける。アプリ (GoalDesk.exe) はウィンドウが 1 つで、閉じるとタブごとの控えが消えるので、残る方に置く。 */
  const kura = () => window.ipc ? localStorage : sessionStorage;
  const draft = k => {
    if (written.has(k)) return written.get(k);
    try { return kura().getItem('bz:' + k) || ''; } catch { return ''; }
  };
  /* 送って返事を待っている文も、受け付けられるまでは書きかけとして残す。 */
  function keep(k,w) {
    written.set(k,w);
    const z = tsunagu(k,w);
    try { if (z) kura().setItem('bz:' + k,z); else kura().removeItem('bz:' + k); } catch { /* 保存できないときも今の欄に残す */ }
  }
  /* 送れなかった文を、書いた順に書く欄へ戻す。先に戻した分のあとに書き足してあれば、その前に入れる。 */
  const modotta = new Map();
  function wakeruK(k) {
    const l = modotta.get(k) || [], w = l.map(x => x.bun).join('\n'), d = draft(k), aru = !!w && (d === w || d.startsWith(w+'\n'));
    return aru ? {l,ato:d.slice(w.length + 1)} : {l:[],ato:d};
  }
  function modosu(k,l,ato) {
    modotta.set(k,l);
    keep(k,[...l.map(x => x.bun),ato].filter(Boolean).join('\n'));
  }
  const tsunagu = (k,w) => [...[...S.kari.values()].filter(x => x.dk === k && !x.sunda).map(x => x.bun),w].filter(Boolean).join('\n');
  /* 頼んだ事は、返事を待たずに会話へ出す。断られたら外し、書いた文は書く欄に戻す。 */
  let kariN = 0;
  function okuru(o,bun = '',done,oya = o.oya || '') {
    if (o.k !== 'tanomu' && kariL(o.b,oya).some(x => x.k === o.k && x.n === o.n)) return;
    const i = ++kariN, dk = dkey(o.b,oya), x = {...o,o,oya,bun,dk,t:now()};
    S.kari.set(i,x);
    if (bun) keep(dk,'');
    S.bottom = oya ? 'th' : 'lo';
    post(o,r => { x.sunda = true; x.n0 = r.n; S.uketa.add(r.n); S.banL.delete(dk+'\n'+o.w); keep(dk,draft(dk)); done?.(r); }).then(r => {
      if (r) return;
      x.dame = true;
      // 前の失敗が片付いていなければ、一緒に知らせる。
      if (bun) S.errorS = {w:S.error,l:[...(S.errorS?.l || []).filter(y => y.b !== o.b || y.oya !== oya),{b:o.b,oya}]};
      if (bun && o.fumei) S.okureta.push({b:o.b,oya,dk,bun,w:o.w,t:x.t,ban:o.fumei === 1 && o.ban});
      BZ.paint();
    });
    BZ.paint();
  }
  function modosuKari() {
    const l = [...S.kari].filter(([,x]) => x.dame);
    for (const [i] of l) S.kari.delete(i);
    for (const k of new Set(l.filter(([,x]) => x.bun).map(([,x]) => x.dk))) {
      const m = wakeruK(k);
      modosu(k,[...m.l,...l.filter(([,x]) => x.dk === k && x.bun).map(([i,x]) => ({i,bun:x.bun}))].sort((a,b) => a.i - b.i),m.ato);
    }
    // 届いていた文は、書く欄に戻したあとで外す。後ろに改行なしで書き足してあれば、足した分だけを残す。
    for (const y of S.todoiteta.splice(0)) {
      const l = modotta.get(y.dk) || [], w = l.map(x => x.bun).join('\n'), d = draft(y.dk), i = l.findIndex(x => x.bun === y.bun);
      if (i >= 0 && d.startsWith(w)) modosu(y.dk,l.toSpliced(i,1),d.slice(w.length).replace(/^\n/,''));
    }
  }
  /* 返事の来なかった文は、つながったあとの記録で確かめる。届いていれば書く欄から外し、届いていなければ同じ番号で送り直す。
     書く欄は描き直すときに替える。変換している間に下書きだけを替えると、変換を決めた時の字で上書きされて、戻した文が消える。 */
  function tashikameru() {
    if (!S.okureta.length) return;
    const sumi = new Set(), mada = new Set();
    for (const y of S.okureta.splice(0)) {
      const p = [...S.raw.heya || [],...S.raw.bots].find(x => x.id === y.b);
      // 1 つの行は 1 回だけ使う。同じ文を続けて送ったとき、前に受け付けられた行と取り違えない。
      const x = p?.log.find(x => x.jibun && !S.uketa.has(x.id) && x.w === y.w && (x.oya || '') === y.oya && ms(x.t) > y.t - 10000);
      (x ? sumi : mada).add(y.dk);
      if (x) { S.uketa.add(x.id); S.todoiteta.push(y); }
      else if (y.ban) S.banL.set(y.dk+'\n'+y.w,y.ban);
    }
    const e = S.errorS;
    if (!e) return;
    const koko = e.w === S.error;
    e.l = e.l.filter(y => mada.has(dkey(y.b,y.oya)) || !sumi.has(dkey(y.b,y.oya)));
    if (!e.l.length) { S.errorS = null; if (koko) S.error = ''; }
    else if (koko && mada.size) S.error = e.w = '送れなかった。文は書く欄に残っている';
  }
  /* 書く欄の中身を替える。書いている途中なら、カーソルを同じ字の所に置く。 */
  function bunKae(t,w) {
    const v = t.value, d = v.length - t.selectionStart, e = v.length - t.selectionEnd;
    if (v === w) return;
    t.value = w;
    if (t === document.activeElement && w.length >= d && w.slice(w.length - d) === v.slice(v.length - d)) t.setSelectionRange(w.length - d,w.length - e);
  }
  /* 読み直した設定と記録に入った分は、重ねるのをやめる。 */
  function katazuke() {
    S.kae = S.kae.filter(x => !x.sunda);
    for (const [k,x] of S.kari) if (x.sunda) S.kari.delete(k);
    kasane();
  }
  function count() {
    const el = document.getElementById('bzcount');
    if (!el || !S.data) return;
    const n = tokoroL().reduce((a,b) => a + shirase(b),0);
    if (el.hidden !== !n) el.hidden = !n;
    if (el.textContent !== (n ? String(n) : '')) el.textContent = n || '';
  }
  function fail(w) { S.error = w; BZ.paint(); }
  /* うまくいかなかった事。閉じるか、つながるまで残す。置く所は「元に戻す」と同じ。 */
  function note() {
    const dan = (w,b) => `<div class="bz-md bz-err" role="alert"><span>${w}</span>${b}</div>`;
    if (S.offline) return S.data ? dan('GoalDesk につながらない',bt('retry','もう一度つなぐ')) : '';  // まだ読めていないときは、画面の真ん中に出す
    const r = route(), sure = r.b === 's' ? r.c : '', toji = bt('close','閉じる','bz-shizu');
    const l = S.error && S.errorS?.w === S.error ? S.errorS.l.filter(s => tokoro(s.b)) : [], soto = l.filter(s => !(r.a === s.b && (IP ? sure === s.oya : !s.oya || sure === s.oya)));
    // 送った会話と違う所を見ているときは、どこへ送った文かと、そこへの入口を出す。
    const iku = (s,w) => `<a class="bt" href="#bot/${s.b}${s.oya ? '/s/'+s.oya : ''}">${w}</a>`, na = s => esc(tokoro(s.b).na);
    if (soto.length === 1 && l.length === 1) return dan(`「${na(soto[0])}」に送れなかった。文は残してある`,iku(soto[0],'開く') + toji);
    if (soto.length) return dan(`${l.length} つの会話に送れなかった。文は残してある`,`<p class="bz-saki">${soto.map(s => iku(s,na(s))).join('')}${toji}</p>`);
    return S.error ? dan(bun(S.error),toji) : '';
  }

  /* 版を確認してから読む。遅れて着いた前の応答で新しい状態を戻さない。 */
  let seq = 0, reading = false;
  const signal = ms => AbortSignal.timeout(ms);
  async function sync(full = false) {
    if (reading && !full) return;
    reading = true;
    const n = ++seq;
    try {
      if (S.data && !full && !S.offline) {
        const v = await totte('/api/bot/v',{signal:signal(6000),cache:'no-store'});
        if (n !== seq) return;
        if (v.v === S.data.v) {
          if (v.ugo && JSON.stringify([v.ugo,v.kai]) !== JSON.stringify([S.data.ugo,S.data.kai])) {
            S.raw.ugo = S.data.ugo = v.ugo;
            S.raw.kai = S.data.kai = v.kai;
            BZ.paint();
          }
          return;
        }
      }
      const d = await totte('/api/bot',{signal:signal(10000),cache:'no-store'});
      if (n !== seq) return;
      if (!Array.isArray(d.bots) || d.v == null) throw Error();
      S.offset = ms(d.now) ? ms(d.now) - Date.now() : 0;
      BZ.tsunageru(S.raw,d);
      S.raw = d;
      tashikameru();
      katazuke();
      S.offline = false;
    } catch {
      if (n === seq && !S.offline) { S.offline = true; BZ.paint(); }
      return;
    } finally { if (n === seq) reading = false; }
    count();
    BZ.update();
    BZ.paint();
  }

  /* 合い言葉が替わったときだけ、同じ頼みの番号で 1 回送り直す。 */
  async function request(body) {
    for (let retry = 0; ; retry++) {
      const r = await fetch('/api/bot',{method:'POST',headers:{'X-Aikotoba':AIKOTOBA,'Content-Type':'application/json'},body,signal:signal(30000)});
      if (r.status === 403 && !retry) {
        const h = await (await fetch(location.pathname + location.search,{cache:'no-store',signal:signal(5000)})).text();
        const next = h.match(/name="aikotoba" content="([^"]+)"/)?.[1];
        if (next && next !== AIKOTOBA) { AIKOTOBA = next; continue; }
      }
      if (r.status >= 500) {
        const x = await r.json().catch(() => null);
        if (x?.ok !== false || x.wakaranai) throw Error(x?.wakaranai ? 'wakaranai' : '');
        return {ok:false,kire:1};
      }
      return r.json().catch(() => ({ok:false,w:r.status === 403 ? '画面を開き直してほしい' : '受け付けられなかった'}));
    }
  }
  const KIRE = 'GoalDesk につながらなかったので、していない。もう一度押してほしい', KIRE_KAE = 'GoalDesk につながらなかったので、変わっていない。もう一度変えてほしい';
  const doing = {kaeru:'変更を保存している',yaru:'送っている',tanomu:'送っている',mou:'頼んでいる',tomeru:'止めている',an:'案を頼んでいる',tsukuru:'作っている',tame:'試している',
    ugokasu:'動かしている',kotae:'答えを送っている',yaranai:'片付けている',undo:'元に戻している',tsuzukeru:'保存している',
    heya:'グループを作っている',kiri:'区切りを入れている',fu:'保存している',hazusu:'仕事を外している',shimau:'アーカイブしている',modosu:'一覧に戻している',ushi:'候補から外している'};
  /* 返事が来る前に切れた。この文が見えるのは、つながって読み直したあと。 */
  const fumei = k => '途中でつながらなくなった。' + (['yaru','tanomu','ugokasu','kotae'].includes(k) ? 'ここに出ていなければ届いていないので、もう一度送ってほしい' :
    ['an','tame','tsukuru'].includes(k) ? 'できていなければ、もう一度押してほしい' : `変わっていなければ、もう一度${k === 'kaeru' ? '変えて' : '押して'}ほしい`);
  async function send(o,done,wait) {
    const kire = o.k === 'kaeru' ? KIRE_KAE : KIRE;
    if (S.offline) { S.error = kire; hazusu(o); BZ.paint(); return null; }
    if (!wait) {  // 続けて押した分の前の理由は消さない。ほかの会話に残した文の知らせも、送り直すか閉じるまで残す
      const l = S.errorS && S.errorS.w === S.error ? S.errorS.l.filter(s => s.b !== o.b || s.oya !== (o.oya || '')) : [];
      if (l.length) S.errorS.l = l; else { S.error = ''; S.errorS = null; }
    }
    S.post = o;
    // 会話に出した分は会話の終わりに、送る前の確認は押したボタンに、「送っている」と出ている。
    const deteiru = [...S.kari.values()].some(x => x.o === o) || o.k === 'yaru';
    if (o.k === 'yaru') BZ.paint();
    const status = deteiru ? 0 : setTimeout(() => { S.sending = o.k === 'oboe' ? (o.n ? '忘れさせている' : '覚えさせている') : doing[o.k] || '保存している'; BZ.paint(); },400);
    // 作る操作の返事だけが切れたとき、すぐ同じ物をもう一度押したら、同じ番号で送る。同じグループが 2 つできない。
    let r;
    const tsuku = ['heya','tsukuru'].includes(o.k) && JSON.stringify(o), ban = o.ban || tsuku && S.banO?.o === tsuku && now() - S.banO.t < 12e4 && S.banO.ban || crypto.randomUUID().replaceAll('-','');
    try {
      if (o.k === 'kaeru' || o.k === 'tanomu') o.ban = ban;  // 読み直して送り直すときも同じ番号にし、2 回入れない
      r = await request(JSON.stringify({...o,sunda:undefined,maeno:undefined,ban}));
      if (tsuku) S.banO = null;
    } catch (e) {
      S.offline = true;
      if (tsuku) S.banO = e?.message === 'wakaranai' ? null : {o:tsuku,ban,t:now()};
      o.fumei = e?.message === 'wakaranai' ? 2 : 1;  // 2 は、サーバーが途中で止まった。同じ番号では、同じ失敗が返る
      S.error = fumei(o.k);
    } finally {
      clearTimeout(status);
      S.post = null;
      S.sending = '';
    }
    if (!r?.ok) {
      if (r) S.error = r.kire ? kire : r.w || '受け付けられなかった';
      hazusu(o);
      BZ.paint();
      return null;
    }
    // 保存できた変更は、読み直した設定に入るまで重ねておく。
    if (o.k === 'kaeru') o.sunda = true;
    if (done) done(r);
    if (r.undo) BZ.undo(r.undo,o.k);
    if (r.v == null || r.v !== S.data?.v) await sync(true);
    else { katazuke(); BZ.update(); BZ.paint(); }
    return r;
  }
  function hazusu(o) {
    if (o.k !== 'kaeru') return;
    S.kae = S.kae.filter(x => x !== o);
    kasane();
    BZ.resetSelect();
  }
  /* 文字を直してすぐ「動かす」を押した時、先にその欄を保存する。 */
  let queue = Promise.resolve(true), riyu = '';
  const pending = new Map();
  function post(o,done) {
    // 設定は A→B→A と戻すことがあるので、同じ中身でも省かない。二重に押すと困る頼みだけを 1 回にする。
    const kaeru = o.k === 'kaeru', key = kaeru ? o : JSON.stringify(o);
    if (pending.has(key)) return pending.get(key);
    if (kaeru) { o.maeno ??= atai(o.to,mato(o)); S.kae.push(o); kasane(); BZ.paint(); }
    const wait = pending.size > 0, mae = queue;
    const p = mae.then(async before => {
      if (!wait || before || kaeru) {
        const r = await send(o,done,wait);
        if (!r) riyu = S.error;
        return r;
      }
      S.error = (riyu || KIRE).replace(/。?$/,'。') + '続けて押した分も、していない';
      BZ.paint();
      return null;
    })
      .finally(() => pending.delete(key));
    pending.set(key,p);
    // 続けて押した分のうち 1 つでも断られたら、そのあとの「動かす」などはしない。
    queue = p.then(async r => !!r && (!wait || !!(await mae)),() => false);
    return p;
  }
  function start() {
    BZ.listen();
    sync();
    let fun = 0, kai = 0;
    setInterval(() => {
      if (document.hidden || S.offline && !S.live && ++kai % 8) return;  // bot を開いていないときは、つながらない間の確認を減らす
      sync();
      const m = Math.floor(now()/60000);  // 「次は」の時刻が過ぎたら出し直す
      if (m !== fun) { fun = m; if (S.live) BZ.paint(); }
    },1500);
    const era = () => BZ.eraAru() ? S.live && BZ.paint() : setTimeout(era,150);  // モデルの一覧が届いたら、名前を入れ直す
    era();
    BZ.modoru();
    document.addEventListener('visibilitychange', () => { if (document.hidden) BZ.nokosu(); else { sync(); BZ.paint(); } });
    addEventListener('pagehide', () => BZ.nokosu());
    for (const k of ['pointerdown','pointermove','keydown','wheel','touchstart','focus','visibilitychange'])
      addEventListener(k,mitaIma,{capture:true,passive:true});
    setInterval(() => {
      if (S.live && S.pending) BZ.paint();  // 待っていた理由 (開いた一覧など) が無くなっていれば、ここで描く
      if (S.live && !document.hidden && !S.ime) for (const e of all('[data-t0]')) {
        const w = byou(+e.dataset.t0);
        if (e.textContent !== w) e.textContent = w;
      }
    },500);
  }
  function draw() { S.live = true; count(); BZ.paint(); }
  function leave() {
    if (!S.live) return;
    BZ.hanareru();
    for (const d of all('dialog[open]')) d.close();
    S.live = false;
    S.kita = '';
    S.ime = S.pressing = false;
    document.body.classList.remove('bz-app');
  }
  return {heyaL,isH,tokoroL,shimauL,tokoro,dareka,dkey,kariL,kikuka,wanaka,midokuL,fu,mitaIma,totteku:p => totte(p,{signal:signal(10000),cache:'no-store'}),mato,atai,S,men,q,all,esc,tsunagi,ne,bun,neB,id,route,go,bots,bot,jobs,job,busy,bt,select,back,kao,jiL,emoji,ms,now,clock,time,nagasa,jikan,hiW,roko,keika,ugo,ugoki,ugoAi,okuru,modosuKari,bunKae,jou,owa,owari,machiL,machi,shirase,mita,
    kura,draft,keep,fail,note,sync,post,start,draw,leave};
})();
/* GoalDesk のほかの画面は window.BZ?. で呼ぶ。このファイルを読めなかったときも、ほかの画面は動く。 */
window.BZ = BZ;
