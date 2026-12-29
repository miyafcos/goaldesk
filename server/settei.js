/* 設定。分類の移動と、各区画の更新を分け、入力中の部品を作り直さない。 */
IC.settei = sv('<path d="M6.38 3.54L6.59 1.91A6.25 6.25 0 0 1 9.41 1.91L9.62 3.54A4.75 4.75 0 0 1 11.05 4.36L11.05 4.36L12.57 3.74A6.25 6.25 0 0 1 13.98 6.17L12.68 7.18A4.75 4.75 0 0 1 12.68 8.82L12.68 8.82L13.98 9.83A6.25 6.25 0 0 1 12.57 12.26L11.05 11.64A4.75 4.75 0 0 1 9.62 12.46L9.62 12.46L9.41 14.09A6.25 6.25 0 0 1 6.59 14.09L6.38 12.46A4.75 4.75 0 0 1 4.95 11.64L4.95 11.64L3.43 12.26A6.25 6.25 0 0 1 2.02 9.83L3.32 8.82A4.75 4.75 0 0 1 3.32 7.18L3.32 7.18L2.02 6.17A6.25 6.25 0 0 1 3.43 3.74L4.95 4.36A4.75 4.75 0 0 1 6.38 3.54z" fill="currentColor" fill-opacity=".14"/><circle cx="8" cy="8" r="2"/>');
const apYomu = k => { try { return localStorage.getItem(k); } catch { return null; } }, apNokosu = (k, v) => { try { localStorage.setItem(k, v); } catch { /* 残せない設定でも、開いている間は変わる */ } };
const STT = {
  bun:{akaunto:'アカウントと枠', ai:'GoalDesk の AI', skill:'skill', gamen:'画面'},
  hiraita:new Set(), dame:new Map(), dialog:null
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

function sttHtml(r){
  if (IP && !r.a) {
    const l = Object.entries(STT.bun).slice(0,3).map(([k,w]) =>
      `<li><a href="#settei/${k}">${w}${IC.next}</a></li>`).join('');
    return `<div class="stt"><section class="stt-naka"><ul class="stt-gyou">${l}</ul>${sttGamen()}</section></div>`;
  }
  const a = r.a || 'akaunto';
  const nav = IP ? '' : `<nav class="stt-bun" aria-label="設定の分類">${Object.entries(STT.bun).map(([k,w]) =>
    `<a href="#settei/${k}"${a === k ? ' aria-current="page"' : ''}><span>${w}</span>${IC.next}</a>`).join('')}</nav>`;
  const ran = a === 'gamen' ? sttGamen() : `<div class="stt-ku" data-stt="${a}"></div>`;
  const waku = a === 'akaunto';
  return `<div class="stt">${nav}<section class="stt-naka" aria-labelledby="stt-dai" data-yaku="${r.b || ''}"><header class="stt-ue"><h2 id="stt-dai">${STT.bun[a]}</h2>${waku?'<div class="stt-ji"></div>':''}</header>${waku?'<div class="stt-shira" aria-live="polite"></div>':''}${ran}</section></div>`;
}

function sttAwase(r, kawaru){
  if (kawaru && STT.dialog?.open) STT.dialog.close();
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
  d.innerHTML = `<h2 id="stt-kakudai">${esc(dai)}</h2>${h}<footer><button type="button" class="stt-btn" autofocus>やめる</button><button type="button" class="stt-btn stt-jikko">${esc(osu)}</button></footer>`;
  d.querySelector('footer button').onclick = () => d.close();
  d.querySelector('.stt-jikko').onclick = e => {
    if (!d.open) return;
    e.currentTarget.disabled = true;
    if (tsuzuku) return suru(d);
    d.close();
    suru();
  };
  d.onclose = () => {
    if (d.open) return;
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
  return STT.logo.get(k) + esc(na);
}

function sttBou(a){
  if (!a) return '—';
  const p = a[0];
  return `<span class="stt-bou"><i aria-hidden="true"><i style="width:${Math.max(0,Math.min(100,p))}%"></i></i>${p}%</span>` +
    sttHojo(p >= 100 ? '上限' : p >= 95 ? '残りわずか' : '');
}

function sttKen(x,g,usage){
  const k = g.ken;
  if (!k) return '';
  if (!x.mycmux && (g.ai !== 'Codex' || !g.ima))
    return '分からない' + '';
  const r = x.okurinaoseru[g.i], u = STT.ugoku.get(g.ai);
  const tomeru = !!u || x.ugoku.includes(g.ai);
  if (!usage && r && x.ken_tsukau) return r.made > imaS() ?
    sttBotan('ken_mata',g.i,u?.k==='ken_mata' ? '送り直している' : '同じ頼みを送り直す',tomeru) : '枚数を確かめてから、もう一度押す';
  if (k.n == null) return '分からない';
  if (!k.n) return 'なし';
  const ichibu = k.modoranai ? `${k.waku} の枠だけ。${k.modoranai}` : '';
  const dame = k.dame || (!g.login || (k.waku === 'zenbu' ? !g.wk : !g.mo.some(m=>m[0]===k.waku)) ? 'どの枠が戻る券かを確かめられない' : '');
  const b = !usage && x.ken_tsukau && (x.mycmux || !dame) ? sttBotan('ken',g.i,u?.i===g.i && u.k==='ken' ? '使っている' : '券を使う',tomeru || !!dame) : '';
  return `<span class="stt-maisuu">${k.n} 枚・${sttKigen(k)}</span>${b}${sttHojo(ichibu)}${sttHojo(dame)}`;
}

function sttHiraita(x,g,n){
  const shi = a => !a ? '返ってきていない' : sttWari(a) + '　' + (a[1] ? sttHi(a[1]) + ' に戻る' : '戻る時刻は分からない');
  const l = [['5 時間の枠',shi(g.h5)],...(g.mo.length ? g.mo.map(([k,p,t])=>[k+' の枠',shi([p,t])]) : [['モデル別の枠','分からない']]),
    ['プラン',g.plan || '分からない'],['取得した時刻',sttHi(g.toki)],['最後の失敗',x.shippai[g.ai] || x.kiji[g.ai] || g.w || 'なし']];
  if (g.kc) {
    const [k,t] = g.kc;
    const w = ({aru:'残っている',nai:'無い'})[k];
    l.push(['有料クレジット',w ? w + (t ? ' ('+sttHi(t)+' の記録)' : '') : '分からない']);
  }
  return `<tr class="stt-ura" id="stt-ura-${esc(g.i)}"><td colspan="${n}"><dl>${l.map(([a,b])=>`<div><dt>${esc(a)}</dt><dd>${esc(b)}</dd></div>`).join('')}</dl>${sttTouroku(x,g)}</td></tr>`;
}

/* 登録しているアカウントの操作。GoalDesk が一覧を持つときだけ (mycmux === 2)。mycmux が動いている間は、mycmux の画面でする */
const sttTomeru2 = (x,a) => STT.ugoku.has(a) || x.ugoku.includes(a);
const sttLoginDekiru = (x,a) => x.mycmux===2 && x.tsuika.includes(a) && (!IP || a==='Claude');
function sttTouroku(x,g){
  if (x.mycmux!==2 || !['Claude','Codex','Grok'].includes(g.ai)) return '';
  const t = sttTomeru2(x,g.ai);
  return `<div class="stt-tou">${sttLoginDekiru(x,g.ai) && g.login ? sttBotan('login',g.i,'ログインし直す',t) : ''}${sttBotan('namae',g.i,'名前を変える',t)}${g.ima ? '' : sttBotan('nozoku',g.i,'一覧から外す',t)}</div>`;
}

function sttTsuika(x){
  if (x?.mycmux!==2) return '';
  if (!x.tsuika.length) return '<div class="stt-tasu"><h3>アカウントを追加する</h3><small>claude・codex・grok が、この PC に入っていない。どれかを入れると、ここから追加できる</small></div>';
  const l = x.tsuika.filter(a=>sttLoginDekiru(x,a)), pc = x.tsuika.filter(a=>!l.includes(a));
  return `<div class="stt-tasu"><h3>アカウントを追加する</h3><div>${l.map(a=>sttBotan('tsuika',a,a,sttTomeru2(x,a),` aria-label="${a} のアカウントを追加する"`)).join('')}</div>${pc.length ? `<small>${pc.join(' と ')} は、PC の GoalDesk で追加する</small>` : ''}</div>`;
}

function sttHyou(x,usage=false){
  if (!x && STT.dame.has('yomi') && !STT.kiku) return '<p>枠を表示できない。接続を確かめて、枠を更新する</p>';
  if (!x?.l.length) return `<p>${!x || x.kiku.length ? '枠を読み込んでいる' : '枠を表示できるアカウントが無い'}</p>`;
  const go = x.l.some(g=>g.h5), n = 5 + Number(go) + Number(!usage);
  const aka = x.l.some(g=>g.ai==='Codex');
  const renkei = `<tr class="stt-gyo stt-renkei"><th scope="row" colspan="2">claude-codex</th><td colspan="${n-2}">GPT のモデルは Codex で使用中のアカウントと同じ</td></tr>`;
  function gyou(g,j){
    const {i,ima,wk,h5} = g, a = g.ai, u = STT.ugoku.get(a), ake = STT.hiraita.has(i);
    const na = !x.mycmux && (g.na==='使用中' || g.na==='名前なし') ? '名前は分からない' : g.na;
    const f = ima ? '使用中' : x.mae[a]===i ? '前のアカウント' : '';
    const b = !usage && g.kirikae && x.mycmux ? sttBotan('kirikae',i,u?.i===i && u.k==='kirikae' ? '切り替えている' : '切り替える',!!u || x.ugoku.includes(a) || !!g.dame_kirikae,
      g.dame_kirikae ? ` aria-describedby="stt-dame-${esc(i)}"` : '') :
      !usage && !g.login && sttLoginDekiru(x,a) ? sttBotan('login',i,u?.i===i && u.k==='login' ? 'ログインしている' : 'ログインし直す',sttTomeru2(x,a)) : '';
    const kusari = !x.mycmux && !ima && (wk || h5 || g.mo.length) ? sttHi(g.toki)+' の値' : g.w;
    const mo = g.mo.filter(m=>m[1]>=100 && wk?.[0]!==100).map(m=>m[0]+' の枠が上限').join('、');
    const nai = a==='Codex' && ima && (wk?.[0]>=90 || h5?.[0]>=90 || !wk);
    const setsu = sttHojo(kusari) + sttHojo(mo) + sttHojo(nai ? '新しく始められない' : '');
    const motto = sttBotan('motto',i,'⋯', false, ` aria-label="${esc(na)}の詳細${ake?'を閉じる':'を開く'}" aria-expanded="${ake}"`);
    const kiri = b && g.kirikae && g.dame_kirikae ? `<small class="stt-kinshi" id="stt-dame-${esc(i)}">${esc(g.dame_kirikae)}</small>` : '';
    return `${sttLgMidashi(x,g,n,usage)}<tr class="stt-gyo" data-row="${esc(i)}">
      <td class="stt-ai"><span>${sttAi(a,i,usage)}</span></td>
      <th scope="row" class="stt-na">${esc(na)}${f?`<strong>${f}</strong>`:''}</th>
      <td class="stt-wk"><span class="stt-label">週の枠 (使った分)</span>${sttBou(wk)}${setsu}</td>
      ${go?`<td class="stt-h5"><span class="stt-label">5 時間の枠</span>${sttBou(h5)}</td>`:''}
      <td class="stt-toki"><span class="stt-label">戻る時刻</span>${wk?sttHi(wk[1]):'—'}</td>
      <td class="stt-kenran">${g.ken?'<span class="stt-label">リセット券</span>':''}${sttKen(x,g,usage)}</td>
      ${usage?'':`<td class="stt-osa"><div>${b}${motto}</div>${kiri}</td>`}
      </tr>${!usage && ake ? sttHiraita(x,g,n) : ''}${aka && a==='Codex' && x.l[j+1]?.ai!=='Codex' ? renkei : ''}`;
  }
  return `<table class="stt-hyou${usage?' stt-yomu':''}" aria-label="アカウントと枠"><thead><tr>
    <th scope="col">AI</th><th scope="col">アカウント</th><th scope="col">週の枠 (使った分)</th>${go?'<th scope="col">5 時間の枠</th>':''}<th scope="col">戻る時刻</th><th scope="col">リセット券</th>${usage?'':'<th scope="col">操作</th>'}
    </tr></thead><tbody>${x.l.map(gyou).join('')}</tbody></table>`;
}

function sttKeikoku(k){
  const h = k ? `<span>${esc(k.w)}</span>${sttBotan('tomeru','Codex',STT.stop?'止めている':k.button,STT.stop)}` : '';
  const e = STT.dame.get('tomeru');
  return (h || e) ? `<div class="stt-keikoku" role="alert">${h}${e?sttShippai('tomeru',e):''}</div>` : '';
}

function sttBan(){
  let el = $('#stt-ban');
  const h = R().v==='ban' ? sttKeikoku(STT.chuui) : '';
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
  const nashi = x && !x.mycmux && x.l.length ? '<p class="stt-nashi">いまは、使用中のアカウントの枠だけを更新している</p>' : '';
  return sttKeikoku(x?.keikoku || STT.chuui) + l + nashi;
}

function sttKoushin(x){
  const t = Math.max(0,...(x?.l || []).map(g=>g.toki || 0));
  const yomi = !!(STT.kiku || x?.kiku.length);
  return `<span>${t ? sttHM(t)+' に更新' : ''}</span>${sttBotan('koushin','waku',yomi?'更新している':'枠を更新',yomi || Date.now()<STT.osenai)}`;
}

function sttEgaku(){
  sttBan();
  if (!sttAka()) return;
  const tab = $('.stt-ku[data-stt=akaunto]');
  if (!tab) return;
  const naka = $('.stt-naka'), y = naka.scrollTop, key = document.activeElement?.dataset.f;
  irekae($('.stt-ji'),sttKoushin(STT.waku));
  irekae($('.stt-shira'),sttShirase());
  irekae(tab,sttHyou(STT.waku)+sttTsuika(STT.waku));
  if (key && !STT.dialog?.open && !document.activeElement?.dataset.f)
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
  return !n ? `<p>動いている ${esc(o.ai)} のセッションは無い。</p>` :
    `<p>動いている ${n} 本は、途中で次のアカウントに移ることも、いまのアカウントのまま続くこともある。</p>
     <ul class="stt-seki"${n>5?' tabindex="0" aria-label="動いているセッション"':''}>${o.seki.map(s=>`<li><span>${esc(s.st)}</span>${esc(s.na)}</li>`).join('')}</ul>
     <p>GoalDesk の一覧に出ていないターミナルの分は、入っていない。</p>`;
}

function sttKiriHtml(o){
  const row = (w,g) => `<tr><th scope="row">${w}</th><td>${esc(g.na)}</td><td>${sttWari(g.wk)}</td><td>${sttHi(g.wk?.[1])}</td></tr>`;
  const h = sttSekiHtml(o);
  return `<table class="stt-hikaku"><thead><tr><th></th><th>アカウント</th><th>週の枠</th><th>戻る時刻</th></tr></thead><tbody>${row('いま',o.ima)}${row('次',o.tsugi)}</tbody></table>
    <p>これから始めるセッションは、次のアカウントで動く。${o.ai==='Codex'?'GPT を使う claude-codex も同じアカウントに替わる。':''}</p>${o.credit?`<p>${esc(o.credit)}</p>`:''}${h}`;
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
      sttHiraku(el,na+'を一覧から外す',`<p>GoalDesk に控えてあるログインを消す。もう一度使うときは、アカウントを追加してログインする。</p>${o.kyouyuu?'<p>mycmux の一覧からも外れる。</p>':''}`,
        '一覧から外す',()=>sttJikko(k,g,{shi:o.shi}));
      return;
    }
    if (k==='login' || k==='tsuika') {
      const tasu = STT.waku.mycmux===2;
      sttHiraku(el,k==='tsuika' ? g.ai+' のアカウントを追加する' : tasu ? na+'にログインし直す' : g.ai+' に別のアカウントでログインする',
        tasu ? sttLgTasuHtml(o) : sttLgHtml(o),'ログインの画面を開く',d=>sttLgHajime(d,o,key),true);
      return;
    }
    const ken = k==='ken';
    sttHiraku($(`[data-f="${CSS.escape(key)}"]`),
      g.ai + (ken?' のリセット券を 1 枚使う':' のアカウントを切り替える'),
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
  const b = e.target.closest('[data-stt-act]');
  if (!b || b.disabled || e.detail>1 && b.dataset.sttAct!=='motto') return;
  const {i,sttAct:k} = b.dataset, x = STT.waku;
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
  if (k==='motto') {
    if (STT.hiraita.has(i)) STT.hiraita.delete(i); else STT.hiraita.add(i);
    sttEgaku();
  } else if (k==='ken_mata') {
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

/* 連携が止まっている時だけ、AI ごとに公式ログインの入口を 1 つ置く。 */
function sttLgMidashi(x,g,n,usage){
  const a = g.ai;
  if (usage || x.mycmux || !g.ima || !['Claude','Codex','Grok'].includes(a)) return '';
  const b = IP && a!=='Claude' ? '<span>PC の GoalDesk でログインする</span>' :
    sttBotan('login',g.i,'別のアカウントでログインする',STT.ugoku.has(a) || x.ugoku.includes(a) || x.kiku.includes(a),
      ` aria-label="${a} に別のアカウントでログインする"`);
  return `<tr class="stt-lg-ue"><th scope="rowgroup" colspan="${n}"><div>${esc(a)}${b}</div></th></tr>`;
}

function sttLgHtml(o){
  return `<p>いまは ${esc(o.ima.na)}。ログインすると、この PC の ${esc(o.ai)} は新しいアカウントに替わる。</p>
    <p>いまのアカウントに戻すときも、もう一度ログインする。</p>${sttSekiHtml(o)}`;
}

function sttLgTasuHtml(o){
  return o.k==='tsuika' ? `<p>ログインのページで、追加したいアカウントにログインする。</p><p>${o.ima.na ? `いま使っている ${esc(o.ima.na)} は、そのまま変わらない。` : `いま使っているアカウントが無いので、追加したアカウントを使い始める。`}</p>` :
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
