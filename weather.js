/* ============================================================================
   TimeMetro — Tabriz weather widget (Open-Meteo)
   ----------------------------------------------------------------------------
   Fixed-location widget: it ALWAYS shows Tabriz, Iran (WGS84 38.0800 N,
   46.2919 E). No geocoding, no IP/GPS/browser-locale based location. The
   city label comes from the string table, never from the network.

   Data source: https://api.open-meteo.com/v1/forecast (free, no API key,
   CC BY 4.0 → attribution link is rendered inside the widget).

   Behaviour:
   • Cache-first (stale-while-revalidate): the last valid response stored in
     localStorage under a versioned key ("timemetro-weather-v1") renders
     immediately; if it is older than 30 min a background refresh runs and
     replaces the view only after the fresh payload passes validation.
   • Validation before rendering AND before caching: HTTP status, JSON parse,
     coordinate echo (±0.25° grid-snap tolerance), Asia/Tehran timezone
     (utc_offset_seconds === 12600), required numeric fields, physical sanity
     ranges and a ±48h timestamp sanity window. Invalid payloads are never
     rendered and never stored.
   • Fetching: 8s abort timeout, in-flight de-duplication, revalidate
     throttled to once per 60s, up to 2 retries with exponential backoff for
     transient failures only (network error, timeout, HTTP 5xx).
     HTTP 429 is NOT retried (provider rate limit — retrying makes it worse).
   • Failure UX: with valid cached data it stays visible (the last-updated
     line shows the retrieval time + relative age); with no valid data the
     widget stays hidden (no raw errors, no fabricated numbers). The main
     metro schedule is completely independent of this module.
   • Presentation (UX refinement): minimal two-section card — current
     conditions hero (دمای فعلی / دمای محسوس / بیشترین–کمترین) plus a
     compact details grid (رطوبت، سرعت باد، جهت باد، احتمال بارش).
     Values are rounded integers for display (presentation only — no data
     is fabricated; unavailable values are omitted or dashed, never
     zero-filled).
   • Config hook (tests only): window.TIMEMETRO_WEATHER_CONFIG may override
     timeoutMs / backoffMs / ttlMs; nobody sets it in production.
   ========================================================================== */
(function () {
    'use strict';

    /* ---------------- Configuration ---------------- */

    var MOUNT_ID = 'timemetro-weather';
    var CACHE_KEY = 'timemetro-weather-v1';
    var CACHE_MAX_AGE_MS = 24 * 60 * 60 * 1000;   // older than this: do not display
    var REQUEST_TIMEOUT_MS_DEFAULT = 8000;
    var BACKOFF_MS_DEFAULT = 1000;
    var TTL_DEFAULT = 30 * 60 * 1000;             // "fresh" window
    var MAX_RETRIES = 2;                          // transient failures only
    var REVALIDATE_THROTTLE_MS = 60 * 1000;

    var cfg = {};
    try {
        if (window.TIMEMETRO_WEATHER_CONFIG && typeof window.TIMEMETRO_WEATHER_CONFIG === 'object') {
            cfg = window.TIMEMETRO_WEATHER_CONFIG;
        }
    } catch (e) { /* no window (shouldn't happen) → defaults */ }

    var REQUEST_TIMEOUT_MS = typeof cfg.timeoutMs === 'number' ? cfg.timeoutMs : REQUEST_TIMEOUT_MS_DEFAULT;
    var BACKOFF_MS = typeof cfg.backoffMs === 'number' ? cfg.backoffMs : BACKOFF_MS_DEFAULT;
    var CACHE_TTL_MS = typeof cfg.ttlMs === 'number' ? cfg.ttlMs : TTL_DEFAULT;

    /* Tabriz — fixed coordinates (never derived from the user) */
    var ENDPOINT = 'https://api.open-meteo.com/v1/forecast' +
        '?latitude=38.0800' +
        '&longitude=46.2919' +
        '&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,rain,showers,snowfall,weather_code,cloud_cover,wind_speed_10m,wind_direction_10m,wind_gusts_10m' +
        '&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset' +
        '&timezone=Asia%2FTehran' +
        '&temperature_unit=celsius' +
        '&wind_speed_unit=kmh' +
        '&precipitation_unit=mm' +
        '&forecast_days=3';

    /* ---------------- Localization ----------------
       The site ships Persian only today; the table below is the single place
       where a future en/tr/az column would be added (no hardcoded strings in
       the render logic). Language follows <html lang>. */

    var STRINGS = {
        fa: {
            city: 'تبریز',
            currentTemp: 'دمای فعلی',
            feels: 'دمای محسوس',
            highShort: 'بیشترین',
            lowShort: 'کمترین',
            humidity: 'رطوبت',
            windSpeed: 'سرعت باد',
            windDir: 'جهت باد',
            precipProb: 'احتمال بارش',
            degUnit: 'درجه',
            kmh: 'کیلومتر بر ساعت',
            precipNow: 'میزان بارش',
            snowNow: 'برف تازه',
            mm: 'میلی‌متر',
            cm: 'سانتی‌متر',
            today: 'امروز',
            tomorrow: 'فردا',
            dayAfter: 'پس‌فردا',
            detailsTitle: 'جزئیات هوا',
            updated: 'آخرین به‌روزرسانی',
            minutesAgo: 'دقیقه پیش',
            hoursAgo: 'ساعت پیش',
            justNow: 'همین حالا',
            unknown: 'نامشخص',
            attribution: 'داده‌های آب‌وهوا:'
        }
    };
    var lang = 'fa';
    try { lang = (document.documentElement.getAttribute('lang') || 'fa').slice(0, 2); } catch (e) { /* default */ }
    var t = STRINGS[lang] || STRINGS.fa;

    /* ---------------- WMO weather code mapping (natural Persian) ---------- */

    var WMO = {
        0:  { label: 'صاف', icon: 'sun' },
        1:  { label: 'عمدتاً صاف', icon: 'sun-cloud' },
        2:  { label: 'کمی ابری', icon: 'sun-cloud' },
        3:  { label: 'ابری', icon: 'cloud' },
        45: { label: 'مه‌آلود', icon: 'fog' },
        48: { label: 'مه یخ‌زده', icon: 'fog' },
        51: { label: 'نم‌نم باران', icon: 'drizzle' },
        53: { label: 'نم‌نم باران', icon: 'drizzle' },
        55: { label: 'نم‌نم باران شدید', icon: 'drizzle' },
        56: { label: 'نم‌نم باران یخ‌زده', icon: 'freezing' },
        57: { label: 'نم‌نم باران یخ‌زده شدید', icon: 'freezing' },
        61: { label: 'باران سبک', icon: 'rain' },
        63: { label: 'بارانی', icon: 'rain' },
        65: { label: 'باران شدید', icon: 'rain' },
        66: { label: 'باران یخ‌زده', icon: 'freezing' },
        67: { label: 'باران یخ‌زده شدید', icon: 'freezing' },
        71: { label: 'برف سبک', icon: 'snow' },
        73: { label: 'برفی', icon: 'snow' },
        75: { label: 'برف شدید', icon: 'snow' },
        77: { label: 'برف دانه‌ای', icon: 'snow' },
        80: { label: 'رگبار باران سبک', icon: 'showers' },
        81: { label: 'رگبار باران', icon: 'showers' },
        82: { label: 'رگبار باران شدید', icon: 'showers' },
        85: { label: 'رگبار برف سبک', icon: 'snow' },
        86: { label: 'رگبار برف شدید', icon: 'snow' },
        95: { label: 'رعدوبرق', icon: 'thunder' },
        96: { label: 'رعدوبرق با تگرگ', icon: 'thunder-hail' },
        99: { label: 'رعدوبرق شدید با تگرگ', icon: 'thunder-hail' }
    };

    function describe(code, isDay) {
        var entry = WMO[code];
        if (!entry) return { label: t.unknown, icon: 'unknown' };   // graceful unknown-code handling
        var icon = entry.icon;
        if (icon === 'sun') icon = isDay === 1 ? 'sun' : 'moon';
        else if (icon === 'sun-cloud') icon = isDay === 1 ? 'sun-cloud' : 'moon-cloud';
        return { label: entry.label, icon: icon };
    }

    /* ---------------- Inline SVG icons (stroke-based, Estedad-era style) --- */

    var CLOUD_PATH = 'M2.25 15a4.5 4.5 0 0 0 4.5 4.5H18a4.5 4.5 0 0 0 .39-8.98 6.75 6.75 0 0 0-13.14-1.54A4.5 4.5 0 0 0 2.25 15z';

    function svg(inner) {
        return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" ' +
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">' + inner + '</svg>';
    }

    var ICONS = {
        sun: svg('<circle cx="12" cy="12" r="4.1"/><path d="M12 2.6v2.1M12 19.3v2.1M2.6 12h2.1M19.3 12h2.1M5.35 5.35l1.5 1.5M17.15 17.15l1.5 1.5M18.65 5.35l-1.5 1.5M6.85 17.15l-1.5 1.5"/>'),
        moon: svg('<path d="M20.3 13.9A8.4 8.4 0 0 1 10.1 3.7a8.4 8.4 0 1 0 10.2 10.2z"/>'),
        'sun-cloud': svg('<circle cx="6.4" cy="6.4" r="2.2"/><path d="M6.4 2.3v1.1M6.4 9.4v1.1M2.3 6.4h1.1M9.4 6.4h1.1M3.5 3.5l.8.8M8.5 8.5l.8.8M9.3 3.5l-.8.8M4.3 8.5l-.8.8"/><g transform="translate(4.3 5.9) scale(.8)"><path d="' + CLOUD_PATH + '"/></g>'),
        'moon-cloud': svg('<path d="M10.4 7.1A4 4 0 0 1 5.9 2.6a4 4 0 1 0 4.5 4.5z"/><g transform="translate(4.3 5.9) scale(.8)"><path d="' + CLOUD_PATH + '"/></g>'),
        cloud: svg('<path d="' + CLOUD_PATH + '"/>'),
        fog: svg('<g transform="translate(.7 -1.5) scale(.94)"><path d="' + CLOUD_PATH + '"/></g><path d="M4.5 18.1h15M7 20.7h10"/>'),
        drizzle: svg('<g transform="translate(.7 -1.6) scale(.94)"><path d="' + CLOUD_PATH + '"/></g><path d="M8.7 18.2l-.7 1.9M12.4 18.2l-.7 1.9M16.1 18.2l-.7 1.9"/>'),
        rain: svg('<g transform="translate(.7 -1.6) scale(.94)"><path d="' + CLOUD_PATH + '"/></g><path d="M8.5 18.2l-.8 3.1M12.4 18.2l-.8 3.1M16.3 18.2l-.8 3.1"/>'),
        showers: svg('<g transform="translate(.7 -1.6) scale(.94)"><path d="' + CLOUD_PATH + '"/></g><path d="M7.8 18.1l-1.2 3.2M12 18.1l-1.2 3.2M16.2 18.1L15 21.3"/>'),
        freezing: svg('<g transform="translate(.7 -1.6) scale(.94)"><path d="' + CLOUD_PATH + '"/></g><path d="M8.8 18.2l-.7 2.3M14.9 18.5v2.7M13.6 19.2l2.6 1.3M16.2 19.2l-2.6 1.3"/>'),
        snow: svg('<g transform="translate(.7 -1.6) scale(.94)"><path d="' + CLOUD_PATH + '"/></g><g fill="currentColor" stroke="none"><circle cx="8.7" cy="19.3" r="1"/><circle cx="12.4" cy="20.4" r="1"/><circle cx="16.1" cy="19.3" r="1"/></g>'),
        thunder: svg('<g transform="translate(.7 -1.8) scale(.94)"><path d="' + CLOUD_PATH + '"/></g><path d="M12.9 14.3l-2.9 4.6h3l-2.3 3.9"/>'),
        'thunder-hail': svg('<g transform="translate(.7 -1.8) scale(.94)"><path d="' + CLOUD_PATH + '"/></g><path d="M11.9 14.3L9 18.9h3l-2.3 3.9"/><circle cx="16.6" cy="20.2" r="1" fill="currentColor" stroke="none"/>'),
        unknown: svg('<g transform="translate(1.7 -1.4) scale(.92)"><path d="' + CLOUD_PATH + '"/></g><path d="M10.3 17.6c0-1.4.9-1.9 1.7-2.3.8-.4 1.4-.8 1.4-1.7 0-1-.8-1.7-1.9-1.7-.9 0-1.6.4-1.9 1.1"/><circle cx="11.9" cy="20.4" r=".9" fill="currentColor" stroke="none"/>')
    };

    /* Small metric icons for the details grid (droplet / wind / navigation / umbrella) */
    var MICONS = {
        drop: svg('<path d="M12 3.6s5.9 6.1 5.9 10.1a5.9 5.9 0 1 1-11.8 0C6.1 9.7 12 3.6 12 3.6z"/>'),
        wind: svg('<path d="M9.59 4.59A2 2 0 1 1 11 8H3"/><path d="M12.59 19.41A2 2 0 1 0 14 16H3"/><path d="M17.73 7.73A2.5 2.5 0 1 1 19.5 12H3"/>'),
        nav: svg('<path d="M12 2.8l6.2 17.2-6.2-3.6L5.8 20z"/>'),
        umbrella: svg('<path d="M12 3a8.5 8.5 0 0 1 8.5 8.5h-17A8.5 8.5 0 0 1 12 3z"/><path d="M12 11.5v6.3a2.3 2.3 0 0 1-4.6 0"/>')
    };

    var ICON_COLOR = {
        sun: 'tmw-sun', 'sun-cloud': 'tmw-sun',
        moon: 'tmw-moon', 'moon-cloud': 'tmw-moon',
        cloud: 'tmw-cloud', fog: 'tmw-cloud', unknown: 'tmw-cloud',
        drizzle: 'tmw-rain', rain: 'tmw-rain', showers: 'tmw-rain',
        freezing: 'tmw-rain', snow: 'tmw-rain',
        thunder: 'tmw-thunder', 'thunder-hail': 'tmw-thunder'
    };

    /* ---------------- Formatting helpers ---------------- */

    function isFiniteNum(v) {
        return typeof v === 'number' && isFinite(v);
    }

    /* Persian digits + Persian decimal separator. */
    function faStr(s) {
        return String(s)
            .replace(/[0-9]/g, function (d) { return '۰۱۲۳۴۵۶۷۸۹'[+d]; })
            .replace(/\./g, '٫')
            .replace(/-/g, '\u2212');
    }

    /* Negative numeric tokens are wrapped in an LTR isolate (LRI…PDI,
       U+2066/U+2069) so the bidi algorithm renders the minus on the LEFT of
       the digits — «−۵°», exactly like Persian math notation — no matter
       the RTL surrounding text. As a neutral character the minus would
       otherwise snap to the right side («۵−») inside an RTL paragraph. */
    function isolateNeg(s) {
        return s.charAt(0) === '\u2212' ? '\u2066' + s + '\u2069' : s;
    }

    /* Decimal, for metric values that genuinely need it (wind speed, amount) */
    function fmtNum(v, decimals) {
        var n = Number(v);
        var s = decimals === 0 ? String(Math.round(n)) : (Math.round(n * 10) / 10).toFixed(1);
        return faStr(s);
    }

    /* Integer degrees — the readable convention for hero/feels/range values.
       Only the numeric token is isolated; the «درجه» word stays in the RTL
       sentence flow. */
    function fmtDeg(v) {
        return isolateNeg(faStr(String(Math.round(Number(v))))) + ' ' + t.degUnit;
    }

    function fmtDegShort(v) {
        return isolateNeg(faStr(String(Math.round(Number(v)))) + '°');
    }

    function pct(v) {
        return isFiniteNum(v) ? fmtNum(v, 0) + '٪' : '—';
    }

    var COMPASS = ['شمال', 'شمال‌شرقی', 'شرق', 'جنوب‌شرقی', 'جنوب', 'جنوب‌غربی', 'غرب', 'شمال‌غربی'];

    function compass(deg) {
        return COMPASS[Math.round(((deg % 360) + 360) % 360 / 45) % 8];
    }

    function windArrow(deg) {
        /* Arrow points where the wind blows TO (meteorological direction = FROM). */
        return '<svg class="tmw-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" ' +
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false" ' +
            'style="transform:rotate(' + (deg + 180) + 'deg)"><path d="M12 19V5M12 5l-5 5M12 5l5 5"/></svg>';
    }

    function relativeAge(ms) {
        var m = Math.round(Math.max(0, ms) / 60000);
        if (m < 1) return t.justNow;
        if (m < 60) return faStr(String(m)) + ' ' + t.minutesAgo;
        return faStr(String(Math.round(m / 60))) + ' ' + t.hoursAgo;
    }

    /* Retrieval time rendered in Tehran local time (fa digits); null if Intl
       is unavailable — callers then fall back to the relative age. */
    function tehranClock(ms) {
        try {
            return new Intl.DateTimeFormat('fa-IR', {
                timeZone: 'Asia/Tehran',
                hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
            }).format(new Date(ms));
        } catch (e) {
            return '';
        }
    }

    function updatedLine(entry) {
        var clock = tehranClock(entry.fetchedAt);
        if (clock) {
            return t.updated + ': ' + clock +
                (entry.stale ? ' (' + relativeAge(Date.now() - entry.fetchedAt) + ')' : '');
        }
        return t.updated + ': ' + relativeAge(Date.now() - entry.fetchedAt);
    }

    function esc(s) {
        return String(s).replace(/[&<>"']/g, function (ch) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
        });
    }

    /* ---------------- Validation ---------------- */

    function validateData(d) {
        if (!d || typeof d !== 'object' || Array.isArray(d)) return false;

        /* Location + timezone echo: this widget is Tabriz-only. */
        if (d.timezone !== 'Asia/Tehran' || d.utc_offset_seconds !== 12600) return false;
        if (typeof d.latitude !== 'number' || Math.abs(d.latitude - 38.08) > 0.25) return false;
        if (typeof d.longitude !== 'number' || Math.abs(d.longitude - 46.2919) > 0.25) return false;

        var c = d.current;
        if (!c || typeof c !== 'object' || Array.isArray(c)) return false;
        var required = ['temperature_2m', 'relative_humidity_2m', 'apparent_temperature', 'is_day',
                        'precipitation', 'weather_code', 'cloud_cover',
                        'wind_speed_10m', 'wind_direction_10m', 'wind_gusts_10m'];
        for (var i = 0; i < required.length; i++) {
            if (!isFiniteNum(c[required[i]])) return false;
        }
        /* Physical sanity ranges — reject absurd payloads instead of rendering them. */
        if (c.temperature_2m < -90 || c.temperature_2m > 60) return false;
        if (c.apparent_temperature < -100 || c.apparent_temperature > 70) return false;
        if (c.relative_humidity_2m < 0 || c.relative_humidity_2m > 100) return false;
        if (c.wind_speed_10m < 0 || c.wind_gusts_10m < 0) return false;
        if (c.wind_direction_10m < 0 || c.wind_direction_10m >= 360) return false;
        if (c.is_day !== 0 && c.is_day !== 1) return false;
        if (typeof c.time !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(c.time)) return false;
        /* Timestamp sanity: local (Tehran) wall clock within ±48h of now. */
        var parsed = Date.parse(c.time + ':00Z');
        if (!isFinite(parsed) || Math.abs(parsed - Date.now()) > 48 * 60 * 60 * 1000) return false;

        var dy = d.daily;
        if (!dy || typeof dy !== 'object' || Array.isArray(dy)) return false;
        var arrays = ['time', 'weather_code', 'temperature_2m_max', 'temperature_2m_min',
                      'precipitation_probability_max', 'sunrise', 'sunset'];
        for (var k = 0; k < arrays.length; k++) {
            if (!Array.isArray(dy[arrays[k]]) || dy[arrays[k]].length < 2) return false;
        }
        for (var j = 0; j < Math.min(3, dy.time.length); j++) {
            if (typeof dy.weather_code[j] !== 'number') return false;
            if (!isFiniteNum(dy.temperature_2m_max[j]) || !isFiniteNum(dy.temperature_2m_min[j])) return false;
        }
        return true;
    }

    /* ---------------- Cache (localStorage, versioned key) ---------------- */

    var ls = (function () {
        try {
            var probe = CACHE_KEY + '::probe';
            window.localStorage.setItem(probe, '1');
            window.localStorage.removeItem(probe);
            return window.localStorage;
        } catch (e) { return null; }   // storage unavailable → fetch-only mode
    })();

    function readCache() {
        if (!ls) return null;
        try {
            var raw = ls.getItem(CACHE_KEY);
            if (!raw) return null;
            var rec = JSON.parse(raw);
            if (!rec || rec.v !== 1 || !isFiniteNum(rec.fetchedAt) || !validateData(rec.data)) {
                ls.removeItem(CACHE_KEY);   // invalid stored payload → drop, never render
                return null;
            }
            var age = Date.now() - rec.fetchedAt;
            if (age > CACHE_MAX_AGE_MS) {
                ls.removeItem(CACHE_KEY);   // too old to be honest weather
                return null;
            }
            if (age < 0) age = 0;           // minor clock skew
            return { data: rec.data, fetchedAt: rec.fetchedAt, stale: age > CACHE_TTL_MS };
        } catch (e) {
            return null;
        }
    }

    function writeCache(data) {
        if (!ls) return;
        try {
            ls.setItem(CACHE_KEY, JSON.stringify({ v: 1, fetchedAt: Date.now(), data: data }));
        } catch (e) { /* quota / private mode → cache-less operation */ }
    }

    /* ---------------- Fetch (timeout + dedupe + limited backoff) ---------- */

    var inflight = null;
    var lastAttempt = 0;

    function delay(ms) {
        return new Promise(function (resolve) { setTimeout(resolve, ms); });
    }

    function fetchOnce() {
        return new Promise(function (resolve, reject) {
            var ctrl = typeof AbortController === 'function' ? new AbortController() : null;
            var settled = false;
            var timer = setTimeout(function () {
                if (settled) return;
                settled = true;
                if (ctrl) ctrl.abort();
                reject({ transient: true, kind: 'timeout' });
            }, REQUEST_TIMEOUT_MS);

            fetch(ENDPOINT, ctrl ? { signal: ctrl.signal } : {}).then(function (res) {
                if (settled) return;
                if (!res.ok) {
                    settled = true;
                    clearTimeout(timer);
                    /* 5xx → transient (retry); 4xx incl. 429 → not retried. */
                    reject({ transient: res.status >= 500, kind: 'http', status: res.status });
                    return;
                }
                res.json().then(function (json) {
                    if (settled) return;
                    settled = true;
                    clearTimeout(timer);
                    if (validateData(json)) resolve(json);
                    else reject({ transient: false, kind: 'invalid' });
                }, function () {
                    if (settled) return;
                    settled = true;
                    clearTimeout(timer);
                    reject({ transient: true, kind: 'parse' });   // malformed/truncated JSON
                });
            }, function () {
                if (settled) return;
                settled = true;
                clearTimeout(timer);
                reject({ transient: true, kind: 'network' });
            });
        });
    }

    function fetchValid(attempt) {
        attempt = attempt || 0;
        return fetchOnce().catch(function (err) {
            if (err && err.transient && attempt < MAX_RETRIES) {
                return delay(BACKOFF_MS * Math.pow(2, attempt)).then(function () {
                    return fetchValid(attempt + 1);
                });
            }
            throw err;
        });
    }

    function revalidate() {
        if (inflight) return inflight;                                   // dedupe
        var now = Date.now();
        if (now - lastAttempt < REVALIDATE_THROTTLE_MS) return null;     // no request storms
        lastAttempt = now;
        inflight = fetchValid().then(function (data) {
            writeCache(data);
            if (mount) render({ data: data, fetchedAt: Date.now(), stale: false });
        }).catch(function () {
            /* Silent: keep any previously rendered data; hide nothing that is
               already shown. No raw errors reach the UI. */
        }).then(function () {
            inflight = null;
        });
        return inflight;
    }

    /* ---------------- Rendering ---------------- */

    var mount = null;

    function iconHtml(name) {
        return '<span class="' + (ICON_COLOR[name] || 'tmw-cloud') + '">' + (ICONS[name] || ICONS.unknown) + '</span>';
    }

    function detail(iconKey, label, valueHtml) {
        return '<div class="tmw-detail"><span class="tmw-dlabel">' + MICONS[iconKey] +
            '<span>' + esc(label) + '</span></span><span class="tmw-dvalue">' + valueHtml + '</span></div>';
    }

    function precipNote(c) {
        if (isFiniteNum(c.precipitation) && c.precipitation > 0) {
            return t.precipNow + ' ' + fmtNum(c.precipitation, 1) + ' ' + t.mm;
        }
        if (isFiniteNum(c.snowfall) && c.snowfall > 0) {
            return t.snowNow + ' ' + fmtNum(c.snowfall, 1) + ' ' + t.cm;
        }
        return '';
    }

    /* One-line chip tooltip: current temp, condition (+precip note), feels-like,
       freshness — the same strings the details popover shows. */
    function chipTitle(entry, c, cond, note) {
        return [
            t.currentTemp + ' ' + t.city + ': ' + fmtDeg(c.temperature_2m),
            cond.label + (note ? ' (' + note + ')' : ''),
            t.feels + ': ' + fmtDeg(c.apparent_temperature),
            updatedLine(entry)
        ].join(' · ');
    }

    function render(entry) {
        if (!mount) return;
        var d = entry.data;
        var c = d.current;
        var dy = d.daily;
        var cond = describe(c.weather_code, c.is_day);
        var note = precipNote(c);
        var title = chipTitle(entry, c, cond, note);

        /* A) Minimal header chip — icon + current temperature only; a native
           tooltip carries the one-line summary. Full details in the popover. */
        var html = '<button type="button" class="tmw-chip" aria-haspopup="dialog"' +
            ' aria-expanded="false" title="' + esc(title) + '" aria-label="' + esc(title) + '">' +
            '<span class="tmw-chip-ico" aria-hidden="true">' + iconHtml(cond.icon) + '</span>' +
            '<span class="tmw-chip-temp">' + fmtDegShort(c.temperature_2m) + '</span>' +
            '</button>';

        /* B) Details popover — the same content blocks as the former card
           (freshness, current conditions, details, attribution): nothing
           invented, nothing removed, terminology unchanged. */
        html += '<div class="tmw-pop" role="dialog" aria-label="' + esc(t.city + ' — ' + t.detailsTitle) + '" hidden>';
        html += '<div class="tmw-card">';

        html += '<p class="tmw-updated">' + esc(updatedLine(entry)) + '</p>';

        /* Current conditions — the primary, visually dominant section */
        html += '<div class="tmw-hero">';
        html += '<div class="tmw-icon">' + iconHtml(cond.icon) + '</div>';
        html += '<div class="tmw-cityblock">' +
            '<h3 class="tmw-city">' + esc(t.city) + '</h3>' +
            '<p class="tmw-cond">' + esc(cond.label) + (note ? ' · ' + esc(note) : '') + '</p>' +
            '<p class="tmw-range">' +
            '<span>' + esc(t.highShort) + ': ' + fmtDegShort(dy.temperature_2m_max[0]) + '</span>' +
            '<span class="tmw-sep" aria-hidden="true">|</span>' +
            '<span>' + esc(t.lowShort) + ': ' + fmtDegShort(dy.temperature_2m_min[0]) + '</span>' +
            '</p></div>';
        html += '<div class="tmw-now">' +
            '<p class="tmw-temp" aria-label="' + esc(t.currentTemp + ' ' + t.city + ': ' + fmtDeg(c.temperature_2m)) + '">' +
            fmtDeg(c.temperature_2m) + '</p>' +
            '<p class="tmw-feels">' + esc(t.feels) + ': ' + fmtDeg(c.apparent_temperature) + '</p></div>';
        html += '</div>';

        /* Details — compact secondary metrics, each with label + unit */
        html += '<p class="tmw-sub">' + esc(t.detailsTitle) + '</p>';
        html += '<div class="tmw-details">';
        html += detail('drop', t.humidity, fmtNum(c.relative_humidity_2m, 0) + '٪');
        html += detail('wind', t.windSpeed, fmtNum(c.wind_speed_10m, 1) + ' ' + esc(t.kmh));
        html += detail('nav', t.windDir, windArrow(c.wind_direction_10m) + ' ' + esc(compass(c.wind_direction_10m)));
        html += detail('umbrella', t.precipProb, pct(dy.precipitation_probability_max[0]));
        html += '</div>';

        /* Provider attribution (CC BY 4.0) */
        html += '<p class="tmw-foot">' + esc(t.attribution) +
            ' <a href="https://open-meteo.com/" target="_blank" rel="noopener noreferrer">Open-Meteo</a></p>';

        html += '</div></div>';

        mount.hidden = false;
        mount.innerHTML = html;
    }

    /* ---------------- Chip ↔ popover behaviour ----------------
       Bound ONCE per mount (not per render): re-renders replace
       mount.innerHTML but never duplicate listeners. */

    function chipOf() { return mount.querySelector('.tmw-chip'); }
    function popOf() { return mount.querySelector('.tmw-pop'); }

    function closePopover() {
        var pop = popOf();
        var chip = chipOf();
        if (pop && !pop.hidden) pop.hidden = true;
        if (chip) chip.setAttribute('aria-expanded', 'false');
    }

    function togglePopover() {
        var pop = popOf();
        var chip = chipOf();
        if (!pop || !chip) return;
        var show = pop.hidden;
        pop.hidden = !show;
        chip.setAttribute('aria-expanded', show ? 'true' : 'false');
    }

    function bindChipBehaviour() {
        /* clicks inside the mount: chip toggles, popover stays, backdrop closes */
        mount.addEventListener('click', function (ev) {
            var target = ev && ev.target;
            if (!target || typeof target.closest !== 'function') return;
            if (target.closest('.tmw-chip')) return togglePopover();
            if (target.closest('.tmw-pop')) return;
            closePopover();
        });
        /* click anywhere outside the widget closes the popover */
        document.addEventListener('click', function (ev) {
            var target = ev && ev.target;
            if (target && mount.contains(target)) return;
            closePopover();
        });
        document.addEventListener('keydown', function (ev) {
            if (ev && ev.key === 'Escape') closePopover();
        });
    }

    /* ---------------- Lifecycle ---------------- */

    function isHomeVisible() {
        var home = document.getElementById('view-home');
        return !!(home && !home.classList.contains('hidden'));
    }

    function onActivity() {
        if (document.hidden) return;
        if (!isHomeVisible()) return;   // widget lives on the main view only
        var cached = readCache();
        if (!cached || cached.stale) revalidate();
    }

    function init() {
        mount = document.getElementById(MOUNT_ID);
        if (!mount) return;

        bindChipBehaviour();

        var cached = readCache();
        if (cached) render(cached);                 // instant paint from cache (no layout flash)
        if (!cached || cached.stale) revalidate();  // SWR: fill or refresh in background

        document.addEventListener('visibilitychange', onActivity);
        window.addEventListener('hashchange', onActivity);   // returning to home view
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
