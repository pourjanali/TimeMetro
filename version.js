/* ============================================================================
   TimeMetro — single source of truth for the app version.
   ----------------------------------------------------------------------------
   The version number lives ONLY here (TIMEMETRO_VERSION). Every element with
   the attribute [data-timemetro-version] receives the current version rendered
   into it — Persian digits by default; set data-version-format="latin" on an
   element to opt out of the digit conversion.
   Loaded with `defer` on index.html and changelog.html (after theme.js), so it
   runs right after the DOM is parsed without blocking first paint.
   ========================================================================== */
(function () {
    'use strict';

    var TIMEMETRO_VERSION = '2.2.0';

    function toPersianDigits(value) {
        var digits = ['۰', '۱', '۲', '۳', '۴', '۵', '۶', '۷', '۸', '۹'];
        return String(value).replace(/[0-9]/g, function (d) { return digits[Number(d)]; });
    }

    function render() {
        var mounts = document.querySelectorAll('[data-timemetro-version]');
        for (var i = 0; i < mounts.length; i++) {
            var el = mounts[i];
            var latin = el.getAttribute('data-version-format') === 'latin';
            el.textContent = latin ? TIMEMETRO_VERSION : toPersianDigits(TIMEMETRO_VERSION);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', render);
    } else {
        render();
    }
})();
