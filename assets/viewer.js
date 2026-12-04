/* Claude Wrapped — viewer: navigation, count-up, and the story card (1080 x 1920 PNG). */
(function () {
  var D = window.WRAPPED || {};
  var FR = D.lang === 'fr';
  var stage = document.getElementById('stage');
  var slides = Array.prototype.slice.call(stage.querySelectorAll('section'));
  var bars = document.getElementById('bars');
  var hint = document.getElementById('hint');
  var cur = 0;
  slides.forEach(function () { bars.appendChild(document.createElement('i')); });

  function fit() {
    var s = Math.min(window.innerWidth / 1920, window.innerHeight / 1080);
    stage.style.setProperty('--s', s);
  }
  window.addEventListener('resize', fit);
  fit();

  var nf = new Intl.NumberFormat(FR ? 'fr-FR' : 'en-US');
  function fmt(n) {
    var s = nf.format(n);
    return FR ? s.replace(/[   ]/g, ' ') : s;
  }
  var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function countUp(el) {
    var to = parseFloat(el.getAttribute('data-count'));
    if (!isFinite(to)) return;
    var pre = el.getAttribute('data-pre') || '', suf = el.getAttribute('data-suf') || '';
    var final = el.textContent, t0 = null, dur = 1100;
    el.textContent = pre + fmt(0) + suf;
    function step(t) {
      if (!t0) t0 = t;
      var k = Math.min(1, (t - t0) / dur);
      k = 1 - Math.pow(1 - k, 3);
      el.textContent = k >= 1 ? final : pre + fmt(Math.round(to * k)) + suf;
      if (k < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  function show(i) {
    i = Math.max(0, Math.min(slides.length - 1, i));
    slides.forEach(function (s, j) { s.classList.toggle('active', j === i); });
    Array.prototype.forEach.call(bars.children, function (b, j) { b.classList.toggle('on', j <= i); });
    cur = i;
    if (!reduced) Array.prototype.forEach.call(slides[i].querySelectorAll('[data-count]'), countUp);
    try { history.replaceState(null, '', '#' + (i + 1)); } catch (e) {}
  }
  function next() { show(cur + 1); }
  function prev() { show(cur - 1); }

  document.addEventListener('keydown', function (e) {
    if (document.getElementById('modal')) { if (e.key === 'Escape') closeModal(); return; }
    var k = e.key;
    if (k === 'ArrowRight' || k === ' ' || k === 'PageDown' || k === 'Enter') { e.preventDefault(); next(); }
    else if (k === 'ArrowLeft' || k === 'PageUp') { e.preventDefault(); prev(); }
    else if (k === 'Home') show(0);
    else if (k === 'End') show(slides.length - 1);
    else if (k === 'i' || k === 'I') document.body.classList.toggle('notes');
    else if (k === 'f' || k === 'F') {
      if (document.fullscreenElement) document.exitFullscreen(); else if (document.documentElement.requestFullscreen) document.documentElement.requestFullscreen();
    }
  });
  document.addEventListener('click', function (e) {
    if (e.target.closest && e.target.closest('button, a, #modal')) return;
    if (e.clientX < window.innerWidth * 0.3) prev(); else next();
  });
  var tx = null;
  document.addEventListener('touchstart', function (e) { tx = e.touches[0].clientX; }, { passive: true });
  document.addEventListener('touchend', function (e) {
    if (tx === null) return;
    var dx = e.changedTouches[0].clientX - tx; tx = null;
    if (Math.abs(dx) > 40) { if (dx < 0) next(); else prev(); }
  }, { passive: true });

  setTimeout(function () { if (hint) hint.style.opacity = 0; }, 6000);
  var start = parseInt((location.hash || '').slice(1), 10);
  show(isFinite(start) && start > 0 ? start - 1 : 0);

  /* ---------- story card ---------- */
  function circle(g, x, y, r, c) { g.fillStyle = c; g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill(); }
  function rrect(g, x, y, w, h, r, c) {
    g.fillStyle = c; g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r);
    g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); g.fill();
  }
  function fitFont(g, text, maxW, size, weight, family) {
    var s = size;
    do { g.font = weight + ' ' + s + 'px ' + family; s -= 2; } while (g.measureText(text).width > maxW && s > 20);
  }
  function wrap(g, text, x, y, maxW, lh, maxLines) {
    var words = text.split(' '), line = '', n = 0;
    for (var i = 0; i < words.length; i++) {
      var t = line ? line + ' ' + words[i] : words[i];
      if (g.measureText(t).width > maxW && line) {
        g.fillText(line, x, y); y += lh; n++; line = words[i];
        if (maxLines && n >= maxLines - 1) { line = words.slice(i).join(' '); break; }
      } else line = t;
    }
    while (g.measureText(line).width > maxW && line.length > 3) line = line.slice(0, -2) + '…';
    g.fillText(line, x, y);
    return y + lh;
  }
  var HEAD = "'Bricolage Grotesque', 'Avenir Next', 'Helvetica Neue', Arial, sans-serif", BODY = "'DM Sans', Arial, sans-serif";

  function loadImg(svg) {
    return new Promise(function (ok) {
      if (!svg) return ok(null);
      var im = new Image();
      im.onload = function () { ok(im); };
      im.onerror = function () { ok(null); };
      im.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    });
  }
  function centered(g, text, y, maxW, lh, maxLines) {
    var words = String(text || '').split(' '), lines = [], line = '';
    for (var i = 0; i < words.length; i++) {
      var t = line ? line + ' ' + words[i] : words[i];
      if (g.measureText(t).width > maxW && line) { lines.push(line); line = words[i]; } else line = t;
    }
    if (line) lines.push(line);
    if (maxLines && lines.length > maxLines) { lines = lines.slice(0, maxLines); lines[maxLines - 1] += '…'; }
    g.textAlign = 'center';
    lines.forEach(function (l, k) { g.fillText(l, 540, y + k * lh); });
    g.textAlign = 'left';
    return y + lines.length * lh;
  }

  function drawCard(charImg) {
    var C = D.card || {};
    var c = document.createElement('canvas'); c.width = 1080; c.height = 1920;
    var g = c.getContext('2d');
    g.fillStyle = '#16120E'; g.fillRect(0, 0, 1080, 1920);
    circle(g, 1010, 120, 230, '#FF6B3D');
    circle(g, 860, 300, 26, '#A893F8');
    g.textBaseline = 'alphabetic';
    g.fillStyle = '#FF6B3D'; g.font = '700 32px ' + BODY;
    if ('letterSpacing' in g) g.letterSpacing = '5px';
    g.fillText((C.eyebrow || 'CLAUDE WRAPPED').toUpperCase(), 84, 150);
    if ('letterSpacing' in g) g.letterSpacing = '0px';
    g.fillStyle = '#F7F1E7'; fitFont(g, C.title || '', 640, 130, '800', HEAD);
    g.fillText(C.title || '', 78, 280);
    g.fillStyle = '#BDB3A6'; g.font = '400 40px ' + BODY;
    g.fillText(C.subtitle || '', 84, 346);
    /* the character, on a cream disc */
    circle(g, 540, 650, 250, '#F7F1E7');
    if (charImg) { g.imageSmoothingEnabled = false; g.drawImage(charImg, 270, 410, 540, 493); g.imageSmoothingEnabled = true; }
    g.fillStyle = '#FF6B3D'; g.font = '700 30px ' + BODY;
    if ('letterSpacing' in g) g.letterSpacing = '5px';
    g.textAlign = 'center'; g.fillText((C.profileLabel || '').toUpperCase(), 540, 976); g.textAlign = 'left';
    if ('letterSpacing' in g) g.letterSpacing = '0px';
    g.fillStyle = '#F7F1E7'; fitFont(g, C.profile || '', 940, 92, '800', HEAD);
    g.textAlign = 'center'; g.fillText(C.profile || '', 540, 1066); g.textAlign = 'left';
    g.fillStyle = '#BDB3A6'; g.font = '400 36px ' + BODY;
    centered(g, C.tagline || '', 1124, 900, 46, 2);
    var y = 1300;
    if (C.money) {
      g.fillStyle = '#FF6B3D'; fitFont(g, C.money, 900, 120, '800', HEAD);
      g.fillText(C.money, 78, y);
      g.fillStyle = '#F7F1E7'; g.font = '400 34px ' + BODY;
      g.fillText(C.moneyLabel || '', 84, y + 52);
      y += 96;
    } else y = 1240;
    var stats = (C.stats || []).slice(0, 4);
    var rows = Math.ceil(stats.length / 2);
    rrect(g, 72, y, 936, 40 + rows * 170, 44, '#F7F1E7');
    for (var i = 0; i < stats.length; i++) {
      var col = i % 2, row = Math.floor(i / 2);
      var x = 136 + col * 440, yy = y + 84 + row * 170;
      g.fillStyle = '#5A5048'; g.font = '400 30px ' + BODY; g.fillText(stats[i][0], x, yy);
      g.fillStyle = i === 0 ? '#B83A0E' : '#16120E'; fitFont(g, stats[i][1], 380, 72, '700', HEAD);
      g.fillText(stats[i][1], x, yy + 76);
    }
    g.textAlign = 'center';
    if (C.creditLabel) {
      g.fillStyle = '#BDB3A6'; g.font = '400 30px ' + BODY; g.fillText(C.creditLabel, 540, 1834);
      g.fillStyle = '#F7F1E7'; fitFont(g, C.creditLink || '', 900, 38, '700', BODY); g.textAlign = 'center';
      g.fillText(C.creditLink || '', 540, 1880);
    } else {
      g.fillStyle = '#BDB3A6'; g.font = '700 34px ' + BODY; g.fillText(C.creditLink || 'Claude Wrapped', 540, 1864);
    }
    g.textAlign = 'left';
    return c;
  }
  function makeCard() {
    var fonts = document.fonts && document.fonts.load ? Promise.all([
      document.fonts.load("800 120px 'Bricolage Grotesque'"), document.fonts.load("700 60px 'Bricolage Grotesque'"),
      document.fonts.load("400 32px 'DM Sans'"), document.fonts.load("700 32px 'DM Sans'")]).catch(function () {}) : Promise.resolve();
    return Promise.all([fonts, loadImg((D.card || {}).character)]).then(function (r) { return drawCard(r[1]); });
  }
  function closeModal() { var m = document.getElementById('modal'); if (m) m.parentNode.removeChild(m); }
  function openCard() {
    makeCard().then(function (c) {
      var url = c.toDataURL('image/png');
      var m = document.createElement('div'); m.id = 'modal';
      m.setAttribute('style', 'position:fixed;inset:0;background:rgba(11,9,8,.92);z-index:20;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;font-family:DM Sans,Arial,sans-serif;color:#F7F1E7');
      var img = new Image(); img.src = url; img.alt = 'Claude Wrapped';
      img.setAttribute('style', 'height:72vh;border-radius:18px;box-shadow:0 20px 60px rgba(0,0,0,.5)');
      var row = document.createElement('div'); row.setAttribute('style', 'display:flex;gap:12px');
      var a = document.createElement('a'); a.href = url; a.download = D.file || 'claude-wrapped.png';
      a.textContent = FR ? 'Télécharger l’image' : 'Download the image';
      a.setAttribute('style', 'background:#FF6B3D;color:#16120E;font-weight:700;padding:14px 26px;border-radius:999px;text-decoration:none');
      var b = document.createElement('button'); b.textContent = FR ? 'Fermer' : 'Close';
      b.setAttribute('style', 'background:transparent;color:#F7F1E7;border:2px solid rgba(247,241,231,.35);padding:12px 24px;border-radius:999px;font:700 16px DM Sans,Arial,sans-serif;cursor:pointer');
      b.onclick = closeModal;
      var tip = document.createElement('p'); tip.setAttribute('style', 'margin:0;font-size:14px;opacity:.6');
      tip.textContent = FR ? 'Si le bouton ne marche pas : clic droit (ou appui long) sur l’image, puis Enregistrer.' : 'If the button does nothing: right-click (or long-press) the image, then Save.';
      row.appendChild(a); row.appendChild(b); m.appendChild(img); m.appendChild(row); m.appendChild(tip);
      m.addEventListener('click', function (e) { if (e.target === m) closeModal(); });
      document.body.appendChild(m);
    });
  }
  if (/[?&]card\b/.test(location.search)) {
    makeCard().then(function (c) {
      document.body.innerHTML = '';
      document.body.style.cssText = 'margin:0;background:#16120E;overflow:auto';
      var im = new Image(); im.src = c.toDataURL('image/png'); im.style.display = 'block';
      document.body.appendChild(im);
      document.title = 'card-ready';
    });
  }
  Array.prototype.forEach.call(document.querySelectorAll('[data-action="card"]'), function (b) {
    b.addEventListener('click', function (e) { e.stopPropagation(); openCard(); });
  });
})();
