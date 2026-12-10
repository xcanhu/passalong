# PassAlong

English · [简体中文](README.zh-CN.md)

Select a message in WeCom, Feishu, DingTalk or Slack. Middle-click or use a custom hotkey to bring the original text into the Codex composer. Images can come along too. You can also hand messages to Claude Code or Pi.

![PassAlong history showing a synthetic WeCom message, its captured image and the destination project](docs/images/history-en.png)

*History view with fictional messages and a generated image. In everyday use, you can hand off directly from the chat window.*

## From a chat message to a Codex draft

![Illustrated Codex draft containing the Atlas Analytics request and a thumbnail of the selected chart](docs/images/codex-draft-en.png)

## What appears in Codex

![Close-up of the Codex input box with the selected chart attached above the original request](docs/images/codex-composer-en.png)

*Both illustrations use a fictional request and a generated chart. The text is editable and the image is attached. Press Send when you're ready.*

## Get started on Windows

1. Download `PassAlong-windows-x64.zip` from the [Windows preview release](https://github.com/xcanhu/passalong/releases/tag/v0.1.0-preview.2). Extract the ZIP and launch `PassAlong.exe`. The desktop interface uses the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/).
2. Under **Projects → Add project**, choose a local code folder and select your installed agent. The first project becomes the default. To route Slack to one project and WeCom to another, assign them under **Quick handoff → Chat apps and projects**.
3. Save your changes and close the settings window. In an enabled desktop chat app, select a message, leave the pointer over that window and **press and release the mouse wheel**. In Codex, review the text and thumbnails, add your own instructions if needed, then send.

Prefer the keyboard? Choose **Quick handoff → Shortcut → Keyboard shortcut**. The default key combination is `Ctrl+Alt+J`. Double-click the tray icon to reopen settings. The interface follows the Windows display language, with an override under **Settings → Language**.

### Shortcut and project settings

![Shortcut settings and project routing for four chat clients in the English interface](docs/images/setup-en.png)

## Supported apps

| Select a message in | What PassAlong captures |
| --- | --- |
| WeCom for Windows | Selected text, individual images and mixed text with images |
| Feishu/Lark, DingTalk or Slack for Windows | Selected text |

| Hand it to | What happens |
| --- | --- |
| Codex desktop | Opens a draft in the chosen project. Captured images appear as removable attachments. Very long text-only selections use a local Markdown file. |
| Claude Code or Pi | Opens an interactive CLI session in the project folder with a reference to a local Markdown file containing the selection and image paths. Install the CLI you want to use. |

**Choose your handoff.** Use **Open agent directly** for your usual project, **Choose at cursor** to pick one when you press the shortcut, or **Save only** to collect a message for later. CLI agents can start work immediately. Automatic CLI launch is off by default. Picking a CLI project in the cursor menu explicitly launches it.

**Keep your own wording.** The default prompt is empty. Set one under **Settings → Default prompt**, or use **Add prompt** in History for a single message. History also lets you search, copy a draft and retry a handoff.

## Images and local data

- WeCom must include the image data when it copies the selection. PassAlong accepts up to 12 images and 32 MiB of PNG data per capture. Animated images use the first frame.
- Keep Codex in the foreground until the thumbnails appear. If WeCom supplied only a placeholder for an image, its position is marked in the draft. Use **History → Add image** to supply a local copy. An image-only selection with no usable image stays in History for recovery.
- Capture uses `Ctrl+C` and changes the Windows clipboard. PassAlong stores selections, settings and images on this machine. Choosing an agent hands the selected content to that agent under its own settings.
- **Settings → Open folder** opens the active data directory. New installations use `%LOCALAPPDATA%\PassAlong`. Upgrades reuse the existing `%LOCALAPPDATA%\FeedbackRelay` directory when it contains the history database.

## Run from source

Install Python 3.11 and WebView2 on Windows. Open PowerShell in the repository folder.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m passalong
```

Explore the interface with fictional records using `.\.venv\Scripts\python.exe -m passalong --demo`. Demo mode uses temporary storage and skips global shortcuts. Handoff and agent-test buttons can still open your installed agent.

The following commands run the tests and build `dist\PassAlong-windows-x64.zip` with the executable and its licenses.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip install -r requirements-build-windows.txt
.\build_windows.ps1
```

If a shortcut does not fire, run `.\.venv\Scripts\python.exe -m passalong --diagnose` with the tray app closed. For a bug report, include the Windows and chat app versions, your shortcut and a fictional message that reproduces the issue.

PassAlong uses the [MIT License](LICENSE). The Windows ZIP includes the project license in `LICENSE.txt` and the bundled components' licenses and copyright notices in `THIRD_PARTY_NOTICES.txt`.
