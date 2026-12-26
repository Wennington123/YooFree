(function () {
  var root = document.documentElement;
  var media = window.matchMedia('(prefers-color-scheme: dark)');
  var buttons = document.querySelectorAll('[data-theme-toggle]');
  var meta = document.querySelector('meta[name="theme-color"]');

  function stored() {
    try { return localStorage.getItem('yf-theme'); } catch (e) { return null; }
  }

  function effective() {
    var s = stored();
    if (s === 'light' || s === 'dark') return s;
    return media.matches ? 'dark' : 'light';
  }

  function apply(theme) {
    root.dataset.theme = theme;
    buttons.forEach(function (btn) {
      var dark = theme === 'dark';
      btn.setAttribute('aria-label', dark ? 'Mudar para tema claro' : 'Mudar para tema escuro');
      btn.setAttribute('title', dark ? 'Mudar para tema claro' : 'Mudar para tema escuro');
      btn.setAttribute('aria-pressed', String(dark));
    });
    if (meta) {
      meta.setAttribute('content', dark ? '#121418' : '#f4f2ec');
    }
  }

  buttons.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var next = root.dataset.theme === 'dark' ? 'light' : 'dark';
      try { localStorage.setItem('yf-theme', next); } catch (e) {}
      apply(next);
    });
  });

  media.addEventListener('change', function () {
    if (!stored()) apply(effective());
  });

  apply(effective());
})();
