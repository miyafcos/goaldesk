/* 画面の共通部分と「要確認」。どの画面かは URL の # で決まる。
   #ban/番号  #goal/ゴール/成果物  #log  #log/hi/日/ゴール  #log/kai/ゴール  #log/kime/ゴール  #kaiwa/会話/時刻  #seki/席  #sagasu/言葉  #settei/分類/役目  #bot/bot の番号 (中身は bot/ga/) */
const S = {pins:[], ten:[], motto:{}, tab:{}, kotae:{}, shusei:false, nara:null};      // nara = 中身の横に並べている前提 {i:番号, n:名前}
const R = () => {
  const s = location.hash.slice(1) || 'ban';
  let h;
  try { h = decodeURIComponent(s); }
  catch { h = s.startsWith('settei/') ? 'settei' : 'ban'; }
  const [v, a, b, c] = h.split('/'); return v === 'sagasu' ? {v, a:h.slice(7)} : v === 'bot' ? {v, a:h.slice(4)} : v === 'settei' ? sttSaki(h) : /^(ban|ima|seki|goal|log|kaiwa)$/.test(v) && (IP || v !== 'ima') ? {v, a, b, c} : {v:'ban'}; };
const go = h => { const x = '#' + encodeURI(h); if (location.hash === x) draw(); else location.hash = x; };
const short = id => GN[id]?.mi || GN[id]?.name || 'そのほか';
/* 字が同じ所は触らない。開いている実物 (動画・HTML) と、読んでいる位置が、1 秒ごとの更新で戻らないように */
const irekae = (e, h) => { if (!e || e._h === h) return false; if (NOBI && tasuDake(e, h)) return 2; e.innerHTML = h; e._h = h; return true; };

/* ---------- 期日と、いつの物か ---------- */
const hiT = (mo, d) => Math.round((new Date(mo < 6 ? 2027 : 2026, mo - 1, d) / 1000 - BASE) / 60);
/* 期日を分にする。日だけなら、その日の終わり。「12/16 に届いた」は期日ではない */
const kigen = w => { const m = /(\d{1,2})\/(\d{1,2})(?:\([^)]*\))?(?: (\d{1,2}):(\d\d))?/.exec(w || ''); return m && !/届|から|前/.test(w) ? hiT(+m[1], +m[2]) + (m[3] ? +m[3] * 60 + +m[4] : 1439) : Infinity; };
const maekara = t => { const n = NOW() - t; return n < 1 ? 'いま' : n < 60 ? `${Math.floor(n)}分前` : n < 1440 ? `${Math.floor(n / 60)}時間前` : `${Math.floor(n / 1440)}日前`; };
const itsu = k => { const x = I[k]; if (!x) return ''; if (x.seki) return maekara(x.at); const t = kigen(x.when), h = /\d{1,2}:\d\d/.exec(x.when || ''), d = Math.floor(t / 1440) - Math.floor(NOW() / 1440);
  return t < Infinity ? (d === 0 ? '今日' : d === 1 ? '明日' : `${dd(t)}(${wd(t)})`) + (h ? ' ' + h[0] : '') : KUSARI[k]?.length ? maekara(KUSARI[k].at(-1)[1]) : ''; };
const isogu = k => !I[k].seki && kigen(I[k].when) <= HI0(NOW()) + 1440;

/* ---------- 上の帯 ---------- */
function drawBar(){ const v = R().v, log = ['log','kaiwa','sagasu'].includes(v);
  const bzKazu = $('#bzcount'); if (irekae($('#tabs'), `<a href="#ban"${v === 'ban' ? ' aria-current="page"' : ''} id="tban">${IC.you}要確認<b${JUN.length ? '' : ' class="zero"'}>${JUN.length}</b></a><a href="#goal"${v === 'goal' || karaIma() ? ' aria-current="page"' : ''}>${IC.goal}ゴール</a><a href="#bot" class="bz-tab"${v === 'bot' ? ' aria-current="page"' : ''}>${IC.bot}bot</a><a href="#log"${log ? ' aria-current="page"' : ''}>${IC.lognote}ログ</a><a href="#settei"${v === 'settei' ? ' aria-current="page"' : ''}>${IC.settei}設定</a>`)) $('#tabs .bz-tab').append(bzKazu); kazuKita(); }

/* ---------- 縮小の絵と言葉 ---------- */
const kaoOf = k => { const x = I[k]; if (x.seki) { const f = mieruJun(sekiN(x.seki)?.fs || [])[0], w = honRep(SK[x.seki]); return f && seika(f) ? ['f', ...f] : ['b', w || x.q || x.name]; } return kusariOf(k).findLast(e => e[0] === 'v')?.[3]; };
const kotoba = (w, sid, t, cls = '', pst = 0) => { const s = w ? esc(w) : pst ? `${pst} 行の貼り付け` : '選択肢か画像で答えた', i = `<q class="${w ? '' : 'pst'}">${s}</q><time>${dt(t)}</time>`; return SK[sid] ? `<a class="kt ${cls}" href="#kaiwa/${sid}/${Math.round(t)}">${i}</a>` : `<span class="kt ${cls}">${i}</span>`; };

/* ---------- 返事の字を、見出し・段落・箇条書き・表・枠に分けて組む ---------- */
/* ファイルは押すと開く。リンクは相手の名前だけを出す */
const linkNa = u => { const h = u.replace(/&amp;/g, '&').replace(/^https?:\/\//, '').split('/')[0].replace(/^www\./, ''); return {'mail.google.com':'Gmail', 'docs.google.com':'Google ドキュメント', 'drive.google.com':'Google ドライブ'}[h] || (h.endsWith('slack.com') ? 'Slack' : h); };
const bun1 = s => esc(s).replace(/`(⟦[^⟧]*⟧)`/g, '$1').replace(FL, '<button class="fl" data-fl="$1">$2</button>').replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, (a, w, u) => `<a class="lk" href="${u}" target="_blank" rel="noreferrer">${w}</a>`)
  .replace(/(^|[^"=>])(https?:\/\/[^\s<>「」『』（）()|"'、。*]+)/g, (a, p, u) => `${p}<a class="lk" href="${u}" target="_blank" rel="noreferrer">${linkNa(u)}を開く</a>`).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/\*\*|`/g, '').replace(/&lt;br ?\/?&gt;/g, '<br>');
function wakeru(t){
  const o = []; let waku = false, aki = true;
  for (const l of String(t).split('\n')) {
    const s = l.trim(), z = o.at(-1), tsu = aki ? null : z; let m; aki = !s;
    if (s.startsWith('```')) { waku = !waku; if (waku) o.push({k:'waku', l:[], n:0}); else aki = true; }
    else if (waku) { z.l.push(bun1(l)); z.n += s.length + 1; }
    else if (/^\|[\s:|-]+$/.test(s)) { if (tsu?.k === 'hyou' && !tsu.r.length) tsu.m = s.replace(/^\||\|$/g, '').split('|').map(x => /[^:]-*:$/.test(x.trim())); }
    else if (!s || /^(-{3,}|={3,}|\*{3,})$/.test(s)) continue;
    else if (m = /^>\s?(.*)/.exec(s)) { if (tsu?.k === 'waku') { tsu.l.push(bun1(m[1])); tsu.n += s.length; } else o.push({k:'waku', l:[bun1(m[1])], n:s.length}); }
    else if (s[0] === '|') { const c = s.replace(/⟦([0-9a-f]{10})\|/g, '⟦$1\u0001').replace(/^\||\|$/g, '').split('|').map(x => bun1(x.replace(/\u0001/g, '|').trim())); if (tsu?.k === 'hyou') { tsu.r.push(c); tsu.n += s.length; } else o.push({k:'hyou', h:c, r:[], n:s.length}); }
    else if (m = /^(?:[-*・•]|(\d{1,2})[.)])\s+(.*)/.exec(s)) o.push({k:'li', v:m[1], d:Math.min(3, l.search(/\S/) >> 1), h:bun1(m[2]), n:s.length});
    else if (m = /^#{1,6}\s+(.*)/.exec(s)) o.push({k:'mi', h:bun1(m[1]), n:s.length});
    else o.push({k:'p', h:bun1(s), n:s.length});
  }
  return o;
}
const nuki = h => h.replace(/<[^>]*>/g, ' ');
function hyouHtml(b){
  const w = b.h.length, c = i => b.m?.[i] ? ' class="n"' : '', ari = b.r.length > 0, cell = (r, x, i) => `<td${c(i)}${ari ? ` data-h="${nuki(x)}"` : ''}><div>${(i === w - 1 ? r.slice(i).join('｜') : r[i]) ?? ''}</div></td>`;
  return `<table>${ari ? `<thead><tr>${b.h.map((x, i) => `<th scope="col"${c(i)}><div>${x}</div></th>`).join('')}</tr></thead>` : ''}<tbody>${(ari ? b.r : [b.h]).map(r => `<tr>${b.h.map((x, i) => cell(r, x, i)).join('')}</tr>`).join('')}</tbody></table>`;
}
function kumuB(o){
  let h = '', g = ''; const tj = t => { if (t === g) return; if (g) h += `</${g.slice(0, 2)}>`; if (t) h += `<${t.slice(0, 2)}${t[2] > 0 ? ` class="d${t[2]}"` : ''}>`; g = t; };
  for (const b of o) { tj(b.k === 'li' ? (b.v ? 'ol' : 'ul') + b.d : '');
    h += b.k === 'li' ? `<li${b.v ? ` value="${b.v}"` : ''}>${b.h}</li>` : b.k === 'mi' ? `<p class="anmi"><b>${b.h}</b></p>` : b.k === 'waku' ? `<div class="waku">${b.l.join('\n').trim()}</div>` : b.k === 'hyou' ? hyouHtml(b) : `<p>${b.h}</p>`; }
  tj(''); return h;
}
/* 長い返事は、区切りのよい所まで出して、残りは「続きを読む」で開く。zen なら初めから全部出す */
function kumu(t, zen, m){
  const o = wakeru(t), M = m || (IP ? 360 : 640); let n = 0, k = 0; while (k < o.length && n < M) n += o[k++].n; while (k > 1 && o[k - 1].k === 'mi') k--;
  return zen || o.slice(k).reduce((s, b) => s + b.n, 0) < M * .4 ? kumuB(o) : `${kumuB(o.slice(0, k))}<details class="yomato"><summary>続きを読む</summary>${kumuB(o.slice(k))}</details>`;
}
/* 引き継ぎをすすめる決まり文句は、どの報告にも付くので外す */
const honbun = w => String(w || '').replace(/^\s*『?区切りのよい所で[^\n]*\n+/, '');

/* ---------- 要確認: 左の一覧 ---------- */
/* その件を受け持つセッション。題の頭に会社のアイコン、下の行にモデルと effort を出す */
const uke = k => { const i = I[k].seki || kaiwaOf(k); return SK_.get(i) || SK[i]; };
const ukeAi = k => { const z = uke(k); return z ? ai(z.ai, 15) : ''; }, ukeMo = k => { const z = uke(k); return z ? `<span class="mo">${esc(z.mo || z.ai)}${z.ef ? ' ' + esc(z.ef) : ''}</span>` : ''; };
const KUMI = [['許可するか決める', shouS], ['質問に答える', k => I[k].seki && !['hou', 'kire'].includes(I[k].st0)], ['続けるか決める', k => I[k].st0 === 'kire'], ['報告を読む', k => I[k].seki], ['今日までに済ませる', isogu], ['あとで済ませる', () => true]];
const blRow = k => `<li class="ke j-you${k === MOTO && k !== cur() ? ' moto' : ''}"><a href="#ban/${k}" data-f="r-${k}"${k === cur() ? ' aria-current="true"' : k === MOTO ? ' title="直前に見ていた件"' : ''}><span class="eb">${chibi(kaoOf(k) || ['b', I[k].name])}${ukeAi(k)}</span><span class="na">${mei(I[k].name)}</span><small class="ma">${ukeMo(k)}<span>${esc(short(I[k].g))}</span><time data-itsu="${k}"${isogu(k) ? ' class="iso"' : ''}></time></small></a></li>`;
const retsuHtml = () => { const u = new Set(); return KUMI.map(([w, f]) => { const l = JUN.filter(k => !u.has(k) && f(k)); l.forEach(k => u.add(k)); return l.length ? `<section class="on"><h2><span>${w}</span><b>${l.length}</b></h2><ul>${l.map(blRow).join('')}</ul></section>` : ''; }).join(''); };
/* 「要確認」が 0 件のときの画面 */
const karaHtml = () => { const h = IP ? 'h2' : 'h1'; return `<div class="kara haj"><${h}>確認するものは、いまは無い</${h}><p>${SE.length ? `${IP ? '' : '左で'}「${esc(SE[0].t)}」${SE.length > 1 ? `など ${SE.length} つ` : ''}が動いている。${IP ? '<br>' : ''}終わると、ここに出る。` : '下の欄に頼むことを書くと、新しいセッションが始まる。'}</p></div>`; };

/* ---------- 要確認: 中央。実物か、報告の文 ---------- */
const dareHtml = z => `<span class="dare">${ai(z.ai)}${esc(z.mo || z.ai)}${z.ef ? `<span>effort ${esc(z.ef)}</span>` : ''}</span>`;
/* 見る物の並び [['f', 番号, 名前], ['b']]。b = 報告の文 */
const miru = k => { const x = I[k], z0 = x.seki && SK_.get(x.seki); if (z0?.st === 'kaku') return [...(SHOU[x.seki]?.c ? [['c', x.seki]] : []), ['t', x.seki]]; if (x.ima && z0 && (ugoki(z0) || !houkoku(k))) return [['s', x.seki], ...mieruJun((z0.sa || []).map(f => [f[0], f[1]])).filter(f => seika(f) || BUNSHO.test(f[1])).slice(0, IP ? 3 : 6).map(f => ['f', ...f]), ...(kaiwaAru(k) ? [['b']] : [])]; if (x.seki) { const l = mieruJun(sekiN(x.seki)?.fs || []).slice(0, 7), a = l.map(f => ['f', ...f]); return a.length && seika(l[0]) ? [...a, ['b']] : [['b'], ...a]; }
  const v = kusariOf(k).findLast(e => e[0] === 'v'), w = houkoku(k), f = v?.[3], hoka = mieruJun(fairuOf(w)).filter(y => y[0] !== f?.[1]).slice(0, 5).map(y => ['f', ...y]); return [...(f && f[0] !== 'b' ? [f] : []), ...(w || kaiwaAru(k) ? [['b']] : f?.[0] === 'b' ? [f] : []), ...hoka]; };
/* その物の、いちばん新しい報告の全文。版と同じ時刻の報告が無ければ、前後の報告のうち、いちばん詳しい物 */
const houkoku = k => { const x = I[k]; if (x.seki) return honbun(honRep(SK[x.seki])); const c = kusariOf(k), v = c.findLast(e => e[0] === 'v'), s = v && SK[v[4]]; if (!s) return ''; const n = s.rep.filter(y => Math.abs(y[0] - v[1]) < 1.6), l = n.length ? n : s.rep.filter(y => y[0] > v[1] - 6 && y[0] < v[1] + 20), r = l.filter(y => !y[2]).reduce((a, y) => !a || y[1].length > a[1].length ? y : a, null); return r ? honbun(r[1]) : ''; };
/* 画面に出すファイルの名前。文は、頭の _ と .md を落とす */
const naDe = n => /\.(md|txt)$/i.test(n) ? n.replace(/^_+/, '').replace(/\.(md|txt)$/i, '') : n;
const tabNa = f => f[0] === 's' ? 'いま' : f[0] === 'b' ? '会話' : f[0] === 't' ? 'ターミナル' : f[0] === 'c' ? shouTab(f[1]) : f[0] === 'f' ? naDe(f[2]) : '画像';
/* 見る物の並びと、いま見ている番目。見ている物は、番号でなく中身で覚える。
   読んでいる間に新しい報告が届いて並びが変わっても、見ている物はそのまま残し (前の)、届いた物に印を付ける (新しい)。離れている間は、新しい物へ進める */
const tabId = (k, f) => f[0] === 'b' ? 'b' : f[0] + (f[1] || '');
/* 会話から開いた物は、同じ件を見ている間だけタブの右端に残す */
let tabTsuika = [];
function tabHiraku(i, na){
  const k = cur(); if (!I[k]) return false;
  const l = miruN(k)[0]; let n = l.findIndex(f => f[0] === 'f' && f[1] === i);
  if (n < 0) {
    if (IP) return false;
    tabTsuika.push(['f', i, na]); if (tabTsuika.length > 4) tabTsuika.shift();
    n = miruN(k)[0].findIndex(f => f[0] === 'f' && f[1] === i);
  }
  tabEra(k, n); draw(1); return true;
}
const miruN = k => {
  const l = kwJun(miru(k), k), hon = l.length;
  if (k === cur()) for (const f of tabTsuika) if (!l.some(x => x[0] === 'f' && x[1] === f[1])) l.push(f);
  const kw = R().v === 'kaiwa' ? l.findIndex(f => f[0] === 'b') : -1; if (kw >= 0) l.haji = kw; const id = l.map(f => tabId(k, f)), t = S.tab[k]; if (!l.length) return [l, 0, []];
  let n = t ? id.indexOf(t.i) : l.haji; const susumu = !!t && (!(miteru(k) || okuK(k)) || t.f[0] === 's' || (n < 0 && t.f[0] === 'c')) && (n < 0 || (!t.era && !t.s.has(id[l.haji]))); if (susumu) n = l.haji;
  const hk = houkoku(k), m = id.map((i, j) => j < hon && t && !susumu && (!t.s.has(i) || (i === 'b' && t.i !== 'b' && t.hk !== hk)) ? '新しい' : ''); if (n < 0) { n = l.push(t.f) - 1; m.push('前の'); }
  if (REPOK && (!t || susumu)) S.tab[k] = {i:id[n], f:l[n], s:new Set(id), hk};
  return [l, n, m];
};
const tabEra = (k, n) => { const l = miruN(k)[0], f = l[n]; if (f) S.tab[k] = {i:tabId(k, f), f, s:new Set(l.map(x => tabId(k, x))), era:1, hk:houkoku(k)}; };
const mieruHtml = (k, f) => f[0] === 'c' ? shouNaka(f[1]) : f[0] === 's' ? imaNaka(SK_.get(f[1])) : f[0] === 't' ? `<div class="tan" data-tan="${f[1]}" tabindex="0" aria-label="ターミナル。キーボードの矢印・Enter・Esc・数字は、そのままセッションに送られる"><p class="nai">ターミナルを読み込んでいる</p></div>` : f[0] === 'f' ? fvWaku(f[1], f[2]) : f[0] === 'g' ? fvTane('g' + f[1], `<div class="pg" data-pin data-img="g${f[1]}"><img src="g/${f[1]}.jpg" alt=""></div>`) : f[0] === 'ok' ? `<p class="nai">済んでいる</p>` : kaiwaAru(k) ? kaiwaNaka(k) : f[1] ? `<div class="an yomu">${osMd(kumu(f[1], 1))}</div>` : REPOK || houkoku(k) ? `<div class="an yomu">${osMd(kumu(houkoku(k), 1)) || `<p class="nai">${SK_.get(I[k].seki)?.yomenai ? yomenaiN(SK_.get(I[k].seki)) : '報告の文が無い'}</p>`}</div>` : '<p class="nai">報告を読み込んでいる</p>';
const tabsHtml = (k, l, n, m) => l.length < 2 ? '' : `<div class="ftab" role="tablist" aria-label="見る物">${l.map((f, i) => `<button role="tab" aria-selected="${i === n}" data-tab="${k}:${i}" data-f="tab-${i}" title="${esc(f[0] === 'f' ? f[2] : tabNa(f))}">${m[i] || f[0] === 'f' ? `<i>${m[i] ? `<b>${m[i]}</b> ` : ''}${f[0] === 'f' ? shu(f[2]) : ''}</i>` : ''}<span>${esc(tabNa(f))}</span></button>`).join('')}</div>`;
/* その件で決めること。決める欄の見出しと同じ文 */
const owariN = z => z.yomenai ? '動きが止まった' : z.mita ? '読み終えた報告' : '報告が届いた';
const toiOf = k => { const x = I[k], z = x.seki && sekiN(x.seki); if (x.mata) return 'このセッションは、また動き出した'; if (z) return z.st === 'toi' ? z.toi.q[0].q : ['kire', 'kaku'].includes(z.st) || (z.st === 'mon' && z.q) ? zi(z.q) : owariN(z); return x.steps.find(s => s[0] === 'you')?.[1] || kusariOf(k).findLast(e => e[0] === 'v')?.[2] || x.name; };
function monoHtml(k){
  const x = I[k], [l, n, m] = miruN(k), z = x.seki ? sekiN(x.seki) : SK_.get(kaiwaOf(k)), i = x.seki || kaiwaOf(k), mada = !REPOK && !x.seki && SK[i] && !SK[i].rep.length, v = x.seki || mada ? null : kusariOf(k).findLast(e => e[0] === 'v'),   // mada = 席の返事が、まだ届いていない。前の版を、いまの版のように見せない
    g = GN[x.g]?.log ? '' : `<a href="#goal/${x.g}${x.seki ? '' : '/' + k}">${mei(short(x.g))}</a>`;
  /* 実物は、赤いペンも操作の行 (fvBar) に入っている。会話などは、タブの行の右端に置く。タブが無ければ、題の下の行に置く */
  const tab = mada ? '' : tabsHtml(k, l, n, m), pen = mada || !l.length || ['f', 'g'].includes(l[n][0]) ? '' : penHtml();
  return `<div class="ue">${IP ? '' : karaL() || xkOyaL(i)}<header><h1>${mei(x.name)}</h1><p>${R().v === 'goal' ? '' : (g || `<span>${esc(short(x.g))}</span>`) + (x.seki && !mitei(x.seki) ? `<button class="lk kaeg" data-kaeg="${x.seki}" aria-expanded="${S.kaeg === x.seki}">変える</button>` : '')}${v ? `<span>${hanKazu(k)} 版</span>` : ''}${z || SK[x.seki] ? dareHtml(z || SK[x.seki]) : ''}${x.ima && sagyou(z) ? `<span>動き始めて <b data-kei="${z.id}"></b></span>` : x.seki || v ? `<time>${dt(x.seki ? x.at : v[1])}</time>` : ''}${z ? sotoHtml(z) : ''}${z && !z.utsu && !z.toji ? `<button class="lk" data-act="tanmatsu" data-tm="${i}">ターミナルを見る</button>` : ''}${tab ? '' : pen}</p></header>${IP && JUN.includes(k) && !['報告が届いた', '読み終えた報告'].includes(toiOf(k)) ? (w => `<button class="toi1${w.length > 60 ? ' nagai' : ''}" data-act="toizen"><b>${(w.length > 60 ? esc : hi)(w)}</b></button>`)(toiOf(k)) : ''}${x.seki ? teiHtml(i) : ''}${tab && pen ? `<div class="gyou">${tab}${pen}</div>` : tab}</div><div class="naka" id="naka" data-k="${k}">${mada ? '<p class="nai">報告を読み込んでいる</p>' : l.length ? mieruHtml(k, l[n]) : `<p class="nai">まだ作り始めていない</p>`}</div>`;
}

/* ---------- 要確認: 右。決める ---------- */
/* 報告が「「〜」と言ってほしい」と頼んでいる言葉。押すと下の欄に入る (送るのは、欄を見て自分で押したとき) */
const iikata = t => { const r = [], ireru = w => { w = w.trim(); if (w && !r.includes(w)) r.push(w); };
  for (const m of String(t).matchAll(/```[^\n]*\n([\s\S]*?)```/g)) { const l = zi(m[1]).split('\n').map(x => x.trim()).filter(Boolean); if (l.length <= 6 && l.every(x => x.length <= 44 && /(して|送って|出して|上げて|進めて|載せて|入れて)[。]?$/.test(x))) ireru(l.join('\n')); }
  for (const s of zi(t).split(/[。\n]/)) for (const m of s.matchAll(/「([^」]{2,60})」\s*(?:の一言|とだけ|のように|と|で)?\s*(?:番号で)?(言|書|答|返|伝|足り|送って)[^「」]*/g)) if (/ほしい|ください|もらえ|くれれば|足り|出す|出せる|進める|始める/.test(m[0])) { [...s.slice(0, m.index).matchAll(/「([^」]{2,60})」(?=\s*(?:[、,]|か|または|と、))/g)].forEach(x => { if (/(?:て|で|OK|いい|する|行く)$/.test(x[1])) ireru(x[1]); }); ireru(m[1]); } return r.slice(0, 5); };
const iiHtml = l => l.length ? `<div class="ii"><small>答えの候補。押すと下の欄に入る</small>${l.map(w => `<button class="bt" data-ii="${esc(w)}">${esc(w)}</button>`).join('')}</div>` : '';
/* ---------- 質問への答えの候補 ----------
   質問の言い方から、ボタンにする言葉を作る (AI は呼ばない)。返すのは [[送る言葉, 塗る=1], …]。自由に答える質問 (「どこですか」など) は空。 */
const KTOSU = /推奨|おすすめ|お勧め|推し(?!て)/, KTATO = 'いまはやめておく', KTKIKU = '先に詳しく教えて';
/* 選択肢の言葉を、ボタンに入る長さにする。かっこの補足と、2 文目からは落とす */
const ktMijika = w => { let s = w.replace(/[（(][^（）()]*[）)]/g, '').replace(/^[\s、。・:：.．|]+/, '').split(/[。|→]|　|: |：/)[0].replace(/\s+/g, ' ').replace(/(?:、|で(?:よい|いい)(?:です)?|に(?:する|します|して)?|と|か|を)?か?[、\s]*$/, '').trim(); return s.length > 70 ? s.split('、')[0] : s; };
/* 「A 〜」「案 1」「ア 〜」「①〜」の印。種類ごとに、続いた並びだけを使う */
const KTIN = ['A-F', 'Ａ-Ｆ', 'ア-オ', '①-⑥', '1-6'], ktTsuzuku = (a, b) => b - a === 1 || (a >= 0x30a2 && a <= 0x30a8 && b - a === 2);
const ktRetsu = l => { const u = l.filter((x, n) => l.findIndex(y => y.k === x.k) === n); return u.length > 1 && u.length < 7 && /[AＡア①1]/.test(u[0].k) && u.every((x, n) => !n || ktTsuzuku(u[n - 1].k.codePointAt(0), x.k.codePointAt(0))) ? u : []; };
/* 印のうしろの説明。「A (〜・おすすめ)」のように、かっこにだけ書いてあれば、その中を使う */
const ktSetsu = t => { const m = /^\s*[（(]([^（）()]*)[）)]\s*(?:と|の|か|や|、|・|に|で)*\s*$/.exec(t), w = m ? m[1].split(/[。]|[、・]\s*(?=おすすめ|推奨|推し)/)[0] : t; return KTOSU.test(w) && w.length < 8 ? '' : ktMijika(w.replace(/(?:^[\sと、・]+|[\sの、・]+$)/g, '')); };
/* 質問の文の中の「A 〜か、B 〜か」。中身の無い「A・B のどちら」は、印だけを返す */
function ktNarabi(q){
  for (const c of KTIN) { const u = ktRetsu([...q.matchAll(new RegExp(`(^|[\\s、。「:：(（・]|か、?|は|と)(案 ?)?([${c}])( ?案)?(?=[\\s　.．:：)）は（(・、]|案|の?(?:どちら|どれ|どっち)|と)`, 'g'))].map(m => ({s:m.index + m[1].length, i:m.index + m[0].length, n:(m[2] || '') + m[3] + (m[4] || ''), k:m[3], an:!!(m[2] || m[4])}))); if (!u.length || (c === '1-6' && !u.every(x => x.an || /^\s*(?:[（(・、]|の?ど[れち]|と)/.test(q.slice(x.i))))) continue;
    return u.map((x, n) => { const t = q.slice(x.i, u[n + 1]?.s ?? q.length).replace(/(?:か)?[、,]?\s*(?:の)?(?:どちら|どっち|どれ)[\s\S]*$/, ''), w = ktSetsu(t); return [`${x.n}${w && !KTOSU.test(w) ? ' ' + w : ''}`, KTOSU.test(t) ? 1 : 0, x.k]; }); }
  return [];
}
/* 報告の終わりの方に、箇条書きか表で並んだ「A 〜」。q に印が書いてあれば、その印だけ */
function ktHyou(t, q){
  const l = t.split('\n').map(x => x.trim()).filter(Boolean).slice(-30);
  for (const c of KTIN) { const r = l.map(x => new RegExp(`^(?:[-・*|#\\s]*)(案 ?)?([${c}])( ?案)?(?=[\\s　.．:：)）|*（(])[\\s　.．:：)）|*]*(.+)$`).exec(x)).filter(Boolean).map(m => ({k:m[2], an:!!(m[1] || m[3]), w:[`${m[1] || ''}${m[2]}${m[3] || ''} ${ktMijika(m[4].replace(/^[（(](?:推奨|おすすめ)[^）)]*[）)]\s*/, ''))}`.trim(), KTOSU.test(m[4]) ? 1 : 0, m[2]]})), i = r.findLastIndex(x => /[AＡア①1]/.test(x.k)), u = i < 0 ? [] : ktRetsu(r.slice(i)); if (u.length && (c !== '1-6' || u.every(x => x.an) || /番号|[1-6１-６] ?[〜~・] ?[1-6１-６]/.test(q))) return u.map(x => x.w); }
  return [];
}
/* 文の終わりの動詞を、頼む形にする。「本番に入れていい」「入れますか」「入れる？」→「入れて」。取り出せなければ空 */
const KTKN = '[しりきいちみびぎじけえせてねべめれげ]', KTDOU = `((?:[一-龠々]${KTKN}?に(?=行)|(?:[一-龠々]+${KTKN}){0,2})(?:[一-龠々]+|[ァ-ヶー]+|[A-Za-z]+)[ぁ-ん]{0,3}?)`;
const ktKezu = (q, w) => { const i = q.lastIndexOf(w); return (/[\d０-９]\s*$/.test(q.slice(0, i)) ? w.replace(/^[行本件日枚個回月年点冊席人通つ](?=[一-龠])/, '') : w).replace(/^(?:一度|今回|今|全部|毎回|両方|全件|順次)(?=[一-龠])/, ''); };
function ktShite(q){
  let m; const k = w => ktKezu(q, w); if (/(?:もら|いただ|くれ|くださ)[^、。]{0,5}$/.test(q) || /さんで$|です$/.test(q)) return ''; if (/(?:^|[までをに、\s])や(?:ります|る)$/.test(q)) return 'やって'; if (m = /(足り|借り)(?:ます|る)$/.exec(q)) return m[1] + 'て';
  if (m = new RegExp(KTDOU + '(て|んで|いで)$').exec(q)) return k(m[1] + m[2]);
  q = q.replace(/(て|で)(?:み|おき)(?:ます|ましょう)$|(て|で)(?:みる|おく|おこう|みよう)$/, '$1$2'); if (m = new RegExp(KTDOU + '(て|んで)$').exec(q)) return k(m[1] + m[2]);
  if (m = new RegExp(KTDOU + '(?:ます|ましょう)$').exec(q)) { const w = m[1], c = w.at(-1), h = w.slice(0, -1); return k(/[しえけせてねべめれげじ見]/.test(c) ? w + 'て' : /[りいち]/.test(c) ? h + 'って' : c === 'き' ? h + (h.endsWith('行') ? 'って' : 'いて') : c === 'ぎ' ? h + 'いで' : /[みびに]/.test(c) ? h + 'んで' : ''); }
  q = q.replace(/しよう$/, 'する').replace(/([えけせてねべめれげじ見])よう$/, '$1る').replace(/そう$/, 'す').replace(/ろう$/, 'る').replace(/こう$/, 'く').replace(/もう$/, 'む');
  if (m = new RegExp(KTDOU + '([るすくぐむぶぬつう])$').exec(q)) { const h = m[1], c = m[2]; return k(c === 'す' ? h + 'して' : c === 'る' ? h.endsWith('す') ? h.slice(0, -1) + 'して' : /[えけせてねべめれげじ見]$/.test(h) ? h + 'て' : h + 'って' : c === 'く' ? h + (h.endsWith('行') ? 'って' : 'いて') : c === 'ぐ' ? h + 'いで' : /[むぶぬ]/.test(c) ? h + 'んで' : h + 'って'); }
  return '';
}
/* 「〜しますか、それとも〜」の片方を、短い頼みの形にする */
const ktKata = w => { const s = w.replace(/[（(][^（）()]*[）)]/g, '').replace(/^.*[^\d][:：]\s/, '').replace(/、(?=で(?:よい|いい))/, '').replace(/[？?\s]+$/, '').replace(/、$/, '').replace(/か$/, '').split(/[、。]/).at(-1).trim().replace(/^(?:\d\. ?)/, ''), t = s.replace(/も?(?:いい|よい|良い)(?:です)?$/, ''), v = ktShite(t); return ktMijika(v && !/に(?:します|する)$/.test(t) ? t.slice(0, Math.max(0, t.lastIndexOf(v[0]))) + v : t.replace(/です$/, '')); };
function kotaeKoho(q, rep){
  q = zi(q).replace(/^\s*(?:[-・]|\d+\.)\s*/, '').trim(); rep = zi(rep); if (!q) return [];
  const r = [], ire = (w, o) => { w = String(w || '').trim(); if (w && r.length < 6 && !r.some(x => x[0] === w)) r.push([w, o ? 1 : 0]); }, ato = () => { ire(KTATO); ire(KTKIKU); return r; }, hai = w => { ire(w ? `はい、${w}` : 'はい、それで', 1); return ato(); };
  const q1 = q.replace(/[（(][^（）()]*[）)]/g, '').replace(/[\s？?。]+$/, ''); let m;
  if (/(?:^|[、？?\s])(?:いらない|要らない|不要|いりません|要りません)か?$/.test(q1) && !/どれ|どちら/.test(q1) || /(?:今回|[はも、])いる$/.test(q1)) return [['いる', 0], ['いらない', 0]];
  if (/それとも/.test(q)) { const [a, b] = q.split(/[、。\s]*それとも、?/); if (a && b && !/何|どこ|誰|いつ(?!も)/.test(b)) { ire(ktKata(a), KTOSU.test(a)); ire(ktKata(b), KTOSU.test(b)); if (r.length > 1) { ire(KTKIKU); return r; } r.length = 0; } }
  if (/(?:どちら|どっち|どれ|どの案)(?!も|も?どれも)[^、。？?「」]{0,18}$/.test(q1) && !/(?:いい|よい|良い)(?:です)?か?$|どれか|どちらか|のこと|指して|くれれば/.test(q1)) {
    let l = ktNarabi(q); if (l.length && l.every(x => x[0].length < 5)) { const h = ktHyou(rep, q); if (h.length === l.length) l = h.map((x, n) => [x[0], x[1] || l[n][1]]); }
    if (!l.length) { const k = [...q.matchAll(/「([^「」]{1,36})」/g)].map(y => y[1]); if (k.length > 1 && k.length < 6 && /」[^「」]{0,4}の?(?:うち|中)?[^「」]{0,4}(?:どれ|どちら)/.test(q)) l = k.map(w => [w, 0]); }
    if (!l.length && (m = /^(.*?)(?:の|、)?(?:うち)?(?:どちら|どっち|どれ)[^、。]*$/.exec(q.replace(/[（(][^（）()]*[）)]/g, y => KTOSU.test(y) ? '★' : '')))) { const s = m[1].replace(/^.*(?:は|なら|を)、/, '').replace(/^.*?[^、・]は (?=.+と)/, ''), k = (/[、]/.test(s) ? s.split(/、(?:か、)?/) : /・/.test(s) ? s.split('・') : s.split(/(?<![ごこもあひ])と、?/)).map(x => x.trim()).filter(Boolean); if (k.length > 1 && k.length < 6 && k.every(x => x.length < 40 && !/^(?:この|その|上の) ?\d/.test(x))) l = k.map((w, n) => n || !/は/.test(w) || k.some((y, j) => j && /は/.test(y)) ? w : w.replace(/^.*は\s*(?=.)/, '')).map(w => [ktMijika(w.replace(/★/g, '')), w.includes('★') ? 1 : 0]).filter(x => x[0]); }
    if (l.length < 2) l = ktHyou(rep, q); if (l.length < 2 && (m = /([A-FＡ-Ｆ])\s*[〜~]\s*([A-FＡ-Ｆ])/.exec(q))) { l = []; for (let c = m[1].codePointAt(0); c <= m[2].codePointAt(0) && l.length < 6; c++) l.push([String.fromCodePoint(c), 0]); }
    if (l.length > 1) { l.forEach(x => ire(x[0], x[1])); ire(KTKIKU); return r; }
    if (KTOSU.test(rep)) { ire('おすすめで進めて', 1); ire('違いを詳しく教えて'); } return r;
  }
  /* 「「送って」と言ってほしい」 */
  if (m = /((?:「[^「」]{1,60}」(?:、|か、?|または|や|・|\s)*)+)(?:の一言|とだけ|のように|と|で)?\s*(?:番号で)?(?:言って|書いて|答えて|返して)[^「」]*$/.exec(q)) { const k = [...m[1].matchAll(/「([^「」]{1,60})」/g)].map(y => y[1]), mae = [...q.slice(0, m.index).matchAll(/「([^「」]{2,30}[てで])」(?=、)/g)].map(y => y[1]); [...mae, ...k].slice(0, 4).forEach((w, n, a) => ire(w, a.length === 1)); return ato(); }
  if (m = /^([\s\S]*?(?:て|で))(?:も)?(?:よければ|良ければ|いいなら|よいなら|よいか)、?[^、]{0,14}(?:言って|教えて|知らせて|決めて|答えて)/.exec(q1)) { const w = ktShite(m[1]); if (w) return hai(w); }
  if (m = /^([\s\S]*?)(?:なら|ときは|場合は|とき)、?(?:そう)?(?:言って|教えて|知らせて)[^、]{0,6}$/.exec(q1)) { const w = ktShite(m[1]); if (w && !/違|困|おかし|足り|無|ない/.test(m[1].slice(-8))) return hai(w); }
  if (!/[？?]\s*$/.test(q)) return [];
  if (/(?:何|なに|いつ|どこ|誰|だれ|いくつ|いくら|なぜ|どう|どの|どんな)[^、。]{0,28}$/.test(q1) && !/どうか|(?:いい|よい|良い)(?:です)?か?$/.test(q1)) return [];
  if (m = /^([\s\S]*?)も?(?:いい|よい|良い|よろしい|大丈夫|構わない|かまわない|OK)(?:です|でしょう)?か?ね?$/.exec(q1)) { const w = ktShite(m[1]); return hai(w || (/(?:して|らって)$/.test(m[1]) ? '進めて' : '')); }
  if (/(?:もらえ|いただけ|くれ|ください)(?:ます|る|ません)か?$/.test(q1)) return [['はい、やっておく', 1], ['いまはできない', 0], [KTKIKU, 0]];
  if (/(?:あります|ある)か?$/.test(q1)) return [['ある', 0], ['ない', 0]];
  if (/(?:[てで]い(?:ます|る)|[っしんれい]てる|ました|でした|った|いた|した|です|ません|ない|の|いる|います)か?$/.test(q1)) return [['はい', 0], ['いいえ', 0], [KTKIKU, 0]];
  if (/(?:ます|ましょう|よう|そう|こう|ろう|もう)か$|[るすくぐむぶつう]$/.test(q1)) { const w = /[^く]に(?:する|しますか|しましょうか|しようか)$/.test(q1) ? '' : ktShite(q1.replace(/か$/, '')); return hai(w); }
  return [];
}
/* 報告の終わりに質問がいくつもあれば、どの質問への答えかを添えて送る */
const ktIkutsu = rep => zi(rep).replace(/```[\s\S]*?```/g, '').split('\n').map(x => x.trim()).filter(Boolean).slice(-12).filter(x => /[？?][）)」*]*$/.test(x)).length;
/* いまの件の、答えのボタン [[言葉, 塗る, 選択肢の番号], …]。k = 「要確認」の番号。選択肢つきの質問は、その選択肢をそのまま並べる */
const KTL = new Map();
function kotaeL(k){
  const z = sekiN(I[k]?.seki); if (!z || z.yomu || I[k].mata || z.mita || !JUN.includes(k)) return [];
  if (z.st === 'toi') { const q = z.toi.q; return q.length === 1 && !q[0].m ? q[0].o.map(([w], i) => [osuN(w), osuN(w) !== w ? 1 : 0, `0:${i + 1}`]) : []; }
  if (z.st !== 'mon' || !z.q) return []; const h = houkoku(k), key = `${z.at}|${h.length}|${z.q}`, m = KTL.get(z.id); if (m?.[0] === key) return m[1]; const l = kotaeKoho(z.q, h); KTL.set(z.id, [key, l]); return l;
}
const ktAttr = (x, i) => x[2] ? `data-ko="${x[2]}"` : `data-kotae="${i}" data-kok="${esc(x[0])}"`;
/* 決める欄に出す分。選択肢つきの質問は toiHtml が出す */
const ktHtml = k => { const l = kotaeL(k); return l.length ? `<div class="opts">${l.map((x, i) => `<button class="op${x[1] ? ' fill' : ''}${[KTATO, KTKIKU].includes(x[0]) ? ' op-s' : ''}" ${ktAttr(x, i)}><b>${esc(x[0])}</b></button>`).join('')}</div>` : ''; };
/* 押したら、その言葉をそのまま送る。書く欄の書きかけには触らない */
function ktOsu(b){
  const k = cur(), z = sekiN(I[k]?.seki), w = kotaeL(k)[+b.dataset.kotae]?.[0]; if (!w || w !== b.dataset.kok) { kawattaN(); return; }
  const o = ktIkutsu(houkoku(k)) > 1 ? `「${zi(z.q)}」の答え: ${w}` : w; todokeru(sekiMuki(z.id, k), ...okuriSaki(z, o), w, null);
}
/* 答えの送り先。閉じた会話には、続きを始めて渡す */
const okuriSaki = (z, w) => z.toji ? ['api/tanomu', {w, tsuzuki:z.id, n:z.t}] : ['api/okuru', {s:z.id, w}];
/* 質問ごとの、選んでいる途中の答え。ほかの質問に答えても、送るのに失敗しても残し、届いたら消す */
const kotaeK = z => z.id + '/' + z.toi.id, kotaeNow = z => S.kotae[kotaeK(z)] ||= {};
/* 席が開いた質問。1 問で 1 つ選ぶ物は、押すとそのまま答えになる */
function toiHtml(z){
  const q = z.toi.q, a = S.kotae[kotaeK(z)] || {}, h1 = q.length === 1 && !q[0].m, ok = q.every((_, n) => a[n]?.length);
  return q.map((x, n) => `<section class="toi">${x.h ? `<small>${esc(x.h)}</small>` : ''}<h2>${hi(x.q)}</h2><div class="opts">${x.o.map(([w, s], i) => { const r = osuN(w) !== w, e = Array.isArray(a[n]) && a[n].includes(i + 1); return `<button class="op${h1 ? r ? ' fill' : '' : e ? ' era' : ''}${x.m ? ' fuku' : ''}" data-ko="${n}:${i + 1}"${h1 ? '' : ` aria-pressed="${e}"`}><b>${hi(osuN(w))}${r ? '<i>おすすめ</i>' : ''}</b>${s ? `<small>${hi(s)}</small>` : ''}</button>`; }).join('')}${h1 ? '' : `<input class="hoka" data-hoka="${n}" data-f="hoka-${n}" value="${esc(typeof a[n] === 'string' ? a[n] : '')}" placeholder="ほかの答えを書く" aria-label="ほかの答え" autocomplete="off">`}</div></section>`).join('') + (h1 ? '<p class="miru">ほかの答えは、下の欄に書く</p>' : `<div class="opts"><button class="op fill" data-act="kotaeru"${ok ? '' : ' disabled'}><b>${ok ? 'この答えを送る' : '全部に答えると、送れる'}</b></button></div>`);
}
const toiDai = h => IP ? h : h.replace(/^[\s\S]*?(?=<section class="yk">|$)/, w => `<div class="toidai">${w}</div>`);
function kimeruHtml(k){
  const x = I[k], z = sekiN(x.seki), [l, n] = miruN(k), b = l[n]?.[0] === 'b', w = houkoku(k), ii = iikata(w), tj = z?.toji ? '<p class="miru">この会話は閉じている。答えると、続きが始まる</p>' : '';
  if (x.mata) return `<h2>このセッションは、また動き出した</h2><div class="opts"><a class="op" href="#seki/${x.seki}"><b>動いている様子を見る</b></a></div>${yokoHtml(k, b)}`;
  if (z?.st === 'toi') return `${toiHtml(z)}${tj}${tj && IP ? `<div class="opts"><button class="op" data-act="yonda"><b>答えずに、要確認から外す</b></button></div>` : ''}${yokoHtml(k, b)}`;
  if (z?.st === 'kaku' && SHOU[z.id] && !SHOU[z.id].x) return shouHtml(z) + yokoHtml(k, b);
  if (z?.st === 'kaku') return `<h2>${hi(z.q)}</h2><div class="opts tane" data-tane="${z.id}" data-tk="${z.id}">${tanEraHtml(z.id)}</div><p class="miru">${IP ? 'ターミナル' : '左の画面'}を見て、番号かキーで選ぶ</p>${kagiHtml(z.id)}${yokoHtml(k, b)}`;
  if (z?.st === 'kire') return `<h2>${hi(z.q)}</h2><div class="opts"><button class="op fill" data-act="tsuzukeru" data-sid="${z.id}"><b>続ける</b></button>${IP ? '<button class="op" data-act="yonda"><b>続けずに、要確認から外す</b></button>' : ''}</div>${yokoHtml(k, b)}`;
  if (z) return `<h2${z.st === 'mon' && zi(z.q).length > 60 ? ' class="nagai"' : ''}>${z.st === 'mon' && z.q ? (w => (w.length > 60 ? esc : hi)(w))(zi(z.q)) : owariN(z)}</h2>${tj}${ktHtml(k)}${iiHtml(ii.filter(w => !kotaeL(k).some(x => x[0] === w)))}${IP ? `<div class="opts"><button class="op${ii.length || z.st === 'mon' ? '' : ' fill'}" data-act="yonda"><b>${z.st === 'mon' ? '答えずに' : '読んだので'}、要確認から外す</b></button></div>` : ''}${yokoHtml(k, b)}`;
  const st = x.steps.filter(s => s[0] === 'you').slice(0, 4);
  return `<h2>${st.length ? hi(st[0][1]) : hi(kusariOf(k).findLast(e => e[0] === 'v')?.[2] || x.name)}</h2>${st.length && st[0][2] ? `<p class="miru">${hi(st[0][2])} まで</p>` : ''}${st.length > 1 ? `<ul class="st">${st.slice(1).map(s => `<li class="s-you">${IC.you}<span>${hi(s[1])}</span><time>${hi(s[2] || '')}</time></li>`).join('')}</ul>` : ''}${iiHtml(ii)}${IP ? `<div class="opts"><button class="op${ii.length || kaiwaOf(k) ? '' : ' fill'}" data-act="sunda"><b>済んだので、要確認から外す</b></button></div>` : ''}${yokoHtml(k, b)}`;
}
/* 要確認から外すボタンと、動いているセッションを止めるボタン。右の欄を閉じていても、iPhone で決める面を開かなくても押せるように、書く欄の中 (#hazu) に出す。2 つは同時には出ない。
   PC の右の欄には置かない (同じボタンを 2 か所に出さない)。omo = 読むだけの報告で、ほかにすることが無い物 */
const hazusuHtml = k => { const x = I[k], z = sekiN(x?.seki), st = z?.st; if (!x || x.mata || !JUN.includes(k) || okuK(k) || (['toi', 'kaku'].includes(st) && !z.toji)) return ''; return `<button type="button"${st === 'hou' || !x.seki && !kaiwaOf(k) ? ' class="omo"' : ''} data-act="${x.seki ? 'yonda' : 'sunda'}" aria-label="${!x.seki ? '済んだので' : ['toi', 'mon'].includes(st) ? '答えずに' : st === 'kire' ? '続けずに' : '読んだので'}、要確認から外す">${IP ? '' : IC.ok}要確認から外す</button>`; };
const tomeHtml = k => { const z = SK_.get(kaiwaNo(k)); return tomerareru(z) ? `<button type="button" class="tomeb" data-act="tomeru" data-sid="${z.id}">${IC.stop}止める</button>` : ''; };
function hazuDraw(){ const k = cur(), e = $('#hazu'); irekae(e, k && !okiku && !DG.on && !$('#zoom').open && $('#men .mono') ? tomeHtml(k) || hazusuHtml(k) : ''); $('#kaku').style.setProperty('--hzw', e.firstChild ? e.offsetWidth + 12 + 'px' : '0px'); }
/* ---------- 知らせ ---------- */
/* できなかった物 (dame) は、閉じるまで残す。「取り消す」を押せる間の物 (made = いつまでか。ミリ秒) と、ゴールの整理・案の見送りの「元に戻す」(seiri・miokuri。20 秒) も、ほかの知らせで消えない。ほかは、新しい物に替わる。
   見せ方は 2 つ。閉じるまで残す物 (dame・nokosu) は帯で出し、× を付ける。自然に消える物 (chii) は、書く欄の右上に小さく重ね、× は付けない。
   送った物 (shizu) は、会話と左の欄を見れば分かるので、画面には出さない。文は読み上げ用に残す (vh)
   S.note に入れると出る。k = 何についての知らせか。同じ k の物をもう一度送ると、前の「できなかった」は消える */
const NOTES = [], nokoru = n => n.dame || n.nokosu || n.seiri || n.miokuri || n.okure || n.made > Date.now(), noteKesu = f => { for (let i = NOTES.length; i--;) if (f(NOTES[i])) NOTES.splice(i, 1); };
Object.defineProperty(S, 'note', {get:() => NOTES.findLast(n => !nokoru(n)) ?? null, set(n){ noteKesu(x => !nokoru(x) || (n?.dame && x.w === n.w)); if (n) NOTES.push(n); const d = NOTES.filter(x => x.dame && !x.l); if (d.length > 3) noteKesu(x => x === d[0]); }});
const chii = n => !n.dame && !n.nokosu;
/* 押せる残り時間を、枠の線で見せる。線は上の真ん中 (s = 四角の描き始めからそこまでの割合) から時計回りに減り、無くなると送る・消える。描き直しても、残り時間の所から続ける */
const WAKU = '<svg class="nokoriw" aria-hidden="true"><rect pathLength="1"/></svg>', wakuAri = n => n.undo && chii(n) && !YURU.matches && !TOME;
const wakuUgoku = (n, x) => { const e = x.querySelector('.nokoriw rect'), z = n.made ? MATSU5 : noteByou(n), o = n.made || n.owa; if (!e || !o || e._o === o) return; e._o = o; e.getAnimations().forEach(a => a.cancel()); const b = e.getBBox(), r = parseFloat(getComputedStyle(e).rx) || 0, s = (b.width / 2 - r) / (2 * (b.width + b.height) - (8 - 2 * Math.PI) * r); e.animate([{strokeDasharray:'1 0', strokeDashoffset:2 - s}, {strokeDasharray:'0 1', strokeDashoffset:1 - s}], {duration:z, fill:'forwards'}).currentTime = Math.max(0, z - (o - Date.now())); };
const noteHtml = () => NOTES.map((n, i) => `<div class="note${chii(n) ? n.shizu ? ' chii shizu' : ' chii' : ''}${n.dame ? ' dame' : ''}${n.l || n.f ? ' uchis' : ''}${n.ban ? ' banm' : ''}" role="status">${n.dame ? IC.chuui : chii(n) ? '' : n.ban ? IC.you : IC.ok}<p${n.shizu ? ' class="vh"' : ''}>${n.w}</p>${n.ji ? `<button class="bt" data-act="notej" data-n="${i}">書いた文をコピー</button>` : ''}${n.undo ? `<button class="bt" data-act="undo" data-n="${i}">${n.made ? `取り消す${wakuAri(n) ? '' : `<b data-ato="${n.made}"></b>`}` : '元に戻す'}</button>${wakuAri(n) ? WAKU : ''}` : ''}${n.suru ? `<button class="bt" data-act="nsuru" data-n="${i}">${n.suru[0]}</button>` : ''}${n.miru && !n.shizu ? `<a class="lk" href="#${n.miru}">見る</a>` : ''}${chii(n) ? '' : `<button class="nx" data-act="note" data-n="${i}" aria-label="閉じる">${IC.x}</button>`}</div>`).join('');
/* 消えるときは、KIE ミリ秒で薄くなる。途中で描き直しても、続きから薄くなる。f = 消えたあとにすること */
const KIE = 260, kiyuku = (n, f) => { if (n.kie) return; n.kie = Date.now(); drawNote(); setTimeout(() => { delete n.kie; f(); drawNote(); }, KIE); };
const noteByou = n => n.seiri || n.miokuri ? 20000 : n.undo || n.shizu || n.w.replace(/<[^>]+>/g, '').length > 30 ? 8000 : 4000;
function drawNote(){
  const e = $('#shirase'); if (irekae(e, noteHtml())) { e.classList.toggle('uku', NOTES.every(chii)); e.scrollTop = 1e6; tatamu(); NOKO ||= setTimeout(shitaNokosu, 400); }
  NOTES.forEach((n, i) => { const x = e.children[i]; if (x && !chii(n) && !n.deta) { n.deta = true; deru(x, 4); } if (!x || !chii(n)) return; const deta = n.deta, f = [{opacity:0, transform:'translateY(4px)'}, {opacity:1, transform:'none'}]; n.deta = true;
    if (n.kie) x.inert = true; if (YURU.matches || TOME) return;
    if (n.kie && !x._kie) { x._kie = true; x.animate(f.reverse(), {duration:KIE, easing:'ease-out', fill:'forwards'}).currentTime = Date.now() - n.kie; } else if (!deta) x.animate(f, {duration:180, easing:'ease-out'}); });
  NOTES.forEach(n => { if (chii(n) && !n.machi && !n.tm) { n.owa = Date.now() + noteByou(n); n.tm = setTimeout(() => kiyuku(n, () => noteKesu(x => x === n)), noteByou(n)); } });
  NOTES.forEach((n, i) => { if (e.children[i]) wakuUgoku(n, e.children[i]); });
}
