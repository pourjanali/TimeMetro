#!/usr/bin/env python3
"""Bulk-replace hardcoded Tailwind color utilities in index.html with
semantic theme classes defined in theme.css. Safe, ordered, idempotent-ish:
refuses to run if semantic classes already present (double-run guard).
"""
import re
import sys
from pathlib import Path

PATH = Path("index.html")
html = PATH.read_text(encoding="utf-8")

if "theme.css" in html and "bg-app" in html:
    print("ALREADY CONVERTED — refusing double run", file=sys.stderr)
    sys.exit(1)

orig = html

# ---------------------------------------------------------------------------
# 1) Composite gradients / callouts (must run before generic replacements)
# ---------------------------------------------------------------------------
COMPOSITE = [
    # CTA banners
    ("bg-gradient-to-l from-[#229ED9]/15 via-gray-800/60 to-blue-600/10",
     "cta-telegram"),
    ("bg-gradient-to-l from-[#00B894]/15 via-gray-800/60 to-emerald-600/10",
     "cta-bale"),
    # Summary cards
    ("bg-gradient-to-br from-gray-800 to-gray-900", "summary-card"),
    # Footer
    ("bg-gradient-to-b from-gray-900 to-gray-950", "footer-surface"),
    # Logo wordmark
    ("bg-gradient-to-l from-blue-400 to-green-400 bg-clip-text text-transparent",
     "brand-title"),
    # noscript callout (full fragment)
    ("border-yellow-700 bg-yellow-900/30 p-4 text-center text-yellow-100",
     "callout-warning p-4 text-center"),
    # runtime error box (JS template string)
    ('bg-red-900 border border-red-700 text-red-100 px-4 py-3 rounded-lg',
     'callout-danger px-4 py-3 rounded-lg'),
]
for old, new in COMPOSITE:
    if old not in html:
        print(f"WARN composite not found: {old[:60]!r}", file=sys.stderr)
    html = html.replace(old, new)

# ---------------------------------------------------------------------------
# 2) Protect text-white strings that must STAY white (on brand/gradient bg)
# ---------------------------------------------------------------------------
KEEPS = [
    # CTA buttons
    ('bg-[#229ED9] px-4 py-2.5 text-sm font-medium text-white',
     'bg-[#229ED9] px-4 py-2.5 text-sm font-medium text-white'),  # no-op marker
    ('bg-[#00B894] px-4 py-2.5 text-sm font-medium text-white',
     'bg-[#00B894] px-4 py-2.5 text-sm font-medium text-white'),
    # Telegram icon inside blue chip
    ('<svg class="h-6 w-6 text-white" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">',
     '<svg class="h-6 w-6 text-white" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'),
    # Summary titles on blue/green gradient headers
    ('id="summary-dir-1-title" class="text-xl font-bold text-white text-center"',
     'id="summary-dir-1-title" class="text-xl font-bold text-white text-center"'),
    ('id="summary-dir-2-title" class="text-xl font-bold text-white text-center"',
     'id="summary-dir-2-title" class="text-xl font-bold text-white text-center"'),
    # Privacy badge on green gradient
    ('<h2 class="text-2xl font-bold text-white mb-2">✅',
     '<h2 class="text-2xl font-bold text-white mb-2">✅'),
    # Back-to-app buttons on solid blue
    ('bg-blue-600 hover:bg-blue-700 text-white font-medium',
     'bg-blue-600 hover:bg-blue-700 text-white font-medium'),
    # JS next-train cells on solid blue/green
    ('"bg-blue-600 text-white shadow-lg scale-105"',
     '"bg-blue-600 text-white shadow-lg scale-105"'),
    ('"bg-green-600 text-white shadow-lg scale-105"',
     '"bg-green-600 text-white shadow-lg scale-105"'),
]
placeholders = []
for i, (old, new) in enumerate(KEEPS):
    token = f"@@KEEPTW{i}@@"
    if old in html:
        html = html.replace(old, token)
        placeholders.append((token, new))
    else:
        print(f"WARN keep-not-found: {old[:60]!r}", file=sys.stderr)

# ---------------------------------------------------------------------------
# 3) Hover variants BEFORE their base colors (substring safety)
# ---------------------------------------------------------------------------
ORDERED = [
    ("hover:bg-gray-700", "hover:bg-surface-3"),
    ("hover:text-blue-400", "hover:text-info"),
    ("hover:text-green-400", "hover:text-success"),
    ("hover:text-purple-400", "hover:text-purple"),

    # Backgrounds (longest / most specific first)
    ("bg-gray-900/95", "bg-header"),
    ("bg-gray-800/50", "bg-surface-50"),
    ("bg-gray-800/30", "bg-surface-30"),
    ("bg-gray-700/50", "bg-surface-2-50"),
    ("bg-gray-800", "bg-surface"),
    ("bg-gray-700", "bg-surface-2"),
    ("bg-gray-900", "bg-app"),

    # Borders (specific first)
    ("border-gray-700/50", "border-card"),
    ("border-gray-600", "border-strong"),
    ("border-gray-700", "border-card"),
    ("border-gray-800", "border-card"),

    # Direction accents
    ("text-blue-300", "text-dir1"),
    ("text-blue-200", "text-dir1-soft"),
    ("text-green-300", "text-dir2"),
    ("text-green-200", "text-dir2-soft"),

    # Status / semantic colors
    ("text-blue-400", "text-info"),
    ("text-green-400", "text-success"),
    ("text-red-400", "text-danger"),
    ("text-yellow-400", "text-warning"),
    ("text-purple-400", "text-purple"),
    ("text-orange-400", "text-orange"),

    # Gray text ramp
    ("text-gray-100", "text-primary"),
    ("text-gray-200", "text-primary"),
    ("text-gray-300", "text-secondary"),
    ("text-gray-400", "text-muted"),
    ("text-gray-500", "text-muted"),

    # Remaining text-white → primary (keepers already tokenized)
    ("text-white", "text-primary"),
]
for old, new in ORDERED:
    html = html.replace(old, new)

# ---------------------------------------------------------------------------
# 4) Restore protected white strings
# ---------------------------------------------------------------------------
for token, original in placeholders:
    html = html.replace(token, original)

# ---------------------------------------------------------------------------
# Report leftovers that should not remain
# ---------------------------------------------------------------------------
LEFTOVER_PATTERNS = [
    r'bg-gray-\d', r'text-gray-\d', r'border-gray-\d',
    r'from-gray-\d', r'to-gray-\d', r'via-gray-\d',
    r'bg-yellow-900', r'bg-red-900', r'text-yellow-100', r'text-red-100',
    r'border-yellow-700', r'border-red-700',
]
problems = []
for pat in LEFTOVER_PATTERNS:
    for m in re.finditer(pat, html):
        line = html.count("\n", 0, m.start()) + 1
        problems.append(f"  L{line}: {m.group(0)}")

# text-white must only remain inside the protected contexts
for m in re.finditer(r"text-white", html):
    line = html.count("\n", 0, m.start()) + 1
    ctx = html[max(0, m.start() - 90):m.start() + 10].replace("\n", " ")
    problems.append(f"  L{line} text-white …{ctx[-70:]}")

if problems:
    print("LEFTOVERS:")
    print("\n".join(problems))
else:
    print("No leftover hardcoded gray/status utilities.")

PATH.write_text(html, encoding="utf-8")
print(f"OK — {orig.count(chr(10)) + 1} lines processed, "
      f"{sum(orig.count(p) for p in ['bg-gray-', 'text-gray-', 'border-gray-'])} gray utilities mapped.")
