"""项目、消息来源和启动方式的本地配置。"""

from dataclasses import asdict, dataclass, replace
import json
from pathlib import Path
import re
from uuid import uuid4

from .agents import workspace_path
from .inbox import AGENTS


DEFAULT_HOTKEY = "Ctrl+Alt+J"
_MODIFIERS = {"ctrl": 2, "alt": 1, "shift": 4}
_KEY_VALUES = {"Space": 0x20, **{f"F{n}": 0x6F + n for n in range(1, 13)}}
_EXE_NAME = re.compile(r"[^\\/:*?\"<>|\s,，;；]+\.exe", re.IGNORECASE)


@dataclass(frozen=True)
class Project:
    id: str
    name: str
    directory: str
    agent: str


@dataclass(frozen=True)
class Source:
    name: str
    files: tuple[str, ...]
    enabled: bool = True
    project_id: str = ""


DEFAULT_SOURCES = (
    Source("企业微信", ("wxwork.exe", "wecom.exe")),
    Source("飞书", ("feishu.exe", "lark.exe")),
    Source("钉钉", ("dingtalk.exe",)),
    Source("Slack", ("slack.exe",)),
)


@dataclass(frozen=True)
class Settings:
    projects: tuple[Project, ...] = ()
    default_id: str = ""
    sources: tuple[Source, ...] = DEFAULT_SOURCES
    capture_enabled: bool = True
    capture_mode: str = "middle"
    hotkey: str = DEFAULT_HOTKEY
    auto_open: bool = True
    claude_exe: str = ""
    pi_exe: str = ""
    language: str = "system"
    choose_on_capture: bool = False
    launch_cli: bool = False
    prompt: str = ""

    @property
    def default_project(self):
        return self.project(self.default_id)

    @property
    def clients(self):
        return {file: source.name for source in self.sources if source.enabled for file in source.files}

    @property
    def capture_shortcut(self):
        return self.hotkey if self.capture_mode == "keyboard" else "鼠标中键"

    def project(self, project_id):
        return next((project for project in self.projects if project.id == project_id), None)

    def destination(self, source_name):
        source = next((item for item in self.sources if item.name == source_name), None)
        if source and source.enabled and source.project_id:
            return self.project(source.project_id) or self.default_project
        return self.default_project

    def executable(self, agent):
        return {"Claude Code": self.claude_exe, "Pi": self.pi_exe}.get(agent, "")

    def with_project(self, project_id, name, directory, agent):
        name = name.strip()
        if not name or len(name) > 50:
            raise ValueError("请输入 1 至 50 个字符的项目名称。")
        if agent not in AGENTS:
            raise ValueError("请选择项目使用的智能体。")
        directory = str(workspace_path(directory))
        for item in self.projects:
            if item.id == project_id:
                continue
            if item.name.casefold() == name.casefold():
                raise ValueError("已有同名项目，请换一个名称。")
            if item.directory.casefold() == directory.casefold():
                raise ValueError("这个目录已绑定到另一个项目。")
        project = Project(project_id or uuid4().hex, name, directory, agent)
        if project_id:
            projects = tuple(project if item.id == project_id else item for item in self.projects)
        else:
            projects = (*self.projects, project)
        return replace(self, projects=projects, default_id=self.default_id or project.id), project

    def without_project(self, project_id):
        projects = tuple(project for project in self.projects if project.id != project_id)
        default_id = self.default_id
        if default_id == project_id:
            default_id = projects[0].id if projects else ""
        sources = tuple(replace(source, project_id="") if source.project_id == project_id else source
                        for source in self.sources)
        return replace(self, projects=projects, default_id=default_id, sources=sources)


def parse_hotkey(value):
    parts = [part.strip().casefold() for part in value.split("+")]
    modifiers, key = parts[:-1], parts[-1].upper()
    if not modifiers or len(set(modifiers)) != len(modifiers) or any(
        item not in _MODIFIERS for item in modifiers
    ) or not {"ctrl", "alt"}.intersection(modifiers):
        raise ValueError("快捷键需要 Ctrl 或 Alt，可加 Shift，例如 Ctrl+Alt+J。")
    key = "Space" if key == "SPACE" else key
    if key in _KEY_VALUES:
        code = _KEY_VALUES[key]
    elif len(key) == 1 and key.isascii() and key.isalnum():
        code = ord(key)
    else:
        raise ValueError("主键支持 A–Z、0–9、F1–F12 和 Space。")
    label = "+".join((*[item.capitalize() for item in _MODIFIERS if item in modifiers], key))
    return label, sum(_MODIFIERS[item] for item in modifiers) | 0x4000, code


def source_files(value):
    parts = tuple(dict.fromkeys(item.casefold() for item in re.split(r"[,，;；\s]+", value.strip()) if item))
    if not parts or any(not _EXE_NAME.fullmatch(item) for item in parts):
        raise ValueError("请填写 .exe 文件名。多个名称可用逗号分隔。")
    return parts


def validate_sources(sources):
    names = {}
    for source in sources:
        if not source.enabled:
            continue
        for file in source.files:
            other = names.setdefault(file, source.name)
            if other != source.name:
                raise ValueError(f"{file} 同时绑定了「{other}」和「{source.name}」。")


def configured_exe(value):
    if not value.strip():
        return ""
    path = Path(value.strip()).expanduser().resolve()
    if not path.is_file() or path.suffix.casefold() != ".exe":
        raise ValueError("请选择本机已存在的 .exe 文件，或留空使用自动检测。")
    return str(path)


def load_settings(inbox):
    stored = inbox.settings()
    raw = stored.get("configuration")
    if raw:
        payload = json.loads(raw)
        projects = tuple(Project(**item) for item in payload["projects"])
        sources = tuple(Source(item["name"], tuple(item["files"]), item["enabled"], item["project_id"])
                        for item in payload["sources"])
        saved_names = {source.name for source in sources}
        saved_files = {file.casefold() for source in sources for file in source.files}
        for default in DEFAULT_SOURCES:
            if default.name not in saved_names:
                # 升级时保留用户为其他来源配置的进程名。
                sources += (replace(default, enabled=saved_files.isdisjoint(default.files)),)
        return Settings(**{**payload, "projects": projects, "sources": sources})
    config = Settings(
        capture_mode="middle" if stored.get("mode", "鼠标中键") == "鼠标中键" else "keyboard",
        auto_open=stored.get("auto_open", "1") == "1",
    )
    if stored.get("workspace"):
        directory = stored["workspace"]
        agent = stored.get("agent", "Codex")
        project = Project("legacy", Path(directory).name or "默认项目", directory,
                          agent if agent in AGENTS else "Codex")
        config = replace(config, projects=(project,), default_id=project.id)
    return config


def save_settings(inbox, config):
    inbox.save_settings(configuration=json.dumps(asdict(config), ensure_ascii=False))
