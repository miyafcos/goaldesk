/* HTML の成果物の頭に足す。切り離した枠の中では localStorage が使えないので、代わりを置く。
   中身は外側の画面が預かる。開くときに枠の名前 (window.name) で受け取り、変わるたびに渡すので、選んだ答えやメモは、ほかの件へ移っても残る */
(() => {
  try { localStorage.length; return; } catch { /* 切り離した枠の中 */ }
  const tana = (M, oku) => { const F = {getItem:k => M.get(String(k)) ?? null, setItem:(k, v) => { M.set(String(k), String(v)); oku(); }, removeItem:k => { M.delete(String(k)); oku(); }, clear:() => { M.clear(); oku(); }, key:n => [...M.keys()][n] ?? null};
    return new Proxy({}, {get:(_, k) => k === 'length' ? M.size : F[k] ?? M.get(k), has:(_, k) => k in F || M.has(k), set:(_, k, v) => (F.setItem(k, v), true), deleteProperty:(_, k) => (F.removeItem(k), true), ownKeys:() => [...M.keys()], getOwnPropertyDescriptor:(_, k) => M.has(k) ? {value:M.get(k), writable:true, enumerable:true, configurable:true} : undefined}); };
  const M = new Map(); try { Object.entries(JSON.parse(window.name || '{}')).forEach(([k, v]) => M.set(k, String(v))); } catch { /* 前の分は無い */ }
  let t = 0; const oku = () => { const m = Object.fromEntries(M); window.name = JSON.stringify(m); clearTimeout(t); t = setTimeout(() => parent.postMessage({aka:4, m}, '*'), 150); };
  Object.defineProperty(window, 'localStorage', {value:tana(M, oku), configurable:true}); Object.defineProperty(window, 'sessionStorage', {value:tana(new Map(), () => {}), configurable:true});
})();
