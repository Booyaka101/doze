'use strict';
(function () {
  const STORAGE_KEY = 'booyaka:theme';
  const root = document.documentElement;
  const media = window.matchMedia('(prefers-color-scheme: dark)');

  function readStored() {
    try {
      const value = window.localStorage.getItem(STORAGE_KEY);
      return value === 'light' || value === 'dark' ? value : null;
    } catch {
      return null;
    }
  }

  function writeStored(theme) {
    try {
      window.localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      /* Storage may be unavailable in strict privacy contexts. */
    }
  }

  function applyTheme(theme) {
    const resolved = theme === 'dark' || theme === 'light' ? theme : (media.matches ? 'dark' : 'light');
    root.dataset.theme = resolved;
    const meta = document.querySelector('meta[name="color-scheme"]');
    if (meta) {
      meta.setAttribute('content', theme === 'dark' || theme === 'light' ? theme : 'light dark');
    }
    const label = resolved === 'dark' ? 'Switch to light theme' : 'Switch to dark theme';
    document.querySelectorAll('[data-theme-toggle]').forEach(btn => {
      btn.setAttribute('aria-label', label);
      btn.setAttribute('aria-pressed', resolved === 'dark' ? 'true' : 'false');
      btn.title = label;
    });
  }

  if (new URLSearchParams(window.location.search).get('embed') === '1') {
    root.dataset.embed = '1';
  }

  applyTheme(readStored());

  media.addEventListener('change', () => {
    if (!readStored()) applyTheme(null);
  });

  window.addEventListener('storage', event => {
    if (event.key === STORAGE_KEY) applyTheme(readStored());
  });

  window.addEventListener('message', event => {
    if (event.origin !== window.location.origin) return;
    if (event.data?.type === 'booyaka:theme' && (event.data.theme === 'light' || event.data.theme === 'dark')) {
      writeStored(event.data.theme);
      applyTheme(event.data.theme);
    }
  });

  function toggleTheme() {
    const current = root.dataset.theme === 'dark' ? 'dark' : 'light';
    const next = current === 'dark' ? 'light' : 'dark';
    writeStored(next);
    applyTheme(next);
  }

  function isTypingTarget(target) {
    if (!target || !(target instanceof HTMLElement)) return false;
    const tag = target.tagName;
    return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target.isContentEditable;
  }

  function closeShortcuts() {
    const pop = document.getElementById('shortcuts-popover');
    if (pop) pop.hidden = true;
    document.querySelectorAll('[data-shortcuts-toggle]').forEach(btn => {
      btn.setAttribute('aria-expanded', 'false');
    });
  }

  function toggleShortcuts() {
    const pop = document.getElementById('shortcuts-popover');
    if (!pop) return;
    const willOpen = pop.hidden;
    pop.hidden = !willOpen;
    document.querySelectorAll('[data-shortcuts-toggle]').forEach(btn => {
      btn.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    });
  }

  function bindUi() {
    applyTheme(readStored());

    document.querySelectorAll('[data-theme-toggle]').forEach(btn => {
      btn.addEventListener('click', toggleTheme);
    });

    document.querySelectorAll('[data-shortcuts-toggle]').forEach(btn => {
      btn.addEventListener('click', event => {
        event.stopPropagation();
        toggleShortcuts();
      });
    });

    const closeBtn = document.querySelector('#shortcuts-popover [data-shortcuts-close]');
    if (closeBtn) closeBtn.addEventListener('click', closeShortcuts);

    document.addEventListener('click', event => {
      const pop = document.getElementById('shortcuts-popover');
      if (!pop || pop.hidden) return;
      if (!pop.contains(event.target) && !event.target.closest?.('[data-shortcuts-toggle]')) {
        closeShortcuts();
      }
    });

    document.addEventListener('keydown', event => {
      if (event.key === 'Escape') {
        const pop = document.getElementById('shortcuts-popover');
        if (pop && !pop.hidden) {
          event.preventDefault();
          closeShortcuts();
        }
        return;
      }

      if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
        const candidates = (root.dataset.primaryCta || '').split(',').map(s => s.trim()).filter(Boolean);
        for (const id of candidates) {
          const el = document.getElementById(id);
          if (el && !el.disabled && el.offsetParent !== null) {
            event.preventDefault();
            el.click();
            return;
          }
        }
        return;
      }

      if (isTypingTarget(event.target) || event.ctrlKey || event.metaKey || event.altKey) return;

      if (event.key === '?') {
        event.preventDefault();
        toggleShortcuts();
        return;
      }

      if (event.key === '/') {
        const selectors = (root.dataset.focusSearch || '').split(',').map(s => s.trim()).filter(Boolean);
        for (const selector of selectors) {
          const el = document.querySelector(selector);
          if (el && !el.disabled && el.offsetParent !== null) {
            event.preventDefault();
            el.focus();
            if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) el.select?.();
            return;
          }
        }
      }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', bindUi, { once: true });
  } else {
    bindUi();
  }
})();
