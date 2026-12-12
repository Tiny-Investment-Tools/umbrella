// Reverse DCF: find the yearly free cash flow growth that today's price implies.
// Runs entirely in the browser. Every input is kept in the page address so a
// link reproduces exactly what you see.
(function () {
  "use strict";

  var FIELDS = ["p", "s", "d", "f", "r", "n", "t"];
  var LO = -0.99, HI = 10; // search range for growth: -99% to +1000% a year

  // Value of the business today if free cash flow grows at g for n years,
  // then at t forever, all discounted at r. Rates are decimals.
  function value(fcf0, g, r, n, t) {
    var pv = 0, fcf = fcf0;
    for (var y = 1; y <= n; y++) {
      fcf *= 1 + g;
      pv += fcf / Math.pow(1 + r, y);
    }
    var terminal = fcf * (1 + t) / (r - t);
    return { total: pv + terminal / Math.pow(1 + r, n), terminalPv: terminal / Math.pow(1 + r, n), fcfN: fcf };
  }

  // Value rises steadily with g (when fcf0 > 0), so halving the range finds it.
  // Returns the growth rate, or "low"/"high" if it is outside the search range.
  function impliedGrowth(ev, fcf0, r, n, t) {
    if (value(fcf0, LO, r, n, t).total > ev) return "low";
    if (value(fcf0, HI, r, n, t).total < ev) return "high";
    var lo = LO, hi = HI;
    for (var i = 0; i < 200; i++) {
      var mid = (lo + hi) / 2;
      if (value(fcf0, mid, r, n, t).total < ev) lo = mid; else hi = mid;
    }
    return (lo + hi) / 2;
  }

  function $(id) { return document.getElementById(id); }

  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }

  function num(x, digits) {
    return x.toLocaleString("en-US", { maximumFractionDigits: digits == null ? 0 : digits,
                                       minimumFractionDigits: digits == null ? 0 : digits });
  }

  function pct(x, digits) {
    if (x === "low") return "below &minus;99%";
    if (x === "high") return "above 1,000%";
    var s = num(x * 100, digits == null ? 1 : digits) + "%";
    return s.charAt(0) === "-" ? "&minus;" + s.slice(1) : s;
  }

  function money(x) {
    var digits = Math.abs(x) < 100 ? 1 : 0;
    var s = num(x, digits);
    return s.charAt(0) === "-" ? "&minus;" + s.slice(1) : s;
  }

  function read() {
    var v = {};
    FIELDS.forEach(function (k) { v[k] = parseFloat($(k).value); });
    return v;
  }

  // Check inputs; return a plain-English problem or "".
  function problem(v) {
    var names = { p: "share price", s: "shares outstanding", d: "net debt", f: "free cash flow",
                  r: "discount rate", n: "years of growth", t: "growth after that" };
    for (var i = 0; i < FIELDS.length; i++) {
      if (!isFinite(v[FIELDS[i]])) return "Fill in the " + names[FIELDS[i]] + ".";
    }
    if (v.p <= 0 || v.s <= 0) return "Share price and shares outstanding must be above zero.";
    if (v.n < 1 || v.n > 30 || Math.round(v.n) !== v.n) return "Years of growth must be a whole number from 1 to 30.";
    if (v.f <= 0) return "Free cash flow must be above zero. A reverse DCF can't say how fast a negative number has to grow; try a normal year's cash flow instead.";
    if (v.r <= v.t) return "The discount rate must be higher than the growth after that, or the business would be worth an infinite amount.";
    if (v.r <= -100 || v.t <= -100) return "Rates must be above &minus;100%.";
    if (v.p * v.s + v.d <= 0) return "Net cash is larger than the market value, so the market is paying nothing for the business itself. There is no growth to work out.";
    return "";
  }

  function render() {
    var v = read();
    var issue = problem(v);
    $("sensitivity").innerHTML = "";
    $("years").innerHTML = "";
    Array.prototype.forEach.call(document.querySelectorAll(".years"), function (el) {
      el.textContent = isFinite(v.n) ? v.n : "";
    });
    if (issue) {
      $("result").innerHTML = '<p class="warn">' + issue + "</p>";
      saveToAddress();
      return;
    }

    var r = v.r / 100, t = v.t / 100, n = v.n;
    var mcap = v.p * v.s;
    var ev = mcap + v.d;
    var g = impliedGrowth(ev, v.f, r, n, t);

    var html = '<p class="answer">The price implies free cash flow grows <b>' + pct(g) +
      "</b> a year for " + n + (n === 1 ? " year" : " years") + ", then " + pct(t, 1) + " a year forever.</p>";

    if (typeof g === "number") {
      var out = value(v.f, g, r, n, t);
      var terminalShare = out.terminalPv / out.total;
      html += '<table class="cost facts">' +
        "<tr><th>Market value</th><td>" + money(mcap) + " million</td></tr>" +
        "<tr><th>Enterprise value</th><td>" + money(ev) + " million</td></tr>" +
        "<tr><th>Free cash flow yield</th><td>" + pct(v.f / ev, 2) + " of enterprise value</td></tr>" +
        "<tr><th>Cash flow in year " + n + "</th><td>" + money(out.fcfN) + " million, " +
          num(out.fcfN / v.f, 1) + "&times; today</td></tr>" +
        "<tr><th>Value after year " + n + "</th><td>" + pct(terminalShare, 0) + " of the total</td></tr>" +
        "</table>";
      if (terminalShare > 0.7) {
        html += '<p class="small">Most of the value comes after year ' + n +
          ", so small changes to the forever rate move the answer a lot.</p>";
      }
      $("years").innerHTML = yearsTable(v.f, g, r, n, t);
    }
    $("result").innerHTML = html;
    $("sensitivity").innerHTML = sensitivity(ev, v.f, r, n, t);
    saveToAddress();
  }

  function sensitivity(ev, fcf0, r, n, t) {
    var rs = [-0.02, -0.01, 0, 0.01, 0.02].map(function (x) { return r + x; });
    var ts = [-0.01, -0.005, 0, 0.005, 0.01].map(function (x) { return t + x; });
    var head = "<tr><th>Discount rate</th>" + ts.map(function (tt) {
      return "<th>" + pct(tt, 1) + "</th>";
    }).join("") + "</tr>";
    var rows = rs.map(function (rr, i) {
      return "<tr><th>" + pct(rr, 1) + "</th>" + ts.map(function (tt, j) {
        var cls = i === 2 && j === 2 ? ' class="base"' : "";
        if (rr <= tt || rr <= -1) return "<td" + cls + ">n/a</td>";
        return "<td" + cls + ">" + pct(impliedGrowth(ev, fcf0, rr, n, tt), 1) + "</td>";
      }).join("") + "</tr>";
    }).join("");
    return '<table class="grid"><thead><tr><th></th><th colspan="5" style="text-align:center">Growth after year ' +
      n + "</th></tr>" + head + "</thead><tbody>" + rows + "</tbody></table>";
  }

  function yearsTable(fcf0, g, r, n, t) {
    var rows = "", fcf = fcf0, total = 0;
    for (var y = 1; y <= n; y++) {
      fcf *= 1 + g;
      var pv = fcf / Math.pow(1 + r, y);
      total += pv;
      rows += "<tr><td>Year " + y + "</td><td>" + money(fcf) + "</td><td>" + money(pv) + "</td></tr>";
    }
    var tv = fcf * (1 + t) / (r - t);
    var tvPv = tv / Math.pow(1 + r, n);
    rows += "<tr><td>After year " + n + " (all future years)</td><td>" + money(tv) + "</td><td>" + money(tvPv) + "</td></tr>";
    rows += "<tr><th>Total</th><th></th><th>" + money(total + tvPv) + "</th></tr>";
    return '<table class="years"><thead><tr><th></th><th>Free cash flow (millions)</th><th>Worth today (millions)</th></tr></thead><tbody>' +
      rows + "</tbody></table>";
  }

  function saveToAddress() {
    var q = new URLSearchParams();
    FIELDS.forEach(function (k) { if ($(k).value !== "") q.set(k, $(k).value); });
    history.replaceState(null, "", "?" + q.toString());
  }

  function loadFromAddress() {
    var q = new URLSearchParams(location.search);
    FIELDS.forEach(function (k) {
      var x = q.get(k);
      if (x !== null && x !== "" && isFinite(parseFloat(x))) $(k).value = x;
    });
  }

  $("share").addEventListener("click", function () {
    var done = function () {
      $("shared").textContent = "Copied.";
      setTimeout(function () { $("shared").textContent = ""; }, 2000);
    };
    if (navigator.clipboard) {
      navigator.clipboard.writeText(location.href).then(done, function () {
        $("shared").textContent = location.href;
      });
    } else {
      $("shared").textContent = location.href;
    }
  });

  $("inputs").addEventListener("input", render);
  $("inputs").addEventListener("submit", function (ev) { ev.preventDefault(); });
  loadFromAddress();
  render();

  // For tests.
  window.reverseDcf = { value: value, impliedGrowth: impliedGrowth };
})();
