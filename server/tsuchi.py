"""PC の通知。セッションから質問か許可の求めが来たら、Windows の通知を出す。報告が届いただけの物は出さない。

- PC の画面が見えている間は出さない (画面が 1 秒ごとに「見えている」と知らせてくる)。別のタブを見ている間・最小化している間・閉じている間は出す
- 音は鳴らさない。続けて来た分は、15 秒ごとに 1 つにまとめる
- 通知を押すと、その質問の画面が開く。GoalDesk.exe を入れてあれば、そのウィンドウで開く。無ければブラウザで開く
- GoalDesk が起動したセッションと、外のターミナルのセッションは、画面を閉じている間は 10 秒ごとに読む (kinou/soto.py の TOKIDOKI)。その分だけ、通知が遅れることがある
- 通知の差出人の名前とアイコンは HKCU/Software/Classes/AppUserModelId/<AUMID> に書く。消せば元に戻る

tsuchi.py --tameshi    試しの通知を 1 つ出す
"""
from __future__ import annotations

import html
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import kishu as KS

if TYPE_CHECKING:
    import ugoku_seki as US

HERE = Path(__file__).resolve().parent
AUMID = "GoalDesk.Tsuchi"
MATOMERU, MIETA = 15, 8                         # 続けて出すときに空ける秒数・画面が見えていたとみなす秒数
PS = r"""
$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$x = New-Object Windows.Data.Xml.Dom.XmlDocument
$x.LoadXml([Console]::In.ReadToEnd())
$t = New-Object Windows.UI.Notifications.ToastNotification $x
$t.Tag = 'machi'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('%s').Show($t)
""" % AUMID


def namae() -> str:
    """このアプリの名前。画面の題と同じ"""
    m = re.search(r"<title>(.*?)</title>", (HERE / "pc.html").read_text(encoding="utf-8"))
    return html.unescape(m[1]) if m else "GoalDesk"


def touroku() -> None:
    """通知の差出人の名前とアイコンを書く"""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{AUMID}") as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, namae())
        if (HERE / "icon-180.png").is_file():
            winreg.SetValueEx(k, "IconUri", 0, winreg.REG_SZ, str(HERE / "icon-180.png"))


def apuri() -> bool:
    """GoalDesk.exe が入っていて、goaldesk: で始まるリンクを受けるか"""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\goaldesk\shell\open\command") as k:
            return Path(winreg.QueryValueEx(k, "")[0].split('"')[1]).is_file()
    except (OSError, IndexError):
        return False


def kumu(l: list[dict[str, Any]], url: str) -> str:
    """通知 1 つの XML。l = [{id, t 会話の名前, q 質問}]。新しい順"""
    e = lambda w, n: html.escape((w[:n] + "…" if len(w) > n else w) or " ")      # noqa: E731
    gyou = [l[0]["t"], l[0]["q"]] if len(l) == 1 else [f"{len(l)} つのセッションが、答えを待っている", "\n".join(e0["t"][:40] for e0 in l[:3]) + (f"\nほか {len(l) - 3} つ" if len(l) > 3 else "")]
    saki = f"goaldesk:{l[0]['id']}" if apuri() else f"{url}#ban/s-{l[0]['id']}" if l[0]["id"] else f"{url}#ban"
    return (f'<toast activationType="protocol" launch="{html.escape(saki)}"><visual><binding template="ToastGeneric">'
            f'<text hint-maxLines="1">{e(gyou[0], 60)}</text><text>{e(gyou[1], 160)}</text></binding></visual><audio silent="true"/></toast>')


def dasu(x: str) -> None:
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "[Console]::InputEncoding = [Text.Encoding]::UTF8;" + PS], input=x, capture_output=True, encoding="utf-8", errors="replace", timeout=40, creationflags=KS.URA)
    if r.returncode or r.stderr.strip():
        raise RuntimeError(r.stderr.strip()[:300] or f"終了コード {r.returncode}")


class Tsuchi:
    def __init__(self, gb: US.Genba, soto: Any, url: Callable[[], str], dasu: Callable[[str], None] = dasu) -> None:
        self.gb, self.soto, self.url, self.dasu = gb, soto, url, dasu      # soto = kinou/soto.py の Genba
        self.mieta = 0.0                         # PC の画面が、最後に見えていた時刻
        self.hajime = time.time()
        self.deta: dict[str, tuple[str, float]] = {}      # 会話 → 知らせた (か、画面で見えていた) 質問
        self.saigo = 0.0

    def machi(self) -> list[dict[str, Any]]:
        """答えを待っている物。新しい順。同じ会話が両方にあれば、mycmux の方"""
        m: dict[str, dict[str, Any]] = {}
        for gb in (self.soto, self.gb):
            if gb:
                with gb.jou:
                    m.update({s.id: dict(s.gata) for s in gb.seki.values()})
        return sorted((g for g in m.values() if g.get("st") in ("toi", "mon", "kaku") and not g.get("mita")), key=lambda g: -g["at"])

    def miru(self) -> None:
        l, now = self.machi(), time.time()
        ima = {g["id"]: (g["st"], g["at"]) for g in l}
        self.deta = {i: x for i, x in self.deta.items() if ima.get(i) == x}
        mieru = now - self.mieta < MIETA
        a = [g for g in l if g["id"] not in self.deta and (not mieru or self.mieta > g["at"] + 1)]      # 質問が来たあとにも見えていた物だけを、見たことにする。画面を隠した直後に来た質問は、あとで知らせる
        if not a or (not mieru and now - self.saigo < MATOMERU):
            return
        self.deta.update({g["id"]: ima[g["id"]] for g in a})
        a = [g for g in a if g["at"] >= self.hajime - 5]      # 起動する前から待っていた物は、あらためて知らせない
        if a and not mieru:
            self.saigo = now
            self.dasu(kumu([{"id": g["id"], "t": g["t"], "q": g.get("q") or "答えを待っている"} for g in a], self.url()))

    def mawaru(self) -> None:
        try:
            touroku()
        except OSError as e:
            print("通知の名前を書けなかった", e, flush=True)
        while not self.gb.tomare.wait(1):
            try:
                self.miru()
            except Exception as e:              # noqa: BLE001  通知が出せなくても、画面は動かし続ける
                self.gb.sokoneta("通知", e)

    def start(self) -> None:
        threading.Thread(target=self.mawaru, daemon=True).start()


if __name__ == "__main__" and "--tameshi" in sys.argv:
    import kidou
    touroku()
    dasu(kumu([{"id": "", "t": "試しの通知", "q": "押すと「要確認」が開く"}], kidou.adoresu(KS.HONBAN)))
