"""산출물 폴더와 도구·다운로드 폴더 고르기, 원라인 설치본의 자동 삭제.

GSI_DIR와 IME_APK는 set_tools_dir가 바꾼다. 다른 모듈은 값을 복사하지 말고 folders.GSI_DIR처럼 읽어야 한다.
"""
import os
import subprocess
from pathlib import Path

from . import env
from . import toolchain as _tc
from .i18n import t
from .runner import IS_WIN, NO_WINDOW, ROOT
from .ui import Abort

# 받은 큰 파일은 임시 작업 폴더의 downloads/
GSI_DIR = _tc.DOWNLOADS / "gsi"
IME_APK = _tc.DOWNLOADS / "ime" / "HeliBoard_4.2-release.apk"


def default_output_dir():
    """산출물·백업 폴더의 기본값. NPAY_OUTPUT_DIR이 있으면 그것."""
    if os.environ.get("NPAY_OUTPUT_DIR"):
        return os.environ["NPAY_OUTPUT_DIR"]
    documents = Path.home() / "Documents"
    # 문서 폴더가 없으면 홈 아래에 두되, 원라인 설치 위치(~/npay-connect)와 겹치지 않는 이름을 쓴다.
    return str(documents / "npay-connect" if documents.is_dir() else Path.home() / "npay-connect-output")


def check_output_dir(path):
    """산출물·백업 폴더로 쓸 수 있는지 보고 만든다. 프로그램 폴더는 설치가 끝나면 지워지므로 그 안은 안 된다."""
    text = str(path or "").strip()
    if not text:
        raise Abort(t("flow.output.empty"))
    picked = Path(os.path.expanduser(text)).resolve()
    if picked == ROOT or ROOT in picked.parents:
        raise Abort(t("flow.output.inside_program", path=ROOT))
    try:
        picked.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise Abort(t("flow.output.cannot_create", path=picked, error=exc)) from exc
    return picked


def check_tools_dir(path):
    """도구·다운로드 폴더로 쓸 수 있는지 보고 만든다. 비우면 기본(OS 임시 폴더)이라 None을 돌려준다.
    프로그램 폴더는 설치가 끝나면 지워지므로 그 안은 안 된다."""
    text = str(path or "").strip()
    if not text or Path(os.path.expanduser(text)).resolve() == _tc.default_temp_root().resolve():
        return None
    picked = Path(os.path.expanduser(text)).resolve()
    if picked == ROOT or ROOT in picked.parents:
        raise Abort(t("flow.tools.inside_program", path=ROOT))
    try:
        picked.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise Abort(t("flow.output.cannot_create", path=picked, error=exc)) from exc
    return picked


def set_tools_dir(path):
    """도구·다운로드 폴더를 바꾼다(None이면 기본). 이 프로세스에서 그 폴더를 쓰는 값(도구, GSI, HeliBoard 위치)도
    함께 바꾼다. 이미 받은 도구는 옮기지 않고 1단계가 새 위치에 다시 받는다."""
    global GSI_DIR, IME_APK
    _tc.choose_temp_root(path)
    env.TC = _tc.DIR
    GSI_DIR = _tc.DOWNLOADS / "gsi"
    IME_APK = _tc.DOWNLOADS / "ime" / "HeliBoard_4.2-release.apk"
    return _tc.TEMP


def schedule_self_delete(root=ROOT, tools=None):
    """이 프로세스가 끝난 뒤 프로그램 폴더와 임시 작업 폴더(npay-connect/: 도구와 받은 큰 파일)를 지우는
    분리된 프로세스를 띄운다 (원라인 설치본만). 실행 중인 Python과 venv를 지우려면 프로세스가 먼저 끝나야 해서
    기다렸다가 지운다. 임시 작업 폴더는 이름이 npay-connect일 때만 지운다(NPAY_TEMP를 엉뚱한 곳으로 잡은 경우 보호).
    사용자가 시작 화면에서 고른 도구 폴더는 지우지 않는다(산출물 폴더와 같은 이름이거나 같은 곳일 수 있다)."""
    root = Path(root).resolve()
    if not (root / ".npay-installed").is_file() or (root / ".git").exists():
        return False
    if tools is None:
        tools = None if (_tc.CHOSEN or os.environ.get("NPAY_TEMP")) else _tc.TEMP
    if tools is None:
        tools = root  # 프로그램 폴더만 지운다
    tools = Path(tools).resolve()
    targets = [root] + ([tools] if tools.name == "npay-connect" and tools != root else [])
    pid = os.getpid()
    if IS_WIN:
        removes = "; ".join(f"Remove-Item -LiteralPath '{str(p).replace(chr(39), chr(39) * 2)}' -Recurse -Force "
                            "-ErrorAction SilentlyContinue" for p in targets)
        script = f"Wait-Process -Id {pid} -ErrorAction SilentlyContinue; Start-Sleep -Seconds 1; {removes}"
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | NO_WINDOW
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                         cwd=os.environ.get("SystemRoot", "C:\\"), creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["/bin/sh", "-c", 'pid=$1; shift; while kill -0 "$pid" 2>/dev/null; do sleep 1; done; rm -rf "$@"',
                          "sh", str(pid), *map(str, targets)], cwd="/", start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True
