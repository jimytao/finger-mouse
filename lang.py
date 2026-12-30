"""界面语言 / UI language. T("中文", "English") 按当前语言返回一个。

顺序：命令行 --lang zh|en，其次 settings.json 里的 "lang"，最后看 Windows 的显示语言。
Order: --lang zh|en, then "lang" in settings.json, then the Windows display language.
"""
import ctypes
import json
import sys
from pathlib import Path

SETTINGS = Path(__file__).resolve().parent / "settings.json"


def load():
    """读 settings.json，读不了就当是空的。"""
    try:
        saved = json.loads(SETTINGS.read_text(encoding="utf-8"))
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def pick(argv, saved, system):
    asked = argv[argv.index("--lang") + 1:][:1] if "--lang" in argv else []
    for choice in (*asked, saved.get("lang")):
        if choice in ("zh", "en"):
            return choice
    return "zh" if system & 0x3FF == 0x04 else "en"


LANG = pick(sys.argv, load(), ctypes.windll.kernel32.GetUserDefaultUILanguage())


def T(zh, en):
    return zh if LANG == "zh" else en
