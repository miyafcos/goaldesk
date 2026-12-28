/* 土台: 時刻・字・アイコン・帯・縮小の絵 */
const IP = document.body.classList.contains('ip'), $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
/* 時刻は 12/8 の 0:00 からの分で持つ。BASE はその時刻の秒 (サーバーから受け取る) */
let BASE = 0, ZURE = 0;
const imaS = () => Date.now() / 1000 + ZURE, NOW = () => (imaS() - BASE) / 60, mi = s => (s - BASE) / 60;
/* 選択肢の名前から「(推奨)」を外す。おすすめは、ボタンの濃さと「おすすめ」の字で見せる */
const osuN = w => w.replace(/\s*[（(](?:推奨|おすすめ|Recommended)[）)]/gi, '');
const HI0 = t => Math.floor(t / 1440) * 1440, hiJ = t => new Date((BASE + HI0(t) * 60 + 43200) * 1000);
const YOBI = '日月火水木金土', wd = t => YOBI[hiJ(t).getDay()], yasumi = t => '土日'.includes(wd(t));
const dd = t => { const d = hiJ(t); return `${d.getMonth() + 1}/${d.getDate()}`; };
const hm = t => { const m = Math.floor(t) - HI0(t); return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`; };      // 12/8 より前は負の数で来る
const dt = t => `${dd(t)}(${wd(t)}) ${hm(t)}`;
/* 今日の物は時刻だけ、昨日より前は日付から */
const dtk = t => HI0(t) === HI0(NOW()) ? hm(t) : dt(t);
const naga = m => m < 1 ? '1分' : m < 60 ? `${Math.round(m)}分` : `${Math.floor(m / 60)}時間${Math.round(m % 60) ? Math.round(m % 60) + '分' : ''}`;
const byou = s => s < 60 ? `${Math.floor(s)}秒` : s >= 3600 ? `${Math.floor(s / 3600)}時間${Math.floor(s % 3600 / 60)}分` : `${Math.floor(s / 60)}分${String(Math.floor(s % 60)).padStart(2, '0')}秒`;
/* 動画の中の時刻 */
const byou2 = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
/* 日付に曜日を付ける */
const hi = s => esc(s || '').replace(/(^|[^\d/])(\d{1,2})\/(\d{1,2})(?![\d/(])/g, (a, p, m, d) => `${p}${m}/${d}(${YOBI[new Date(+m < 6 ? 2027 : 2026, m - 1, d).getDay()]})`);

const sv = (b, w = 16, c = '') => `<svg class="ic ${c}" width="${w}" height="${w}" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${b}</svg>`;
const IC = {
  you: sv('<circle cx="8" cy="8" r="5" fill="currentColor" stroke="none"/>', 16, 'c-you'), ok: sv('<path d="M3 8.5l3.2 3L13 4.5"/>'), x: sv('<path d="M4 4l8 8M12 4l-8 8"/>'), up: sv('<path d="M8 13V3M3.8 7.2L8 3l4.2 4.2"/>'),
  big: sv('<path d="M9.5 2.5h4v4M6.5 13.5h-4v-4M13.5 2.5L9 7M2.5 13.5L7 9"/>'), small: sv('<path d="M13 6.5H9.500V3M3 9.500h3.500V13M9.5 6.500L13.5 2.500M6.5 9.500l-4 4"/>'), back: sv('<path d="M10 3L5 8l5 5"/>'), next: sv('<path d="M6 3l5 5-5 5"/>'), find: sv('<circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.500L14 14"/>'),
  stop: sv('<rect x="4" y="4" width="8" height="8" rx="1"/>'), go: sv('<path d="M5 3.500l7 4.5-7 4.500z"/>'), clip: sv('<path d="M12.5 7.500l-5 5a3 3 0 01-4.2-4.200l5.5-5.500a2 2 0 012.8 2.800L6 11.200a1 1 0 01-1.4-1.400l4.6-4.6"/>'), pen: sv('<path d="M3 13l.8-3L11 2.800a1 1 0 011.4 0l.8.800a1 1 0 010 1.400L6 12.200z"/>'),
  copy: sv('<rect x="5.500" y="5.500" width="8" height="8" rx="1.500"/><path d="M3.500 10.500h-1v-8h8v1"/>'), talk: sv('<path d="M2.5 3.500h11v7.500H7L4 13.500V11H2.500z"/>'), wait: sv('<circle cx="8" cy="8" r="5.5"/><path d="M8 5v3l2 1.5"/>'), mada: sv('<circle cx="8" cy="8" r="1.5" fill="currentColor" stroke="none"/>'), plus: sv('<path d="M8 3v10M3 8h10"/>'), maru: sv('<circle cx="8" cy="8" r="4.8"/>')
};
/* 数と単位の間、「第」と数の間で折らない (元の名前は変えない) */
const tani = s => String(s).replace(/(\d) (?=[問件本枚通つ回点日版席℃]|週間|ページ|項目|単元|ファイル)/g, '$1\u00a0'), mei = s => tani(esc(s).replace(/第(\d)/g, '第\u2060$1'));
/* 会社のアイコン。Claude と Codex は、本人が 12/27 に貼った絵 (Claude の放射の印と OpenAI の印) の公式の形。u = 作業しているので動かす */
const AIMARK = {
  Claude: '<path fill="#d97757" d="M4.709 15.955l4.72-2.647.08-.23-.08-.128H9.2l-.79-.048-2.698-.073-2.339-.097-2.266-.122-.571-.121L0 11.784l.055-.352.48-.321.686.06 1.52.103 2.278.158 1.652.097 2.449.255h.389l.055-.157-.134-.098-.103-.097-2.358-1.596-2.552-1.688-1.336-.972-.724-.491-.364-.462-.158-1.008.656-.722.881.06.225.061.893.686 1.908 1.476 2.491 1.833.365.304.145-.103.019-.073-.164-.274-1.355-2.446-1.446-2.49-.644-1.032-.17-.619a2.97 2.97 0 01-.104-.729L6.283.134 6.696 0l.996.134.42.364.62 1.414 1.002 2.229 1.555 3.03.456.898.243.832.091.255h.158V9.01l.128-1.706.237-2.095.23-2.695.08-.76.376-.91.747-.492.584.28.48.685-.067.444-.286 1.851-.559 2.903-.364 1.942h.212l.243-.242.985-1.306 1.652-2.064.73-.82.85-.904.547-.431h1.033l.76 1.129-.34 1.166-1.064 1.347-.881 1.142-1.264 1.7-.79 1.36.073.11.188-.02 2.856-.606 1.543-.28 1.841-.315.833.388.091.395-.328.807-1.969.486-2.309.462-3.439.813-.042.03.049.061 1.549.146.662.036h1.622l3.02.225.79.522.474.638-.079.485-1.215.62-1.64-.389-3.829-.91-1.312-.329h-.182v.11l1.093 1.068 2.006 1.81 2.509 2.33.127.578-.322.455-.34-.049-2.205-1.657-.851-.747-1.926-1.62h-.128v.17l.444.649 2.345 3.521.122 1.08-.17.353-.608.213-.668-.122-1.374-1.925-1.415-2.167-1.143-1.943-.14.08-.674 7.254-.316.37-.729.28-.607-.461-.322-.747.322-1.476.389-1.924.315-1.53.286-1.9.17-.632-.012-.042-.14.018-1.434 1.967-2.18 2.945-1.726 1.845-.414.164-.717-.37.067-.662.401-.589 2.388-3.036 1.44-1.882.93-1.086-.006-.158h-.055L4.132 18.56l-1.13.146-.487-.456.061-.746.231-.243 1.908-1.312-.006.006z"/>',
  Codex: '<rect width="24" height="24" rx="4.5" fill="#fff"/><g transform="translate(2.4 2.4) scale(.8)"><path fill="#000" fill-rule="evenodd" d="M9.205 8.658v-2.26c0-.19.072-.333.238-.428l4.543-2.616c.619-.357 1.356-.523 2.117-.523 2.854 0 4.662 2.212 4.662 4.566 0 .167 0 .357-.024.547l-4.71-2.759a.797.797 0 00-.856 0l-5.97 3.473zm10.609 8.8V12.06c0-.333-.143-.57-.429-.737l-5.97-3.473 1.95-1.118a.433.433 0 01.476 0l4.543 2.617c1.309.76 2.189 2.378 2.189 3.948 0 1.808-1.07 3.473-2.76 4.163zM7.802 12.703l-1.95-1.142c-.167-.095-.239-.238-.239-.428V5.899c0-2.545 1.95-4.472 4.591-4.472 1 0 1.927.333 2.712.928L8.23 5.067c-.285.166-.428.404-.428.737v6.898zM12 15.128l-2.795-1.57v-3.33L12 8.658l2.795 1.57v3.33L12 15.128zm1.796 7.23c-1 0-1.927-.332-2.712-.927l4.686-2.712c.285-.166.428-.404.428-.737v-6.898l1.974 1.142c.167.095.238.238.238.428v5.233c0 2.545-1.974 4.472-4.614 4.472zm-5.637-5.303l-4.544-2.617c-1.308-.761-2.188-2.378-2.188-3.948A4.482 4.482 0 014.21 6.327v5.423c0 .333.143.571.428.738l5.947 3.449-1.95 1.118a.432.432 0 01-.476 0zm-.262 3.9c-2.688 0-4.662-2.021-4.662-4.519 0-.19.024-.38.047-.57l4.686 2.71c.286.167.571.167.856 0l5.97-3.448v2.26c0 .19-.07.333-.237.428l-4.543 2.616c-.619.357-1.356.523-2.117.523zm5.899 2.83a5.947 5.947 0 005.827-4.756C22.287 18.339 24 15.84 24 13.296c0-1.665-.713-3.282-1.998-4.448.119-.5.19-.999.19-1.498 0-3.401-2.759-5.947-5.946-5.947-.642 0-1.26.095-1.88.31A5.962 5.962 0 0010.205 0a5.947 5.947 0 00-5.827 4.757C1.713 5.447 0 7.945 0 10.49c0 1.666.713 3.283 1.998 4.448-.119.5-.19 1-.19 1.499 0 3.401 2.759 5.946 5.946 5.946.642 0 1.26-.095 1.88-.309a5.96 5.96 0 004.162 1.713z"/></g>',
  Grok: '<rect width="24" height="24" rx="4.5" fill="#fff"/><g transform="translate(2.4 2.4) scale(.8)"><path fill="#000" fill-rule="evenodd" clip-rule="evenodd" d="M9.27 15.29l7.978-5.897c.391-.29.95-.177 1.137.272.98 2.369.542 5.215-1.41 7.169-1.951 1.954-4.667 2.382-7.149 1.406l-2.711 1.257c3.889 2.661 8.611 2.003 11.562-.953 2.341-2.344 3.066-5.539 2.388-8.42l.006.007c-.983-4.232.242-5.924 2.75-9.383.06-.082.12-.164.179-.248l-3.301 3.305v-.01L9.267 15.292M7.623 16.723c-2.792-2.67-2.31-6.801.071-9.184 1.761-1.763 4.647-2.483 7.166-1.425l2.705-1.25a7.808 7.808 0 00-1.829-1A8.975 8.975 0 005.984 5.830c-2.533 2.536-3.330 6.436-1.962 9.764 1.022 2.487-.653 4.246-2.340 6.022-.599.630-1.199 1.259-1.682 1.925l7.620-6.815"/></g>',
  agy: '<defs><linearGradient id="agx" x1="3" y1="12" x2="21" y2="12" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#3087fa"/><stop offset=".35" stop-color="#57b657"/><stop offset=".6" stop-color="#f6863a"/><stop offset=".8" stop-color="#e25652"/><stop offset="1" stop-color="#7b7bcc"/></linearGradient></defs><path d="M3 20.5 C8.5 19.5 9.5 6.5 12 6.5 C14.5 6.5 15.5 19.5 21 20.5" stroke="url(#agx)" fill="none" stroke-width="4.6" stroke-linecap="round"/>'
};
const claudeGata = a => a === 'Claude' || a === 'claude-codex';
AIMARK['claude-codex'] = AIMARK.Claude.replace('#d97757', '#7a9dff');
/* 動かす物は、HTML の要素 (u-g) に入れて動かす。SVG と、その中の線を transform で動かすと、画面の倍率が 100% でないときに GPU に任せられず、1 コマごとに画面を計算し直す。タグ名は、まわりの span の決まりに当たらないように独自にした */
let aiNo = 0; const ai = (n, w = 16, u) => { const e = (AIMARK[n] || '').replace(/agx/g, 'agx' + ++aiNo), s = (b, c = '') => `<svg${c} width="${w}" height="${w}" viewBox="0 0 24 24" aria-hidden="true">${b}</svg>`; if (!u) return s(e, ' class="ai"');
  const dai = /^<rect[^>]*>/.exec(e)?.[0] || ''; return `<u-g class="ai au au-${n}" style="--w:${w}px">${dai && s(dai)}<u-g class="mg">${s(e.slice(dai.length))}</u-g></u-g>`; };

/* 帯。席の記録から、動いた時間だけをつないだ作業の濃さを描く。高い線は、成果物を書き換えた所 */
function posOf(s, t){ let x = 0; for (const [a, b] of s.seg) { if (t <= b) return Math.min(1, (x + Math.max(0, t - a)) / s.act); x += Math.max(1, b - a); } return 1; }
function obi(s, f = 0, u = 1, W = 100, H = 24){
  const n = s.w.length, a = Math.floor(f * n), b = Math.max(a + 6, Math.ceil(u * n)), m = b - a, bars = Math.max(6, Math.min(Math.floor(W / 3), m)), st = W / bars; let lo = '', up = '';
  for (let k = 0; k < bars; k++) { let r = 0, w = 0; for (let i = a + Math.floor(k * m / bars); i < a + Math.max(Math.floor(k * m / bars) + 1, Math.floor((k + 1) * m / bars)); i++) { r = Math.max(r, +(s.r[i] || 0)); w = Math.max(w, +(s.w[i] || 0)); }
    const x = (k * st + st / 2).toFixed(1), h = r ? 3 + r * H * .045 : 1.5; lo += `M${x} ${H}v-${h.toFixed(1)}`; if (w) up += `M${x} ${H}v-${(H * .5 + w * H * .055).toFixed(1)}`; }
  return `<svg class="obi" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><path class="lo" d="${lo}"/><path class="up" d="${up}"/></svg>`;
}

/* 縮小の絵。480×300 で描いて縮める */
const SHU = {pdf:'PDF', html:'HTML', htm:'HTML', xlsx:'Excel', xlsm:'Excel', xls:'Excel', csv:'CSV', tsv:'TSV', docx:'Word', docm:'Word', doc:'Word', pptx:'スライド', pptm:'スライド', ppt:'スライド', md:'文書', txt:'文書', mp4:'動画', mov:'動画', m4a:'音声', mp3:'音声', wav:'音声', zip:'ZIP', png:'画像', jpg:'画像', jpeg:'画像', webp:'画像', svg:'図', json:'データ', yaml:'データ', yml:'データ', py:'コード', js:'コード', ts:'コード', tsx:'コード', css:'コード', rs:'コード'};
const shu = n => SHU[String(n).split('.').pop().toLowerCase()] || 'ファイル';
/* 返事の字から、印と飾りを抜く */
const zi = t => String(t || '').replace(/⟦[0-9a-f]{10}\|([^⟧]*)⟧/g, '$1').replace(/\[([^\]\n]+)\]\(https?:[^)\s]+\)/g, '$1').replace(/https?:\/\/[^\s<>「」『』（）()|"'、。]+/g, '［リンク］').replace(/\*\*|`|^#{1,6}\s+|^>\s?/gm, '');
/* 版の絵: f = ファイルの実物、g = 取ってある画像、b = そのときの報告の文、s = 席の場面 */
const E = {
  f: (k, n) => `<div class="z-fa"><b>${shu(n)}</b><p>${esc(n)}</p></div><img src="t/${k}.jpg" data-t="${k}" alt="" loading="lazy">`,
  g: k => `<img src="g/${k}.jpg" alt="" loading="lazy">`,
  b: t => `<div class="z-doc z-bun">${zi(honbun(t)).split('\n').filter(x => x.trim() && !/^[|:\s-]+$/.test(x)).slice(0, 9).map(x => `<p>${esc(x.slice(0, 90))}</p>`).join('')}</div>`,
  s: id => { const z = SK_.get(id); return z ? bamenIn(z) : ''; },
  ok: () => `<div class="z-ok">${sv('<path d="M2.750 8.750l3.500 3.500 7-8"/>', 120)}</div>`
};
const chibi = (t, cls = '') => `<span class="cb ${cls}" aria-hidden="true" inert><span class="cb-in">${E[t[0]](t[1], t[2])}</span></span>`;
/* 絵がまだできていないファイルは、種類と名前だけを出しておき、できたら差し替える */
const EBAN = {};
document.addEventListener('error', e => { const k = e.target.dataset?.t; if (k) { e.target.hidden = true; e.target.dataset.mada = 1; } }, true);
/* 横長の画像 (画面の写真など) は、切らずに全体を見せる */
document.addEventListener('load', e => { const i = e.target; if (i.matches?.('.b-e img')) i.classList.toggle('yoko', i.naturalWidth > i.naturalHeight * 1.62); }, true);
const eDekita = l => l.forEach(k => { EBAN[k] = (EBAN[k] || 0) + 1; $$(`img[data-t="${k}"]:is([data-mada],[data-ta])`).forEach(e => { delete e.dataset.mada; e.hidden = false; e.src = `${e.dataset.ta || 't'}/${k}.jpg?${EBAN[k]}`; }); });

/* ---------- アイコン。どれも同じ決まりで描く ----------
   格子 16、線 1.5 (丸い端と角)。線の外側の縁を整数の座標に置く (等倍の画面でもぼけない)
   大きさ: 縦長 12×14、横長 14×12、丸 14、記号 10〜12。箱の角の半径は 1.5
   面: 閉じた形には、線と同じ色を 14% で敷く (USU)。塗りつぶし (NURI) は「いま動く」物だけ
   名前は、形でなく意味で付ける */
{
const NURI = 'fill="currentColor" stroke="none"', USU = 'fill="currentColor" fill-opacity=".14"', SHIRO = 'fill="#fff" stroke="none"';
const HAKO = `<path d="M3.250 2.750h9.500a1.500 1.500 0 0 1 1.500 1.500v7.500a1.500 1.500 0 0 1-1.500 1.500h-9.500a1.500 1.500 0 0 1-1.500-1.500v-7.500a1.500 1.500 0 0 1 1.500-1.500z" ${USU}/>`, MARU = `<circle cx="8" cy="8" r="6.250" ${USU}/>`;
/* 成果物 1 つ = 角を折った紙 1 枚。塗り = いま動く (あなた・AI)、線 = 動いていない、点線 = まだ無い */
const KAMI = 'M4.250 1.750h5.500l3.500 3.500v7.500a1.500 1.500 0 0 1-1.500 1.500h-7.500a1.500 1.500 0 0 1-1.500-1.500v-9.500a1.500 1.500 0 0 1 1.500-1.500z';
const ORI = '<path d="M9.750 2.250v2a1 1 0 0 0 1 1h2z" fill="currentColor" stroke-width="1"/>', SEN = `<path d="${KAMI}" ${USU}/>${ORI}`, NUTTA = `<path d="${KAMI}" fill="currentColor"/><path d="M9.500 1.500v3a1 1 0 0 0 1 1h3z" fill="#fff" fill-opacity=".55" stroke="none"/>`;
const HOSHI = 'M7.750 4.700q.95 3.600 4.550 4.550q-3.600.95-4.550 4.550q-.95-3.600-4.550-4.550q3.600-.95 4.550-4.550z';
const HITO = (x, y, k, c) => `<path transform="translate(${x} ${y}) scale(${k})" d="M0-4.100a1.900 1.900 0 1 1 0 3.800a1.900 1.900 0 0 1 0-3.800zM-3.500 2.600c0-1.700 1.500-2.700 3.500-2.700s3.500 1 3.500 2.700a.6.600 0 0 1-.6.600h-5.800a.6.600 0 0 1-.6-.600z" ${c}/>`;
Object.assign(IC, {
  sumi: sv(`${SEN}<path d="M5.250 9.500l2 2 3.500-4"/>`, 16, 'c-sumi'),
  you: sv(NUTTA + HITO(8, 9.600, 1, SHIRO), 16, 'c-you'),
  ai: sv(`${NUTTA}<path transform="translate(8 9) scale(.62) translate(-8 -9)" d="${HOSHI}" ${SHIRO}/><path class="kira" d="${HOSHI}" ${SHIRO}/>`, 16, 'c-ai'),      // 小さい星の上で、大きい星を出し消しする
  tomari: sv(`${SEN}<rect x="5" y="7" width="2" height="5.500" rx=".7" ${NURI}/><rect x="9" y="7" width="2" height="5.500" rx=".7" ${NURI}/>`, 16, 'c-tomari'),
  aite: sv(`<path d="M4.250 1.750h5.500l3.500 3.500v1.200a3.500 3.500 0 0 0-4.900 4.300a5.200 5.200 0 0 0-1.650 3.500h-2.450a1.500 1.500 0 0 1-1.500-1.500v-9.500a1.500 1.500 0 0 1 1.500-1.500z" fill="currentColor" fill-opacity=".14" stroke="none"/><path d="M6 14.250H4.250a1.500 1.500 0 0 1-1.500-1.500v-9.500a1.500 1.500 0 0 1 1.500-1.500h5.500l3.500 3.500v.9"/>${ORI}${HITO(11.500, 11.800, 1, NURI)}`, 16, 'c-aite'),   /* 人は紙の外に立つ。「あなたの番」は紙の中 */
  mada: sv('<path d="M2.750 4.750v-1.500a1.500 1.500 0 0 1 1.500-1.500h1.250M7.500 1.750h2.250l3.500 3.500v.750M13.250 8v2M13.250 11.750v1a1.500 1.500 0 0 1-1.500 1.500h-1M9 14.250H7M5.250 14.250h-1a1.500 1.500 0 0 1-1.500-1.500v-1M2.750 9.500V6.750" stroke-linecap="butt"/>', 16, 'c-mada'),
  yame: sv(`<path d="M6.250 1.750h3.500l3.500 3.500v4.750M9.750 14.250h-5.500a1.500 1.500 0 0 1-1.500-1.500v-7"/>${ORI}<path d="M1.750 1.750l12.500 12.500"/>`, 16, 'c-yame'),
  /* 左の黒い欄に出る、席の様子 */
  kangae: sv(`<circle cx="3" cy="8" r="1.500" ${NURI}/><circle cx="8" cy="8" r="1.500" ${NURI}/><circle cx="13" cy="8" r="1.500" ${NURI}/>`, 16, 'c-kan'),
  ura: sv(`<path d="M4.750 1.750v2.300a2.500 2.500 0 0 0 1 2L8 8l-2.250 1.950a2.500 2.500 0 0 0-1 2v2.300h6.500v-2.300a2.500 2.500 0 0 0-1-2L8 8l2.250-1.950a2.500 2.500 0 0 0 1-2v-2.300z" ${USU}/><path d="M3.250 1.750h9.500M3.250 14.250h9.500"/>`, 16, 'c-ura'),
  chuui: sv(`<path fill-rule="evenodd" d="M6.260 2a2 2 0 0 1 3.480 0l4.990 9a2 2 0 0 1-1.740 3H3.010a2 2 0 0 1-1.740-3zM7 5.750v3.250a1 1 0 0 0 2 0V5.750a1 1 0 0 0-2 0zM8 12.500a1 1 0 1 0 0-2 1 1 0 0 0 0 2z" ${NURI}/>`, 16, 'c-chuui'),
  tome: sv(`<rect x="3" y="2" width="4" height="12" rx="1.200" ${NURI}/><rect x="9" y="2" width="4" height="12" rx="1.200" ${NURI}/>`),
  /* 押す物 */
  stop: sv(`<rect x="3" y="3" width="10" height="10" rx="2" ${NURI}/>`),
  go: sv(`<path d="M4 3.100v9.800a1.100 1.100 0 0 0 1.670.94l8-4.900a1.100 1.100 0 0 0 0-1.880l-8-4.900A1.100 1.100 0 0 0 4 3.100z" ${NURI}/>`),
  ok: sv('<path d="M2.750 8.750l3.500 3.500 7-8"/>'), x: sv('<path d="M3.750 3.750l8.500 8.500M12.250 3.750l-8.500 8.500"/>'), plus: sv('<path d="M8 2.750v10.500M2.750 8h10.500"/>'),
  up: sv('<path d="M8 13.250V2.750M3.250 7.500L8 2.750l4.750 4.750"/>'), back: sv('<path d="M10.250 3.250L5.500 8l4.750 4.750"/>'), next: sv('<path d="M5.750 3.250L10.500 8l-4.750 4.750"/>'),
  big: sv('<path d="M9.750 1.750h4.500v4.500M6.250 14.250h-4.500v-4.500M14 2L9.250 6.750M2 14l4.750-4.750"/>'), small: sv('<path d="M13.750 6.250h-4v-4M2.250 9.750h4v4M10 6l4.250-4.250M6 10l-4.250 4.250"/>'),
  find: sv(`<circle cx="7" cy="7" r="5.250" ${USU}/><path d="M10.900 10.900l3.350 3.350"/>`),
  clip: sv('<path transform="rotate(45 8 8)" d="M12 5.250v5.250a4 4 0 0 1-8 0V4.250a2.750 2.750 0 0 1 5.500 0v6.250a1.250 1.250 0 0 1-2.500 0V5"/>'),
  pen: sv(`<path d="M10.700 2.300a1.700 1.700 0 0 1 2.400 0l.6.600a1.700 1.700 0 0 1 0 2.400L5.600 13.400l-3.850.85.85-3.850z" ${USU}/><path d="M9 4l3 3"/>`),
  akaji: sv(`<path d="M10.100 1.750l2.150 2.150a1 1 0 0 1 0 1.400L7.250 10.300l-3.500.75.75-3.500 5-5a.95.950 0 0 1 .6-.800z" ${USU}/><path d="M2.750 14.250h10.500"/>`),
  naosu: sv('<path d="M6.500 3.750H3.250a1.500 1.500 0 0 0-1.500 1.500v5.500a1.500 1.500 0 0 0 1.500 1.500H6.500M12.500 3.750h.250a1.500 1.500 0 0 1 1.500 1.500v5.500a1.500 1.500 0 0 1-1.500 1.500h-.250M9.500 1.750v12.500M8 1.750h3M8 14.250h3"/>'),
  copy: sv(`<path d="M6.750 5.250h6a1.500 1.500 0 0 1 1.500 1.500v6a1.500 1.500 0 0 1-1.500 1.500h-6a1.500 1.500 0 0 1-1.500-1.500v-6a1.500 1.500 0 0 1 1.500-1.500z" ${USU}/><path d="M3 10.730a1.500 1.500 0 0 1-1.250-1.480v-6a1.500 1.500 0 0 1 1.500-1.500h6a1.500 1.500 0 0 1 1.480 1.250"/>`),
  sousa: sv(`${HAKO}<path d="M4.500 6.250L6.750 8.250l-2.250 2M8.500 10.250h3"/>`),
  /* 場所と種類 */
  goal: sv(`<path d="M3.750 2.750h9.500l-2.500 3.250 2.500 3.250h-9.500" ${USU}/><path d="M3.750 1.750v12.500"/>`),
  lognote: sv(`<path d="M6.250 3.750h8M6.250 8h8M6.250 12.250h8"/>${[3.75, 8, 12.25].map(y => `<circle cx="2.500" cy="${y}" r="1.250" ${NURI}/>`).join('')}`),
  talk: sv(`<path d="M3.250 2.750h9.500a1.500 1.500 0 0 1 1.500 1.500v5.500a1.500 1.500 0 0 1-1.500 1.500H8.500l-2.900 2.650a.5.500 0 0 1-.85-.370v-2.280h-1.500a1.500 1.500 0 0 1-1.500-1.500v-5.500a1.500 1.500 0 0 1 1.500-1.500z" ${USU}/>`),
  wait: sv(`${MARU}<path d="M8 4.500V8l2.250 1.500"/>`), maru: sv(MARU),
  hako: sv(`<path d="M3.250 5.250h9.500a1.500 1.500 0 0 1 1.500 1.500v5a1.500 1.500 0 0 1-1.500 1.500h-9.500a1.500 1.500 0 0 1-1.500-1.500v-5a1.500 1.500 0 0 1 1.500-1.500z" ${USU}/><path d="M5.250 5.250v-1.500a1.500 1.500 0 0 1 1.500-1.500h2.500a1.500 1.500 0 0 1 1.500 1.500v1.500M1.750 8.750h12.500"/><rect x="7" y="7.500" width="2" height="3" rx=".7" ${NURI}/>`),   /* 本人 12/27「前のお道具箱みたいなアイコンの方が分かりやすかった」 */
  hoshi: sv(`<path d="M8.00 1.85L9.78 5.99L14.28 6.41L10.89 9.39L11.88 13.79L8.00 11.49L4.12 13.79L5.11 9.39L1.72 6.41L6.22 5.99z" ${USU}/>`),
  tegami: sv(`${HAKO}<path d="M2.250 4.750l4.550 3.500a2 2 0 0 0 2.400 0l4.550-3.500"/>`),
  hon: sv(`<path d="M8 4.250c-1.100-1.100-2.900-1.500-5.250-1.500a1 1 0 0 0-1 1v7.500a1 1 0 0 0 1 1c2.350 0 4.150.4 5.250 1.500 1.100-1.100 2.900-1.500 5.250-1.500a1 1 0 0 0 1-1v-7.500a1 1 0 0 0-1-1c-2.350 0-4.150.4-5.250 1.500z" ${USU}/><path d="M8 4.250v9.500"/>`),
  ten: sv(`<path d="M4.250 2.750h7.500a1.500 1.500 0 0 1 1.500 1.500v8.500a1.500 1.500 0 0 1-1.500 1.500h-7.500a1.500 1.500 0 0 1-1.500-1.500v-8.500a1.500 1.500 0 0 1 1.500-1.500z" ${USU}/><rect x="5" y="1" width="6" height="3.500" rx="1.200" ${NURI}/><path d="M5.500 9.250l1.750 1.750 3.250-3.750"/>`),
  kami: sv(`<path d="M2.750 3.750h10.500M2.750 7.750h5M2.750 11.750h3"/><path d="M12 7.300a1.300 1.300 0 0 1 1.850 1.850L9.750 13.250l-2.500.65.65-2.500z" ${USU}/>`),
  yen: sv(`${MARU}<path d="M5.250 4L8 7.500 10.750 4M8 7.500v4.750M5.750 8h4.500M5.750 10.500h4.500" stroke-width="1.250"/>`),
  suru: sv(`<path d="M4.750 11.250h-1.500a1.500 1.500 0 0 1-1.500-1.500v-3a1.500 1.500 0 0 1 1.500-1.500h9.500a1.500 1.500 0 0 1 1.500 1.500v3a1.500 1.500 0 0 1-1.500 1.500h-1.500" ${USU}/><path d="M4.750 5.250v-3a.5.500 0 0 1 .5-.500h5.500a.5.500 0 0 1 .5.500v3"/><path d="M4.750 9.250h6.500v4.500a.5.500 0 0 1-.5.500h-5.500a.5.500 0 0 1-.5-.500z"/>`),
  pc: sv(`<path d="M3.250 1.750h9.500a1.500 1.500 0 0 1 1.500 1.500v6.500a1.500 1.500 0 0 1-1.500 1.500h-9.500a1.500 1.500 0 0 1-1.500-1.500v-6.500a1.500 1.500 0 0 1 1.500-1.500z" ${USU}/><path d="M8 11.250v3M5.250 14.250h5.500"/>`),
  asshuku: sv(`<path d="M2.750 8h10.500"/><path d="M8 1.750v3.750M5.750 3.500L8 5.750l2.250-2.250M8 14.250v-3.750M5.750 12.500L8 10.250l2.250 2.250"/>`),
  hari: sv(`<path d="M3.250 13.250a6.250 6.250 0 1 1 9.500 0" ${USU}/><path d="M8 9.250l2.750-3.250"/><circle cx="8" cy="9.250" r="1.250" ${NURI}/>`)
});
}

/* AI のロゴ。白い台のある物と無い物が混ざっていたので、台を外して大きさをそろえる。色は各社のまま (Grok は字の色) */
AIMARK.Codex = AIMARK.Codex.replace(/^<path fill="#fff"[^>]*\/>/, '').replace('<path ', '<path transform="translate(-1.800 -1.800) scale(1.150)" ');
AIMARK.Grok = AIMARK.Grok.replace(/^<rect[^>]*\/>/, '').replace('translate(2.4 2.4) scale(.8)', 'translate(1 1) scale(.92)').replace('fill="#000"', 'fill="currentColor"');

/* 動いている席の様子。いつもどおりなら印なし。違うときだけ、行の頭に印、行の終わりに理由を出す。していることは、いつも先頭から読める */
const arai = s => s < 60 ? `${Math.floor(s)}秒` : s < 3600 ? `${Math.floor(s / 60)}分` : `${Math.floor(s / 3600)}時間${Math.floor(s % 3600 / 60)}分`;
const yousu = z0 => { const z = z0, s = imaS() - z.s; if (okuri(z.id) && !sagyou(z)) return ['', okuW(z.id), ''];
  if (z.st === 'tome') return ['tome', z.w || '', 'あなたが止めた'];
  if (z.st === 'kire') return ['chuui', z.q || '', ''];
  if (z.st === 'ugo' && JOU[z.id]?.[0] === 'a') return ['asshuku', 'コンテキストを圧縮中', arai(imaS() - JOU[z.id][1])];
  if (z.kan && z.hai?.length && s > 120) return ['ura', z.w, `${arai(s)}前から待ち`];
  if (shizuka(z)) return ['chuui', z.w, `動きなし ${arai(s)}`];
  if (z.st === 'mat') return ['ura', z.w, `${arai(s)}前から待ち`];
  if (z.kan && s > 12) return ['kangae', z.w, `考え中 ${arai(s)}`];
  return ['', z.w || (!z.yomenai ? '始めている' : ugoki(z) ? '稼働中' : '止まっている'), '']; };
const iu = z => { const [, w, a] = yousu(z); return a ? `${w}　${a}` : w; };
const iuH = z => { const [i, w, a] = yousu(z); return `${i ? IC[i] : ''}<span class="iw">${esc(w)}</span>${a ? `<small class="ia">${esc(a)}</small>` : ''}`; };
IC.hata = IC.goal.replace('class="ic ', 'class="ic hata ');
const madeH = w => (/^\d+\/\d+$/.test(w || '') ? '期日 ' : '') + hi(w || '');
