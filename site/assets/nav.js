(function () {
  const header = document.querySelector('.site-head');
  if (!header) return;
  const inner = header.querySelector('.header-inner');
  const button = header.querySelector('.menu-button');
  const menu = header.querySelector('.site-menu');
  if (!inner || !button || !menu) return;

  const supportsPopover = 'popover' in HTMLElement.prototype;

  function isOpen() {
    if (supportsPopover) {
      try { return menu.matches(':popover-open'); } catch (_) { return false; }
    }
    return menu.classList.contains('is-open');
  }

  function setOpen(open) {
    if (supportsPopover) {
      if (open) menu.showPopover();
      else menu.hidePopover();
    } else {
      menu.classList.toggle('is-open', open);
    }
    button.setAttribute('aria-expanded', String(open));
  }

  function sync() {
    header.classList.add('is-measuring');
    const wasOpen = isOpen();
    header.classList.add('is-wide');
    const wide = inner.scrollWidth <= inner.clientWidth;
    header.classList.toggle('is-wide', wide);

    if (wide) {
      if (menu.hasAttribute('popover')) menu.removeAttribute('popover');
      if (!supportsPopover) menu.classList.remove('is-open');
      button.setAttribute('aria-expanded', 'false');
    } else if (supportsPopover && !menu.hasAttribute('popover')) {
      menu.setAttribute('popover', 'auto');
      if (wasOpen) menu.showPopover();
    }

    requestAnimationFrame(() => header.classList.remove('is-measuring'));
  }

  if (supportsPopover) {
    menu.addEventListener('toggle', () => {
      button.setAttribute('aria-expanded', String(menu.matches(':popover-open')));
    });
  } else {
    button.addEventListener('click', () => setOpen(!isOpen()));
    document.addEventListener('click', (event) => {
      if (!isOpen()) return;
      if (!menu.contains(event.target) && !button.contains(event.target)) setOpen(false);
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && isOpen()) {
        setOpen(false);
        button.focus();
      }
    });
  }

  menu.addEventListener('click', (event) => {
    if (event.target.closest('a') && isOpen()) setOpen(false);
  });

  sync();
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(sync);

  let lastWidth = inner.clientWidth;
  const observer = new ResizeObserver(() => {
    const width = inner.clientWidth;
    if (header.classList.contains('is-wide') || width > lastWidth) sync();
    lastWidth = width;
  });
  observer.observe(inner);
  observer.observe(menu);
})();
