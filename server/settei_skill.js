/* skill の元の手順と、Codex に置く案内を分けて表示する。 */
function sttSkGyou(a){
  const n = esc(a.n);
  const botan = a.oku || a.hazusu ? `<button class="stt-btn" type="button" data-skact="${a.oku?'oku':'hazusu'}" data-n="${n}" aria-describedby="sk-${n}">${a.oku?'Codex に置く':'外す'}</button>` : '';
  const path = !IP && a.saki ? `<details><summary>置き場</summary>${a.moto?`<span>元　${esc(a.moto)}</span>`:''}<span>Codex　${esc(a.saki)}</span></details>` : '';
  return `<tr data-sk="${n}"><th scope="row" id="sk-${n}">${n}${path}</th>
    <td>${esc(a.w)}${a.riyuu?`<small>${esc(a.riyuu)}</small>`:''}</td>
    <td><span>Claude・claude-codex・Grok</span>${esc(a.claude)}</td>
    <td><span>Codex</span>${esc(a.codex)}</td><td>${botan}</td></tr>`;
}

function sttSkHtml(x){
  const hyo = l => `<table><thead><tr><th>skill</th><th>できるようになる事</th><th>Claude・claude-codex・Grok</th><th>Codex</th><th aria-label="操作"></th></tr></thead>
    <tbody>${l.map(sttSkGyou).join('')}</tbody></table>`;
  return `<h3>GoalDesk と一緒に使う skill</h3><p>agy　GoalDesk から頼めば使える</p>${hyo(x.l)}
    ${x.hoka.length?'<h3>ほかに Codex に無い skill</h3>'+hyo(x.hoka):''}
    ${x.oita.length?'<h3>GoalDesk から Codex に置いた skill</h3>'+hyo(x.oita):''}`;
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
  STT.skMachi = b.disabled = true;
  try {
    const r = await okuruS('api/settei/'+k,{n});
    if (!r.ok) sttSkDame(q,r.w);
  } catch { sttSkDame(q,'結果が返ってこない。置き場を確かめる'); }
  finally {
    STT.skMachi = b.disabled = false;
    sttSkYomu(q.isConnected ? n : '');
  }
});
