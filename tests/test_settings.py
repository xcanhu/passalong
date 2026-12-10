from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from feedback_relay.__main__ import default_data_directory
from feedback_relay.inbox import Inbox
from feedback_relay.settings import (
    Settings, configured_exe, load_settings, parse_hotkey, save_settings, source_files, validate_sources,
)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        area = TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.base = Path(area.name).resolve()
        self.inbox = Inbox(self.base / "data")

    def directory(self, name):
        path = self.base / name
        path.mkdir(exist_ok=True)
        return str(path)

    def test_default_directory_prefers_passalong_and_preserves_existing_installs(self):
        with patch.dict("os.environ", {"LOCALAPPDATA": str(self.base)}):
            preferred = self.base / "PassAlong"
            legacy = self.base / "FeedbackRelay"
            self.assertEqual(default_data_directory(), preferred)
            old_inbox = Inbox(legacy)
            key, _ = old_inbox.add("手动录入", "演示数据", str(self.base), "Codex")
            self.assertEqual(default_data_directory(), legacy)
            self.assertEqual(Inbox(default_data_directory()).item(key).text, "演示数据")
            Inbox(preferred)
            self.assertEqual(default_data_directory(), preferred)

    def test_legacy_default_directory_and_capture_preferences_are_migrated(self):
        self.inbox.save_settings(workspace=self.directory("应用"), agent="Pi",
                                 mode="鼠标中键", auto_open="0")
        config = load_settings(self.inbox)
        self.assertEqual(config.default_project.name, "应用")
        self.assertEqual(config.default_project.agent, "Pi")
        self.assertEqual(config.capture_shortcut, "鼠标中键")
        self.assertFalse(config.auto_open)
        save_settings(self.inbox, config)
        self.assertEqual(load_settings(self.inbox), config)

    def test_source_route_survives_restart_and_falls_back_when_project_removed(self):
        config, alpha = Settings().with_project("", "主项目", self.directory("alpha"), "Codex")
        config, beta = config.with_project("", "另一个项目", self.directory("beta"), "Claude Code")
        first, *other = config.sources
        config = replace(config, sources=(replace(first, project_id=beta.id), *other))
        save_settings(self.inbox, config)
        restored = load_settings(self.inbox)
        self.assertEqual(restored.destination("企业微信"), beta)
        self.assertEqual(restored.destination("飞书"), alpha)
        trimmed = restored.without_project(beta.id)
        self.assertEqual(trimmed.destination("企业微信"), alpha)
        self.assertFalse(trimmed.sources[0].project_id)

    def test_add_slack_to_existing_sources_without_overwriting_custom_bindings(self):
        config, project = Settings().with_project("", "工作项目", self.directory("repo"), "Codex")
        old = tuple(source for source in config.sources if source.name != "Slack")
        for files, enabled in [(("custom.exe",), True), (("slack.exe",), False)]:
            with self.subTest(files=files):
                saved = (replace(old[0], files=files, project_id=project.id),
                         replace(old[1], enabled=False), old[2])
                save_settings(self.inbox, replace(config, sources=saved))
                restored = load_settings(self.inbox)
                self.assertEqual(restored.sources[:-1], saved)
                slack = restored.sources[-1]
                self.assertEqual((slack.name, slack.enabled), ("Slack", enabled))
                validate_sources(restored.sources)
                self.assertEqual(restored.clients["slack.exe"], "Slack" if enabled else saved[0].name)
                customised = replace(restored, sources=(*saved, replace(slack, enabled=False, project_id=project.id)))
                save_settings(self.inbox, customised)
                self.assertEqual(load_settings(self.inbox), customised)

    def test_project_edits_validate_name_and_directory(self):
        config, project = Settings().with_project("", "主项目", self.directory("alpha"), "Codex")
        with self.assertRaisesRegex(ValueError, "同名项目"):
            config.with_project("", "主项目", self.directory("beta"), "Pi")
        with self.assertRaisesRegex(ValueError, "另一个项目"):
            config.with_project("", "不同名字", project.directory, "Pi")
        with self.assertRaisesRegex(ValueError, "工作目录不存在"):
            config.with_project(project.id, "移动目录", str(self.base / "missing"), "Pi")
        config, edited = config.with_project(project.id, "改名", project.directory, "Pi")
        self.assertEqual(edited.id, project.id)
        self.assertEqual(config.default_project.agent, "Pi")

    def test_hotkey_canonicalises_windows_modifier_mask(self):
        self.assertEqual(parse_hotkey(" alt + CTRL + f8 "), ("Ctrl+Alt+F8", 0x4003, 0x77))
        self.assertEqual(parse_hotkey("ctrl+shift+space"), ("Ctrl+Shift+Space", 0x4006, 0x20))
        for value in ("J", "Shift+J", "Ctrl+Ctrl+J", "Ctrl+F13", "Ctrl++J"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_hotkey(value)

    def test_duplicate_process_names_are_rejected_for_enabled_sources(self):
        config = Settings()
        self.assertEqual(source_files("WXWork.exe，wecom.exe;WXWORK.EXE"), ("wxwork.exe", "wecom.exe"))
        with self.assertRaises(ValueError):
            source_files("C:/WXWork.exe")
        first, second, *_ = config.sources
        colliding = replace(second, files=first.files)
        with self.assertRaisesRegex(ValueError, "同时绑定"):
            validate_sources((first, colliding))
        validate_sources((first, replace(colliding, enabled=False)))

    def test_agent_executable_must_be_a_valid_local_exe(self):
        executable = self.base / "agent.exe"
        executable.touch()
        self.assertEqual(configured_exe(str(executable)), str(executable))
        self.assertEqual(configured_exe(""), "")
        with self.assertRaisesRegex(ValueError, ".exe"):
            configured_exe(str(self.base / "missing.exe"))


if __name__ == "__main__":
    unittest.main()
