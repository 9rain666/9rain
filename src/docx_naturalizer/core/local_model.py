"""Optional local model backend (the "full" edition).

Ships as: a GGUF model + llama.cpp's ``llama-server.exe`` next to the exe:

    9rain/
    ├── 9rain.exe
    ├── _internal/
    ├── llama/llama-server.exe
    └── models/qwen3-aigc-Q4_K_M.gguf

Nothing here runs in the lite build — :func:`load_default` returns ``None``
when the layout is absent, and the pipeline silently stays rule-based.
"""

from __future__ import annotations

import glob
import json
import os
import socket
import threading
import subprocess
import sys
import time
import urllib.error
import urllib.request

SYSTEM_PROMPT = (
    "你是中文文本降AIGC改写专家。你的任务是在不改变原意、不增加事实、不删减关键信息的前提下，"
    "将文本改写为自然、流畅、有个人表达痕迹的人类写作风格。"
    "硬性要求：句式必须长短参差，混合使用 8-18 字的短句和 40-70 字的长句，"
    "绝对避免所有句子都落在 25-40 字之间；可以合并或拆分原句；"
    "不要保留原文的套话开场（综上所述、值得注意的是、在当今社会、不难发现等）。"
    "图表编号、引用编号（如 图1、表2、[3]）必须原样保留，不要改动或添加空格。"
    "只输出改写后的正文，不要解释。"
)
USER_PREFIX = "请将下面文本进行降AIGC改写，保留原意与信息完整性，风格自然、不机械：\n\n"


def _app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    # dev fallback: allow pointing at a scratch directory for experiments
    return os.environ.get("DN_MODEL_DIR") or os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "model-test")
    )


def _candidates(base: str | None = None) -> list[tuple[str, bool]]:
    """Runtime candidates in preference order: (exe, uses_gpu)."""
    base = base or _app_dir()
    out: list[tuple[str, bool]] = []
    if os.environ.get("DN_FORCE_CPU") != "1":
        gpu = os.path.join(base, "llama-vulkan", "llama-server.exe")
        if os.path.isfile(gpu):
            out.append((gpu, True))
    cpu = os.path.join(base, "llama", "llama-server.exe")
    if os.path.isfile(cpu):
        out.append((cpu, False))
    return out


def find_layout(base: str | None = None) -> tuple[str, str] | None:
    """Return ``(llama_server_exe, gguf_path)`` when the full layout exists."""
    base = base or _app_dir()
    candidates = _candidates(base)
    if not candidates:
        return None
    # packaged layout uses models/; a dev scratch dir may keep the gguf at root
    ggufs = sorted(glob.glob(os.path.join(base, "models", "*.gguf")))
    if not ggufs:
        ggufs = sorted(glob.glob(os.path.join(base, "*.gguf")))
    if not ggufs:
        return None
    return candidates[0][0], ggufs[0]


def model_available() -> bool:
    try:
        return find_layout() is not None
    except Exception:  # noqa: BLE001
        return False


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LocalModel:
    """Owns one llama-server subprocess and exposes a rewrite call."""

    def __init__(self, llama_exe: str, model_path: str, threads: int | None = None,
                 gpu: bool = False) -> None:
        self.llama_exe = llama_exe
        self.model_path = model_path
        self.threads = threads or max(2, (os.cpu_count() or 4) - 1)
        self.gpu = gpu
        self.port = 0
        self.proc: subprocess.Popen | None = None
        self.last_error = ""

    # -- lifecycle --------------------------------------------------------
    def start(self, timeout: float | None = None) -> bool:
        self.port = _free_port()
        timeout = timeout if timeout is not None else (45.0 if self.gpu else 90.0)
        cmd = [
            self.llama_exe,
            "-m", self.model_path,
            "--host", "127.0.0.1",
            "--port", str(self.port),
            "-c", "4096",
            "-t", str(self.threads),
            "--no-webui",
        ]
        if self.gpu:
            # Offload every layer; llama.cpp falls back to CPU layers if the
            # model does not fit in VRAM.
            cmd += ["-ngl", "99"]
        flags = 0
        if os.name == "nt":
            flags = 0x08000000  # CREATE_NO_WINDOW
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, creationflags=flags)
        except OSError as exc:
            self.last_error = f"无法启动 llama-server：{exc}"
            return False

        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                self.last_error = "llama-server 启动后立即退出（模型文件或运行时可能不完整）"
                return False
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    if json.loads(r.read().decode("utf-8")).get("status") == "ok":
                        return True
            except (urllib.error.URLError, OSError, ValueError):
                pass
            time.sleep(1.0)
        self.last_error = f"llama-server 在 {timeout:.0f}s 内未就绪"
        self.stop()
        return False

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=8)
            except Exception:  # noqa: BLE001
                try:
                    self.proc.kill()
                except Exception:  # noqa: BLE001
                    pass
        self.proc = None

    # -- inference --------------------------------------------------------
    def rewrite(self, text: str, timeout: float = 180.0) -> str:
        if not self.proc or self.proc.poll() is not None:
            return ""
        body = {
            "model": "local",
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": USER_PREFIX + text},
            ],
            "temperature": 0.8,
            "top_p": 0.9,
            "max_tokens": 1200,
            "stream": False,
            # Qwen3 keeps thinking on by default; with it on, llama-server puts
            # the whole rewrite into reasoning_content and leaves content empty.
            "chat_template_kwargs": {"enable_thinking": False},
        }
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/v1/chat/completions",
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return (data["choices"][0]["message"].get("content") or "").strip()
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"模型调用失败：{exc}"
            return ""


_model: LocalModel | None = None
_lock = threading.Lock()
_last_error = ""


def load_default() -> LocalModel | None:
    """Return a started model, or None when the model is absent or broken.

    Serialised with a lock: the UI has two paths (run and the clean-version
    button) that can both reach this, and two llama-server processes would
    leak one of them.
    """
    global _model, _last_error
    with _lock:
        if _model is not None:
            return _model
        base = _app_dir()
        candidates = _candidates(base)
        if not candidates:
            return None
        ggufs = sorted(glob.glob(os.path.join(base, "models", "*.gguf")))
        if not ggufs:
            ggufs = sorted(glob.glob(os.path.join(base, "*.gguf")))
        if not ggufs:
            return None
        # Try the GPU runtime first; fall back to CPU when it cannot start
        # (no Vulkan driver, driver crash, out of VRAM for the context, ...).
        for exe, uses_gpu in candidates:
            model = LocalModel(exe, ggufs[0], gpu=uses_gpu)
            if model.start():
                _model = model
                return model
            _last_error = model.last_error or "模型启动失败"
        return None


def last_error() -> str:
    """Why the last load_default() failed, for surfacing in the UI."""
    return _last_error


def shutdown() -> None:
    global _model
    if _model is not None:
        _model.stop()
        _model = None
