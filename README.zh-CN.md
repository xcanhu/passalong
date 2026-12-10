# PassAlong

[English](README.md) · 简体中文

在企业微信、飞书、钉钉或 Slack 里选中消息，按鼠标中键或自定义快捷键，原文就填进 Codex 输入框，还能带图。消息也能交给 Claude Code 或 Pi。

![捎一下的历史记录，展示虚构的企业微信消息、采集到的配图和目标项目](docs/images/history-zh.png)

*图中消息为虚构示例，配图为生成的演示素材。日常交办可以直接在聊天窗口完成。*

## 从聊天消息到 Codex 草稿

![Codex 草稿回填效果示意，输入框里有 Atlas Analytics 的需求原文和选中的图表缩略图](docs/images/codex-draft-zh.png)

## 回填后的 Codex 输入框

![Codex 输入框近景，选中的图表作为附件显示在需求原文上方](docs/images/codex-composer-zh.png)

*两张示意图均使用虚构需求和生成的图表。原文和附件就位后，你可以补一句说明，确认后再发送。*

## 在 Windows 上开始使用

1. 在 [Windows 预览版](https://github.com/xcanhu/passalong/releases/tag/v0.1.0-preview.2)下载 `PassAlong-windows-x64.zip`，解压后双击 `PassAlong.exe`。桌面界面依赖 [Microsoft Edge WebView2 运行时](https://developer.microsoft.com/microsoft-edge/webview2/)。
2. 进入 **项目 → 添加项目**，选择本地代码目录和已安装的智能体。第一个项目会成为默认项目。如果企业微信和 Slack 分别用于两个项目，可在 **快捷交办 → 消息来源与项目** 中指定。
3. 保存设置并关闭窗口。在已启用的聊天客户端里选中消息，把鼠标留在该窗口，**按下并松开鼠标滚轮**。在 Codex 草稿里看一眼文字和图片，按需补充说明，再发送。

习惯键盘操作的话，可在 **快捷交办 → 触发方式 → 键盘快捷键** 中启用，默认组合键是 `Ctrl+Alt+J`。双击托盘图标可重新打开设置。界面语言默认跟随 Windows，也可在 **设置 → 界面语言** 中切换。

### 快捷键与项目设置

![中文界面的快捷交办设置，包含四个聊天来源和对应项目](docs/images/setup-zh.png)

## 支持范围

| 聊天来源 | 可以采集的内容 |
| --- | --- |
| 企业微信 Windows 桌面端 | 选中的文字、单独的图片、图文混合消息 |
| 飞书 / Lark、钉钉、Slack Windows 桌面端 | 选中的文字 |

| 目标智能体 | 交办结果 |
| --- | --- |
| Codex 桌面端 | 在指定项目中打开草稿。图片以可单独移除的附件显示。超长纯文字通过本地 Markdown 文件交接。 |
| Claude Code 或 Pi | 在项目目录中启动交互式 CLI 会话，交给它一份包含原文和图片路径的本地 Markdown 文件。需要先安装对应的 CLI。 |

**选择交办方式。** 常用固定项目时选 **直接交办**，同时跟进多个项目时选 **在鼠标旁选项目**，想稍后一起处理时选 **仅保存记录**。Claude Code 和 Pi 可能在启动后立即处理消息，自动启动 CLI 默认关闭。在鼠标旁的菜单点选 CLI 项目会直接启动对应智能体。

**自己决定怎么说。** 默认提示词为空。常用要求可以填在 **设置 → 默认提示词** 中，也可以在历史记录里点 **添加提示词**，只用于当前这条消息。历史记录还支持搜索原文、复制草稿和重新交办。

## 图片与本地数据

- 图片能否采集取决于企业微信复制选区时提供的内容。每次最多 12 张图片，转换为 PNG 后合计最多 32 MiB。动图取首帧。
- 添加附件期间请让 Codex 保持在前台，等缩略图出现。企业微信只提供了图片占位符时，草稿会标明缺图位置。可在 **历史记录 → 补充图片** 选择本地图片。纯图片消息如果一张都未取得，会先保存在历史记录中。
- 采集会模拟 `Ctrl+C` 并更新 Windows 剪贴板。捎一下在本机保存所选消息、设置和图片。交办后，目标智能体会按它自身的配置处理收到的内容。
- 在 **设置 → 打开文件夹** 可查看实际数据目录。新安装使用 `%LOCALAPPDATA%\PassAlong`。升级前的 `%LOCALAPPDATA%\FeedbackRelay` 中已有历史数据库时，程序会继续使用该目录。

## 从源码运行

在 Windows 上安装 Python 3.11 和 WebView2，然后在仓库目录中打开 PowerShell。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m passalong
```

想先看看界面，可以运行 `.\.venv\Scripts\python.exe -m passalong --demo`。演示模式使用临时目录和虚构消息，并跳过全局快捷键注册。点击交办或测试智能体仍会打开本机应用。

运行以下命令会执行测试并生成 `dist\PassAlong-windows-x64.zip`，其中包含可执行文件和许可声明。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip install -r requirements-build-windows.txt
.\build_windows.ps1
```

如果快捷键没有响应，先退出托盘程序，再运行 `.\.venv\Scripts\python.exe -m passalong --diagnose`。企业微信与派活记录器同时运行时，可用 **Shift + 中键** 交办，松开 Shift 后完成复制。提交问题时，请附 Windows 版本、聊天客户端版本、所用快捷键和可复现问题的虚构消息。

PassAlong 采用 [MIT 许可证](LICENSE)。Windows 下载包中的 `LICENSE.txt` 是项目许可证，`THIRD_PARTY_NOTICES.txt` 收录了随包组件的许可证和版权声明。
