// Drawdown recovery: the gain that undoes a fall, and how long it takes at a
// steady return, with optional monthly additions or withdrawals and inflation.
// Runs entirely in the browser, on top of ../shared.js.
(function () {
  "use strict";

  var $ = TIT.$, num = TIT.num, minus = TIT.minus, trim = TIT.trim, parse = TIT.parse;
  var MAX_MONTHS = 1200; // look 100 years ahead, no further
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var BASE_TITLE = document.title;

  // ------------------------------------------------------------ the history
  // Closing high, closing low, and the first close back above the old high.
  // Prices only, no dividends. "fall" is in percent.
  var HISTORY = [
    { key: "covid", after: "the S&P 500 after the Covid crash", name: "S&P 500, Covid crash", fall: 33.9, high: "Feb 2020", low: "Mar 2020", back: "Aug 2020",
      note: "In 2020 the S&P 500 fell 34% in 23 trading days, from 19 February to 23 March, and was back above its high in August, five months after the bottom." },
    { key: "dow1987", after: "the Dow after Black Monday", name: "Dow Jones, Black Monday", fall: 36.1, high: "Aug 1987", low: "Oct 1987", back: "Aug 1989",
      note: "The Dow fell 36% from its August 1987 high, most of it on Black Monday, 19 October. It was back above that high two years later." },
    { key: "sp2008", after: "the S&P 500 after 2008", name: "S&P 500, 2008 crisis", fall: 56.8, high: "Oct 2007", low: "Mar 2009", back: "Mar 2013",
      note: "The S&P 500 fell 57% from October 2007 to 9 March 2009. Halfway down, in October 2008, Warren Buffett wrote in the New York Times that he was buying American stocks: “be fearful when others are greedy, and be greedy when others are fearful.”" },
    { key: "bitcoin", after: "Bitcoin after its 2021 peak", name: "Bitcoin, 2021–22", fall: 77, about: true, high: "Nov 2021", low: "Nov 2022", back: "Mar 2024",
      note: "Bitcoin fell about 77% from November 2021 to November 2022, the month the FTX exchange collapsed. It passed its old high in March 2024." },
    { key: "nasdaq", after: "the Nasdaq after the dot-com crash", name: "Nasdaq, dot-com bubble", fall: 77.9, high: "Mar 2000", low: "Oct 2002", back: "Apr 2015",
      note: "The Nasdaq peaked at 5,048 on 10 March 2000, fell 78% by October 2002, and didn\u2019t close above that high again until April 2015. Pets.com, sock puppet and all, announced it was shutting down in November 2000, nine months after it listed." },
    { key: "nikkei", after: "Japan\u2019s Nikkei after its 1989 bubble", name: "Nikkei 225, Japan’s bubble", fall: 81.9, high: "Dec 1989", low: "Mar 2009", back: "Feb 2024",
      note: "Japan’s Nikkei 225 closed at 38,915 on the last trading day of 1989. It took until February 2024, more than 34 years, to close above it." },
    { key: "dow1929", after: "the Dow after 1929", name: "Dow Jones, the 1929 crash", fall: 89.2, high: "Sep 1929", low: "Jul 1932", back: "Nov 1954",
      note: "From September 1929 to July 1932 the Dow lost 89%. It didn’t close above its 1929 high again until November 1954. Counting dividends and the fall in prices during the Depression, the real wait was much shorter." },
    { key: "amazon", after: "Amazon after the dot-com crash", name: "Amazon, dot-com bubble", fall: 94, about: true, high: "Dec 1999", low: "Sep 2001", back: "Oct 2009",
      note: "Amazon fell about 94% from its December 1999 high to September 2001. Shareholders who held on were back to even in October 2009, and did rather well after that." },
    { key: "lehman", name: "Lehman Brothers", fall: 100, high: "Feb 2007", low: "Sep 2008", back: null,
      note: "Lehman Brothers filed for bankruptcy on 15 September 2008, the largest in US history. Its shareholders never got back to even, and never will. An index drops its failures; a single company doesn’t have to come back." }
  ];

  function monthIndex(s) { var p = s.split(" "); return +p[1] * 12 + MONTHS.indexOf(p[0]); }
  HISTORY.forEach(function (h) {
    h.down = monthIndex(h.low) - monthIndex(h.high);
    h.up = h.back ? monthIndex(h.back) - monthIndex(h.low) : Infinity;
  });

  // Replies for words typed instead of numbers, on top of the site-wide ones.
  var WORDS = [
    { key: "gme", re: /^(gme|gamestop|diamond ?hands|apes?)$/, say: "Diamond hands can’t help this box. It only holds numbers." },
    { key: "btc", re: /^(btc|bitcoin|hodl|satoshi|crypto)$/, say: "Number go up. But first, type one." },
    { key: "short", re: /icahn|ackman|herbalife|short/, say: "Save the feud for CNBC. This box takes numbers." }
  ].concat(TIT.WORDS);

  // Notes that appear under the answer when the numbers match something.
  // Each one is a footnote; "at" says which sentence it hangs from.
  TIT.counter(HISTORY.length + 6 + WORDS.length, "tit-recovery-found");

  function notesFor(v, fall) {
    var out = [];
    var near = null;
    HISTORY.forEach(function (h) {
      if (Math.abs(fall - h.fall) <= 0.5 && (!near || Math.abs(fall - h.fall) < Math.abs(fall - near.fall))) near = h;
    });
    if (near) out.push({ key: near.key, at: "fall", html: near.note });
    if (Math.abs(fall - 22.6) <= 0.5) out.push({ key: "blackmonday", at: "fall",
      html: "On Black Monday, 19 October 1987, the Dow Jones fell 22.6% in a single day. It is still the biggest one-day percentage fall in its history." });
    if (Math.abs(fall - 50) <= 0.5) out.push({ key: "munger", at: "fall",
      html: "Charlie Munger said that if you can’t take a 50% fall in your shares “with equanimity” two or three times a century, you’re not fit to own them. Berkshire Hathaway itself has fallen by about half or more three times: in 1973–75, 1998–2000 and 2008–09, as Warren Buffett listed in his 2017 letter." });
    if (fall === 0) out.push({ key: "rule1", at: "fall",
      html: "Rule No. 1, kept. Warren Buffett would approve." });
    if (v.r >= 20) out.push({ key: "greenspan", at: "return",
      html: "On 5 December 1996 Alan Greenspan asked how anyone could know when “irrational exuberance” had pushed prices too high. The Nasdaq went on to more than triple before it peaked in March 2000." });
    if (v.r < 0) out.push({ key: "herbalife", at: "return",
      html: "Betting it keeps falling? In December 2012 Bill Ackman bet $1 billion that Herbalife would go to zero. Carl Icahn traded insults with him live on CNBC in January 2013 and bought the shares instead. Ackman closed his bet in 2018; Herbalife never got to zero." });
    if (v.flow < 0 && v.now > 0) {
      var rate = -v.flow * 12 / v.now;
      if (rate >= 0.035 && rate <= 0.045) out.push({ key: "bengen", at: "flow",
        html: "The “4% rule” comes from William Bengen’s 1994 study: take 4% in the first year, raise it with inflation, and a mix of shares and bonds lasted at least 30 years in every period he tested. It assumes you don’t sell in a panic after a fall like this one." });
    }
    return out;
  }

  // ---------------------------------------------------------------- maths

  // Grow the value month by month at the yearly return r (decimal), adding
  // flow at the end of each month (negative takes money out). The old high
  // rises with inflation, so "back" means back in today's money.
  // Returns the month the balance is first back at the high (back), the
  // month it would be back with no flow at all (alone), the month the money
  // runs out (out), and the path, one row per month.
  function simulate(peak, now, r, infl, flow, maxMonths) {
    maxMonths = maxMonths || MAX_MONTHS;
    var g = Math.pow(1 + r, 1 / 12), q = Math.pow(1 + infl, 1 / 12);
    var bal = now, alone = now, target = peak;
    var back = now >= peak ? 0 : null, backAlone = back, out = null;
    var path = [{ m: 0, bal: bal, alone: alone, target: target }];
    for (var m = 1; m <= maxMonths; m++) {
      target *= q;
      alone *= g;
      if (out === null) {
        bal = bal * g + flow;
        if (bal <= 0) { bal = 0; out = m; }
      }
      if (back === null && out === null && bal >= target * (1 - 1e-12)) back = m;
      if (backAlone === null && alone > 0 && alone >= target * (1 - 1e-12)) backAlone = m;
      path.push({ m: m, bal: bal, alone: alone, target: target });
    }
    return { back: back, alone: backAlone, out: out, path: path };
  }

  // The same answer as simulate(...).alone, worked out with logs.
  function monthsToRecover(peak, now, r, infl) {
    if (now >= peak) return 0;
    if (now <= 0) return Infinity;
    var real = (1 + r) / (1 + (infl || 0));
    if (real <= 1) return Infinity;
    return Math.ceil(12 * Math.log(peak / now) / Math.log(real) - 1e-9);
  }

  function gainNeeded(fall) { return fall >= 1 ? Infinity : 1 / (1 - fall) - 1; }

  // ----------------------------------------------------- reading the inputs

  // The currency symbol, if any, the person typed in an amount.
  function currency() { return TIT.symbolIn($("p").value) || TIT.symbolIn($("n").value) || TIT.symbolIn($("c").value); }
  var cur = "";

  function read() {
    var v = {
      peak: parse($("p").value), now: parse($("n").value),
      r: parse($("r").value), infl: $("i").value.trim() === "" ? 0 : parse($("i").value),
      amount: $("c").value.trim() === "" ? 0 : Math.abs(parse($("c").value))
    };
    v.flow = $("dir").value === "take" ? -v.amount : v.amount;
    return v;
  }

  function problem(v) {
    var ids = ["p", "n", "d", "r", "c", "i"];
    for (var k = 0; k < ids.length; k++) {
      var said = TIT.word($(ids[k]).value, WORDS);
      if (said) return said;
    }
    var fields = [["p", "what it was worth at its high"], ["n", "what it\u2019s worth now"],
                  ["r", "the return from here"], ["c", "the monthly amount"], ["i", "inflation"]];
    for (var i = 0; i < fields.length; i++) {
      var raw = $(fields[i][0]).value.trim();
      if (raw === "" && (fields[i][0] === "c" || fields[i][0] === "i")) continue;
      if (raw === "") return "Fill in " + fields[i][1] + ".";
      if (!isFinite(parse(raw))) return "I can\u2019t read " + fields[i][1] + " as a number. Try something like 62,000 or 62k.";
    }
    if (!isFinite(parse($("d").value)) && $("d").value.trim() !== "") return "I can\u2019t read the fall as a number. Try something like 40.";
    if (v.peak <= 0) return "What it was worth at its high has to be more than zero.";
    if (v.now < 0) return "What it’s worth now can’t be below zero.";
    if (v.r <= -100) return "The return has to be above &minus;100%.";
    if (v.infl <= -100) return "Inflation has to be above &minus;100%.";
    return "";
  }

  // ------------------------------------------------------------ formatting

  function pct(x, max) {
    if (!isFinite(x)) return "&infin;";
    var p = x * 100, d = max == null ? (Math.abs(p) >= 100 ? 0 : 1) : max;
    return minus(num(p, d).replace(/\.0+$/, "") + "%");
  }

  function fallText(f) { // 0.3333 -> "33⅓%"
    if (Math.abs(f * 300 - 100) < 1e-6) return "33⅓%";
    if (Math.abs(f * 300 - 200) < 1e-6) return "66⅔%";
    return minus(trim(f * 100, 1) + "%");
  }

  var digits = 0; // decimals for amounts: 2 when the amounts are small, like a share price
  function money(x) { return minus((x < 0 ? "-" : "") + cur + num(Math.abs(x), digits)); }

  function duration(m) {
    if (!isFinite(m)) return "never";
    if (m === 0) return "no time";
    var y = Math.floor(m / 12), mo = m % 12, parts = [];
    if (y) parts.push(y + (y === 1 ? " year" : " years"));
    if (mo) parts.push(mo + (mo === 1 ? " month" : " months"));
    return parts.join(" ");
  }

  // For narrow table cells: "12 yr 6 mo".
  function shortDuration(m) {
    if (!isFinite(m)) return "never";
    var y = Math.floor(m / 12), mo = m % 12, parts = [];
    if (y) parts.push(y + "\u00a0yr");
    if (mo || !y) parts.push(mo + "\u00a0mo");
    return parts.join(" ");
  }

  function monthFromNow(m) {
    var d = new Date();
    d = new Date(d.getFullYear(), d.getMonth() + m, 1);
    return MONTHS[d.getMonth()] + " " + d.getFullYear();
  }

  // --------------------------------------------------------- the answer

  function render() {
    var v = read();
    var issue = problem(v);
    $("ladder").innerHTML = $("years").innerHTML = "";
    if (issue) {
      $("result").innerHTML = '<p class="warn">' + issue + "</p>";
      document.title = BASE_TITLE;
      renderHistory(v);
      saveToAddress();
      return;
    }
    cur = currency();
    digits = v.peak < 1000 ? 2 : 0;
    var r = v.r / 100, infl = v.infl / 100;
    var fall = 1 - v.now / v.peak;
    var fallPct = Math.round(fall * 10000) / 100;
    var notes = TIT.notes(notesFor(v, fallPct));
    var mark = notes.mark;

    var sim = simulate(v.peak, v.now, r, infl, v.flow);
    var html;
    var real = infl ? " in today’s money" : "";

    if (fall < 0) {
      html = '<p class="answer">It’s worth <b>' + pct(-fall) + "</b> more than at its old high, so there’s nothing to get back." + mark("fall") + "</p>" +
        "<p>Enjoy it. Write down how this feels, and read it the next time it’s down.</p>";
      document.title = "Up " + pct(-fall).replace("&minus;", "") + " - " + BASE_TITLE;
    } else if (fall === 0) {
      html = '<p class="answer">It’s exactly at its old high. Nothing to get back.' + mark("fall") + "</p>";
      document.title = BASE_TITLE;
    } else {
      var gain = gainNeeded(fall);
      html = '<p class="answer">A <span class="loss">' + fallText(fall) + "</span> fall" + mark("fall") +
        (isFinite(gain) ? ' needs a <span class="gain">' + pct(gain) + "</span> gain to get back to even.</p>"
                        : " can’t be undone by any gain: nothing grows from zero.</p>");
      document.title = "Down " + fallText(fall) + (isFinite(gain) ? ", needs +" + pct(gain).replace("&minus;", "-") : "") + " - " + BASE_TITLE;

      var at = "At " + minus(trim(v.r, 2)) + "% a year" + mark("return") + (infl ? ", with " + trim(v.infl, 2) + "% inflation," : "");
      if (isFinite(gain)) {
        if (sim.alone !== null) {
          html += "<p>" + at + " that takes <b>" + duration(sim.alone) + "</b>" + real + ", so you’d be back around <b>" +
            monthFromNow(sim.alone) + "</b>.</p>";
        } else if (r <= infl) {
          html += "<p>" + at + " it never gets back: it needs a return above " + (infl ? "inflation" : "zero") + ".</p>";
        } else {
          html += "<p>" + at + " it takes more than 100 years.</p>";
        }
      }

      if (v.flow) {
        var what = (v.flow > 0 ? "Adding " : "Taking out ") + money(Math.abs(v.flow)) + " a month";
        var target = money(v.peak) + (infl ? " in today’s money" : "");
        if (sim.back !== null && !isFinite(gain)) {
          html += "<p>" + what + ", you\u2019d build back to " + target + " in <b>" + duration(sim.back) + "</b> (" + monthFromNow(sim.back) +
            "), all of it from new money and its growth." + mark("flow") + "</p>";
        } else if (sim.back !== null) {
          html += "<p>" + what + ", your balance is back to " + target + " in <b>" + duration(sim.back) + "</b> (" + monthFromNow(sim.back) + ")";
          if (v.flow > 0) {
            var added = v.flow * sim.back;
            html += ". That’s sooner" + (sim.alone !== null ? " than " + duration(sim.alone) : "") + ", but " + money(added) +
              " of the way back is money you added" + (isFinite(gain) && sim.alone !== null ? "; what you already had still needs the full " + duration(sim.alone) : "") + ".";
          } else {
            html += (sim.alone !== null ? ", " + duration(sim.back - sim.alone) + " later than if you left it alone." : ".");
          }
          html += mark("flow") + "</p>";
        } else if (sim.out !== null) {
          html += "<p>" + what + ", the money runs out in <b>" + duration(sim.out) + "</b> (" + monthFromNow(sim.out) +
            ") and never gets back to " + target + "." + mark("flow") + "</p>";
        } else {
          html += "<p>" + what + ", it doesn’t get back to " + target + " within 100 years: the withdrawals eat the growth." + mark("flow") + "</p>";
        }
        if (v.flow < 0) {
          html += '<p class="small">Taking money out after a fall hurts twice: you sell more of your holdings at low prices to raise the same cash, so there’s less left to recover. It’s why a crash early in retirement does more damage than the same crash later on.</p>';
        }
      }

      if (isFinite(gain) && sim.alone) html += compare(sim.alone, fallPct);
    }

    $("result").innerHTML = html + notes.html;
    $("ladder").innerHTML = ladder(fall, r, infl);
    $("years").innerHTML = yearsTable(v, sim, fall);
    renderHistory(v);
    saveToAddress();
  }

  // Put the time in context: the nearest famous recoveries, from the bottom.
  function compare(m, fallPct) {
    var real = HISTORY.filter(function (h) { return isFinite(h.up); }).sort(function (a, b) { return a.up - b.up; });
    // The same fall as a famous one: say how long that one really took.
    var same = real.filter(function (h) { return Math.abs(fallPct - h.fall) <= 0.5; })[0];
    if (same) {
      var real1 = same.after.charAt(0).toUpperCase() + same.after.slice(1);
      return '<p class="small">' + real1 + " really took " + duration(same.up) + " from the bottom" +
        (same.up < m ? ", quicker than the steady-rate answer. Recoveries often start with a burst." : same.up > m ? ", slower than the steady-rate answer." : ".") + "</p>";
    }
    var first = real[0], last = real[real.length - 1];
    var close = real.filter(function (h) { return Math.abs(m - h.up) <= Math.max(2, h.up * 0.12); })[0];
    var text;
    if (close) text = "That\u2019s about as long as " + close.after + " took to get back from the bottom: " + duration(close.up) + ".";
    else if (m < first.up) text = "That\u2019s quicker than any of the famous falls below. The fastest, " + first.after + ", took " + duration(first.up) + " from the bottom.";
    else if (m > last.up) text = "That\u2019s longer than any of the famous falls below. Even " + last.after + " took " + duration(last.up) + " from the bottom.";
    else {
      var lo = real.filter(function (h) { return h.up < m; }).pop(), hi = real.filter(function (h) { return h.up > m; })[0];
      text = "For comparison, from the bottom, " + lo.after + " took " + duration(lo.up) + " to get back, and " + hi.after + " took " + duration(hi.up) + ".";
    }
    return '<p class="small">' + text + "</p>";
  }

  // Common falls, the gain each needs and the time at the person's return.
  function ladder(fall, r, infl) {
    var falls = [0.1, 0.2, 0.25, 1 / 3, 0.4, 0.5, 0.6, 0.75, 0.8, 0.9, 0.95, 0.99];
    var rows = falls.map(function (f) { return { f: f, you: Math.abs(f - fall) < 0.0005 }; });
    if (fall > 0 && fall < 1 && !rows.some(function (x) { return x.you; })) {
      rows.push({ f: fall, you: true });
      rows.sort(function (a, b) { return a.f - b.f; });
    }
    var head = "At " + minus(trim(r * 100, 2)) + "% a year" + (infl ? ", in today’s money" : "");
    return '<table class="ladder"><thead><tr><th>Fall</th><th>Gain to get back</th><th>' + head + "</th></tr></thead><tbody>" +
      rows.map(function (x) {
        var m = monthsToRecover(1, 1 - x.f, r, infl);
        return "<tr" + (x.you ? ' class="you"' : "") + '><td><button type="button" class="as-link" data-fall="' + x.f + '">' +
          fallText(x.f) + "</button>" + (x.you ? ' <span class="small">yours</span>' : "") + "</td><td>+" + pct(gainNeeded(x.f)) +
          "</td><td>" + duration(m) + "</td></tr>";
      }).join("") + "</tbody></table>";
  }

  // One row a year (every 5 years for long spans) until a year after it's back.
  function yearsTable(v, sim, fall) {
    if (fall <= 0) return '<p class="small">Nothing to show: it’s not below its high.</p>';
    var end = sim.back !== null ? sim.back : sim.alone !== null && !v.flow ? sim.alone : null;
    if (v.flow > 0 && sim.alone !== null) end = Math.max(end || 0, sim.alone);
    var years = end !== null ? Math.ceil(end / 12) + 1 : 30;
    if (sim.out !== null) years = Math.min(years, Math.ceil(sim.out / 12));
    years = Math.max(1, Math.min(years, 100));
    var step = years > 60 ? 10 : years > 30 ? 5 : years > 15 ? 2 : 1;
    var flow = v.flow !== 0, infl = v.infl !== 0;
    var rows = "", marked = false;
    for (var y = 0; y <= years; y += step) {
      var last = y + step > years && y !== years ? years : null;
      rows += yearRow(y);
      if (last !== null) rows += yearRow(last);
    }
    function yearRow(y) {
      var p = sim.path[y * 12];
      var span = p.target - v.now;
      var way = span > 0 ? Math.max(0, Math.min(1, (p.bal - v.now) / span)) : 1;
      var isBack = p.bal >= p.target * (1 - 1e-12) && p.bal > 0;
      var cls = isBack && !marked ? ' class="back"' : "";
      if (isBack) marked = true;
      return "<tr" + cls + "><td>" + (y === 0 ? "Now" : "Year " + y) + '</td><td class="when">' + monthFromNow(y * 12) + "</td><td>" + money(p.bal) + "</td>" +
        (flow ? '<td class="opt">' + money(p.alone) + "</td>" : "") +
        (infl ? '<td class="opt">' + money(p.target) + "</td>" : "") +
        '<td class="way">' + (isBack ? "Back" : '<span class="bar" aria-hidden="true"><i style="width:' + (way * 100).toFixed(1) + '%"></i></span> ' + Math.floor(way * 100) + "%") + "</td></tr>";
    }
    return '<p class="small">' + (flow ? "Your balance with the monthly " + (v.flow > 0 ? "additions" : "withdrawals") + ", and what it would be left alone. " : "") +
      (infl ? "The old high rises with inflation, so it shows what you need to buy as much as before. " : "") +
      "&ldquo;Way back&rdquo; is how much of the climb from now to the old high is done.</p>" +
      '<table class="years"><thead><tr><th></th><th class="when">Around</th><th>' + (flow ? "Your balance" : "Worth") + "</th>" +
      (flow ? '<th class="opt">Left alone</th>' : "") + (infl ? '<th class="opt">Old high, inflated</th>' : "") +
      "<th>Way back</th></tr></thead><tbody>" + rows + "</tbody></table>";
  }

  function renderHistory(v) {
    var r = isFinite(v.r) && v.r > -100 ? v.r / 100 : null;
    var infl = isFinite(v.infl) && v.infl > -100 ? v.infl / 100 : 0;
    var head = (r === null ? "At your return" : "At " + minus(trim(r * 100, 2)) + "% a year") + (infl ? ", in today\u2019s money" : "");
    $("history").innerHTML = '<table class="history"><thead><tr><th>What fell</th><th>Fall</th><th class="when">High, low, back</th>' +
      "<th>Low back to high</th><th>" + head + "</th></tr></thead><tbody>" +
      HISTORY.map(function (h) {
        var model = r === null ? "" : shortDuration(monthsToRecover(1, 1 - h.fall / 100, r, infl));
        return '<tr><td><button type="button" class="as-link" data-fall="' + h.fall / 100 + '">' + h.name + "</button></td><td>" +
          (h.about ? "~" : "") + trim(h.fall, 1) + '%</td><td class="when">' + h.high + ", " + h.low + ", " + (h.back || "never") +
          "</td><td>" + (h.back ? shortDuration(h.up) : "never") + "</td><td>" + model + "</td></tr>";
      }).join("") + "</tbody></table>";
  }

  // ------------------------------------------------- keeping fields in step

  function fmtAmount(x) {
    var d = Math.abs(x) < 1000 && Math.round(x) !== x ? 2 : 0;
    return currency() + num(x, d);
  }

  function fallFromAmounts() {
    var p = parse($("p").value), n = parse($("n").value);
    if (p > 0 && n >= 0) $("d").value = trim((1 - n / p) * 100, 2);
  }

  function amountFromFall() {
    var p = parse($("p").value), d = Math.abs(parse($("d").value));
    if (p > 0 && isFinite(d) && d <= 100) $("n").value = fmtAmount(p * (1 - d / 100));
  }

  function setFall(f) {
    $("d").value = trim(f * 100, 2);
    amountFromFall();
    render();
  }

  // ------------------------------------------------------- the page address

  function saveToAddress() {
    var q = new URLSearchParams(), v = read();
    if (isFinite(v.peak)) q.set("p", String(v.peak)); else if ($("p").value) q.set("p", $("p").value);
    if (isFinite(v.now)) q.set("n", String(v.now)); else if ($("n").value) q.set("n", $("n").value);
    if ($("r").value !== "") q.set("r", isFinite(v.r) ? String(v.r) : $("r").value);
    if (v.flow) q.set("f", String(v.flow));
    if (v.infl) q.set("i", String(v.infl));
    if (cur) q.set("cur", cur);
    history.replaceState(null, "", "?" + q.toString());
  }

  function loadFromAddress() {
    var q = new URLSearchParams(location.search);
    cur = TIT.symbolIn(q.get("cur"));
    function amount(k, id) {
      var x = parse(q.get(k));
      if (isFinite(x)) $(id).value = cur + num(x, Math.abs(x) < 1000 && Math.round(x) !== x ? 2 : 0);
    }
    amount("p", "p");
    amount("n", "n");
    ["r", "i"].forEach(function (k) { var x = parse(q.get(k)); if (isFinite(x)) $(k).value = trim(x, 4); });
    var f = parse(q.get("f"));
    if (isFinite(f) && f !== 0) { $("dir").value = f < 0 ? "take" : "add"; $("c").value = cur + num(Math.abs(f), Math.round(f) !== f ? 2 : 0); }
    var d = parse(q.get("d")); // ?d=50 works too
    if (isFinite(d) && q.get("n") === null) { $("d").value = trim(Math.abs(d), 2); amountFromFall(); }
    else fallFromAmounts();
  }

  // ---------------------------------------------------------------- wiring

  $("inputs").addEventListener("input", function (ev) {
    var id = ev.target.id;
    if (id === "d") amountFromFall();
    else if (id === "p" || id === "n") fallFromAmounts();
    render();
  });
  $("inputs").addEventListener("change", function (ev) { if (ev.target.id === "dir") render(); });
  // Amounts can't go below zero, nor a fall past 100%.
  var FROM_ZERO = [0, Infinity];
  TIT.nudge($("inputs"), { p: "money", n: "money", c: "money", d: 1, r: 0.5, i: 0.5 },
    { limits: { p: FROM_ZERO, n: FROM_ZERO, c: FROM_ZERO, d: [0, 100] }, symbol: currency });

  // Clicking a fall in either table tries it, then shows the answer.
  document.addEventListener("click", function (ev) {
    var b = ev.target.closest && ev.target.closest("button[data-fall]");
    if (!b) return;
    setFall(parseFloat(b.getAttribute("data-fall")));
    if (b.closest("#history")) {
      var smooth = !(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
      $("result").scrollIntoView({ behavior: smooth ? "smooth" : "auto", block: "center" });
    }
  });

  TIT.wire();
  loadFromAddress();
  render();

  // For tests.
  window.recovery = { simulate: simulate, monthsToRecover: monthsToRecover, gainNeeded: gainNeeded, HISTORY: HISTORY };
})();
