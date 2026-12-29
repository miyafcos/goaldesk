/* 容量整理は PC に登録済みの一つの処理を操作する。AI の会話・権限・宛先とは分ける。 */
;(() => {
  const {S,esc,route,post,back} = BZ;
  const title = '容量整理Bot';
  const icon = `<svg class="sb-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 14 5.3 5.8A2 2 0 0 1 7.2 4.4h9.6a2 2 0 0 1 1.9 1.4L21 14"/><rect x="3" y="12.4" width="18" height="7.2" rx="2.1"/><path d="M6.5 16h.5m3.2 0h.5m4.4 0h2.6"/></svg>`;
  const count = n => Number(n).toLocaleString('ja-JP');
  const gib = n => (n/1073741824).toFixed(2)+' GiB';
  const size = n => n >= 1073741824 ? gib(n) : n >= 1048576 ? (n/1048576).toFixed(1)+' MiB' : count(n)+' B';
  const date = v => {
    const d = new Date(v);
    return v && !isNaN(+d) ? `${d.getMonth()+1}/${d.getDate()} ${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}` : '未定';
  };
  const group = x => ({'c-trials':'C の試験ビルド','d-bench':'D の速度試験','d-kit':'D の開発テスト',
    'd-records':'D の試験記録','claude-history':'Claude の会話履歴','codex-history':'Codex の会話履歴',
    'd-outbox':'D の退避待ち','c-outbox':'C の退避待ち'})[x] || (x?.startsWith('d-kitfix') ? 'D の動作試験' : '容量整理');
  const phases = {packing:'まとめています',uploading:'保存中',downloading:'取り出して照合中',releasing:'照合済みの分を整理中'};
  let data = {}, error = false, asking = '', loading = false, timer = 0, seq = 0;
  const here = () => S.live && route().v === 'bot' && S.data?.storage && !document.hidden;
  function tick(ms) {
    if (timer || !here()) return;
    timer = setTimeout(() => { timer = 0; if (here()) read(); },ms);
  }
  async function read() {
    if (asking || loading || !here()) return;
    clearTimeout(timer); timer = 0;
    const id = ++seq;
    loading = true;
    try {
      const r = await BZ.totteku('/api/bot/storage');
      if (id !== seq) return;
      if (!r || typeof r.paused !== 'boolean') throw Error();
      data = r; error = false;
    } catch { if (id === seq) error = true; }
    finally {
      loading = false;
      if (here()) {
        tick(data.busy ? 1250 : route().a === 'storage' ? 12500 : 30000);
        BZ.paint();
      }
    }
  }
  async function storageAction(a) {
    if (a === 'refresh') { await read(); return; }
    if (!['pause','resume','run'].includes(a) || asking || route().a !== 'storage') return;
    ++seq; clearTimeout(timer); timer = 0; asking = a; BZ.paint();
    try {
      const r = await post({k:'storage',b:'storage',action:a});
      if (r?.storage) data = {...data,...r.storage};
    } finally {
      asking = ''; clearTimeout(timer); timer = 0; tick(350); BZ.paint();
    }
  }
  const state = () => {
    if (error || data.stale) return ['bad','状態を取得できません'];
    if (asking === 'pause') return ['off','停止を依頼中'];
    if (asking || ['run','resume'].includes(data.busy)) return ['on','起動を依頼中'];
    if (data.paused) return ['off',data.task?.running ? '停止待ち' : '一時停止中'];
    if (!data.task) return ['off','確認中'];
    if (data.task.running) return ['on','処理中'];
    if (!data.task.enabled) return ['off','自動実行は無効'];
    if (data.issues.length || data.pending) return ['bad','再試行待ち'];
    return ['on','次回待ち'];
  };
  function storageRow() {
    if (!loading) tick(data.updated || error ? 12500 : 0);
    const [kind,w] = state(), link = `href="#bot/storage"${route().a === 'storage' ? ' aria-current="true"' : ''}`;
    const dot = `<span class="sb-dot sb-${kind}" role="img" aria-label="${w}"></span>`;
    const fresh = !error && !data.stale && data.updated;
    const when = fresh ? `<time>${BZ.time(data.updated)} 時点</time>` : '';
    const space = fresh && data.space?.C ? '　C の空き '+gib(data.space.C.free) : '';
    return IP ? `<li class="nr-storage"><a class="bz-lb sb-mobile" ${link}>${icon}<span class="bz-l1"><b>${title}</b>${when}</span><small class="bz-l2">${dot}${w}${space}</small></a></li>` :
      `<li><a class="tk-lb sb-list" ${link} title="${title}　${w}${space}">${icon}<b>${title}</b>${dot}</a></li>`;
  }
  function line(k,v) { return `<div class="sb-line"><dt>${k}</dt><dd>${v}</dd></div>`; }
  function rules() {
    const r=data.rules, task=data.task;
    const destinations = r.drive.map(esc).join(' / ');
    const cycle=[task.logon && 'ログオン時',task.interval && task.interval+'分ごと'].filter(Boolean).join('、') || '定期実行なし';
    const history=r.days === r.codex_days ? `${r.days}日以上更新のない会話` : `Claude ${r.days}日、Codex ${r.codex_days}日`;
    const paths=(name,list) => `<section class="sb-path"><h3>${name}</h3>${list.map(p=>`<p>${esc(p)}</p>`).join('')}</section>`;
    return `<h2>自動整理の設定</h2><dl>
      ${line('実行',cycle + (task.enabled ? '' : '（無効）'))}
      ${line('保存先',`非共有の Google ドライブ<small>マイドライブ / ${destinations}</small>`)}
      ${line('会話履歴',history+'<small>移動した会話の再開には復元が必要です。</small>')}
      ${line('開発テスト',`指定した出力のうち、更新から${r.test_days}日以上`)}
      ${line('退避待ち',`最終更新から${r.outbox_hours}時間以上`)}
      ${line('PCからの削除','再取得して内容が一致したファイルのみ<small>使用中、更新されたファイル、リンクは残します。</small>')}
    </dl>${paths('退避待ちフォルダ',r.outboxes)}${paths('会話履歴の対象',r.history)}
    ${paths(`開発テストの対象（C は試験用の${r.trial_count}本、D は指定した試験のみ）`,r.tests)}`;
  }
  function disk(letter) {
    const d = data.space[letter], used = Math.max(0,Math.min(100,100*(1-d.free/d.total)));
    return `<div class="sb-disk"><div><b>${letter} の空き</b><strong>${gib(d.free)}</strong></div>
      <div class="sb-meter" role="meter" aria-label="${letter} の使用率" aria-valuenow="${used.toFixed(1)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${used.toFixed(2)}%"></i></div>
      <small>全 ${gib(d.total)}　使用率 ${used.toFixed(1)}%</small></div>`;
  }
  function dashboard() {
    const t=data.task, disabled=asking || data.busy || data.stale || error;
    const action=(a,w,off,c='')=>`<button type="button" class="bt ${c}" data-a="storage" data-v="${a}"${off ? ' disabled' : ''}>${w}</button>`;
    const paused=data.paused;
    const commands=paused ? action('resume','再開する',disabled || !t.enabled,'teib') :
      action('run','今すぐ実行',disabled || t.running || !t.enabled,'teib') + action('pause','一時停止',asking || data.stale || error || !t.enabled || ['resume','run'].includes(data.busy));
    const active=t.running && !error && !data.stale ? data.active.map(x=>line(group(x.group),`${x.count ? count(x.count)+'件　' : ''}${phases[x.phase]}`)).join('') : '';
    const issues=data.issues.map(x => group(x.group)+(x.phase==='source_unavailable' ? 'の場所を確認できません' : x.phase==='history_error' ? 'の圧縮を確認できません' : 'は次回再試行します'));
    const pending=data.pending && !t.running && !paused ? `未完了の ZIP ${data.pending}本` : '';
    const note=[data.notice, ...issues, pending].filter(Boolean).map(x=>`<p>${esc(x)}</p>`).join('');
    return `<div class="sb-control"><span>${paused ? '自動整理を一時停止' : t.enabled ? '次の起動予定　'+date(t.next) : 'Windows のタスクが無効です'}</span><div>${commands}</div></div>
      ${note ? `<div class="sb-note" role="status">${note}</div>` : ''}
      <div class="sb-disks">${disk('C')}${disk('D')}</div>
      ${active ? `<h2>処理中</h2><dl>${active}</dl>` : ''}
      <h2>移動済み</h2><div class="sb-total"><b>${count(data.files)}件</b>　元の合計 ${size(data.bytes)}　<small>照合済みの ZIP ${count(data.parts)}本</small></div>
      <h2>最近の移動</h2>${data.recent.length ? `<ul>${data.recent.map(x=>`<li class="sb-log"><time>${date(x.when)}</time><span>${group(x.group)}</span><b>${count(x.removed)}件</b><span>${size(x.bytes)}</span></li>`).join('')}</ul>` : '<p>まだ移動の記録はありません</p>'}`;
  }
  function storage() {
    if (!loading) tick(data.updated || error ? 12500 : 0);
    const [kind,w]=state(), set=route().b==='set';
    const summary=error || data.stale ? `<p class="sb-note" role="alert">${esc(data.notice || '接続を確認してください。')}${data.updated ? '　前回取得 '+date(data.updated) : ''}</p>` : '';
    return `<div class="bz-w sb-page" data-sc="w"><div class="sb-body">
      ${IP ? back('bot','bot 一覧') : ''}
      <div class="sb-title">${icon}<h1>${title}</h1><span class="sb-state sb-${kind}" role="status">${w}</span></div>
      <div class="sb-tabs"><a href="#bot/storage" ${!set ? 'aria-current="page"' : ''}>稼働状況</a><a href="#bot/storage/set" ${set ? 'aria-current="page"' : ''}>設定</a>
      <button type="button" data-a="storage" data-v="refresh"${loading || data.busy ? ' disabled' : ''}>${loading || data.busy ? '確認中' : '更新'}</button></div>
      ${summary}${data.updated ? (set ? rules() : dashboard())+`<p class="sb-time">${date(data.updated)} 時点</p>` : !summary ? '<p class="bz-cc">稼働状況を確認しています</p>' : ''}
    </div></div>`;
  }
  Object.assign(BZ,{storage,storageRow,storageAction});
})();
