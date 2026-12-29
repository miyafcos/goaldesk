/* 設定。分類の移動と、各区画の更新を分け、入力中の部品を作り直さない。 */
IC.settei = sv('<path d="M6.38 3.54L6.59 1.91A6.25 6.25 0 0 1 9.41 1.91L9.62 3.54A4.75 4.75 0 0 1 11.05 4.36L11.05 4.36L12.57 3.74A6.25 6.25 0 0 1 13.98 6.17L12.68 7.18A4.75 4.75 0 0 1 12.68 8.82L12.68 8.82L13.98 9.83A6.25 6.25 0 0 1 12.57 12.26L11.05 11.64A4.75 4.75 0 0 1 9.62 12.46L9.62 12.46L9.41 14.09A6.25 6.25 0 0 1 6.59 14.09L6.38 12.46A4.75 4.75 0 0 1 4.95 11.64L4.95 11.64L3.43 12.26A6.25 6.25 0 0 1 2.02 9.83L3.32 8.82A4.75 4.75 0 0 1 3.32 7.18L3.32 7.18L2.02 6.17A6.25 6.25 0 0 1 3.43 3.74L4.95 4.36A4.75 4.75 0 0 1 6.38 3.54z" fill="currentColor" fill-opacity=".14"/><circle cx="8" cy="8" r="2"/>');
const apYomu = k => { try { return localStorage.getItem(k); } catch { return null; } }, apNokosu = (k, v) => { try { localStorage.setItem(k, v); } catch { /* 残せない設定でも、開いている間は変わる */ } };
const STT = {
  bun:{akaunto:'アカウントと枠', ai:'GoalDesk の AI', skill:'スキル', gamen:'画面'},
  nokori:apYomu('settei.nokori')!=='0',only:'', dame:new Map(), dialog:null
};
TOME = apYomu('ugoki') === 'tome';
document.documentElement.classList.toggle('tomeu', TOME || YURU.matches);

function sttSaki(h){
  const [, a, b] = h.split('/');
  if (/^settei\/(akaunto|skill|gamen|ai(?:\/(goruan|tasktsuke|taskwake|seiri|botan|kako|hitokoto))?)$/.test(h)
      && !(IP && a === 'gamen')) return {v:'settei', a, b};
  return {v:'settei'};
}

function sttGamen(){
  const mo = IP ? `<li><label for="mojir">文字の大きさ</label><div class="ap-tm"><i aria-hidden="true">あ</i><span><input type="range" id="mojir" min="0" max="${MOJIM}" step="1"></span><i aria-hidden="true">あ</i></div><div class="ap-mi" aria-hidden="true"><p>会話の文は、この大きさ</p><small>時刻やモデルの名前は、この大きさ</small></div></li>` : '';
  return `<ul class="ap stt-ap">${mo}<li><button type="button" role="switch" data-act="tomeugo"><span>画面のアニメーション</span><i aria-hidden="true"></i></button></li><li><a href="/tsukaikata" target="_blank" rel="noopener">使い方${IC.next}</a></li></ul>`;
}

/* 設定内では、文字と同じ色で読める線のアイコンにそろえる。 */
function sttIcon(k){
  const d = {
    akaunto:'<circle cx="10" cy="7.5" r="3.5"/><path d="M3 20v-1a6 6 0 0 1 6-6h2a6 6 0 0 1 6 6v1M16.5 4.5a3.5 3.5 0 0 1 0 6.5m2 3a6 6 0 0 1 3 5"/>',
    ai:'<path d="M6 4v5m0 4v7M18 4v9m0 4v3M12 4v1m0 4v11"/><circle cx="6" cy="11" r="2"/><circle cx="18" cy="15" r="2"/><circle cx="12" cy="7" r="2"/>',
    skill:'<path d="m12 3 9 5-9 5-9-5 9-5Zm9 9-9 5-9-5m18 4-9 5-9-5"/>',
    gamen:'<rect x="2.5" y="4" width="19" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/>',
    reset:'<circle cx="12" cy="12" r="9"/><path d="M12 6.5V12l3.7 2.2"/>',
    koushin:'<path d="M20.3 9a8.5 8.5 0 0 0-15-2.3L3 9m0-5v5h5m-4.3 6a8.5 8.5 0 0 0 15 2.3L21 15m0 5v-5h-5"/>',
    kiri:'<path d="M3 8h17m-4-4 4 4-4 4M21 16H4m4 4-4-4 4-4"/>',
    tsugi:'<path d="M4 12h16m-6-6 6 6-6 6"/>',
    tsuika:'<path d="M5 12h14M12 5v14"/>',
    ken:'<path d="M3 5h18v4a3 3 0 0 0 0 6v4H3v-4a3 3 0 0 0 0-6V5Zm12 0v3m0 3v2m0 3v3"/>',
    maru:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.5"/>',
    next:'<path d="m9 5 7 7-7 7"/>',
    warn:'<path d="M12 3 1.7 21h20.6L12 3ZM12 10v4m0 3v.1"/>',
    lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 1 1 8 0v3m-4 4v3"/>',
    toji:'<path d="m6 9 6 6 6-6"/>'
  }[k];
  return `<svg class="gd-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
}

function sttHtml(r){
  if (IP && !r.a) {
    const memo = {akaunto:'利用状況と自動切り替え',ai:'作業ごとのモデルと考える量',skill:'使えるスキルを管理'};
    const l = Object.entries(STT.bun).slice(0,3).map(([k,w]) =>
      `<li><a href="#settei/${k}">${sttIcon(k)}<span>${w}<small>${memo[k]}</small></span>${IC.next}</a></li>`).join('');
    return `<div class="stt"><section class="stt-naka gd-home"><ul class="stt-gyou">${l}</ul><h2>画面</h2>${sttGamen()}</section></div>`;
  }
  const a = r.a || 'akaunto', waku = a === 'akaunto';
  const nav = IP ? '' : `<nav class="stt-bun" aria-label="設定の分類">
    <div class="gd-brand"><img src="/icon-180.png" width="26" height="26" alt="">GoalDesk</div>
    <h3>設定</h3>${Object.entries(STT.bun).map(([k,w]) =>
      `<a href="#settei/${k}"${a===k?' aria-current="page"':''}>${sttIcon(k)}<span>${w}</span></a>`).join('')}
    ${waku?'<div class="gd-filters"></div>':''}</nav>`;
  const ran = a === 'gamen' ? sttGamen() : `<div class="stt-ku" data-stt="${a}"></div>`;
  const title = IP && !r.b ? '' : `<h2 id="stt-dai">${STT.bun[a]}</h2>`;
  return `<div class="stt">${nav}<section class="stt-naka${waku?' gd-page':''}" aria-labelledby="stt-dai" data-yaku="${r.b || ''}">
    <header class="stt-ue">${title}${waku?'<div class="stt-ji"></div>':''}</header>${waku?'<div class="stt-shira" aria-live="polite"></div>':''}${ran}</section></div>`;
}

// iPhone は既存の戻るボタンと同じ段に、題名と追加ボタンを置く。
function sttTop(){
  if (!IP) return;
  let top = $('#stt-top');
  const r = R();
  if (r.v!=='settei' || !r.a || r.b) { top?.remove(); return; }
  if (!top) {
    top = document.createElement('div');
    top.id = 'stt-top';
    $('#bar').append(top);
  }
  irekae(top,`<h2 id="stt-dai">${STT.bun[r.a]}</h2>${sttAka()?sttAddButton(STT.waku):''}`);
}

function sttAwase(r, kawaru){
  if (kawaru && STT.dialog?.open) STT.dialog.close();
  if (kawaru) {
    STT.only = '';
    STT.tasu = false;
    sttTop();
  }
  sttBan();
  sttAiAwase(r,kawaru);
  if (kawaru && r.a === "skill") sttSkYomu();
  if (r.v !== 'settei') return;
  if (kawaru && DG.on) dgTojiru();
  // 添付や長い書きかけで頼む欄が通常の上限を超えても、設定の最後の行を出す。
  if (!IP && !STT.shita && $('#shita')) {
    const el = $('#shita');
    STT.shita = new ResizeObserver(()=>$('#migi').style.setProperty('--stt-kh', el.offsetHeight+30+'px'));
    STT.shita.observe(el);
  }
  if (sttAka() && kawaru) sttKiku('hiraita');
  if (!r.a && location.hash !== '#settei') history.replaceState(null, '', '#settei');
  if (kawaru) $('.stt-naka').scrollTop = 0;
  if (IP) setteiAwase();
  $('.stt-ap [role=switch]')?.setAttribute('aria-checked', !TOME);
}

ACT.tomeugo = () => {
  TOME = !TOME;
  apNokosu('ugoki', TOME ? 'tome' : '');
  if (TOME) for (const a of document.getAnimations()) {
    if (a.playState === 'running' && Number.isFinite(a.effect?.getComputedTiming().endTime)) a.finish();
  }
  sttAwase(R(), false);
  nagare();
};

function sttMachi(){
  return STT.dialog?.open || document.activeElement?.matches('.stt-kaku');
}

/* 同じ確認を重ねない。描き直した後でも、開いたボタンに戻す。 */
function sttHiraku(moto, dai, h, osu, suru, tsuzuku=false){
  if ($('dialog[open]') || !moto?.isConnected) return;
  if (!STT.dialog) {
    const d = document.createElement('dialog');
    d.className = 'stt-kaku1';
    d.setAttribute('aria-labelledby','stt-kakudai');
    document.body.append(d);
    STT.dialog = d;
  }
  const d = STT.dialog, key = moto.dataset.f;
  delete d.dataset.rowId;
  if (!osu) {
    d.dataset.rowId = moto.dataset.i;
    d.innerHTML = `<h2 id="stt-kakudai">${esc(dai)}</h2><div class="gd-detail"></div>`;
    irekae(d.querySelector('.gd-detail'),h);
    sttDetailButtons(d);
  } else {
    d.innerHTML = `<h2 id="stt-kakudai">${esc(dai)}</h2>${h}<footer><button type="button" class="stt-btn" autofocus>やめる</button><button type="button" class="stt-btn stt-jikko">${esc(osu)}</button></footer>`;
    d.querySelector('footer button').onclick = () => d.close();
    d.querySelector('.stt-jikko').onclick = e => {
      if (!d.open || e.currentTarget.disabled) return;
      e.currentTarget.disabled = true;
      if (tsuzuku) return suru(d);
      d.close();
      suru();
    };
  }
  d.onclose = () => {
    if (d.open) return;
    delete d.dataset.rowId;
    d.replaceChildren();
    const b = moto.isConnected ? moto : key && $(`[data-f="${CSS.escape(key)}"]`);
    if (b && !b.disabled) b.focus({preventScroll:true});
  };
  d.showModal();
  d.scrollTop = 0;
}

/* 枠は usage と設定で同じ応答を使う。小さな変更は区画ごとに反映する。 */
Object.assign(STT, {waku:null, ver:'', ugoku:new Map(), osenai:0, kiku:0, yomi:0, tsugi:0,
  jidou:0, kaku:0, stop:false, chuui:null, shippai:new Map(), logo:new Map()});
const sttAka = () => R().v === 'settei' && (!R().a && !IP || R().a === 'akaunto');
const sttUsage = () => DG.on && DG.hi === 'waku' && !DG.q.trim();
const sttMieru = () => sttAka() || sttUsage();
const sttMD = t => { const d = new Date(t * 1000); return `${d.getMonth()+1}/${d.getDate()}`; };
const sttHM = t => { const d = new Date(t * 1000); return `${d.getHours()}:${String(d.getMinutes()).padStart(2,'0')}`; };
const sttHi = t => t ? sttMD(t) + ' ' + sttHM(t) : '分からない';
const sttHojo = w => w ? `<small>${esc(w)}</small>` : '';
const sttBotan = (k,i,w,mu=false,h='') => `<button type="button" class="stt-btn stt-${k}" data-stt-act="${k}" data-i="${esc(i)}" data-f="stt-${k}-${esc(i)}"${mu?' disabled':''}${h}>${esc(w)}</button>`;
const sttWari = a => !a ? '—' : `${a[0]}%`;
const sttKigen = k => k.made ? sttMD(k.made)+' まで' : '期限は分からない';

function sttAi(na, i, usage){
  const k = i + (usage ? '-u' : '-s');
  if (!STT.logo.has(k)) STT.logo.set(k, ai(na,16));
  return STT.logo.get(k) + esc(usage ? na : sttServiceName(na));
}

function sttBou(a){
  if (!a) return '—';
  const p = a[0];
  return `<span class="stt-bou"><i aria-hidden="true"><i style="width:${Math.max(0,Math.min(100,p))}%"></i></i>${p}%</span>` +
    sttHojo(p >= 100 ? '上限' : p >= 95 ? '残りわずか' : '');
}

function sttKen(x,g,usage,compact=false){
  const k = g.ken;
  if (!k) return '';
  if (!x.account_mode && (g.ai !== 'Codex' || !g.ima))
    return '分からない' + '';
  const r = x.okurinaoseru[g.i], u = STT.ugoku.get(g.ai);
  const tomeru = !!u || x.ugoku.includes(g.ai);
  const detail = w=>sttBotan('shosai',g.i,w,false,' aria-label="リセット券の詳細"');
  if (compact && r && x.ken_tsukau) return detail('券の使用を確認');
  if (!usage && r && x.ken_tsukau) return r.made > imaS() ?
    sttBotan('ken_mata',g.i,u?.k==='ken_mata' ? '送り直している' : '同じ頼みを送り直す',tomeru) : '枚数を確かめてから、もう一度押す';
  if (k.n == null) return '分からない';
  if (!k.n) return 'なし';
  const ichibu = k.modoranai ? `${k.waku} の枠だけ。${k.modoranai}` : '';
  const dame = k.dame || (!g.login || (k.waku === 'zenbu' ? !g.wk : !g.mo.some(m=>m[0]===k.waku)) ? 'どの枠が戻る券かを確かめられない' : '');
  if (compact) {
    const label = u?.i===g.i && u.k==='ken' ? '使用中' : '券 '+k.n+'枚';
    return !x.ken_tsukau || dame ? detail(label) :
      sttBotan('ken',g.i,label,tomeru,` aria-label="${esc(g.na)} のリセット券を使う" title="${sttKigen(k)}"`).replace('>', '>'+sttIcon('ken'));
  }
  const b = !usage && x.ken_tsukau && (x.account_mode || !dame) ? sttBotan('ken',g.i,u?.i===g.i && u.k==='ken' ? '使っている' : '券を使う',tomeru || !!dame) : '';
  return `<span class="stt-maisuu" title="リセット券 ${k.n} 枚・${sttKigen(k)}">${k.n} 枚<span class="gd-expire">・${sttKigen(k)}</span></span>${b}${sttHojo(ichibu)}${sttHojo(dame)}`;
}

/* 一覧と確認画面で同じ表示単位を使う。狭い画面でも日時と全操作はここに残す。 */
function sttValue(m){
  if (!m || !Number.isFinite(m[0])) return '—';
  return (STT.nokori ? Math.max(0,Math.round((100-m[0])*100)/100) : m[0])+'%';
}

function sttHiraita(x,g){
  const {ai:a, i} = g;
  const quotas = [...(g.wk || !g.mo.length ? [['週',g.wk]] : []),
    ...(g.h5 || ['Claude','Codex'].includes(a) ? [['5時間',g.h5]] : []), ...g.mo.map(([k,p,t])=>[k,[p,t]])];
  const mode = STT.nokori?'残り':'使用率';
  const now = imaS(), next = sttResetNext(g,now);
  const stats = quotas.map(([k,m])=>`<div><strong>${esc(k)}</strong><b>${sttValue(m)}</b><span>${m?sttResetTime(m[1],next,now):'—'}</span></div>`).join('');
  const l = [];
  if (g.plan) l.push(['プラン',g.plan]);
  if (g.kc) {
    const [k,t] = g.kc;
    const w = ({aru:'あり',nai:'なし'})[k];
    l.push(['有料クレジット',w ? w + (t ? '（'+sttHi(t)+' 時点）' : '') : '不明']);
  }
  l.push(['取得日時',sttHi(g.toki)]);
  if (!g.ima && x.mae[a]===i) l.push(['切り替え前','このアカウント']);
  const warn = [...new Set([g.w, g.dame_kirikae, x.shippai[a], x.kiji[a],
    !g.login && !sttLoginDekiru(x,a) && a!=='agy'?'PC の GoalDesk でログインし直してください。':'',
    a==='Codex' && g.ima && (!g.wk || g.wk[0]>=90 || g.h5?.[0]>=90)?'新しい会話を開始できません。':''].filter(Boolean))];
  const ticket = g.ken ? `<div class="stt-kenran">${sttIcon('ken')}リセット券　${sttKen(x,g,false)}</div>` : '';
  const auto = x.jidou?.[a] && x.account_mode===2 ? sttBotan('kouho',a,'自動切り替えの条件と候補',sttSaving.has(a)) : '';
  const help = a==='Codex'?'<p>claude-codex の GPT も同じアカウントを使います。</p>':'';
  return `<div class="stt-ura">${sttStatus(x,g)}
    <div class="gd-stats"><div><span>利用枠</span><span>${mode}</span><span>リセット日時</span></div>${stats}</div>
    ${warn.map(w=>`<p class="gd-warning">${esc(w)}</p>`).join('')}
    <dl>${l.map(([k,s])=>`<div><dt>${esc(k)}</dt><dd>${esc(s)}</dd></div>`).join('')}</dl>
    ${ticket}${help}<div class="gd-detail-ops">${auto}${sttTouroku(x,g)}</div></div>
    <footer><button type="button" class="stt-btn gd-close" autofocus>閉じる</button>${sttAction(x,g)}</footer>`;
}

function sttDetailName(g){
  return g.ai==='agy' && g.na==='Gemini' ? 'Gemini' : sttServiceName(g.ai)+'　'+g.na;
}

function sttDetailButtons(d){
  d.querySelectorAll('[data-f]').forEach(b=>b.dataset.f='detail-'+b.dataset.f);
  d.querySelector('.gd-close').onclick = ()=>d.close();
}

function sttDetails(b,x,g){
  if (STT.dialog?.open || STT.kaku) return;
  sttHiraku(b,sttDetailName(g),sttHiraita(x,g));
}

/* 登録しているアカウントの操作は、GoalDesk の管理機能が使える時だけ。 */
const sttTomeru2 = (x,a) => STT.ugoku.has(a) || x.ugoku.includes(a);
const sttLoginDekiru = (x,a) => x.account_mode===2 && x.tsuika.includes(a) && (!IP || a==='Claude');
function sttTouroku(x,g){
  if (x.account_mode!==2 || !['Claude','Codex','Grok'].includes(g.ai)) return '';
  const t = sttTomeru2(x,g.ai);
  return `<div class="stt-tou">${sttLoginDekiru(x,g.ai) && g.login ? sttBotan('login',g.i,'ログインし直す',t) : ''}${sttBotan('namae',g.i,'名前を変える',t)}${g.ima ? '' : sttBotan('nozoku',g.i,'一覧から外す',t)}</div>`;
}

function sttTsuika(x){
  if (x?.account_mode!==2) return '';
  if (!x.tsuika.length) return '<div class="stt-tasu"><h3>アカウントを追加する</h3><small>claude・codex・grok が、この PC に入っていない。どれかを入れると、ここから追加できる</small></div>';
  const l = x.tsuika.filter(a=>sttLoginDekiru(x,a)), pc = x.tsuika.filter(a=>!l.includes(a));
  return `<div class="stt-tasu"><h3>アカウントを追加する</h3><div>${l.map(a=>sttBotan('tsuika',a,a,sttTomeru2(x,a),` aria-label="${a} のアカウントを追加する"`)).join('')}</div>${pc.length ? `<small>${pc.join(' と ')} は、PC の GoalDesk で追加する</small>` : ''}</div>`;
}

// 週の合計が無いときはモデルごとの枠をそのまま並べる。全体の使用率には換算しない。
function sttKobetsu(g,go,setsu){
  const m = g.h5 ? [['5 時間',...g.h5],...g.mo] : g.mo;
  const l = m.map(([k,p,t])=>`<div><span>${esc(k)}</span><span>${sttBou([p])}</span><small>${t?sttHi(t)+' に戻る':'戻る時刻は不明'}</small></div>`).join('');
  return `<td class="stt-mado" colspan="${2+Number(go)+Number(!g.ken)}"><small>モデル別の枠 (使った分)</small>${l}${setsu}</td>`;
}

function sttHyou(x,usage=true){
  if (!x && STT.dame.has('yomi') && !STT.kiku) return '<p>枠を表示できない。接続を確かめて、枠を更新する</p>';
  if (!x?.l.length) return `<p>${!x || x.kiku.length ? '枠を読み込んでいる' : '枠を表示できるアカウントが無い'}</p>`;
  const go = x.l.some(g=>g.h5), n = 5 + Number(go) + Number(!usage);
  const aka = x.l.some(g=>g.ai==='Codex');
  const renkei = `<tr class="stt-gyo stt-renkei"><th scope="row" colspan="2">claude-codex</th><td colspan="${n-2}">GPT のモデルは Codex で使用中のアカウントと同じ</td></tr>`;
  function gyou(g,j){
    const {i,ima,wk,h5} = g, a = g.ai;
    const na = !x.account_mode && (g.na==='使用中' || g.na==='名前なし') ? '名前は分からない' : g.na;
    const f = ima ? '使用中' : x.mae[a]===i ? '前のアカウント' : '';
    const kusari = !x.account_mode && !ima && (wk || h5 || g.mo.length) ? sttHi(g.toki)+' の値' : g.w;
    const betsu = !wk && g.mo.length>0;
    const mo = betsu ? '' : g.mo.filter(m=>m[1]>=100 && wk?.[0]!==100).map(m=>m[0]+' の枠が上限').join('、');
    const nai = a==='Codex' && ima && (wk?.[0]>=90 || h5?.[0]>=90 || !wk);
    const setsu = sttHojo(kusari) + sttHojo(mo) + sttHojo(nai ? '新しく始められない' : '');
    return `<tr class="stt-gyo" data-row="${esc(i)}">
      <td class="stt-ai"><span>${sttAi(a,i,usage)}</span></td>
      <th scope="row" class="stt-na">${esc(na)}${f?`<strong>${f}</strong>`:''}</th>
      ${betsu ? sttKobetsu(g,go,setsu) : `<td class="stt-wk"><span class="stt-label">週の使用率</span>${sttBou(wk)}${setsu}</td>
      ${go?`<td class="stt-h5"><span class="stt-label">5時間枠</span>${sttBou(h5)}</td>`:''}
      <td class="stt-toki"><span class="stt-label">戻る時刻</span>${wk?sttHi(wk[1]):h5?sttHojo('5 時間の枠')+sttHi(h5[1]):'—'}</td>`}
      ${betsu && !g.ken ? '' : `<td class="stt-kenran">${g.ken?'<span class="stt-label">リセット券</span>':''}${sttKen(x,g,usage)}</td>`}
      </tr>${aka && a==='Codex' && x.l[j+1]?.ai!=='Codex' ? renkei : ''}`;
  }
  return `<table class="stt-hyou${usage?' stt-yomu':''}" aria-label="アカウントと枠"><thead><tr>
    <th scope="col">AI</th><th scope="col">アカウント</th><th scope="col">週の枠 (使った分)</th>${go?'<th scope="col">5 時間の枠</th>':''}<th scope="col">戻る時刻</th><th scope="col">リセット券</th>${usage?'':'<th scope="col">操作</th>'}
    </tr></thead><tbody>${x.l.map(gyou).join('')}</tbody></table>`;
}

/* 登録済みのアカウントだけを対象にする。選択中の一覧と保存時の登録が異なれば、再選択を求める。 */
const sttSaving = new Set();
function sttRule(x,a){
  const j = x.jidou?.[a];
  if (!j) return '';
  const on = j.on, soon = on && j.limit===90, saving = sttSaving.has(a);
  const label = soon ? '90%で自動切り替え' : '上限で自動切り替え';
  const info = on && x.account_mode===2 && x.l.some(g=>g.ai===a) ?
    sttBotan('kouho',a,'候補',saving,` aria-label="${a} の切り替え条件と候補を選ぶ"`).replace('>', '>'+sttIcon('ai')) : '';
  return `<div class="gd-auto">${info}<button type="button" role="switch" class="gd-switch" data-f="stt-jidou-${a}" data-stt-act="jidou" data-i="${a}" aria-label="${a} の${label}" aria-checked="${on}"${saving || !on && x.account_mode!==2?' disabled':''}><span>${saving?'保存中':label}</span><i aria-hidden="true"></i></button></div>`;
}

function sttAutoInfo(x,a){
  const j = x.jidou?.[a];
  if (!j?.on && j?.state!=='error') return '';
  const msg = j.reason || ({switching:'切り替え中',waiting:'切り替えられる候補を待っています',error:'切り替えられませんでした'})[j.state];
  if (!msg) return '';
  return `<div class="gd-note${['error','waiting'].includes(j.state)?' gd-alert':''}" role="status">${sttIcon('maru')}<span>${esc(msg)}</span></div>`;
}

async function sttAutoSave(d,a,rows,on,limit,excluded){
  if (sttSaving.has(a)) return;
  const known = rows.map(g=>g.i), err = d?.querySelector('[role=alert]');
  sttSaving.add(a);
  if (err) {
    err.textContent = '';
    d.querySelectorAll('button,fieldset').forEach(e=>e.disabled=true);
  }
  sttEgaku();
  const r = await sttPost('jidou',{ai:a,on,limit,excluded,known});
  sttSaving.delete(a);
  if (err?.isConnected) d.querySelectorAll('button,fieldset').forEach(e=>e.disabled=false);
  if (r.ok && r.jidou?.[a]) {
    if (STT.waku) STT.waku.jidou = r.jidou;
    STT.dame.delete('jidou/'+a);
    if (err?.isConnected) d.close();
    sttKiku();
  } else {
    const w = r.w || '設定を保存できませんでした。枠を更新してからもう一度お試しください。';
    if (err?.isConnected) {
      err.textContent = w;
      err.scrollIntoView({block:'nearest'});
    } else STT.dame.set('jidou/'+a,w);
  }
  sttEgaku();
}

function sttAutoDialog(b,x,a,k){
  const j = x?.jidou?.[a], rows = x?.l.filter(g=>g.ai===a) || [];
  if (!j || sttSaving.has(a) || STT.dialog?.open) return;
  if (j.on && k==='jidou') return sttAutoSave(null,a,rows,false,j.limit,j.excluded);
  const codex = a==='Codex';
  const condition = codex ? `<fieldset class="gd-timing"><legend>切り替えるタイミング</legend>${[[100,'上限に達したとき'],[90,'使用率が90%に達したとき']].map(([v,label])=>
    `<label><input type="radio" name="limit" value="${v}"${(j.limit || 100)===v?' checked':''}>${label}</label>`).join('')}</fieldset>` : '';
  const items = rows.map(g=>{
    const avail = (j.eligible || []).includes(g.i);
    const left = Math.max(0,Math.round((100-Math.max(g.wk?.[0] || 0,g.h5?.[0] || 0))*100)/100);
    const skipped = !g.login || codex && g.kc?.[0]!=='nai';
    const selected = !j.excluded.includes(g.i) && (j.on || !skipped);
    const reason = !g.login ? '再ログインが必要' :
      codex && g.kc?.[0]!=='nai' ? (g.kc?.[0]==='aru'?'有料クレジットあり':'有料残高が不明') :
      g.ima ? '枠が戻ったら候補にできます' :
      avail ? '切り替え可能' : (g.dame_kirikae || '枠とログインを再確認してから使用');
    const state = avail ? `残り ${left}%` : g.ima ? '使用中' : '';
    return `<label><input type="checkbox" name="target" value="${esc(g.i)}"${selected?' checked':''}${skipped && !selected?' disabled':''}><span>${esc(g.na)}<small class="${skipped?'gd-skip':avail?'gd-ready':''}">${esc(reason)}</small></span>${state?`<span class="gd-available">${state}</span>`:''}</label>`;
  }).join('');
  const hint = codex ? '<p>有料残高がある場合や不明な場合は自動で切り替えません。claude-codex の GPT にも適用します。</p>' : '';
  const h = `<div class="gd-chooser"><p>${a==='Grok'?'利用枠':'週か5時間の枠'}が${codex?'指定の使用率':'上限'}に達すると、残り枠が最も多い候補に切り替えます。</p>${condition}<fieldset class="gd-targets"><legend>切り替え先の候補</legend>${items}</fieldset>${hint}<p>約3分ごとに確認します。進行中の会話は元のアカウントで続く場合があります。自動再送はしません。</p><div role="alert"></div></div>`;
  sttHiraku(b,a+' の自動切り替え',h,j.on?'変更を保存':'オンにする',d=>{
    const excluded = Array.from(d.querySelectorAll('input[name=target]:not(:checked)'),e=>e.value);
    const limit = Number(d.querySelector('input[name=limit]:checked')?.value || 100);
    if (rows.every(g=>g.ima || excluded.includes(g.i))) {
      d.querySelector('[role=alert]').textContent = rows.length>1?'使用中のアカウント以外に、候補を選んでください。':'別のアカウントを追加するとオンにできます。';
      d.querySelector('.stt-jikko').disabled=false;
      return;
    }
    sttAutoSave(d,a,rows,true,limit,excluded);
  },true);
}

/* アカウント一覧。使用率とリセット時刻は同じ枠の値から表示する。 */
const sttServiceName = a => a==='agy' ? 'Gemini' : a;
function sttServices(x){
  const kept = Object.keys(x?.jidou || {}).filter(a=>x.jidou[a].on);
  const set = new Set([...(x?.l || []).map(g=>g.ai), ...kept]);
  const order = ['Claude','Codex','Grok','agy'];
  return [...set].sort((a,b)=>order.indexOf(a)-order.indexOf(b));
}

function sttFilters(x,groups){
  if (!groups.length) return '';
  function item(a){
    const label = a ? sttServiceName(a) : 'すべて';
    const mark = a ? sttAi(a,'filter-'+a,false) : sttIcon('skill')+label;
    const rows = x.l.filter(g=>!a || g.ai===a);
    const count = a==='agy' && rows.length===1 && rows[0].mo.length ? 'モデル別' : rows.length+'件';
    return `<button type="button" class="gd-filter" data-stt-act="filter" data-i="${esc(a)}" data-f="stt-filter-${esc(a)}" aria-pressed="${a===STT.only}">${mark}<small>${count}</small></button>`;
  }
  return `<h3>サービスで絞り込み</h3>${['',...groups].map(item).join('')}`;
}

// 取得時刻や券の期限と混ぜず、各枠が返した日時だけを比較する。
function sttResetNext(g,now){
  const times = [g.wk?.[1],g.h5?.[1],...g.mo.map(m=>m[2])];
  return Math.min(...times.filter(t=>sttResetValid(t,now)));
}

function sttResetValid(t,now){
  return Number.isFinite(t) && t>now && t<253402300800;
}

function sttResetLabel(t,now){
  if (!sttResetValid(t,now)) return '時刻不明';
  return sttMD(t)+' '+sttHM(t).padStart(5,'0');
}

function sttResetTime(t,next,now){
  if (!sttResetValid(t,now)) return '<span class="gd-unknown">時刻不明</span>';
  const first = t===next, date = new Date(t*1000);
  const label = (first?'次のリセット':'リセット')+' '+date.getFullYear()+'/'+sttResetLabel(t,now);
  return `<time class="gd-reset${first?' gd-first':''}" datetime="${date.toISOString()}" title="${label}" aria-label="${label}"><span>${first?sttIcon('reset'):''}${sttMD(t)}</span> <span>${sttHM(t).padStart(5,'0')}</span></time>`;
}

function sttMeter(label,m,next,now,cl='',model=false){
  const p = m?.[0], t = m?.[1], have = Number.isFinite(p);
  const left = Math.max(0,Math.round((100-p)*100)/100);
  const value = STT.nokori ? left : p;
  const reset = sttResetValid(t,now);
  const info = (reset && t===next ? '次のリセット' : 'リセット')+' '+sttResetLabel(t,now);
  const tip = (have ? `${label}の使用率 ${p}%　残り ${left}%` : label+'の使用率は不明')+(m?'　'+info:'');
  const level = !have ? 'empty' : p>=100 ? 'limit' : p>=80 ? 'low' : 'ok';
  return `<span class="gd-meter ${cl}" data-level="${level}" role="img" aria-label="${esc(tip)}" title="${esc(tip)}">
    ${model?`<span class="gd-model-name">${esc(label)}</span>`:''}
    ${have?`<span class="gd-track"><i style="width:${Math.min(100,Math.max(0,value))}%"></i></span><b>${value}%</b>`:'<span class="gd-none">—</span>'}
    ${m?`<span class="stt-toki">${sttResetTime(t,next,now)}</span>`:''}</span>`;
}

function sttStatus(x,g){
  const j = x.jidou?.[g.ai];
  const next = !g.ima && j?.on && j.next===g.i;
  const blocked = g.dame_kirikae && g.kc?.[0];
  const label = !g.login && g.ai!=='agy' ? '再ログイン' :
    blocked==='aru' ? '有料残高あり' : blocked==='fumei' ? '残高不明' :
    g.dame_kirikae ? '切替不可' :
    g.ai==='Codex' && g.ima && (!g.wk || g.wk[0]>=90 || g.h5?.[0]>=90) ? '新規開始不可' :
    g.st==='dame' ? '取得失敗' : g.st==='furui' ? '更新待ち' : '';
  const main = g.ima ? '<strong class="gd-live">使用中</strong>' :
    next ? `<strong class="gd-next">${sttIcon('tsugi')}次の候補</strong>` : '';
  const sub = label ? `<strong class="gd-issue">${sttIcon(blocked?'lock':'warn')}${label}</strong>` :
    !main && x.mae[g.ai]===g.i ? '<strong>前のアカウント</strong>' : '';
  return main + sub;
}

// 実行可否はサーバーの判断を使う。手動と自動の条件は異なる。
function sttAction(x,g){
  const {ai:a,i} = g, u = STT.ugoku.get(a), busy = sttTomeru2(x,a);
  if (!g.login && sttLoginDekiru(x,a))
    return sttBotan('login',i,u?.i===i && u.k==='login'?'ログイン中':'ログインする',busy);
  if (g.ima || !g.login || !g.kirikae || x.account_mode!==2 || g.dame_kirikae) return '';
  return sttBotan('kirikae',i,u?.i===i && u.k==='kirikae'?'切り替え中':'切り替える',busy,
    ` aria-label="${esc(g.na)} に切り替える"`).replace('>', '>'+sttIcon('kiri'));
}

function sttRowAction(x,g){
  if (g.dame_kirikae) return sttBotan('shosai',g.i,'理由を見る',false,` aria-label="${esc(g.na)} に切り替えられない理由"`);
  const business = sttAction(x,g);
  if (business) return business;
  const k = g.ken;
  if (!k || !(k.n || x.okurinaoseru[g.i])) return '';
  return sttKen(x,g,false,true);
}

function sttAccount(x,g){
  const {i,ai:a,wk,h5} = g;
  const na = !x.account_mode && (g.na==='使用中' || g.na==='名前なし') ? '名前不明' : g.na;
  const now = imaS(), next = sttResetNext(g,now);
  // 週の枠にまとめたモデルでも、次に戻るものは一覧に出す。
  const visible = wk ? g.mo.filter(m=>m[2]===next) : g.mo;
  const models = visible.length>0;
  const only = !wk && models && a==='agy' && !h5 && x.l.filter(r=>r.ai===a).length===1;
  const why = g.dame_kirikae || g.w || '';
  const title = `${sttServiceName(a)}　${only?'モデル別の枠':na}`;
  const label = `<span class="stt-na"><span>${esc(na)}</span>${sttStatus(x,g)}</span>`;
  const cells = only ? '' : label + sttMeter('週',wk,next,now,'stt-wk') + sttMeter('5時間',h5,next,now,'stt-h5');
  const more = models ? `<span class="gd-models">${visible.map(([k,p,t])=>sttMeter(k,[p,t],next,now,'',true)).join('')}</span>` : '';
  const ops = IP || only ? '' : `<div class="gd-actions">${sttRowAction(x,g)}
    ${sttBotan('sonota',i,'⋯',false,` aria-label="${esc(title)} のその他の操作" aria-haspopup="dialog"`)}</div>`;
  const note = g.w && !['login','dame','furui'].includes(g.st) ? g.w : '';
  const full = g.mo.filter(m=>!visible.includes(m) && m[1]>=100 && wk?.[0]!==100).map(m=>m[0]+' の枠が上限');
  const info = [note,...full].filter(Boolean).join('　');
  return `<div class="stt-gyo gd-account${only?' gd-model-row':''}" data-row="${esc(i)}" role="listitem">
    <button type="button" class="stt-motto" data-stt-act="motto" data-i="${esc(i)}" data-f="stt-motto-${esc(i)}" aria-haspopup="dialog" title="${esc(why || title+' の詳細')}">
      ${cells}${only?'':sttIcon('next') }${more}
    </button>${ops}${info?`<small class="gd-warning">${esc(info)}</small>`:''}</div>`;
}

function sttRoster(x,groups){
  if (!groups.length) return `<div class="gd-empty">${sttIcon('akaunto')}${sttHyou(x)}</div>`;
  const amount = STT.nokori?'残り':'使用率';
  const col = s => `<span>${s}<span>の${amount} ／ リセット日時</span></span>`;
  const head = `<div class="gd-columns"><div><span>アカウント</span>${col('週')}${col('5時間')}</div><span>操作</span></div>`;
  return `<div class="gd-groups">${head}${groups.filter(a=>!STT.only || STT.only===a).map(a=>{
    const rows = x.l.filter(g=>g.ai===a);
    const rank = g=>g.ima?0:x.jidou?.[a]?.on && x.jidou[a].next===g.i?1:g.login?2:3;
    rows.sort((g,h)=>rank(g)-rank(h));
    const sub = a==='Codex' && rows.length?'<small class="stt-renkei">claude-codex の GPT と共通</small>':'';
    const title = sttServiceName(a);
    return `<section class="gd-service" data-service="${esc(a)}" aria-label="${esc(title)}">
      <header><h3>${sttAi(a,'group-'+a,false)}</h3>${sub}${a==='agy'?'<span class="gd-caption">モデル別の枠</span>':sttRule(x,a)}</header>
      ${sttAutoInfo(x,a)}<div role="list">${rows.map(g=>sttAccount(x,g)).join('')}</div></section>`;
  }).join('')}</div>`;
}

function sttKeikoku(k){
  const h = k ? `<span>${esc(k.w)}</span>${sttBotan('tomeru','Codex',STT.stop?'止めている':k.button,STT.stop)}` : '';
  const e = STT.dame.get('tomeru');
  return (h || e) ? `<div class="stt-keikoku" role="alert">${h}${e?sttShippai('tomeru',e):''}</div>` : '';
}

function sttBan(){
  let el = $('#stt-ban');
  const h = (IP ? R().v==='ban' : BA==='seki') ? sttKeikoku(STT.chuui) : '';
  if (!el && !h) return;
  if (!el) {
    el = document.createElement('div');
    el.id = 'stt-ban';
    $('#men').before(el);
    new ResizeObserver(()=>$('#migi').style.setProperty('--stt-taka', el.offsetHeight+'px')).observe(el);
  }
  el.hidden = !h;
  irekae(el,h);
}

function sttShippai(i,w){
  const a = i.split('/').at(-1);
  return `<div class="stt-shippai"><span>${['Claude','Codex','agy','Grok'].includes(a)?a+'　':''}${esc(w)}</span>${sttBotan('kesu',i,'×',false,' aria-label="この知らせを閉じる"')}</div>`;
}

function sttShirase(){
  const x = STT.waku;
  const l = [...STT.dame].filter(([i])=>i!=='tomeru').map(([i,w])=>sttShippai(i,w)).join('');
  const nashi = x && !x.account_mode && (x.naze || x.l.length) ? `<p class="stt-nashi">${esc(x.naze || 'いまは、使用中のアカウントの枠だけを更新している')}</p>` : '';
  return sttKeikoku(x?.keikoku || STT.chuui) + l + nashi;
}

function sttAddButton(x){
  if (x?.account_mode!==2 || !x.l.length) return '';
  return sttBotan('tsuika_panel','list',STT.tasu?'閉じる':IP?'追加':'アカウントを追加',false,
    ` aria-label="アカウントの追加" aria-expanded="${!!STT.tasu}"`).replace('>', '>'+sttIcon('tsuika'));
}

function sttKoushin(x){
  const t = Math.max(0,...(x?.l || []).filter(g=>!STT.only || STT.only===g.ai).map(g=>g.toki || 0));
  const yomi = !!(STT.kiku || x?.kiku.length);
  const mode = `<div class="gd-mode" role="group" aria-label="利用枠の表示">${['残り','使用率'].map((w,i)=>
    sttBotan('wari',String(1-i),w,false,` aria-pressed="${STT.nokori===!i}"`)).join('')}</div>`;
  const ago = t ? (sttMD(t)===sttMD(imaS()) ? sttHM(t) : sttHi(t))+' ' : '';
  const button = sttBotan('koushin','waku',yomi?'更新中':ago+'更新',yomi || Date.now()<STT.osenai,
    ' aria-label="枠を更新" title="枠を更新"').replace('>', '>'+sttIcon('koushin'));
  const key = `<span class="gd-reset-key">${sttIcon('reset')}次のリセット</span>`;
  return `<div class="gd-reading">${mode}${key}</div>` + button + (IP?'':sttAddButton(x));
}

function sttEgaku(){
  sttBan();
  if (!sttAka()) return;
  const tab = $('.stt-ku[data-stt=akaunto]');
  if (!tab) return;
  const naka = $('.stt-naka'), y = naka.scrollTop, key = document.activeElement?.dataset.f;
  const x = STT.waku, groups = sttServices(x);
  if (!groups.includes(STT.only)) STT.only = '';
  if (IP) sttTop();
  else irekae($('.gd-filters'),sttFilters(x,groups));
  irekae($('.stt-ji'),sttKoushin(x));
  irekae($('.stt-shira'),sttShirase());
  const add = x?.account_mode===2 && (STT.tasu || !x.l.length);
  irekae(tab,(add?sttTsuika(x):'')+sttRoster(x,groups));
  // 次の境目で表示だけを更新する。利用枠を取りに行く間隔は変えない。
  clearTimeout(STT.resetTimer);
  const now = imaS(), next = Math.min(...(x?.l || []).map(g=>sttResetNext(g,now)));
  if (Number.isFinite(next)) STT.resetTimer = setTimeout(()=>{
    if (sttAka() && !document.hidden) sttEgaku();
  },Math.min(2147483647,Math.ceil((next-now)*1000)+50));
  const d = STT.dialog;
  if (d?.open && d.dataset.rowId) {
    const g = x?.l.find(r=>r.i===d.dataset.rowId);
    if (!g) d.close();
    else {
      const pos = d.scrollTop;
      d.querySelector('h2').textContent = sttDetailName(g);
      if (irekae(d.querySelector('.gd-detail'),sttHiraita(x,g))) {
        sttDetailButtons(d);
        (key && d.querySelector(`[data-f="${CSS.escape(key)}"]`) || d.querySelector('.gd-close')).focus({preventScroll:true});
        d.scrollTop = pos;
      }
    }
  }
  if (key && !d?.open && !document.activeElement?.dataset.f)
    $(`[data-f="${CSS.escape(key)}"]`)?.focus({preventScroll:true});
  naka.scrollTop = y;
}

function sttIma(o){
  const n = o.keikoku?.[1];
  STT.chuui = n ? {w:'Codex の枠が 97% を超えた。このまま動かすと有料クレジットが減る恐れがある。',button:`動いている ${n} 本を止める`} : null;
  sttBan();
  if (o.stv !== STT.ver) {
    const sv = String(o.stv).split('.');
    const sk = sv[0]+'.'+sv[4];
    if (STT.skVer !== sk) {
      STT.skVer = sk;
      sttSkYomu();
    }
    STT.ver = o.stv;
    const av = String(o.stv).split('.').slice(2,4).join('.');
    if (STT.aiVer !== av) {
      STT.aiVer = av;
      sttAiYomu();
    }
    if (sttMieru() && $('.stt-ku,#dougu:not([hidden])')) sttKiku();
  }
}

function sttUketoru(x){

  for (const [i,w] of STT.dame) {
    if (i.startsWith('kiji/') && !x.kiji[i.slice(5)] && w.includes('いまのアカウントを確かめている'))
      STT.dame.delete(i);
  }
  STT.dame.delete('yomi');
  STT.waku = x;
  for (const [a,w] of Object.entries(x.kiji)) STT.dame.set('kiji/'+a,w);
  for (const [a,w] of Object.entries(x.shippai)) {
    if (STT.shippai.get(a)!==x.kiita[a]) {
      STT.dame.set('yomi/'+a,'更新できなかった。'+w);
      STT.shippai.set(a,x.kiita[a]);
    }
  }
  clearTimeout(STT.tsugi);
  const made = Object.values(x.okurinaoseru).map(r=>r.made).filter(t=>t>imaS());
  if (made.length) STT.tsugi = setTimeout(()=>{ if (sttMieru()) sttKiku(); },Math.max(0,Math.min(...made)-imaS())*1000+100);
}

/* 明示したきっかけのときだけ外へ聞く。版の変更・操作後はサーバーの表だけを読む。 */
async function sttKiku(k=''){
  if (!sttMieru()) return;
  const n = ++STT.yomi;
  if (k==='oshita') {
    STT.osenai = Date.now()+10000;
    setTimeout(sttEgaku,10010);
  }
  if (k && k!=='tsunagari') {
    STT.kiku = n;
    if (k!=='modotta' || !STT.jidou) {
      clearTimeout(STT.jidou);
      STT.jidou = setTimeout(()=>{
        STT.jidou = 0;
        if (!document.hidden && sttMieru()) sttKiku('jidou');
      },180000);
    }
  }
  sttEgaku();
  try {
    const x = await totte('api/settei/waku'+(k?'?kiku='+k:''),{signal:AbortSignal.timeout(20000)});
    if (n===STT.yomi) sttUketoru(x);
  } catch {
    if (n===STT.yomi) STT.dame.set('yomi','更新できなかった。接続を確かめて、枠を更新する');
  } finally {
    if (STT.kiku===n) STT.kiku = 0;
    sttEgaku();
    if (sttUsage()) drawDg();
  }
}

// 表を開いている間だけ接続の有無を見る。変化がなければ CLI に聞かない。
setInterval(()=>{
  if (document.hidden) return;
  if (sttMieru() && !STT.kiku) sttKiku('tsunagari');
  else if (R().a==='skill') sttSkYomu();
},30000);

function sttModotta(){
  if (!document.hidden && sttMieru()) sttKiku('modotta');
}
addEventListener('focus',sttModotta);
document.addEventListener('visibilitychange',sttModotta);

function sttSekiHtml(o){
  const n = o.seki.length;
  return !n ? `<p>実行中の ${esc(o.ai)} の会話はありません。</p>` :
    `<p>動いている ${n} 本は、途中で次のアカウントに移ることも、いまのアカウントのまま続くこともある。</p>
     <ul class="stt-seki"${n>5?' tabindex="0" aria-label="動いているセッション"':''}>${o.seki.map(s=>`<li><span>${esc(s.st)}</span>${esc(s.na)}</li>`).join('')}</ul>
     <p>GoalDesk の一覧に出ていないターミナルの分は、入っていない。</p>`;
}

function sttKiriHtml(o){
  const kuwashiku = [o.ima,o.tsugi].some(g=>g.h5 || (!g.wk && g.mo?.length));
  const row = (w,g) => {
    if (!g.na) return `<tr><th scope="row">${w}</th><td colspan="3">一覧のアカウントは、どれも使っていない</td></tr>`;
    const items = g.wk ? [['週',...g.wk]] : [...(g.mo || [])];
    if (g.h5) items.push(['5 時間',...g.h5]);
    if (!items.length) items.push(['週',null,null]);
    const start = `<th scope="row" rowspan="${items.length}">${w}</th><td rowspan="${items.length}">${esc(g.na)}</td>`;
    return items.map(([k,p,t],j)=>`<tr>${j?'':start}<td>${kuwashiku?sttHojo(k):''}${sttValue([p])}</td><td>${sttResetLabel(t,imaS())}</td></tr>`).join('');
  };
  const h = sttSekiHtml(o);
  return `<table class="stt-hikaku"><thead><tr><th></th><th>アカウント</th><th>${kuwashiku?'':'週の'}${STT.nokori?'残り':'使用率'}</th><th>リセット日時</th></tr></thead><tbody>${row('いま',o.ima)}${row('次',o.tsugi)}</tbody></table>
    <p>新しい会話から切り替え先を使います。${o.ai==='Codex'?'claude-codex の GPT も同じアカウントを使います。':''}</p>${o.credit?`<p>${esc(o.credit)}</p>`:''}${h}`;
}

function sttKenHtml(o){
  const t = o.ken, g = o.tsugi;
  const l = [['アカウント',g.na + (g.ima ? ' (使用中)' : '')],['戻る枠',t.modoru + (t.modoranai?'。'+t.modoranai:'')],
    ['週のリセット',t.shuu],['残り',`${t.n} 枚 → ${t.nokori} 枚 (${sttKigen(t)})`]];
  return `<table class="stt-kenhyo"><tbody>${l.map(([k,w])=>`<tr><th scope="row">${k}</th><td>${esc(w)}</td></tr>`).join('')}</tbody></table>
    ${t.chuui?`<p>${esc(t.chuui)}</p>`:''}<p>${esc(t.torikeshi)}</p>`;
}

async function sttPost(k,d){
  try { return await okuruS('api/settei/'+k,d); }
  catch { return {ok:false,w:'結果が返ってこない。枠を更新して確かめる'}; }
}

async function sttJikko(k,g,d){
  const a = g.ai;
  if (STT.ugoku.has(a)) return;
  STT.ugoku.set(a,{k,i:g.i});
  sttEgaku();
  try {
    const o = await sttPost(k,d);
    if (o.w) STT.dame.set('kiji/'+a,o.w);
    else if (o.ok && k==='ken_mata') STT.dame.delete('kiji/'+a);
  } finally {
    STT.ugoku.delete(a);
    sttKiku();
  }
}

async function sttKakunin(b,k,g){
  if (STT.kaku || STT.dialog?.open || STT.ugoku.has(g.ai)) return;
  STT.kaku = 1;
  const moto = $('.stt-ku'), key = b.dataset.f;
  try {
    const o = await sttPost('kakunin',{k,ai:g.ai,i:g.i});
    if (!o.ok) {
      STT.dame.set('kaku/'+g.ai,o.w);
      sttEgaku();
      return;
    }
    if (!moto.isConnected || !sttAka() || !o.shi) return;
    const el = $('[data-f="'+CSS.escape(key)+'"]'), na = `${g.ai} の「${o.tsugi.na}」`;
    if (k==='nozoku') {
      sttHiraku(el,na+'を一覧から外す',`<p>GoalDesk に控えてあるログインを消す。もう一度使うときは、アカウントを追加してログインする。</p>`,
        '一覧から外す',()=>sttJikko(k,g,{shi:o.shi}));
      return;
    }
    if (k==='login' || k==='tsuika') {
      const tasu = STT.waku.account_mode===2;
      sttHiraku(el,k==='tsuika' ? g.ai+' のアカウントを追加する' : tasu ? na+'にログインし直す' : g.ai+' に別のアカウントでログインする',
        tasu ? sttLgTasuHtml(o) : sttLgHtml(o),'ログインの画面を開く',d=>sttLgHajime(d,o,key),true);
      return;
    }
    const ken = k==='ken';
    sttHiraku($(`[data-f="${CSS.escape(key)}"]`),
      g.ai + (ken?' のリセット券を 1 枚使う':' の切り替え'),
      ken ? sttKenHtml(o) : sttKiriHtml(o),ken?'券を 1 枚使う':'切り替える',
      ()=>sttJikko(k,g,{shi:o.shi}));
  } finally { STT.kaku = 0; }
}

async function sttTomeru(){
  if (STT.stop) return;
  STT.stop = true;
  sttEgaku();
  try {
    const o = await sttPost('tomeru',{});
    if (!o.ok) STT.dame.set('tomeru',[o.w,...(o.l||[]).filter(s=>!s.ok).map(s=>s.na+'　'+s.w)].join('。'));
  } finally {
    STT.stop = false;
    sttEgaku();
    isoguMi();
  }
}

document.addEventListener('click',async e=>{
  let b = e.target.closest('[data-stt-act]');
  if (!b || b.disabled || e.detail>1 && b.dataset.sttAct!=='motto') return;
  const {i,sttAct:k} = b.dataset, x = STT.waku;
  if (b.closest('.gd-detail')) {
    const d = STT.dialog;
    b = $(`[data-f="stt-motto-${CSS.escape(d.dataset.rowId)}"]`);
    d.close();
    if (!b) return;
  }
  if (k==='filter') {
    STT.only=i;
    $('.stt-naka').scrollTop=0;
    sttEgaku();
    return;
  }
  if (k==='wari') { STT.nokori=i==='1'; apNokosu('settei.nokori',i); sttEgaku(); return; }
  if (k==='jidou' || k==='kouho') return sttAutoDialog(b,x,i,k);
  if (k==='tsuika_panel') { STT.tasu=!STT.tasu; sttEgaku(); return; }
  if (k==='tomeru') return sttTomeru();
  if (k==='koushin') return sttKiku('oshita');
  if (k==='kesu') {
    if (i.startsWith('kiji/')) {
      const o = await sttPost('kiji',{ai:i.slice(5)});
      if (!o.ok) return;
    }
    STT.dame.delete(i);
    sttEgaku();
    return;
  }
  const g = k==='tsuika' ? {ai:i,i:''} : x?.l.find(a=>a.i===i);
  if (!g) return;
  if (['motto','shosai','sonota'].includes(k)) return sttDetails(b,x,g);
  if (k==='ken_mata') {
    const r = x.okurinaoseru[i];
    if (r && r.made>imaS()) sttJikko(k,g,{r:r.r});
  } else if (k==='namae') sttNamae(b,g);
  else if (['kirikae','ken','login','tsuika','nozoku'].includes(k)) sttKakunin(b,k,g);
});

function sttNamae(b,g){
  sttHiraku(b,'アカウントの名前を変える',`<div class="stt-lg"><label>${esc(g.ai)} の「${esc(g.na)}」の新しい名前<input type="text" maxlength="40" autocomplete="off"></label><div role="alert"></div></div>`,'名前を変える',async d=>{
    const input = d.querySelector('input'), osu = d.querySelector('.stt-jikko'), w = input.value.trim(), r = w ? await sttPost('namae',{ai:g.ai,i:g.i,w}) : {w:'新しい名前を入れる'};
    if (!d.open || !input.isConnected) return;
    if (r.ok) { d.close(); sttKiku(); return; }
    osu.disabled = false;
    d.querySelector('[role=alert]').innerHTML = `<p class="stt-err">${esc(r.w)}</p>`;
    input.focus();
  },true);
  const i = STT.dialog?.open && STT.dialog.querySelector('input');
  if (!i) return;
  i.value = g.na;
  i.focus();
  i.select();
  i.onkeydown = e=>{ if (e.key==='Enter' && !e.isComposing) STT.dialog.querySelector('.stt-jikko').click(); };
}

function sttLgHtml(o){
  return `<p>いまは ${esc(o.ima.na)}。ログインすると、この PC の ${esc(o.ai)} は新しいアカウントに替わる。</p>
    <p>いまのアカウントに戻すときも、もう一度ログインする。</p>${sttSekiHtml(o)}`;
}

function sttLgTasuHtml(o){
  return o.k==='tsuika' ? `<p>ログインのページで、追加したいアカウントにログインする。</p><p>${o.ima.na ? `いま使っている ${esc(o.ima.na)} は、そのまま変わらない。` : `いま使っているアカウントが無いので、追加したアカウントを使い始める。`}</p>${o.credit?`<p>${esc(o.credit)}</p>`:''}` :
    `<p>ログインのページで、${esc(o.tsugi.na)} のアカウントにログインする。</p>${o.tsugi.ima || !o.ima.na ? '' : `<p>いま使っている ${esc(o.ima.na)} は、そのまま変わらない。</p>`}`;
}

async function sttLgHajime(d,o,key){
  const ai = o.ai, naka = document.createElement('div'), kaesu = d.onclose;
  let t = '', owari = false, yame = false, timer;
  naka.className = 'stt-lg';
  naka.innerHTML = `<h2 id="stt-kakudai">${esc(ai)} にログインする</h2>
    <p role="status">ログインの画面を開いている</p>
    <a hidden target="_blank" rel="noopener noreferrer">${esc(ai)} のログインページを開く</a>
    <label hidden>ログインのコード<input type="password" autocomplete="off" autocapitalize="none" spellcheck="false"></label>
    <div role="alert"></div>
    <footer><button type="button" class="stt-btn">やめる</button><button hidden type="button" class="stt-btn stt-jikko">コードを送る</button></footer>`;
  d.replaceChildren(naka);
  d.scrollTop = 0;
  const q = s=>naka.querySelector(s), input = q('input'), b = q('.stt-jikko'), link = q('a');
  const kesu = ()=>{ input.value = ''; link.removeAttribute('href'); };
  const dame = w=>{
    STT.dame.set('login/'+ai,w);
    if (naka.isConnected) d.close();
    sttEgaku();
  };
  const tomeru = async()=>{
    if (!t || owari || yame) return;
    yame = true;
    const x = await sttPost('login_yameru',{t});
    if (!x.ok) dame(x.w);
    await sttKiku();
    if (document.activeElement===document.body && sttAka())
      $('[data-f="'+CSS.escape(key)+'"]')?.focus({preventScroll:true});
  };
  d.onclose = ()=>{
    clearTimeout(timer);
    kesu();
    kaesu();
    tomeru();
  };
  q('footer button').onclick = ()=>d.close();
  q('footer button').focus();
  const alert = q('[role=alert]');
  b.onclick = async()=>{
    if (b.disabled || !input.value.trim()) return;
    b.disabled = true;
    const z = await sttPost('login_moji',{t,w:input.value});
    input.value = '';
    if (!z.ok) {
      alert.innerHTML = `<div class="stt-shippai"><span>${esc(z.w)}</span><button type="button" class="stt-btn stt-kesu" aria-label="エラーを閉じる">×</button></div>`;
      alert.querySelector('button').onclick = ()=>alert.replaceChildren();
      b.disabled = false;
      input.focus();
    }
  };
  input.onkeydown = e=>{ if (e.key==='Enter' && !e.isComposing) b.click(); };
  function mada(){ return d.open && naka.isConnected; }
  async function miru(){
    if (!mada()) return;
    try {
      const x = await totte('api/settei/login?t='+encodeURIComponent(t),{cache:'no-store',signal:AbortSignal.timeout(12000)});
      if (!mada()) return;
      if (x.dan==='owari') {
        owari = true;
        d.close();
        sttKiku();
        return;
      }
      if (!x.ok || x.dan==='dame') return dame(x.w || 'ログインの画面を読み取れなかった');
      link.hidden = !x.url;
      if (x.url) link.href = x.url;
      else link.removeAttribute('href');
      q('label').hidden = b.hidden = x.dan!=='moji';
      const msg = x.url || !b.hidden ? '' : 'ログインを待っている';
      if (q('p').textContent!==msg) q('p').textContent = msg;
      timer = setTimeout(miru,1000);
    } catch { if (mada()) dame('ログインの画面を読み取れなかった。PC で確かめる'); }
  }
  const r = await sttPost('login',{shi:o.shi});
  if (!r.ok) return dame(r.w);
  t = r.t;
  if (!mada()) return tomeru();
  miru();
}
