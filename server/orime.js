/* 文節で折り返す。Edge と Chrome は word-break:auto-phrase だけで済む。
   Safari には無いので、折り返してよい所に見えない字 (U+200B) を入れ、ほかの所では折り返さない (.ori)。
   <wbr> を使わないのは、字が要素ごとに分かれ、読み上げが細切れになるため。
   AI が書いた文と、本人の言葉の引用は、本文なのでふつうに折り返す (pc.css で word-break:normal の所と同じ) */
const setsu = (() => {
  if (CSS.supports('word-break', 'auto-phrase') || !window.Intl?.Segmenter) return () => {};
  const SG = new Intl.Segmenter('ja', {granularity:'word'}), ZW = '\u200b';
  const TOBASU = '.cb-in,[data-ba],[data-itsu],svg,math,script,style,textarea,select,.kt q,.ka q,.me p', tobasu = e => e.closest(TOBASU) || (e.closest('.naka,.an') && !e.closest('th,td,caption,.atama'));
  const JOSHI = /^[がをはにでともへのや]$/, TSUKU = /^(つい|よっ|より|よる|とっ|おい|し|する|なら|さえ|しか|まで|から|だけ|ほど|な[いくかっ]|あ[るりっ]|い[るたっ]|くる|きた|です|ます|でき|ため|よう|こと|もの|とき|ところ|ごと|など|ばかり|くらい|ぐらい)/;
  /* 前の語 a と次の語 b の間で折り返してよいか */
  const yoi = (a, b) => {
    if (!a || !b || /^[\s、。・」』）)！？!?…ー〜～%％]/.test(b)) return false;
    if (/[、。・！？!?…]$/.test(a)) return true;
    if (/^[「『（(]/.test(b)) return !/[「『（(\s\d]$/.test(a);
    if (/^[おご]$/.test(a) || !/[ぁ-ん」』）)]$/.test(a)) return false;
    return !/^[ぁ-ん]/.test(b) || (JOSHI.test(a) && b.length > 1 && !TSUKU.test(b));
  };
  const go1 = s => [...SG.segment(s)].map(x => x.segment);
  const ji = n => {
    const e = n.parentElement;
    if (!e || n.data.includes(ZW) || !/[ぁ-んァ-ヶ一-龠]/.test(n.data) || tobasu(e)) return;
    /* 探した言葉の印 (mark) の前後は、つないで見る */
    const m = e.nodeName === 'MARK' ? e : n.previousSibling?.nodeName === 'MARK' ? n : null, t = m?.previousSibling;
    const l = go1(n.data), s = (t && yoi(go1(t.textContent.replaceAll(ZW, '')).at(-1), l[0]) ? ZW : '') + l.map((b, i) => (i && yoi(l[i - 1], b) ? ZW : '') + b).join('');
    /* 会話の表のセルと題は、切れ目が無くても、言葉の途中で折らない (入らない表は osu.js の tateru が縦に並べる) */
    if (s === n.data) { if (e.closest('.an th,.an td') || (/^(B|H1|H2|H3)$/.test(e.nodeName) && !e.closest('.naka,.an'))) e.classList.add('ori'); return; }
    (m && m === e ? e.parentElement : e).classList.add('ori'); n.data = s;
  };
  const f = r => {
    if (r.nodeType === 3) return ji(r);
    if (r.nodeType !== 1 || r.closest(TOBASU)) return;
    const w = document.createTreeWalker(r, NodeFilter.SHOW_TEXT); while (w.nextNode()) ji(w.currentNode);
  };
  f(document.body); new MutationObserver(l => l.forEach(r => r.addedNodes.forEach(f))).observe(document.body, {childList:true, subtree:true});
  return f;
})();
