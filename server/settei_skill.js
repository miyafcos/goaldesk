/* skill の元の手順と、Codex に置く案内を分けて表示する。 */
function sttSkGyou(a,setsumei){
  const n = esc(a.n);
  const botan = a.oku || a.hazusu ? `<button class="stt-btn" type="button" data-skact="${a.oku?'oku':'hazusu'}" data-n="${n}" aria-describedby="sk-${n}">${a.oku?'Codex に置く':'外す'}</button>` : '';
  const path = !IP && a.saki ? `<details><summary aria-label="${n} の置き場">置き場</summary>${a.moto?`<span>元　${esc(a.moto)}</span>`:''}<span>Codex　${esc(a.saki)}</span></details>` : '';
  const riyuu = a.riyuu ? `<small>${esc(a.riyuu)}</small>` : '';
  const state = v => `<b class="${v==='使える'?'stt-sk-ok':'stt-sk-nai'}">${esc(v)}</b>`;
  return `<tr data-sk="${n}"><th scope="row" id="sk-${n}">${n}${path}${setsumei?'':riyuu}</th>
    ${setsumei?`<td class="stt-sk-what">${esc(a.w)}${riyuu}</td>`:''}
    <td class="stt-sk-state"><span>Claude・claude-codex・Grok</span>${state(a.claude)}</td>
    <td class="stt-sk-state"><span>Codex</span>${state(a.codex)}${botan}</td></tr>`;
}

function sttSkHtml(x){
  function hyo(k,dai,l,hojo=''){
    const setsumei = l.some(a=>a.w);
    return `<h3 id="stt-skh-${k}">${dai}</h3>${hojo}
      <table aria-labelledby="stt-skh-${k}"><thead><tr><th scope="col">skill</th>${setsumei?'<th scope="col">できるようになる事</th>':''}<th scope="col">Claude・claude-codex・Grok</th><th scope="col">Codex</th></tr></thead>
        <tbody>${l.map(a=>sttSkGyou(a,setsumei)).join('')}</tbody></table>`;
  }
  return hyo('l','GoalDesk と一緒に使う skill',x.l,'<p>agy　GoalDesk から頼めば使える</p>') +
    (x.hoka.length?hyo('hoka','ほかに Codex に無い skill',x.hoka):'') +
    (x.oita.length?hyo('oita','GoalDesk から Codex に置いた skill',x.oita):'');
}

function sttSkDame(q,w){
  irekae(q.querySelector('[role=alert]'),w?`<div class="stt-shippai"><span>${esc(w)}</span><button type="button" class="stt-btn stt-kesu" data-skact="kesu" aria-label="エラーを閉じる">×</button></div>`:'');
}

async function sttSkYomu(focus){
  const q = $('.stt-ku[data-stt=skill]');
  if (!q || STT.skMachi) return;
  if (!q.firstChild) q.innerHTML = '<div role="alert"></div><div class="stt-sk"></div>';
  const id = STT.skYomi = {};
  try {
    const x = await totte('api/settei/skill?tan='+(IP?'iPhone':'PC'),{signal:AbortSignal.timeout(10000)});
    if (STT.skYomi!==id || !q.isConnected) return;
    if (!x.ok) return sttSkDame(q,x.w);
    const m = q.lastElementChild, b = document.activeElement;
    const n = focus || b?.closest('[data-sk]')?.dataset.sk;
    const key = b?.matches('summary') ? 'summary' : 'button';
    const l = [...m.querySelectorAll('details[open]')].map(d=>d.closest('tr').dataset.sk);
    irekae(m,sttSkHtml(x));
    for (const a of l) m.querySelector(`[data-sk="${CSS.escape(a)}"] details`)?.setAttribute('open','');
    if (n && (focus || !b?.isConnected)) m.querySelector(`[data-sk="${CSS.escape(n)}"] ${key}`)?.focus();
  } catch {
    if (STT.skYomi===id) sttSkDame(q,'置き場を読めない');
  }
}

document.addEventListener('click',async e=>{
  const b = e.target.closest('[data-skact]');
  if (!b || e.detail>1) return;
  const q = b.closest('.stt-ku'), {skact:k,n} = b.dataset;
  if (k==='kesu') return sttSkDame(q,'');
  if (STT.skMachi) return;
  STT.skYomi = null;
  const label = b.textContent;
  STT.skMachi = b.disabled = true;
  b.textContent = k==='oku' ? '置いている' : '外している';
  try {
    const r = await okuruS('api/settei/'+k,{n});
    if (!r.ok) sttSkDame(q,r.w);
  } catch { sttSkDame(q,'結果が返ってこない。置き場を確かめる'); }
  finally {
    b.textContent = label;
    STT.skMachi = b.disabled = false;
    sttSkYomu(q.isConnected ? n : '');
  }
});
