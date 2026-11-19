/* AIAP study notes: interactions (tabs, navigation, progress, search,
   study checkmarks, theme, diagrams, maths, figure viewer and practice quizzes).
   Plain script, no build step: works when index.html is opened directly from disk. */
(function () {
  'use strict';

  var doc = document;
  var root = doc.documentElement;
  var CONFIG = JSON.parse(doc.getElementById('site-config').textContent);
  var BOOKS = CONFIG.books;
  var bookById = {};
  BOOKS.forEach(function (b) { bookById[b.id] = b; });

  /* ---------- storage (best effort; the page works without it) ---------- */
  function load(key, fallback) {
    try {
      var raw = window.localStorage.getItem(key);
      return raw === null ? fallback : JSON.parse(raw);
    } catch (e) { return fallback; }
  }
  function save(key, value) {
    try { window.localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* ignore */ }
  }

  function rafThrottle(fn) {
    var queued = false;
    return function () {
      if (queued) return;
      queued = true;
      window.requestAnimationFrame(function () { queued = false; fn(); });
    };
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function chromeHeight() {
    var cs = getComputedStyle(root);
    return (parseFloat(cs.getPropertyValue('--header-h')) || 66) +
      (parseFloat(cs.getPropertyValue('--tabs-h')) || 53);
  }

  /* ---------- theme ---------- */
  var themeBtn = doc.querySelector('.theme-btn');
  function applyTheme(theme) {
    root.setAttribute('data-theme', theme);
    var label = theme === 'light' ? 'Switch to dark theme' : 'Switch to light theme';
    themeBtn.setAttribute('aria-label', label);
    themeBtn.setAttribute('title', label);
  }
  applyTheme(root.getAttribute('data-theme') === 'light' ? 'light' : 'dark');
  themeBtn.addEventListener('click', function () {
    var next = root.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
    applyTheme(next);
    save(CONFIG.themeKey, next);
  });

  /* ---------- maths ---------- */
  function renderMath(el) {
    if (!el || typeof window.renderMathInElement !== 'function') return;
    window.renderMathInElement(el, {
      delimiters: [
        { left: '\\[', right: '\\]', display: true },
        { left: '\\(', right: '\\)', display: false }
      ],
      throwOnError: false,
      ignoredTags: ['script', 'noscript', 'style', 'textarea', 'pre', 'code', 'option']
    });
  }

  /* ---------- diagrams ---------- */
  var mermaidReady = typeof window.mermaid !== 'undefined';
  if (mermaidReady) {
    try {
      window.mermaid.initialize({
        startOnLoad: false,
        securityLevel: 'strict',
        theme: 'base',
        themeVariables: {
          fontFamily: 'Segoe UI, Arial, sans-serif',
          fontSize: '16px',
          primaryColor: '#eee4dd',
          primaryTextColor: '#343330',
          primaryBorderColor: '#bda394',
          lineColor: '#9b8071',
          secondaryColor: '#e7eee7',
          tertiaryColor: '#f7f5f0',
          clusterBkg: '#efebe4',
          clusterBorder: '#d6cabc',
          edgeLabelBackground: '#f7f5f0',
          textColor: '#343330'
        },
        flowchart: { curve: 'basis', nodeSpacing: 25, rankSpacing: 35, htmlLabels: false, useMaxWidth: true }
      });
    } catch (e) { mermaidReady = false; }
  }
  function renderDiagrams(panel) {
    if (!mermaidReady || !panel) return;
    var nodes = Array.prototype.slice.call(panel.querySelectorAll('pre.mermaid:not([data-processed])'));
    if (!nodes.length) return;
    try {
      window.mermaid.run({ nodes: nodes }).catch(function (err) {
        if (window.console) console.warn('Diagram could not be drawn', err);
      });
    } catch (err) {
      if (window.console) console.warn('Diagram could not be drawn', err);
    }
  }

  /* ---------- tabs and panels ---------- */
  var tabs = Array.prototype.slice.call(doc.querySelectorAll('.tab'));
  var panels = {};
  doc.querySelectorAll('.panel').forEach(function (p) { panels[p.dataset.book] = p; });
  var activeBook = null;
  var currentSection = null;

  function activate(bookId, opts) {
    opts = opts || {};
    if (!panels[bookId]) return;
    var changed = activeBook !== bookId;
    activeBook = bookId;
    tabs.forEach(function (t) {
      var on = t.dataset.book === bookId;
      t.setAttribute('aria-selected', on ? 'true' : 'false');
      t.tabIndex = on ? 0 : -1;
      if (on && opts.revealTab !== false && t.scrollIntoView) {
        t.scrollIntoView({ block: 'nearest', inline: 'nearest' });
      }
    });
    Object.keys(panels).forEach(function (id) { panels[id].hidden = id !== bookId; });
    doc.querySelectorAll('.side-block').forEach(function (b) { b.hidden = b.dataset.book !== bookId; });
    doc.querySelectorAll('.quick-links a').forEach(function (a) { a.hidden = a.dataset.book !== bookId; });
    doc.title = bookById[bookId].docTitle;
    save(CONFIG.lastTabKey, bookId);
    renderDiagrams(panels[bookId]);
    if (changed) {
      currentSection = null;
      updateReadingState();
    }
  }

  tabs.forEach(function (tab, i) {
    tab.addEventListener('click', function () {
      activate(tab.dataset.book);
      history.replaceState(null, '', '#' + tab.dataset.book);
      window.scrollTo({ top: 0, behavior: 'instant' });
    });
    tab.addEventListener('keydown', function (e) {
      var target = null;
      if (e.key === 'ArrowRight') target = tabs[(i + 1) % tabs.length];
      else if (e.key === 'ArrowLeft') target = tabs[(i - 1 + tabs.length) % tabs.length];
      else if (e.key === 'Home') target = tabs[0];
      else if (e.key === 'End') target = tabs[tabs.length - 1];
      if (!target) return;
      e.preventDefault();
      target.focus();
      target.click();
    });
  });

  /* ---------- deep links (including links that cross to the other section) ---------- */
  function goTo(id, smooth) {
    if (!id) return false;
    var el = doc.getElementById(id);
    if (!el) return false;
    var panel = el.closest('.panel');
    if (panel) activate(panel.dataset.book);
    if (el.tagName === 'DETAILS') el.open = true;
    window.requestAnimationFrame(function () {
      if (panels[id] || el.classList.contains('hero')) {
        window.scrollTo({ top: 0, behavior: smooth ? 'smooth' : 'instant' });
      } else {
        el.scrollIntoView({ behavior: smooth ? 'smooth' : 'instant', block: 'start' });
      }
    });
    return true;
  }

  doc.addEventListener('click', function (e) {
    var a = e.target.closest ? e.target.closest('a[href^="#"]') : null;
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey) return;
    var id = decodeURIComponent(a.getAttribute('href').slice(1));
    if (!id || !doc.getElementById(id)) return;
    e.preventDefault();
    closeDrawer(false);
    if (searchDialog.open) searchDialog.close();
    history.pushState(null, '', '#' + id);
    goTo(id, true);
  });
  window.addEventListener('popstate', function () {
    var id = decodeURIComponent(location.hash.slice(1));
    if (id) goTo(id, false);
  });

  /* ---------- study checkmarks ---------- */
  function studied(bookId) {
    var s = load(bookById[bookId].storageKey, null);
    return s && Array.isArray(s.studied) ? s.studied : [];
  }
  function refreshStudyUI(bookId) {
    var list = studied(bookId);
    var block = doc.querySelector('.side-block[data-book="' + bookId + '"]');
    if (block) {
      var items = block.querySelectorAll('.chapter-list li');
      var done = 0;
      items.forEach(function (li) {
        var on = list.indexOf(li.dataset.section) !== -1;
        li.classList.toggle('studied', on);
        var chk = li.querySelector('.check');
        if (chk) chk.setAttribute('aria-label', on ? 'studied' : '');
        if (on) done += 1;
      });
      var count = block.querySelector('.study-count');
      if (count) count.textContent = done + ' of ' + items.length + ' chapters studied';
      var bar = block.querySelector('.track span');
      if (bar) bar.style.width = (items.length ? (done / items.length) * 100 : 0) + '%';
    }
    panels[bookId].querySelectorAll('.study-btn').forEach(function (btn) {
      var on = list.indexOf(btn.dataset.section) !== -1;
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.textContent = on ? '✓ Studied' : 'Mark as studied';
    });
  }
  doc.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('.study-btn') : null;
    if (!btn) return;
    var bookId = btn.closest('.panel').dataset.book;
    var list = studied(bookId).slice();
    var idx = list.indexOf(btn.dataset.section);
    if (idx === -1) list.push(btn.dataset.section); else list.splice(idx, 1);
    save(bookById[bookId].storageKey, { studied: list });
    refreshStudyUI(bookId);
  });

  /* ---------- active chapter and reading progress ---------- */
  var progressBar = doc.querySelector('.reading-progress');

  function updateReadingState() {
    if (!activeBook) return;
    var limit = chromeHeight() + 90;
    var sections = panels[activeBook].querySelectorAll('.lesson-section');
    var found = null;
    for (var i = 0; i < sections.length; i++) {
      if (sections[i].getBoundingClientRect().top <= limit) found = sections[i];
      else break;
    }
    if (found !== currentSection) {
      currentSection = found;
      var block = doc.querySelector('.side-block[data-book="' + activeBook + '"]');
      if (block) {
        block.querySelectorAll('.chapter-list a').forEach(function (a) {
          var on = !!found && a.getAttribute('href') === '#' + found.id;
          a.classList.toggle('active', on);
          if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
        });
      }
    }
    var max = root.scrollHeight - window.innerHeight;
    var pct = max > 0 ? Math.min(100, Math.max(0, (window.scrollY / max) * 100)) : 0;
    if (progressBar) progressBar.style.width = pct + '%';
  }
  var onScroll = rafThrottle(updateReadingState);
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);

  /* ---------- mobile drawer ---------- */
  var menuBtn = doc.querySelector('.menu-btn');
  var sidebar = doc.getElementById('sidebar');
  var backdrop = doc.querySelector('.drawer-backdrop');
  var narrow = window.matchMedia('(max-width: 720px)');
  function syncInert() {
    var closed = !doc.body.classList.contains('drawer-open');
    if (narrow.matches && closed) sidebar.setAttribute('inert', '');
    else sidebar.removeAttribute('inert');
  }
  function openDrawer() {
    doc.body.classList.add('drawer-open');
    menuBtn.setAttribute('aria-expanded', 'true');
    menuBtn.setAttribute('aria-label', 'Close chapter menu');
    syncInert();
    var first = sidebar.querySelector('.side-block:not([hidden]) .chapter-list a.active') ||
      sidebar.querySelector('.side-block:not([hidden]) .chapter-list a');
    if (first) first.focus();
  }
  function closeDrawer(returnFocus) {
    if (!doc.body.classList.contains('drawer-open')) return;
    doc.body.classList.remove('drawer-open');
    menuBtn.setAttribute('aria-expanded', 'false');
    menuBtn.setAttribute('aria-label', 'Open chapter menu');
    syncInert();
    if (returnFocus) menuBtn.focus();
  }
  menuBtn.addEventListener('click', function () {
    if (doc.body.classList.contains('drawer-open')) closeDrawer(true); else openDrawer();
  });
  backdrop.addEventListener('click', function () { closeDrawer(true); });
  if (narrow.addEventListener) narrow.addEventListener('change', function () { if (!narrow.matches) closeDrawer(false); syncInert(); });
  syncInert();

  /* ---------- search (current section only; quiz answers are never indexed) ---------- */
  var searchDialog = doc.querySelector('.search-dialog');
  var searchInput = searchDialog.querySelector('.search-input');
  var resultsEl = searchDialog.querySelector('.search-results');
  var searchScope = searchDialog.querySelector('.search-scope');
  var searchIndex = {};
  var selected = -1;

  function textOf(el) {
    if (!el || el.nodeType !== 1) return '';
    if (el.matches('.quiz, .section-footer, script, style, .katex-mathml, .expand-btn')) return '';
    var clone = el.cloneNode(true);
    clone.querySelectorAll('.quiz, .section-footer, script, style, .katex-mathml, .expand-btn, svg').forEach(function (n) { n.remove(); });
    return clone.textContent || '';
  }
  function buildIndex(bookId) {
    var entries = [];
    panels[bookId].querySelectorAll('.lesson-section').forEach(function (sec) {
      var title = sec.dataset.title;
      var num = sec.dataset.num;
      var intro = '';
      Array.prototype.forEach.call(sec.children, function (child) {
        if (child.tagName === 'H3') return;
        if (child.querySelector && child.querySelector('h3[id]')) {
          // containers with their own sub-headings (e.g. use-case cards) contribute their lead text only
          return;
        }
        intro += ' ' + textOf(child);
      });
      entries.push({ id: sec.id, num: num, title: title, sub: '', text: intro });
      sec.querySelectorAll('h3[id]').forEach(function (h) {
        var text = '';
        var n = h.nextElementSibling;
        while (n && n.tagName !== 'H3') { text += ' ' + textOf(n); n = n.nextElementSibling; }
        entries.push({ id: h.id, num: num, title: title, sub: h.textContent.trim(), text: text });
      });
    });
    entries.forEach(function (e) {
      e.text = e.text.replace(/\s+/g, ' ').trim();
      e.hay = (e.title + ' ' + e.sub + ' ' + e.text).toLowerCase();
    });
    return entries;
  }
  function snippet(text, tokens) {
    var lower = text.toLowerCase();
    var pos = -1;
    for (var i = 0; i < tokens.length && pos === -1; i++) pos = lower.indexOf(tokens[i]);
    var start = Math.max(0, pos - 60);
    var cut = text.slice(start, start + 170);
    var out = (start > 0 ? '…' : '') + escapeHtml(cut) + (start + 170 < text.length ? '…' : '');
    tokens.forEach(function (t) {
      if (t.length < 2) return;
      var re = new RegExp('(' + t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'ig');
      out = out.replace(re, '<mark>$1</mark>');
    });
    return out;
  }
  function runSearch() {
    var q = searchInput.value.trim().toLowerCase();
    resultsEl.innerHTML = '';
    selected = -1;
    if (!q) return;
    if (!searchIndex[activeBook]) searchIndex[activeBook] = buildIndex(activeBook);
    var tokens = q.split(/\s+/).filter(Boolean);
    var hits = searchIndex[activeBook].filter(function (e) {
      return tokens.every(function (t) { return e.hay.indexOf(t) !== -1; });
    }).map(function (e) {
      var score = 0;
      tokens.forEach(function (t) {
        if (e.title.toLowerCase().indexOf(t) !== -1) score += 6;
        if (e.sub.toLowerCase().indexOf(t) !== -1) score += 4;
        score += Math.min(5, e.hay.split(t).length - 1);
      });
      return { e: e, score: score };
    }).sort(function (a, b) { return b.score - a.score; }).slice(0, 12);
    if (!hits.length) {
      resultsEl.innerHTML = '<li><p class="search-empty">No matches in this section’s notes. Try a different word, or switch section and search again.</p></li>';
      return;
    }
    hits.forEach(function (h) {
      var e = h.e;
      var li = doc.createElement('li');
      li.innerHTML = '<a href="#' + e.id + '">' +
        '<span class="r-path">' + escapeHtml(e.num + ' · ' + e.title) + '</span>' +
        '<span class="r-title">' + escapeHtml(e.sub || e.title) + '</span>' +
        '<span class="r-snippet">' + snippet(e.text || e.title, tokens) + '</span></a>';
      resultsEl.appendChild(li);
    });
  }
  function moveSelection(delta) {
    var links = resultsEl.querySelectorAll('a');
    if (!links.length) return;
    selected = (selected + delta + links.length) % links.length;
    links.forEach(function (a, i) { a.classList.toggle('selected', i === selected); });
    links[selected].scrollIntoView({ block: 'nearest' });
  }
  var lastFocus = null;
  function openSearch() {
    lastFocus = doc.activeElement;
    if (searchScope) searchScope.textContent = bookById[activeBook].tabLabel;
    if (!searchDialog.open) searchDialog.showModal();
    searchInput.select();
    runSearch();
  }
  doc.querySelector('.search-trigger').addEventListener('click', openSearch);
  searchDialog.querySelector('.dialog-close').addEventListener('click', function () { searchDialog.close(); });
  searchDialog.addEventListener('close', function () {
    if (lastFocus && lastFocus.focus && doc.body.contains(lastFocus)) lastFocus.focus();
  });
  searchDialog.addEventListener('click', function (e) { if (e.target === searchDialog) searchDialog.close(); });
  searchInput.addEventListener('input', runSearch);
  searchInput.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowDown') { e.preventDefault(); moveSelection(1); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); moveSelection(-1); }
    else if (e.key === 'Escape') { e.preventDefault(); searchDialog.close(); }
    else if (e.key === 'Enter') {
      var links = resultsEl.querySelectorAll('a');
      var target = links[selected >= 0 ? selected : 0];
      if (target) { e.preventDefault(); target.click(); }
    }
  });
  doc.addEventListener('keydown', function (e) {
    var typing = /^(INPUT|TEXTAREA|SELECT)$/.test((e.target && e.target.tagName) || '') || (e.target && e.target.isContentEditable);
    if ((e.key === 'k' || e.key === 'K') && (e.ctrlKey || e.metaKey)) { e.preventDefault(); openSearch(); }
    else if (e.key === '/' && !typing && !searchDialog.open) { e.preventDefault(); openSearch(); }
    else if (e.key === 'Escape' && doc.body.classList.contains('drawer-open')) { closeDrawer(true); }
  });

  /* ---------- figure / diagram viewer ---------- */
  var viewer = doc.querySelector('.viewer-dialog');
  var viewerBody = viewer.querySelector('.viewer-body');
  var viewerTitle = viewer.querySelector('.viewer-title');
  var viewerOpener = null;
  doc.addEventListener('click', function (e) {
    var btn = e.target.closest ? e.target.closest('.expand-btn') : null;
    if (!btn) return;
    var fig = btn.closest('figure');
    var svg = fig ? fig.querySelector('.diagram-shell svg') : null;
    if (!svg) return;
    viewerOpener = btn;
    viewerBody.innerHTML = '';
    var clone = svg.cloneNode(true);
    clone.removeAttribute('style');
    clone.removeAttribute('width');
    clone.removeAttribute('height');
    clone.style.maxWidth = 'none';
    viewerBody.appendChild(clone);
    var cap = fig.querySelector('figcaption .cap-title');
    viewerTitle.textContent = cap ? cap.textContent : 'Diagram';
    viewer.showModal();
    viewerBody.focus();
  });
  viewer.querySelector('.dialog-close').addEventListener('click', function () { viewer.close(); });
  viewer.addEventListener('click', function (e) { if (e.target === viewer) viewer.close(); });
  viewer.addEventListener('close', function () { if (viewerOpener) viewerOpener.focus(); });

  /* ---------- practice quizzes ---------- */
  var LETTERS = ['A', 'B', 'C', 'D'];

  function sectionTitle(id) {
    var el = doc.getElementById(id);
    if (!el) return id;
    var sec = el.closest('.lesson-section');
    return sec ? sec.dataset.num + ' · ' + sec.dataset.title : id;
  }

  function setupQuiz(container) {
    var bookId = container.dataset.book;
    var book = bookById[bookId];
    var questions = JSON.parse(doc.getElementById('quiz-data-' + bookId).textContent);
    var state = load(book.quizKey, null) || { answers: {}, graded: false };
    if (!state.answers) state.answers = {};

    var list = container.querySelector('.quiz-list');
    var status = container.querySelector('.quiz-status');
    var submit = container.querySelector('.quiz-submit');
    var retry = container.querySelector('.quiz-retry');
    var message = container.querySelector('.quiz-message');
    var result = container.querySelector('.quiz-result');

    function qid(q) { return book.prefix + 'q' + q.id; }

    function renderQuestions() {
      list.innerHTML = '';
      questions.forEach(function (q, n) {
        var li = doc.createElement('li');
        li.className = 'quiz-q';
        li.id = qid(q);
        var opts = q.options.map(function (opt, i) {
          return '<label class="option" data-index="' + i + '">' +
            '<input type="radio" name="' + qid(q) + '-answer" value="' + i + '">' +
            '<span class="opt-letter">' + LETTERS[i] + '</span>' +
            '<span class="opt-text">' + opt + '</span></label>';
        }).join('');
        li.innerHTML = '<fieldset><legend><span class="q-head"><span class="q-num">Question ' + (n + 1) + '</span>' +
          '<span class="q-topic">' + escapeHtml(q.topic) + '</span></span>' +
          '<span class="q-text">' + q.question + '</span></legend>' +
          (q.notation ? '<div class="q-notation">' + q.notation + '</div>' : '') +
          '<div class="options">' + opts + '</div></fieldset>';
        list.appendChild(li);
        var saved = state.answers[q.id];
        if (typeof saved === 'number') {
          var input = li.querySelector('input[value="' + saved + '"]');
          if (input) input.checked = true;
        }
      });
      list.querySelectorAll('input[type="radio"]').forEach(function (input) {
        input.addEventListener('change', function () {
          if (state.graded) return;
          var li = input.closest('.quiz-q');
          var q = questions.filter(function (x) { return qid(x) === li.id; })[0];
          state.answers[q.id] = parseInt(input.value, 10);
          save(book.quizKey, state);
          message.textContent = '';
          updateStatus();
        });
      });
      renderMath(list);
    }

    function answeredCount() {
      return questions.filter(function (q) { return typeof state.answers[q.id] === 'number'; }).length;
    }
    function updateStatus() {
      status.textContent = state.graded
        ? 'Checked · ' + score() + ' of ' + questions.length + ' correct'
        : answeredCount() + ' of ' + questions.length + ' answered';
    }
    function score() {
      return questions.filter(function (q) { return state.answers[q.id] === q.answer; }).length;
    }

    function showGraded() {
      container.classList.add('graded');
      questions.forEach(function (q) {
        var li = doc.getElementById(qid(q));
        var chosen = state.answers[q.id];
        li.querySelectorAll('input').forEach(function (inp) { inp.disabled = true; });
        li.querySelectorAll('.option').forEach(function (label) {
          var i = parseInt(label.dataset.index, 10);
          var flag = '';
          if (i === q.answer) { label.classList.add('is-correct'); flag = i === chosen ? 'Your answer · correct' : 'Correct answer'; }
          else if (i === chosen) { label.classList.add('is-wrong'); flag = 'Your answer'; }
          if (flag) label.insertAdjacentHTML('beforeend', '<span class="opt-flag">' + flag + '</span>');
        });
        var right = chosen === q.answer;
        var fb = doc.createElement('div');
        fb.className = 'feedback' + (right ? '' : ' wrong');
        fb.innerHTML = '<span class="fb-title">' + (right ? 'Correct.' : 'Not quite. The answer is ' + LETTERS[q.answer] + '.') + '</span>' +
          q.explanation +
          '<p class="fb-review">Review: <a href="#' + q.reviewId + '">' + escapeHtml(sectionTitle(q.reviewId)) + '</a></p>';
        li.querySelector('fieldset').appendChild(fb);
      });
      var s = score();
      var advice = s === questions.length
        ? 'Every answer is correct. Check that you can explain why each wrong option fails; that is what the viva will probe.'
        : s >= 7
          ? 'Solid. Reread the explanations for the ones you missed, then open the linked chapters and redo their self-checks.'
          : 'Worth another pass. Revisit the linked chapters, especially the worked examples, then try again.';
      result.innerHTML = '<div class="score">You scored ' + s + ' / ' + questions.length + '</div><p>' + advice + '</p>';
      result.hidden = false;
      submit.hidden = true;
      retry.hidden = false;
      updateStatus();
      renderMath(container);
    }

    submit.addEventListener('click', function () {
      var missing = questions.map(function (q, n) { return typeof state.answers[q.id] === 'number' ? null : n + 1; })
        .filter(function (x) { return x !== null; });
      if (missing.length) {
        message.textContent = 'Answer all ' + questions.length + ' questions before checking. Still to answer: ' + missing.join(', ') + '.';
        var firstMissing = doc.getElementById(qid(questions[missing[0] - 1]));
        if (firstMissing) {
          firstMissing.scrollIntoView({ behavior: 'smooth', block: 'center' });
          var inp = firstMissing.querySelector('input');
          if (inp) inp.focus({ preventScroll: true });
        }
        return;
      }
      state.graded = true;
      save(book.quizKey, state);
      message.textContent = '';
      showGraded();
      result.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });

    retry.addEventListener('click', function () {
      state = { answers: {}, graded: false };
      save(book.quizKey, state);
      container.classList.remove('graded');
      result.hidden = true;
      result.innerHTML = '';
      submit.hidden = false;
      retry.hidden = true;
      message.textContent = '';
      renderQuestions();
      updateStatus();
      container.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });

    renderQuestions();
    if (state.graded && answeredCount() === questions.length) showGraded();
    else { state.graded = false; updateStatus(); }
  }

  /* ---------- start ---------- */
  renderMath(doc.querySelector('.article'));
  doc.querySelectorAll('.quiz[data-book]').forEach(setupQuiz);
  BOOKS.forEach(function (b) { refreshStudyUI(b.id); });

  var initialId = decodeURIComponent(location.hash.slice(1));
  var initialEl = initialId ? doc.getElementById(initialId) : null;
  var startBook = BOOKS[0].id;
  if (initialEl && initialEl.closest('.panel')) startBook = initialEl.closest('.panel').dataset.book;
  else {
    var last = load(CONFIG.lastTabKey, null);
    if (last && panels[last]) startBook = last;
  }
  activate(startBook, { revealTab: false });
  if (initialEl) window.setTimeout(function () { goTo(initialId, false); }, 80);
  updateReadingState();
})();
