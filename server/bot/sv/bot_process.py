"""AI を 1 回だけ動かし、今回起動した分だけを子孫まで終了させる。"""
from __future__ import annotations

import math
import os
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from typing import BinaryIO

_SHUTSURYOKU = 2 * 1024 * 1024  # 標準出力と標準エラー、それぞれの上限
_Nyushutsu = tuple[Callable[[], int | None], BinaryIO, BinaryIO, BinaryIO]


if os.name == "nt":
    import ctypes as ct
    import msvcrt
    from ctypes.wintypes import BOOL, DWORD, HANDLE, LPWSTR, WORD

    _SIZE = ct.c_size_t
    _PTR = ct.c_void_p
    _OS = ct.WinDLL("kernel32", use_last_error=True)

    class _Kihon(ct.Structure):
        _fields_ = [
            ("process_time", ct.c_int64), ("job_time", ct.c_int64),
            ("flags", DWORD), ("min_ws", _SIZE), ("max_ws", _SIZE),
            ("max_processes", DWORD), ("affinity", _SIZE),
            ("priority", DWORD), ("scheduling", DWORD),
        ]

    class _Seigen(ct.Structure):
        _fields_ = [("kihon", _Kihon), ("io", ct.c_uint64 * 6), ("memory", _SIZE * 4)]

    class _Kazu(ct.Structure):
        _fields_ = [
            ("times", ct.c_int64 * 4), ("faults", DWORD), ("total", DWORD),
            ("active", DWORD), ("terminated", DWORD),
        ]

    class _Kido(ct.Structure):
        # STARTUPINFOEXW。標準入出力の 3 本だけを子に渡す。
        _fields_ = [
            ("cb", DWORD), ("reserved", LPWSTR), ("desktop", LPWSTR), ("title", LPWSTR),
            ("dimensions", DWORD * 7), ("flags", DWORD), ("show", WORD), ("pad", WORD),
            ("reserved2", _PTR), ("ire", HANDLE), ("de", HANDLE), ("error", HANDLE),
            ("attributes", _PTR),
        ]

    class _Process(ct.Structure):
        _fields_ = [("process", HANDLE), ("thread", HANDLE), ("pid", DWORD), ("tid", DWORD)]

    def _kansu(name: str, modori: type | None, *kata: type) -> Callable:
        fn = getattr(_OS, name)
        fn.argtypes = kata
        fn.restype = modori
        return fn

    _job = _kansu("CreateJobObjectW", HANDLE, _PTR, LPWSTR)
    _seigen = _kansu("SetInformationJobObject", BOOL, HANDLE, DWORD, _PTR, DWORD)
    _kazu = _kansu("QueryInformationJobObject", BOOL, HANDLE, DWORD, _PTR, DWORD, _PTR)
    _tomeru = _kansu("TerminateJobObject", BOOL, HANDLE, DWORD)
    _tojiru = _kansu("CloseHandle", BOOL, HANDLE)
    _hajime = _kansu("InitializeProcThreadAttributeList", BOOL, _PTR, DWORD, DWORD, _PTR)
    _ireru = _kansu("UpdateProcThreadAttribute", BOOL, _PTR, DWORD, _SIZE, _PTR, _SIZE, _PTR, _PTR)
    _owari = _kansu("DeleteProcThreadAttributeList", None, _PTR)
    _tsukuru = _kansu("CreateProcessW", BOOL, LPWSTR, LPWSTR, _PTR, _PTR, BOOL, DWORD,
                     _PTR, LPWSTR, _PTR, _PTR)
    _matsu = _kansu("WaitForSingleObject", DWORD, HANDLE, DWORD)
    _kekka = _kansu("GetExitCodeProcess", BOOL, HANDLE, _PTR)

    def _tashika(ok: int | None) -> None:
        if not ok:
            raise ct.WinError(ct.get_last_error())

    def _nokosanai(job: int) -> None:
        _tashika(_tomeru(job, 1))
        kazu = _Kazu()
        kigen = time.monotonic() + 3
        while True:
            _tashika(_kazu(job, 1, ct.byref(kazu), ct.sizeof(kazu), None))
            if not kazu.active:
                return
            if time.monotonic() >= kigen:
                raise OSError("AI の終了を確かめられなかった")
            time.sleep(0.01)

    def _kankyo(env: dict[str, str] | None) -> ct.Array | None:
        if env is None:
            return None
        if any(not key or "=" in key or "\0" in key or "\0" in val for key, val in env.items()):
            raise ValueError("起動の設定が正しくない")
        bun = "".join(f"{key}={env[key]}\0" for key in sorted(env, key=str.upper))
        return ct.create_unicode_buffer(bun or "\0")

    @contextmanager
    def _windows(cmd: list[str], cwd: Path, env: dict[str, str] | None,
                 pipes: ExitStack) -> Iterator[_Nyushutsu]:
        # CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT | EXTENDED_STARTUPINFO_PRESENT
        flags = 0x08000000 | 0x00000400 | 0x00080000
        exe = cmd[0] if os.path.isabs(cmd[0]) else shutil.which(cmd[0])
        if not exe:
            raise FileNotFoundError("AI が見つからない")
        if Path(exe).suffix.lower() != ".exe":
            raise OSError("AI を直接起動できない")
        with ExitStack() as ato:
            job = _job(None, None)
            _tashika(job)
            ato.callback(_tojiru, job)
            seigen = _Seigen()
            seigen.kihon.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            _tashika(_seigen(job, 9, ct.byref(seigen), ct.sizeof(seigen)))
            with ExitStack() as ko:
                kido = _Kido()
                kido.cb = ct.sizeof(kido)
                kido.flags = 0x101  # STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW (SW_HIDE)
                size = _SIZE()
                _hajime(None, 2, 0, ct.byref(size))
                attrs = ct.create_string_buffer(size.value)
                _tashika(_hajime(attrs, 2, 0, ct.byref(size)))
                ko.callback(_owari, attrs)
                kido.attributes = ct.addressof(attrs)
                # 起動後の関連付けでは、子が先に動いた場合に止められなくなる。
                # PROC_THREAD_ATTRIBUTE_JOB_LIST で作成と同時に指定する。失敗時は起動しない。
                jobs = (HANDLE * 1)(job)
                _tashika(_ireru(attrs, 0, 0x2000D, jobs, ct.sizeof(jobs), None, None))
                oya_gawa = []
                ko_gawa = []
                for nyuryoku in (True, False, False):
                    yomu, kaku = os.pipe()
                    oya_fd, ko_fd = (kaku, yomu) if nyuryoku else (yomu, kaku)
                    ko.callback(os.close, ko_fd)
                    pipe = os.fdopen(oya_fd, "wb" if nyuryoku else "rb", buffering=0)
                    pipes.callback(pipe.close)
                    oya_gawa.append(pipe)
                    os.set_inheritable(ko_fd, True)
                    ko_gawa.append(msvcrt.get_osfhandle(ko_fd))
                kido.ire, kido.de, kido.error = ko_gawa
                handles = (HANDLE * 3)(*ko_gawa)
                _tashika(_ireru(attrs, 0, 0x20002, handles, ct.sizeof(handles), None, None))
                proc = _Process()
                args = ct.create_unicode_buffer(subprocess.list2cmdline(cmd))
                _tashika(_tsukuru(exe, args, None, None, True, flags, _kankyo(env),
                                  str(cwd), ct.byref(kido), ct.byref(proc)))
                ko.callback(_tojiru, proc.thread)
                ato.callback(_tojiru, proc.process)
                ato.callback(_nokosanai, job)

            def poll() -> int | None:
                joutai = _matsu(proc.process, 0)
                if joutai == 258:  # WAIT_TIMEOUT
                    return None
                _tashika(joutai == 0)
                code = DWORD()
                _tashika(_kekka(proc.process, ct.byref(code)))
                return code.value

            yield poll, *oya_gawa


@contextmanager
def _sonota(cmd: list[str], cwd: Path, env: dict[str, str] | None,
            pipes: ExitStack) -> Iterator[_Nyushutsu]:
    # ponytail: Windows 以外の検査用。自分で別のセッションを作る子には対応しない。
    proc = pipes.enter_context(subprocess.Popen(
        cmd, cwd=cwd, env=env, shell=False, start_new_session=True, bufsize=0,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
    try:
        yield proc.poll, proc.stdin, proc.stdout, proc.stderr
    finally:
        with suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(timeout=3)


def ugokasu(cmd: list[str], cwd: Path, nyuryoku: str, byou: float, tome: threading.Event,
            env: dict[str, str] | None = None,
            owari: Callable[[bytes], bool] | None = None) -> subprocess.CompletedProcess[str]:
    """時間切れと手動の停止を区別する。標準入力が詰まっていても停止できる。

    owari は、出力を最後まで受け取れたかを答える。agy と Grok は答えを出したあとも数十秒から数分
    終わらないので、受け取れた時点で子孫まで止め、終了番号 0 として返す。"""
    if not isinstance(cmd, list) or not cmd or any(not isinstance(x, str) or "\0" in x for x in cmd):
        raise ValueError("起動の設定が正しくない")
    if not math.isfinite(byou):
        raise ValueError("時間の上限が正しくない")
    kigen = time.monotonic() + byou
    de, error = bytearray(), bytearray()
    mondai: list[OSError] = []
    tochuu = threading.Event()

    def kakunin() -> None:
        if tome.is_set():
            raise InterruptedError("途中で止めた")
        if time.monotonic() >= kigen:
            raise TimeoutError("時間の上限を過ぎた")
        if mondai:
            raise mondai[0]

    def yomu(pipe: BinaryIO, saki: bytearray) -> None:
        try:
            while data := pipe.read(65536):
                if len(saki) + len(data) > _SHUTSURYOKU:
                    mondai.append(OSError("AI の答えが長すぎた"))
                    break
                saki.extend(data)
        except OSError as exc:
            mondai.append(exc)

    def kaku(pipe: BinaryIO, bun: bytes) -> None:
        try:
            with pipe:
                nokori = memoryview(bun)
                while nokori:
                    nagasa = pipe.write(nokori[:65536])
                    if not nagasa:
                        raise OSError("AI に頼みを渡せなかった")
                    nokori = nokori[nagasa:]
        except BrokenPipeError:
            tochuu.set()
        except OSError as exc:
            mondai.append(exc)

    kakunin()
    bun = nyuryoku.encode("utf-8")
    kido = _windows if os.name == "nt" else _sonota
    tsushin: list[threading.Thread] = []
    with ExitStack() as pipes:
        def matsu() -> None:
            # 子が標準出力を開いたままでも、先に子孫を終了してから読み終わりを待つ。
            owari = time.monotonic() + 3
            for thread in tsushin:
                thread.join(max(0.0, owari - time.monotonic()))

        with kido(cmd, cwd, env, pipes) as (poll, stdin, stdout, stderr):
            pipes.callback(matsu)
            kakunin()
            for fn, pipe, data in [(yomu, stdout, de), (yomu, stderr, error), (kaku, stdin, bun)]:
                thread = threading.Thread(target=fn, args=(pipe, data), daemon=True)
                thread.start()
                tsushin.append(thread)
            mita = 0
            while (code := poll()) is None:
                kakunin()
                if owari and len(de) != mita and not tsushin[2].is_alive():
                    mita = len(de)
                    if owari(bytes(de)):
                        code = 0
                        break
                tome.wait(min(0.03, max(0.0, kigen - time.monotonic())))
    kakunin()
    if code == 0 and tochuu.is_set():
        raise OSError("AI に頼みを最後まで渡せなかった")
    if any(thread.is_alive() for thread in tsushin):
        raise OSError("AI の答えを最後まで読めなかった")
    return subprocess.CompletedProcess(cmd, code, de.decode("utf-8-sig", "replace"), error.decode("utf-8", "replace"))
