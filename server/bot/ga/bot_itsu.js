/* 日と時刻・きっかけ・知らせ方・やめ時。 */
;(() => {
  const {S,esc,select,job,bt,now,clock} = BZ;
  const hi = {mai:'毎日',hei:'平日',w1:'毎週月曜',w2:'毎週火曜',w3:'毎週水曜',w4:'毎週木曜',w5:'毎週金曜',w6:'毎週土曜',w0:'毎週日曜',tsuki:'毎月',ji:'1 時間ごと'};
  const kikka = {kidou:'PC が起動し直したとき',owari:'セッションの作業が終わったとき'}, kikkaW = {owari:'10 分に 1 回まで'};
  const days = Array.from({length:28},(_,n) => [n+1,`${n+1} 日`]).concat([[31,'末日']]);
  const itsuL = [['yobu','呼んだときだけ'],['jikoku','決めた時刻'],...Object.entries(kikka).map(([k,w]) => [k,w,kikkaW[k]])];
  const shiraL = [['kiku','質問か失敗があるときだけ'],['deki','できた物があるときも'],['mai','毎回']];
  const auto = s => s.itsu?.k && s.itsu.k !== 'yobu';
  const offText = '自動で動かすのは、いま全部止めてある';
  const mode = i => i.k === 'kikkake' ? i.id : i.k;
  const itsuW = s => {
    const i = s.itsu;
    if (!auto(s)) return '呼んだときだけ';
    if (i.k === 'kikkake') return esc(i.w);
    const day = i.hi === 'tsuki' ? `毎月 ${i.nichi === 31 ? '末日' : i.nichi + ' 日'}` : hi[i.hi];
    return day + (i.hi === 'ji' ? '' : ' ' + esc(i.ji.map(j => j.replace(/^0(?=\d)/,'')).join('・')));
  };
  function tsugiD(i) {
    if (i?.k !== 'jikoku') return null;
    let d = new Date(now());
    if (i.hi === 'ji') d.setHours(d.getHours()+1,0,0,0);
    else {
      loop: for (let n=0;n<40;n++,d.setDate(d.getDate()+1)) {
        const last = new Date(d.getFullYear(),d.getMonth()+1,0).getDate();
        if (!(i.hi === 'mai' || i.hi === 'hei' && d.getDay()%6 || i.hi === 'w'+d.getDay() ||
            i.hi === 'tsuki' && d.getDate() === Math.min(i.nichi,last))) continue;
        for (const j of [...i.ji].sort((a,b) => fun(a)-fun(b))) {
          const [h,m] = j.split(':'); d.setHours(+h,+m,0,0);
          if (+d > now()) break loop;
        }
      }
    }
    return d;
  }
  const tsugi = i => { const d = tsugiD(i); return d ? `${BZ.hiW(+d)} ${clock(d)}` : ''; };
  const tsugiW = s => !auto(s) ? '' : !S.data.jidou || !s.on ? '止めている' : tsugi(s.itsu);
  function sui(b,s) {
    if (!auto(s)) return '';
    return `<button type="button" class="bz-sui" role="switch" aria-checked="${!!(S.data.jidou && s.on)}" aria-label="${esc(s.na)}を自動で動かす" data-a="on" data-i="${b.id}" data-n="${s.id}"${S.data.jidou ? '' : ' aria-disabled="true"'}><i></i></button>`;
  }
  function jikoku(i,key) {
    const o = `data-n="${key}"`;
    const hiS = select('曜日','hi',Object.entries(hi),i.hi,o) + (i.hi === 'tsuki' ? select('日','nichi',days,i.nichi,o) : '');
    let w = '';
    if (i.hi !== 'ji') {
      w = i.ji.map((j,n) => `<span><input type="time" data-c="ji" aria-label="時刻 ${n+1}" ${o} data-j="${esc(j)}" value="${esc(j.padStart(5,'0'))}">${i.ji.length > 1 ? `<button class="bz-x" type="button" data-a="jihiku" ${o} data-j="${esc(j)}" aria-label="${esc(j)} を外す">${IC.x}</button>` : ''}</span>`).join('');
      if (i.ji.length < 4) w += `<button type="button" class="lk" data-a="jitasu" ${o}>時刻を足す</button>`;
    }
    // 作ってある仕事では、次に動く時を仕事の名前の下に出している。
    return `<div class="bz-jk"><div>${hiS}</div>${w ? `<div class="bz-jl">${w}</div>` : ''}${key === 'd' && S.data.jidou ? `<small>次は ${tsugi(i)}</small>` : ''}</div>`;
  }
  const saved = new Map();
  const work = k => k === 'd' ? BZ.form().d.shigoto[0] : job(k);
  const part = key => key === 'd' ? 'd'+BZ.route().b : 's'+key;
  function yameL(s,key) {
    const old = s.yame?.k === 'jouken' ? s.yame.w : saved.get(part(key)+'y'), n = s.yame?.nichi || 30;
    return [['tsukawanai',`${n} 日${auto(s) ? '開か' : '呼ば'}なければ、続けるか聞く`],...(old ? [['jouken',old]] : []),['jibun','自分で止めるまで']];
  }
  const fun = j => { const [a,b] = j.split(':'); return 60*a + +b; };
  /* n は、描いた時の時刻。番号で数えると、並び順が変わった直後に別の時刻へ当たる。 */
  function alter(key,k,v,n) {
    const s = work(key), i = structuredClone(s.itsu), p = part(key), ban = i.ji?.indexOf(n) ?? -1;
    if (['ji','jihiku'].includes(k) && ban < 0) { BZ.resetSelect(); return BZ.fail('時刻がほかの画面で変わっていた。もう一度選んでほしい'); }
    if (k === 'yame') {
      if (s.yame?.k === 'jouken') saved.set(p+'y',s.yame.w);
      const yame = v === 'tsukawanai' ? {k:v,nichi:30} : v === 'jouken' ? {k:v,w:saved.get(p+'y')} : {k:v};
      return BZ.changeJob(key,{yame});
    }
    if (k === 'itsu') {
      if (i.k === 'jikoku') saved.set(p,i);
      const itsu = kikka[v] ? {k:'kikkake',id:v,w:kikka[v]} : v === 'jikoku' ? saved.get(p) || {k:v,hi:'hei',ji:['9:00']} : {k:'yobu'};
      return BZ.changeJob(key,{itsu});
    }
    if (k === 'hi') {
      i.hi = v;
      if (!i.ji?.length) i.ji = ['9:00'];
      if (v === 'tsuki') i.nichi ||= 1;
    }
    if (k === 'nichi') i.nichi = +v;
    if (k === 'ji') {
      if (!v) { BZ.resetSelect(); return BZ.fail('時刻を入れてほしい'); }
      if (i.ji.some((j,m) => m !== ban && fun(j) === fun(v))) { BZ.resetSelect(); return BZ.fail('同じ時刻がもうある。別の時刻を選んでほしい'); }
      i.ji[ban] = v.replace(/^0(?=\d)/,'');
    }
    if (k === 'jitasu' && i.ji.length < 4) {
      const start = fun(i.ji.at(-1));
      let x = start;
      do { x = (x+60)%1440; } while (i.ji.some(j => fun(j) === x));
      i.ji.push(`${Math.floor(x/60)}:${String(x%60).padStart(2,'0')}`);
    }
    if (k === 'jihiku' && i.ji.length > 1) i.ji.splice(ban,1);
    i.ji.sort((a,b) => fun(a)-fun(b));
    BZ.changeJob(key,{itsu:i});
  }
  Object.assign(BZ,{tsugiD,itsuL,shiraL,yameL,auto,mode,itsuW,tsugiW,sui,jikoku,alter,offText});
})();
