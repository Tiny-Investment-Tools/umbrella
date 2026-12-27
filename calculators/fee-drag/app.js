// Fee drag: what a yearly fee on your balance costs you over the years,
// compared with a cheaper fee and with no fee at all.
// Runs entirely in the browser, on top of ../shared.js.
(function () {
  "use strict";

  var $ = TIT.$, num = TIT.num, minus = TIT.minus;
  var FIELDS = ["a", "m", "y", "r", "fa", "fb"];
  var boxes = TIT.boxes(FIELDS);
  var BASE_TITLE = document.title;

  // Replies for words typed instead of numbers, on top of the site-wide ones.
  var WORDS = TIT.WORDS.concat([
    { key: "bogle", re: /bogle|vanguard/, say: "Jack Bogle would want a number here, and a small one." },
    { key: "yacht", re: /yacht/, say: "The customers are still waiting for theirs. Type a number." }
  ]);
  // Footnotes there are to find: the words above, the notes in render() and
  // the epigraph.
  TIT.counter(WORDS.length + 6);

  // Grow a balance month by month. Each month it earns its share of the yearly
  // return r, the fund takes its share of the yearly fee (so over a year it
  // takes fee of the balance), then the monthly addition goes in.
  // Rates are decimals. Returns one row per year.
  function simulate(start, monthly, years, r, fee) {
    var grow = Math.pow(1 + r, 1 / 12);
    var take = 1 - Math.pow(1 - fee, 1 / 12);
    var balance = start, paid = 0, putIn = start, rows = [];
    for (var y = 1; y <= years; y++) {
      for (var mo = 0; mo < 12; mo++) {
        balance *= grow;
        var f = balance * take;
        balance -= f;
        paid += f;
        balance += monthly;
        putIn += monthly;
      }
      rows.push({ year: y, balance: balance, paid: paid, putIn: putIn });
    }
    return rows;
  }

  function pct(x, digits) { return minus(num(x * 100, digits == null ? 1 : digits) + "%"); }

  // Fees are often tiny (0.03%), so show as many decimals as they need, up to 3.
  function feePct(x) {
    var s = (x * 100).toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
    if (s.indexOf(".") < 0 || s.split(".")[1].length < 2) s = (x * 100).toFixed(2);
    return s + "%";
  }

  function money(x) { return minus(num(x, 0)); }

  // Check inputs; return a plain-English problem or "".
  function problem(v) {
    for (var k = 0; k < FIELDS.length; k++) {
      var said = TIT.word($(FIELDS[k]).value, WORDS);
      if (said) return said;
    }
    var names = { a: "starting amount", m: "amount added each month", y: "years",
                  r: "return before fees", fa: "fee A", fb: "fee B" };
    for (var i = 0; i < FIELDS.length; i++) {
      if (!isFinite(v[FIELDS[i]])) return "Fill in the " + names[FIELDS[i]] + ".";
    }
    if (v.a < 0 || v.m < 0) return "The starting amount and monthly addition can't be negative.";
    if (v.a === 0 && v.m === 0) return "Put in a starting amount, a monthly addition, or both.";
    if (v.y < 1 || v.y > 60 || Math.round(v.y) !== v.y) return "Years must be a whole number from 1 to 60.";
    if (v.r <= -100) return "The return must be above &minus;100%.";
    if (v.fa < 0 || v.fb < 0 || v.fa >= 100 || v.fb >= 100) return "Fees must be from 0% up to, but not including, 100%.";
    return "";
  }

  // Notes that appear when the numbers match a piece of history.
  function notesFor(v, gapShare) {
    var out = [], hi = Math.max(v.fa, v.fb), lo = Math.min(v.fa, v.fb);
    if (hi >= 2) out.push({ key: "twoandtwenty", at: "hi",
      html: "A 2% yearly fee is the first half of the hedge fund’s “2 and 20”: 2% of the money every year, plus 20% of the gains. " +
        "Alfred Winslow Jones, who started the first hedge fund in 1949, took the 20%, which he likened to the cut Phoenician " +
        "merchants kept from a successful voyage. The 2% came later. This calculator only counts the first half." });
    if (v.y === 10 && hi - lo >= 1) out.push({ key: "bet", at: "gap",
      html: "Ten years is how long Warren Buffett’s bet ran: an S&amp;P 500 index fund against five funds of hedge funds chosen by " +
        "Protégé Partners, from 2008 to 2017. The index fund returned 7.1% a year; the funds of funds averaged 2.2% after their fees. " +
        "The winnings went to Girls Inc. of Omaha." });
    if (lo > 0 && lo <= 0.05) out.push({ key: "bogle", at: "lo",
      html: "On 31 August 1976 Jack Bogle’s Vanguard launched the First Index Investment Trust, the first index fund for ordinary investors. " +
        "Wall Street called it “Bogle’s folly”. It raised about $11 million, a fraction of what was hoped for. " +
        "Fees like this one are what came of it." });
    if (lo === 0) out.push({ key: "zero", at: "lo",
      html: "A fee of exactly nothing existed from 2 August 2018, when Fidelity launched its ZERO index funds with a 0% expense ratio. " +
        "Check what else you pay: a platform or adviser fee counts too." });
    if (gapShare >= 0.25) out.push({ key: "tyranny", at: "gap",
      html: "“The miracle of compounding returns is overwhelmed by the tyranny of compounding costs.” &mdash; Jack Bogle" });
    return out;
  }

  function render() {
    var v = boxes.read();
    var issue = problem(v);
    $("years").innerHTML = "";
    if (issue) {
      $("result").innerHTML = '<p class="warn">' + issue + "</p>";
      document.title = BASE_TITLE;
      boxes.save();
      return;
    }

    var r = v.r / 100, n = v.y;
    var A = simulate(v.a, v.m, n, r, v.fa / 100);
    var B = simulate(v.a, v.m, n, r, v.fb / 100);
    var Z = simulate(v.a, v.m, n, r, 0);
    var a = A[n - 1], b = B[n - 1], z = Z[n - 1];

    var hiFee = Math.max(v.fa, v.fb) / 100, loFee = Math.min(v.fa, v.fb) / 100;
    var hi = v.fa > v.fb ? a : b, lo = v.fa > v.fb ? b : a;
    var gap = lo.balance - hi.balance;
    var notes = TIT.notes(notesFor(v, lo.balance > 0 ? gap / lo.balance : 0));
    var yearsWord = n + (n === 1 ? " year" : " years");

    var html;
    if (v.fa === v.fb) {
      html = '<p class="answer">Both fees are ' + feePct(v.fa / 100) + notes.mark("hi") + notes.mark("lo") + ", so they end up the same: <b>" +
        money(a.balance) + "</b> after " + yearsWord + ".</p>";
      document.title = BASE_TITLE;
    } else {
      html = '<p class="answer">After ' + yearsWord + ", the " + feePct(hiFee) + notes.mark("hi") +
        ' fee leaves you <b class="total">' + money(gap) + "</b>" + notes.mark("gap") + " less than the " + feePct(loFee) + notes.mark("lo") + " fee: " +
        money(hi.balance) + " instead of " + money(lo.balance) + ".</p>";
      document.title = money(gap).replace("&minus;", "−") + " lost to fees - " + BASE_TITLE;
      if (lo.balance > 0) {
        html += "<p>That’s " + pct(gap / lo.balance) + " of what you’d have";
        if (v.m > 0) {
          var yrs = num(gap / (v.m * 12), 1);
          html += ", or " + yrs + (yrs === "1.0" ? " year" : " years") + " of your monthly additions";
        }
        html += ".</p>";
      }
    }
    html += takes(r, hiFee, loFee);

    html += '<table class="facts compare"><thead><tr><th></th><th>Fee A, ' + feePct(v.fa / 100) +
      "</th><th>Fee B, " + feePct(v.fb / 100) + "</th><th>No fee</th></tr></thead><tbody>" +
      row("You put in", [a.putIn, b.putIn, z.putIn]) +
      row("You end with", [a.balance, b.balance, z.balance], true) +
      row("Fees taken", [a.paid, b.paid, 0]) +
      row("Growth those fees would have earned", [z.balance - a.balance - a.paid, z.balance - b.balance - b.paid, 0]) +
      row("Total cost of the fee", [z.balance - a.balance, z.balance - b.balance, 0], true) +
      "<tr><th>Share of the no-fee balance lost</th><td>" + share(a, z) + "</td><td>" + share(b, z) + "</td><td>0%</td></tr>" +
      "<tr><th>Your yearly return after the fee</th><td>" + pct(netReturn(r, v.fa / 100), 2) + "</td><td>" +
        pct(netReturn(r, v.fb / 100), 2) + "</td><td>" + pct(r, 2) + "</td></tr>" +
      "</tbody></table>";

    $("result").innerHTML = html + notes.html;
    $("years").innerHTML = yearsTable(A, B, Z, n);
    boxes.save();
  }

  // How much of each year's return the fee takes. A fee is charged on the
  // whole balance, return included, so it takes fee x (1 + r) out of r.
  function takes(r, hiFee, loFee) {
    if (r <= 0 || hiFee === 0) return "";
    var part = function (fee) { return fee * (1 + r) / r; };
    var h = part(hiFee);
    if (h >= 1) return '<p class="small">The ' + feePct(hiFee) + " fee is bigger than the " + pct(r, 1) +
      " return, so the balance shrinks unless you keep adding to it.</p>";
    var say = '<p class="small">Each year the ' + feePct(hiFee) + " fee takes " + pct(h, 0) + " of a " + pct(r, 1) + " return";
    if (Math.round(1 / h) >= 2 && Math.abs(1 / h - Math.round(1 / h)) < 0.15) say += ", about 1 dollar in " + Math.round(1 / h);
    if (loFee !== hiFee) say += loFee === 0 ? "; no fee takes none of it" : "; the " + feePct(loFee) + " fee takes " + pct(part(loFee), part(loFee) < 0.1 ? 1 : 0);
    return say + ".</p>";
  }

  function netReturn(r, fee) { return (1 + r) * (1 - fee) - 1; }

  function share(x, z) { return z.balance > 0 ? pct((z.balance - x.balance) / z.balance) : "n/a"; }

  function row(label, xs, bold) {
    var cells = xs.map(function (x) { return "<td>" + (bold ? "<b>" + money(x) + "</b>" : money(x)) + "</td>"; });
    return "<tr><th>" + label + "</th>" + cells.join("") + "</tr>";
  }

  // Every year for short spans; every 5 years (and the last) for long ones.
  function yearsTable(A, B, Z, n) {
    var step = n <= 15 ? 1 : 5, rows = "";
    for (var i = 0; i < n; i++) {
      var y = i + 1;
      if (y % step !== 0 && y !== n) continue;
      rows += "<tr><td>Year " + y + "</td><td>" + money(A[i].putIn) + "</td><td>" + money(A[i].balance) +
        "</td><td>" + money(B[i].balance) + "</td><td>" + money(Math.abs(B[i].balance - A[i].balance)) +
        '</td><td class="nofee">' + money(Z[i].balance) + "</td></tr>";
    }
    return '<table class="years"><thead><tr><th></th><th>Put in so far</th><th>Fee A</th><th>Fee B</th><th>Gap</th><th class="nofee">No fee</th></tr></thead><tbody>' +
      rows + "</tbody></table>";
  }

  // The typical fees next to the boxes fill them in.
  $("inputs").addEventListener("click", function (ev) {
    var b = ev.target.closest("button[data-fee]");
    if (!b) return;
    $(b.getAttribute("data-fee")).value = b.getAttribute("data-v");
    render();
  });

  $("inputs").addEventListener("input", render);
  TIT.nudge($("inputs"), { a: "money", m: "money", y: 1, r: 0.5, fa: 0.05, fb: 0.01 });
  TIT.wire();
  boxes.load();
  render();

  // For tests.
  window.feeDrag = { simulate: simulate };
})();
