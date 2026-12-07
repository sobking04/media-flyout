# Media Flyout + Lyrics for Windows 11

**English** | [فارسی](#فارسی)

A small Python desktop app for Windows 11 that combines two things in one:

1. **Media Flyout**: a slim, always-on control strip on the edge of your screen (previous / play-pause / next) with a hover card showing the current track.
2. **Synced Lyrics**: a floating one-line lyrics bar that follows the song in real time, from any media player.

> Built with AI assistance (Claude).

## Features

- Slim always-visible control strip on the right side of the screen: previous, play/pause, next
- Hover over the strip to see a track card: cover art, title, artist, and a clickable/draggable progress bar
- Floating one-line synced lyrics bar that works with any player that reports to Windows media controls
- Lyrics sources: [LRCLIB](https://lrclib.net), with NetEase as a fallback
- Drag the lyrics bar anywhere (position is saved)
- Mouse wheel on the bar adjusts lyrics timing offset (±50 ms steps, saved)
- Drop a `.lrc` file onto the bar to use custom lyrics for that song
- Right-click menu: manual search (pick from results), re-fetch from the internet, remove custom lyrics
- System tray icon: show/hide each part, fullscreen behavior, monitor selection, run at Windows startup, open log

## Requirements

- Windows 11
- Python 3.10+

## Installation

```bash
pip install PySide6 winrt-runtime winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Media winrt-Windows.Media.Control winrt-Windows.Storage.Streams
```

## Usage

```bash
pythonw media_flyout.py
```

Use `python media_flyout.py` instead if you want to see console output while debugging.

Cache, custom lyrics, and logs are stored in `%LocalAppData%\MediaFlyout\`.

## Tech

Python, PySide6 (Qt), WinRT media session APIs, LRCLIB and NetEase lyrics APIs.

## License

MIT

---

<div dir="rtl">

# فارسی

# Media Flyout + Lyrics برای ویندوز ۱۱

یک برنامه‌ی کوچک دسکتاپ با پایتون برای ویندوز ۱۱ که دو کار را در یک برنامه انجام می‌دهد:

۱. **Media Flyout**: یک نوار کنترل کوچک و همیشه‌حاضر کنار صفحه (قبلی / پخش‌توقف / بعدی) و کارت اطلاعات آهنگ هنگام هاور.
۲. **لیریک همزمان**: یک نوار شناور تک‌خطی که لیریک را همزمان با آهنگ نشان می‌دهد، از هر پلیری.

> ساخته‌شده با کمک هوش مصنوعی (Claude).

## امکانات

- نوار کوچک دائمی سمت راست صفحه: قبلی، پخش/توقف، بعدی
- هاور روی نوار: کارت آهنگ با کاور، نام، خواننده و نوار زمان قابل کلیک و درگ
- نوار لیریک شناور تک‌خطی و همزمان، سازگار با هر پلیری که به کنترل‌های مدیای ویندوز اطلاعات می‌دهد
- منبع لیریک: LRCLIB، و در صورت نبودن، NetEase
- کشیدن نوار لیریک به هر جای صفحه (موقعیت ذخیره می‌شود)
- چرخ ماوس روی نوار: تنظیم تأخیر/تقدم لیریک (مراحل ±۵۰ میلی‌ثانیه، ذخیره می‌شود)
- رها کردن فایل `.lrc` روی نوار: لیریک سفارشی برای همان آهنگ
- راست‌کلیک: جستجوی دستی (انتخاب از بین نتایج)، دریافت دوباره از اینترنت، حذف لیریک سفارشی
- آیکن tray: نمایش/پنهان‌کردن هر بخش، رفتار در فول‌اسکرین، انتخاب مانیتور، اجرا همراه ویندوز، باز کردن لاگ

## پیش‌نیازها

- ویندوز ۱۱
- پایتون ۳.۱۰ یا بالاتر

## نصب

```bash
pip install PySide6 winrt-runtime winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Media winrt-Windows.Media.Control winrt-Windows.Storage.Streams
```

## اجرا

```bash
pythonw media_flyout.py
```

برای دیدن خروجی کنسول هنگام اشکال‌یابی از `python media_flyout.py` استفاده کنید.

کش، لیریک‌های سفارشی و لاگ در مسیر `%LocalAppData%\MediaFlyout\` ذخیره می‌شوند.

## فناوری‌ها

Python، PySide6 (Qt)، WinRT Media Session، API‌های لیریک LRCLIB و NetEase.

## مجوز

MIT

</div>
