"""Windows 选中文字采集。原版桌面 IM 保持正常收发。"""

from dataclasses import dataclass
import ctypes
from ctypes import wintypes as wt
import os
from queue import Full
from threading import Event, Thread
import time

from .inbox import MAX_TEXT
from .images import MAX_BYTES, MAX_IMAGES, LIMIT_ERROR, parse_selection
from .settings import DEFAULT_HOTKEY, DEFAULT_SOURCES, parse_hotkey


CLIENTS = {file: source.name for source in DEFAULT_SOURCES for file in source.files}

_KERNEL = ctypes.WinDLL("kernel32", use_last_error=True)
_USER = ctypes.WinDLL("user32", use_last_error=True)
_HOOK_PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wt.WPARAM, wt.LPARAM)


def _api(dll, name, result, *args):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = args
    return function


foreground = _api(_USER, "GetForegroundWindow", wt.HWND)
_pid = _api(_USER, "GetWindowThreadProcessId", wt.DWORD, wt.HWND, ctypes.POINTER(wt.DWORD))
_open_process = _api(_KERNEL, "OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
_image_name = _api(_KERNEL, "QueryFullProcessImageNameW", wt.BOOL,
                   wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD))
_close_handle = _api(_KERNEL, "CloseHandle", wt.BOOL, wt.HANDLE)
_thread_id = _api(_KERNEL, "GetCurrentThreadId", wt.DWORD)
_module = _api(_KERNEL, "GetModuleHandleW", wt.HMODULE, wt.LPCWSTR)
_register_key = _api(_USER, "RegisterHotKey", wt.BOOL, wt.HWND, ctypes.c_int, wt.UINT, wt.UINT)
_unregister_key = _api(_USER, "UnregisterHotKey", wt.BOOL, wt.HWND, ctypes.c_int)
_peek_message = _api(_USER, "PeekMessageW", wt.BOOL, ctypes.POINTER(wt.MSG),
                     wt.HWND, wt.UINT, wt.UINT, wt.UINT)
_get_message = _api(_USER, "GetMessageW", wt.BOOL, ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
_post_quit = _api(_USER, "PostThreadMessageW", wt.BOOL, wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM)
_install_hook = _api(_USER, "SetWindowsHookExW", wt.HHOOK, ctypes.c_int, _HOOK_PROC, wt.HINSTANCE, wt.DWORD)
_next_hook = _api(_USER, "CallNextHookEx", ctypes.c_ssize_t, wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM)
_remove_hook = _api(_USER, "UnhookWindowsHookEx", wt.BOOL, wt.HHOOK)
_at_point = _api(_USER, "WindowFromPoint", wt.HWND, wt.POINT)
_ancestor = _api(_USER, "GetAncestor", wt.HWND, wt.HWND, wt.UINT)
_key_state = _api(_USER, "GetAsyncKeyState", ctypes.c_short, ctypes.c_int)
_key_event = _api(_USER, "keybd_event", None, wt.BYTE, wt.BYTE, wt.DWORD, ctypes.c_size_t)
_sequence = _api(_USER, "GetClipboardSequenceNumber", wt.DWORD)
_clipboard_owner = _api(_USER, "GetClipboardOwner", wt.HWND)
_open_clipboard = _api(_USER, "OpenClipboard", wt.BOOL, wt.HWND)
_close_clipboard = _api(_USER, "CloseClipboard", wt.BOOL)
_clipboard_data = _api(_USER, "GetClipboardData", wt.HANDLE, wt.UINT)
_register_format = _api(_USER, "RegisterClipboardFormatW", wt.UINT, wt.LPCWSTR)
_query_file = _api(ctypes.windll.shell32, "DragQueryFileW", wt.UINT, wt.HANDLE, wt.UINT, wt.LPWSTR, wt.UINT)
_HTML = _register_format("HTML Format")
_PNG = _register_format("PNG")
_RTF = _register_format("Rich Text Format")
_global_lock = _api(_KERNEL, "GlobalLock", ctypes.c_void_p, wt.HGLOBAL)
_global_unlock = _api(_KERNEL, "GlobalUnlock", wt.BOOL, wt.HGLOBAL)
_global_size = _api(_KERNEL, "GlobalSize", ctypes.c_size_t, wt.HGLOBAL)
_create_mutex = _api(_KERNEL, "CreateMutexW", wt.HANDLE, ctypes.c_void_p, wt.BOOL, wt.LPCWSTR)
_open_mutex = _api(_KERNEL, "OpenMutexW", wt.HANDLE, wt.DWORD, wt.BOOL, wt.LPCWSTR)
_event = _api(_KERNEL, "CreateEventW", wt.HANDLE, ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR)
_signal = _api(_KERNEL, "SetEvent", wt.BOOL, wt.HANDLE)
_wait = _api(_KERNEL, "WaitForSingleObject", wt.DWORD, wt.HANDLE, wt.DWORD)

_WM_QUIT = 0x0012
_WM_HOTKEY = 0x0312
_WM_MBUTTONDOWN = 0x0207
_WM_MBUTTONUP = 0x0208
_COPY_KEYS = (0x10, 0x11, 0x12, 0x5B, 0x5C)


def _process_id(hwnd):
    if not hwnd:
        return 0
    pid = wt.DWORD()
    _pid(hwnd, ctypes.byref(pid))
    return pid.value


def executable(hwnd):
    pid = _process_id(hwnd)
    handle = _open_process(0x1000, False, pid) if pid else None
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        size = wt.DWORD(len(buffer))
        if _image_name(handle, 0, buffer, ctypes.byref(size)):
            return os.path.basename(buffer.value).casefold()
        return ""
    finally:
        _close_handle(handle)


def recorder_running():
    handle = _open_mutex(0x00100000, False, r"Local\PaiHuoRecorder.Monitor")
    if handle:
        _close_handle(handle)
    return bool(handle)


def wake_requested(handles):
    return bool(handles and _wait(handles[1], 0) == 0)


def acquire_instance():
    # 与旧版共用内核对象，避免升级时两个版本同时响应鼠标中键。
    mutex = _create_mutex(None, False, "Local\\FeedbackRelay.Windows")
    error = ctypes.get_last_error()
    if not mutex:
        raise ctypes.WinError(error)
    wake = _event(None, False, False, r"Local\FeedbackRelay.ShowSettings")
    if not wake:
        _close_handle(mutex)
        raise ctypes.WinError(ctypes.get_last_error())
    if error == 183:
        _signal(wake)
        _close_handle(wake)
        _close_handle(mutex)
        return None
    return mutex, wake


def release_instance(handles):
    for handle in handles:
        _close_handle(handle)


@dataclass(frozen=True)
class CaptureRequest:
    window: int
    source: str


class Listener(Thread):
    def __init__(self, requests, *, middle=False, hotkey=DEFAULT_HOTKEY, clients=None):
        super().__init__(daemon=True, name="feedback-capture")
        self.requests = requests
        self.middle = middle
        self.clients = CLIENTS if clients is None else clients
        _, self.modifiers, self.key = parse_hotkey(hotkey)
        self.ready = Event()
        self.error = None
        self.thread_id = 0
        self.mouse_down = None

    def _request(self, window):
        source = self.clients.get(executable(window))
        if source:
            return CaptureRequest(window, source)
        return None

    def _emit(self, request):
        if request:
            try:
                self.requests.put_nowait(request)
            except Full:
                pass

    def _on_mouse(self, code, message, pointer):
        if code >= 0 and message == _WM_MBUTTONDOWN:
            point = ctypes.cast(pointer, ctypes.POINTER(wt.POINT)).contents
            under_mouse = _ancestor(_at_point(point), 2)
            if under_mouse and under_mouse == foreground():
                request = self._request(under_mouse)
                if request and request.source == "企业微信" and recorder_running() and not _key_state(0x10) & 0x8000:
                    return _next_hook(None, code, message, pointer)
                self.mouse_down = request
                if request:
                    return 1
        if code >= 0 and message == _WM_MBUTTONUP and self.mouse_down:
            request, self.mouse_down = self.mouse_down, None
            self._emit(request)
            return 1
        return _next_hook(None, code, message, pointer)

    def run(self):
        message = wt.MSG()
        _peek_message(ctypes.byref(message), None, 0, 0, 0)
        self.thread_id = _thread_id()
        callback = _HOOK_PROC(self._on_mouse) if self.middle else None
        hook = _install_hook(14, callback, _module(None), 0) if self.middle else None
        registered = False if self.middle else _register_key(None, 1, self.modifiers, self.key)
        if not hook and not registered:
            self.error = str(ctypes.WinError(ctypes.get_last_error()))
        self.ready.set()
        if self.error:
            return
        try:
            while _get_message(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == _WM_HOTKEY:
                    self._emit(self._request(foreground()))
        finally:
            if hook:
                _remove_hook(hook)
            if registered:
                _unregister_key(None, 1)

    def stop(self):
        if self.is_alive() and self.thread_id:
            _post_quit(self.thread_id, _WM_QUIT, 0, 0)
            self.join(timeout=0.4)


def _bytes(format_id, limit):
    handle = _clipboard_data(format_id)
    size = _global_size(handle) if handle else 0
    if size > limit:
        raise ValueError(LIMIT_ERROR)
    pointer = _global_lock(handle) if size else None
    if not pointer:
        return b""
    try:
        return ctypes.string_at(pointer, size)
    finally:
        _global_unlock(handle)


def _files():
    handle = _clipboard_data(15)  # CF_HDROP
    if not handle:
        return []
    count = _query_file(handle, 0xFFFFFFFF, None, 0)
    if count > MAX_IMAGES:
        raise ValueError(LIMIT_ERROR)
    paths = []
    for index in range(count):
        length = _query_file(handle, index, None, 0)
        if 0 < length <= 32767:
            buffer = ctypes.create_unicode_buffer(length + 1)
            if _query_file(handle, index, buffer, length + 1):
                paths.append(buffer.value)
    return paths


def _read_clipboard(wecom=False):
    if not _open_clipboard(None):
        return None
    try:
        raw = _bytes(13, (MAX_TEXT + 4096) * 2)
        text = raw.decode("utf-16-le", errors="replace").partition("\0")[0]
        if not wecom:
            return text, {}
        media = {
            "html": _bytes(_HTML, MAX_BYTES * 2),
            "files": _files(),
            "bitmap": _bytes(_PNG, MAX_BYTES) or _bytes(8, MAX_BYTES) or _bytes(17, MAX_BYTES),
        }
        # 单张预览位图和完整的多图 RTF 可能同时存在。
        try:
            media["rtf"] = _bytes(_RTF, MAX_BYTES * 2)
        except ValueError:
            if not (text or any(media.values())):
                raise
        return text, media
    finally:
        _close_clipboard()


def read_selection(request):
    # 必须等热键修饰键释放，否则模拟的 Ctrl+C 会变成 Ctrl+Alt+C。
    deadline = time.monotonic() + 1.2
    while any(_key_state(key) & 0x8000 for key in _COPY_KEYS):
        if time.monotonic() >= deadline or foreground() != request.window:
            return ""
        time.sleep(0.015)
    if foreground() != request.window:
        return ""
    original = _sequence()
    for key, flags in ((0x11, 0), (0x43, 0), (0x43, 2), (0x11, 2)):
        _key_event(key, 0, flags, 0)
    wecom = request.source == "企业微信"
    until = time.monotonic() + (2.0 if wecom else 0.75)
    partial = None
    partial_sequence = None
    partial_text = None
    while time.monotonic() < until and foreground() == request.window:
        current = _sequence()
        if current != original and current != partial_sequence:
            owner = _clipboard_owner()
            if owner and _process_id(owner) != _process_id(request.window):
                return ""
            # 等待多格式数据写完。任何中途换窗口或剪贴板易主都放弃本次采集。
            if wecom:
                time.sleep(0.075)
                if foreground() != request.window or _sequence() != current:
                    continue
            copied = _read_clipboard(wecom)
            if copied is not None and _sequence() == current and foreground() == request.window:
                text, media = copied
                if wecom:
                    if partial_text and text and partial_text != text:
                        return ""
                    selection = parse_selection(text, **media)
                    if None not in selection.images:
                        if partial is None or len(selection.images) >= len(partial.images):
                            return selection
                    if partial is None:
                        # 仅在已有缺图位置时短暂等候客户端补写剪贴板格式。
                        until = min(until, time.monotonic() + 0.45)
                        partial_text = text
                    if partial is None or (len(selection.images) == len(partial.images)
                                           and selection.images.count(None) < partial.images.count(None)):
                        partial = selection
                    partial_sequence = current
                    continue
                return text
        time.sleep(0.025)
    if partial is not None and foreground() == request.window and _sequence() == partial_sequence:
        return partial
    return ""
