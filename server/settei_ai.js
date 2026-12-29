/* GoalDesk の AI。役目をまたいで共有するのはサーバーから読んだ値だけ。 */
Object.assign(STT, {era:{}, ai:null, aiYomi:0, aiVer:null, aiErrors:new Map(), aiHozon:new Map(),
  aiKaki:new Map(), aiModoshi:new Map(), aiMachi:new Map(), aiKekka:new Map(), aiHikaku:new Map()});
const sttYaku = () => R().v === 'settei' && R().a === 'ai' ? R().b || '' : null;
const sttRan = x => [...x.ran,...x.tasu];
const sttKakiKey = y => 'stt:kaki:' + y;
const sttMoNa = (x,[a,m]) => x.moderu[a].mo.find(r=>r[0]===m)?.[1] || m;
const sttAiBtn = (k,w,h='') => `<button type="button" class="stt-btn" data-yact="${k}" ${h}>${esc(w)}</button>`;

function sttKakikake(y){
  if (STT.aiKaki.has(y)) return STT.aiKaki.get(y);
  try {
    const a = JSON.parse(apYomu(sttKakiKey(y)));
    if (Number.isInteger(a?.han) && a.bun && a.tasu) return a;
  } catch { /* この端末の控えが読めなければ保存済みの文を表示 */ }
  return null;
}

function sttKakiOku(y,d){
  STT.aiKaki.set(y,d);
  try {
    if (d) localStorage.setItem(sttKakiKey(y),JSON.stringify(d));
    else localStorage.removeItem(sttKakiKey(y));
  } catch {
    if (d) sttAiDame(y,'端末に書きかけを残せない。ここで保存してから閉じる');
  }
}

// 前の文や初めの文を表示しても、外れた書きかけは、その文を保存するまで欄ごとに残す。
function sttModoshi(y){
  if (!STT.aiModoshi.has(y)) {
    let d;
    try { d = JSON.parse(apYomu('stt:modoshi:'+y)); } catch {}
    if (!d || typeof d!=='object' || Array.isArray(d)) d = {};
    for (const [k,a] of Object.entries(d)) {
      // 以前の 1 件だけの控えも引き継ぐ。
      const l = Array.isArray(a?.l) ? a.l : [a?.w];
      const bun = l.filter(w=>typeof w==='string').slice(0,10);
      if (bun.length) d[k] = {l:bun,i:a.i,tsugi:a.tsugi};
      else delete d[k];
    }
    STT.aiModoshi.set(y,d);
  }
  return STT.aiModoshi.get(y);
}
function sttModoshiOku(y,d){
  STT.aiModoshi.set(y,d);
  try {
    if (Object.keys(d).length) localStorage.setItem('stt:modoshi:'+y,JSON.stringify(d));
    else localStorage.removeItem('stt:modoshi:'+y);
  } catch { sttAiDame(y,'端末の控えを更新できない。ここで文を確かめてから閉じる'); }
}
function sttHikaeTasu(l,w){
  return [w,...l.filter(a=>a!==w)].slice(0,10);
}

function sttManpai(y,k){
  return sttModoshi(y)[k]?.l.length===10 ? '書きかけが10件ある。次に書きかけを差し替えると、いちばん古い1件が消える' : '';
}

// 手で変えた欄の名だけを端末に残す。別の欄の入力や開き直しで、選んだだけの文を控えに入れない。
function sttTe(x,d){
  const mae = sttKakikake(x.y);
  return sttRan(x).filter(a=>{
    const k = a.k, w = d.bun[k] ?? d.tasu[k];
    if (mae && (mae.bun[k] ?? mae.tasu[k])===w && Array.isArray(mae.te)) return mae.te.includes(k);
    return w!==a.w && w!==sttModoshi(x.y)[k]?.tsugi;
  }).map(a=>a.k);
}

function sttModoshiHikae(x,d,tsugi){
  const te = sttTe(x,d);
  const h = sttModoshi(x.y);
  for (const a of sttRan(x)) {
    const k = a.k, w = d.bun[k] ?? d.tasu[k];
    if (!Object.hasOwn(tsugi,k) || w===tsugi[k]) continue;
    // 保存済みの文や、選んだままの過去の文で書きかけを押し出さない。
    let l = h[k]?.l || [];
    if (te.includes(k) && w!==a.w) l = sttHikaeTasu(l,w);
    if (l.length) h[k] = {l,tsugi:tsugi[k]};
  }
  sttModoshiOku(x.y,h);
}

function sttKakiMae(a,w){
  if (!a?.l.length) return;
  // 同じボタンを続けて押せば、開き直しても次に古い文へ進める。
  const l = a.l, i = l[a.i]===w ? (a.i+1)%l.length : 0;
  return l[i]!==w ? l[i] : l[1];
}

function sttKakiModosu(x,k){
  const h = sttModoshi(x.y), a = h[k], f = $('#stt-'+k);
  const w = f.value, mae = sttKakiMae(a,w);
  if (mae===undefined) return;
  const moto = sttRan(x).find(r=>r.k===k);
  const nokosu = w!==moto.w && w!==a.l[a.i] && sttTe(x,sttBunIma(x)).includes(k);
  const l = nokosu ? sttHikaeTasu(a.l,w) : a.l;
  h[k] = {l,i:l.indexOf(mae)};
  sttModoshiOku(x.y,h);
  f.value = mae;
  sttAiInput();
  f.focus();
}

function sttSaigo(x){
  const s = x.saigo, yasumi = x.yasumi > imaS();
  const w = yasumi ? `続けて 3 回失敗したので、${sttHM(x.yasumi)} まで休んでいる` : s.w;
  return `<span class="stt-saigo${s.k && !s.k.startsWith('ok') ? ' stt-err' : ''}">${esc(w)}${!yasumi && s.t ? ' ('+sttHi(s.t)+')' : ''}</span>`;
}

function sttYakumeL(x){
  const l = x.l.map(a=>{
    const e = STT.era[a.y] || a.era;
    const draft = sttKakikake(a.y);
    const status = draft ? '保存していない' : a.naoshita ? 'プロンプトを直した' : '';
    const mode = a.jidou ? '自動' : '押したとき';
    const change = status ? `<small class="stt-change${!draft ? '' : ' stt-draft'}">${status}</small>` : '';
    return `<li><a class="stt-yaku" href="#settei/ai/${a.y}">
      <span class="stt-yna"><b>${esc(a.na)}</b><small>${mode}</small>${change}</span>
      <span class="stt-ym"><span>${sttAi(e[0], 'yaku-'+a.y+'-'+e[0], false)}</span><em>${esc(sttMoNa(x,e))}・${esc(e[2]||'effort なし')}</em></span>
      <span>${sttSaigo(a)}${sttHojo(a.kawari)}</span>${IC.next}</a></li>`;
  });
  return `<div class="stt-ylabel" aria-hidden="true"><span>役目</span><span>AI とモデル</span><span>前回の結果</span></div>
    <ul class="stt-ylist" aria-label="役目ごとの設定">${l.join('')}</ul>
    <a class="stt-kimari" href="#goal/seiri" data-yact="kimari">ゴールの付け方の決まり ${x.kimari} 件${IC.next}</a>`;
}

function sttYakuEra(x,a){
  const [ai,mo,ef] = STT.era[a.y];
  const optM = a.ai.map(n=>`<optgroup label="${esc(n)}">${optMo(x.moderu[n].mo.map(t=>[n+'|'+t[0],t[1]]),ai+'|'+mo,n)}</optgroup>`).join('');
  const l = x.moderu[ai].mo.find(t=>t[0]===mo)?.[3] || [];
  return `<label for="stt-mo">AI とモデル</label><span class="stt-sel">${aiK(ai,'agxs')}<select id="stt-mo">${optM}</select></span>
    <label for="stt-ef">effort</label><select id="stt-ef"${l.length?'':' disabled'}>${opt([['',l.length?'既定':'effort なし'], ...l.map(e=>[e,e])],ef)}</select>`;
}

function sttKakuHtml(x,a){
  const l = sttRan(x).map(r=>`<div class="stt-ran">
    <div><label for="stt-${r.k}">${esc(r.na)}</label>${sttAiBtn('modosu','初めの文に戻す',`data-ran="${r.k}" aria-label="${esc(r.na)}を初めの文に戻す"`)}</div>
    <small class="stt-atarashii" hidden>初めの文が新しくなっている</small>
    <textarea class="stt-kaku" id="stt-${r.k}" data-ran="${r.k}" rows="${r.hajime ? Math.min(6,Math.max(2,r.hajime.split('\n').length+1)) : 2}" aria-describedby="stt-e-${r.k}"></textarea>
    ${sttAiBtn('kakimodosu','書きかけに戻す',`hidden data-ran="${r.k}" aria-label="${esc(r.na)}の書きかけに戻す"`)}
    <small role="status" id="stt-limit-${r.k}"></small>
    <div class="stt-err" id="stt-e-${r.k}" role="alert"></div></div>`).join('');
  return `<div class="stt-yue"><h3>${esc(a.na)}</h3>${IP?'':'<a href="#settei/ai">役目の一覧へ</a>'}</div>
    <div class="stt-itsu">${esc(a.itsu)}</div><div class="stt-kawari"></div>
    <div class="stt-yera"></div>
    <div class="stt-yue"><h4>プロンプト</h4><div class="stt-mae"></div></div>
    <div class="stt-mihon"></div>
    <div class="stt-ranl">${l}</div>
    <div class="stt-ai-msg" aria-live="polite"></div>
    <div class="stt-yshita">
      ${a.jidou?`<span>${sttAiBtn('tamesu','試す')}<small class="stt-ryou"></small></span>`:''}
      <span><small class="stt-mada" aria-live="polite"></small>${sttAiBtn('bun','保存')}</span>
    </div><div class="stt-kotae" aria-live="polite"></div>`;
}

function sttAiDame(y,w,ran={}){
  STT.aiErrors.set(y,{w,ran});
  if (sttYaku()===y) sttAiShirase(y);
}

function sttAiShirase(y){
  const q = $('.stt-ku[data-stt=ai]');
  if (!q || sttYaku()!==y) return;
  const err = STT.aiErrors.get(y);
  const a = q.querySelector('.stt-ai-msg') || q.querySelector('.stt-ai-ue');
  irekae(a,err ? `<div class="stt-shippai stt-err"><span>${esc(err.w)}</span>${sttAiBtn('kesu','×','aria-label="エラーを閉じる"')}</div>` : '');
  if (!q.querySelector('.stt-kaku')) return;
  for (const e of q.querySelectorAll('.stt-kaku')) {
    const w = err?.ran?.[e.dataset.ran] || '';
    e.setAttribute('aria-invalid',w?'true':'false');
    const p = $('#stt-e-'+e.dataset.ran);
    if (p.textContent!==w) p.textContent = w;
    const limit = $('#stt-limit-'+e.dataset.ran), s = sttManpai(y,e.dataset.ran);
    if (limit.textContent!==s) limit.textContent = s;
    limit.hidden = !s;
  }
  const d = sttKakikake(y), saki = d && d.han !== STT.ai.han;
  irekae($('.stt-mada'), d ? '保存していない' : '');
  const b = STT.aiMachi.get(y);
  for (const e of q.querySelectorAll('button[data-yact]')) {
    const k = e.dataset.yact;
    e.disabled = !!b && ['tamesu','modosu','kakimodosu','bun'].includes(k);
    if (k==='kakimodosu') {
      const ran = e.dataset.ran;
      e.hidden = sttKakiMae(sttModoshi(y)[ran],$('#stt-'+ran).value)===undefined;
    }
    if (k==='bun') e.textContent = b==='bun'?'保存中':'保存';
    if (k==='tamesu') e.textContent = b==='tamesu'?'試行中':'試す';
  }
  const h = STT.aiHikaku.get(y);
  const diff = h && d ? `<section><h4>保存されている文</h4>${sttRan(h).map(r=>`<b>${esc(r.na)}</b><p>${esc(r.w||'なし')}</p>`).join('')}
    ${sttAiBtn('toji','比較を閉じる')}</section>` : '';
  irekae($('.stt-mihon'),diff || (saki || (d && err?.saki) ? sttAiBtn('hikaku','保存されている文を見る') : ''));
  const r = STT.aiKekka.get(y);
  irekae($('.stt-kotae'),r ? `<h4>試した結果</h4>${r.l.map(([n,w,u])=>`<p><b>${esc(n)}</b> → ${esc(w)}${u?' ('+esc(u)+')':''}</p>`).join('')}` : '');
}

function sttIreru(x,d,force=false){
  const box = $('.stt-ranl');
  if (!box) return;
  // 欄ごとに異なる版を混ぜない。書き始めていなくても、フォーカス中は組ごと保つ。
  if (!force && document.activeElement?.matches?.('.stt-ran .stt-kaku')) return;
  const han = String(d?.han ?? x.han);
  for (const r of sttRan(x)) {
    const f = $('#stt-'+r.k);
    f.closest('.stt-ran').querySelector('.stt-atarashii').hidden = !r.atarashii;
    // 一時的な初期値から戻る時は、同じ版番号でも読み直す。
    const onaji = f.dataset.han===han && f.dataset.akenai===String(!!x.akenai);
    if (!force && (onaji || f===document.activeElement)) continue;
    f.dataset.akenai = String(!!x.akenai);
    const w = d?.bun[r.k] ?? d?.tasu[r.k] ?? r.w;
    if (f.value!==w) f.value = w;
    f.dataset.han = han;
  }
}

function sttBunIma(x){
  const a = l=>Object.fromEntries(l.map(r=>[r.k,$('#stt-'+r.k).value]));
  return {han:Number($('.stt-kaku').dataset.han),bun:a(x.ran),tasu:a(x.tasu)};
}

function sttFukkyuu(x){
  if (x.akenai) return '<div class="stt-err">設定を開けないので、初めの設定で動かしている</div>';
  if (!x.kowareta) return '';
  const w = x.fukkyuu==='ichibu' ? '設定の一部を読めなかったので、その部分だけ初めの設定で動かしている'
    : x.fukkyuu==='matsu' ? '1 つ前の設定を開けない。少し待って設定を開き直す'
    : '設定のファイルを読めなかったので、初めの設定で動かしている。';
  const b = x.fukkyuu==='mae' ? sttAiBtn('mae','1 つ前の設定に戻す')
    : x.fukkyuu==='hajime' ? sttAiBtn('hajime','初めの設定で保存し直す') : '';
  return '<div class="stt-err">'+w+b+'</div>';
}

function sttAiEgaku(){
  const x = STT.ai, y = sttYaku(), q = $('.stt-ku[data-stt=ai]');
  if (y===null || !q) return;
  if (!q.querySelector('.stt-ai-ue')) q.innerHTML = '<div class="stt-ai-ue" role="alert"></div><div class="stt-koware"></div><div class="stt-ybody"></div>';
  if (!x || (y && y!==x.y)) return sttAiShirase(y);
  if (x.y && y && STT.aiHikaku.get(y)?.han!==x.han) STT.aiHikaku.delete(y);
  const root = $('.stt-naka'), top = root.scrollTop, f = document.activeElement;
  const key = q.contains(f) && (f.id ? '#'+f.id : f.getAttribute('href') ? `a[href="${f.getAttribute('href')}"]` : '');
  irekae($('.stt-koware'),sttFukkyuu(x));
  const a = x.l.find(z=>z.y===y);
  if (!a) {
    irekae($('.stt-ybody'),sttYakumeL(x));
  } else {
    const b = $('.stt-ybody');
    if (!b.querySelector('.stt-kaku')) b.innerHTML = sttKakuHtml(x,a);
    irekae($('.stt-kawari'),sttSaigo(a)+sttHojo(a.kawari));
    irekae($('.stt-yera'),sttYakuEra(x,a));
    const r = $('.stt-ryou');
    if (r) r.textContent = sttMoNa(x,STT.era[y])+'で 1 回動かす';
    irekae($('.stt-mae'),x.mae.length ? `<label>前の文<select id="stt-mae"><option value="">日時を選ぶ</option>${x.mae.map(t=>`<option value="${t}">${sttHi(t)}</option>`).join('')}</select></label>` : '');
    sttIreru(x,sttKakikake(y));
  }
  sttAiShirase(y);
  if (key && !f.isConnected) q.querySelector(key)?.focus({preventScroll:true});
  root.scrollTop = top;
}

async function sttAiYomu(){
  const y = sttYaku() || '', n = ++STT.aiYomi;
  try {
    const x = await totte('api/settei/ai'+(y?'?y='+y:''),{signal:AbortSignal.timeout(15000)});
    if (n!==STT.aiYomi) return;
    if (!x?.l) throw Error();
    STT.ai = x;
    let change = false;
    for (const a of x.l) {
      if (STT.aiHozon.has(a.y)) continue;
      if (String(STT.era[a.y])!==String(a.era)) change = true;
      STT.era[a.y] = a.era;
    }
    if (sttYaku()!==null) sttAiEgaku();
    else if (change && R().v==='goal') draw(1);
  } catch {
    if (n===STT.aiYomi && sttYaku()!==null) {
      sttAiDame(y,'設定を読めなかった。接続を確かめてもう一度開く');
      sttAiEgaku();
    }
  } finally {
    // ファイルが開けるようになっても設定の版は変わらない。表示中だけ読み直す。
    if (n===STT.aiYomi && STT.ai?.akenai && sttYaku()!==null) {
      setTimeout(()=>{
        if (n===STT.aiYomi && sttYaku()!==null) return sttAiYomu();
      },3000);
    }
  }
}

function sttAiAwase(r,kawaru){
  if (IP && document.body.dataset.sttKaki && document.body.dataset.sttKaki!==sttYaku()) {
    delete document.body.dataset.sttKaki;
  }
  if (r.v==='goal' && r.a==='seiri' && STT.kimari) {
    const b = $('.mz-km [data-i=kimari]');
    if (b) {
      STT.kimari = false;
      b.focus({preventScroll:true});
      b.scrollIntoView({block:'start'});
    }
  }
  if (sttYaku()===null) return;
  if (kawaru || !$('.stt-ai-ue')) {
    sttAiEgaku();
    sttAiYomu();
  }
}

/* 同じ役目で続けて変えたときは選んだ順に届け、遅く着いた返事で巻き戻さない。 */
async function sttEraOku(y,e){
  STT.era[y] = e;
  const before = STT.aiHozon.get(y);
  const p = (before || Promise.resolve()).then(()=>sttAiPost('era',{y,era:e}));
  STT.aiHozon.set(y,p);
  if (sttYaku()===y) {
    STT.aiKekka.delete(y);
    sttAiEgaku();
  } else draw(1);
  const r = await p;
  if (STT.aiHozon.get(y)!==p) return;
  STT.aiHozon.delete(y);
  if (!r.ok) {
    if (sttYaku()===y) sttAiDame(y,r.w);
    else shirase({w:esc(r.w),dame:1});
  }
  await sttAiYomu();
}

async function sttAiPost(k,o){
  try { return await okuruS('api/settei/'+k,o); }
  catch { return {ok:false,w:'設定の答えが届かなかった。接続を確かめて、もう一度試す'}; }
}

function sttAiInput(){
  const x = STT.ai, y = x.y;
  STT.aiKekka.delete(y);
  const d = sttBunIma(x);
  sttKakiOku(y,{...d,te:sttTe(x,d)});
  sttAiShirase(y);
}

async function sttAiKako(y,t){
  const mae = !!t;
  try {
    const x = await totte('api/settei/ai?y='+y+(mae?'&mae='+encodeURIComponent(t):''));
    if (y!==sttYaku()) return;
    if (!x.ran) return sttAiDame(y,x.w);
    const d = sttBunIma(x);
    if (STT.ai?.y!==y) return;
    d.te = sttTe(STT.ai,d);
    if (mae) {
      d.te = d.te.filter(k=>sttRan(x).some(r=>r.k===k && r.w===(d.bun[k] ?? d.tasu[k])));
      sttModoshiHikae(STT.ai,d,Object.fromEntries(sttRan(x).map(a=>[a.k,a.w])));
      for (const a of x.ran) d.bun[a.k] = a.w;
      for (const a of x.tasu) d.tasu[a.k] = a.w;
      STT.aiKekka.delete(y);
    } else {
      STT.aiHikaku.set(y,x);
      STT.ai = x;
      d.han = x.han;
    }
    sttKakiOku(y,d);
    sttIreru(x,d,true);
    sttAiShirase(y);
    if (!mae) $('.stt-mihon').scrollIntoView({block:'nearest'});
  } catch { sttAiDame(y,'文を読めなかった。接続を確かめて、もう一度試す'); }
}

async function sttAiSuru(k,y,ran){
  if (STT.aiMachi.has(y)) return;
  const fukkyuu = k==='mae' || k==='hajime';
  const x = STT.ai, d = fukkyuu ? {} : sttBunIma(x);
  const o = fukkyuu ? {} : k==='modosu' ? {y,han:d.han,ran} : {y,...d};
  if (k==='tamesu') o.era = STT.era[y];
  STT.aiMachi.set(y,k);
  STT.aiKekka.delete(y);
  sttAiShirase(y);
  const r = await sttAiPost(k,o);
  STT.aiMachi.delete(y);
  if (!r.ok) {
    sttAiDame(y,r.w || '保存できなかった',r.ran);
    if (r.k==='saki') {
      STT.aiErrors.get(y).saki = true;
      await sttAiYomu();
    }
    if (sttYaku()===y) {
      const f = $('.stt-kaku[aria-invalid=true]');
      if (f) { f.focus(); f.scrollIntoView({block:'center'}); }
      else $('.stt-ai-msg,.stt-ai-ue .stt-shippai')?.scrollIntoView({block:'nearest'});
    }
    return;
  }
  if (k==='tamesu') {
    if (sttYaku()===y && JSON.stringify(sttBunIma(x))===JSON.stringify(d) && o.era.join()===STT.era[y].join()) {
      STT.aiKekka.set(y,r);
      sttAiShirase(y);
      $('.stt-kotae').scrollIntoView({block:'nearest'});
    } else sttAiShirase(y);
    return;
  }
  if (!fukkyuu) {
    const z = sttKakikake(y) || d;
    z.te = sttTe(x,z);
    if (k==='modosu') {
      const a = sttRan(x).find(a=>a.k===ran);
      const l = ran in z.bun ? 'bun' : 'tasu';
      if (z[l][ran]===d[l][ran]) {
        sttModoshiHikae(x,d,{[ran]:a.hajime});
        z[l][ran] = a.hajime;
        z.te = z.te.filter(n=>n!==ran);
      }
    } else if (k==='bun') {
      const h = sttModoshi(y);
      // 読み直しに失敗していても、今回サーバーが受け取った文だけは分かる。
      for (const {k} of sttRan(x)) {
        const w = d.bun[k] ?? d.tasu[k];
        if ((z.bun[k] ?? z.tasu[k])===w) z.te = z.te.filter(n=>n!==k);
        if (!h[k]) continue;
        const l = h[k].l.filter(a=>a!==w);
        if (l.length) h[k] = {l};
        else delete h[k];
      }
      sttModoshiOku(y,h);
    }
    const changed = sttRan(x).some(a=>{
      const l = a.k in z.bun ? 'bun' : 'tasu';
      return z[l][a.k] !== (k==='bun' ? d[l][a.k] : a.k===ran ? a.hajime : a.w);
    });
    const nokori = changed ? {...z,han:r.han} : null;
    sttKakiOku(y,nokori);
    STT.aiHikaku.delete(y);
    // 読み直しを待つ間にも、版と欄の中身をそろえておく。
    for (const a of sttRan(x)) {
      if (k==='bun') a.w = d.bun[a.k] ?? d.tasu[a.k];
      else if (a.k===ran) a.w = a.hajime;
    }
    x.han = r.han;
    if (sttYaku()===y && STT.ai?.y===y && STT.ai.han<=r.han) {
      STT.ai = x;
      sttIreru(x,nokori,true);
      sttAiShirase(y);
    }
  }
  await sttAiYomu();
}

document.addEventListener('input',e=>{
  if (e.target.matches('.stt-ran .stt-kaku')) sttAiInput();
});
// 保存を押す途中でフォーカスが外れても、役目を離れるまでは高さを変えない。
document.addEventListener('focusin',e=>{
  if (IP && sttYaku() && e.target.matches('.stt-ran .stt-kaku')) document.body.dataset.sttKaki = sttYaku();
});
document.addEventListener('focusout',e=>{
  if (e.target.matches('.stt-ran .stt-kaku')) setTimeout(()=>{
    if (sttYaku() && STT.ai?.y===sttYaku() && !sttKakikake(STT.ai.y)) sttIreru(STT.ai,null);
  },0);
});
document.addEventListener('change',e=>{
  const y = sttYaku(), v = e.target.value;
  if (!y || !e.target.closest('.stt-ybody')) return;
  if (e.target.id==='stt-mae' && v) {
    e.target.value = '';
    sttAiKako(y,v);
  } else if (e.target.id==='stt-mo') {
    const [a,m] = v.split('|'), r = STT.ai.moderu[a].mo.find(t=>t[0]===m);
    const ef = STT.era[y][2];
    sttEraOku(y,[a,m,r[3].includes(ef)?ef:r[2]]);
  } else if (e.target.id==='stt-ef') sttEraOku(y,[...STT.era[y].slice(0,2),v]);
});
document.addEventListener('click',e=>{
  const b = e.target.closest('[data-yact]');
  if (!b || b.disabled) return;
  const y = sttYaku(), k = b.dataset.yact;
  if (k==='kimari') {
    MZ.ake.add('kimari');
    STT.kimari = true;
  } else if (k==='kesu') {
    STT.aiErrors.delete(y);
    sttAiShirase(y);
  } else if (k==='toji') {
    STT.aiHikaku.delete(y);
    sttAiShirase(y);
  } else if (k==='kakimodosu') {
    sttKakiModosu(STT.ai,b.dataset.ran);
  } else if (k==='hikaku') sttAiKako(y,'');
  else if (['modosu','mae','hajime','bun','tamesu'].includes(k)) sttAiSuru(k,y,b.dataset.ran);
});

/* タスク分けのボタンは PC と iPhone のどちらも wakeB で作る。 */
function sttTaskEra(wait){
  const [a,m,e] = sanEra('taskwake'), ef = moMei(a,m)?.[3] || [], d = wait?' disabled':'';
  const sel = ['Claude','Codex'].map(k=>`<optgroup label="${k}">${optMo(moL(k).map(r=>[k+'|'+r[0],r[1]]),a+'|'+m,k)}</optgroup>`).join('');
  return `<span class="stt-task"><select aria-label="タスク分けの AI とモデル" data-wake="mo"${d}>${sel}</select>
    <select aria-label="タスク分けの effort" data-wake="ef"${ef.length?d:' disabled'}>${opt([['',ef.length?'既定':'effort なし'],...ef.map(w=>[w,w])],e)}</select></span>`;
}

document.addEventListener('change',e=>{
  const k = e.target.dataset.wake;
  if (!k) return;
  const [a,m,ef] = sanEra('taskwake'), v = e.target.value;
  if (k==='ef') return sttEraOku('taskwake',[a,m,v]);
  const [ai,mo] = v.split('|'), l = moMei(ai,mo);
  sttEraOku('taskwake',[ai,mo,l[3].includes(ef)?ef:l[2]]);
});
