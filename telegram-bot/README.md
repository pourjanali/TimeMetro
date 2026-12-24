# 🤖 TimeMetro Telegram Bot

ربات تلگرام و بله برنامه مترو تبریز — نمایش زمان حرکت قطارها بر اساس ایستگاه انتخابی.
**@TimeMetro_ir_Bot** (تلگرام) · **@TimeMetro_ir_Bot** (بله)

## 📱 پلتفرم‌ها

| پلتفرم | Base URL | قالب متن | مسیر webhook | توکن |
|---|---|---|---|---|
| تلگرام | `api.telegram.org` | HTML (`parse_mode`) | `/webhook` | `TELEGRAM_BOT_TOKEN` |
| بله | `tapi.bale.ai` | Markdown (بدون parse_mode) | `/webhook/bale` | `BALE_BOT_TOKEN` (اختیاری) |

هسته منطق (جدول، ایستگاه، کیبورد) مشترک است؛ لایه `bot/platform.py`
تبدیل HTML→Markdown و انتخاب API base را انجام می‌دهد. تا وقتی
`BALE_BOT_TOKEN` ست نشده، مسیر بله 404 برمی‌گرداند.

دو حالت اجرا دارد:

| حالت | کاربرد | ورودی |
|---|---|---|
| 🖥 **Local (long polling)** | توسعه و تست سریع | `python -m bot` |
| ☁️ **Serverless (webhook)** | تولید — Cloudflare Workers | `worker.py` |

## ✨ امکانات

- 📱 فهرست ۱۸ ایستگاه با دکمه اینلاین (۲ ستونه)
- ⏰ نمایش **سه قطار بعدی** هر مسیر به همراه شمارش معکوس
- 📅 جدول کامل (قطار بعدی ➡️، گذشته خط‌خورده)
- 📆 تشخیص **خودکار روز عادی/تعطیل** (جمعه + تعطیلات شمسی ثابت + `holidays.json`)
- ↔️ عوض دستی نوع روز — **کاملاً stateless** (وضعیت در `callback_data`)
- 🔢 اعداد فارسی و تاریخ شمسی
- 📡 داده از `index.html` (تک‌منبع حقیقت) → در build به `bot/timetables.py` تبدیل می‌شود

## 🧪 تست (بدون شبکه)

```bash
.venv/bin/python telegram-bot/tests/test_bot.py
```

## ⚙️ CI/CD با GitHub Actions

ورک‌فلوی `.github/workflows/bot-ci.yml` دو job دارد:

| Job | کی اجرا می‌شود | چه می‌کند |
|---|---|---|
| **Unit tests** | هر push/PR به فایل‌های مرتبط | ۱۷ تست + بررسی هم‌گامی `timetables.py` با `index.html` |
| **Deploy Worker** | push به `main` یا **Run workflow دستی** | تست → deploy به Cloudflare → health check → ثبت webhook |

### Secrets مورد نیاز (Settings → Secrets and variables → Actions)

| Secret | اجباری؟ | توضیح |
|---|---|---|
| `CLOUDFLARE_API_TOKEN` | ✅ | توکن با مجوز Workers (Edit) از Cloudflare dashboard |
| `CLOUDFLARE_ACCOUNT_ID` | ✅ | شناسه حساب Cloudflare |
| `TELEGRAM_BOT_TOKEN` | ✅ | توکن @BotFather |
| `WEBHOOK_SECRET` | ⬜ | هدر امنیتی webhook (توصیه‌شده) |

### اجرا برای تست

1. Secrets را در ریپو تنظیم کنید
2. سربرگ **Actions** → **TimeMetro Bot CI/CD** → **Run workflow**
3. تیک `deploy` (و در صورت نیاز `set_webhook`) را بزنید → **Run workflow**

> push به شاخه‌های `arena/**` فقط job تست را اجرا می‌کند؛ deploy فقط از `main`
> یا Run workflow دستی انجام می‌شود.

## 🖥 حالت local (توسعه)

```bash
cp telegram-bot/.env.example telegram-bot/.env
#   TELEGRAM_BOT_TOKEN=... از @BotFather

.venv/bin/python -m bot     # از ریشه repo یا telegram-bot/
```

## ☁️ حالت serverless (Cloudflare Workers)

پیش‌نیازها: حساب Cloudflare، [`uv`](https://docs.astral.sh/uv/)

```bash
cd telegram-bot

# ۱) نصب (یک بار)
uv sync

# ۲) رمزها (هر دو Worker secret هستند — در git نیستند)
uv run pywrangler secret put TELEGRAM_BOT_TOKEN    # توکن @BotFather
uv run pywrangler secret put WEBHOOK_SECRET        # اختیاری ولی توصیه‌شده

# ۳) deploy
uv run pywrangler deploy
#  → مثلاً: https://timemetro-bot.<account>.workers.dev

# ۴) ثبت webhook در تلگرام
export TELEGRAM_BOT_TOKEN=...
export WEBHOOK_URL=https://timemetro-bot.<account>.workers.dev/webhook
export WEBHOOK_SECRET=...same as step 2...
.venv/bin/python telegram-bot/scripts/set_webhook.py
```

### بررسی سلامت

```bash
curl https://timemetro-bot.<account>.workers.dev/health
# → {"ok": true, "stations": 18}
```

### اگر جدول زمانی عوض شد

```bash
# از ریشه repo (index.html منبع حقیقت است):
.venv/bin/python tools/generate_timetables.py
cd telegram-bot && uv run pywrangler deploy
```

## 📁 ساختار

```
telegram-bot/
├── bot/
│   ├── __main__.py      # حالت local — polling با PTB
│   ├── data.py          # پارس CSV (index.html یا timetables.py)
│   ├── schedule.py      # تشخیص روز + قطار بعدی + قالب فارسی
│   ├── messages.py      # سازنده پیام (مشترک local/serverless)
│   ├── keyboards.py     # لایه‌بندی دکمه‌ها (callback_data stateless)
│   ├── webhook.py       # هسته webhook — بدون وابستگی به PTB
│   └── timetables.py    # AUTO-GENERATED از index.html
├── worker.py            # ورودی Cloudflare Worker
├── wrangler.toml        # پیکربندی Worker
├── scripts/set_webhook.py
├── tests/test_bot.py    # ۱۷ تست بدون شبکه
├── holidays.json        # تعطیلات قمری — سالانه به‌روز شود
├── pyproject.toml / .env.example
```

## 📅 تعطیلات

- جمعه + تعطیلات ثابت شمسی: **خودکار**
- تعطیلات قمری: در `holidays.json` ثبت کنید:

```json
{ "dates": ["2026-03-20", "2026-03-21"] }
```

## 🔐 امنیت

- توکن و `WEBHOOK_SECRET` فقط به‌صورت Worker secret (یا `.env` محلی) — `.gitignore`
- در حالت webhook، اگر `WEBHOOK_SECRET` تنظیم شود، هر درخواست باید هدر
  `X-Telegram-Bot-Api-Secret-Token` درست را بفرستد
- callback_data کاملاً stateless — هیچ حالتی سمت سرور نگهداری نمی‌شود
