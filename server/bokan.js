/* ---------- セッションの案。開いているセッションを見渡して、まとめる・分ける・直す順番を決めるなどを出す。押した物だけが動く ----------
   AI の案は TK.b.seiri (kinou/task_ai.py)、自分で選んで作った案は MZ.jibun。x.bot = 始めるセッションに頼む内容。ゴールの案は gosei.js、画面は tsukue.js の migiB */
const SYU = {
  matome:{ic:IC.matome, w:x => `${x.ka.length} 本のセッションが、同じ仕事をしている`},
  wake:{ic:IC.wake, w:x => `1 本のセッションが、${x.ato.length} つの仕事を抱えている`},
  yuzuru:{ic:IC.junban, w:x => `${x.ka.length} 本のセッションが、同じファイルを直している`},
  kime:{ic:IC.ichimai, w:x => `${x.ka.length} 本のセッションが、あなたの答えを待っている`},
  tojiru:{ic:IC.shimau, w:() => '頼んだ事が済んだセッションが、開いたままになっている'},
  hajime:{ic:IC.go, w:() => '担当のセッションがいないタスク'},
  joochuu:{ic:IC.kuri, w:x => { const l = yobiR(x); return `この 7 日で ${l.length} 回、${new Set(l.map(r => r.s)).size} 本の会話で頼んだ`; }}
};
const syuW = x => x.jibun && x.k !== 'hajime' ? `自分で選んだ ${x.ka.length} 本のセッション` : SYU[x.k].w(x);
const HASHI = `${window.IE}/.claude/projects/`, kyouJi = () => { const d = new Date(); return [d.getFullYear() % 100, d.getMonth() + 1, d.getDate()].map(n => String(n).padStart(2, '0')).join(''); }, DASU = d => `${window.IE}/_work/${d}/${kyouJi()}`;
/* 担当のいないタスクでも、閉じたセッションが作り終えていることがある (12/18 に作った発注書 3 件を、もう一度作らせる案が出た) */
const SAGASU = () => `始める前に: 同じ仕事を前にしたセッションが無いか、会話の記録 (${HASHI}) と案件のフォルダを探す。できている物があれば作り直さず、その続きから進める。`;
const MAMORU = '守る事: ほかのセッションを止めない、閉じない。ファイルを消さない。元のファイルを直さない。メール・Slack・LINE を送らない。公開や本番反映をしない。記録だけで決められない所は、推測せず「不明」と書く。';
/* 1 本にする案だけに付ける。画面の「終わると」(atoW) と同じ事を書く */
const HIKITSUGU = '持ち主が「よい」と答えたら、残りの仕事は、このセッションが引き受けて進める。元のセッションは閉じない。';
const BOTL = () => TK.b.bot || [];
/* 前の版が付けた名前から「bot」を落とす。文の中の「持ち主」は、画面では「あなた」 */
const naS = n => n.replace(/\s*bot$/i, ''), anata = w => bg(String(w || '').replace(/持ち主/g, 'あなた'));
/* 番号には AI が付けた名前が入り、属性にそのまま書く。HTML で意味を持つ字は、ここで落とす。kinou/task_ai.py の sid と同じ作り方 */
const teiId = x => [x.k, ...(x.ka || []).slice().sort(), ...(x.gl || []).slice().sort(), x.t || ''].join('.').replace(/["'`<>&\\]/g, '_');

/* 同じファイルに、今日 2 本以上が書いたか (sawatta.py が会話の記録から数えた物) */
const kasaF = ids => Object.entries(TK.b.sawatta || {}).map(([f, o]) => [f.split('/').pop(), ids.filter(i => o[i]).length]).filter(x => x[1] > 1).sort((a, b) => b[1] - a[1]);
const kyoL = ids => ids.map(i => `${i}「${naOf(i)}」`).join('、');
/* 自分で選んだセッションから、その場で案を組む。AI には聞かない */
function matomeruAn(ids, g){
  const l = junS(ids), n = l.length, f = kasaF(l), t = TB_K().flatMap(k => taskL(k)).filter(t => tj(t) !== 'done' && l.filter(i => t.ka.includes(i)).length > 1);
  return {k:'matome', jibun:1, n:`選んだ ${n} 本を 1 つにする`, g:g || SK_.get(l[0])?.g || '', ka:l, mae:t.length ? `${t.length} 個のタスクに、${n} 本のうち 2 本以上が付いている` : `${n} 本を別々に動かしている`, riyu:[...t.slice(0, 3).map(t => `どちらも担当: ${t.n}`), ...f.slice(0, 2).map(([n, c]) => `${n} に、今日 ${c} 本が書いている`)], ato:[{n:marume(naOf(l[0]), 22), ka:l, yaku:'残りの仕事を全部受け持つ'}],
    bot:{n:`${marume(naOf(l[0]), 16)}ほか ${n - 1} 本の引き継ぎ`, yaku:`${n} 本の残りの仕事を、1 枚の引き継ぎに書く`, yomu:l.map(i => `「${marume(naOf(i), 16)}」の会話`), dasu:'引き継ぎ 1 枚', owari:`${n} 本の残りが全部 1 枚に入る`, shiji:`${n} 本のセッションを 1 つに寄せるための引き継ぎを書いてほしい。\n対象: ${kyoL(l)}\n読む物: 上の会話の記録 (${HASHI} の中を番号で探す)。\n調べる事: それぞれが済ませた事と残り、同じファイルを直している所、互いに食い違う所。\n書く物: ${DASU('seiri_hikitsugi')}_まとめ/引き継ぎ.md に、済んだ事・残りの仕事・触っているファイル・持ち主の答えが要る事を表で書く。\n${MAMORU}\n最後に「この内容で 1 本にしてよいか」と 1 つだけ聞いて終わる。\n${HIKITSUGU}`}};
}
function wakeruAn(i){
  const l = TB_K().flatMap(g => taskL(g).filter(t => t.ka.includes(i) && tj(t) !== 'done' && !koOf(g, t).length).map(t => [g, t])), m = new Map(); l.forEach(([g, t]) => { const k = g + '/' + (t.oya || t.id); m.has(k) ? m.get(k).push(t) : m.set(k, [t]); });
  const ku = [...m].map(([k, ts]) => { const [g, o] = k.split('/'); return [taskL(g).find(x => x.id === o)?.n || short(g), ts]; }).sort((a, b) => b[1].length - a[1].length), ue = ku.slice(0, 3), ato = ku.slice(3);
  if (ato.length) ue.push(['残り', ato.flatMap(x => x[1])]);
  return {k:'wake', jibun:1, n:`「${marume(naOf(i), 12)}」を ${ue.length} つに分ける`, g:SK_.get(i)?.g || '', ka:[i], mae:`1 本で、済んでいないタスク ${l.length} 個を持っている`, riyu:ue.map(([n, t]) => `${n}: ${t.length} 個`), ato:ue.map(([n, t]) => ({n:marume(n, 20), ka:[i], yaku:marume(t.map(x => x.n).join('、'), 34)})),
    bot:{n:`${marume(naOf(i), 18)}を分ける引き継ぎ`, yaku:`抱えた仕事を ${ue.length} つに分け、引き継ぎを書く`, yomu:[`「${marume(naOf(i), 18)}」の会話`], dasu:`引き継ぎ ${ue.length} 枚`, owari:`タスク ${l.length} 個が、どれか 1 枚に入る`, shiji:`1 本のセッションが抱えた仕事を、${ue.length} つに分ける引き継ぎを書いてほしい。\n対象: ${kyoL([i])}\n分け方の案:\n${ue.map(([n, t], k) => `${k + 1}. ${n}: ${t.map(x => x.n).join('、')}`).join('\n')}\n読む物: 上の会話の記録 (${HASHI} の中を番号で探す)。\n書く物: ${DASU('seiri_hikitsugi')}_分ける/ に、引き継ぎを 1 つの仕事につき 1 枚。残り・ファイルの場所・締め切り・動いている処理・持ち主の答えが要る事を入れる。\n${MAMORU}\nどれにも入らない仕事は、最後に分けて書く。\n最後に「この分け方で始めてよいか」と 1 つだけ聞いて終わる。`}};
}
/* 担当のいないタスク 1 つに、終わりの条件をそのまま渡して始める。ゴールの中のタスクと、始めたセッションが 1 対 1 で結び付く */
function makaseruAn(g, i){
  const t = taskL(g).find(x => x.id === i), l = junS(t.ka).slice(0, 3);
  return {k:'hajime', jibun:1, tid:`${g}/${i}`, t:`${g}/${i}`, n:t.n, g, ka:[], mae:t.w || '担当のセッションが無い', riyu:l.map(i => `前の会話: ${marume(naOf(i), 24)}`), ato:[{n:t.n, ka:[], yaku:t.owari}],
    bot:{n:t.n, yaku:'前の会話を読み、済ませられる所まで進める', yomu:l.length ? l.map(i => `「${marume(naOf(i), 16)}」の会話`) : ['ゴールとタスクの内容'], dasu:'済んだ事と残りの一覧', owari:t.owari, shiji:`担当のいないタスク 1 つに取りかかってほしい。\nゴール: ${GN[g]?.name}\nタスク: ${t.n}\n終わりの条件: ${t.owari}\nいま: ${t.w || '不明'}\n${l.length ? `読む物: ${kyoL(l)} の会話の記録 (${HASHI} の中を番号で探す)。\n` : ''}${SAGASU()}\n進め方: 前の会話の決まりと途中の状態を確かめ、控えを取りながら、戻せる作業だけを進める。\n書く物: ${DASU('seiri_hikitsugi')}_${t.n.replace(/[\\/:*?"<>|\s]/g, '')}/現在地.md に、済んだ事・残り・要る答えを書く。\n守る事: メール・Slack・LINE を送らない。公開や本番反映をしない。ファイルを消さない。ほかのセッションを止めない。\n終わりの条件に届いたか、持ち主の答えが要る所で止まり、1 つだけ聞いて終わる。`}};
}

/* 出す案。見送った物と、もうセッションを始めた物は、同じ中身で二度と出さない (自分で選んで作った案は出す)。対象のセッションが閉じたら引っ込める */
const teiNokoru = l => { const sute = new Set(TK.b.sute), dou = new Set(BOTL().map(x => x.an)); return l.map(x => ({...x, id:teiId(x)})).filter((x, n, a) => (x.jibun || (!sute.has(x.id) && !dou.has(x.id))) && a.findIndex(y => y.id === x.id) === n); };
const teiZen = () => memo('tei', () => teiNokoru([...MZ.jibun, ...(TK.b.seiri || []).filter(seiYoi).map(x => x.bot ? {...x, t:x.tid || '', bot:{...x.bot, n:naS(x.bot.n), shiji:[x.k === 'hajime' ? SAGASU() : '', x.bot.shiji, MAMORU, x.k === 'matome' ? HIKITSUGU : ''].filter(Boolean).join('\n')}} : x)]));
/* 作ったあとに事情が変わった案は引っ込める: 対象のセッションが閉じた・始めるはずのタスクが済んだか、だれかが担当に付いた */
const seiYoi = x => { if (x.k === 'hajime') { const [g, i] = (x.tid || '').split('/'), t = haG(g).find(t => t.id === i); return !!t && naiT(t); } return x.ka.filter(aru).length >= ({matome:2, yuzuru:2}[x.k] || 1); };
/* teiSe = そのゴールの、セッションの案。teiG = ゴールの案も合わせた全部 */
const teiG = g => [...ganG(g), ...teiSe(g)], teiSe = g => { const h = new Set(hirakiG(g)); return teiZen().filter(x => x.g === g || x.ka.some(i => h.has(i) && SK_.get(i)?.g === g)); }, teiKa = i => teiZen().filter(x => x.ka.includes(i));
const teiOf = i => [...teiZen(), ...kuriL()].find(x => x.id === i);

/* 前 → 後の図 */
const chip = i => `<a class="mz-zc${hata(i) ? ' u1' : ''}" href="${kaiL(i)}" title="${esc(naK(i))}">${ai(moOf(i)[0], 14)}<span>${esc(naK(i))}</span></a>`;
const zu = x => `<div class="mz-zu"><div><small>いま</small>${x.ka.map(chip).join('')}</div>${IC.ya}<div><small>あと</small>${x.ato.map(a => `<div class="mz-za"><b>${bg(a.n)}</b>${a.yaku ? `<small>${anata(a.yaku)}</small>` : ''}${a.ka.length > 1 ? `<span>${a.ka.map(i => ai(moOf(i)[0], 13)).join('')}</span>` : ''}</div>`).join('')}</div></div>`;
/* 順番の案は、前後で変わる物が無いので、直す順に 1 列で並べる。どのセッションの直しかは、押すと会話が開く行で見せる */
const junL = x => `<h4 class="mz-jh">直す順番の案</h4><ol class="mz-jn">${x.ato.map((a, n) => `<li><i>${n + 1}</i><div><b>${bg(a.n.replace(/^\s*\d+\s*番目\s*[::]?\s*/, ''))}</b>${a.yaku ? `<small>${anata(a.yaku)}</small>` : ''}${a.ka.map(chip).join('')}</div></li>`).join('')}</ol>`;
/* 「番号: 理由」「番号は理由」と書いてある理由は、そのセッションの行に載せる。残り (riyuN) は、下に並べる。答える案で理由の無い行には、答えたあとにそのセッションがする事を載せる */
const toiQ = i => { const k = 's-' + i; return JUN.includes(k) && I[k]?.q || ''; }, riyuS = (x, i) => x.k === 'kime' && toiQ(i) ? '' : x.riyu.find(r => r.startsWith(i) && /^[::は]/.test(r.slice(i.length))) || '', riyuW = (x, i) => anata(riyuS(x, i).slice(i.length + 1).trim() || x.k === 'kime' && x.ato.find(a => a.ka.join() === i)?.yaku || '');
const riyuN = x => { const s = new Set(['kime', 'tojiru'].includes(x.k) ? x.ka.filter(aru).map(i => riyuS(x, i)) : []); return x.riyu.filter(r => !s.has(r)); };
/* 答えを待っているセッションと、その質問。押すと、答える画面が開く */
const toiL = x => `<ul class="mz-qs">${junS(x.ka).filter(aru).map(i => { const k = 's-' + i, q = toiQ(i), j = JUN.includes(k); return `<li><a href="#${j ? 'ban/' + k : 'seki/' + i}">${ai(moOf(i)[0], 16)}<span><b>${q ? hi(q) : riyuW(x, i) || '報告が届いた'}</b><small>${esc(naK(i))}${j ? '' : `　${hata(i) ? '稼働中' : 'いまは質問なし'}`}</small></span><span class="bt">${j ? '答える' : '開く'}</span></a></li>`; }).join('')}</ul>`;
/* 閉じてよさそうなセッション。押すと会話が開く。閉じるのは 1 本ずつで、5 秒の間は取り消せる */
const tojiL = x => `<p class="mz-sub">閉じても会話は消えず、ログから続きを始められる</p><ul class="mz-qs tj">${junS(x.ka).filter(aru).map(i => `<li><a href="#seki/${i}">${ai(moOf(i)[0], 16, hata(i) ? 1 : 0)}<span><b>${esc(naOf(i))}</b><small>${[hata(i) ? '稼働中' : '', saiW(i) || !riyuW(x, i) && !hata(i) ? `最後 ${dt(saigo(i))}` : '', riyuW(x, i)].filter(Boolean).join('　')}</small></span></a><button class="bt" data-mz="sekitoji" data-i="${i}">閉じる</button></li>`).join('')}</ul>`;

/* 頼んだセッションが最後に聞く質問と、答えたあとに起きる事 */
const atoW = x => `「要確認」に質問が 1 つ出る。答えると、頼んだセッションが${x.k === 'matome' ? `残りを引き受ける。いまの ${x.ka.length} 本は、あなたが閉じるまで残る` : `続きを進める。答えるまで、いまの ${x.ka.length} 本は変わらない`}`;
/* 押すと始まるセッション。モデルと指示の全文は、始める前に直せる */
const moB = x => MZ.mo[x.id] ||= (l => { const m = l.find(m => /sonnet/i.test(m[0])) || l[0]; return [m?.[0] || '', m?.[3].includes('high') ? 'high' : m?.[2] || '']; })(moL('Claude'));
const shijiB = x => MZ.shiji[x.id] ?? x.bot.shiji;
function hajimeHtml(x){
  const b = x.bot, [m, e] = moB(x), l = moL('Claude'), j = x.k === 'joochuu', mazu = ['matome', 'wake', 'yuzuru'].includes(x.k);
  return `<section class="mz-bo"><h4>${j ? 'この bot がする事' : mazu ? 'まず頼む事' : '頼む事'}</h4><p>${anata(b.yaku)}</p>
  <dl class="mz-dl"><dt>読む物</dt><dd>${b.yomu.map(bg).join('<br>')}</dd><dt>できる物</dt><dd>${anata(b.dasu)}</dd>${mazu ? `<dt>終わると</dt><dd>${atoW(x)}</dd>` : `<dt>終わる条件</dt><dd>${anata(b.owari)}</dd>`}${j ? `<dt>いつ頼んでいたか</dt><dd>${mei(x.kikkake)}</dd><dt>要らなくなる時</dt><dd>${mei(x.yametoki)}</dd>${x.kasanaru ? `<dt>重なる bot</dt><dd>${esc(x.kasanaru)}</dd>` : ''}<dt>次から</dt><dd>自動では動かない。毎回動かすなら、<a href="#bot">bot</a> で作る</dd>` : ''}</dl>
  <div class="mz-bm"><label><span class="vh">モデル</span><select data-mzmo="${x.id}">${opt(l.map(y => [y[0], y[1]]), m)}</select></label><label><span class="vh">effort</span><select data-mzef="${x.id}">${opt((l.find(y => y[0] === m)?.[3] || []).map(y => [y, y]), e)}</select></label></div>
  <details class="mz-sj"${MZ.ake.has('sj' + x.id) ? ' open' : ''} data-mzd="sj${x.id}"><summary>頼む文を見る・書き換える</summary><textarea class="hen" data-mzs="${x.id}" aria-label="頼む内容の全文" rows="12">${esc(shijiB(x))}</textarea></details></section>`;
}
/* 決めるボタン。塗りのボタンは、開いている案の 1 つだけ */
function teiBt(x){
  const b = (a, w, ic = '', c = '') => `<button class="bt ${c}" data-mz="${a}" data-i="${x.id}">${ic}${w}</button>`, a = x.ka.length ? junS(x.ka)[0] : '';
  const ue = ['kime', 'tojiru'].includes(x.k) ? '' : (MZ.hajime.has(x.id) ? `<button class="bt teib" disabled>${IC.wait}始めている</button>` : b('ugokasu', x.k === 'joochuu' ? 'いま 1 回だけ動かす' : '新しいセッションに頼む', IC.plus, 'teib')) + (a ? b('ima', `いまの「${esc(marume(naOf(a), 10))}」に頼む`, IC.talk) : '');
  return `${ue}${['joochuu', 'kime', 'tojiru'].includes(x.k) ? '' : b('naosase', '案の直し方を書く', IC.pen)}${b(x.jibun ? 'kesu' : 'yaranai', x.jibun ? '案を消す' : 'この案を見送る')}`;
}
/* 案 1 件。1 行目 = いま起きている事、2 行目 = 押すとする事。iu = 付いている指示の番号 */
const teiLi = x => { const on = MZ.bk === x.id; return `<li class="mz-te${on ? ' on' : ''}" data-n="${esc(x.n)}"><button class="mz-tt" data-mz="hiraku" data-i="${x.id}" data-f="mz-${x.id}" aria-expanded="${on}">${SYU[x.k].ic}<span><small>${syuW(x)}</small><b>${bg(x.n)}</b></span>${IC.mihari}</button>${on ? `<div class="mz-tn2"><p>${anata(x.mae)}</p>${x.k === 'yuzuru' ? junL(x) : ['matome', 'wake'].includes(x.k) ? zu(x) : x.k === 'kime' ? toiL(x) : x.k === 'tojiru' ? tojiL(x) : ''}${riyuN(x).length ? `<ul class="mz-rl">${riyuN(x).map(r => `<li>${anata(r)}</li>`).join('')}</ul>` : ''}${x.k === 'joochuu' ? `${yobiZu(x)}<ul class="mz-rl rei">${[...new Map(x.rei.map(r => [r.w, r])).values()].sort((a, b) => b.t - a.t).slice(0, 3).map(r => `<li>「${esc(marume(r.w, 44))}」<small>${dt(r.t)}</small></li>`).join('')}</ul>` : ''}${x.bot && x.k !== 'kime' && x.k !== 'tojiru' ? hajimeHtml(x) : ''}<div class="mz-bts">${teiBt(x)}</div></div>` : ''}</li>`; };

/* ---------- 案から始めたセッション。同じ指示で、もう一度始められる ---------- */
const sekiB = b => b.seki && (SK_.get(b.seki) || ss(b.seki)) ? b.seki : [...SK_.values()].find(z => z.t === b.n && z.h > b.t - 5)?.id || '';
const jB = b => { const i = sekiB(b); return b.mane ? ['mane', '検査用'] : !i ? imaS() - b.t < 90 ? ['ugo', '始めている'] : ['nai', '見つからない'] : hata(i) ? ['ugo', ''] : machi(i) ? ['you', '報告が届いた'] : ['zumi', '済み']; };
const hajiLi = b => { const i = sekiB(b), [j, w] = jB(b); return `<li class="mz-bl">${ai(i ? moOf(i)[0] : 'Claude', 18, j === 'ugo' ? 1 : 0)}<a href="${i ? kaiL(i) : '#goal/' + (b.kata === 'joochuu' ? 'botan' : b.g || 'bokan')}"><b>${esc(naS(b.n))}</b><small>${j === 'ugo' && i ? `<span data-seat="${i}">動き始めて <time data-kei></time></span>` : j === 'you' ? `<i class="iso">${IC.you}${w}</i><span>${dt(saigo(i))}</span><u>読む</u>` : `${w}　${dt(mi(b.t))}`}</small></a>${['you', 'zumi'].includes(j) ? `<button class="lk" data-mz="mouichido" data-i="${b.id}" title="同じ事を、新しいセッションに頼む"${MZ.hajime.has(b.id) ? ' disabled' : ''}>もう一度頼む</button>` : ''}</li>`; };
/* bot を作る案から始めた物は、bot の側だけに出す。整理の画面に混ぜない */
const hajimeTana = (g = '', bot = false) => { const l = BOTL().filter(b => (b.kata === 'joochuu') === bot && (!g || b.g === g)).slice(0, 12); return l.length ? `<section class="mz-ts"><h3>${bot ? '1 回動かした bot' : '案から始めたセッション'}<b>${l.length}</b></h3><ul>${l.map(hajiLi).join('')}</ul></section>` : ''; };

/* ---------- bot を作る案 (#goal/botan)。何度も頼んでいる事を、AI が 1 日 1 回数える。bot を作るのは #bot (bot/ga/)。ここは、12/28 までに 1 回だけ動かした物を見る所 ---------- */
const kuriAn = x => ({...x, k:'joochuu', t:x.n, n:x.n, ka:[], mae:x.r, riyu:[], bot:{n:x.n, yaku:x.yaku, yomu:x.yomu, dasu:x.dasu, owari:x.owari, shiji:`あなたは「${x.n}」。今回は試しに 1 回だけ動く。\nする事: ${x.yaku}\n読む物: ${x.yomu.join('、')}\nできる物: ${x.dasu}。${DASU('bot_tameshi')}_${x.n.replace(/\s/g, '')}/ に書く。\n1 回の終わりの条件: ${x.owari}\n持ち主が前に頼んだ文の例:\n${x.rei.slice(0, 4).map(r => `- ${r.w}`).join('\n')}\n${MAMORU}\n最後に、できた物の場所と、毎回動かすときに困りそうな事を短く書いて終わる。`}});
const kuriL = () => memo('kuri', () => teiNokoru((TK.b.kuri || []).map(kuriAn)));
/* 7 日の間に、何回頼んだか。1 本 = 1 日 */
const yobiR = x => x.rei.filter(r => Math.floor(NOW() / 1440) - Math.floor(r.t / 1440) < 7);
function yobiZu(x){ const n = Math.floor(NOW() / 1440), l = [6, 5, 4, 3, 2, 1, 0].map(d => [n - d, x.rei.filter(r => Math.floor(r.t / 1440) === n - d).length]), m = Math.max(...l.map(y => y[1]), 1); return `<div class="mz-yz" role="img" aria-label="${l.map(([d, c]) => `${dd(d * 1440 + 60)} ${c} 回`).join('、')}">${l.map(([d, c]) => `<span><b>${c || ''}</b><i style="height:${Math.round(c / m * 44)}px"></i><small>${wd(d * 1440 + 60)}</small></span>`).join('')}</div>`; }
const botanHtml = () => { const l = kuriL(); return `<div class="goal mz-botan"><header><h1>bot を作る案<b>${l.length || ''}</b></h1><p>この 7 日に何度も頼んだ事。ここでは 1 回だけ動かせる。毎回動かすなら、<a href="#bot">bot</a> で作る</p></header>${l.length ? `<ul>${l.map(teiLi).join('')}</ul>` : '<p class="nai">何度も頼んでいる事は、いまは無い</p>'}${hajimeTana('', true)}</div>`; };
