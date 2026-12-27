// Expected return: the yearly return from buying one share today, collecting
// its dividends and selling it at a chosen P/E some years from now.
// Runs entirely in the browser, on top of ../shared.js.
(function () {
  "use strict";

  var $ = TIT.$, num = TIT.num, minus = TIT.minus;
  var FIELDS = ["p", "e", "d", "g", "n", "x", "k"];
  var boxes = TIT.boxes(FIELDS);
  var LO = -0.99, HI = 10; // search range for the return: -99% to +1000% a year
  var BASE_TITLE = document.title;

  // What one share pays you: a dividend at the end of each year, growing with
  // earnings at g, then the sale at the end of year n at a P/E of exitPe.
  // Rates are decimals.
  function flows(eps0, div0, g, n, exitPe) {
    var years = [], eps = eps0, div = div0;
    for (var y = 1; y <= n; y++) {
      eps *= 1 + g;
      div *= 1 + g;
      years.push({ year: y, eps: eps, div: div });
    }
    return { years: years, sale: exitPe * eps };
  }

  // Everything the share pays, discounted to today at rate.
  function presentValue(f, rate) {
    var pv = 0;
    f.years.forEach(function (row) { pv += row.div / Math.pow(1 + rate, row.year); });
    return pv + f.sale / Math.pow(1 + rate, f.years.length);
  }

  // Every payment is positive, so the value falls steadily as the rate rises
  // and halving the range finds the rate where it equals the price.
  // Returns the rate, or "low"/"high" if it is outside the search range.
  function expectedReturn(price, f) {
    if (presentValue(f, LO) < price) return "low";
    if (presentValue(f, HI) > price) return "high";
    var lo = LO, hi = HI;
    for (var i = 0; i < 200; i++) {
      var mid = (lo + hi) / 2;
      if (presentValue(f, mid) > price) lo = mid; else hi = mid;
    }
    return (lo + hi) / 2;
  }

  var WORDS = TIT.WORDS.concat([
    { key: "bagger", re: /bagger/, say: "Peter Lynch named those in <i>One Up on Wall Street</i> (1989). Now type a number." }
  ]);
  // Footnotes there are to find: the words above, the notes in notesFor()
  // and the epigraph.
  TIT.counter(WORDS.length + 9);

  function pct(x, digits) {
    if (x === "low") return "below &minus;99%";
    if (x === "high") return "above 1,000%";
    return minus(num(x * 100, digits == null ? 1 : digits) + "%");
  }

  function money(x) { return minus(num(x, 2)); }

  function times(x) { return minus(num(x, Math.abs(x) < 10 ? 1 : 0)) + "&times;"; }

  // Check inputs; return a plain-English problem or "".
  function problem(v) {
    for (var w = 0; w < FIELDS.length; w++) {
      var said = TIT.word($(FIELDS[w]).value, WORDS);
      if (said) return said;
    }
    var names = { p: "share price", e: "earnings per share", d: "dividend per share",
                  g: "earnings growth", n: "years you hold it", x: "P/E when you sell",
                  k: "return you want" };
    for (var i = 0; i < FIELDS.length; i++) {
      if (!isFinite(v[FIELDS[i]])) {
        return $(FIELDS[i]).value.trim() === "" ? "Fill in the " + names[FIELDS[i]] + "."
          : "I can’t read the " + names[FIELDS[i]] + " as a number.";
      }
    }
    if (v.p <= 0) return "Share price must be above zero.";
    if (v.e <= 0) return "Earnings per share must be above zero. With a loss there's no P/E to work from; try a normal year's earnings instead.";
    if (v.d < 0) return "Dividend can't be negative. Put 0 if the company pays none.";
    if (v.n < 1 || v.n > 30 || Math.round(v.n) !== v.n) return "Years you hold it must be a whole number from 1 to 30.";
    if (v.x <= 0) return "P/E when you sell must be above zero.";
    if (v.g <= -100 || v.k <= -100) return "Rates must be above &minus;100%.";
    return "";
  }

  // Notes that appear when the numbers match a piece of history.
  function notesFor(v, pe0, R, back, safety) {
    var out = [];
    if (pe0 >= 50) out.push({ key: "nifty", at: "buy",
      html: "In December 1972 Polaroid sold for about 95 times earnings. It was one of the Nifty Fifty, which Wall Street called " +
        "“one-decision” stocks: buy them and never sell. The 1973–74 bear market taught otherwise." });
    if (v.x >= 40) out.push({ key: "cape", at: "sell",
      html: "Robert Shiller’s cyclically adjusted P/E for US shares peaked at about 44 at the end of 1999, the top of the dot-com bubble. " +
        "Its long-run average is closer to 16 or 17." });
    if (v.x <= 8) out.push({ key: "death", at: "sell",
      html: "Shares this cheap usually come with gloom. On 13 August 1979 BusinessWeek’s cover declared “The Death of Equities.” " +
        "Three years later the great bull market of the 1980s began." });
    if (back >= 10) out.push({ key: "tenbagger", at: "return",
      html: "A tenbagger: Peter Lynch’s word, in <i>One Up on Wall Street</i> (1989), for a share that returns ten times your money. " +
        "In baseball terms, he wrote, it’s two home runs and a double." });
    if (v.g >= 5 && Math.abs(pe0 - v.g) <= 1) out.push({ key: "lynch", at: "buy",
      html: "A P/E about equal to the growth rate: Peter Lynch’s rule of thumb, in <i>One Up on Wall Street</i>, for a fairly priced growing company." });
    if (v.n === 30) out.push({ key: "forever", at: "return",
      html: "Thirty years is as long as this calculator goes. Warren Buffett, 1988: “when we own portions of outstanding businesses " +
        "with outstanding managements, our favorite holding period is forever.”" });
    if (R === "low" || R < 0) out.push({ key: "returnof", at: "return",
      html: "You’d get back less than you paid. “I’m more concerned about the return of my money than the return on my money” " +
        "is usually credited to Will Rogers, but there’s no record he said it: Quote Investigator traced the wordplay to a 1920 newspaper advert." });
    if (safety >= 0.3) out.push({ key: "safety", at: "max",
      html: "Ben Graham called this gap between value and price the margin of safety, and gave it the last chapter of " +
        "<i>The Intelligent Investor</i>: “‘Margin of Safety’ as the Central Concept of Investment.”" });
    return out;
  }

  // A line under the form describing today's price, as you type.
  function live(v) {
    if (!(v.p > 0 && v.e > 0) || !isFinite(v.d)) { $("live").textContent = ""; return; }
    var pe0 = v.p / v.e, payout = v.d / v.e;
    var text = "Today: " + times(pe0) + " earnings, " + (v.d > 0 ? "a " + pct(v.d / v.p) + " dividend yield, paying out " +
      pct(payout, 0) + " of earnings." : "and no dividend.");
    if (payout > 1) text += ' <span class="loss">The dividend is more than the earnings, so it can’t grow with them for long.</span>';
    $("live").innerHTML = text;
    $("same").textContent = "same as today (" + num(pe0, pe0 < 10 ? 1 : 0) + "×)";
  }

  function render() {
    var v = boxes.read();
    var issue = problem(v);
    $("sensitivity").innerHTML = "";
    $("years").innerHTML = "";
    Array.prototype.forEach.call(document.querySelectorAll(".years"), function (el) {
      el.textContent = isFinite(v.n) ? v.n : "";
    });
    live(v);
    if (issue) {
      $("result").innerHTML = '<p class="warn">' + issue + "</p>";
      document.title = BASE_TITLE;
      boxes.save();
      return;
    }

    var g = v.g / 100, k = v.k / 100, n = v.n;
    var pe0 = v.p / v.e;
    var f = flows(v.e, v.d, g, n, v.x);
    var R = expectedReturn(v.p, f);
    var yieldNow = v.d / v.p;
    var peChange = Math.pow(v.x / pe0, 1 / n) - 1;
    var total = 0;
    f.years.forEach(function (row) { total += row.div; });
    var back = (total + f.sale) / v.p;
    var maxPrice = presentValue(f, k);
    var safety = maxPrice > 0 ? 1 - v.p / maxPrice : 0;
    var notes = TIT.notes(notesFor(v, pe0, R, back, safety));
    var low = R === "low" || R < 0;

    var html = '<p class="answer">Buy at ' + times(pe0) + notes.mark("buy") + " earnings, sell at " + times(v.x) + notes.mark("sell") +
      " in " + n + (n === 1 ? " year" : " years") + ", and you earn <b class=\"total" + (low ? " loss" : "") + "\">" + pct(R) + "</b>" +
      notes.mark("return") + " a year.</p>";
    document.title = pct(R).replace("&minus;", "−") + " a year - " + BASE_TITLE;

    // The rough split: dividend yield + earnings growth + yearly change in P/E.
    html += '<table class="cost facts split">' +
      "<tr><th>Dividend yield today</th><td>" + pct(yieldNow) + "</td></tr>" +
      "<tr><th>Earnings growth</th><td>" + pct(g) + "</td></tr>" +
      "<tr><th>Change in P/E</th><td>" + (peChange < 0 ? '<span class="loss">' + pct(peChange) + "</span>" : pct(peChange)) +
        " a year, " + times(pe0) + " to " + times(v.x) + "</td></tr>" +
      "<tr><th>Rough total</th><td>" + pct(yieldNow + g + peChange) + "</td></tr>" +
      "<tr><th>Exact return</th><td><b>" + pct(R) + "</b> a year</td></tr>" +
      "</table>";
    html += '<p class="small">The parts compound on each other, so the rough total is close but not exact.</p>';

    // The most you could pay and still earn the return you want.
    var gap = maxPrice / v.p - 1;
    html += '<p class="answer">To earn ' + pct(k) + " a year, pay at most <b>" + money(maxPrice) + "</b> a share" + notes.mark("max") + ", " +
      (Math.abs(gap) < 0.0005 ? "the same as today’s price."
        : pct(Math.abs(gap)) + (gap < 0 ? " below" : " above") + " today’s price.") + "</p>";
    if (safety > 0.0005) {
      html += '<p class="small">Today’s price is ' + pct(safety) + " below that, your margin of safety: how wrong you can be and still earn " + pct(k) + ".</p>";
    } else if (safety < -0.0005) {
      html += '<p class="small">So you’d wait for the price to fall that far, or need better growth or a higher selling P/E than you’ve assumed.</p>';
    }

    html += '<table class="cost facts">' +
      "<tr><th>You pay</th><td>" + money(v.p) + "</td></tr>" +
      "<tr><th>Dividends you collect</th><td>" + money(total) + "</td></tr>" +
      "<tr><th>You sell for</th><td>" + money(f.sale) + "</td></tr>" +
      "<tr><th>Money back</th><td>" + num(back, 2) + "&times; what you paid</td></tr>" +
      "</table>";

    $("result").innerHTML = html + notes.html;
    $("sensitivity").innerHTML = sensitivity(v, g, n);
    $("years").innerHTML = yearsTable(f, n, v.x);
    boxes.save();
  }

  // Each cell is a button: click it to try that selling P/E and growth.
  function sensitivity(v, g, n) {
    var xs = [-0.4, -0.2, 0, 0.2, 0.4].map(function (s) { return v.x * (1 + s); });
    var gs = [-0.04, -0.02, 0, 0.02, 0.04].map(function (s) { return g + s; });
    var head = "<tr><th>P/E at sale</th>" + gs.map(function (gg) {
      return "<th>" + pct(gg, 0) + "</th>";
    }).join("") + "</tr>";
    var rows = xs.map(function (xx, i) {
      return "<tr><th>" + times(xx) + "</th>" + gs.map(function (gg, j) {
        if (gg <= -1) return "<td>n/a</td>";
        var cell = pct(expectedReturn(v.p, flows(v.e, v.d, gg, n, xx)), 1);
        if (i === 2 && j === 2) return '<td class="base">' + cell + "</td>";
        return '<td><button type="button" class="as-link" data-x="' + TIT.trim(xx, 4) + '" data-g="' + TIT.trim(gg * 100, 4) +
          '" title="Sell at ' + TIT.trim(xx, 1) + "× with " + TIT.trim(gg * 100, 2) + '% growth">' + cell + "</button></td>";
      }).join("") + "</tr>";
    }).join("");
    return '<table class="grid"><thead><tr><th></th><th colspan="5" style="text-align:center">Earnings growth a year</th></tr>' +
      head + "</thead><tbody>" + rows + "</tbody></table>";
  }

  function yearsTable(f, n, exitPe) {
    var rows = "", total = 0;
    f.years.forEach(function (row) {
      total += row.div;
      rows += "<tr><td>Year " + row.year + "</td><td>" + money(row.eps) + "</td><td>" + money(row.div) + "</td></tr>";
    });
    rows += "<tr><th>Dividends in total</th><th></th><th>" + money(total) + "</th></tr>";
    rows += "<tr><td>Sell at " + times(exitPe) + " year " + n + " earnings</td><td></td><td>" + money(f.sale) + "</td></tr>";
    return '<table class="years"><thead><tr><th></th><th>Earnings per share</th><th>Dividend per share</th></tr></thead><tbody>' +
      rows + "</tbody></table>";
  }

  $("same").addEventListener("click", function () {
    var v = boxes.read();
    if (v.p > 0 && v.e > 0) { $("x").value = TIT.trim(v.p / v.e, 2); render(); }
  });
  $("sensitivity").addEventListener("click", function (ev) {
    var b = ev.target.closest("button[data-x]");
    if (!b) return;
    $("x").value = b.getAttribute("data-x");
    $("g").value = b.getAttribute("data-g");
    render();
  });

  $("inputs").addEventListener("input", render);
  TIT.nudge($("inputs"), { p: 1, e: 0.1, d: 0.1, g: 0.5, n: 1, x: 1, k: 0.5 });
  TIT.wire();
  boxes.load();
  render();
  TIT.company({
    fill: { e: "eps", d: "dividend" }, price: "p", render: render,
    names: { eps: "earnings per share", dividend: "the dividend" },
    other: { name: "Reverse DCF", url: "../reverse-dcf/" }
  });

  // For tests.
  window.expectedReturn = { flows: flows, presentValue: presentValue, expectedReturn: expectedReturn };
})();
