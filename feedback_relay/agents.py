"""将同一份本地反馈交给不同的编码智能体。"""

import json
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import quote, urlencode
from uuid import uuid4

from .inbox import make_draft
from .images import MISSING
from .codex_attachments import ATTACH_ERROR, attach_to_draft


MAX_CODEX_URI = 1900


def codex_uri(workspace, prompt):
    return "codex://threads/new?" + urlencode(
        {"path": str(workspace), "prompt": prompt}, quote_via=quote
    )


def workspace_path(value):
    if not value.strip():
        raise ValueError("请先选择工作目录。")
    path = Path(value).expanduser().resolve()
    if not path.is_dir():
        raise ValueError("工作目录不存在，请重新选择。")
    return path


def _node_agent(command, packages):
    """直接运行 npm 安装的 JS 入口，避免把反馈作为批处理参数交给命令解释器。"""
    node = shutil.which("node.exe")
    shim = shutil.which(f"{command}.cmd")
    if not node or not shim:
        return None
    shim_dir = Path(shim).parent
    modules = shim_dir.parent if shim_dir.name.casefold() == ".bin" else shim_dir / "node_modules"
    for package in packages:
        root = modules / package
        try:
            metadata = json.loads((root / "package.json").read_text(encoding="utf-8"))
            binary = metadata["bin"]
            relative = binary[command] if isinstance(binary, dict) else binary
            entry = (root / relative).resolve()
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if entry.is_relative_to(root.resolve()) and entry.is_file():
            return [node, str(entry)]
    return None


def agent_command(agent, executable=""):
    if executable:
        path = Path(executable)
        return [str(path)] if path.is_file() and path.suffix.casefold() == ".exe" else None
    command, packages = {
        "Claude Code": ("claude", ("@anthropic-ai/claude-code",)),
        "Pi": ("pi", ("@earendil-works/pi-coding-agent", "@mariozechner/pi-coding-agent")),
    }[agent]
    native = shutil.which(f"{command}.exe")
    return [native] if native else _node_agent(command, packages)


def codex_registered():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "codex") as key:
            winreg.QueryValueEx(key, "URL Protocol")
        return True
    except OSError:
        return False


def file_reference(path, language):
    label = "Read the message in this file" if language == "en" else "请读取以下文件中的消息"
    return f"{label}\n{path}"


def open_feedback(inbox, feedback, *, executable="", language="zh", prompt=""):
    if feedback.images and not feedback.has_content:
        raise ValueError(MISSING)
    workspace = workspace_path(feedback.workspace)
    if any(path and not Path(path).is_file() for path in feedback.images):
        raise ValueError("找不到已保存的图片，请重新采集。")
    if feedback.agent == "Codex":
        paths = tuple(path for path in feedback.images if path)
        body = make_draft(feedback, language, prompt, include_paths=False)
        marker = f"PassAlong-{uuid4().hex[:12]}" if paths else ""
        uri = codex_uri(workspace, marker or body)
        if not paths and len(uri) > MAX_CODEX_URI:
            path = inbox.draft_file(feedback, language, prompt)
            uri = codex_uri(workspace, file_reference(path, language))
        if len(uri) > MAX_CODEX_URI:
            raise ValueError("工作目录或草稿路径过长。可复制草稿，再在 Codex 中打开项目。")
        try:
            os.startfile(uri)
        except OSError as exc:
            raise OSError("Windows 无法打开 Codex 桌面链接。请检查 Codex 安装，或使用「复制草稿」。") from exc
        if paths:
            try:
                attach_to_draft(marker, body, paths)
            except ValueError:
                raise
            except Exception as exc:
                raise ValueError(ATTACH_ERROR) from exc
        return

    command = agent_command(feedback.agent, executable)
    if not command:
        raise ValueError(f"找不到 {feedback.agent}。请在「智能体」中检查安装位置。")
    draft = inbox.draft_file(feedback, language, prompt)
    # 子进程拿到固定指令与本地文件路径，聊天原文始终留在文件里。
    subprocess.Popen([*command, file_reference(draft, language)], cwd=workspace, shell=False,
                     creationflags=subprocess.CREATE_NEW_CONSOLE)
