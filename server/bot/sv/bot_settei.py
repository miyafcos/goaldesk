"""画面と AI で共有する一覧と、bot・仕事の設定。保存する前に新しい値を確かめる。"""
from __future__ import annotations

import re
import secrets
import sys
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

from .bot_folder import DAME, folder_ok
from .bot_kao import kao_ok
from .bot_toki import KIKKAKE, itsu_ok, yame_ok

_AI = {"ai": "Claude", "mo": "claude-sonnet-5-6", "ef": "medium"}
_BOT = {"na", "kao", "yaku", "hani", "kaki", *_AI}
_SHI = {"na", "suru", "miru", "itsu", "saki", "shiraseru", "yame", "nagai_fun", *_AI}
_NAI = ("gmail", "slack", "line", "calendar", "portal")
_YOMU = {
    "session": "開いているセッション", "tomatta": "途中で止まったセッション",
    "kaita": "セッションが今日書いたファイル", "goal": "ゴールとタスク",
    "pc": "PC の空き容量とドライブ", "folder": "フォルダの中のファイル", "web": "ウェブ",
    "gmail": "Gmail", "slack": "Slack", "line": "LINE", "calendar": "Google カレンダー",
    "portal": "案件ポータル",
}
ZAI = [
    {"id": key, "na": na, "v": ["nai"] if key in _NAI else ["mai", "yobu", "nashi"],
     "hajime": "nai" if key in _NAI else "nashi", "nai": key in _NAI}
    for key, na in _YOMU.items()
]
TE = [
    {"id": key, "na": na, "v": v, "hajime": hajime, "nai": nai}
    for key, na, v, hajime, nai in (
        ("mono", "一覧や下書きを作る", ["jibun"], "jibun", False),
        ("session_okuru", "セッションに続きを頼む", ["jibun", "kiku", "shinai"], "kiku", False),
        ("session_hajimeru", "新しいセッションを始める", ["kiku", "shinai"], "shinai", False),
        ("session_tojiru", "セッションを閉じる", ["kiku", "shinai"], "shinai", False),
        ("mail_okuru", "メールを送る", ["shinai"], "shinai", True),
        ("slack_dasu", "本人の名前で Slack に投稿する", ["shinai"], "shinai", True),
        ("line_okuru", "LINE を送る", ["shinai"], "shinai", True),
        ("kesu", "ファイルを消す", ["shinai"], "shinai", False),
    )
]


def zai(era: dict) -> list[dict]:
    """検索だけを許せる AI が 1 つも無い間は、ウェブも選べない。"""
    dekiru = any(x.get("web") is True and not x.get("dame") for x in era.values())
    return [deepcopy(x) if x["id"] != "web" or dekiru else dict(x, v=["nai"], hajime="nai", nai=True)
            for x in ZAI]


def _moderu() -> ModuleType:
    # 本番のファイルに pyc を書かず、本人の設定も開かずに、モデルと effort の一覧だけ使う。
    path = Path(__file__).resolve()
    v4 = path.parents[1 if path.parent.name == "kinou" else 2]      # v4/bot/sv か、v4/kinou にある
    if str(v4) not in sys.path:
        sys.path.append(str(v4))                     # moderu.py が kinou/ai_shurui.py を読む
    path = v4 / "moderu.py"
    mod = ModuleType("moderu")
    exec(compile(path.read_bytes(), str(path), "exec"), mod.__dict__)
    yomu = mod._yomu
    cache = {Path.home() / folder / "models_cache.json" for folder in (".codex", ".grok")}

    @lru_cache(maxsize=4)
    def _yomikomi(p: Path, _at: int, _size: int) -> dict:
        return yomu(p)

    def _ichiran(p: Path) -> dict:
        if p not in cache:
            return {}
        try:
            info = p.stat()
        except OSError:
            return {}
        return _yomikomi(p, info.st_mtime_ns, info.st_size)

    mod._yomu = _ichiran
    return mod


moderu = _moderu()


def ai_ok(ai: str, mo: str, ef: str, era: dict) -> None:
    if not all(type(x) is str for x in (ai, mo, ef)) or ai not in ("Claude", "Codex", "agy", "Grok"):
        raise ValueError("AI とモデルを選び直してほしい")
    if ai not in era or not isinstance(era[ai], dict):
        raise ValueError(f"{ai} を安全に動かせるか確かめられない")
    if era[ai].get("dame"):
        raise ValueError(str(era[ai]["dame"]))
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", mo) or len(ef) > 16:
        raise ValueError("モデルと effort を選び直してほしい")
    if not moderu.tadashii(ai, mo, ef):
        raise ValueError("この AI では、そのモデルと effort を一緒に選べない")


def _bun(value: Any, na: str, nagasa: int, kara: bool = False) -> str:
    if type(value) is not str or len(value) > nagasa or (not kara and not value.strip()):
        raise ValueError(f"{na}は {nagasa} 字以内で書いてほしい")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff\ufffd]", value):
        raise ValueError(f"{na}に使えない文字がある")
    return value.strip()


def _ran(obj: Any, keys: set[str]) -> None:
    if type(obj) is not dict or not obj.keys() <= keys:
        raise ValueError("設定に、ここでは変えられない項目がある")


def _sentaku(items: list, ichiran: list, *, miru: bool, shinki: bool = False) -> list[dict]:
    """番号ごとに 1 行まで。許していない値や、同じ番号の後勝ちは認めない。"""
    if type(items) is not list or len(items) > len(ichiran):
        raise ValueError("見る所か任せる範囲の一覧が正しくない")
    eraberu = {x["id"]: x for x in ichiran}
    kotae = []
    for item in items:
        _ran(item, {"id", "v", "saki"} if miru else {"id", "v"})
        key, value = item.get("id"), item.get("v")
        if type(key) is not str or key not in eraberu:
            raise ValueError("一覧にない項目か、重なっている項目がある")
        row = eraberu.pop(key)
        if type(value) is not str or value not in row["v"]:
            if row["nai"]:
                raise ValueError(f"{row['na']}はまだつないでいない")
            raise ValueError(f"「{row['na']}」ではその設定を選べない")
        if shinki and not miru and value == "jibun" and key != "mono":
            raise ValueError("聞かずにするには、作ったあとで設定を変えてほしい")
        out = {"id": key, "v": value}
        if miru:
            saki = _bun(item.get("saki", ""), "場所", 1024, kara=True)
            if key == "folder" and (saki or value != "nashi"):
                if not saki or not folder_ok(saki):
                    raise ValueError(DAME)
            elif saki:
                raise ValueError("場所を指定できるのはフォルダだけ")
            out["saki"] = saki
        kotae.append(out)
    return kotae


def _awase(mae: list[dict], to: list[dict]) -> list[dict]:
    """変えた行だけを重ねる。PC と iPhone で別の行を続けて変えても、前の値に戻さない。"""
    kae = {x["id"]: x for x in to}
    return [kae.pop(x["id"], x) for x in mae] + list(kae.values())


def _web(bot: dict, era: dict) -> bool:
    ids = {m["id"] for s in bot["shigoto"] for m in s["miru"] if m["v"] in ("mai", "yobu")}
    if "web" not in ids:
        return False
    if len(ids) > 1:
        raise ValueError("手元の内容を検索に使わないよう、ウェブは別の bot で選んでほしい")
    for x in [bot, *bot["shigoto"]]:
        if era.get(x["ai"], {}).get("web") is not True or era[x["ai"]].get("dame"):
            raise ValueError("この AI ではウェブを選べない")
    return True


def _naosu(obj: dict, to: dict, era: dict, *, shi: bool, shinki: bool = False, ne: Path | None = None) -> dict:
    _ran(to, _SHI if shi else _BOT)
    if not to:
        raise ValueError("変える項目を選んでほしい")
    out = obj | deepcopy(to)
    if "na" in to or shinki:
        out["na"] = _bun(out.get("na"), "仕事の名前" if shi else "bot の名前", 40 if shi else 16)
        if len(out["na"].splitlines()) > 1:
            raise ValueError("名前は 1 行で書いてほしい")
    if shinki or _AI.keys() & to.keys():
        ai_ok(out.get("ai"), out.get("mo"), out.get("ef"), era)
    if shi:
        if "suru" in to or shinki:
            out["suru"] = _bun(out.get("suru"), "する事", 8000)
        if "saki" in to:
            out["saki"] = _bun(out["saki"], "自動で動くときの条件", 1000, kara=True)
        if "miru" in to:
            out["miru"] = _awase(obj["miru"], _sentaku(to["miru"], zai(era), miru=True))
        if "itsu" in to:
            itsu = out["itsu"]
            # 案では、きっかけの説明を番号から補う。食い違う説明は確かめて断る。
            if type(itsu) is dict and itsu.get("k") == "kikkake" and type(itsu.get("id")) is str:
                itsu.setdefault("w", KIKKAKE.get(itsu["id"]))
            if not itsu_ok(itsu):
                raise ValueError("いつ動かすかを選び直してほしい")
        if "yame" in to and not yame_ok(out["yame"]):
            raise ValueError("いつやめるかを選び直してほしい")
        if "shiraseru" in to and out["shiraseru"] not in ("kiku", "deki", "mai"):
            raise ValueError("いつ知らせるかを選び直してほしい")
        if "nagai_fun" in to and (type(out["nagai_fun"]) is not int or not 1 <= out["nagai_fun"] <= 60):
            raise ValueError("動かす時間は 1〜60 分で指定してほしい")
    else:
        if "kao" in to:
            out["kao"] = kao_ok(out["kao"], ne)
        if "yaku" in to or shinki:
            out["yaku"] = _bun(out.get("yaku"), "bot の説明", 1000)
        if "hani" in to:
            out["hani"] = _awase(obj["hani"], _sentaku(to["hani"], TE, miru=False, shinki=shinki))
        if "kaki" in to:
            _ran(to["kaki"], {"gmail", "slack", "line"})
            out["kaki"] = obj["kaki"] | to["kaki"]
            if any(x not in ("mijikai", "futsu", "teinei") for x in out["kaki"].values()):
                raise ValueError("文の長さを選び直してほしい")
    return out


def _wakeru(d: dict) -> tuple[dict, dict]:
    """案は bot と仕事 1 つ。仕事の名前を n とした 1 枚の入力も受ける。"""
    _ran(d, _BOT | _SHI | {"shigoto", "n"})
    if "shigoto" in d:
        _ran(d, _BOT | {"shigoto"})
        shi = d["shigoto"]
        if type(shi) is list and len(shi) == 1:
            shi = shi[0]
        _ran(shi, _SHI)
        return {k: d[k] for k in d.keys() & _BOT}, shi
    bot = {k: d[k] for k in d.keys() & _BOT}
    shi = {k: d[k] for k in d.keys() & _SHI}
    shi["na"] = d.get("n", d.get("na"))
    return bot, shi


def tsukuru(d: dict, ireru: dict | None, moto: str, era: dict, ne: Path | None = None) -> dict:
    """ここでは自動のスイッチを切っておく。ne はアイコンの画像の置き場。仕事を足す場合に既存の許可を変えない。"""
    if type(moto) is not str or not re.fullmatch(r"[a-zA-Z0-9]{0,128}", moto):
        raise ValueError("候補の番号が正しくない")
    base, shi = _wakeru(d)
    bot = _naosu({"kao": "", "kaki": {}, "hani": [], **_AI}, base, era, shi=False, shinki=True, ne=ne)
    task = _naosu({"miru": [], "itsu": {"k": "yobu"}, "saki": "", "shiraseru": "kiku",
                   "yame": {"k": "jibun"}, "nagai_fun": 30, **_AI}, shi, era, shi=True, shinki=True)
    ima = datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")
    task.update(id=secrets.token_hex(6), on=False, moto=moto or None, douji=1, saigo_yonda=None, tsuzuku=ima)
    if ireru is None:
        bot.update(id=secrets.token_hex(6), archive=None, narabi=0, oboe=[], goal="", shigoto=[task],
                   tsukutta=ima)
    else:
        if ireru.get("archive") is not None:
            raise ValueError("しまった bot は先に戻してほしい")
        if moto and any(s.get("moto") == moto for s in ireru["shigoto"]):
            raise ValueError("同じ候補の仕事がすでにある")
        hani = bot["hani"]
        bot = deepcopy(ireru)
        aru = {h["id"] for h in bot["hani"]}
        bot["hani"].extend(h for h in hani if h["id"] not in aru)
        bot["shigoto"].append(task)
    if _web(bot, era) and ireru is not None and not _web(ireru, era):
        raise ValueError("前の会話を検索に使わないよう、ウェブは新しい bot で選んでほしい")
    return bot


def kaeru(bot: dict, s: str, to: dict, era: dict, ne: Path | None = None) -> dict:
    if bot.get("archive") is not None:
        raise ValueError("しまった bot は先に戻してほしい")
    if type(s) is not str or not re.fullmatch(r"[a-zA-Z0-9]{0,128}", s):
        raise ValueError("仕事の番号が正しくない")
    out = deepcopy(bot)
    if not s:
        out = _naosu(out, to, era, shi=False, ne=ne)
    else:
        task = next((x for x in out["shigoto"] if x["id"] == s), None)
        if task is None:
            raise ValueError("その仕事は見つからなかった")
        mae = task["itsu"]["k"]
        task.update(_naosu(task, to, era, shi=True))
        # 時刻かきっかけを選んだら動き始める。「呼んだときだけ」に戻したら止まる。
        if (mae == "yobu") != (task["itsu"]["k"] == "yobu"):
            task["on"] = mae == "yobu"
    if _web(out, era) and not _web(bot, era):
        raise ValueError("前の会話を検索に使わないよう、ウェブは新しい bot で選んでほしい")
    return out


def an_d(bot: dict) -> dict:
    """案として編集する項目だけを取り出す。番号・時刻・記録・自動のスイッチは渡さない。"""
    d = {k: bot[k] for k in bot.keys() & _BOT}
    d["shigoto"] = [{k: s[k] for k in s.keys() & _SHI} for s in bot["shigoto"]]
    return deepcopy(d)


# GoalDesk の候補「再起動の続き bot」の番号。初めの 1 体と同じ仕事なので、二重に勧めない。
SAIKAI = "ke1a965818555809edb35"


def hajime() -> dict:
    bot = tsukuru({
        "na": "再開 bot", "yaku": "途中で止まったセッションに続きを頼む",
        "hani": [{"id": x["id"], "v": x["hajime"]} for x in TE],
        "shigoto": [{
            "na": "止まったセッションを再開する",
            "suru": "途中で止まったセッションを調べる。続けられるものは、1 件ずつ、最後の指示の続きを頼む文を用意する。"
                    "閉じたものは閉じてあると書く。枠が戻っていないものには頼まない。"
                    "決めることがあれば 1 つ聞く。見つけた事や作った物があれば「できた」、何も無ければ「問題なし」で終わる。",
            "miru": [{"id": "tomatta", "v": "mai", "saki": ""}], "shiraseru": "deki",
            "itsu": {"k": "kikkake", "id": "kidou"},
        }],
    }, None, SAIKAI, {"Claude": {"dame": ""}})
    bot["shigoto"][0]["on"] = True
    return bot
