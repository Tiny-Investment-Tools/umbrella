// Everything the calculators have in common. Loaded before each one's app.js.
//
//   TIT.parse("$1.2bn")          -> 1200000000
//   TIT.parse("1.2bn", 1e6)      -> 1200      (for a box counted in millions)
//   TIT.parse("0.2 + 0.75")      -> 0.95      (fees add up)
//   TIT.boxes(ids, units)       read the boxes; keep them in the page address
//   TIT.nudge(form, steps, opt)  arrow keys nudge numbers in a form
//   TIT.company(opt)             fill the boxes in from a US company's SEC filings
//   TIT.notes(list)              footnotes under an answer, marked once found
//   TIT.found(key)               remember a footnote was found, show the count
//   TIT.word(text, words)        a reply when someone types a word, not a number
//   TIT.wire()                   the copy buttons, the form and the epigraph
(function () {
  "use strict";

  var SUFFIX = { "": 1, k: 1e3, thousand: 1e3, m: 1e6, mm: 1e6, mn: 1e6, million: 1e6,
                 b: 1e9, bn: 1e9, billion: 1e9, t: 1e12, tn: 1e12, trillion: 1e12 };
  var SYMBOLS = /[$£€¥₹₩₣₽₺₪฿]/g;

  // The currency symbol typed in an amount, or "".
  function symbolIn(raw) { return (String(raw || "").match(SYMBOLS) || [""])[0]; }

  // One number, typed any reasonable way: 62000, 62,000, $62k, 1.2m, (1,500),
  // 62.000,50, -3, 7%, 20x. With unit (e.g. 1e6 for a box in millions) a
  // suffix is read relative to it: "1.2bn" in a millions box is 1,200.
  function one(raw, unit) {
    var s = String(raw == null ? "" : raw).trim().toLowerCase();
    if (!s) return NaN;
    s = s.replace(/[−‒–—]/g, "-");
    var neg = false;
    if (/^\(.*\)$/.test(s)) { neg = true; s = s.slice(1, -1); }
    s = s.replace(SYMBOLS, "").replace(/[\s_'’ %×]/g, "")
         .replace(/^(usd|eur|gbp|jpy|chf|cad|aud)|(usd|eur|gbp|jpy|chf|cad|aud)$/g, "")
         .replace(/x$/, "");
    if (s.charAt(0) === "-") { neg = !neg; s = s.slice(1); } else if (s.charAt(0) === "+") s = s.slice(1);
    var m = s.match(/^([\d.,]+)([a-z]*)$/);
    if (!m || !(m[2] in SUFFIX)) return NaN;
    var n = m[1];
    if (/^\d{1,3}(,\d{3})+(\.\d*)?$/.test(n)) n = n.replace(/,/g, "");
    else if (/^\d{1,3}(\.\d{3}){2,}(,\d*)?$|^\d{1,3}(\.\d{3})+,\d*$/.test(n)) n = n.replace(/\./g, "").replace(",", ".");
    else if (/^\d+,\d{1,2}$/.test(n)) n = n.replace(",", ".");
    if (!/^(\d+\.?\d*|\.\d+)$/.test(n)) return NaN;
    var x = parseFloat(n) * (m[2] ? SUFFIX[m[2]] / (unit || 1) : 1);
    return neg ? -x : x;
  }

  // Numbers joined by + are added up, so "0.2 + 0.75 + 0.25" is 1.2.
  function parse(raw, unit) {
    var s = String(raw == null ? "" : raw);
    if (s.indexOf("+") > 0) {
      var total = 0, parts = s.split("+");
      for (var i = 0; i < parts.length; i++) {
        var x = one(parts[i], unit);
        if (!isFinite(x)) return NaN;
        total += x;
      }
      return total;
    }
    return one(s, unit);
  }

  function trim(x, max) {
    var s = x.toFixed(max == null ? 2 : max);
    return s.indexOf(".") >= 0 ? s.replace(/0+$/, "").replace(/\.$/, "") : s;
  }

  function $(id) { return document.getElementById(id); }

  function num(x, digits) {
    return x.toLocaleString("en-US", { maximumFractionDigits: digits || 0, minimumFractionDigits: digits || 0 });
  }

  // A proper minus sign at the front of a formatted number.
  function minus(s) { return s.charAt(0) === "-" ? "&minus;" + s.slice(1) : s; }

  // The boxes of a form. Every input is kept in the page address, so a link
  // reproduces exactly what you see. units gives the unit of any box that
  // counts in, say, millions (see parse).
  function boxes(ids, units) {
    units = units || {};
    return {
      read: function () {
        var v = {};
        ids.forEach(function (k) { v[k] = parse($(k).value, units[k]); });
        return v;
      },
      save: function () {
        var q = new URLSearchParams();
        ids.forEach(function (k) { if ($(k).value.trim() !== "") q.set(k, $(k).value.trim()); });
        if (picked) q.set("co", picked);
        history.replaceState(null, "", "?" + q.toString());
      },
      load: function () {
        var q = new URLSearchParams(location.search);
        asked = q;
        if ($("co") && /^[a-z0-9.-]{1,10}$/i.test(q.get("co") || "")) picked = q.get("co").toUpperCase();
        ids.forEach(function (k) {
          var x = q.get(k);
          if (x !== null && x !== "" && isFinite(parse(x, units[k]))) $(k).value = x;
        });
      }
    };
  }

  // -------------------------------------------- figures from SEC filings

  var picked = ""; // the ticker the boxes were filled in from, kept in the address as co
  var asked = new URLSearchParams(); // the address the page was opened with

  // The company box above the inputs, if the site has the figures (they come
  // from companies.py). opt.fill maps an input's id to a column, opt.price is
  // the price's id (never filled in: filings don't have it), opt.names says
  // what each column is called in a sentence, opt.other is the calculator to
  // carry the company on to, and opt.render works the answer out again.
  function company(opt) {
    var box = $("co"), root = box && box.closest(".company");
    if (!root) return;
    var list = null, loading = null;

    function load() {
      loading = loading || fetch(root.getAttribute("data-src")).then(function (r) {
        if (!r.ok) throw new Error(r.status);
        return r.json();
      }).then(function (d) {
        list = d.companies.map(function (row) {
          var c = {};
          d.columns.forEach(function (name, i) { c[name] = row[i]; });
          c.words = " " + c.name.toLowerCase().replace(/[^a-z0-9& ]/g, "");
          return c;
        });
      }).catch(function () {
        loading = null;
        say("The company figures didn’t load. Try again, or type the numbers in.");
      });
      return loading;
    }

    function say(html) { $("co-said").innerHTML = html; }

    function clean(s) { var p = document.createElement("p"); p.textContent = s; return p.innerHTML; }

    // The ticker typed, then tickers and names that start with it.
    function matches(text) {
      var t = text.trim().toUpperCase().replace(".", "-"), w = " " + text.trim().toLowerCase().replace(/[^a-z0-9& ]/g, "");
      if (!t || !list) return [];
      var exact = [], tick = [], name = [];
      list.forEach(function (c) {
        if (c.ticker === t) exact.push(c);
        else if (c.ticker.indexOf(t) === 0) tick.push(c);
        else if (w.length > 2 && c.words.indexOf(w) >= 0) name.push(c);
      });
      var last = function (c) { return c.kind === "none" ? 2 : c.kind === "class" ? 1 : 0; };
      var first = function (a, b) { return a.words.indexOf(w) - b.words.indexOf(w) || last(a) - last(b) || a.name.length - b.name.length; };
      return exact.concat(w.length > 4 ? name.sort(first).concat(tick) : tick.concat(name.sort(first))).slice(0, 6);
    }

    function suggest() {
      $("co-picks").innerHTML = matches(box.value).map(function (c) {
        return '<button type="button" class="as-link" data-co="' + c.ticker + '">' + clean(c.name) + "</button> (" + c.ticker + ")";
      }).join(" &middot; ");
    }

    function date(iso) {
      return new Date(iso + "T12:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
    }

    // Say where the numbers came from, and what's left to type.
    function describe(c) {
      var about = "<b>" + clean(c.name) + "</b> (" + c.ticker + "), 12 months to " + date(c.end) + ", from its " +
        '<a href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=' + encodeURIComponent(c.ticker) +
        '&type=10-">SEC filings</a>.';
      var missing = Object.keys(opt.fill).filter(function (id) { return c[opt.fill[id]] === null; })
        .map(function (id) { return opt.names[opt.fill[id]]; });
      if ((c.kind === "bank" || c.kind === "insurer") && opt.kinds) {
        about += " It’s " + (c.kind === "bank" ? "a bank" : "an insurer") + ", and " + opt.kinds;
      } else if (missing.length) {
        about += " Its filings don’t give a clear figure for " + missing.join(" or ") + ", so type that in.";
      }
      if (c.kind === "class") about += " It has more than one class of shares, so check the figures fit the one you mean.";
      if ($(opt.price).value.trim() === "") about += " <b>Now type today’s share price.</b>";
      say(about + ' <a id="co-other" href="' + opt.other.url + '">Open it in ' + opt.other.name + "</a>.");
      carry();
    }

    function carry() {
      var a = $("co-other");
      if (!a) return;
      var q = new URLSearchParams({ co: picked });
      if (isFinite(parse($(opt.price).value))) q.set("p", $(opt.price).value.trim());
      a.href = opt.other.url + "?" + q.toString();
    }

    function typed(x) { return x === null ? "" : x.toLocaleString("en-US", { maximumFractionDigits: 3 }); }

    function find(ticker) { return list && list.filter(function (c) { return c.ticker === ticker && c.kind !== "none"; })[0]; }

    // Fill in the boxes. The old price belonged to something else, so clear it.
    function pick(c) {
      if (c.kind === "none") {
        $("co-picks").innerHTML = "";
        say("The SEC’s data doesn’t have usable recent figures for <b>" + clean(c.name) + "</b> (" + c.ticker + "). " +
          "Foreign companies file differently, and some US ones are missing. Type its numbers in.");
        // Whatever is in the boxes belongs to something else.
        picked = "";
        Object.keys(opt.fill).concat(opt.price).forEach(function (id) { $(id).value = ""; });
        opt.render();
        return;
      }
      var same = c.ticker === picked;
      picked = c.ticker;
      Object.keys(opt.fill).forEach(function (id) {
        $(id).value = typed(c[opt.fill[id]]);
      });
      if (!same) $(opt.price).value = "";
      box.value = c.ticker;
      $("co-picks").innerHTML = "";
      opt.render();
      describe(c);
      $(opt.price).focus();
    }

    root.addEventListener("input", function (ev) {
      ev.stopPropagation(); // the answer doesn't change while you look for a company
      say("");
      load().then(suggest);
    });
    box.addEventListener("focus", load);
    box.addEventListener("keydown", function (ev) {
      if (ev.key !== "Enter") return;
      ev.preventDefault();
      load().then(function () {
        if (!list || !box.value.trim()) return;
        // Only a ticker typed in full is certain. Otherwise move to the list,
        // where Enter picks the first, so nobody gets a company by surprise.
        var c = matches(box.value)[0];
        suggest();
        if (c && c.ticker === box.value.trim().toUpperCase().replace(".", "-")) pick(c);
        else if (c) $("co-picks").querySelector("button").focus();
        else say("Nothing found for “" + clean(box.value.trim()) + "”. This covers companies on the NYSE, Nasdaq and Cboe that file US " +
          "annual and quarterly reports. Type the numbers in instead.");
      });
    });
    root.addEventListener("click", function (ev) {
      var b = ev.target.closest("button[data-co]");
      if (b) pick(list.filter(function (c) { return c.ticker === b.getAttribute("data-co"); })[0]);
    });
    $("inputs").addEventListener("input", carry);

    // Opened from a link with a company in it: keep the numbers in the link,
    // and fill in the ones it doesn't have. They're blank until then, so the
    // example's numbers never pass for the company's.
    if (!picked) return;
    var blank = Object.keys(opt.fill).concat(opt.price).filter(function (id) { return !asked.has(id); });
    box.value = picked;
    blank.forEach(function (id) { $(id).value = ""; });
    if (blank.length) opt.render();
    load().then(function () {
      if (!list) return;
      var c = find(picked);
      if (!c) {
        picked = box.value = "";
        blank.forEach(function (id) { $(id).value = $(id).defaultValue; });
        opt.render();
        return;
      }
      blank.forEach(function (id) { if (opt.fill[id]) $(id).value = typed(c[opt.fill[id]]); });
      opt.render();
      describe(c);
    });
  }

  // Arrow keys nudge the number in a box: Shift for 10 times the step, Alt
  // for a tenth. steps maps a box's id to its step, or to "money" for about
  // 1% of the amount. A box holding a sum (0.2 + 0.75) is left alone.
  // opt.limits maps a box's id to [lowest, highest]; opt.symbol() gives the
  // currency symbol to use when the box itself doesn't have one.
  function nudge(form, steps, opt) {
    var limits = opt && opt.limits || {}, symbol = opt && opt.symbol;
    form.addEventListener("keydown", function (ev) {
      if (ev.key !== "ArrowUp" && ev.key !== "ArrowDown") return;
      var el = ev.target, kind = steps[el.id];
      if (!kind || el.value.indexOf("+") > 0) return;
      var x = parse(el.value);
      if (!isFinite(x)) return;
      ev.preventDefault();
      var step = kind === "money" ? Math.pow(10, Math.floor(Math.log10(Math.max(Math.abs(x), 1000))) - 2) : kind;
      if (ev.shiftKey) step *= 10;
      if (ev.altKey) step /= 10;
      x = Math.round((x + (ev.key === "ArrowUp" ? step : -step)) / step) * step;
      if (limits[el.id]) x = Math.min(limits[el.id][1], Math.max(limits[el.id][0], x));
      var sym = symbolIn(el.value) || (symbol ? symbol() : "");
      el.value = kind === "money" ? sym + x.toLocaleString("en-US", { maximumFractionDigits: 2 }) : trim(x, 4);
      el.dispatchEvent(new Event("input", { bubbles: true }));
    });
  }

  // ------------------------------------------------------------ footnotes

  var SYMS = ["†", "‡", "§", "‖", "¶"];
  var shown = {};
  var store = "tit-found-" + location.pathname.replace(/[^a-z0-9]+/gi, "-");
  var total = 0;

  // Give each note a mark (dagger, double dagger...) and return
  // { marks: {at: html}, html: the notes }. A note seen for the first time
  // since it last disappeared gets a brief highlight.
  function notes(list) {
    var marks = {}, now = {};
    list.forEach(function (n, i) {
      n.sym = SYMS[i] || "*";
      marks[n.at] = (marks[n.at] || "") + '<sup class="fn"><a href="#fn-' + n.key + '">' + n.sym + "</a></sup>";
      now[n.key] = true;
      found(n.key);
    });
    var html = list.length ? '<div class="notes">' + list.map(function (n) {
      return '<p class="note' + (shown[n.key] ? "" : " fresh") + '" id="fn-' + n.key + '"><span class="sym">' +
        n.sym + "</span> " + n.html + "</p>";
    }).join("") + "</div>" : "";
    shown = now;
    return { marks: marks, mark: function (at) { return marks[at] || ""; }, html: html };
  }

  // How many footnotes there are to find. key names where the count is kept
  // in the browser, if not under the page's own address.
  function counter(n, key) { total = n; store = key || store; showFound(); }

  function found(key) {
    try {
      var got = JSON.parse(localStorage.getItem(store) || "{}");
      if (!got[key]) { got[key] = 1; localStorage.setItem(store, JSON.stringify(got)); }
    } catch (e) { /* private browsing: no counter, no harm */ }
    showFound();
  }

  function showFound() {
    var el = document.getElementById("found");
    if (!el || !total) return;
    var n = 0;
    try { n = Object.keys(JSON.parse(localStorage.getItem(store) || "{}")).length; } catch (e) { return; }
    if (!n) return;
    el.hidden = false;
    el.textContent = n >= total ? "You found all " + total + " footnotes. JPMorgan should probably hire you."
                                : "Footnotes found: " + Math.min(n, total) + " of " + total + ".";
  }

  // A reply for a word typed where a number should go, or "".
  function word(text, words) {
    var t = String(text || "").trim().toLowerCase();
    if (!t || isFinite(parse(t))) return "";
    for (var i = 0; i < words.length; i++) {
      if (words[i].re.test(t)) { found(words[i].key); return words[i].say; }
    }
    return "";
  }

  // The same replies on every calculator, plus each one's own.
  var WORDS = [
    { key: "tulip", re: /tulip/, say: "Tulip bulbs aren’t accepted here. (Holland, February 1637.) Type a number instead." },
    { key: "jamie", re: /jpm|jpmorgan|dimon|jamie/, say: "Jamie? If that’s really you, lovely fortress balance sheet. This box only needs a number, though." },
    { key: "buffett", re: /buffett|berkshire|warren|omaha/, say: "Rule No. 1 still applies. Type a number." },
    { key: "stonks", re: /stonk|yolo|to the moon|diamond ?hands/, say: "Stonks only go up, apparently. This box only takes numbers." }
  ];

  // Copy to the clipboard, or show the text to copy by hand.
  function copy(text, done) {
    var status = $("shared");
    function show() {
      status.textContent = done;
      setTimeout(function () { if (status.textContent === done) status.textContent = ""; }, 2500);
    }
    function byHand() { status.textContent = text; }
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(show, byHand);
    else byHand();
  }

  // The answer as plain text, for pasting into a note or a chat.
  function answerText(el) {
    var parts = [];
    Array.prototype.forEach.call(el.querySelectorAll("p:not(.note), tr"), function (p) {
      if (p.closest(".notes")) return;
      var cells = p.tagName === "TR" ? Array.prototype.map.call(p.children, function (c) { return c.textContent; }).join(": ") : p.textContent;
      parts.push(cells.replace(/[†‡§‖¶]/g, "").replace(/ /g, " ").replace(/\s+/g, " ").trim());
    });
    return parts.join("\n") + "\n" + location.href;
  }

  // Click an epigraph to see where the quote comes from.
  function epigraph(key) {
    var q = document.querySelector(".epigraph"), note = document.getElementById("epigraph-note");
    if (!q || !note) return;
    q.setAttribute("role", "button");
    q.setAttribute("tabindex", "0");
    q.setAttribute("aria-expanded", "false");
    q.title = "Where is this from?";
    function toggle() {
      note.hidden = !note.hidden;
      q.setAttribute("aria-expanded", String(!note.hidden));
      if (!note.hidden) found(key);
    }
    q.addEventListener("click", toggle);
    q.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); toggle(); } });
  }

  // What every calculator page has: the two copy buttons, a form that never
  // submits, and an epigraph.
  function wire() {
    $("share").addEventListener("click", function () { copy(location.href, "Link copied."); });
    $("copy").addEventListener("click", function () { copy(answerText($("result")), "Answer copied, with a link."); });
    $("inputs").addEventListener("submit", function (ev) { ev.preventDefault(); });
    epigraph("epigraph");
  }

  window.TIT = { $: $, num: num, minus: minus, trim: trim, parse: parse, symbolIn: symbolIn, boxes: boxes, nudge: nudge, company: company,
                 notes: notes, counter: counter, found: found, word: word, WORDS: WORDS, wire: wire };
})();
