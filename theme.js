/* ============================================================================
   TimeMetro — Theme controller (Light · Dark · System)
   ----------------------------------------------------------------------------
   Storage key : timemetro-theme   values: "light" | "dark" | "system"
   Resolution  : explicit choice wins; "system"/absent follows
                 prefers-color-scheme; undeterminable → light.
   The first-paint resolution happens in the inline head script (FOUC guard);
   this file wires the switcher UI, persistence and live OS sync.
   ========================================================================== */
(function () {
  'use strict';

  var STORAGE_KEY = 'timemetro-theme';
  var VALID = { light: true, dark: true, system: true };

  var root = document.documentElement;
  var mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  var menuOpen = false;

  /* ---------------------------------------------------------------- state */

  function getStoredMode() {
    try {
      var v = localStorage.getItem(STORAGE_KEY);
      return VALID[v] ? v : 'system';
    } catch (e) {
      return 'system';
    }
  }

  function resolveTheme(mode) {
    if (mode === 'light' || mode === 'dark') return mode;
    // system (or storage unavailable)
    if (mq && typeof mq.matches === 'boolean') return mq.matches ? 'dark' : 'light';
    return 'light'; // preference undeterminable → light
  }

  /* --------------------------------------------------------------- apply */

  function applyMode(mode, persist) {
    if (!VALID[mode]) mode = 'system';
    var theme = resolveTheme(mode);

    root.setAttribute('data-theme', theme);
    root.setAttribute('data-theme-mode', mode);
    root.style.colorScheme = theme;

    // Keep the browser chrome / theme-color meta in sync
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', theme === 'dark' ? '#111827' : '#F5F7FA');

    if (persist) {
      try { localStorage.setItem(STORAGE_KEY, mode); } catch (e) { /* private mode */ }
    }

    syncSwitcherUI(mode);
    document.dispatchEvent(new CustomEvent('timemetro:themechange', {
      detail: { mode: mode, theme: theme }
    }));
  }

  /* ------------------------------------------------------- OS preference */

  function onSystemChange() {
    // Only follow the OS when the user has not chosen light/dark explicitly.
    if (getStoredMode() === 'system') applyMode('system', false);
  }

  if (mq) {
    if (mq.addEventListener) mq.addEventListener('change', onSystemChange);
    else if (mq.addListener) mq.addListener(onSystemChange); // Safari < 14
  }

  /* ----------------------------------------------------------- switcher */

  var toggleBtn = null;
  var menuEl = null;

  function buildSwitcher(mount) {
    mount.classList.add('theme-switcher');
    mount.innerHTML =
      '<button type="button" class="theme-toggle" aria-haspopup="menu" aria-expanded="false"' +
      ' aria-label="انتخاب حالت نمایش" title="حالت نمایش">' +
        '<svg class="icon-light" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
          '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32l1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32l1.41-1.41"/>' +
        '</svg>' +
        '<svg class="icon-dark" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
          '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>' +
        '</svg>' +
        '<svg class="icon-system" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
          '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8m-4-4v4"/>' +
        '</svg>' +
      '</button>' +
      '<div class="theme-menu" role="menu" aria-label="حالت نمایش" hidden>' +
        menuItem('light',  'خورشید', 'روشن') +
        menuItem('dark',   'مهتاب', 'تیره') +
        menuItem('system', 'صفحه‌نمایش', 'سیستم') +
      '</div>';

    toggleBtn = mount.querySelector('.theme-toggle');
    menuEl = mount.querySelector('.theme-menu');

    toggleBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      setMenuOpen(!menuOpen);
    });

    menuEl.addEventListener('click', function (e) {
      var item = e.target.closest('[data-mode]');
      if (!item) return;
      applyMode(item.getAttribute('data-mode'), true);
      setMenuOpen(false);
      toggleBtn.focus();
    });

    // Keyboard: Escape closes, arrows move between items
    menuEl.addEventListener('keydown', function (e) {
      var items = Array.prototype.slice.call(menuEl.querySelectorAll('.theme-menu-item'));
      var idx = items.indexOf(document.activeElement);
      if (e.key === 'Escape') { setMenuOpen(false); toggleBtn.focus(); }
      else if (e.key === 'ArrowDown') { e.preventDefault(); items[(idx + 1) % items.length].focus(); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); items[(idx - 1 + items.length) % items.length].focus(); }
      else if (e.key === 'Home') { e.preventDefault(); items[0].focus(); }
      else if (e.key === 'End') { e.preventDefault(); items[items.length - 1].focus(); }
    });

    document.addEventListener('click', function (e) {
      if (menuOpen && !mount.contains(e.target)) setMenuOpen(false);
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && menuOpen) { setMenuOpen(false); toggleBtn.focus(); }
    });

    syncSwitcherUI(getStoredMode());
  }

  function menuItem(mode, iconLabel, label) {
    return '<button type="button" role="menuitemradio" class="theme-menu-item" data-mode="' + mode + '" aria-checked="false">' +
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        (mode === 'light'
          ? '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.41 1.41m11.32 11.32l1.41 1.41M2 12h2m16 0h2M4.93 19.07l1.41-1.41m11.32-11.32l1.41-1.41"/>'
          : mode === 'dark'
          ? '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>'
          : '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8m-4-4v4"/>') +
      '</svg>' +
      '<span>' + label + '</span>' +
      '<svg class="check" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
        '<path d="M20 6L9 17l-5-5"/>' +
      '</svg>' +
      '</button>';
  }

  function setMenuOpen(open) {
    menuOpen = open;
    if (!menuEl || !toggleBtn) return;
    menuEl.hidden = !open;
    toggleBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) {
      var checked = menuEl.querySelector('[aria-checked="true"]') || menuEl.querySelector('.theme-menu-item');
      if (checked) checked.focus();
    }
  }

  function syncSwitcherUI(mode) {
    if (!menuEl) return;
    var items = menuEl.querySelectorAll('.theme-menu-item');
    for (var i = 0; i < items.length; i++) {
      items[i].setAttribute(
        'aria-checked',
        items[i].getAttribute('data-mode') === mode ? 'true' : 'false'
      );
    }
  }

  /* ---------------------------------------------------------------- boot */

  function boot() {
    // Re-assert the resolved mode (head script already set data-theme);
    // keeps data-theme-mode + theme-color meta consistent on every page.
    applyMode(getStoredMode(), false);

    var mounts = document.querySelectorAll('[data-theme-switcher]');
    for (var i = 0; i < mounts.length; i++) buildSwitcher(mounts[i]);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }

  // Public hook (optional, for tests / console)
  window.TimeMetroTheme = {
    get: getStoredMode,
    set: function (mode) { applyMode(mode, true); },
    resolve: resolveTheme
  };
})();
