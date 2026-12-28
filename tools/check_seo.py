#!/usr/bin/env python3
"""Static SEO/structure checks (Python port of tools/seo-check.ps1 rules
that apply to this repository, plus theme-era invariants).

Exit code 0 = all checks pass.
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
errors: list[str] = []
warnings: list[str] = []


def check(cond: bool, msg: str) -> None:
    if not cond:
        errors.append(msg)


def read(name: str) -> str:
    p = ROOT / name
    check(p.exists(), f"{name}: file missing")
    return p.read_text(encoding="utf-8") if p.exists() else ""


index = read("index.html")
privacy = read("privacy.html")
terms = read("terms.html")
changelog = read("changelog.html")
trip = read("trip-calculator.html")
page404 = read("404.html")

# ---- index.html -----------------------------------------------------------
check(len(re.findall(r"<title>.*?</title>", index, re.S)) == 1,
      "index.html: must have exactly one <title>")
check(len(re.findall(r'<meta name="description"', index)) == 1,
      "index.html: must have exactly one meta description")
check('meta name="keywords"' not in index,
      "index.html: meta keywords must not exist")
check(len(re.findall(r"<h1[ >]", index)) == 1,
      "index.html: must have exactly one <h1>")
check('<link rel="canonical" href="https://timemetro.ir/">' in index,
      "index.html: canonical must be exactly https://timemetro.ir/")

# ---- privacy / terms / changelog -------------------------------------------
for name, canon in (("privacy.html", "https://timemetro.ir/privacy"),
                    ("terms.html", "https://timemetro.ir/terms"),
                    ("changelog.html", "https://timemetro.ir/changelog"),
                    ("trip-calculator.html", "https://timemetro.ir/trip-calculator")):
    txt = read(name)
    check(len(re.findall(r"<title>.*?</title>", txt, re.S)) == 1,
          f"{name}: must have exactly one <title>")
    check(len(re.findall(r'<meta name="description"', txt)) == 1,
          f"{name}: must have exactly one meta description")
    check(len(re.findall(r"<h1[ >]", txt)) == 1,
          f"{name}: must have exactly one <h1>")
    check(f'<link rel="canonical" href="{canon}">' in txt,
          f"{name}: canonical must be exactly {canon}")

# ---- all pages: lang/dir, fonts, JSON-LD, ids, alts -----------------------
for name, txt in (("index.html", index), ("privacy.html", privacy),
                  ("terms.html", terms), ("changelog.html", changelog),
                  ("trip-calculator.html", trip), ("404.html", page404)):
    if not txt:
        continue
    if name != "404.html":  # 404 is noindex
        check('lang="fa" dir="rtl"' in txt, f"{name}: must set lang=fa dir=rtl")
    check("Vazirmatn" not in txt, f"{name}: Vazirmatn must not appear")
    check("family=Estedad" in txt, f"{name}: must link family=Estedad")
    # inline font-family rule for Estedad inside the page file itself
    check(re.search(
        r"(?is)(html|body|button\s*,\s*input\s*,\s*select\s*,\s*textarea)"
        r"[^{]*\{[^}]*font-family\s*:[^}]*Estedad", txt),
        f"{name}: missing inline Estedad font-family rule")
    ids = re.findall(r'\bid="([^"]+)"', txt)
    dupes = {i for i in ids if ids.count(i) > 1}
    check(not dupes, f"{name}: duplicate ids {sorted(dupes)}")
    for tag in re.findall(r"<img\b[^>]*>", txt):
        check('alt="' in tag, f"{name}: <img> without alt: {tag[:80]}")
    check('href="#"' not in txt, f"{name}: placeholder href=# found")

# ---- JSON-LD --------------------------------------------------------------
ld_blocks = re.findall(
    r'<script type="application/ld\+json">(.*?)</script>', index, re.S)
check(len(ld_blocks) >= 1, "index.html: at least one JSON-LD block required")
for b in ld_blocks:
    try:
        json.loads(b)
    except Exception as e:  # noqa: BLE001
        errors.append(f"index.html: invalid JSON-LD: {e}")
# changelog: validate JSON-LD if the page ships one
for b in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', changelog, re.S):
    try:
        json.loads(b)
    except Exception as e:  # noqa: BLE001
        errors.append(f"changelog.html: invalid JSON-LD: {e}")
# trip-calculator: validate JSON-LD if the page ships one
for b in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', trip, re.S):
    try:
        json.loads(b)
    except Exception as e:  # noqa: BLE001
        errors.append(f"trip-calculator.html: invalid JSON-LD: {e}")
# shared timetable dataset: single source for schedule + trip calculator
check((ROOT / "timetable.js").exists(), "timetable.js (shared dataset) missing")
check('src="/timetable.js"' in index,
      "index.html: timetable.js script reference missing")
check("window.TIMETABLE.normal" in index and "window.TIMETABLE.holiday" in index,
      "index.html: csvData consts must read from the shared timetable dataset")
# trip-calculator must mount the shared dataset and stay engine-consistent
check("window.TIMETABLE" in trip,
      "trip-calculator.html: shared timetable dataset reference missing")
check("محاسبه زمان رسیدن" in trip,
      "trip-calculator.html: calculate action label missing")
check('<select id="tc-origin">' in trip and '<select id="tc-destination">' in trip,
      "trip-calculator.html: station selectors must be native selects")
check("تاریخ سفر (شمسی)" in trip and "ca-persian" in trip,
      "trip-calculator.html: Jalali date selector missing")
check("اکنون (تهران)" in trip,
      "trip-calculator.html: 'اکنون (تهران)' button label missing")
check(".tc-time-row { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: .4rem; direction: ltr; }" in trip,
      "trip-calculator.html: time row must force LTR so HH:MM reads correctly in RTL page")
for html_path in ("index.html", "changelog.html", "privacy.html", "terms.html",
                  "trip-calculator.html", "404.html"):
    html_src = read(html_path)
    for ext_path in ("/changelog\"", "/trip-calculator\"", "/privacy\"", "/terms\""):
        check('href="' + ext_path not in html_src,
              html_path + ": internal page link must use .html (cPanel hosting), found " + ext_path)
check(os.path.isfile(".htaccess") and "RewriteEngine On" in read(".htaccess")
      and "ErrorDocument 404 /404.html" in read(".htaccess"),
      ".htaccess: clean-URL rewrite + 404 handler missing (cPanel hosting)")
theme_css = read("theme.css")
_used_hover_texts = set()
for _hp in ("index.html", "changelog.html", "privacy.html", "terms.html",
            "trip-calculator.html", "404.html"):
    _used_hover_texts.update(re.findall(r'hover:text-([a-z]+)', read(_hp)))
for _color in sorted(_used_hover_texts):
    check(".hover\\:text-" + _color + ":hover" in theme_css,
          "theme.css: hover:text-" + _color + " is used in HTML but has no CSS rule")
# commercial product page: internal audit provenance wording must not appear
check("استنتاجی" not in changelog,
      "changelog.html: audit wording 'استنتاجی' must not appear")
check("نمایش‌داده‌شده در فوتر" not in changelog,
      "changelog.html: audit wording 'نمایش‌داده‌شده در فوتر' must not appear")
check("Open-Meteo" in changelog,
      "changelog.html: Open-Meteo weather widget must be documented")
check("محاسبه‌گر سفر" in changelog and "نسخه ۲.۲.۰" in changelog and "نسخه ۲.۳.۰" in changelog and "نسخه ۲.۳.۱" in changelog,
      "changelog.html: 2.4.0 entry + demoted 2.3.1/2.3.0/2.2.0 history sections missing")

# ---- robots.txt / sitemap / redirects / app.js ----------------------------
robots = read("robots.txt")
check("sitemap:" in robots.lower(), "robots.txt: missing sitemap line")

sitemap = read("sitemap.xml")
locs = re.findall(r"<loc>(.*?)</loc>", sitemap)
allowed = {"https://timemetro.ir/", "https://timemetro.ir/privacy",
           "https://timemetro.ir/terms", "https://timemetro.ir/changelog",
           "https://timemetro.ir/trip-calculator"}
check(set(locs) <= allowed and len(locs) == 5,
      f"sitemap.xml: unexpected URLs {sorted(set(locs) - allowed)}")

redirects = read("_redirects")
check("/privacy.html /privacy 301" in redirects,
      "_redirects: missing privacy 301")
check("/terms.html /terms 301" in redirects,
      "_redirects: missing terms 301")
check("/changelog.html /changelog 301" in redirects,
      "_redirects: missing changelog 301")
check("/trip-calculator.html /trip-calculator 301" in redirects,
      "_redirects: missing trip-calculator 301")
check("/index.html / 301" in redirects,
      "_redirects: missing index 301")

check((ROOT / "app.js").exists(), "app.js must exist")

# ---- version single source of truth ----------------------------------------
versionjs = read("version.js")
m = re.search(r"TIMEMETRO_VERSION\s*=\s*['\"]([^'\"]+)['\"]", versionjs)
check(bool(m) and m.group(1) == "2.4.0",
      "version.js: TIMEMETRO_VERSION must be '2.4.0'")
for name, txt in (("index.html", index), ("changelog.html", changelog)):
    check('src="/version.js"' in txt, f"{name}: version.js script missing")
    check("data-timemetro-version" in txt,
          f"{name}: data-timemetro-version mount missing")
check(re.search(r"نسخه\s*[0-9۰-۹]", index) is None,
      "index.html: hardcoded version number found (must come from version.js)")
pyproject = read("telegram-bot/pyproject.toml")
bot_init = read("telegram-bot/bot/__init__.py")
check('version = "2.4.0"' in pyproject,
      "telegram-bot/pyproject.toml: version must be 2.4.0")
check('__version__ = "2.4.0"' in bot_init,
      "telegram-bot/bot/__init__.py: __version__ must be 2.4.0")

# ---- weather widget (Tabriz-only, Open-Meteo) ------------------------------
weatherjs = read("weather.js")
check("api.open-meteo.com/v1/forecast" in weatherjs,
      "weather.js: Open-Meteo forecast endpoint missing")
check("latitude=38.0800" in weatherjs and "longitude=46.2919" in weatherjs,
      "weather.js: fixed Tabriz coordinates missing")
check("Asia%2FTehran" in weatherjs,
      "weather.js: Asia/Tehran timezone parameter missing")
check("forecast_days=3" in weatherjs,
      "weather.js: three-day forecast parameter missing")
check("timemetro-weather-v1" in weatherjs,
      "weather.js: versioned cache key missing")
check('id="timemetro-weather"' in index,
      "index.html: weather widget mount missing")
check(index.index('<header') < index.index('id="timemetro-weather"'),
      "index.html: weather mount must live in the header (chip), not the main flow")
check(".hdr-grid { display: grid; grid-template-columns: 1fr auto 1fr; align-items: center; gap: 1rem; }" in index
      and 'class="hdr-clockbox' in index
      and index.index('hdr-brand') < index.index('hdr-clockbox') < index.index('id="timemetro-weather"'),
      "index.html: header must be brand | centered clock | weather+theme (hdr-grid order)")
check("background: var(--c-surface-2); border: 1px solid var(--c-border);" in index,
      "index.html: weather chip must use the opaque surface-2 background (readability)")
check(".tmw-card { background: var(--c-surface);" in index
      and "box-shadow: 0 12px 32px" in index
      and ".tmw-detail { background: var(--c-surface-2);" in index,
      "index.html: weather popover card and detail tiles must be fully opaque, never translucent")
check("#live-clock { direction: ltr; unicode-bidi: isolate; }" in index
      and "#persian-date { direction: rtl; unicode-bidi: isolate; }" in index,
      "index.html: header clock/date lines must pin explicit bidi direction")
check(index.count("timeZone: 'Asia/Tehran'") >= 3,
      "index.html: header clock, header date AND schedule table must compute in Asia/Tehran, not browser tz")
check("ساعت و " in index and "ساعت و " in trip,
      "durations must humanize as «X ساعت و Y دقیقه» (index + trip-calculator)")
check("نمایش کل جدول" in index and "نمایش جدول فردا" in index
      and "UPCOMING_COUNT: 3" in index and "'timemetro-table-expanded'" in index,
      "index.html: collapsed 3-next schedule with expand + tomorrow-view controls missing")
check("data-toggle-expand" in index and "data-tomorrow" in index and "data-today" in index,
      "index.html: delegated expand/tomorrow/back controls missing")
check(".hdr-brand { flex: 0 0 100%; justify-content: center; }" in index
      and ".hdr-controls { display: contents; }" in index
      and ".tmw-pop { inset-inline-end: auto; left: 50%; transform: translateX(-50%); }" in index,
      "index.html: mobile header status-row redesign (brand row + compact clock/weather/theme row + centered popover) missing")
check("#timemetro-weather { position: static; }" in index
      and index.index(".tmw-pop {") < index.index("#timemetro-weather { position: static; }"),
      "index.html: mobile weather media block must come AFTER base .tmw-pop and detach the mount from the chip anchor")
check("<!-- Weather widget: always Tabriz" not in index,
      "index.html: old main-view weather section must be removed")
check(".tmw-chip {" in index and ".tmw-pop" in index,
      "index.html: weather chip/popover CSS missing")
check("tmw-chip" in weatherjs and "tmw-pop" in weatherjs and "aria-expanded" in weatherjs
      and "aria-haspopup" in weatherjs,
      "weather.js: minimal chip + popover markup/a11y attributes missing")
check('src="/weather.js"' in index,
      "index.html: weather.js script missing")
# Persian UX terminology baseline (audit locks)
check("دمای محسوس" in weatherjs,
      "weather.js: 'دمای محسوس' label missing")
check("دمای فعلی" in weatherjs,
      "weather.js: 'دمای فعلی' label missing")
check("سرعت باد" in weatherjs and "جهت باد" in weatherjs,
      "weather.js: wind speed/direction must be separate labeled metrics")
check("احساس می‌شود" not in weatherjs,
      "weather.js: awkward 'احساس می‌شود' label must not return")
check("آخرین به‌روزرسانی" in weatherjs,
      "weather.js: natural freshness label missing")
check("open-meteo.com" in weatherjs,
      "weather.js: Open-Meteo attribution link missing")

# ---- theme invariants -----------------------------------------------------
check('data-theme-switcher' in index, "index.html: theme switcher mount missing")
check('data-theme-switcher' in changelog, "changelog.html: theme switcher mount missing")
for name, txt in (("index.html", index), ("privacy.html", privacy),
                  ("terms.html", terms), ("changelog.html", changelog),
                  ("404.html", page404)):
    if not txt:
        continue
    check("timemetro-theme" in txt, f"{name}: FOUC script / storage key missing")
    check('href="/theme.css"' in txt or "theme.css" in txt,
          f"{name}: theme.css link missing")
    check("theme.js" in txt, f"{name}: theme.js reference missing")
check((ROOT / "theme.css").exists(), "theme.css missing")
check((ROOT / "theme.js").exists(), "theme.js missing")

# forbidden content-area changes: schedule data & logic untouched
for marker in ("csvDataNormal", "csvDataHoliday"):
    check(marker in index, f"index.html: {marker} missing (must be untouched)")

# ---- report ---------------------------------------------------------------
if errors:
    print(f"FAIL — {len(errors)} error(s):")
    for e in errors:
        print(f"  ✗ {e}")
    sys.exit(1)
print("PASS — all SEO/structure/theme checks green")
if warnings:
    for w in warnings:
        print(f"  ⚠ {w}")
