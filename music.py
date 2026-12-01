"""彩蛋 BGM：先找 data/ 下的自定义，再找 audio_effects/ 里的默认。

检测顺序（用户定的）：
    1. `data/bgm.<ext>`（设置里导入的，带 `data/bgm.json` 记标题/描述）
    2. `audio_effects/music.<ext>`（**只认 music**，新加音效不会被当成 BGM）

没文件不报错：`current()["has"] = False`，前端把「播放」置灰。
"""
import json
from pathlib import Path

from config import BASE_DIR, DATA_DIR

SOUNDS_DIR = BASE_DIR / "audio_effects"
META = DATA_DIR / "bgm.json"
CUSTOM_STEM = "bgm"
EXTS = (".mp3", ".flac", ".ogg", ".wav", ".m4a")

DEFAULT_TITLE = "陈致逸 - 旅人"
DEFAULT_DESC = "分享给全体评委、所有师生和朋友们。"
DEFAULT_LYRICS = """眺望 那旷野之外的山岗
岁月 静谧地滋长
吹响 和一首山高与水长
路悠长 旅人身披霞光
笛声悠扬 翻阅着四季风光
微弱星光在指引着方向
落花轻扬诉一段尘封过往
同路人 你曾对我讲过
回望 那山山水水的跌宕
时光 打磨了面庞
吹响 那一首山高与水长
路漫长 旅人天涯何方
候鸟翱翔 穿越过星辰海洋
追寻着远方"""
CUSTOM_DESC = "自定义BGM~"


def _audio_files(directory: Path) -> list[Path]:
    if not directory.exists():
        return []
    return [p for p in sorted(directory.iterdir())
            if p.is_file() and p.suffix.lower() in EXTS and p.stat().st_size > 0]


def custom_file() -> Path | None:
    for p in _audio_files(DATA_DIR):
        if p.stem == CUSTOM_STEM:
            return p
    return None


def default_file() -> Path | None:
    """只认 music.<ext>：新加别的音效不会被误当成 BGM。"""
    for ext in EXTS:
        p = SOUNDS_DIR / f"music{ext}"
        if p.exists() and p.stat().st_size > 0:
            return p
    return None


def _meta() -> dict:
    try:
        data = json.loads(META.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def current() -> dict:
    custom = custom_file()
    if custom is not None:
        meta = _meta()
        return {
            "has": True, "custom": True, "filename": custom.name,
            "title": str(meta.get("title") or custom.stem),
            "description": str(meta.get("description") or CUSTOM_DESC),
            "lyrics": "",
            "size": custom.stat().st_size,
        }

    default = default_file()
    if default is not None:
        return {
            "has": True, "custom": False, "filename": default.name,
            "title": DEFAULT_TITLE, "description": DEFAULT_DESC,
            "lyrics": DEFAULT_LYRICS,
            "size": default.stat().st_size,
        }

    return {
        "has": False, "custom": False, "filename": "",
        "title": "", "description": "", "lyrics": "", "size": 0,
    }


def file_path() -> Path | None:
    return custom_file() or default_file()


def save_upload(filename: str, data: bytes) -> dict:
    """存到 `data/bgm.<ext>`；标题用原文件名去掉后缀。"""
    suffix = Path(str(filename or "")).suffix.lower()
    if suffix not in EXTS:
        raise ValueError("只支持 mp3 / flac / ogg / wav / m4a")
    if not data:
        raise ValueError("文件是空的")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    reset()
    target = DATA_DIR / f"{CUSTOM_STEM}{suffix}"
    target.write_bytes(data)
    title = Path(str(filename)).stem.strip()[:60] or "自定义 BGM"
    META.write_text(json.dumps(
        {"title": title, "description": CUSTOM_DESC},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return current()


def reset() -> dict:
    """删掉导入的那首，回到默认。"""
    for p in _audio_files(DATA_DIR):
        if p.stem == CUSTOM_STEM:
            p.unlink(missing_ok=True)
    META.unlink(missing_ok=True)
    return current()
