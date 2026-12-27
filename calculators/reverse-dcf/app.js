// Reverse DCF: find the yearly free cash flow growth that today's price implies.
// Runs entirely in the browser, on top of ../shared.js.
(function () {
  "use strict";

  var $ = TIT.$, num = TIT.num, minus = TIT.minus;
  var FIELDS = ["p", "s", "d", "f", "r", "n", "t"];
  var boxes = TIT.boxes(FIELDS, { s: 1e6, d: 1e6, f: 1e6 }); // counted in millions: "1.2bn" is 1,200
  var LO = -0.99, HI = 10; // search range for growth: -99% to +1000% a year
  var BASE_TITLE = document.title;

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

  // Replies for words typed instead of numbers, on top of the site-wide ones.
  var WORDS = TIT.WORDS.concat([
    { key: "wework", re: /wework/, say: "WeWork was valued at $47 billion in January 2019 and filed for bankruptcy in November 2023. It never had free cash flow to put in this box." },
    { key: "enron", re: /enron/, say: "Enron filed for bankruptcy in December 2001. Type a number you’d trust." },
    { key: "pets", re: /pets\.?com|sock ?puppet/, say: "Pets.com lasted nine months as a listed company and never had free cash flow to put here. Type a number instead." }
  ]);
  // Footnotes there are to find: the words above, the notes in render(),
  // the Graham note and the epigraph.
  TIT.counter(WORDS.length + 5);

  function pct(x, digits) {
    if (x === "low") return "below &minus;99%";
    if (x === "high") return "above 1,000%";
    return minus(num(x * 100, digits == null ? 1 : digits) + "%");
  }

  function money(x) { return minus(num(x, Math.abs(x) < 100 ? 1 : 0)); }

  // Check inputs; return a plain-English problem or "".
  function problem(v) {
    for (var k = 0; k < FIELDS.length; k++) {
      var said = TIT.word($(FIELDS[k]).value, WORDS);
      if (said) return said;
    }
    var names = { p: "share price", s: "shares outstanding", d: "net debt", f: "free cash flow",
                  r: "discount rate", n: "years of growth", t: "growth after that" };
    for (var i = 0; i < FIELDS.length; i++) {
      if (!isFinite(v[FIELDS[i]])) {
        return $(FIELDS[i]).value.trim() === "" ? "Fill in the " + names[FIELDS[i]] + "."
          : "I can’t read the " + names[FIELDS[i]] + " as a number. Try something like 4,000 or 4bn.";
      }
    }
    if (v.p <= 0 || v.s <= 0) return "Share price and shares outstanding must be above zero.";
    if (v.n < 1 || v.n > 30 || Math.round(v.n) !== v.n) return "Years of growth must be a whole number from 1 to 30.";
    if (v.f <= 0) return "Free cash flow must be above zero. A reverse DCF can't say how fast a negative number has to grow; try a normal year's cash flow instead.";
    if (v.r <= v.t) return "The discount rate must be higher than the growth after that, or the business would be worth an infinite amount.";
    if (v.r <= -100 || v.t <= -100) return "Rates must be above &minus;100%.";
    if (v.p * v.s + v.d <= 0) {
      TIT.found("graham");
      return "Net cash is larger than the market value, so the market is paying nothing for the business itself. There is no growth to work out." +
        '</p><div class="notes"><p class="note"><span class="sym">†</span> This was Ben Graham’s hunting ground: ' +
        "companies selling for less than their cash and other current assets after every debt is paid, as if the business came free. " +
        "Check the cash is real, and that the business isn’t burning through it.</p></div><p>";
    }
    return "";
  }

  // Notes that appear when the numbers match a piece of history.
  function notesFor(v, g, ev) {
    var out = [];
    if (g === "high" || g >= 0.25) out.push({ key: "mcnealy", at: "g",
      html: "In 2002, Sun Microsystems’ Scott McNealy looked back at his own shares selling for 10 times revenue at the top of the bubble. " +
        "To pay that back in ten years, he said, Sun would have to hand shareholders every dollar of revenue for a decade, with no costs, " +
        "no taxes and no research. “What were you thinking?”" });
    if (v.f / ev <= 0.01) out.push({ key: "cisco", at: "g",
      html: "On 27 March 2000 Cisco closed worth about $555 billion, then the most valuable company in the world, at more than 200 times earnings. " +
        "A cash flow yield this thin leaves almost no room for anything to go wrong." });
    if (g === "low" || g < 0) out.push({ key: "cigar", at: "g",
      html: "The price expects the cash flow to shrink. Warren Buffett’s 1989 letter calls this kind of bargain a cigar butt: one " +
        "“found on the street that has only one puff left in it may not offer much of a smoke, but the ‘bargain purchase’ will make that puff all profit.” " +
        "He added that, unless you’re a liquidator, buying businesses that way is foolish." });
    return out;
  }

  function render() {
    var v = boxes.read();
    var issue = problem(v);
    $("sensitivity").innerHTML = "";
    $("years").innerHTML = "";
    Array.prototype.forEach.call(document.querySelectorAll(".years"), function (el) {
      el.textContent = isFinite(v.n) ? v.n : "";
    });
    if (issue) {
      $("result").innerHTML = '<p class="warn">' + issue + "</p>";
      document.title = BASE_TITLE;
      boxes.save();
      return;
    }

    var r = v.r / 100, t = v.t / 100, n = v.n;
    var mcap = v.p * v.s;
    var ev = mcap + v.d;
    var g = impliedGrowth(ev, v.f, r, n, t);
    var notes = TIT.notes(notesFor(v, g, ev));

    var html = '<p class="answer">The price implies free cash flow grows <b class="total">' + pct(g) + "</b>" + notes.mark("g") +
      " a year for " + n + (n === 1 ? " year" : " years") + ", then " + pct(t, 1) + " a year forever.</p>";
    document.title = pct(g).replace("&minus;", "−") + " growth priced in - " + BASE_TITLE;

    if (typeof g === "number") {
      var out = value(v.f, g, r, n, t);
      var terminalShare = out.terminalPv / out.total;
      html += '<table class="cost facts">' +
        "<tr><th>Market value</th><td>" + money(mcap) + " million</td></tr>" +
        "<tr><th>Enterprise value</th><td>" + money(ev) + " million</td></tr>" +
        "<tr><th>Free cash flow yield</th><td>" + pct(v.f / ev, 2) + " of enterprise value</td></tr>" +
        "<tr><th>Price to free cash flow</th><td>" + num(ev / v.f, 1) + "&times;</td></tr>" +
        "<tr><th>Cash flow in year " + n + "</th><td>" + money(out.fcfN) + " million, " +
          num(out.fcfN / v.f, 1) + "&times; today</td></tr>" +
        "<tr><th>Value after year " + n + "</th><td>" + pct(terminalShare, 0) + " of the total</td></tr>" +
        "</table>";
      if (terminalShare > 0.7) {
        html += '<p class="small">Most of the value comes after year ' + n +
          ", so small changes to the forever rate move the answer a lot.</p>";
      }
      if (g >= 0.15) {
        html += '<p class="small">Few companies keep up growth this fast for ' + n + " years, and the bigger they are, the rarer it gets. " +
          "Michael Mauboussin’s <i>Base Rate Book</i> (2016) is a sobering place to check how often it happens.</p>";
      }
      if (g < t) {
        html += '<p class="small">That’s slower than the forever rate, so the price expects a slow patch before the business settles into steady growth. ' +
          "Check whether something is wrong with the business, or with the market’s mood.</p>";
      }
      $("years").innerHTML = yearsTable(v.f, g, r, n, t);
    }
    if (t >= 0.05) {
      html += '<p class="small">Growing ' + pct(t, 1) + " a year forever means one day outgrowing the whole economy. " +
        "Most people keep this near long-run inflation, 2% to 3%.</p>";
    }
    $("result").innerHTML = html + notes.html;
    $("sensitivity").innerHTML = sensitivity(ev, v.f, r, n, t);
    boxes.save();
  }

  // Each cell is a button: click it to try those assumptions.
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
        var cell = pct(impliedGrowth(ev, fcf0, rr, n, tt), 1);
        if (i === 2 && j === 2) return "<td" + cls + ">" + cell + "</td>";
        return '<td><button type="button" class="as-link" data-r="' + TIT.trim(rr * 100, 4) + '" data-t="' + TIT.trim(tt * 100, 4) +
          '" title="Use ' + TIT.trim(rr * 100, 2) + "% and " + TIT.trim(tt * 100, 2) + '%">' + cell + "</button></td>";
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

  $("sensitivity").addEventListener("click", function (ev) {
    var b = ev.target.closest("button[data-r]");
    if (!b) return;
    $("r").value = b.getAttribute("data-r");
    $("t").value = b.getAttribute("data-t");
    render();
  });

  $("inputs").addEventListener("input", render);
  TIT.nudge($("inputs"), { p: 1, s: "money", d: "money", f: "money", r: 0.5, n: 1, t: 0.5 });
  TIT.wire();
  boxes.load();
  render();
  TIT.company({
    fill: { s: "shares", d: "netDebt", f: "fcf" }, price: "p", render: render,
    names: { shares: "the number of shares", netDebt: "net debt", fcf: "free cash flow" },
    kinds: "free cash flow and debt don’t mean much there. Try Expected Return instead.",
    other: { name: "Expected Return", url: "../expected-return/" }
  });

  // For tests.
  window.reverseDcf = { value: value, impliedGrowth: impliedGrowth };
})();
