"""应用语言和 Windows 提示。聊天内容和用户定义的名称不参与翻译。"""

import ctypes
import sys


def resolve(language):
    if language in ("zh", "en"):
        return language
    if sys.platform == "win32":
        return "zh" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 4 else "en"
    return "en"


EN = {
    "Codex 草稿里已有附件。请先处理这份草稿，再从历史记录交办本条。": "The Codex draft already contains attachments. Finish that draft, then retry this item from History.",
    "未能确认全部图片附件。请检查 Codex 草稿，或在历史记录中重新交办。": "Could not confirm all image attachments. Check the Codex draft or try again from History.",
    "图片反馈": "Image feedback",
    "未取得图片内容。请在企业微信中打开原图并重新采集，或在历史记录中补图。": "No image data was copied. Open the original image in WeCom and capture it again, or add it in History.",
    "一次最多采集 12 张图片，图片合计不超过 32 MB。请分批采集。": "Capture up to 12 images and 32 MB at a time.",
    "图片不可读或尺寸过大，请换用 PNG 或 JPEG。": "Invalid or oversized image. Try a PNG or JPEG.",
    "找不到已保存的图片，请重新采集。": "A saved image is missing. Capture the message again.",
    "无效图片位置。": "Invalid image slot.",
    "捎一下": "PassAlong", "企业微信": "WeCom", "钉钉": "DingTalk", "飞书": "Feishu", "手动录入": "Manual",
    "鼠标中键": "Middle click", "打开设置": "Open settings", "退出": "Quit", "暂停快捷交办": "Pause shortcuts",
    "恢复快捷交办": "Resume shortcuts", "已在后台运行，可从托盘打开设置。": "Running in the background. Open settings from the tray.",
    "选择项目": "Choose a project", "仅保存": "Save only", "取消": "Cancel",
    "设置已保存": "Settings saved", "已移除项目配置": "Project removed", "已保存到历史记录": "Saved to history",
    "已保存，请先添加项目。": "Saved. Add a project in settings to enable handoff.",
    "已保存，未开启命令行自动启动。": "Saved. Automatic CLI launch is off.",
    "这条反馈刚刚已收录": "Already captured. Duplicate skipped.",
    "已请求打开 Codex 草稿": "Requested a new Codex draft", "请在 Codex 中查看测试草稿": "Check the test draft in Codex",
    "捎一下 · 这是一条用于检查配置的示例草稿。": "PassAlong · This is a test draft.",
    "没有选中文字。": "No text copied. Select a message and try again.",
    "请重新选择反馈和目标项目。": "Select a message and project again.",
    "找不到这条反馈。": "Feedback not found.",
    "请先选择工作目录。": "Choose a project folder.",
    "工作目录不存在，请重新选择。": "Folder not found. Choose another folder.",
    "请输入 1 至 50 个字符的项目名称。": "Use 1 to 50 characters for the project name.",
    "已有同名项目，请换一个名称。": "This project name is taken.",
    "请选择项目使用的智能体。": "Choose an agent.",
    "这个目录已绑定到另一个项目。": "This folder is already assigned to another project.",
    "快捷键需要 Ctrl 或 Alt，可加 Shift，例如 Ctrl+Alt+J。": "Include Ctrl or Alt, optionally Shift. Try Ctrl+Alt+J.",
    "主键支持 A–Z、0–9、F1–F12 和 Space。": "Use A–Z, 0–9, F1–F12 or Space.",
    "请填写 .exe 文件名。多个名称可用逗号分隔。": "Enter .exe file names separated by commas.",
    "请选择本机已存在的 .exe 文件，或留空使用自动检测。": "Select an existing .exe or leave blank for automatic detection.",
    "无法启用采集，请切换触发方式后重试。": "Could not activate the shortcut. Try another trigger.",
    "没有找到程序，请指定可执行文件。": "Program not found. Choose an executable.",
    "未能读取版本，请检查安装。": "Could not read the version. Check your installation.",
    "Windows 无法打开 Codex 桌面链接。请检查 Codex 安装，或使用「复制草稿」。": "Windows could not open Codex. Check the installation or copy the draft from history.",
    "工作目录或草稿路径过长。可复制草稿，再在 Codex 中打开项目。": "Path too long. Copy the draft from history instead.",
    "文本必须少于 100,001 字符，且不能包含空字符。": "Use up to 100,000 characters with no null characters.",
    "操作失败，请检查设置。": "Operation failed. Check your settings.",
}


def translate(value, language):
    if language != "en":
        return value
    if "同时绑定了" in value:
        return f'{value.split()[0]} is assigned to multiple apps.'
    if "已被占用" in value:
        return f'{value.split()[0]} is in use. Try a different shortcut.'
    if value.startswith("找不到 ") and "智能体" in value:
        return f'{value.split("。")[0][4:]} not found. Check the path under Agents.'
    return EN.get(value, value)
