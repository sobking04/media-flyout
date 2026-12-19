# Media Flyout + Lyrics for Windows 11

**English** | [فارسی](#فارسی)

A small Python desktop app for Windows 11 that combines three things:

1. **Media Flyout**: a slim, always-on control strip on the edge of your screen (previous / play-pause / next) with a hover card showing the current track.
2. **Synced Lyrics**: a one-line lyrics bar that follows the song in real time from any media player. By default it sits on the **empty left side of your taskbar**; it can also float anywhere on screen.
3. **Spotify queue panel** (optional): shows the "next in queue" list of the Spotify web player (in Chrome) next to the strip, and lets you click a track to play it. Works with free accounts.

> Built with AI assistance (Claude).

## Features

- Slim always-visible control strip on the right side of the screen: previous, play/pause, next, queue (☰), and a per-song lyrics switch (♪)
- Hover over the strip to see a track card: cover art, title, artist, and a clickable/draggable progress bar
- **Lyrics on the taskbar**: transparent one-line text in the empty left part of a horizontal taskbar (top or bottom); clicks pass through to the taskbar. The width is adjustable, and the text colour follows the Windows light/dark theme. With a vertical or auto-hidden taskbar it falls back to the floating bar.
- **Floating lyrics bar** (when taskbar mode is off): drag it anywhere (position is saved), mouse wheel adjusts the timing offset (±50 ms steps, saved), drop a `.lrc` file onto it to use custom lyrics for that song, right-click for manual search / re-fetch / remove custom lyrics
- Works with any player that reports to Windows media controls (Spotify, browsers, VLC, ...)
- **Lyrics sources, in this order**: your custom `.lrc` / cache → [LRCLIB](https://lrclib.net) → NetEase → Spotify (optional, last resort, see the warning below)
- **Lyrics off for this song only**: the ♪ button on the strip (or the tray item) stops lyrics for the current song; they come back automatically on the next song
- **Not a song? Skipped**: anything longer than 20 minutes (movies, episodes, podcasts) is ignored for lyrics. The limit is the `MAX_SONG_MIN` constant near the top of the script.
- Manual search: pick the right lyrics from a result list when the automatic choice is wrong
- System tray icon: show/hide each part, taskbar mode and width, timing offset, Spotify options, fullscreen behaviour, monitor selection, run at Windows startup, open the log folder

## Requirements

- Windows 11
- Python 3.10+ ([python.org](https://www.python.org/downloads/), tick **Add python.exe to PATH** in the installer)
- Optional: Google Chrome (for the Spotify queue panel) and a Spotify account (for Spotify lyrics / queue)

## Installation (step by step)

1. **Install Python 3.10 or newer** and check it works. Open Command Prompt and run:

   ```bat
   python --version
   ```

2. **Get the app.** Either clone the repository:

   ```bat
   git clone https://github.com/sobking04/media-flyout.git
   cd media-flyout
   ```

   or use **Code → Download ZIP** on GitHub, extract it, and open Command Prompt inside the extracted folder.

3. **Install the dependencies:**

   ```bat
   python -m pip install -r requirements.txt
   ```

4. **Run it** (no console window):

   ```bat
   pythonw media_flyout.py
   ```

   Use `python media_flyout.py` instead if you want to see error messages in the console.

5. A small **♪ icon appears next to the clock** (look under the `^` arrow if it is hidden). Right-click it for the menu. The control strip appears at the right edge of the screen.

6. **Start with Windows (optional):** tray icon → right-click → **اجرا همراه ویندوز** (Run at Windows startup). Do not move the script afterwards; if you do, untick and tick the item again so the new path is registered.

7. **Updating:** tray icon → **خروج** (Exit) first, then replace `media_flyout.py` with the new version and start it again. If you use the Chrome extension, see "Updating the extension" below.

> The tray menu labels are in Persian. The English meaning is given next to them in this README.

## Using the lyrics

- Lyrics appear on the taskbar automatically when a song with synced lyrics is playing. If nothing shows up, check the tray item **نمایش لیریک** (Show lyrics) and **نمایش لیریک روی تسک‌بار** (Lyrics on taskbar).
- **Too narrow / overlapping the taskbar icons?** Use **لیریک تسک‌بار: عریض‌تر / باریک‌تر** (wider / narrower).
- **Lyrics slightly early or late?** Use **لیریک ۵۰ms زودتر / دیرتر** (50 ms earlier / later). In floating mode you can also use the mouse wheel on the bar.
- **Wrong lyrics are following the song?** Press the **♪** button on the strip (or tray → **قطع/وصل لیریک آهنگ فعلی**). Lyrics are off for this song only. Or pick the right ones with tray → **جستجوی دستی لیریک آهنگ فعلی…** (Manual lyrics search).
- **Custom lyrics:** switch the taskbar mode off, then drop a `.lrc` file onto the floating bar.
- **"Could not connect to the lyrics server"**: your network may block LRCLIB/NetEase. Try a VPN.

## Optional: Spotify lyrics fallback

> ### ⚠️ WARNING: read before you enable this
>
> This feature is **unofficial**. It talks to Spotify's web endpoints using your **`sp_dc` login cookie**, which goes against Spotify's Terms of Use. Spotify may restrict or **permanently ban the account** that the cookie belongs to, and the method can stop working at any time without notice.
>
> The `sp_dc` cookie gives **full access to your Spotify account**. Never share it, never paste it into an issue or a chat, and never commit it to a repository. If you ever leak it, log out of Spotify everywhere and change your password.
>
> If your account is a **paid (Premium) account**, losing it means losing a paid subscription, so you may prefer not to use this feature with that account.
>
> You use this feature entirely at your own risk. The author takes no responsibility for any consequences.

**When it is used.** Only when **all** of these are true: the song is playing in the **Spotify desktop app or in the Spotify web player tab of your browser**, LRCLIB and NetEase found **no** lyrics, and the feature is enabled. Only **line-synced** lyrics are accepted. If your Spotify tab is in the background, enable tray → **اسپاتیفای: امتحان برای همهٔ تب‌های مرورگر** (try for all browser tabs).

**Setup (once):**

1. Install the extra dependency (version 3.9 or newer is required):

   ```bat
   python -m pip install -U spotifyscraper
   ```

2. Open <https://open.spotify.com> in Chrome and log in.
3. Press **F12** → **Application** tab → **Storage → Cookies → https://open.spotify.com**.
4. Click the row named **`sp_dc`** and copy its **full value** from the preview pane at the bottom (not from the shortened table cell).
5. Tray icon → **تنظیم کوکی اسپاتیفای (sp_dc)…** (Set Spotify cookie), paste the value, press OK.
6. Tray icon → **تست اتصال اسپاتیفای** (Test Spotify connection). A message starting with ✓ means it works; otherwise the message tells you which step failed.

Notes: the cookie is stored **encrypted with Windows DPAPI** (readable only by your Windows user) and is never written to the log. To remove it, open the same dialog, leave the field empty and press OK. Do not log out of Spotify in that browser, because that invalidates the cookie. The feature can be switched off with **لیریک از اسپاتیفای (آخرین راه)**.

## Optional: Spotify queue panel (Chrome extension)

A tiny Chrome extension reads the queue from the Spotify **web player** page and sends it to the app; clicking a track in the panel clicks that row in the web player, exactly as you would with the mouse. It uses the web page itself, so it works with **free accounts** and does **not** use your cookie or any Spotify API.

**Setup (once):**

1. Click the **☰** button on the strip, then **راه‌اندازی افزونهٔ کروم…** (Set up the Chrome extension). You can also use tray → **ساخت/به‌روزرسانی افزونهٔ کروم برای صف اسپاتیفای…**. The app turns the local bridge on, creates the folder `%LocalAppData%\MediaFlyout\chrome_extension` and opens it.
2. In Chrome go to `chrome://extensions`.
3. Turn on **Developer mode** (top right).
4. Click **Load unpacked** and select the `chrome_extension` folder.
5. Open (or refresh) <https://open.spotify.com> in Chrome and play something.
6. Click **☰** on the strip. The panel lists what is next in the queue. Click a track to play it. The panel opens the queue in Spotify for you; keep the queue sidebar open.

**Updating the extension:** after you update `media_flyout.py`, run tray → **ساخت/به‌روزرسانی افزونهٔ کروم…** again, then press **Reload** on the extension in `chrome://extensions` and refresh the Spotify tab.

**Security:**

- The local bridge is **off by default**, listens only on `127.0.0.1:38417`, and requires a random per-installation secret. Requests coming from normal web pages are rejected. You can switch it off any time with **پل افزونهٔ کروم برای صف اسپاتیفای**.
- The extension runs only on `open.spotify.com` and only talks to `127.0.0.1`.
- `chrome_extension\config.js` contains your secret. Do not publish that folder.

**Limitations:**

- Works only when Spotify plays in **Chrome** (not tested in other browsers) and the page structure matches what the extension expects. Spotify can change its page at any time, which may break it.
- Only the rows currently rendered in the queue are visible (Spotify renders long lists lazily).
- It shows the queue ("next up"), not the whole playlist.
- If the list stays empty, use tray → **عیب‌یابی صف اسپاتیفای (ذخیرهٔ گزارش)** (Queue diagnostics). It saves `%LocalAppData%\MediaFlyout\queue_debug.json`. Attach it to an issue (it contains track names, so check it before sharing).

## Tray menu cheat sheet

| Label | Meaning |
|---|---|
| نمایش نوار کنترل / نمایش لیریک | Show/hide the control strip / the lyrics |
| نمایش لیریک روی تسک‌بار | Lyrics on the taskbar (off = floating bar) |
| لیریک تسک‌بار: عریض‌تر / باریک‌تر | Wider / narrower lyrics area on the taskbar |
| جستجوی دستی لیریک آهنگ فعلی… | Manual lyrics search for the current song |
| قطع/وصل لیریک آهنگ فعلی | Turn lyrics off/on for the current song only |
| لیریک ۵۰ms زودتر / دیرتر | Shift lyrics timing 50 ms earlier / later |
| بازنشانی تأخیر لیریک | Reset the timing offset |
| لیریک از اسپاتیفای (آخرین راه) | Enable/disable the Spotify lyrics fallback |
| اسپاتیفای: امتحان برای همهٔ تب‌های مرورگر | Try Spotify lyrics for any browser media |
| تنظیم کوکی اسپاتیفای (sp_dc)… | Set or remove the Spotify cookie |
| تست اتصال اسپاتیفای | Test the Spotify connection |
| پل افزونهٔ کروم برای صف اسپاتیفای | Turn the local extension bridge on/off |
| ساخت/به‌روزرسانی افزونهٔ کروم… | Create/update the Chrome extension folder |
| عیب‌یابی صف اسپاتیفای | Save a queue diagnostics report |
| پنهان شدن در حالت فول‌اسکرین | Hide while a fullscreen app is active |
| انتقال به مانیتور بعدی | Move to the next monitor |
| اجرا همراه ویندوز | Run at Windows startup |
| باز کردن پوشهٔ لاگ و کش | Open the log and cache folder |
| خروج | Exit |

## Files and data

Cache, custom lyrics, logs, and the generated extension are stored in `%LocalAppData%\MediaFlyout\`. Settings are stored in your Windows user settings (registry). Nothing is sent anywhere except the lyrics requests to LRCLIB, NetEase and (optionally) Spotify.

## Tech

Python, PySide6 (Qt), WinRT media session APIs, LRCLIB and NetEase lyrics APIs, optional `spotifyscraper`, and a small Manifest V3 Chrome extension.

## License

MIT

---

<div dir="rtl">

# فارسی

# Media Flyout + Lyrics برای ویندوز ۱۱

یک برنامهٔ کوچک دسکتاپ با پایتون برای ویندوز ۱۱ که سه کار را در یک برنامه انجام می‌دهد:

۱. **Media Flyout**: یک نوار کنترل کوچک و همیشه‌حاضر کنار صفحه (قبلی / پخش‌توقف / بعدی) و کارت اطلاعات آهنگ هنگام هاور.
۲. **لیریک همزمان**: یک نوار تک‌خطی که لیریک را همزمان با آهنگ نشان می‌دهد، از هر پلیری. به‌طور پیش‌فرض در **سمت چپِ خالیِ تسک‌بار** می‌نشیند و می‌تواند شناور هم باشد.
۳. **پنل صف اسپاتیفای** (اختیاری): لیست «بعدی در صف» وب‌پلیر اسپاتیفای (در کروم) را کنار نوار نشان می‌دهد و با کلیک روی هر آهنگ، همان را پخش می‌کند. با اکانت رایگان هم کار می‌کند.

> ساخته‌شده با کمک هوش مصنوعی (Claude).

## امکانات

- نوار کوچک دائمی سمت راست صفحه: قبلی، پخش/توقف، بعدی، صف (☰) و کلید قطع لیریک برای آهنگ فعلی (♪)
- هاور روی نوار: کارت آهنگ با کاور، نام، خواننده و نوار زمان قابل کلیک و درگ
- **لیریک روی تسک‌بار**: متن تک‌خطی و شفاف در سمت چپ خالیِ تسک‌بار افقی (بالا یا پایین)؛ کلیک از رویش رد می‌شود به تسک‌بار. عرضش قابل تنظیم است و رنگ متن با تم روشن/تاریک ویندوز عوض می‌شود. اگر تسک‌بار عمودی یا auto-hide باشد، خودش به نوار شناور برمی‌گردد.
- **نوار لیریک شناور** (وقتی حالت تسک‌بار خاموش است): کشیدن به هر جای صفحه (موقعیت ذخیره می‌شود)، چرخ ماوس برای تنظیم تأخیر/تقدم (مراحل ±۵۰ میلی‌ثانیه، ذخیره می‌شود)، رها کردن فایل `.lrc` برای لیریک سفارشی همان آهنگ، و راست‌کلیک برای جستجوی دستی / دریافت دوباره / حذف لیریک سفارشی
- سازگار با هر پلیری که به کنترل‌های مدیای ویندوز اطلاعات می‌دهد (اسپاتیفای، مرورگرها، VLC و ...)
- **منبع‌های لیریک، به این ترتیب**: لیریک سفارشی `.lrc` / کش ← [LRCLIB](https://lrclib.net) ← NetEase ← اسپاتیفای (اختیاری و آخرین راه؛ هشدار پایین را بخوان)
- **قطع لیریک فقط برای همین آهنگ**: دکمهٔ ♪ روی نوار (یا گزینهٔ tray) لیریک آهنگ فعلی را قطع می‌کند و با عوض شدن آهنگ خودکار دوباره فعال می‌شود
- **آهنگ نیست؟ نادیده گرفته می‌شود**: هر چیزی که بیشتر از ۲۰ دقیقه باشد (فیلم، قسمت سریال، پادکست) برای لیریک نادیده گرفته می‌شود. این حد در ثابت `MAX_SONG_MIN` بالای اسکریپت است.
- جستجوی دستی: وقتی انتخاب خودکار اشتباه است، از بین نتایج لیریک درست را انتخاب کن
- آیکن tray: نمایش/پنهان‌کردن هر بخش، حالت و عرض تسک‌بار، تأخیر لیریک، گزینه‌های اسپاتیفای، رفتار در فول‌اسکرین، انتخاب مانیتور، اجرا همراه ویندوز، باز کردن پوشهٔ لاگ

## پیش‌نیازها

- ویندوز ۱۱
- پایتون ۳.۱۰ یا بالاتر ([python.org](https://www.python.org/downloads/)؛ هنگام نصب تیک **Add python.exe to PATH** را بزن)
- اختیاری: مرورگر Google Chrome (برای پنل صف اسپاتیفای) و اکانت اسپاتیفای (برای لیریک اسپاتیفای / صف)

## نصب (قدم‌به‌قدم)

۱. **پایتون ۳.۱۰ یا بالاتر را نصب کن** و درست بودنش را چک کن. در Command Prompt بزن:

```bat
python --version
```

۲. **برنامه را بگیر.** یا مخزن را clone کن:

```bat
git clone https://github.com/sobking04/media-flyout.git
cd media-flyout
```

یا در گیت‌هاب **Code ← Download ZIP** را بزن، فایل را extract کن و Command Prompt را داخل همان پوشه باز کن.

۳. **وابستگی‌ها را نصب کن:**

```bat
python -m pip install -r requirements.txt
```

۴. **اجرا** (بدون پنجرهٔ کنسول):

```bat
pythonw media_flyout.py
```

اگر می‌خواهی پیام‌های خطا را ببینی، به‌جایش `python media_flyout.py` را بزن.

۵. یک **آیکن ♪ کنار ساعت** ظاهر می‌شود (اگر دیده نشد، زیر فلش `^` را نگاه کن). روی آن راست‌کلیک کن تا منو باز شود. نوار کنترل هم لبهٔ راست صفحه می‌آید.

۶. **اجرا همراه ویندوز (اختیاری):** راست‌کلیک روی آیکن tray ← **اجرا همراه ویندوز**. بعد از آن فایل را جابه‌جا نکن؛ اگر جابه‌جا کردی، تیک را بردار و دوباره بزن تا مسیر جدید ثبت شود.

۷. **به‌روزرسانی:** اول از tray گزینهٔ **خروج** را بزن، بعد `media_flyout.py` را با نسخهٔ جدید عوض کن و دوباره اجرا کن. اگر از افزونهٔ کروم استفاده می‌کنی، بخش «به‌روزرسانی افزونه» را ببین.

## نحوهٔ استفاده از لیریک

- وقتی آهنگی با لیریک همزمان پخش شود، لیریک خودکار روی تسک‌بار می‌آید. اگر چیزی نشان داده نشد، گزینه‌های **نمایش لیریک** و **نمایش لیریک روی تسک‌بار** را در tray چک کن.
- **عرضش کم است یا روی آیکن‌های تسک‌بار می‌افتد؟** از **لیریک تسک‌بار: عریض‌تر / باریک‌تر** استفاده کن.
- **لیریک کمی زود یا دیر است؟** از **لیریک ۵۰ms زودتر / دیرتر** استفاده کن. در حالت شناور، چرخ ماوس روی نوار هم همین کار را می‌کند.
- **لیریک اشتباه دنبال آهنگ می‌آید؟** دکمهٔ **♪** روی نوار را بزن (یا tray ← **قطع/وصل لیریک آهنگ فعلی**). لیریک فقط برای همین آهنگ قطع می‌شود. یا لیریک درست را با **جستجوی دستی لیریک آهنگ فعلی…** انتخاب کن.
- **لیریک سفارشی:** حالت تسک‌بار را خاموش کن و فایل `.lrc` را روی نوار شناور رها کن.
- **«اتصال به سرور لیریک برقرار نشد»:** ممکن است شبکه‌ات LRCLIB/NetEase را ببندد. VPN را امتحان کن.

## اختیاری: لیریک اسپاتیفای (آخرین منبع)

> ### ⚠️ هشدار: قبل از روشن کردن حتماً بخوان
>
> این قابلیت **غیررسمی** است. با **کوکی ورود `sp_dc`** تو به سرویس‌های وب اسپاتیفای وصل می‌شود و این با شرایط استفادهٔ اسپاتیفای جور نیست. ممکن است اسپاتیفای **اکانتی را که کوکی مال آن است محدود یا برای همیشه مسدود کند**، و این روش هر لحظه ممکن است بدون خبر از کار بیفتد.
>
> کوکی `sp_dc` **دسترسی کامل به اکانت اسپاتیفای تو** را می‌دهد. هیچ‌وقت آن را به کسی نده، در issue یا چت نچسبان و در مخزن commit نکن. اگر لو رفت، از اسپاتیفای در همه‌جا خارج شو و رمزت را عوض کن.
>
> اگر اکانتت **پولی (Premium)** است، از دست رفتنش یعنی از دست رفتن اشتراک پولی؛ شاید بهتر باشد این قابلیت را با آن اکانت استفاده نکنی.
>
> استفاده از این قابلیت کاملاً با مسئولیت خودت است و سازنده هیچ مسئولیتی در قبال پیامدهایش ندارد.

**چه وقت استفاده می‌شود؟** فقط وقتی **همهٔ** این‌ها برقرار باشد: آهنگ در **برنامهٔ دسکتاپ اسپاتیفای یا در تب وب‌پلیر اسپاتیفای مرورگر** پخش شود، LRCLIB و NetEase **هیچ** لیریکی پیدا نکرده باشند، و قابلیت روشن باشد. فقط لیریک **خط‌به‌خط و زمان‌دار** پذیرفته می‌شود. اگر تب اسپاتیفای در پس‌زمینه است، در tray گزینهٔ **اسپاتیفای: امتحان برای همهٔ تب‌های مرورگر** را روشن کن.

**راه‌اندازی (یک‌بار):**

۱. وابستگی اضافه را نصب کن (نسخهٔ ۳.۹ یا بالاتر لازم است):

```bat
python -m pip install -U spotifyscraper
```

۲. در کروم به <https://open.spotify.com> برو و وارد حسابت شو.
۳. کلید **F12** ← تب **Application** ← **Storage ← Cookies ← https://open.spotify.com**.
۴. روی ردیفی که اسمش **`sp_dc`** است کلیک کن و **مقدار کامل** آن را از پنل پایین (Cookie Value) کپی کن، نه از ستون کوتاه‌شدهٔ جدول.
۵. آیکن tray ← **تنظیم کوکی اسپاتیفای (sp_dc)…**، مقدار را بچسبان و OK بزن.
۶. آیکن tray ← **تست اتصال اسپاتیفای**. پیامی که با ✓ شروع شود یعنی کار می‌کند؛ وگرنه پیام می‌گوید کدام مرحله مشکل دارد.

نکته‌ها: کوکی **با DPAPI ویندوز رمزنگاری** ذخیره می‌شود (فقط با همین حساب ویندوز خوانده می‌شود) و هیچ‌وقت در لاگ نوشته نمی‌شود. برای حذفش، همان پنجره را باز کن، کادر را خالی بگذار و OK بزن. در همان مرورگر از اسپاتیفای Log out نکن، چون کوکی باطل می‌شود. با **لیریک از اسپاتیفای (آخرین راه)** می‌توانی قابلیت را خاموش کنی.

## اختیاری: پنل صف اسپاتیفای (افزونهٔ کروم)

یک افزونهٔ کوچک کروم صف را از صفحهٔ **وب‌پلیر** اسپاتیفای می‌خواند و به برنامه می‌فرستد؛ کلیک روی آهنگ در پنل، همان ردیف را در وب‌پلیر کلیک می‌کند، دقیقاً مثل کلیک خودت با ماوس. چون از خود صفحه استفاده می‌کند، با **اکانت رایگان** هم کار می‌کند و از کوکی یا API اسپاتیفای **استفاده نمی‌کند**.

**راه‌اندازی (یک‌بار):**

۱. روی دکمهٔ **☰** روی نوار کلیک کن و **راه‌اندازی افزونهٔ کروم…** را بزن. از tray هم می‌شود: **ساخت/به‌روزرسانی افزونهٔ کروم برای صف اسپاتیفای…**. برنامه پل محلی را روشن می‌کند، پوشهٔ `%LocalAppData%\MediaFlyout\chrome_extension` را می‌سازد و باز می‌کند.
۲. در کروم به `chrome://extensions` برو.
۳. **Developer mode** را (بالا سمت راست) روشن کن.
۴. **Load unpacked** را بزن و پوشهٔ `chrome_extension` را انتخاب کن.
۵. <https://open.spotify.com> را در کروم باز (یا Refresh) کن و چیزی پخش کن.
۶. روی **☰** بزن. پنل «بعدی در صف» را نشان می‌دهد. روی آهنگ کلیک کن تا پخش شود. پنل خودش صف را در اسپاتیفای باز می‌کند؛ نوار کناری صف را باز نگه دار.

**به‌روزرسانی افزونه:** بعد از عوض کردن `media_flyout.py`، دوباره از tray **ساخت/به‌روزرسانی افزونهٔ کروم…** را بزن، بعد در `chrome://extensions` دکمهٔ **Reload** افزونه را بزن و تب اسپاتیفای را Refresh کن.

**امنیت:**

- پل محلی **به‌طور پیش‌فرض خاموش** است، فقط روی `127.0.0.1:38417` گوش می‌دهد و یک رمز تصادفی مخصوص همین نصب می‌خواهد. درخواست از صفحه‌های وب معمولی رد می‌شود. هر وقت خواستی با **پل افزونهٔ کروم برای صف اسپاتیفای** خاموشش کن.
- افزونه فقط روی `open.spotify.com` اجرا می‌شود و فقط با `127.0.0.1` حرف می‌زند.
- فایل `chrome_extension\config.js` رمز تو را دارد. آن پوشه را منتشر نکن.

**محدودیت‌ها:**

- فقط وقتی کار می‌کند که اسپاتیفای در **کروم** پخش شود (در مرورگرهای دیگر تست نشده) و ساختار صفحه با انتظار افزونه بخواند. اسپاتیفای هر زمان می‌تواند ظاهر صفحه را عوض کند و ممکن است افزونه از کار بیفتد.
- فقط ردیف‌هایی از صف که در صفحه ساخته شده‌اند دیده می‌شوند (اسپاتیفای لیست‌های بلند را تنبل رندر می‌کند).
- «بعدی در صف» را نشان می‌دهد، نه کل پلی‌لیست را.
- اگر لیست خالی ماند، در tray **عیب‌یابی صف اسپاتیفای (ذخیرهٔ گزارش)** را بزن. فایل `%LocalAppData%\MediaFlyout\queue_debug.json` ذخیره می‌شود. آن را به issue پیوست کن (نام آهنگ‌های تو در آن هست، پس قبل از فرستادن نگاهش کن).

## فایل‌ها و داده‌ها

کش، لیریک‌های سفارشی، لاگ و افزونهٔ ساخته‌شده در `%LocalAppData%\MediaFlyout\` ذخیره می‌شوند. تنظیمات در تنظیمات کاربر ویندوز (رجیستری) نگه‌داری می‌شود. به‌جز درخواست‌های لیریک به LRCLIB، NetEase و (اختیاری) اسپاتیفای، چیزی به جایی فرستاده نمی‌شود.

## فناوری‌ها

Python، PySide6 (Qt)، WinRT Media Session، API‌های لیریک LRCLIB و NetEase، کتابخانهٔ اختیاری `spotifyscraper` و یک افزونهٔ کوچک Manifest V3 برای کروم.

## مجوز

MIT

</div>
