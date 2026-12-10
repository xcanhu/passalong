"""在 Windows 上向指定的 Codex 草稿粘贴一组图片，并验证附件出现。"""

import time
from pathlib import Path


ATTACH_ERROR = "未能确认全部图片附件。请检查 Codex 草稿，或在历史记录中重新交办。"
OCCUPIED = "Codex 草稿里已有附件。请先处理这份草稿，再从历史记录交办本条。"


def attach_to_draft(marker, body, paths):
    # WinForms 剪贴板要求 STA。快捷采集和历史记录的调用线程均不保证是 STA。
    import clr

    clr.AddReference("System.Windows.Forms")
    for assembly in ("UIAutomationClient", "UIAutomationTypes"):
        clr.AddReference(f"{assembly}, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35")
    from System.Threading import ApartmentState, Thread, ThreadStart

    errors = []

    def run():
        try:
            _paste(marker, body, paths)
        except Exception as exc:
            errors.append(exc)

    worker = Thread(ThreadStart(run))
    worker.SetApartmentState(ApartmentState.STA)
    worker.Start()
    worker.Join()
    if errors:
        raise errors[0]


def _paste(marker, body, paths):
    from System.Collections.Specialized import StringCollection
    from System.Windows.Automation import (
        Automation, AutomationElement, ControlType, PropertyCondition, TreeScope, TreeWalker, ValuePattern,
    )
    from System.Windows.Forms import Clipboard, SendKeys

    from .capture_win import _process_id, _sequence, executable, foreground

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        window = foreground()
        if executable(window) in ("codex.exe", "chatgpt.exe"):
            editor = AutomationElement.FocusedElement
            if (editor is not None and editor.Current.ControlType == ControlType.Edit
                    and "ProseMirror" in editor.Current.ClassName.split()
                    and editor.Current.ProcessId == _process_id(window)):
                value = editor.GetCurrentPattern(ValuePattern.Pattern)
                if value.Current.Value.strip() == marker:
                    break
        time.sleep(0.08)
    else:
        raise ValueError(ATTACH_ERROR)

    def focused():
        current = AutomationElement.FocusedElement
        return current is not None and foreground() == window and Automation.Compare(editor, current)

    panel = TreeWalker.ControlViewWalker.GetParent(editor)
    buttons = PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Button)

    def previews():
        return [item.Current.Name for item in panel.FindAll(TreeScope.Descendants, buttons)
                if "composer-attachment-surface" in item.Current.ClassName.split()]

    files = StringCollection()
    for path in paths:
        files.Add(str(path))
    if not focused() or value.Current.Value.strip() != marker:
        raise ValueError(ATTACH_ERROR)
    if previews():
        if focused() and value.Current.Value.strip() == marker:
            value.SetValue("")
        raise ValueError(OCCUPIED)
    value.SetValue(body)
    if not focused():
        raise ValueError(ATTACH_ERROR)
    original = Clipboard.GetDataObject()
    Clipboard.SetFileDropList(files)
    sequence = _sequence()
    try:
        if not focused() or _sequence() != sequence:
            raise ValueError(ATTACH_ERROR)
        SendKeys.SendWait("^v")
        names = [Path(path).name for path in paths]
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if previews() == names:
                return
            if foreground() != window:
                break
            time.sleep(0.1)
        raise ValueError(ATTACH_ERROR)
    finally:
        # 用户若在等待期间复制了新内容，保留其新的剪贴板。
        if _sequence() == sequence:
            if original is None:
                Clipboard.Clear()
            else:
                Clipboard.SetDataObject(original, True)
