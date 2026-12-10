"""企业微信复制内容的离线解析。剪贴板 HTML 只解析文本和图片位置，不执行或联网。"""

from base64 import b64decode, b64encode
from dataclasses import dataclass
from html.parser import HTMLParser
from io import BytesIO
import os
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from PIL import Image, ImageOps


MARK = "\ufffc"
MAX_IMAGES = 12
MAX_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 24_000_000
LIMIT_ERROR = "一次最多采集 12 张图片，图片合计不超过 32 MB。请分批采集。"
INVALID = "图片不可读或尺寸过大，请换用 PNG 或 JPEG。"
MISSING = "未取得图片内容。请在企业微信中打开原图并重新采集，或在历史记录中补图。"
PLACEHOLDER = re.compile(r"\[图片\]|\[image\]|\[photo\]|\ufffc", re.I)
FACE = re.compile(r"\[(?:破涕为笑|微笑|捂脸|流泪|呲牙|偷笑|害羞|发呆|憨笑|鼓掌|大笑|裂开|苦涩|叹气|亲亲|得意|调皮|愉快|强|抱拳|握手|抱抱|旺柴|让我看看|吃瓜|666)\]")
SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}


@dataclass(frozen=True)
class Selection:
    text: str
    images: tuple[bytes | None, ...] = ()


def emoji_placeholder_slots(text, images):
    """识别旧版的特定形态：表情紧接空位，下一行才是已采集图片。返回零基下标。"""
    parts = text.split(MARK)
    if len(parts) != len(images) + 1:
        return ()
    return tuple(i for i in range(len(images) - 1)
                 if images[i] is None and images[i + 1] is not None
                 and re.fullmatch(r"[^\S\n]*\n\s*", parts[i + 1])
                 and (face := parts[i].rfind("[")) >= 0 and FACE.fullmatch(parts[i][face:]))


def png(data, preview=False):
    """只解码位图，去除元数据并统一为静态 PNG。"""
    if not data or len(data) > MAX_BYTES:
        raise ValueError(INVALID)
    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP", "BMP", "DIB", "GIF")) as image:
            if image.width * image.height > MAX_PIXELS or max(image.size) > 16384:
                raise ValueError(INVALID)
            image.load()
            if preview:
                image.thumbnail((800, 520))
            clean = ImageOps.exif_transpose(image).convert("RGBA" if image.has_transparency_data else "RGB")
            clean.info.clear()
            buf = BytesIO()
            clean.save(buf, "PNG", compress_level=3)
            if buf.tell() > MAX_BYTES:
                raise ValueError(INVALID)
            return buf.getvalue()
    except (OSError, ValueError, SyntaxError, OverflowError, EOFError, Image.DecompressionBombError) as exc:
        raise ValueError(INVALID) from exc


def preview(path):
    if path:
        try:
            return "data:image/png;base64," + b64encode(png(read_image(path), preview=True)).decode("ascii")
        except (OSError, ValueError):
            pass
    return None


def cache_roots():
    roots = [Path.home() / "Documents" / "WXWork"]
    for name in ("APPDATA", "LOCALAPPDATA", "TEMP"):
        if os.getenv(name):
            root = Path(os.environ[name])
            roots.extend((root / "Tencent" / "WXWork", root / "WXWork", root / "WXWorkTemp"))
    return roots


def read_image(path, *, from_html=False):
    """HTML 路径只允许引用企业微信缓存。文件列表和用户选取的本地文件另行处理。"""
    path = Path(path)
    if not path.is_absolute() or path.suffix.lower() not in SUFFIXES:
        raise ValueError(INVALID)
    if os.name == "nt":
        import ctypes
        if len(path.drive) != 2 or ":" in str(path)[2:] or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) != 3:
            raise ValueError(INVALID)
        for part in (*reversed(path.parents), path):
            if getattr(part.lstat(), "st_file_attributes", 0) & 0x400:
                raise ValueError(INVALID)
    if from_html and not any(path.resolve().is_relative_to(root.resolve()) for root in cache_roots()):
        raise ValueError(INVALID)
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError(INVALID)
    with path.open("rb") as stream:
        return stream.read(MAX_BYTES + 1)


def inline_image(src):
    if src.lower().startswith("data:"):
        header, _, data = src.partition(",")
        if not re.fullmatch("data:image/(png|jpe?g|gif|bmp|webp);base64", header, re.I):
            raise ValueError(INVALID)
        return b64decode("".join(data.split()), validate=True)
    if src.lower().startswith("file:"):
        url = urlsplit(src.replace("\\", "/"))
        if re.fullmatch(r"[A-Za-z]:", url.netloc):
            src = url.netloc + unquote(url.path)
        elif not url.netloc or url.netloc.lower() == "localhost":
            src = unquote(url.path)
        else:
            raise ValueError(INVALID)
        if re.match(r"^/[a-zA-Z]:[/\\]", src):
            src = src[1:]
    return read_image(src, from_html=True)


class Fragment(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.sources = []
        self.faces = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.skip += 1
        if self.skip:
            return
        if tag == "img":
            self.parts.append(MARK)
            attrs = dict(attrs)
            self.sources.append(attrs.get("src") or "")
            self.faces.append(next((name for key in ("alt", "title")
                                    if (name := attrs.get(key)) and FACE.fullmatch(name)), None))
        elif tag == "br":
            self.parts.append("\n")
        elif tag in ("p", "div", "li", "tr") and self.parts and not self.parts[-1].endswith("\n"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.skip = max(0, self.skip - 1)
        if not self.skip and tag in ("p", "div", "li", "tr") and self.parts and not self.parts[-1].endswith("\n"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data.replace(MARK, "[图片]"))


def fragment(raw):
    # CF_HTML 的偏移量以 UTF-8 字节为单位。
    raw = raw.rstrip(b"\0")
    offsets = re.search(rb"StartFragment:\s*(\d+)\s+EndFragment:\s*(\d+)", raw[:2048], re.I)
    if offsets and 0 <= int(offsets[1]) < int(offsets[2]) <= len(raw):
        raw = raw[int(offsets[1]):int(offsets[2])]
    elif b"<!--StartFragment-->" in raw:
        raw = raw.split(b"<!--StartFragment-->", 1)[1].split(b"<!--EndFragment-->", 1)[0]
    elif b"StartHTML:" in raw[:256]:
        raw = raw[raw.find(b"<"):]
    parser = Fragment()
    try:
        parser.feed(raw.decode("utf-8", errors="replace"))
        parser.close()
    except (AssertionError, ValueError):
        return "", [], []
    return "".join(parser.parts).strip("\n"), parser.sources, parser.faces


def _align_faces(plain, parts, labels):
    """没有 alt 时，仅在整段文本对应得上时把 HTML 里的图片与原文表情词配对。"""
    labels = list(labels)
    same_slot_count = plain.count(MARK) == len(labels)
    cursor = 0
    for i, part in enumerate(parts[:-1]):
        if not plain.startswith(part, cursor):
            return None
        cursor += len(part)
        face = FACE.match(plain, cursor)
        previous_face = FACE.fullmatch(part[part.rfind("["):])
        if previous_face and parts[i + 1].startswith("\n") and plain.startswith("\n", cursor):
            # HTML 有时同时输出表情词和 img，纯文本在该词后已换行。
            labels[i] = previous_face[0]
        elif face and not parts[i + 1].startswith(face[0]):
            labels[i] = face[0]
            cursor = face.end()
            if same_slot_count and plain.startswith(MARK, cursor):
                cursor += 1
        elif plain.startswith(MARK, cursor):
            cursor += 1
    return labels if plain[cursor:] == parts[-1] else None


def parse_selection(text, *, html=b"", bitmap=b"", files=(), rtf=b""):
    plain = PLACEHOLDER.sub(MARK, text.replace("\r\n", "\n").replace("\r", "\n"))
    rich, sources, faces = fragment(html) if html else ("", [], [])
    html_count = len(sources)
    aligned_image_positions = False
    if sources:
        parts = rich.split(MARK)
        if FACE.search(plain):
            compact_parts = [re.sub(r"[^\S\n]+", "", part) for part in parts]
            for body in (plain, plain.partition("\n")[2]):
                aligned = _align_faces(re.sub(r"[^\S\n]+", "", body).strip("\n"), compact_parts, faces)
                if aligned is not None:
                    aligned_image_positions = body.count(MARK) == html_count
                    faces = aligned
                    break
        if any(faces):
            rich = parts[0] + "".join(
                (("" if parts[i].endswith(face) else face) if face else MARK) + parts[i + 1]
                for i, face in enumerate(faces))
            if plain.count(MARK) == html_count:
                chunks = plain.split(MARK)
                plain = chunks[0] + "".join(
                    (("" if chunks[i].endswith(face) else face) if face else MARK) + chunks[i + 1]
                    for i, face in enumerate(faces))
            sources = [src for src, face in zip(sources, faces) if not face]
    # 纯文本通常保留发送人和时间。没有占位符时优先使用带位置的 HTML。
    if not plain.strip():
        plain = rich
    elif sources and MARK not in plain and rich.replace(MARK, "").strip():
        compact = lambda value: "".join(value.replace(MARK, "").split())
        if compact(plain) == compact(rich):
            plain = rich
        elif compact(plain).endswith(compact(rich)) and "\n" in plain:
            body = plain.partition("\n")[2]
            if compact(body) == compact(rich):
                plain = plain.partition("\n")[0] + "\n" + rich
    files = [p for p in files if Path(p).suffix.lower() in SUFFIXES]
    embedded = []
    if rtf:
        for match in re.finditer(rb"\\(?:pngblip|jpegblip)\b[^{}]{0,2048}?((?:89504e47|ffd8ff)[\da-f\s]++)}", rtf, re.I):
            if len(embedded) >= MAX_IMAGES:
                raise ValueError(LIMIT_ERROR)
            try:
                embedded.append(bytes.fromhex(match[1].decode("ascii")))
            except ValueError:
                embedded.append(None)
    if any(faces):
        if len(files) == html_count:
            files = [p for p, face in zip(files, faces) if not face]
        if len(embedded) == html_count:
            embedded = [b for b, face in zip(embedded, faces) if not face]
        if not sources and MARK not in plain:
            bitmap = b""
    count = max(plain.count(MARK), len(sources), len(files), len(embedded), int(bool(bitmap)))
    if count > MAX_IMAGES:
        raise ValueError(LIMIT_ERROR)
    if not count:
        return Selection(plain)
    slots = []
    total = 0
    for i in range(count):
        value = None
        candidates = []
        if i < len(sources) and (len(sources) == count or len(embedded) < count):
            candidates.append(lambda: inline_image(sources[i]))
        # RTF 有完整位置时，不按短文件列表的下标猜测图片归属。
        if i < len(files) and (len(files) == count or len(embedded) < count):
            candidates.append(lambda: read_image(files[i]))
        if i < len(embedded):
            candidates.append(lambda: embedded[i])
        if i == 0 and bitmap and count == 1:
            candidates.append(lambda: bitmap)
        for load in candidates:
            try:
                value = png(load())
                break
            except (ValueError, OSError):
                continue
        total += len(value or b"")
        if total > MAX_BYTES:
            raise ValueError(LIMIT_ERROR)
        slots.append(value)
    for _ in range(count - plain.count(MARK)):
        plain += ("\n" if plain else "") + MARK
    # 未注明表情类型的格式可能只剩旧式空位。保留 HTML 明确提供的其他图片位置。
    redundant = set()
    if not any(faces) and not aligned_image_positions and len(PLACEHOLDER.findall(text)) < count:
        redundant.update(emoji_placeholder_slots(plain, slots))
    if redundant:
        parts = plain.split(MARK)
        plain = parts[0] + "".join(("" if i in redundant else MARK) + part
                                   for i, part in enumerate(parts[1:]))
        slots = [data for i, data in enumerate(slots) if i not in redundant]
    return Selection(plain, tuple(slots))
