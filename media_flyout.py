# -*- coding: utf-8 -*-
"""
Media Flyout + Lyrics for Windows 11  (v4)
------------------------------------------
ادغام «Media Flyout» (نوار کنترل مدیا) و «LyricsMini» (لیریک همزمان) در یک برنامهٔ پایتونی.

امکانات
  • نوار کوچک دائمی سمت راست صفحه: قبلی / پخش‌توقف / بعدی
  • هاور روی نوار: کارت اطلاعات آهنگ (کاور، نام، خواننده، نوار زمان قابل کلیک/درگ)
  • نوار لیریک شناور (یک خط، همزمان با آهنگ؛ از هر پلیری)  — منبع: LRCLIB، و در صورت نبودن: NetEase
      - کشیدن از هر جای نوار = جابه‌جایی (موقعیت ذخیره می‌شود)
      - چرخ ماوس روی نوار = تنظیم تأخیر/تقدم لیریک (±50ms، ذخیره می‌شود)
      - رها کردن فایل .lrc روی نوار = لیریک سفارشی برای همان آهنگ
      - راست‌کلیک = جستجوی دستی (انتخاب از بین نتایج) / دریافت دوباره از اینترنت / حذف لیریک سفارشی
  • آیکن tray: نمایش/پنهان‌کردن هر بخش، فول‌اسکرین، مانیتور، اجرا همراه ویندوز، لاگ

نصب:
    pip install PySide6 winrt-runtime winrt-Windows.Foundation winrt-Windows.Foundation.Collections ^
                winrt-Windows.Media winrt-Windows.Media.Control winrt-Windows.Storage.Streams

اجرا:
    pythonw media_flyout.py

فایل‌ها (کش، لیریک سفارشی، لاگ):  %LocalAppData%\\MediaFlyout\\
"""
import sys
import os
import re
import json
import time
import bisect
import hashlib
import asyncio
import logging
import threading
import ctypes
import hmac
import secrets
import base64
import difflib
import urllib.request
import urllib.parse
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler

try:
    import winreg
except ImportError:          # فقط برای تست روی سیستم‌های غیر ویندوزی
    winreg = None

from PySide6.QtCore import (Qt, QObject, Signal, QTimer, QPropertyAnimation, QParallelAnimationGroup,
                            QEasingCurve, QRectF, QRect, QPoint, QSettings, qInstallMessageHandler)
from PySide6.QtGui import (QIcon, QPixmap, QPainter, QColor, QFont, QFontMetrics, QPen, QAction,
                           QGuiApplication, QPainterPath)
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QSlider, QSystemTrayIcon, QMenu, QFrame,
                               QSizePolicy, QGraphicsDropShadowEffect, QGraphicsOpacityEffect,
                               QDialog, QLineEdit, QListWidget, QListWidgetItem, QInputDialog, QMessageBox)
from PySide6.QtNetwork import QLocalServer, QLocalSocket

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as SessionManager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlayStatus,
    )
    from winrt.windows.storage.streams import DataReader
except Exception as _imp_err:   # pragma: no cover
    _msg = ("بسته‌های winrt نصب نیستند:\n\npip install winrt-runtime winrt-Windows.Foundation "
            "winrt-Windows.Foundation.Collections winrt-Windows.Media winrt-Windows.Media.Control "
            "winrt-Windows.Storage.Streams\n\n" + repr(_imp_err))
    try:
        ctypes.windll.user32.MessageBoxW(0, _msg, "Media Flyout", 0x10)
    except Exception:
        print(_msg)
    sys.exit(1)

# ----------------------------------------------------------------------------
# ثابت‌ها و مسیرها
# ----------------------------------------------------------------------------
APP_ID = "Sobhan.MediaFlyout"
SERVER_NAME = "win11_media_flyout_single_instance"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "MediaFlyout"

DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "MediaFlyout")
CACHE_DIR = os.path.join(DATA_DIR, "cache")
CUSTOM_DIR = os.path.join(DATA_DIR, "custom")
LOG_PATH = os.path.join(DATA_DIR, "log.txt")

STRIP_SH = 10      # حاشیهٔ سایهٔ نوار
INFO_SH = 10       # حاشیهٔ سایهٔ پاپ‌آپ
INFO_W = 400       # عرض کارت اطلاعات
INFO_H = 142       # ارتفاع کارت اطلاعات
COVER = 112

POLL_SEC = 0.2             # دورهٔ خواندن وضعیت پلیرها (رویدادها آن را زودتر بیدار می‌کنند)
PROPS_EVERY = 0.6          # دورهٔ خواندن عنوان/خواننده/کاور
IDLE_HIDE_SEC = 600        # سشن متوقف‌شده بیشتر از این مدت → مخفی شدن نوارها
THUMB_REFRESH_SEC = 40.0   # تا این مدت پس از شروع آهنگ، کاور دوباره خوانده می‌شود (مرورگرها دیر کاور می‌دهند)
THUMB_REREAD_SEC = 2.0     # فاصلهٔ خواندن مجدد کاور در این بازه

LRCLIB_API = "https://lrclib.net/api"
USER_AGENT = "MediaFlyout/4.0"
HTTP_TIMEOUT = 8
MAX_DUR_DIFF = 6.0         # اختلاف مجاز مدت آهنگ با نسخهٔ LRC (ثانیه)
NEG_CACHE_TTL = 24 * 3600  # نتیجهٔ «پیدا نشد» تا این مدت کش می‌شود
DEFAULT_LEAD_MS = 300      # جبران تأخیر گزارش موقعیت ویندوز (مثبت = زودتر)

# منبع پشتیبان (غیررسمی): NetEase Cloud Music
NETEASE_SEARCH = "https://music.163.com/api/search/get/web"
NETEASE_LYRIC = "https://music.163.com/api/song/lyric"
NETEASE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36",
    "Referer": "https://music.163.com/",
}
SPOTIFY_KEY_ENABLED = "spotify_lyrics"      # QSettings: روشن/خاموش
SPOTIFY_KEY_BROWSER = "spotify_any_browser" # QSettings: برای همهٔ تب‌های مرورگر هم امتحان شود
SPOTIFY_KEY_COOKIE = "spotify_sp_dc_enc"    # QSettings: کوکی رمزنگاری‌شده با DPAPI
SPOTIFY_BLOCK_SEC = 120                     # بعد از خطای توکن، این مدت دوباره تلاش نمی‌شود
BRIDGE_PORT = 38417                         # پل افزونهٔ کروم (فقط 127.0.0.1)
MAX_SONG_MIN = 20                           # بلندتر از این (دقیقه) = آهنگ نیست؛ لیریک دنبالش نمی‌گردد
MIN_FALLBACK_LINES = 4     # لیریک پشتیبان با کمتر از این تعداد خط زمان‌دار پذیرفته نمی‌شود

KNOWN_APPS = {
    "chrome": "Google Chrome", "msedge": "Microsoft Edge", "firefox": "Firefox",
    "brave": "Brave", "opera": "Opera", "vivaldi": "Vivaldi", "spotify": "Spotify",
    "vlc": "VLC", "zunemusic": "Media Player", "telegram": "Telegram",
    "musicbee": "MusicBee", "foobar": "foobar2000", "aimp": "AIMP",
}
BROWSER_HINTS = ("chrome", "msedge", "edge", "firefox", "brave", "opera", "vivaldi", "yandex")

log = logging.getLogger("mf")


def setup_logging():
    """لاگ در فایل (زیر pythonw خروجی کنسول وجود ندارد)."""
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        h = RotatingFileHandler(LOG_PATH, maxBytes=512 * 1024, backupCount=1, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s.%(msecs)03d %(levelname)s %(message)s", "%H:%M:%S"))
        log.addHandler(h)
        log.setLevel(logging.INFO)
    except Exception:
        pass
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")

    def _hook(t, v, tb):
        log.error("Unhandled exception", exc_info=(t, v, tb))

    sys.excepthook = _hook
    try:
        threading.excepthook = lambda a: log.error(
            "Thread exception in %s", getattr(a.thread, "name", "?"),
            exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    except Exception:
        pass
    try:
        qInstallMessageHandler(lambda mode, ctx, msg: log.info("Qt: %s", msg))
    except Exception:
        pass
    log.info("===== start v4 =====")


# ----------------------------------------------------------------------------
# توابع کمکی عمومی
# ----------------------------------------------------------------------------
def pretty_app(aumid: str) -> str:
    low = aumid.lower()
    for k, v in KNOWN_APPS.items():
        if k in low:
            return v
    name = aumid.split("!")[-1].replace(".exe", "")
    return name.split(".")[-1] or aumid


def fmt_time(sec: float) -> str:
    sec = max(0, int(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


_RTL_RE = re.compile(r"[\u0590-\u08FF\uFB1D-\uFEFF]")
_LATIN_RE = re.compile(r"[A-Za-z]")


def is_rtl_text(text: str) -> bool:
    """RTL فقط وقتی حروف راست‌به‌چپ حداقل به اندازهٔ لاتین باشند (نه با یک حرف)."""
    rtl = len(_RTL_RE.findall(text))
    return rtl > 0 and rtl >= len(_LATIN_RE.findall(text))


_FA_MAP = {ord("ي"): "ی", ord("ك"): "ک", ord("ى"): "ی", ord("ۀ"): "ه", ord("ة"): "ه", 0x0640: None}
for _c in list(range(0x064B, 0x0660)) + [0x0670]:
    _FA_MAP[_c] = None


def norm_fa(s: str) -> str:
    """یکسان‌سازی ي/ی ك/ک و حذف کشیده و اعراب (برای جستجو در LRCLIB)."""
    return (s or "").translate(_FA_MAP)


def norm_cmp(s: str) -> str:
    return re.sub(r"[\W_]+", "", norm_fa(s).casefold())


def similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    r = difflib.SequenceMatcher(None, a, b).ratio()
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    if short in long_ and len(short) / len(long_) >= 0.5:
        r = max(r, 0.85)
    return r


def stamp_age(lu):
    """چند ثانیه از آخرین به‌روزرسانی Timeline توسط پلیر گذشته؛ None اگر نامعلوم."""
    try:
        if lu is None or lu.year < 2000:
            return None
        if lu.tzinfo is None:
            cands = [(datetime.now(timezone.utc).replace(tzinfo=None) - lu).total_seconds(),
                     (datetime.now() - lu).total_seconds()]
            cands = [c for c in cands if -2 <= c <= 43200]
            return max(0.0, min(cands)) if cands else None
        age = (datetime.now(timezone.utc) - lu).total_seconds()
        if age < -2 or age > 43200:
            return None
        return max(0.0, age)
    except Exception:
        return None


def clock_pos(clock, dur=0.0) -> float:
    """موقعیت فعلی آهنگ از روی snapshot ساعت (base, t0, rate, playing)."""
    base, t0, rate, playing = clock
    p = base + ((time.monotonic() - t0) * rate if playing else 0.0)
    if p < 0:
        p = 0.0
    if dur > 0 and p > dur:
        p = dur
    return p


def decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1256"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("latin-1", "replace")


# ----------------------------------------------------------------------------
# LRC و پاک‌سازی متادیتا
# ----------------------------------------------------------------------------
_TIME_TAG = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_WORD_TAG = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")
_OFFSET_TAG = re.compile(r"^\s*\[offset:\s*([+-]?\d+)\s*\]", re.I | re.M)


def parse_lrc(text: str):
    """→ لیست مرتب (ثانیه, متن). تگ‌های word-level حذف و [offset:] اعمال می‌شود."""
    text = (text or "").lstrip("\ufeff")
    m = _OFFSET_TAG.search(text)
    offset = int(m.group(1)) / 1000.0 if m else 0.0     # مثبت = لیریک زودتر
    out = []
    for raw in text.splitlines():
        matches = list(_TIME_TAG.finditer(raw))
        if not matches:
            continue
        body = _WORD_TAG.sub("", _TIME_TAG.sub("", raw))
        body = re.sub(r"\s+", " ", body).strip()
        for mt in matches:
            minute, sec = int(mt.group(1)), int(mt.group(2))
            f = mt.group(3)
            frac = int(f) / (10 ** len(f)) if f else 0.0
            out.append((max(0.0, minute * 60 + sec + frac - offset), body))
    out.sort(key=lambda x: x[0])          # sort پایدار است
    return out


_NOISE_BRACKET = re.compile(
    r"\s*[\(\[\{][^\)\]\}]*?(official|video|audio|lyrics?|visuali[sz]er|remaster(?:ed)?|\bhd\b|\b4k\b|"
    r"clip|music ?video|موزیک ?ویدیو|ویدیو|کلیپ|متن)[^\)\]\}]*[\)\]\}]", re.I)
_NOISE_SUFFIX = re.compile(
    r"\s*[|\-–—]\s*(official(\s+music)?\s*(video|audio)?|lyrics?(\s+video)?|(lyric\s+)?video|audio|"
    r"visuali[sz]er|hd|4k)\s*$", re.I)
_VERSION_SUFFIX = re.compile(
    r"\s+[-–—]\s+(\d{4}\s+)?(remaster(ed)?(\s+\d{4})?|single version|radio edit|bonus track|mono|stereo)\s*$",
    re.I)


def clean_meta(title: str, artist: str, album: str = "", aumid: str = ""):
    """پاک‌سازی عنوان/خواننده. «Artist - Song» فقط در حالت‌های امن جدا می‌شود."""
    title = norm_fa(title or "").strip()
    artist = norm_fa(artist or "").strip()
    for _ in range(2):
        title = _NOISE_BRACKET.sub("", title)
    title = _NOISE_SUFFIX.sub("", title)
    title = _VERSION_SUFFIX.sub("", title)
    artist = re.sub(r"\s*-\s*Topic$", "", artist, flags=re.I)
    artist = re.sub(r"\s*VEVO$", "", artist, flags=re.I)
    artist = re.sub(r"\s+official$", "", artist, flags=re.I).strip()

    browser = any(h in (aumid or "").lower() for h in BROWSER_HINTS)
    parts = re.split(r"\s+[-–—]\s+", title, maxsplit=1)
    if len(parts) == 2:
        left, right = parts[0].strip(), parts[1].strip()
        if left and right:
            if not artist:
                artist, title = left, right
            elif norm_cmp(left) and (norm_cmp(left) == norm_cmp(artist) or norm_cmp(left) in norm_cmp(artist)
                                     or norm_cmp(artist) in norm_cmp(left)):
                title = right                       # «Artist - Song» و خواننده هم همان است
            elif browser and not (album or "").strip():
                artist, title = left, right         # یوتیوب: کانال به‌جای خواننده
    return re.sub(r"\s+", " ", title).strip(), re.sub(r"\s+", " ", artist).strip()


def _sha(s: str) -> str:
    return hashlib.sha1(s.lower().encode("utf-8")).hexdigest()[:20]


# ----------------------------------------------------------------------------
# کوکی اسپاتیفای: ذخیرهٔ رمزنگاری‌شده با DPAPI (مخصوص همین حساب ویندوز)
# ----------------------------------------------------------------------------
class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _make_blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    return _DataBlob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def dpapi_protect(data: bytes) -> bytes:
    inb, _keep = _make_blob(data)
    outb = _DataBlob()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(inb), None, None, None, None, 0,
                                                  ctypes.byref(outb)):
        raise OSError("CryptProtectData failed")
    try:
        return ctypes.string_at(outb.pbData, outb.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(outb.pbData)


def dpapi_unprotect(data: bytes) -> bytes:
    inb, _keep = _make_blob(data)
    outb = _DataBlob()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(inb), None, None, None, None, 0,
                                                    ctypes.byref(outb)):
        raise OSError("CryptUnprotectData failed")
    try:
        return ctypes.string_at(outb.pbData, outb.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(outb.pbData)


def clean_sp_dc(raw: str) -> str:
    """«sp_dc=XXXX; ...» یا مقدار خالی با نقل‌قول → فقط خودِ مقدار کوکی."""
    v = (raw or "").strip().strip("\"'")
    if v.lower().startswith("sp_dc="):
        v = v[6:]
    return v.split(";")[0].strip().strip("\"'")


def get_sp_dc(settings) -> str:
    try:
        enc = settings.value(SPOTIFY_KEY_COOKIE, "") or ""
        if not enc:
            return ""
        return dpapi_unprotect(base64.b64decode(enc)).decode("utf-8")
    except Exception as e:
        log.info("spotify cookie unreadable (%s)", type(e).__name__)   # مقدار هرگز لاگ نمی‌شود
        return ""


def store_sp_dc(settings, value: str) -> bool:
    """مقدار خالی = حذف. اگر رمزنگاری ممکن نباشد، چیزی (حتی متن ساده) ذخیره نمی‌شود."""
    try:
        if not value:
            settings.remove(SPOTIFY_KEY_COOKIE)
            return True
        enc = base64.b64encode(dpapi_protect(value.encode("utf-8"))).decode("ascii")
        settings.setValue(SPOTIFY_KEY_COOKIE, enc)
        return True
    except Exception as e:
        log.info("spotify cookie store failed (%s)", type(e).__name__)
        return False


# ----------------------------------------------------------------------------
# تشخیص وب‌پلیر اسپاتیفای داخل مرورگر (از روی عنوان پنجره)
# ----------------------------------------------------------------------------
def visible_window_titles():
    """عنوان همهٔ پنجره‌های قابل‌مشاهده (مرورگر فقط عنوان تب فعال را نشان می‌دهد)."""
    titles = []
    try:
        u32 = ctypes.WinDLL("user32", use_last_error=True)       # نمونهٔ جدا؛ argtypes اشتراکی را خراب نمی‌کند
        u32.IsWindowVisible.argtypes = [ctypes.c_void_p]
        u32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
        u32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
        enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def cb(hwnd, _lparam):
            if u32.IsWindowVisible(hwnd):
                n = u32.GetWindowTextLengthW(hwnd)
                if n:
                    buf = ctypes.create_unicode_buffer(n + 1)
                    u32.GetWindowTextW(hwnd, buf, n + 1)
                    titles.append(buf.value)
            return True

        u32.EnumWindows(enum_proc(cb), 0)
    except Exception as e:
        log.info("enum windows failed (%s)", type(e).__name__)
    return titles


def spotify_web_tab_playing(title: str, artist: str) -> bool:
    """عنوان تب اسپاتیفای شبیه «Artist • Song» است؛ ترتیب مهم نیست، هر دو باید در عنوان پنجره باشند."""
    t = norm_cmp(title)
    if not t:
        return False
    first = norm_cmp(re.split(r"[,&;/]| feat\.? | ft\.? ", artist or "", maxsplit=1, flags=re.I)[0])
    for w in visible_window_titles():
        if "•" not in w and "spotify" not in w.lower():
            continue
        nw = norm_cmp(w)
        if t in nw and (not first or first in nw):
            return True
    return False


# ----------------------------------------------------------------------------
# سرویس لیریک (LRCLIB)
# ----------------------------------------------------------------------------
ERR_NONE, ERR_NOTFOUND, ERR_NETWORK, ERR_SERVER = "", "notfound", "network", "server"


class LyricsResult:
    __slots__ = ("lines", "instrumental", "error", "source", "dur")

    def __init__(self, lines=None, instrumental=False, error=ERR_NONE, source="", dur=0.0):
        self.lines = lines or []
        self.instrumental = instrumental
        self.error = error
        self.source = source
        self.dur = dur


def pick_best(items, title, artist, dur):
    """بهترین کاندید با ترکیب شباهت عنوان/خواننده و اختلاف مدت؛ None اگر مطمئن نیست."""
    if not isinstance(items, list):
        return None
    nt, na = norm_cmp(title), norm_cmp(artist)
    best, best_score = None, -1e9
    for el in items:
        if not isinstance(el, dict):
            continue
        has_sync = bool((el.get("syncedLyrics") or "").strip())
        if not has_sync and not el.get("instrumental"):
            continue
        ts = similarity(nt, norm_cmp(el.get("trackName") or el.get("name") or ""))
        an = norm_cmp(el.get("artistName") or "")
        as_ = similarity(na, an) if (na and an) else (0.5 if not na else 0.0)
        d = el.get("duration")
        d = float(d) if isinstance(d, (int, float)) else 0.0
        diff = None
        if dur > 0 and d > 0:
            diff = abs(d - dur)
            if diff > MAX_DUR_DIFF:
                continue
        if ts < 0.6:
            continue
        if na and as_ < 0.45 and ts < 0.9:
            continue
        if diff is None and ts < 0.85:           # مدت نامعلوم → فقط با شباهت عنوان بالا
            continue
        score = ts * 2 + as_ - (diff if diff is not None else 3.0) / 10.0
        if has_sync:
            score += 1.0              # نسخهٔ دارای لیریک بر نسخهٔ instrumental ترجیح دارد
        if score > best_score:
            best, best_score = el, score
    return best


class LyricsBridge(QObject):
    done = Signal(int, object)


class SpotifyTestBridge(QObject):
    done = Signal(str)


class LyricsService:
    def __init__(self):
        self.bridge = LyricsBridge()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="lyrics")
        self.pool_manual = ThreadPoolExecutor(max_workers=2, thread_name_prefix="lyrics-manual")
        self.settings = None                     # در main وصل می‌شود
        self.sp_bridge = SpotifyTestBridge()
        self._sp_lock = threading.Lock()
        self._sp_client = None
        self._sp_cookie_used = ""
        self._sp_block_until = 0.0
        self._sp_warned = set()
        for d in (CACHE_DIR, CUSTOM_DIR):
            try:
                os.makedirs(d, exist_ok=True)
            except Exception:
                log.exception("mkdir failed: %s", d)

    # --- مسیرها -----------------------------------------------------------
    @staticmethod
    def _cache_path(artist, title, dur):
        return os.path.join(CACHE_DIR, _sha(f"{artist}|{title}|{int(round(dur))}") + ".json")

    @staticmethod
    def _custom_path(artist, title):
        return os.path.join(CUSTOM_DIR, _sha(f"{artist}|{title}") + ".lrc")

    # --- API عمومی ----------------------------------------------------------
    def submit(self, req_id, cancel, meta, force=False):
        def job():
            try:
                res = self.lookup(meta, cancel, force)
            except Exception:
                log.exception("lyrics lookup crashed")
                res = LyricsResult(error=ERR_SERVER)
            if res is None or cancel.is_set():
                return
            self.bridge.done.emit(req_id, res)

        self.pool.submit(job)

    def save_custom(self, meta, text) -> bool:
        try:
            if not parse_lrc(text):
                return False
            ct, ca = clean_meta(meta["title"], meta["artist"], meta["album"], meta["aumid"])
            if not ct:
                return False
            with open(self._custom_path(ca, ct), "w", encoding="utf-8") as f:
                f.write(text)
            log.info("custom lrc saved: %s - %s", ca, ct)
            return True
        except Exception:
            log.exception("save_custom failed")
            return False

    def delete_custom(self, meta) -> bool:
        try:
            ct, ca = clean_meta(meta["title"], meta["artist"], meta["album"], meta["aumid"])
            p = self._custom_path(ca, ct)
            if os.path.isfile(p):
                os.remove(p)
                return True
        except Exception:
            log.exception("delete_custom failed")
        return False

    # --- هستهٔ جستجو ---------------------------------------------------------
    def lookup(self, m, cancel, force=False):
        ct, ca = clean_meta(m["title"], m["artist"], m["album"], m["aumid"])
        dur = float(m.get("dur") or 0)
        album = norm_fa(m.get("album") or "").strip()
        if not ct:
            return LyricsResult(error=ERR_NOTFOUND)

        custom = self._custom_path(ca, ct)
        if os.path.isfile(custom):
            try:
                with open(custom, "rb") as f:
                    lines = parse_lrc(decode_text(f.read()))
                if lines:
                    return LyricsResult(lines=lines, source="custom", dur=dur)
            except Exception:
                log.exception("custom lrc read failed")

        cache = self._cache_path(ca, ct, dur)
        if force:
            try:
                if os.path.isfile(cache):
                    os.remove(cache)
            except Exception:
                pass
        elif os.path.isfile(cache):
            try:
                with open(cache, "r", encoding="utf-8") as f:
                    obj = json.load(f)
                if isinstance(obj, dict) and "_nf" in obj:
                    # «پیدا نشد»ی که اسپاتیفای در آن امتحان نشده، برای پلیر اسپاتیفای معتبر نیست
                    sp_stale = (not obj.get("_sp")) and self.spotify_eligible(m.get("aumid"), ct, ca)
                    if not sp_stale and time.time() - float(obj["_nf"]) < NEG_CACHE_TTL:
                        return LyricsResult(error=ERR_NOTFOUND, dur=dur)
                else:
                    r = self._from_obj(obj, dur)
                    if r is not None:
                        return r
            except Exception:
                log.info("bad cache file ignored: %s", cache)

        kinds = []
        chosen = None

        # ۱) تطبیق دقیق و جستجوی آزاد به‌صورت موازی
        with ThreadPoolExecutor(max_workers=2) as ex:
            f_exact = None
            if dur > 0 and ca and album:
                f_exact = ex.submit(self._fetch_json, "/get", {
                    "artist_name": ca, "track_name": ct, "album_name": album,
                    "duration": int(round(dur))})
            q = f"{ca} {ct}" if ca else ct
            f_search = ex.submit(self._fetch_json, "/search", {"q": q})
            exact = f_exact.result() if f_exact else None
            search = f_search.result()
        if cancel.is_set():
            return None

        if exact:
            kinds.append(exact[0])
            obj = exact[1]
            if exact[0] == "ok" and isinstance(obj, dict) and (
                    (obj.get("syncedLyrics") or "").strip() or obj.get("instrumental")):
                chosen = obj
        kinds.append(search[0])
        if chosen is None and search[0] == "ok":
            chosen = pick_best(search[1], ct, ca, dur)

        # ۲) جستجوی فقط با نام آهنگ
        if chosen is None and ca:
            by_title = self._fetch_json("/search", {"track_name": ct})
            if cancel.is_set():
                return None
            kinds.append(by_title[0])
            if by_title[0] == "ok":
                chosen = pick_best(by_title[1], ct, ca, dur)

        # ۳) منبع پشتیبان (NetEase) — فقط وقتی LRCLIB چیزی نداشت
        fb_failed = False
        if chosen is None:
            nk, nobj = self._netease_lookup(ca, ct, dur, cancel)
            if cancel.is_set():
                return None
            if nk == "ok":
                chosen = nobj
                log.info("fallback hit (netease): '%s - %s'", ca, ct)
            elif nk in ("network", "server"):
                fb_failed = True           # خطای پشتیبان به کاربر نشان داده نمی‌شود

        # ۴) اسپاتیفای — فقط اگر پلیر خودِ اسپاتیفای است و دو منبع بالا چیزی نداشتند
        sp_tried = sp_failed = False
        if chosen is None and self.spotify_eligible(m.get("aumid"), ct, ca):
            sp_tried = True
            sk, sobj = self._spotify_lookup(ca, ct, dur, cancel)
            if cancel.is_set():
                return None
            if sk == "ok":
                chosen = sobj
                log.info("fallback hit (spotify): '%s - %s'", ca, ct)
            elif sk != "notfound":
                sp_failed = True

        if chosen is None:
            ok = [k for k in kinds if k in ("ok", "notfound")]
            bad = [k for k in kinds if k in ("network", "server")]
            if bad:       # نتیجهٔ نامطمئن: کش منفی نمی‌شود
                if not ok and "server" not in bad:
                    err = ERR_NETWORK
                else:
                    err = ERR_SERVER
                log.info("lyrics lookup failed (%s) for '%s - %s' kinds=%s", err, ca, ct, kinds)
                return LyricsResult(error=err, dur=dur)
            if not fb_failed and not sp_failed:   # اگر پشتیبان‌ها در دسترس نبودند، «پیدا نشد» کش نمی‌شود
                try:
                    with open(cache, "w", encoding="utf-8") as f:
                        json.dump({"_nf": time.time(), "_sp": sp_tried}, f)
                except Exception:
                    pass
            log.info("lyrics not found: '%s - %s' (%.0fs)", ca, ct, dur)
            return LyricsResult(error=ERR_NOTFOUND, dur=dur)

        try:
            with open(cache, "w", encoding="utf-8") as f:
                json.dump(chosen, f, ensure_ascii=False)
        except Exception:
            pass
        res = self._from_obj(chosen, dur)
        if res is None:
            return LyricsResult(error=ERR_NOTFOUND, dur=dur)
        log.info("lyrics loaded: '%s - %s' lines=%d instrumental=%s", ca, ct, len(res.lines), res.instrumental)
        return res

    @staticmethod
    def _from_obj(obj, dur):
        if not isinstance(obj, dict):
            return None
        lines = parse_lrc(obj.get("syncedLyrics") or "")
        if lines:
            return LyricsResult(lines=lines, source=obj.get("_src") or "lrclib", dur=dur)
        if obj.get("instrumental"):
            return LyricsResult(instrumental=True, source="lrclib", dur=dur)
        return None

    # --- HTTP ---------------------------------------------------------------
    @staticmethod
    def _http_get(url, headers=None):
        """→ (kind, body) ؛ kind: ok | notfound | server | network"""
        h = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if headers:
            h.update(headers)
        req = urllib.request.Request(url, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
                return "ok", r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                return "server", None
            return "notfound", None
        except Exception as e:
            log.info("HTTP failed: %s :: %s: %s", url, type(e).__name__, e)
            return "network", None

    def _get_json(self, url, headers=None):
        kind, body = self._http_get(url, headers)
        if kind != "ok":
            return kind, None
        try:
            return "ok", json.loads(body)
        except ValueError:
            return "server", None

    def _fetch_json(self, path, params):
        url = LRCLIB_API + path + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        return self._get_json(url)

    # --- NetEase (منبع پشتیبان) -----------------------------------------------
    def _netease_candidates(self, query, limit=10):
        """→ (kind, [کاندید]) ؛ هر کاندید: trackName/artistName/albumName/duration(ثانیه)/_nid."""
        params = {"csrf_token": "", "s": query, "type": 1, "offset": 0, "total": "true", "limit": limit}
        url = NETEASE_SEARCH + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        kind, data = self._get_json(url, NETEASE_HEADERS)
        if kind != "ok":
            return kind, []
        result = data.get("result") if isinstance(data, dict) else None
        songs = result.get("songs") if isinstance(result, dict) else None
        out = []
        for sg in songs or []:
            if not isinstance(sg, dict) or not sg.get("id"):
                continue
            arts = sg.get("artists") or sg.get("ar") or []
            artist = ", ".join(a.get("name", "") for a in arts if isinstance(a, dict) and a.get("name"))
            alb = sg.get("album") or sg.get("al") or {}
            album = alb.get("name", "") if isinstance(alb, dict) else ""
            ms = sg.get("duration") or sg.get("dt") or 0
            out.append({
                "trackName": sg.get("name") or "", "artistName": artist, "albumName": album,
                "duration": float(ms) / 1000.0 if isinstance(ms, (int, float)) else 0.0,
                "_nid": sg["id"], "_src": "netease",
            })
        return "ok", out

    def _netease_lrc(self, nid):
        """→ (kind, متن LRC یا '')"""
        params = {"id": nid, "lv": -1, "kv": -1, "tv": -1}
        url = NETEASE_LYRIC + "?" + urllib.parse.urlencode(params)
        kind, data = self._get_json(url, NETEASE_HEADERS)
        if kind != "ok":
            return kind, ""
        lrc = data.get("lrc") if isinstance(data, dict) else None
        text = lrc.get("lyric") if isinstance(lrc, dict) else ""
        return "ok", text or ""

    def _netease_lookup(self, ca, ct, dur, cancel):
        """جستجوی خودکار در NetEase با همان فیلتر pick_best؛ → (kind, obj سازگار با _from_obj)."""
        kind, cands = self._netease_candidates(f"{ca} {ct}" if ca else ct)
        if kind != "ok":
            return kind, None
        pool = [dict(c, syncedLyrics="?") for c in cands]     # «؟» = هنوز دریافت نشده
        for _ in range(3):                                    # حداکثر ۳ کاندید را امتحان کن
            if cancel.is_set():
                return "notfound", None
            best = pick_best(pool, ct, ca, dur)
            if best is None:
                break
            pool.remove(best)
            k, text = self._netease_lrc(best["_nid"])
            if k != "ok":
                return k, None
            if len(parse_lrc(text)) >= MIN_FALLBACK_LINES:
                return "ok", {"syncedLyrics": text, "trackName": best["trackName"],
                              "artistName": best["artistName"], "duration": best["duration"],
                              "_src": "netease"}
        return "notfound", None

    # --- اسپاتیفای (آخرین راه) ----------------------------------------------------
    def spotify_eligible(self, aumid, title="", artist="") -> bool:
        """پلیر خودِ برنامهٔ اسپاتیفای، یا وب‌پلیر اسپاتیفای در مرورگر (تب فعال با عنوان «… • …»،
        یا هر مرورگری اگر گزینهٔ «همهٔ تب‌ها» روشن باشد)."""
        s = self.settings
        if s is None:
            return False
        if not to_bool(s.value(SPOTIFY_KEY_ENABLED, "true")) or time.time() < self._sp_block_until:
            return False
        low = (aumid or "").lower()
        if "spotify" in low:
            is_sp = True
        elif any(h in low for h in BROWSER_HINTS):
            is_sp = to_bool(s.value(SPOTIFY_KEY_BROWSER, "false"), False) or spotify_web_tab_playing(title, artist)
        else:
            is_sp = False
        if not is_sp:
            return False
        if not get_sp_dc(s):
            self._sp_warn_once("nocookie", "پلیر اسپاتیفای شناسایی شد ولی کوکی sp_dc تنظیم نشده است")
            return False
        return True

    def reset_spotify(self):
        """بعد از عوض شدن کوکی: کلاینت و مسدودی قبلی پاک شود."""
        with self._sp_lock:
            self._sp_client = None
            self._sp_cookie_used = ""
        self._sp_block_until = 0.0
        self._sp_warned.clear()

    def _sp_warn_once(self, key, msg):
        if key not in self._sp_warned:
            self._sp_warned.add(key)
            log.info("spotify: %s", msg)

    @staticmethod
    def _sp_kind(exc) -> str:
        n = type(exc).__name__
        if n in ("AuthenticationError", "TokenError"):
            return "auth"
        if n == "NotFoundError":
            return "notfound"
        if n in ("NetworkError", "RateLimitedError", "ConnectError", "TimeoutException",
                 "ReadTimeout", "ConnectTimeout", "ProxyError"):
            return "network"
        if n == "AttributeError":
            return "unavailable"        # کتابخانهٔ قدیمی/ناسازگار
        return "server"

    @staticmethod
    def _sp_err_text(exc) -> str:
        return f"{type(exc).__name__}: {str(exc)[:160]}"

    def _sp_get_client(self):
        """→ (client | None, kind) ؛ kind: ok | unavailable | auth"""
        try:
            from spotify_scraper import SpotifyClient
        except Exception:
            self._sp_warn_once("import", "کتابخانهٔ spotifyscraper نصب نیست (pip install spotifyscraper)")
            return None, "unavailable"
        cookie = get_sp_dc(self.settings)
        if not cookie:
            return None, "auth"
        with self._sp_lock:
            if self._sp_client is None or self._sp_cookie_used != cookie:
                self._sp_client = SpotifyClient(cookies={"sp_dc": cookie}, timeout=10.0)
                self._sp_cookie_used = cookie
            return self._sp_client, "ok"

    def _spotify_search(self, client, ca, ct):
        """جستجوی ناشناس با API عمومی کتابخانه → (kind, [کاندید]) ؛
        هر کاندید: trackName/artistName/albumName/duration(ثانیه)/_sid."""
        q = f"{ca} {ct}" if ca else ct
        try:
            res = client.search(q, types=("track",), limit=10)
        except Exception as e:
            kind = self._sp_kind(e)
            log.info("spotify search failed: %s", self._sp_err_text(e))
            return kind, []
        out = []
        for t in getattr(res, "tracks", ()) or ():
            tid = getattr(t, "id", "")
            if not tid:
                continue
            album = getattr(t, "album", None)
            ms = getattr(t, "duration_ms", 0) or 0
            out.append({
                "trackName": getattr(t, "name", "") or "",
                "artistName": ", ".join(a.name for a in getattr(t, "artists", ()) if getattr(a, "name", "")),
                "albumName": getattr(album, "name", "") if album else "",
                "duration": float(ms) / 1000.0,
                "_sid": tid})
        return "ok", out

    @staticmethod
    def _sp_to_lrc(lyr):
        """Lyrics کتابخانه → متن LRC ؛ '' اگر زمان‌دار نیست."""
        if getattr(lyr, "sync_type", "") != "LINE_SYNCED":
            return ""
        rows = []
        for ln in getattr(lyr, "lines", ()):
            text = (getattr(ln, "text", "") or "").strip()
            if not text:
                continue
            cs = int(round(int(ln.start_ms) / 10.0))
            rows.append(f"[{cs // 6000:02d}:{(cs % 6000) / 100:05.2f}]{text}")
        return "\n".join(rows)

    def _spotify_lookup(self, ca, ct, dur, cancel):
        """→ (kind, obj سازگار با _from_obj) ؛ kind: ok | notfound | network | server | auth | unavailable"""
        client, k = self._sp_get_client()
        if client is None:
            if k in ("unavailable", "auth"):
                self._sp_block_until = time.time() + SPOTIFY_BLOCK_SEC
            return k, None
        kind, cands = self._spotify_search(client, ca, ct)
        if kind != "ok":
            if kind == "unavailable":
                self._sp_block_until = time.time() + SPOTIFY_BLOCK_SEC
                self._sp_warn_once("old", "نسخهٔ کتابخانه search ندارد؛ بزن: pip install -U spotifyscraper")
            return kind, None
        pool = [dict(c, syncedLyrics="?") for c in cands]
        for _ in range(2):                                    # حداکثر ۲ کاندید
            if cancel.is_set():
                return "notfound", None
            best = pick_best(pool, ct, ca, dur)
            if best is None:
                break
            pool.remove(best)
            try:
                lyr = client.get_lyrics(best["_sid"])
            except Exception as e:
                kind = self._sp_kind(e)
                if kind == "notfound":
                    continue
                if kind in ("auth", "unavailable"):
                    self._sp_block_until = time.time() + SPOTIFY_BLOCK_SEC
                    self._sp_warn_once(kind, f"دریافت لیریک ناموفق: {self._sp_err_text(e)}")
                else:
                    log.info("spotify lyrics failed: %s", self._sp_err_text(e))
                return kind, None
            text = self._sp_to_lrc(lyr)
            if len(parse_lrc(text)) >= MIN_FALLBACK_LINES:
                return "ok", {"syncedLyrics": text, "trackName": best["trackName"],
                              "artistName": best["artistName"], "duration": best["duration"],
                              "_src": "spotify"}
        return "notfound", None

    def spotify_selftest(self):
        """تست اتصال (در thread) ← نتیجه با sp_bridge.done به‌صورت یک جمله می‌آید."""
        def job():
            msg = self._spotify_selftest()
            log.info("spotify selftest: %s", msg)
            self.sp_bridge.done.emit(msg)
        self.pool_manual.submit(job)

    def _spotify_selftest(self) -> str:
        """مرحله‌به‌مرحله تست می‌کند و علت دقیق را در پیام می‌آورد (بدون مقدار کوکی/توکن)."""
        self._sp_block_until = 0.0
        if self.settings is None or not get_sp_dc(self.settings):
            return "کوکی sp_dc تنظیم نشده است."
        client, k = self._sp_get_client()
        if client is None:
            return "کتابخانه نصب نیست: در ترمینال بزن  pip install spotifyscraper" if k == "unavailable" \
                else "کوکی sp_dc تنظیم نشده است."
        # مرحلهٔ ۱: جستجو (ناشناس، بدون کوکی)
        kind, cands = self._spotify_search(client, "Coldplay", "Yellow")
        if kind == "unavailable":
            return "نسخهٔ کتابخانه قدیمی است؛ بزن:  python -m pip install -U spotifyscraper"
        if kind != "ok":
            return f"مرحلهٔ ۱ (جستجو) ناموفق: {kind} — اینترنت/VPN را چک کن."
        if not cands:
            return "مرحلهٔ ۱: جستجو جواب خالی داد."
        # مرحلهٔ ۲: توکن با کوکی + لیریک
        try:
            lyr = client.get_lyrics(cands[0]["_sid"])
        except Exception as e:
            kind = self._sp_kind(e)
            log.info("spotify selftest lyrics failed: %s", self._sp_err_text(e), exc_info=True)
            if kind == "notfound":
                return "✓ جستجو و توکن درست است (آهنگ تست لیریک نداشت)."
            if kind == "auth":
                return ("مرحلهٔ ۲ (توکن/کوکی) ناموفق: " + str(e)[:140] +
                        " — کوکی را دوباره بگیر یا کتابخانه را آپدیت کن.")
            return f"مرحلهٔ ۲ (لیریک) ناموفق: {self._sp_err_text(e)}"
        n = len(parse_lrc(self._sp_to_lrc(lyr)))
        return f"✓ اسپاتیفای کار می‌کند ({n} خط لیریک زمان‌دار دریافت شد)."

    # --- جستجوی دستی ----------------------------------------------------------
    def search_candidates(self, query):
        """جستجوی آزاد در همهٔ منابع → (لیست کاندید، (kind_lrclib, kind_netease))."""
        query = norm_fa(query).strip()
        if not query:
            return [], ("notfound", "notfound")
        with ThreadPoolExecutor(max_workers=2) as ex:
            f1 = ex.submit(self._fetch_json, "/search", {"q": query})
            f2 = ex.submit(self._netease_candidates, query, 15)
            k1, d1 = f1.result()
            k2, c2 = f2.result()
        out = []
        if k1 == "ok" and isinstance(d1, list):
            for el in d1:
                if isinstance(el, dict) and (el.get("syncedLyrics") or "").strip():
                    d = el.get("duration")
                    out.append({"source": "LRCLIB",
                                "title": el.get("trackName") or el.get("name") or "",
                                "artist": el.get("artistName") or "",
                                "album": el.get("albumName") or "",
                                "duration": float(d) if isinstance(d, (int, float)) else 0.0,
                                "lrc": el["syncedLyrics"]})
        if k2 == "ok":
            for c in c2:
                out.append({"source": "NetEase", "title": c["trackName"], "artist": c["artistName"],
                            "album": c["albumName"], "duration": c["duration"], "nid": c["_nid"]})
        return out, (k1, k2)

    def fetch_candidate_lrc(self, cand):
        """متن LRC یک کاندید؛ '' اگر در دسترس نبود."""
        if cand.get("lrc"):
            return cand["lrc"]
        if cand.get("nid"):
            return self._netease_lrc(cand["nid"])[1]
        return ""


# ----------------------------------------------------------------------------
# ساعت موقعیت پخش (مدل anchor)
# ----------------------------------------------------------------------------
class PosClock:
    """
    موقعیت = base + (الان - t0) * rate  (فقط وقتی در حال پخش است).
    بین گزارش‌های پلیر خودمان جلو می‌رویم و فقط با گزارش «تازه» اصلاح می‌کنیم.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        m = time.monotonic()
        self.base, self.t0, self.rate, self.playing = 0.0, m, 1.0, False
        self.since = m                  # شروع آهنگ جدید
        self.have_raw = False
        self.raw = None
        self.ever = False
        self.force_snap = True
        self.ignore_until = 0.0

    def now(self, mono=None):
        if not self.playing:
            return self.base
        mono = time.monotonic() if mono is None else mono
        return max(0.0, self.base + (mono - self.t0) * self.rate)

    def snapshot(self):
        return (self.base, self.t0, self.rate, self.playing)

    def seek(self, pos):
        m = time.monotonic()
        self.base, self.t0 = float(pos), m
        self.ignore_until = m + 0.6     # گزارش‌های قدیمیِ قبل از seek نادیده گرفته شوند
        self.force_snap = True

    def feed(self, raw_pos, lu, playing, rate, dur):
        mono = time.monotonic()
        if playing != self.playing or abs(rate - self.rate) > 0.001:
            self.base, self.t0 = self.now(mono), mono
        self.playing, self.rate = playing, rate

        key = (round(raw_pos, 3), lu)
        fresh = (not self.have_raw) or key != self.raw
        self.have_raw, self.raw = True, key
        if not fresh or mono < self.ignore_until:
            return

        age = stamp_age(lu)
        track_age = mono - self.since
        plausible = dur <= 0 or raw_pos <= dur + 2
        # گزارشی که زمانش قبل از شروع آهنگ جدید است = موقعیت کهنهٔ آهنگ قبلی
        stale = (age is not None and age > track_age + 1.0 and raw_pos > 3.0 and track_age < 3.0)
        if raw_pos > 0 and plausible and not stale:
            self.ever = True
        usable = plausible and not stale and (raw_pos > 0 or self.ever or track_age < 2.0)
        if not usable:
            return

        reported = raw_pos + ((age or 0.0) * rate if playing else 0.0)
        est = self.now(mono)
        diff = reported - est
        if (not playing) or self.force_snap or abs(diff) > 0.8:
            self.base = reported
        else:
            self.base = est + diff * 0.3
        self.t0 = mono
        self.force_snap = False


# ----------------------------------------------------------------------------
# Backend (Windows SMTC)
# ----------------------------------------------------------------------------
class SessState:
    def __init__(self):
        self.ident = None
        self.title = self.artist = self.album = ""
        self.props_ts = 0.0
        self.thumb = None
        self.thumb_tries = 0
        self.thumb_ts = 0.0
        self.ident_ts = 0.0
        self.start = 0.0
        self.clock = PosClock()


class MediaBackend(QObject):
    updated = Signal(object)

    def __init__(self):
        super().__init__()
        self.loop = asyncio.new_event_loop()
        self.manager = None
        self.sessions = {}
        self.state = {}
        self._wake = None
        self._props_dirty = False
        self._hooks = {}
        self._hook_failed = False
        self._mgr_tokens = []
        self._last = None
        self._last_err = ""
        self._h_props = lambda s, a: self._poke_ts(True)
        self._h_wake = lambda s, a: self._poke_ts(False)
        threading.Thread(target=self._run, daemon=True, name="smtc").start()

    # --- حلقه -----------------------------------------------------------------
    def _run(self):
        asyncio.set_event_loop(self.loop)
        self.loop.create_task(self._main())
        self.loop.run_forever()

    def _poke(self, props):
        if props:
            self._props_dirty = True
        if self._wake is not None:
            self._wake.set()

    def _poke_ts(self, props):          # از threadهای WinRT صدا زده می‌شود
        try:
            self.loop.call_soon_threadsafe(self._poke, props)
        except Exception:
            pass

    async def _main(self):
        self._wake = asyncio.Event()
        while self.manager is None:
            try:
                self.manager = await SessionManager.request_async()
            except Exception:
                log.exception("SMTC request_async failed; retry in 5s")
                await asyncio.sleep(5)
        log.info("SMTC manager ready")
        self._hook_manager()
        while True:
            self._wake.clear()
            try:
                await self._refresh()
            except Exception as e:
                key = type(e).__name__ + str(e)
                if key != self._last_err:
                    self._last_err = key
                    log.exception("refresh error")
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=POLL_SEC)
            except asyncio.TimeoutError:
                pass

    # --- رویدادها (شتاب‌دهنده؛ اگر در دسترس نبود، polling کافی است) ---------------
    def _hook_manager(self):
        try:
            self._mgr_tokens.append(self.manager.add_sessions_changed(self._h_props))
            self._mgr_tokens.append(self.manager.add_current_session_changed(self._h_props))
        except Exception:
            log.info("manager events unavailable; polling only", exc_info=True)

    def _sync_hooks(self, new_map):
        if not self._hook_failed:
            for key, s in new_map.items():
                if key in self._hooks:
                    continue
                toks = []
                try:
                    toks.append(("playback_info_changed", s.add_playback_info_changed(self._h_wake)))
                    toks.append(("timeline_properties_changed", s.add_timeline_properties_changed(self._h_wake)))
                    toks.append(("media_properties_changed", s.add_media_properties_changed(self._h_props)))
                except Exception:
                    self._hook_failed = True
                    log.info("session events unavailable; polling only", exc_info=True)
                self._hooks[key] = (s, toks)
        for key in list(self._hooks):
            if key not in new_map:
                s, toks = self._hooks.pop(key)
                for name, tok in toks:
                    try:
                        getattr(s, "remove_" + name)(tok)
                    except Exception:
                        pass

    # --- خواندن ---------------------------------------------------------------
    @staticmethod
    async def _read_thumb(ref):
        stream = await ref.open_read_async()
        reader = None
        try:
            size = stream.size
            if not size:
                return None
            reader = DataReader(stream)
            await reader.load_async(size)
            buf = bytearray(size)
            reader.read_bytes(buf)
            return bytes(buf)
        finally:
            for obj in (reader, stream):
                try:
                    if obj is not None:
                        obj.close()
                except Exception:
                    pass

    async def _read_session(self, key, aumid, s, st, now, force_props):
        info = s.get_playback_info()
        tl = s.get_timeline_properties()
        ctrl = info.controls
        playing = info.playback_status == PlayStatus.PLAYING

        if force_props or st.ident is None or (now - st.props_ts) >= PROPS_EVERY:
            props = await s.try_get_media_properties_async()
            st.props_ts = now
            title = props.title or ""
            artist = props.artist or ""
            album = getattr(props, "album_title", "") or ""
            ident = (aumid, title, artist)
            if ident != st.ident:
                st.ident = ident
                st.thumb, st.thumb_tries, st.thumb_ts = None, 0, 0.0
                st.ident_ts = now
                st.clock.reset()
            st.title, st.artist, st.album = title, artist, album
            if props.thumbnail is not None:
                need = st.thumb is None and st.thumb_tries < 6
                fresh = (now - st.ident_ts) < THUMB_REFRESH_SEC     # کاور واقعی ممکن است دیرتر برسد
                if (need or fresh) and now - st.thumb_ts > (1.5 if need else THUMB_REREAD_SEC):
                    st.thumb_tries += 1
                    st.thumb_ts = now
                    try:
                        data = await self._read_thumb(props.thumbnail)
                        if data:
                            st.thumb = data              # اگر تصویر عوض شده باشد، نمایش به‌روز می‌شود
                    except Exception:
                        if need:
                            st.thumb = None

        start = tl.start_time.total_seconds()
        dur = max(0.0, tl.end_time.total_seconds() - start)
        raw_pos = max(0.0, tl.position.total_seconds() - start)
        st.start = start

        rate = 1.0
        try:
            r = info.playback_rate
            if r:
                rate = float(r)
        except Exception:
            pass
        if rate <= 0:
            rate = 1.0

        st.clock.feed(raw_pos, tl.last_updated_time, playing, rate, dur)

        return {
            "key": key, "ident": st.ident, "aumid": aumid, "app": pretty_app(aumid),
            "title": st.title, "artist": st.artist, "album": st.album, "thumb": st.thumb,
            "playing": playing, "dur": dur, "start": start, "clock": st.clock.snapshot(),
            "can_prev": bool(ctrl.is_previous_enabled),
            "can_next": bool(ctrl.is_next_enabled),
            "can_seek": bool(ctrl.is_playback_position_enabled),
        }

    async def _refresh(self):
        now = time.monotonic()
        force = self._props_dirty
        self._props_dirty = False
        result, new_map, counts = [], {}, {}
        for s in list(self.manager.get_sessions()):
            try:
                aumid = s.source_app_user_model_id or ""
                n = counts.get(aumid, 0)
                counts[aumid] = n + 1
                key = f"{aumid}#{n}"
                new_map[key] = s
                st = self.state.get(key)
                if st is None:
                    st = self.state[key] = SessState()
                result.append(await self._read_session(key, aumid, s, st, now, force))
            except Exception as e:
                k = "sess" + type(e).__name__ + str(e)
                if k != self._last_err:
                    self._last_err = k
                    log.exception("session error")
        for k in list(self.state):
            if k not in new_map:
                del self.state[k]          # کش کاور سشن‌های بسته‌شده پاک شود
        self.sessions = new_map
        self._sync_hooks(new_map)
        if result != self._last:
            self._last = result
            self.updated.emit(result)

    # --- دستورها -----------------------------------------------------------------
    def command(self, key, action, arg=None):
        if self.manager is None:
            return

        async def run():
            s = self.sessions.get(key)
            st = self.state.get(key)
            if s is None:
                return
            try:
                if action == "toggle":
                    await s.try_toggle_play_pause_async()
                elif action == "next":
                    await s.try_skip_next_async()
                elif action == "prev":
                    await s.try_skip_previous_async()
                elif action == "seek":
                    start = st.start if st else 0.0
                    if st:
                        st.clock.seek(float(arg))
                    await s.try_change_playback_position_async(int((float(arg) + start) * 10_000_000))
            except Exception:
                log.exception("command error: %s", action)
            self._poke(True)

        asyncio.run_coroutine_threadsafe(run(), self.loop)


# ----------------------------------------------------------------------------
# تنظیمات، مانیتور، فول‌اسکرین
# ----------------------------------------------------------------------------
class Gate:
    """وضعیت مشترک بین پنجره‌ها."""
    fullscreen = False


def pick_screen(settings):
    name = str(settings.value("screen_name", "") or "")
    for s in QGuiApplication.screens():
        if s.name() == name:
            return s
    return QGuiApplication.primaryScreen()


def fullscreen_active() -> bool:
    try:
        st = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(st)) == 0:
            return st.value in (2, 3, 4)      # BUSY / D3D_FULL_SCREEN / PRESENTATION_MODE
    except Exception:
        pass
    return False


def system_uses_light_theme() -> bool:
    """تم تسک‌بار ویندوز روشن است؟ (برای رنگ متن لیریک روی تسک‌بار)"""
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return int(winreg.QueryValueEx(k, "SystemUsesLightTheme")[0]) == 1
    except Exception:
        return False


def to_bool(v, default=True):
    if v is None or v == "":
        return default
    return str(v).lower() not in ("false", "0", "no")


# ----------------------------------------------------------------------------
# UI
# ----------------------------------------------------------------------------
QSS = """
#strip { background:rgba(32,32,32,238); border:1px solid rgba(255,255,255,28); border-radius:27px; }
QPushButton#ctl2, QPushButton#play2 {
    font-family:"Segoe Fluent Icons","Segoe MDL2 Assets";
    border:none;
}
QPushButton#ctl2 { font-size:15px; color:#ffffff; background:transparent; border-radius:20px; }
QPushButton#ctl2:hover { background:rgba(255,255,255,36); }
QPushButton#ctl2:disabled { color:rgba(255,255,255,70); }
QPushButton#play2 { font-size:17px; color:#000000; background:#ffffff; border-radius:22px; }
QPushButton#play2:hover { background:rgba(255,255,255,215); }
QPushButton#lyr_tog { font-family:"Segoe UI Symbol","Segoe UI"; font-size:16px; color:#ffffff;
    background:transparent; border:none; border-radius:15px; }
QPushButton#lyr_tog:hover { background:rgba(255,255,255,36); }
QPushButton#lyr_tog[off="true"] { color:rgba(255,255,255,110); }
QPushButton#lyr_tog:disabled { color:rgba(255,255,255,70); }

#info { background:transparent; border:1px solid rgba(255,255,255,28); border-radius:14px; }
#cover { background:rgba(255,255,255,22); border-radius:10px; color:rgba(255,255,255,150); font-size:40px; }
#app { color:rgba(255,255,255,180); font-size:12px; }
#title { color:#ffffff; font-size:18px; font-weight:600; }
#artist { color:rgba(255,255,255,210); font-size:14px; }
#time { color:rgba(255,255,255,180); font-size:11px; }
"""

LYR_QSS = """
#lyr_close { color:rgba(255,255,255,180); background:transparent; border:none; border-radius:13px; font-size:12px; }
#lyr_close:hover { background:rgba(255,255,255,64); }
#lyr_text { color:#ffffff; background:transparent; }
"""


def make_btn(glyph, name, size, cb):
    b = QPushButton(glyph)
    b.setObjectName(name)
    b.setFixedSize(size, size)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    b.clicked.connect(cb)
    return b


class LyricToggle(QPushButton):
    """♪ ؛ با کلیک، لیریک «همین آهنگ» قطع/وصل می‌شود. در حالت قطع، خط مورب روی آن می‌افتد."""
    TIP_ON = "قطع لیریک همین آهنگ (برای آهنگ بعدی خودکار فعال می‌شود)"
    TIP_OFF = "لیریک این آهنگ قطع است — کلیک برای وصل کردن دوباره"

    def __init__(self, cb):
        super().__init__("\u266A")
        self.setObjectName("lyr_tog")
        self.setFixedSize(36, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(self.TIP_ON)
        self._off = False
        self.clicked.connect(cb)

    def set_off(self, off: bool):
        self._off = bool(off)
        self.setProperty("off", self._off)
        self.setToolTip(self.TIP_OFF if self._off else self.TIP_ON)
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self._off:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(255, 255, 255, 210), 2))
            p.drawLine(11, self.height() - 8, self.width() - 11, 8)


class Elided(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(0)

    def set_full(self, text):
        if text == self._full:
            return
        self._full = text
        self._upd()

    def resizeEvent(self, e):
        self._upd()
        super().resizeEvent(e)

    def _upd(self):
        self.setText(self.fontMetrics().elidedText(self._full, Qt.ElideRight, max(10, self.width())))


def rounded_pixmap(pm: QPixmap, size: int, radius: int = 10) -> QPixmap:
    pm = pm.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x, y = (pm.width() - size) // 2, (pm.height() - size) // 2
    pm = pm.copy(x, y, size, size)
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(0, 0, size, size, radius, radius)
    p.setClipPath(path)
    p.drawPixmap(0, 0, pm)
    p.end()
    return out


class SeekSlider(QSlider):
    """نوار زمان مینیمال: خط باریک، و فقط روی هاور/درگ کمی ضخیم‌تر + نقطهٔ سفید."""
    seek = Signal(int)
    PAD = 6

    def __init__(self):
        super().__init__(Qt.Horizontal)
        self.dragging = False
        self._hover = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(18)

    def _val(self, e):
        w = max(1, self.width() - 2 * self.PAD)
        f = min(1.0, max(0.0, (e.position().x() - self.PAD) / w))
        return int(round(self.minimum() + f * (self.maximum() - self.minimum())))

    def enterEvent(self, e):
        self._hover = True
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        self.update()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.isEnabled():
            self.dragging = True
            self.setValue(self._val(e))

    def mouseMoveEvent(self, e):
        if self.dragging:
            self.setValue(self._val(e))

    def mouseReleaseEvent(self, e):
        if self.dragging:
            self.dragging = False
            self.seek.emit(self.value())
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isEnabled()
        active = on and (self._hover or self.dragging)
        w, h = self.width(), self.height()
        th = 6 if active else 4
        y = (h - th) / 2
        x0, x1 = self.PAD, w - self.PAD
        rng = max(1, self.maximum() - self.minimum())
        frac = (self.value() - self.minimum()) / rng
        fx = x0 + (x1 - x0) * frac
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 70 if on else 40))
        p.drawRoundedRect(QRectF(x0, y, x1 - x0, th), th / 2, th / 2)
        if fx - x0 >= 1:
            p.setBrush(QColor(255, 255, 255, 255 if on else 110))
            p.drawRoundedRect(QRectF(x0, y, fx - x0, th), th / 2, th / 2)
        if active:
            p.setBrush(QColor(255, 255, 255))
            p.drawEllipse(QRectF(fx - 6, h / 2 - 6, 12, 12))
        p.end()


class InfoCard(QFrame):
    """کارت با پس‌زمینهٔ تار و تیرهٔ خودِ کاور."""

    def __init__(self):
        super().__init__()
        self.setObjectName("info")
        self.bg = None

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        p.setClipPath(path)
        if self.bg is not None:
            p.drawPixmap(self.rect(), self.bg)
            p.fillPath(path, QColor(0, 0, 0, 160))
        else:
            p.fillPath(path, QColor(32, 32, 32, 240))
        p.end()
        super().paintEvent(e)


class InfoPopup(QWidget):
    """پاپ‌آپ اطلاعات آهنگ؛ با نوار زمانِ قابل کلیک/درگ برای seek."""

    def __init__(self, backend: MediaBackend, settings: QSettings):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(QSS)
        self.setFixedSize(INFO_W + 2 * INFO_SH, INFO_H + 2 * INFO_SH)

        self.dur = 0.0
        self._clock = (0.0, time.monotonic(), 1.0, False)
        self._hold_until = 0.0
        self._thumb = None
        self.backend = backend
        self._settings = settings
        self.owner = None
        self.key = None

        self.card = InfoCard()
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 150))
        self.card.setGraphicsEffect(shadow)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(INFO_SH, INFO_SH, INFO_SH, INFO_SH)
        outer.addWidget(self.card)

        self.cover = QLabel("♪")
        self.cover.setObjectName("cover")
        self.cover.setFixedSize(COVER, COVER)
        self.cover.setAlignment(Qt.AlignCenter)

        self.app = Elided(); self.app.setObjectName("app")
        self.title = Elided(); self.title.setObjectName("title")
        self.artist = Elided(); self.artist.setObjectName("artist")

        self.cur = QLabel("0:00"); self.cur.setObjectName("time")
        self.total = QLabel("0:00"); self.total.setObjectName("time")
        self.bar = SeekSlider()
        self.bar.setRange(0, 1)
        self.bar.seek.connect(self._on_seek)

        prow = QHBoxLayout()
        prow.setSpacing(8)
        prow.setContentsMargins(0, 0, 0, 0)
        prow.addWidget(self.cur)
        prow.addWidget(self.bar, 1)
        prow.addWidget(self.total)

        col = QVBoxLayout()
        col.setSpacing(0)
        col.setContentsMargins(0, 0, 0, 0)
        col.addWidget(self.app)
        col.addWidget(self.title)
        col.addWidget(self.artist)
        col.addStretch()
        col.addLayout(prow)

        row = QHBoxLayout(self.card)
        row.setContentsMargins(14, 14, 14, 14)
        row.setSpacing(14)
        row.addWidget(self.cover, 0, Qt.AlignTop)
        row.addLayout(col, 1)

        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(140)

        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    def _est(self):
        return clock_pos(self._clock, self.dur)

    def apply(self, d):
        self.key = d["key"]
        self.app.set_full(d["app"])
        self.title.set_full(d["title"] or "—")
        self.artist.set_full(d["artist"])

        self.dur = d["dur"]
        if time.monotonic() >= self._hold_until:       # بعد از seek دستی چند لحظه صبر کن
            self._clock = d["clock"]
        self.total.setText(fmt_time(self.dur) if self.dur > 0 else "--:--")
        self.bar.setMaximum(max(1, int(self.dur)))
        self.bar.setEnabled(d["can_seek"] and self.dur > 0)

        data = d["thumb"]
        if data is not self._thumb and data != self._thumb:
            self._thumb = data
            pm = QPixmap()
            if data and pm.loadFromData(data):
                self.cover.setText("")
                self.cover.setPixmap(rounded_pixmap(pm, COVER))
                self.card.bg = pm.scaled(16, 16, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            else:
                self.cover.setPixmap(QPixmap())
                self.cover.setText("♪")
                self.card.bg = None
            self.card.update()
        self.tick()

    def tick(self):
        if not self.isVisible():
            return
        if self.bar.dragging:
            self.cur.setText(fmt_time(self.bar.value()))
            return
        est = self._est()
        self.cur.setText(fmt_time(est))
        self.bar.setValue(int(est))

    def _on_seek(self, value):
        _, _, rate, playing = self._clock
        self._clock = (float(value), time.monotonic(), rate, playing)
        self._hold_until = time.monotonic() + 0.8
        if self.key:
            self.backend.command(self.key, "seek", float(value))
        if self.owner:
            self.owner.schedule_hide()

    def enterEvent(self, e):
        if self.owner:
            self.owner.keep_open()
        super().enterEvent(e)

    def leaveEvent(self, e):
        if self.owner:
            self.owner.schedule_hide()
        super().leaveEvent(e)

    def show_for(self, strip):
        g = pick_screen(self._settings).availableGeometry()
        root_left = strip.x() + STRIP_SH
        cy = strip.y() + strip.height() // 2
        x = root_left - 2 - self.width()
        y = cy - self.height() // 2
        y = min(max(y, g.top() - INFO_SH), g.bottom() + 1 - self.height() + INFO_SH)
        self.move(x, y)
        self.tick()
        self.fade.stop()
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(1.0)
        self.fade.start()

    def hide_popup(self):
        self.fade.stop()
        self.hide()


EXT_FILES = {
    'manifest.json': r'''{
  "manifest_version": 3,
  "name": "Media Flyout - Spotify queue bridge",
  "version": "1.0.0",
  "description": "Sends the Spotify web player queue to the local Media Flyout app (127.0.0.1 only) and lets you pick a track from it.",
  "host_permissions": ["http://127.0.0.1/*"],
  "background": { "service_worker": "background.js" },
  "content_scripts": [
    { "matches": ["https://open.spotify.com/*"], "js": ["config.js", "content.js"], "run_at": "document_idle" }
  ]
}
''',
    'background.js': r'''// Media Flyout - Spotify queue bridge (service worker): relays page snapshots to the local app.
importScripts("config.js");

const BASE = "http://127.0.0.1:" + MF_CONFIG.port;

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || msg.type !== "tick") return false;
  const payload = Object.assign({}, msg.payload, { tab: sender && sender.tab ? sender.tab.id : 0 });
  fetch(BASE + "/state", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-MF-Secret": MF_CONFIG.secret },
    body: JSON.stringify(payload),
  })
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status))))
    .then((j) => sendResponse({ ok: true, commands: j.commands || [] }))
    .catch((e) => sendResponse({ ok: false, error: String(e) }));
  return true;   // async response
});
''',
    'content.js': r'''// Media Flyout - Spotify queue bridge (content script, runs on open.spotify.com)
(() => {
  "use strict";
  if (window.__mfBridgeLoaded) return;
  window.__mfBridgeLoaded = true;

  const TICK_MS = 1000;
  const pending = [];                 // results of executed commands, reported on the next tick
  let busy = false, dead = false, lastHash = "", lastOpen = 0;

  const T = (s) => String(s == null ? "" : s).replace(/\s+/g, " ").trim();
  const uniq = (a) => Array.from(new Set(a));
  const QUEUE_SCOPE = 'aside, [data-testid*="queue" i], [aria-label*="queue" i], [data-testid*="NPV" i]';

  const HEAD_RE = /^(Now playing|Next in queue|Next from|Next up|Playing next)/i;
  const NOISE_RE = /^(E|Explicit|\d{1,2}:\d{2}(:\d{2})?|Play .*|Add to .*|More .*)$/i;

  function leafLines(el) {
    const out = [];
    const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = w.nextNode())) {
      const t = T(n.nodeValue);
      if (t && !NOISE_RE.test(t) && !(n.parentElement && n.parentElement.closest("button"))) out.push(t);
    }
    return out;
  }

  function findHeads() {
    return Array.from(document.querySelectorAll("h1, h2, h3, h4, span, div, p")).filter(
      (e) => e.children.length === 0 && T(e.textContent).length < 120 && HEAD_RE.test(T(e.textContent)));
  }

  function genericRows() {
    let region = null;
    for (const h of findHeads()) {
      let a = h;
      while (a && a !== document.body && a.querySelectorAll("img").length < 3) a = a.parentElement;
      if (a && a !== document.body) { region = a; break; }
    }
    if (!region) return [];
    const rows = [];
    region.querySelectorAll("img").forEach((img) => {
      let r = img;
      while (r.parentElement && r.parentElement !== region.parentElement) {
        const sibs = Array.from(r.parentElement.children).filter((c) => c.querySelector("img"));
        if (sibs.length >= 3) break;
        r = r.parentElement;
      }
      if (rows.indexOf(r) >= 0) return;
      const lines = leafLines(r);
      if (lines.length < 1 || lines.length > 6) return;
      if (lines.some((l) => HEAD_RE.test(l))) return;
      rows.push(r);
    });
    return rows;
  }

  function queueButton() {
    return document.querySelector('[data-testid="control-button-queue"]')
      || document.querySelector('button[aria-label="Queue" i]')
      || Array.from(document.querySelectorAll("button[aria-label]"))
           .find((b) => /queue/i.test(b.getAttribute("aria-label") || ""))
      || null;
  }

  function rowOf(a) {
    return a.closest('[data-testid="tracklist-row"], [role="row"], [role="listitem"], li')
      || (a.parentElement && a.parentElement.parentElement) || a;
  }

  function queueRows() {
    const sel = '[data-testid="tracklist-row"]';
    let rows = Array.from(document.querySelectorAll(sel)).filter((r) => r.closest(QUEUE_SCOPE));
    if (!rows.length && location.pathname.indexOf("/queue") === 0) {
      rows = Array.from(document.querySelectorAll(sel));
    }
    if (!rows.length) {
      const q = QUEUE_SCOPE.split(",").map((s) => s.trim() + ' a[href*="/track/"]').join(",");
      rows = uniq(Array.from(document.querySelectorAll(q)).map(rowOf));
    }
    rows = rows.filter((r) => r.querySelector('a[href*="/track/"]'));
    return rows.length ? rows : genericRows();       // آخرین راه: تشخیص ساختاری بدون نام‌های داخلی
  }

  function queueIsOpen() {
    return queueRows().length > 0 || findHeads().length > 0;
  }

  function parseRow(row) {
    const tl = row.querySelector('a[href*="/track/"]');
    const m = tl ? (tl.getAttribute("href") || "").match(/\/track\/([A-Za-z0-9]+)/) : null;
    const artists = Array.from(row.querySelectorAll('a[href*="/artist/"]')).map((a) => T(a.textContent)).filter(Boolean);
    let title = tl ? T(tl.textContent) : "";
    if (!title) {
      const lines = leafLines(row);
      title = lines[0] || "";
      if (!artists.length && lines.length > 1) artists.push(T(lines.slice(1).join(" ")).replace(/\s+,/g, ","));
    }
    return { id: m ? m[1] : "", title: title, artist: uniq(artists).join(", ") };
  }

  function nowPlaying() {
    let title = "", artist = "";
    try {
      const md = navigator.mediaSession && navigator.mediaSession.metadata;
      if (md) { title = T(md.title); artist = T(md.artist); }
    } catch (e) { /* ignore */ }
    if (!title) {
      const t = document.querySelector('[data-testid="context-item-link"]');
      if (t) title = T(t.textContent);
    }
    if (!artist) {
      const a = document.querySelector('[data-testid="context-item-info-artist"]');
      if (a) artist = T(a.textContent);
    }
    const pp = document.querySelector('[data-testid="control-button-playpause"]');
    const label = pp ? (pp.getAttribute("aria-label") || "") : "";
    return { title: title, artist: artist, playing: /^pause/i.test(label) };
  }

  function contextLabel() {
    try {
      const aside = document.querySelector("aside");
      if (!aside) return "";
      const el = Array.from(aside.querySelectorAll("span, div, h2, h3, p, a")).find(
        (e) => e.children.length <= 2 && /^Next from/i.test(T(e.textContent)) && T(e.textContent).length < 120);
      return el ? T(el.textContent) : "";
    } catch (e) { return ""; }
  }

  function snapshot() {
    const np = nowPlaying();
    const items = queueRows().slice(0, 80).map(parseRow).filter((it) => it.title);
    return {
      v: 1, path: location.pathname, playing: np.playing,
      now: { title: np.title, artist: np.artist },
      queue_open: queueIsOpen(), can_open: !!queueButton(),
      context: contextLabel(), items: items,
    };
  }

  function activate(row) {
    const r = row.getBoundingClientRect();
    const o = { bubbles: true, cancelable: true, composed: true, view: window, button: 0,
                clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
    ["pointerover", "mouseover", "pointerenter", "mouseenter", "pointermove", "mousemove"]
      .forEach((t) => row.dispatchEvent(new MouseEvent(t, o)));
    const btn = row.querySelector('button[aria-label^="Play" i]');
    if (btn) { btn.click(); return "play-button"; }
    ["mousedown", "mouseup", "click", "mousedown", "mouseup", "click"].forEach((t, i) =>
      row.dispatchEvent(new MouseEvent(t, Object.assign({ detail: i < 3 ? 1 : 2 }, o))));
    row.dispatchEvent(new MouseEvent("dblclick", Object.assign({ detail: 2 }, o)));
    return "dblclick";
  }

  function sameItem(it, want) {
    if (want.id) return it.id === want.id;
    return !!want.title && it.title === want.title && it.artist === want.artist;
  }

  function clean(el, max) {
    const c = el.cloneNode(true);
    c.querySelectorAll("*").forEach((n) => {
      n.removeAttribute("style");
      ["src", "srcset", "data-src"].forEach((a) => n.removeAttribute(a));
      const cls = n.getAttribute("class");
      if (cls && cls.length > 60) n.setAttribute("class", cls.slice(0, 60) + "...");
    });
    c.querySelectorAll("svg").forEach((x) => { x.innerHTML = ""; });
    return c.outerHTML.slice(0, max);
  }

  function regionOfHeads() {
    for (const h of findHeads()) {
      let a = h;
      while (a && a !== document.body && a.querySelectorAll("img").length < 3) a = a.parentElement;
      if (a && a !== document.body) return a;
    }
    return null;
  }

  function diagnose() {
    const counts = {};
    document.querySelectorAll("[data-testid]").forEach((e) => {
      const k = e.getAttribute("data-testid");
      counts[k] = (counts[k] || 0) + 1;
    });
    const interesting = Object.keys(counts)
      .filter((k) => /queue|tracklist|npv|now-?playing|playlist|row|context|control-button/i.test(k))
      .sort().slice(0, 80).map((k) => k + " x" + counts[k]);
    const asides = Array.from(document.querySelectorAll("aside")).map((a) => ({
      label: a.getAttribute("aria-label"), testid: a.getAttribute("data-testid"),
      rows: a.querySelectorAll('[data-testid="tracklist-row"]').length,
      trackLinks: a.querySelectorAll('a[href*="/track/"]').length }));
    const qb = queueButton();
    const rows = queueRows();
    return {
      url: location.pathname, interesting: interesting, asides: asides,
      queueButton: qb ? { testid: qb.getAttribute("data-testid"), label: qb.getAttribute("aria-label"),
                          pressed: qb.getAttribute("aria-pressed"), active: qb.getAttribute("data-active") } : null,
      rowCount: rows.length,
      genericRowCount: genericRows().length,
      headings: findHeads().slice(0, 6).map((h) => T(h.textContent)),
      firstRowHtml: rows[0] ? clean(rows[0], 3500) : "",
      regionHtml: (function () { const r = regionOfHeads(); return r ? clean(r, 14000) : ""; })(),
      snapshot: snapshot(),
    };
  }

  function run(cmd) {
    const res = { cid: cmd.cid, type: cmd.type, ok: false, info: "" };
    try {
      if (cmd.type === "open_queue") {
        if (queueIsOpen()) { res.ok = true; res.info = "already open"; return res; }
        if (Date.now() - lastOpen < 2500) { res.ok = true; res.info = "just clicked"; return res; }
        const b = queueButton();
        if (!b) { res.info = "queue button not found"; return res; }
        lastOpen = Date.now();
        b.click(); res.ok = true; res.info = "clicked queue button"; return res;
      }
      if (cmd.type === "play") {
        const rows = queueRows();
        const want = cmd.track || {};
        let row = rows[cmd.index];
        if (!(row && sameItem(parseRow(row), want))) row = rows.find((r) => sameItem(parseRow(r), want));
        if (!row) { res.info = "row not found (list changed)"; return res; }
        res.info = activate(row); res.ok = true; return res;
      }
      if (cmd.type === "diagnose") { res.ok = true; res.report = diagnose(); return res; }
      res.info = "unknown command";
    } catch (e) { res.info = "error: " + e; }
    return res;
  }

  async function tick() {
    if (busy || dead) return;
    busy = true;
    try {
      const snap = snapshot();
      lastHash = JSON.stringify(snap);
      const resp = await chrome.runtime.sendMessage({ type: "tick", payload: { snap: snap, results: pending.splice(0) } });
      if (resp && resp.ok && Array.isArray(resp.commands) && resp.commands.length) {
        for (const c of resp.commands) pending.push(run(c));
        setTimeout(tick, 350);       // report the outcome / the new state quickly
      }
    } catch (e) {
      if (/context invalidated/i.test(String(e))) dead = true;   // the extension was reloaded
    } finally { busy = false; }
  }

  setInterval(tick, TICK_MS);
  let timer = 0;
  new MutationObserver(() => {
    if (timer || dead) return;
    timer = setTimeout(() => {
      timer = 0;
      try { if (JSON.stringify(snapshot()) !== lastHash) tick(); } catch (e) { /* ignore */ }
    }, 400);
  }).observe(document.documentElement, { childList: true, subtree: true });
  tick();
})();
''',
}


# ----------------------------------------------------------------------------
# پل افزونهٔ کروم ↔ برنامه (صف اسپاتیفای وب‌پلیر)
# ----------------------------------------------------------------------------
class SpotifyBridge(QObject):
    """سرور HTTP محلی (فقط 127.0.0.1) که افزونهٔ کروم به آن snapshot صفحهٔ اسپاتیفای را می‌فرستد
    و دستورها (پخش فلان ردیف، باز کردن صف، عیب‌یابی) را از آن می‌گیرد."""
    state_changed = Signal()
    notice = Signal(str)
    setup_requested = Signal()
    _result = Signal(object)

    def __init__(self, settings: QSettings):
        super().__init__()
        self._s = settings
        self._lock = threading.Lock()
        self._server = None
        self._cmds = []
        self._seq = 0
        self._tabs = {}
        self.active_tab = None
        self.snap = None
        self._sig = ""
        self.last_seen = 0.0
        self._was_connected = False
        try:
            self.port = int(settings.value("bridge_port", BRIDGE_PORT))
        except (TypeError, ValueError):
            self.port = BRIDGE_PORT
        sec = str(settings.value("bridge_secret", "") or "")
        if len(sec) < 20:
            sec = secrets.token_urlsafe(24)
            settings.setValue("bridge_secret", sec)
        self.secret = sec
        self._result.connect(self._on_result)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._check_conn)
        self._timer.start()

    # --- وضعیت ----------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return to_bool(self._s.value("queue_bridge", "false"), False)

    def running(self) -> bool:
        return self._server is not None

    def connected(self) -> bool:
        return self._server is not None and (time.time() - self.last_seen) < 4.0

    def _check_conn(self):
        c = self.connected()
        if c != self._was_connected:
            self._was_connected = c
            if not c:
                self.snap, self._sig = None, ""
            self.state_changed.emit()

    # --- سرور -------------------------------------------------------------------
    def start(self) -> bool:
        if self._server is not None:
            return True
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", self.port), self._make_handler())
        except OSError as e:
            log.info("bridge: cannot listen on 127.0.0.1:%s (%s)", self.port, e)
            return False
        srv.daemon_threads = True
        self._server = srv
        threading.Thread(target=srv.serve_forever, name="mf-bridge", daemon=True).start()
        log.info("bridge: listening on 127.0.0.1:%s", self.port)
        return True

    def stop(self):
        srv, self._server = self._server, None
        if srv is not None:
            def _close():
                try:
                    srv.shutdown()
                    srv.server_close()
                except Exception:
                    pass
            threading.Thread(target=_close, daemon=True).start()
        self.snap, self._sig, self.last_seen = None, "", 0.0
        self.state_changed.emit()

    def set_enabled(self, on: bool) -> bool:
        self._s.setValue("queue_bridge", "true" if on else "false")
        if on:
            return self.start()
        self.stop()
        return True

    def setup(self) -> str:
        """روشن کردن پل + ساخت پوشهٔ افزونه (با پورت و رمز همین نصب)."""
        self.set_enabled(True)
        return self.export_extension()

    def export_extension(self) -> str:
        d = os.path.join(DATA_DIR, "chrome_extension")
        os.makedirs(d, exist_ok=True)
        files = dict(EXT_FILES)
        files["config.js"] = "const MF_CONFIG = " + json.dumps({"port": self.port, "secret": self.secret}) + ";\n"
        for name, text in files.items():
            with open(os.path.join(d, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        return d

    def _make_handler(self):
        bridge = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _cors(self):
                origin = self.headers.get("Origin") or ""
                if origin.startswith("chrome-extension://"):
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Access-Control-Allow-Headers", "Content-Type, X-MF-Secret")
                    self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")

            def _send(self, code, obj):
                body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self._cors()
                self.end_headers()
                self.wfile.write(body)

            def _host_ok(self):
                host = (self.headers.get("Host") or "").lower()
                return host in (f"127.0.0.1:{bridge.port}", f"localhost:{bridge.port}")

            def _authorized(self):
                if not self._host_ok():
                    return False
                origin = self.headers.get("Origin")
                if origin and not origin.startswith("chrome-extension://"):
                    return False                     # صفحهٔ وب معمولی نمی‌تواند حرف بزند
                got = (self.headers.get("X-MF-Secret") or "").encode("utf-8")
                return hmac.compare_digest(got, bridge.secret.encode("utf-8"))

            def do_OPTIONS(self):
                self.send_response(204 if self._host_ok() else 403)
                self.send_header("Content-Length", "0")
                if self._host_ok():
                    self._cors()
                self.end_headers()

            def do_POST(self):
                if self.path != "/state" or not self._authorized():
                    self._send(403, {"ok": False})
                    return
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > 2_000_000:
                        self._send(413, {"ok": False})
                        return
                    payload = json.loads(self.rfile.read(n).decode("utf-8", "replace"))
                    if not isinstance(payload, dict):
                        raise ValueError("payload")
                except Exception:
                    self._send(400, {"ok": False})
                    return
                self._send(200, {"ok": True, "commands": bridge.on_post(payload)})

            def do_GET(self):
                self._send(403, {"ok": False})

        return H

    # --- ورودی از افزونه (thread سرور) -----------------------------------------------
    def on_post(self, payload):
        now = time.time()
        tab = payload.get("tab", 0)
        snap = payload.get("snap")
        snap = snap if isinstance(snap, dict) else {}
        changed = False
        with self._lock:
            self.last_seen = now
            self._tabs[tab] = (now, bool(snap.get("playing")))
            self._tabs = {k: v for k, v in self._tabs.items() if now - v[0] < 10}
            playing = [k for k, v in self._tabs.items() if v[1]]
            if self.active_tab not in self._tabs:
                self.active_tab = None
            if playing and self.active_tab not in playing:
                self.active_tab = max(playing, key=lambda k: self._tabs[k][0])
            elif self.active_tab is None and self._tabs:
                self.active_tab = max(self._tabs, key=lambda k: self._tabs[k][0])
            cmds = []
            if tab == self.active_tab:
                sig = json.dumps(snap, sort_keys=True, ensure_ascii=False)
                if sig != self._sig:
                    self._sig, self.snap, changed = sig, snap, True
                if self._cmds:
                    cmds, self._cmds = self._cmds, []
        for r in payload.get("results") or []:
            if isinstance(r, dict):
                self._result.emit(r)
        if changed:
            self.state_changed.emit()
        return cmds

    def send(self, ctype, **kw):
        with self._lock:
            self._seq += 1
            self._cmds = [c for c in self._cmds if c["type"] != ctype]
            self._cmds.append(dict(kw, cid=self._seq, type=ctype))
            return self._seq

    def _on_result(self, r):
        """(thread اصلی) نتیجهٔ اجرای دستور در صفحه."""
        if r.get("type") == "diagnose" and r.get("report"):
            path = os.path.join(DATA_DIR, "queue_debug.json")
            try:
                os.makedirs(DATA_DIR, exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(r["report"], f, ensure_ascii=False, indent=1)
                self.notice.emit("گزارش عیب‌یابی ذخیره شد: " + path)
            except OSError as e:
                self.notice.emit(f"ذخیرهٔ گزارش ناموفق: {e}")
        elif not r.get("ok"):
            log.info("bridge: command %s failed: %s", r.get("type"), r.get("info"))
            self.notice.emit("اسپاتیفای: " + str(r.get("info") or "دستور اجرا نشد"))


QP_W, QP_SH = 340, 12
QP_QSS = """
#qp_root { background:rgba(28,28,28,246); border:1px solid rgba(255,255,255,34); border-radius:14px; }
#qp_title { color:#ffffff; font-size:14px; font-weight:600; }
#qp_ctx { color:rgba(255,255,255,150); font-size:11px; }
#qp_status { color:rgba(255,255,255,190); font-size:12px; }
QListWidget#qp_list { background:transparent; border:none; outline:none; color:#ffffff; font-size:13px; }
QListWidget#qp_list::item { padding:7px 8px; border-radius:8px; }
QListWidget#qp_list::item:hover { background:rgba(255,255,255,30); }
QListWidget#qp_list::item:selected { background:rgba(255,255,255,30); color:#ffffff; }
QPushButton#qp_btn { color:#000000; background:#ffffff; border:none; border-radius:10px;
                     padding:7px 12px; font-size:12px; }
QPushButton#qp_btn:hover { background:rgba(255,255,255,215); }
"""


class QueuePanel(QWidget):
    """لیست «بعدی در صف» اسپاتیفای (از افزونهٔ کروم)؛ کلیک روی هر ردیف = پخش همان آهنگ."""

    def __init__(self, bridge: SpotifyBridge, settings: QSettings):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(QP_QSS)
        self.setLayoutDirection(Qt.RightToLeft)
        self.bridge, self._settings = bridge, settings
        self._hidden_at = 0.0
        self._sig = None
        self._mode = None
        self._asked_open = 0.0
        self._items = []
        self._cur_idx = -1
        self.setFixedWidth(QP_W + 2 * QP_SH)

        root = QFrame()
        root.setObjectName("qp_root")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(26)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 150))
        root.setGraphicsEffect(shadow)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(QP_SH, QP_SH, QP_SH, QP_SH)
        outer.addWidget(root)

        lay = QVBoxLayout(root)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)
        self.title = QLabel("صف پخش اسپاتیفای")
        self.title.setObjectName("qp_title")
        self.ctx = QLabel("")
        self.ctx.setObjectName("qp_ctx")
        self.ctx.setWordWrap(True)
        self.list = QListWidget()
        self.list.setObjectName("qp_list")
        self.list.setLayoutDirection(Qt.LeftToRight)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.setFocusPolicy(Qt.NoFocus)
        self.status = QLabel("")
        self.status.setObjectName("qp_status")
        self.status.setWordWrap(True)
        self.btn = QPushButton("")
        self.btn.setObjectName("qp_btn")
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setFocusPolicy(Qt.NoFocus)
        self.btn.clicked.connect(self._on_btn)
        self.btn.hide()
        for w in (self.title, self.ctx, self.list, self.status, self.btn):
            lay.addWidget(w)
        lay.setStretchFactor(self.list, 1)

        self.list.itemClicked.connect(self._picked)
        bridge.state_changed.connect(self.refresh)
        bridge.notice.connect(self._on_notice)

    # --- نمایش ----------------------------------------------------------------------
    def toggle_for(self, strip):
        if self.isVisible():
            self.hide()
            return
        if time.monotonic() - self._hidden_at < 0.3:
            return                                   # همان کلیکی که پاپ‌آپ را بست
        g = pick_screen(self._settings).availableGeometry()
        h = max(280, min(560, int(g.height() * 0.7)))
        self.setFixedHeight(h + 2 * QP_SH)
        x = strip.x() + STRIP_SH - self.width() + QP_SH - 6
        y = strip.y() + strip.height() // 2 - self.height() // 2
        y = min(max(y, g.top()), g.bottom() + 1 - self.height())
        x = max(x, g.left())
        self.move(x, y)
        self._sig = None
        self._asked_open = 0.0
        self._fill()
        self.show()
        self.raise_()

    def hideEvent(self, e):
        self._hidden_at = time.monotonic()
        super().hideEvent(e)

    def refresh(self):
        if self.isVisible():
            self._fill()

    def _fill(self):
        b = self.bridge
        snap = b.snap if b.connected() else None
        mode, msg, items, now_title, ctx = None, "", [], "", ""
        if not b.enabled or not b.running():
            mode, msg = "setup", "برای نمایش صف، یک افزونهٔ کوچک کروم لازم است (فقط یک‌بار نصب)."
        elif snap is None:
            mode, msg = "setup", ("افزونه وصل نیست. صفحهٔ open.spotify.com را در کروم باز کن یا Refresh بزن.\n"
                                  "اگر هنوز نصبش نکرده‌ای، دکمهٔ پایین را بزن.")
        elif not snap.get("queue_open"):
            mode = "open" if snap.get("can_open") else None
            msg = ("صف در اسپاتیفای باز نیست." if snap.get("can_open")
                   else "دکمهٔ Queue در صفحهٔ اسپاتیفای پیدا نشد.")
        else:
            items = [i for i in (snap.get("items") or []) if isinstance(i, dict)]
            now = snap.get("now") or {}
            now_title = (now.get("title") or "").strip()
            ctx = snap.get("context") or ""
            if not items:
                msg = ("صف باز است ولی آهنگ‌ها شناسایی نشدند.\n"
                       "از منوی tray گزینهٔ «عیب‌یابی صف اسپاتیفای» را بزن و گزارش را بفرست.")
            elif not (items[0].get("title") or "").strip() == now_title and now_title:
                ctx = ("در حال پخش: " + now_title + ((" — " + now["artist"]) if now.get("artist") else "")
                       + ("\n" + ctx if ctx else ""))
        sig = (mode, msg, ctx, now_title, tuple((i.get("id"), i.get("title"), i.get("artist")) for i in items))
        if sig == self._sig:
            return
        self._sig = sig
        self._mode, self._items = mode, items
        self._cur_idx = 0 if items and now_title and (items[0].get("title") or "").strip() == now_title else -1

        sb = self.list.verticalScrollBar().value()
        self.list.clear()
        for i, it in enumerate(items):
            cur = (i == self._cur_idx)
            text = ("▶  " if cur else "") + str(it.get("title") or "") + "\n" + str(it.get("artist") or "")
            li = QListWidgetItem(text)
            li.setData(Qt.UserRole, i)
            if cur:
                f = QFont(li.font())
                f.setBold(True)
                li.setFont(f)
                li.setForeground(QColor("#1ed760"))
            self.list.addItem(li)
        self.list.verticalScrollBar().setValue(sb)
        self.ctx.setText(ctx)
        self.ctx.setVisible(bool(ctx))
        self.list.setVisible(bool(items))
        self.status.setText(msg if msg else f"{len(items)} آهنگ — برای پخش، روی آهنگ کلیک کن")
        self.btn.setVisible(mode is not None)
        if mode == "setup":
            self.btn.setText("راه‌اندازی افزونهٔ کروم…")
        elif mode == "open":
            self.btn.setText("باز کردن صف در اسپاتیفای")
            if time.monotonic() - self._asked_open > 3.0:
                self._asked_open = time.monotonic()
                self.bridge.send("open_queue")        # صف را خودکار باز می‌کنیم

    def _on_btn(self):
        if self._mode == "setup":
            self.hide()
            self.bridge.setup_requested.emit()
        elif self._mode == "open":
            self.bridge.send("open_queue")

    def _picked(self, li):
        i = li.data(Qt.UserRole)
        if not isinstance(i, int) or i >= len(self._items) or i == self._cur_idx:
            return
        it = self._items[i]
        self.bridge.send("play", index=i, track={"id": it.get("id") or "", "title": it.get("title") or "",
                                                  "artist": it.get("artist") or ""})
        self.status.setText("در حال پخش: " + str(it.get("title") or ""))

    def _on_notice(self, msg):
        if self.isVisible():
            self.status.setText(msg)


class Strip(QWidget):
    """نوار دائمی سمت راست: قبلی / پخش‌توقف / بعدی."""

    def __init__(self, backend: MediaBackend, settings: QSettings, gate: Gate):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(QSS)
        self.setWindowOpacity(0.7)
        self.backend = backend
        self.gate = gate
        self.lyrics = None                 # LyricsController (بعداً وصل می‌شود)
        self.key = None
        self.sel = None                    # (key, ident) سشن انتخاب‌شده
        self.has_info = False
        self.active = False
        self.last_play = time.monotonic()
        self._drag_dy = None
        self._settings = settings
        try:
            self.frac = float(self._settings.value("strip_frac", 0.44))
        except (TypeError, ValueError):
            self.frac = 0.44
        self.pref = to_bool(self._settings.value("strip_enabled", "true"))

        self.popup = InfoPopup(backend, settings)
        self.popup.owner = self
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.setInterval(280)
        self.hide_timer.timeout.connect(self._maybe_hide)

        root = QFrame(); root.setObjectName("strip")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(0, 0, 0, 140))
        root.setGraphicsEffect(shadow)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(STRIP_SH, STRIP_SH, STRIP_SH, STRIP_SH)
        outer.addWidget(root)

        self.b_prev = make_btn("\uE892", "ctl2", 40, lambda: self._cmd("prev"))
        self.b_play = make_btn("\uE768", "play2", 44, lambda: self._cmd("toggle"))
        self.b_next = make_btn("\uE893", "ctl2", 40, lambda: self._cmd("next"))
        self.b_queue = make_btn("\uE8FD", "ctl2", 36, self._toggle_queue)
        self.b_lyr = LyricToggle(self._toggle_lyrics)
        self.queue_panel = None            # QueuePanel (بعداً وصل می‌شود)

        lay = QVBoxLayout(root)
        lay.setContentsMargins(4, 8, 4, 8)
        lay.setSpacing(4)
        for b in (self.b_prev, self.b_play, self.b_next, self.b_queue, self.b_lyr):
            lay.addWidget(b, 0, Qt.AlignHCenter)

        self.setFixedSize(44 + 8 + 2 + 2 * STRIP_SH,
                          40 + 44 + 40 + 36 + 30 + 16 + 16 + 2 + 2 * STRIP_SH)
        backend.updated.connect(self.on_update)

    def _cmd(self, action):
        if self.key:
            self.backend.command(self.key, action)

    def _toggle_lyrics(self):
        if self.lyrics:
            self.lyrics.toggle_skip()

    def _toggle_queue(self):
        if self.queue_panel:
            self.popup.hide_popup()
            self.queue_panel.toggle_for(self)

    def set_lyrics_off(self, off: bool):
        self.b_lyr.set_off(off)

    # --- نمایش ---------------------------------------------------------------
    def set_pref(self, on: bool):
        self.pref = bool(on)
        self._settings.setValue("strip_enabled", "true" if on else "false")
        self.refresh_visibility()

    def refresh_visibility(self):
        want = self.pref and self.has_info and self.active and not self.gate.fullscreen
        if want:
            if not self.isVisible():
                self.place()
                self.show()
        else:
            self.popup.hide_popup()
            if self.isVisible():
                self.hide()

    def place(self):
        g = pick_screen(self._settings).availableGeometry()
        x = g.right() + 1 - self.width() + STRIP_SH - 6
        y = g.top() + int(g.height() * self.frac) - self.height() // 2
        y = min(max(y, g.top() - STRIP_SH), g.bottom() + 1 - self.height() + STRIP_SH)
        self.move(x, y)

    def _choose(self, items, playing):
        """انتخاب سشن: ابتدا همان آهنگ/اسلات قبلی (پایدار در برابر جابه‌جایی ترتیب)."""
        sticky = None
        if self.sel:
            key, ident = self.sel
            sticky = (next((d for d in items if d["ident"] == ident), None)
                      or next((d for d in items if d["key"] == key and d["aumid"] == ident[0]), None))
        if sticky and sticky["playing"]:
            return sticky
        if playing:
            return playing[0]
        return sticky or items[0]

    def on_update(self, items):
        now = time.monotonic()
        if not items:
            self.key = self.sel = None
            self.has_info = self.active = False
            self.popup.hide_popup()
            self.hide()
            if self.lyrics:
                self.lyrics.update(None)
            return
        playing = [d for d in items if d["playing"]]
        if playing:
            self.last_play = now
        cur = self._choose(items, playing)
        self.key = cur["key"]
        self.sel = (cur["key"], cur["ident"])
        self.has_info = True
        self.active = bool(playing) or (now - self.last_play) < IDLE_HIDE_SEC

        self.b_play.setText("\uE769" if cur["playing"] else "\uE768")
        self.b_prev.setEnabled(cur["can_prev"])
        self.b_next.setEnabled(cur["can_next"])
        self.b_lyr.setEnabled(bool(cur["title"]) and not (self.lyrics and self.lyrics.is_long(cur)))
        self.popup.apply(cur)
        if self.lyrics:
            self.lyrics.update(cur if self.active else None)
        if self._drag_dy is None and self.isVisible():
            self.place()
        self.refresh_visibility()

    # --- هاور ------------------------------------------------------------
    def keep_open(self):
        self.hide_timer.stop()
        self.setWindowOpacity(1.0)

    def schedule_hide(self):
        self.hide_timer.start()

    def _maybe_hide(self):
        if self.underMouse() or self.popup.underMouse() or self.popup.bar.dragging:
            return
        self.popup.hide_popup()
        self.setWindowOpacity(0.7)

    def enterEvent(self, e):
        self.keep_open()
        if (self.has_info and self._drag_dy is None and self.isVisible()
                and not (self.queue_panel and self.queue_panel.isVisible())):
            self.popup.show_for(self)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.schedule_hide()
        super().leaveEvent(e)

    # --- جابه‌جایی عمودی (کشیدن روی فضای خالی نوار) -----------------------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_dy = int(e.globalPosition().y()) - self.y()
            self.popup.hide_popup()

    def mouseMoveEvent(self, e):
        if self._drag_dy is not None:
            g = pick_screen(self._settings).availableGeometry()
            y = int(e.globalPosition().y()) - self._drag_dy
            y = min(max(y, g.top() - STRIP_SH), g.bottom() + 1 - self.height() + STRIP_SH)
            self.move(self.x(), y)

    def mouseReleaseEvent(self, e):
        if self._drag_dy is not None:
            self._drag_dy = None
            g = pick_screen(self._settings).availableGeometry()
            self.frac = (self.y() + self.height() / 2 - g.top()) / max(1, g.height())
            self._settings.setValue("strip_frac", self.frac)


# ----------------------------------------------------------------------------
# نوار لیریک
# ----------------------------------------------------------------------------
class LyricsBar(QWidget):
    BAR_W = 560
    BAR_H = 52
    ML, MR = 18, 42
    TB_LEFT = 14          # فاصله از لبهٔ چپ صفحه در حالت تسک‌بار
    TB_PAD = 6            # حاشیهٔ داخلی متن در حالت تسک‌بار

    closed_by_user = Signal()
    lrc_dropped = Signal(str)
    wheel_step = Signal(int)
    refetch_requested = Signal()
    remove_custom_requested = Signal()
    manual_search_requested = Signal()

    def __init__(self, settings: QSettings, gate: Gate):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAcceptDrops(True)
        self.setCursor(Qt.SizeAllCursor)
        self.setStyleSheet(LYR_QSS)
        self.setToolTip("بکش = جابه‌جایی  ·  چرخ ماوس = تنظیم تأخیر  ·  فایل .lrc را رها کن = لیریک سفارشی")
        self._s = settings
        self.gate = gate
        self.pref = to_bool(settings.value("lyrics_enabled", "true"))
        self.active = False
        self._drag = None
        self._cur = ("♪", 0.55)
        self._toast_on = False
        self.taskbar = to_bool(settings.value("lyr_taskbar", "true"))
        try:
            self._reserve = int(settings.value("lyr_tb_reserve", 300) or 300)
        except (TypeError, ValueError):
            self._reserve = 300
        self._tb_active = False
        self._tb_color = ""

        self._font = QFont()
        self._font.setFamilies(["Vazirmatn", "Segoe UI Variable Display", "Segoe UI", "Tahoma"])
        self._font.setWeight(QFont.Weight.DemiBold)
        self._font.setPixelSize(20)

        self.resize(self.BAR_W, self.BAR_H)

        self.label = QLabel(self)
        self.label.setObjectName("lyr_text")
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setWordWrap(True)
        self.label.setFont(self._font)
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._fx = QGraphicsOpacityEffect(self.label)
        self.label.setGraphicsEffect(self._fx)

        self.btn = QPushButton("✕", self)
        self.btn.setObjectName("lyr_close")
        self.btn.setFixedSize(26, 26)
        self.btn.setCursor(Qt.PointingHandCursor)
        self.btn.setFocusPolicy(Qt.NoFocus)
        self.btn.setToolTip("بستن")
        self.btn.clicked.connect(self._close_clicked)

        self._anim = QParallelAnimationGroup(self)
        self._a_op = QPropertyAnimation(self._fx, b"opacity", self)
        self._a_pos = QPropertyAnimation(self.label, b"pos", self)
        for a in (self._a_op, self._a_pos):
            a.setDuration(260)
            a.setEasingCurve(QEasingCurve.OutCubic)
            self._anim.addAnimation(a)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self._end_toast)

        self._tb_timer = QTimer(self)
        self._tb_timer.setInterval(1500)
        self._tb_timer.timeout.connect(self._tick_tb)
        self._tb_timer.start()

        self._apply_mode()

    # --- حالت تسک‌بار ---------------------------------------------------------
    def _tb_geom(self):
        """مستطیل جای لیریک روی تسک‌بار (سمت چپِ خالی)؛ None اگر تسک‌بار افقی دیده نشود."""
        scr = pick_screen(self._s)
        g, a = scr.geometry(), scr.availableGeometry()
        top_h = a.top() - g.top()
        bot_h = g.bottom() - a.bottom()
        if top_h >= 24 and top_h >= bot_h:
            ty, th = g.top(), top_h
        elif bot_h >= 24:
            ty, th = a.bottom() + 1, bot_h
        else:
            return None                      # تسک‌بار عمودی یا مخفی
        left = g.left() + self.TB_LEFT
        right = g.center().x() - self._reserve
        if right - left < 160:
            return None
        h = max(24, th - 10)
        return QRect(left, ty + (th - h) // 2, right - left, h)

    def _apply_mode(self):
        r = self._tb_geom() if self.taskbar else None
        tb = r is not None
        self._tb_active = tb
        was_visible = self.isVisible()
        if bool(self.windowFlags() & Qt.WindowTransparentForInput) != tb:
            self.setWindowFlag(Qt.WindowTransparentForInput, tb)   # کلیک از روی لیریک رد شود
        self.setAcceptDrops(not tb)
        self.setCursor(Qt.ArrowCursor if tb else Qt.SizeAllCursor)
        self.btn.setVisible(not tb)
        self.label.setWordWrap(not tb)
        if tb:
            self._tb_color = "#1b1b1b" if system_uses_light_theme() else "#ffffff"
            self.label.setStyleSheet(f"color:{self._tb_color}; background:transparent;")
            self.label.setAlignment(Qt.AlignLeft | Qt.AlignAbsolute | Qt.AlignVCenter)
            self.setGeometry(r)
        else:
            self._tb_color = ""
            self.label.setStyleSheet("")
            self.label.setAlignment(Qt.AlignCenter)
            self.resize(self.BAR_W, self.BAR_H)
            self._load_position()
        self._layout_inner()
        if was_visible and not self.isVisible():
            self.show()
        self._render(*self._cur)

    def _raise_topmost(self):
        """تسک‌بار بعد از کلیک بالاتر می‌آید؛ لیریک را دوباره روی آن می‌آوریم."""
        try:
            ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(int(self.winId())),
                                              ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0013)
        except Exception:
            pass

    def _tick_tb(self):
        if not self.isVisible():
            return
        r = self._tb_geom() if self.taskbar else None
        if (r is not None) != self._tb_active:
            self._apply_mode()
            return
        if self._tb_active:
            if r != self.geometry():
                self.setGeometry(r)
                self._render(*self._cur)
            color = "#1b1b1b" if system_uses_light_theme() else "#ffffff"
            if color != self._tb_color:
                self._tb_color = color
                self.label.setStyleSheet(f"color:{color}; background:transparent;")
            self._raise_topmost()

    def set_taskbar(self, on: bool):
        self.taskbar = bool(on)
        self._s.setValue("lyr_taskbar", "true" if on else "false")
        self._apply_mode()

    def adjust_reserve(self, step: int):
        """step منفی = لیریک عریض‌تر (فضای بیشتری از چپِ تسک‌بار)."""
        self._reserve = max(120, min(900, self._reserve + step))
        self._s.setValue("lyr_tb_reserve", self._reserve)
        self._apply_mode()
        self.toast(f"عرض لیریک روی تسک‌بار: {self.width()}px")

    # --- موقعیت ---------------------------------------------------------------
    def default_pos(self):
        g = pick_screen(self._s).availableGeometry()
        return QPoint(g.right() + 1 - self.width() - 16, g.bottom() + 1 - self.height() - 16)

    def _load_position(self):
        p = None
        raw = str(self._s.value("lyr_pos", "") or "")
        try:
            x, y = [int(v) for v in raw.split(",")]
            c = QPoint(x + self.width() // 2, y + self.height() // 2)
            if any(s.availableGeometry().contains(c) for s in QGuiApplication.screens()):
                p = QPoint(x, y)
        except Exception:
            p = None
        self.move(p or self.default_pos())

    def reset_position(self):
        self.move(self.default_pos())
        self._s.setValue("lyr_pos", f"{self.x()},{self.y()}")

    def _clamp(self):
        if self._tb_active:
            return
        scr = QGuiApplication.screenAt(self.frameGeometry().center()) or pick_screen(self._s)
        g = scr.availableGeometry()
        x = min(max(self.x(), g.left()), max(g.left(), g.right() + 1 - self.width()))
        y = min(max(self.y(), g.top()), max(g.top(), g.bottom() + 1 - self.height()))
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    # --- نمایش ---------------------------------------------------------------
    def set_pref(self, on: bool):
        self.pref = bool(on)
        self._s.setValue("lyrics_enabled", "true" if on else "false")
        self.refresh_visibility()

    def set_active(self, on: bool):
        if on != self.active:
            self.active = on
            self.refresh_visibility()

    def refresh_visibility(self):
        want = self.pref and self.active and not self.gate.fullscreen
        if want and not self.isVisible():
            self._apply_mode()
            self._clamp()
            self.show()
            if self._tb_active:
                self._raise_topmost()
        elif not want and self.isVisible():
            self.hide()

    def _close_clicked(self):
        self.set_pref(False)
        self.closed_by_user.emit()

    # --- متن ------------------------------------------------------------------
    def set_line(self, text, opacity=1.0):
        self._cur = (text, opacity)
        if not self._toast_on:
            self._render(text, opacity)

    def toast(self, msg, ms=1500):
        self._toast_on = True
        self._render(msg, 0.95)
        self._toast_timer.start(ms)

    def _end_toast(self):
        self._toast_on = False
        self._render(*self._cur)

    def _render_tb(self, text, opacity):
        """یک خط، بدون پس‌زمینه، هم‌ارتفاع تسک‌بار؛ فونت کوچک می‌شود و در نهایت «…»."""
        pad = self.TB_PAD
        avail = max(40, self.width() - 2 * pad)
        self.label.setLayoutDirection(Qt.RightToLeft if is_rtl_text(text) else Qt.LeftToRight)
        font = QFont(self._font)
        size = 12
        for s in range(18, 11, -1):
            font.setPixelSize(s)
            if QFontMetrics(font).horizontalAdvance(text) <= avail:
                size = s
                break
        font.setPixelSize(size)
        self.label.setFont(font)
        self.label.setText(QFontMetrics(font).elidedText(text, Qt.ElideRight, avail))
        h = self.height()
        self.label.setGeometry(pad, 0, avail, h)
        self._anim.stop()
        if self.isVisible():
            self._a_op.setStartValue(0.0)
            self._a_op.setEndValue(opacity)
            self._a_pos.setStartValue(QPoint(pad, 6))
            self._a_pos.setEndValue(QPoint(pad, 0))
            self._anim.start()
        else:
            self._fx.setOpacity(opacity)

    def _render(self, text, opacity):
        if self._tb_active:
            self._render_tb(text, opacity)
            return
        avail = self.width() - self.ML - self.MR
        self.label.setLayoutDirection(Qt.RightToLeft if is_rtl_text(text) else Qt.LeftToRight)
        font = QFont(self._font)
        size = 15
        for s in range(20, 14, -1):                   # کوچک‌کردن تا جا شود
            font.setPixelSize(s)
            if QFontMetrics(font).horizontalAdvance(text) <= avail:
                size = s
                break
        font.setPixelSize(size)
        self.label.setFont(font)
        self.label.setText(text)
        h = max(24, self.label.heightForWidth(avail))   # اگر باز هم جا نشد: دو/سه خطی
        new_h = max(self.BAR_H, min(120, h + 22))
        if new_h != self.height():
            dh = new_h - self.height()
            self.resize(self.width(), new_h)
            self.move(self.x(), self.y() - dh // 2)
            self._clamp()
            self._layout_inner()
        y = (self.height() - h) // 2
        self.label.setGeometry(self.ML, y, avail, h)

        self._anim.stop()
        if self.isVisible():
            self._a_op.setStartValue(0.0)
            self._a_op.setEndValue(opacity)
            self._a_pos.setStartValue(QPoint(self.ML, y + 8))
            self._a_pos.setEndValue(QPoint(self.ML, y))
            self._anim.start()
        else:
            self._fx.setOpacity(opacity)

    def _layout_inner(self):
        self.btn.move(self.width() - self.btn.width() - 10, (self.height() - self.btn.height()) // 2)

    def resizeEvent(self, e):
        self._layout_inner()
        super().resizeEvent(e)

    def paintEvent(self, e):
        if self._tb_active:
            return                      # روی تسک‌بار پس‌زمینه نمی‌خواهیم
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(255, 255, 255, 38), 1))
        p.setBrush(QColor(16, 18, 22, 230))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
        p.end()

    # --- ماوس / drag & drop -------------------------------------------------------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self._clamp()
            self._s.setValue("lyr_pos", f"{self.x()},{self.y()}")

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if d:
            self.wheel_step.emit(50 if d > 0 else -50)
        e.accept()

    def contextMenuEvent(self, e):
        m = QMenu(self)
        m.addAction("جستجوی دستی لیریک…").triggered.connect(self.manual_search_requested.emit)
        m.addAction("دریافت دوبارهٔ لیریک از اینترنت").triggered.connect(self.refetch_requested.emit)
        m.addAction("حذف لیریک سفارشی این آهنگ").triggered.connect(self.remove_custom_requested.emit)
        m.exec(e.globalPos())

    @staticmethod
    def _lrc_urls(mime):
        if not mime.hasUrls():
            return []
        return [u.toLocalFile() for u in mime.urls()
                if u.isLocalFile() and u.toLocalFile().lower().endswith((".lrc", ".txt"))]

    def dragEnterEvent(self, e):
        if self._lrc_urls(e.mimeData()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = self._lrc_urls(e.mimeData())
        if not paths:
            return
        try:
            with open(paths[0], "rb") as f:
                text = decode_text(f.read())
            self.lrc_dropped.emit(text)
            e.acceptProposedAction()
        except Exception:
            log.exception("drop read failed")
            self.toast("خواندن فایل ناموفق بود")


class SearchBridge(QObject):
    found = Signal(int, object, object)     # req, کاندیدها, kindها
    lrc = Signal(int, object, object)       # req, کاندید, متن


class LyricsSearchDialog(QDialog):
    """جستجوی دستی: نتایج LRCLIB و NetEase را نشان می‌دهد؛ انتخاب کاربر برگردانده می‌شود."""
    picked = Signal(str)

    def __init__(self, service: "LyricsService", query: str, dur: float):
        super().__init__(None)
        self.service, self.dur = service, dur
        self.req = 0
        self.cands = []
        self.bridge = SearchBridge()
        self.bridge.found.connect(self._on_found)
        self.bridge.lrc.connect(self._on_lrc)

        self.setWindowTitle("جستجوی دستی لیریک")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.resize(600, 440)

        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        self.edit = QLineEdit(query)
        self.edit.setPlaceholderText("نام خواننده و آهنگ (مثلاً: Coldplay Yellow)")
        self.edit.returnPressed.connect(self.search)
        btn = QPushButton("جستجو")
        btn.clicked.connect(self.search)
        row.addWidget(self.edit, 1)
        row.addWidget(btn)
        lay.addLayout(row)

        self.lst = QListWidget()
        self.lst.setLayoutDirection(Qt.LeftToRight)
        self.lst.itemDoubleClicked.connect(lambda _i: self.use())
        lay.addWidget(self.lst, 1)

        self.status = QLabel("")
        lay.addWidget(self.status)

        row2 = QHBoxLayout()
        self.btn_use = QPushButton("استفاده از این لیریک")
        self.btn_use.clicked.connect(self.use)
        btn_close = QPushButton("بستن")
        btn_close.clicked.connect(self.close)
        row2.addWidget(self.btn_use)
        row2.addWidget(btn_close)
        lay.addLayout(row2)

        QTimer.singleShot(0, self.search)

    def _emit(self, sig, *args):
        try:
            sig.emit(*args)
        except RuntimeError:            # دیالوگ بسته و حذف شده
            pass

    def search(self):
        q = self.edit.text().strip()
        if not q:
            return
        self.req += 1
        req = self.req
        self.lst.clear()
        self.cands = []
        self.status.setText("در حال جستجو…")

        def job():
            try:
                cands, kinds = self.service.search_candidates(q)
            except Exception:
                log.exception("manual search failed")
                cands, kinds = [], ("server", "server")
            self._emit(self.bridge.found, req, cands, kinds)

        self.service.pool_manual.submit(job)

    def _on_found(self, req, cands, kinds):
        if req != self.req:
            return
        dur = self.dur

        def key(c):
            d = c["duration"]
            diff = abs(d - dur) if (dur > 0 and d > 0) else 1e6
            return (diff, 0 if c["source"] == "LRCLIB" else 1)

        self.cands = sorted(cands, key=key)
        self.lst.clear()
        for c in self.cands:
            d = c["duration"]
            t = fmt_time(d) if d > 0 else "?:??"
            delta = ""
            if dur > 0 and d > 0:
                diff = abs(d - dur)
                delta = f"   {'✓' if diff <= MAX_DUR_DIFF else '✗'} Δ{diff:.0f}s"
            self.lst.addItem(QListWidgetItem(
                f"{c['title']}  —  {c['artist']}   [{t}]{delta}   · {c['source']}"))
        if self.cands:
            self.lst.setCurrentRow(0)
            self.status.setText(f"{len(self.cands)} نتیجه — ✓ یعنی مدت آهنگ با پخش فعلی می‌خواند")
        elif all(k in ("network", "server") for k in kinds):
            self.status.setText("اتصال به سرورها برقرار نشد (VPN؟)")
        else:
            self.status.setText("نتیجه‌ای با لیریک زمان‌دار پیدا نشد؛ عبارت جستجو را تغییر دهید")

    def use(self):
        row = self.lst.currentRow()
        if row < 0 or row >= len(self.cands):
            self.status.setText("ابتدا یک مورد را انتخاب کنید")
            return
        cand = self.cands[row]
        self.req += 1
        req = self.req
        self.btn_use.setEnabled(False)
        self.status.setText("در حال دریافت لیریک…")

        def job():
            try:
                text = self.service.fetch_candidate_lrc(cand)
            except Exception:
                log.exception("fetch candidate lrc failed")
                text = ""
            self._emit(self.bridge.lrc, req, cand, text)

        self.service.pool_manual.submit(job)

    def _on_lrc(self, req, cand, text):
        if req != self.req:
            return
        if text and len(parse_lrc(text)) >= 2:
            self.picked.emit(text)
            self.close()
        else:
            self.btn_use.setEnabled(True)
            self.status.setText("این مورد لیریک زمان‌دار ندارد؛ مورد دیگری را امتحان کنید")


class LyricsController(QObject):
    """منطق لیریک: تشخیص آهنگ جدید، دریافت، و انتخاب خط فعلی با ساعت anchor."""
    lead_changed = Signal(int)
    skip_changed = Signal(bool)      # لیریک «آهنگ فعلی» دستی قطع/وصل شد

    MSG_IDLE = "♪"
    MSG_LOADING = "…"
    MSG_INSTR = "♪  بدون کلام  ♪"
    MSG_NOTFOUND = "لیریک همزمان پیدا نشد"
    MSG_NETWORK = "اتصال به سرور لیریک برقرار نشد (VPN؟)"
    MSG_SERVER = "سرور لیریک پاسخ نمی‌دهد"

    def __init__(self, bar: LyricsBar, service: LyricsService, settings: QSettings):
        super().__init__()
        self.bar, self.service, self._s = bar, service, settings
        self.cur = None
        self.ident = None
        self.times, self.texts = [], []
        self.shown = -2
        self.req_id = 0
        self.cancel = None
        self.state = "idle"
        self._force = False
        self._retries = 0
        self._dur_waits = 0
        self._fetched_dur = 0.0
        self._dur_refetched = False
        self._dlg = None
        self._skip_ident = None             # آهنگی که کاربر لیریکش را قطع کرده
        try:
            self.max_song_sec = max(60, int(float(settings.value("max_song_min", MAX_SONG_MIN))) * 60)
        except (TypeError, ValueError):
            self.max_song_sec = MAX_SONG_MIN * 60
        try:
            self.lead_ms = int(settings.value("lead_ms", DEFAULT_LEAD_MS))
        except (TypeError, ValueError):
            self.lead_ms = DEFAULT_LEAD_MS

        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(40)
        self.tick_timer.timeout.connect(self.tick)
        self.tick_timer.start()
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self._start_fetch)
        self.retry = QTimer(self)
        self.retry.setSingleShot(True)
        self.retry.timeout.connect(self._retry_fetch)

        service.bridge.done.connect(self._on_done)
        bar.lrc_dropped.connect(self.save_custom)
        bar.wheel_step.connect(self.adjust_lead)
        bar.refetch_requested.connect(self.refetch)
        bar.remove_custom_requested.connect(self.remove_custom)
        bar.manual_search_requested.connect(self.manual_search)

    # --- ورودی از Strip -----------------------------------------------------------
    def is_long(self, cur) -> bool:
        """بیشتر از حد مجاز (پیش‌فرض ۲۰ دقیقه) = آهنگ نیست (فیلم/پادکست/…)."""
        try:
            return bool(cur) and float(cur.get("dur") or 0) > self.max_song_sec
        except (TypeError, ValueError):
            return False

    def _clear_skip(self):
        if self._skip_ident is not None:
            self._skip_ident = None
            self.skip_changed.emit(False)

    def _enter_toolong(self):
        self._cancel()
        self.times, self.texts, self.shown = [], [], -2
        self.state = "toolong"
        self.bar.set_active(False)

    def update(self, cur):
        self.cur = cur
        if cur is None:
            if self.ident is not None:
                self.ident = None
                self._cancel()
                self.times, self.texts, self.shown, self.state = [], [], -2, "idle"
            self._clear_skip()
            self.bar.set_active(False)
            return
        long_now = self.is_long(cur)
        self.bar.set_active(not long_now)
        if cur["ident"] != self.ident:
            self.ident = cur["ident"]
            if self._skip_ident is not None and self._skip_ident != self.ident:
                self._clear_skip()                  # آهنگ بعدی: دوباره دنبال لیریک می‌گردیم
            self._begin_track()
        elif long_now and self.state != "toolong":
            self._enter_toolong()                   # مدت آهنگ دیرتر معلوم شد و طولانی بود
        elif (self.state == "notfound" and self._fetched_dur <= 0 and cur["dur"] > 0
              and not self._dur_refetched):
            self._dur_refetched = True             # مدت آهنگ دیرتر معلوم شد → یک بار دوباره
            self._start_fetch()

    def _cancel(self):
        self.debounce.stop()
        self.retry.stop()
        if self.cancel is not None:
            self.cancel.set()
            self.cancel = None
        self.req_id += 1

    def _begin_track(self):
        self._cancel()
        self.times, self.texts, self.shown = [], [], -2
        self._force = False
        self._retries = 0
        self._dur_waits = 0
        self._dur_refetched = False
        self._fetched_dur = 0.0
        if not (self.cur and self.cur["title"]):
            self.state = "idle"
            self.bar.set_line(self.MSG_IDLE, 0.55)
            return
        if self.is_long(self.cur):
            self._enter_toolong()
            return
        if self._skip_ident is not None and self._skip_ident == self.ident:
            self.state = "skipped"
            self.bar.set_line(self.MSG_IDLE, 0.55)
            return
        self.state = "loading"
        self.bar.set_line(self.MSG_LOADING, 0.55)
        self.debounce.start(450)           # عنوان/خواننده/مدت فرصت کنند پایدار شوند

    def _meta(self):
        c = self.cur
        return {"title": c["title"], "artist": c["artist"], "album": c["album"],
                "dur": c["dur"], "aumid": c["aumid"]}

    def _start_fetch(self):
        c = self.cur
        if not c or not c["title"] or self.is_long(c):
            return
        if self._skip_ident is not None and self._skip_ident == self.ident:
            return
        if c["dur"] <= 0 and self._dur_waits < 3:
            self._dur_waits += 1
            self.debounce.start(500)
            return
        if self.cancel is not None:
            self.cancel.set()
        self.cancel = threading.Event()
        self.req_id += 1
        self._fetched_dur = c["dur"]
        self.state = "loading"
        self.service.submit(self.req_id, self.cancel, self._meta(), self._force)
        self._force = False

    def _retry_fetch(self):
        if self.state in ("network", "server") and self.cur:
            self._start_fetch()

    def _on_done(self, req_id, res):
        if req_id != self.req_id or self.cur is None:
            return
        if res.lines:
            self.times = [t for t, _ in res.lines]
            self.texts = [x for _, x in res.lines]
            self.shown = -2
            self.state = "ready"
            self.tick()
            return
        self.times, self.texts, self.shown = [], [], -2
        if res.instrumental:
            self.state = "instrumental"
            self.bar.set_line(self.MSG_INSTR, 0.55)
        elif res.error == ERR_NETWORK:
            self._fail("network", self.MSG_NETWORK)
        elif res.error == ERR_SERVER:
            self._fail("server", self.MSG_SERVER)
        else:
            self.state = "notfound"
            self.bar.set_line(self.MSG_NOTFOUND, 0.55)

    def _fail(self, state, msg):
        self.state = state
        self.bar.set_line(msg, 0.55)
        if self._retries < 4:
            self._retries += 1
            self.retry.start(15000)

    # --- هر ۴۰ms: خط فعلی ------------------------------------------------------------
    def tick(self):
        c = self.cur
        if c is None or not self.times:
            return
        pos = clock_pos(c["clock"], c["dur"]) + self.lead_ms / 1000.0
        i = bisect.bisect_right(self.times, pos) - 1
        if i == self.shown:
            return
        self.shown = i
        text = self.texts[i] if i >= 0 else ""
        self.bar.set_line(text if text.strip() else "♪", 1.0)

    # --- عملیات کاربر ------------------------------------------------------------------
    def toggle_skip(self):
        """قطع/وصل لیریک فقط برای همین آهنگ؛ با عوض شدن آهنگ خودکار از بین می‌رود."""
        c = self.cur
        if not c or not c["title"] or self.is_long(c):
            self.bar.toast("آهنگی برای قطع لیریک در حال پخش نیست")
            return
        if self._skip_ident is not None and self._skip_ident == self.ident:
            self._clear_skip()
            self.bar.toast("لیریک این آهنگ دوباره فعال شد")
            self._begin_track()
            return
        self._cancel()
        self._skip_ident = self.ident
        self.times, self.texts, self.shown = [], [], -2
        self.state = "skipped"
        self.bar.set_line(self.MSG_IDLE, 0.55)
        self.skip_changed.emit(True)
        self.bar.toast("لیریک این آهنگ قطع شد (آهنگ بعدی دوباره فعال است)")

    def adjust_lead(self, step):
        self.lead_ms = max(-2000, min(3000, self.lead_ms + step))
        self._s.setValue("lead_ms", self.lead_ms)
        self.shown = -2
        self.bar.toast(f"تأخیر/تقدم لیریک: {self.lead_ms:+d}ms")
        self.lead_changed.emit(self.lead_ms)

    def reset_lead(self):
        self.adjust_lead(DEFAULT_LEAD_MS - self.lead_ms)

    def save_custom(self, text):
        if not self.cur or not self.cur["title"]:
            self.bar.toast("آهنگی در حال پخش نیست")
            return
        if self.service.save_custom(self._meta(), text):
            self.bar.toast("لیریک سفارشی ذخیره شد")
            self._clear_skip()
            self._retries, self._force = 0, False
            self._start_fetch()
        else:
            self.bar.toast("فایل .lrc زمان‌بندی (مثل [00:12.30]) ندارد")

    def remove_custom(self):
        if self.cur and self.service.delete_custom(self._meta()):
            self.bar.toast("لیریک سفارشی حذف شد")
            self._start_fetch()
        else:
            self.bar.toast("لیریک سفارشی‌ای وجود ندارد")

    def manual_search(self):
        c = self.cur
        if not c or not c["title"]:
            self.bar.toast("آهنگی در حال پخش نیست")
            return
        ct, ca = clean_meta(c["title"], c["artist"], c["album"], c["aumid"])
        meta, ident = self._meta(), self.ident      # برای همین آهنگ ذخیره شود، حتی اگر آهنگ عوض شد

        def on_pick(text):
            if not self.service.save_custom(meta, text):
                self.bar.toast("ذخیرهٔ لیریک ناموفق بود")
                return
            if self.ident == ident:
                self._clear_skip()
                self._retries, self._force = 0, False
                self._start_fetch()
                self.bar.toast("لیریک انتخابی ذخیره شد")
            else:
                self.bar.toast("لیریک برای آهنگ قبلی ذخیره شد")

        if self._dlg is not None:
            try:
                self._dlg.close()
            except Exception:
                pass
        dlg = LyricsSearchDialog(self.service, f"{ca} {ct}".strip(), float(c.get("dur") or 0))
        dlg.picked.connect(on_pick)
        self._dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def refetch(self):
        if not self.cur or not self.cur["title"] or self.is_long(self.cur):
            return
        self._clear_skip()
        self.times, self.texts, self.shown = [], [], -2
        self.bar.set_line(self.MSG_LOADING, 0.55)
        self._retries, self._force = 0, True
        self._start_fetch()


# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def make_icon() -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#60cdff"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)
    p.setFont(QFont("Segoe UI Symbol", 30, QFont.Bold))
    p.setPen(QColor("#000000"))
    p.drawText(pm.rect(), Qt.AlignCenter, "♪")
    p.end()
    return QIcon(pm)


def autostart_cmd() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        exe = exe[:-10] + "pythonw.exe"
    return f'"{exe}" "{os.path.abspath(__file__)}"'


def is_autostart() -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, RUN_NAME)
            return True
    except OSError:
        return False


def set_autostart(on: bool):
    if winreg is None:
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, autostart_cmd())
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        log.exception("autostart error")


def send_toggle_to_existing() -> bool:
    s = QLocalSocket()
    s.connectToServer(SERVER_NAME)
    if s.waitForConnected(300):
        s.write(b"toggle")
        s.waitForBytesWritten(300)
        s.disconnectFromServer()
        return True
    return False


def main():
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    # اگر نسخه‌ای از قبل اجراست، فقط نوار را نشان/پنهان کن
    if send_toggle_to_existing():
        return
    setup_logging()

    settings = QSettings("Sobhan", "MediaFlyout")
    gate = Gate()
    gate.fullscreen = False
    hide_fs = to_bool(settings.value("hide_fullscreen", "true"))

    backend = MediaBackend()
    strip = Strip(backend, settings, gate)
    service = LyricsService()
    service.settings = settings
    bar = LyricsBar(settings, gate)
    lyrics = LyricsController(bar, service, settings)
    strip.lyrics = lyrics
    lyrics.skip_changed.connect(strip.set_lyrics_off)

    tray = QSystemTrayIcon(make_icon(), app)
    tray.setToolTip("Media Flyout")

    menu = QMenu()
    act_strip = QAction("نمایش نوار کنترل", menu)
    act_strip.setCheckable(True)
    act_strip.setChecked(strip.pref)
    act_strip.toggled.connect(strip.set_pref)

    act_lyrics = QAction("نمایش لیریک", menu)
    act_lyrics.setCheckable(True)
    act_lyrics.setChecked(bar.pref)
    act_lyrics.toggled.connect(bar.set_pref)
    bar.closed_by_user.connect(lambda: act_lyrics.setChecked(False))

    act_tb = QAction("نمایش لیریک روی تسک‌بار", menu)
    act_tb.setCheckable(True)
    act_tb.setChecked(bar.taskbar)
    act_tb.toggled.connect(bar.set_taskbar)
    act_wider = QAction("لیریک تسک‌بار: عریض‌تر", menu)
    act_wider.triggered.connect(lambda: bar.adjust_reserve(-20))
    act_narrow = QAction("لیریک تسک‌بار: باریک‌تر", menu)
    act_narrow.triggered.connect(lambda: bar.adjust_reserve(20))
    act_early = QAction("لیریک ۵۰ms زودتر", menu)
    act_early.triggered.connect(lambda: lyrics.adjust_lead(50))
    act_late = QAction("لیریک ۵۰ms دیرتر", menu)
    act_late.triggered.connect(lambda: lyrics.adjust_lead(-50))

    act_fs = QAction("پنهان شدن در حالت فول‌اسکرین", menu)
    act_fs.setCheckable(True)
    act_fs.setChecked(hide_fs)

    def on_fs_pref(on):
        nonlocal hide_fs
        hide_fs = bool(on)
        settings.setValue("hide_fullscreen", "true" if on else "false")
        check_fullscreen()

    act_fs.toggled.connect(on_fs_pref)

    act_sp = QAction("لیریک از اسپاتیفای (آخرین راه)", menu)
    act_sp.setCheckable(True)
    act_sp.setChecked(to_bool(settings.value(SPOTIFY_KEY_ENABLED, "true")))
    act_sp.toggled.connect(lambda on: settings.setValue(SPOTIFY_KEY_ENABLED, "true" if on else "false"))

    def set_sp_cookie():
        dlg = QInputDialog()
        dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        dlg.setWindowTitle("کوکی اسپاتیفای")
        dlg.setLabelText("مقدار کوکی sp_dc را بچسبان.\n"
                         "(مرورگر ← open.spotify.com ← F12 ← Application ← Cookies ← sp_dc)\n"
                         "برای حذف کوکی، خالی بگذار و تأیید کن.")
        dlg.setTextEchoMode(QLineEdit.EchoMode.Password)
        dlg.resize(460, 160)
        if not dlg.exec():
            return
        value = clean_sp_dc(dlg.textValue())
        if store_sp_dc(settings, value):
            service.reset_spotify()
            tray.showMessage("Media Flyout", "کوکی اسپاتیفای ذخیره شد (رمزنگاری‌شده با حساب ویندوز)." if value
                             else "کوکی اسپاتیفای حذف شد.")
        else:
            tray.showMessage("Media Flyout", "ذخیرهٔ کوکی ناموفق بود؛ لاگ را ببین.")

    act_sp_br = QAction("اسپاتیفای: امتحان برای همهٔ تب‌های مرورگر", menu)
    act_sp_br.setCheckable(True)
    act_sp_br.setChecked(to_bool(settings.value(SPOTIFY_KEY_BROWSER, "false"), False))
    act_sp_br.toggled.connect(lambda on: settings.setValue(SPOTIFY_KEY_BROWSER, "true" if on else "false"))

    act_sp_cookie = QAction("تنظیم کوکی اسپاتیفای (sp_dc)…", menu)
    act_sp_cookie.triggered.connect(set_sp_cookie)
    act_sp_test = QAction("تست اتصال اسپاتیفای", menu)
    act_sp_test.triggered.connect(service.spotify_selftest)
    service.sp_bridge.done.connect(lambda msg: tray.showMessage("Media Flyout", msg))

    bridge = SpotifyBridge(settings)
    panel = QueuePanel(bridge, settings)
    strip.queue_panel = panel
    if bridge.enabled and not bridge.start():
        log.info("bridge: could not start (port busy?)")

    def do_setup():
        folder = bridge.setup()
        try:
            os.startfile(folder)
        except Exception:
            pass
        box = QMessageBox(QMessageBox.Information, "افزونهٔ کروم برای صف اسپاتیفای",
                          "افزونه ساخته شد و پوشه‌اش باز شد:\n" + folder +
                          "\n\nنصب (فقط یک‌بار):\n"
                          "۱) در کروم برو به  chrome://extensions\n"
                          "۲) کلید Developer mode (بالا سمت راست) را روشن کن\n"
                          "۳) Load unpacked را بزن و همین پوشه را انتخاب کن\n"
                          "۴) صفحهٔ open.spotify.com را Refresh کن\n\n"
                          "بعد، دکمهٔ لیست (☰) روی نوار پلیر را بزن.")
        box.setLayoutDirection(Qt.RightToLeft)
        box.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        box.setAttribute(Qt.WA_DeleteOnClose)
        box.show()
        keep_alive.append(box)

    keep_alive = []
    bridge.setup_requested.connect(do_setup)
    bridge.notice.connect(lambda m: tray.showMessage("Media Flyout", m))

    act_qb = QAction("پل افزونهٔ کروم برای صف اسپاتیفای (سرور محلی 127.0.0.1)", menu)
    act_qb.setCheckable(True)
    act_qb.setChecked(bridge.enabled)
    act_qb.toggled.connect(bridge.set_enabled)
    act_qsetup = QAction("ساخت/به‌روزرسانی افزونهٔ کروم برای صف اسپاتیفای…", menu)
    act_qsetup.triggered.connect(do_setup)

    def diagnose_queue():
        if not bridge.connected():
            tray.showMessage("Media Flyout", "افزونه وصل نیست؛ اول صفحهٔ اسپاتیفای را در کروم باز کن.")
            return
        bridge.send("diagnose")
        tray.showMessage("Media Flyout", "درخواست عیب‌یابی ارسال شد؛ چند ثانیه صبر کن.")

    act_qdiag = QAction("عیب‌یابی صف اسپاتیفای (ذخیرهٔ گزارش)", menu)
    act_qdiag.triggered.connect(diagnose_queue)

    act_manual = QAction("جستجوی دستی لیریک آهنگ فعلی…", menu)
    act_manual.triggered.connect(lyrics.manual_search)
    act_skip = QAction("قطع/وصل لیریک آهنگ فعلی", menu)
    act_skip.triggered.connect(lyrics.toggle_skip)

    act_lead = QAction(f"تأخیر لیریک: {lyrics.lead_ms:+d}ms  (چرخ ماوس روی نوار لیریک)", menu)
    act_lead.setEnabled(False)
    lyrics.lead_changed.connect(
        lambda v: act_lead.setText(f"تأخیر لیریک: {v:+d}ms  (چرخ ماوس روی نوار لیریک)"))
    act_lead_reset = QAction("بازنشانی تأخیر لیریک", menu)
    act_lead_reset.triggered.connect(lyrics.reset_lead)

    def cycle_screen():
        screens = QGuiApplication.screens()
        if len(screens) < 2:
            return
        cur = pick_screen(settings)
        nxt = screens[(screens.index(cur) + 1) % len(screens)] if cur in screens else screens[0]
        settings.setValue("screen_name", nxt.name())
        strip.place()
        bar.reset_position()

    act_screen = QAction("انتقال به مانیتور بعدی", menu)
    act_screen.triggered.connect(cycle_screen)

    act_auto = QAction("اجرا همراه ویندوز", menu)
    act_auto.setCheckable(True)
    act_auto.setChecked(is_autostart())
    act_auto.toggled.connect(set_autostart)

    def open_data():
        try:
            os.startfile(DATA_DIR)          # type: ignore[attr-defined]
        except Exception:
            log.exception("open data dir failed")

    act_log = QAction("باز کردن پوشهٔ لاگ و کش", menu)
    act_log.triggered.connect(open_data)
    act_quit = QAction("خروج", menu)
    act_quit.triggered.connect(app.quit)

    for a in (act_strip, act_lyrics, act_tb, act_wider, act_narrow):
        menu.addAction(a)
    menu.addSeparator()
    for a in (act_manual, act_skip, act_qb, act_qsetup, act_qdiag, act_sp, act_sp_br, act_sp_cookie, act_sp_test, act_lead, act_early, act_late, act_lead_reset):
        menu.addAction(a)
    menu.addSeparator()
    for a in (act_fs, act_screen, act_auto, act_log):
        menu.addAction(a)
    menu.addSeparator()
    menu.addAction(act_quit)
    tray.setContextMenu(menu)
    tray.activated.connect(
        lambda r: act_strip.toggle() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
    tray.show()

    # فول‌اسکرین: هر ثانیه چک می‌شود
    def check_fullscreen():
        fs = hide_fs and fullscreen_active()
        if fs != gate.fullscreen:
            gate.fullscreen = fs
            strip.refresh_visibility()
            bar.refresh_visibility()

    fs_timer = QTimer()
    fs_timer.setInterval(1000)
    fs_timer.timeout.connect(check_fullscreen)
    fs_timer.start()

    server = QLocalServer()
    QLocalServer.removeServer(SERVER_NAME)
    server.listen(SERVER_NAME)

    def on_conn():
        c = server.nextPendingConnection()
        if c is None:
            return

        def read():
            c.readAll()
            act_strip.toggle()
            c.disconnectFromServer()

        c.readyRead.connect(read)

    server.newConnection.connect(on_conn)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
