"""复用 WebView2 所在的 WinForms UI 线程，关闭设置窗口后保留快捷交办。"""
from pathlib import Path

from .language import translate


class Tray:
    def __init__(self, app):
        from System.Drawing import Icon
        from System.Windows.Forms import ContextMenuStrip, NotifyIcon

        self.app = app
        self.form = app.window.native
        self.quitting = False
        self.hinted = False
        self.picker = None
        self.icon = NotifyIcon()
        self.icon.Icon = Icon(str(Path(__file__).with_name("assets") / "feedback_relay.ico"))
        self.menu = ContextMenuStrip()
        self.icon.ContextMenuStrip = self.menu
        self.icon.DoubleClick += self.show
        self.icon.BalloonTipClicked += self.show
        self.open_item = self.item(self.menu, self.show)
        self.toggle_item = self.item(self.menu, self.toggle)
        self.quit_item = self.item(self.menu, self.quit)
        self.form.FormClosing += self.closing
        self.form.FormClosed += self.dispose
        self.update()
        self.icon.Visible = True

    @staticmethod
    def item(menu, callback):
        from System.Windows.Forms import ToolStripMenuItem

        entry = ToolStripMenuItem()
        entry.Click += callback
        menu.Items.Add(entry)
        return entry

    def post(self, callback):
        from System import Action

        if not self.quitting and not self.form.IsDisposed:
            self.form.BeginInvoke(Action(callback))

    def update(self):
        tr = self.app.tr
        self.form.Text = self.icon.Text = tr("捎一下")
        self.open_item.Text = tr("打开设置")
        self.toggle_item.Text = tr("恢复快捷交办" if self.app.paused else "暂停快捷交办")
        self.toggle_item.Enabled = bool(self.app.config.capture_enabled and self.app.config.clients)
        self.quit_item.Text = tr("退出")

    def show(self, *_):
        from System.Windows.Forms import FormWindowState

        self.form.Show()
        if self.form.WindowState == FormWindowState.Minimized:
            self.form.WindowState = FormWindowState.Normal
        self.form.Activate()
        if self.form.webview.CoreWebView2:
            self.form.webview.CoreWebView2.ExecuteScriptAsync("window.onRestore?.()")

    def toggle(self, *_):
        from threading import Thread

        Thread(target=self.app.toggle_pause, daemon=True).start()

    def notify(self, message):
        from System.Windows.Forms import ToolTipIcon

        self.icon.ShowBalloonTip(2600, self.app.tr("捎一下"), message, ToolTipIcon.Info)

    def hide(self):
        self.form.Hide()
        if not self.hinted:
            self.notify(self.app.tr("已在后台运行，可从托盘打开设置。"))
            self.hinted = True

    def closing(self, sender, event):
        from System.Windows.Forms import CloseReason

        if not self.quitting and event.CloseReason == CloseReason.UserClosing:
            event.Cancel = True
            self.hide()

    def quit(self, *_):
        self.quitting = True
        self.form.Close()

    def dispose(self, *_):
        self.quitting = True
        if self.picker:
            self.picker.Dispose()
        self.icon.Visible = False
        self.icon.Dispose()
        self.menu.Dispose()

    def choose(self, request, text):
        from System.Windows.Forms import ContextMenuStrip, Cursor
        from threading import Thread

        if self.picker:
            self.picker.Dispose()
        self.picker = menu = ContextMenuStrip()
        menu.ShowImageMargin = False
        config = self.app.config
        tr = self.app.tr
        title = self.item(menu, lambda *_: None)
        title.Text = f'{translate(request.source, self.app.language)}  ·  {tr("选择项目")}'
        title.Enabled = False

        def finish(project_id):
            Thread(target=self.app.process, args=(request, text, project_id), daemon=True).start()

        default = config.destination(request.source)
        for project in sorted(config.projects, key=lambda p: p != default):
            entry = self.item(menu, lambda sender, event, key=project.id: finish(key))
            entry.Text = f'{project.name.replace("&", "&&")}    ·    {project.agent}'
        self.item(menu, lambda *_: finish("")).Text = tr("仅保存")
        self.item(menu, lambda *_: menu.Close()).Text = tr("取消")
        menu.Closed += lambda *_: self.post(lambda: self.dismiss(menu))
        menu.Show(Cursor.Position)

    def dismiss(self, menu):
        if self.picker == menu:
            self.picker = None
            menu.Dispose()
