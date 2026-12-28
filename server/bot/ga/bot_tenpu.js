/* 画像を落とす・貼る操作は、本番ではどこへ落としてもセッション用の欄に付く。
   bot を開いているときは、裏に隠れた欄へ送らない。文字はそのまま貼れる。 */
for (const name of ['paste', 'dragenter', 'dragover', 'drop']) {
  window.addEventListener(name, e => {
    if (!document.body.classList.contains('bz') || e.target.closest?.('dialog')) return;
    const d = e.clipboardData || e.dataTransfer;
    if (!d?.files?.length && !Array.from(d?.types || []).includes('Files')) return;
    e.stopPropagation();
    if (name !== 'paste' || !Array.from(d.types).includes('text/plain')) e.preventDefault();
  }, true);
}
