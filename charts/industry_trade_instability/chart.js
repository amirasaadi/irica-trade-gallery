(() => {
  "use strict";
  const data = INDUSTRY_TVD;
  const $ = id => document.getElementById(id);
  const industries = Object.entries(data.industries).sort(([a], [b]) => Number(a) - Number(b));
  const months = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
  const numbers = new Intl.NumberFormat("fa-IR", {maximumFractionDigits: 2});
  const years = new Intl.NumberFormat("fa-IR", {useGrouping: false});
  const fmt = n => n == null ? "—" : numbers.format(n);
  const pct = n => n == null ? "—" : fmt(n) + "٪";
  const signed = n => n > 0 ? "+" + fmt(n) : fmt(n);
  const esc = s => String(s).replace(/[&<>"']/g, ch => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[ch]));
  const monthText = id => months[id % 12] + " " + years.format(Math.floor(id / 12));
  const periodText = (end, width) => width === 1 ? monthText(end) : monthText(end - width + 1) + " تا " + monthText(end);
  const statusText = {valid: "معتبر", incomplete: "گزارش ناقص یا ناموجود", absent: "فاقد داده", empty: "فاقد مقدار مثبت"};
  let descending = true;
  let chart;

  function selection() {
    return {flow: $("flow").value, measure: $("measure").value, mode: $("mode").value, level: Number($("level").value)};
  }

  function tooltip(point, {flow, measure, mode, level}) {
    const [number, title] = industries[point.y];
    const sector = data.series[flow][number];
    const series = sector?.[measure];
    const comparison = series?.comparisons[mode][point.x];
    const [width, lag] = data.modes[mode];
    const current = data.start + point.x;
    const ends = [current - lag, current];
    function stats(metric, end) {
      const known = sector?.[metric].periods[width][end - data.first];
      if (known) return known;
      const complete = Array.from({length: width}, (_, i) => end - i).every(m => data.coverage[flow].includes(m));
      return {status: complete ? "absent" : "incomplete"};
    }
    const selected = ends.map(end => stats(measure, end));
    const dollars = ends.map(end => stats("usd", end).net);
    const growth = dollars[0] > 0 && dollars[1] != null ? 100 * (dollars[1] - dollars[0]) / dollars[0] : null;
    const active = selected.map(p => p.active?.[level]);
    const observedEmpty = active.every(n => n != null) && active.includes(0);
    const common = comparison?.shared[level] ?? (observedEmpty ? 0 : null);
    const pair = (label, a, b) => `<tr><th>${label}</th><td>${a}</td><td>${b}</td></tr>`;
    return `<div class="tip"><strong>${fmt(+number)} · ${esc(title)}</strong>
      <p class="score">تغییر ساختاری (TVD) <bdi>${pct(point.value)}</bdi></p>
      <table><thead><tr><th></th><th>دورهٔ اول</th><th>دورهٔ دوم</th></tr></thead><tbody>
      ${pair("بازه", ...ends.map(end => periodText(end, width)))}
      ${pair("وضعیت", ...selected.map(s => statusText[s.status]))}
      ${pair("ارزش خالص (دلار)", ...dollars.map(fmt))}
      ${measure === "kg" ? pair("وزن خالص (کیلوگرم)", ...selected.map(p => fmt(p.net))) : ""}
      ${pair(measure === "usd" ? "مبنای سهم (دلار)" : "مبنای سهم (کیلوگرم)", ...selected.map(p => fmt(p.positive)))}
      ${pair("تعداد روابط", ...active.map(fmt))}
      </tbody></table>
      <p>تغییر ارزش دلاری <bdi>${pct(growth)}</bdi></p>
      <p>روابط ایجادشده ${fmt(common == null ? null : active[1] - common)} · حذف‌شده ${fmt(common == null ? null : active[0] - common)} · مشترک ${fmt(common)}</p></div>`;
  }

  function drawTable({flow, measure, mode, level}) {
    const rows = industries.map(([id, title]) => ({id, title, s: data.series[flow][id]?.[measure].summary[mode][level]}));
    const valid = rows.filter(r => r.s?.delta != null);
    $("finding").textContent = valid.length
      ? `میانگین تغییر ساختاری در ${fmt(valid.filter(r => r.s.delta > 1e-9).length)} صنعت از ${fmt(valid.length)} صنعت قابل‌مقایسه، بالاتر از میانگین تاریخی است.`
      : "برای این انتخاب، مقایسهٔ تاریخی معتبر در دسترس نیست.";
    rows.sort((a, b) => {
      const x = a.s?.delta, y = b.s?.delta;
      if (x == null || y == null) return Number(x == null) - Number(y == null) || a.id - b.id;
      return (descending ? y - x : x - y) || a.id - b.id;
    });
    $("sort-col").setAttribute("aria-sort", descending ? "descending" : "ascending");
    $("arrow").textContent = descending ? "↓" : "↑";
    $("rows").innerHTML = rows.map(({id, title, s}) => {
      const peak = s?.peak == null ? "—" : s.peakMonths.map(m => months[m - 1]).join("، ") + " · " + pct(s.peak);
      return `<tr><th scope="row">${fmt(+id)} · ${esc(title)}</th>
        <td title="${(s?.months || []).map(m => months[m-1]).join("، ")}">${fmt(s?.months.length ?? 0)}</td>
        <td>${fmt(s?.past)}</td><td>${fmt(s?.latest)}</td><td class="delta"><bdi>${signed(s?.delta)}</bdi></td>
        <td>${fmt(s?.ratio)}</td><td>${peak}</td></tr>`;
    }).join("");
  }

  function render() {
    const state = selection();
    const {flow, measure, mode, level} = state;
    const points = industries.flatMap(([n], y) =>
      Array.from({length: 60}, (_, x) => ({x, y, value: data.series[flow][n]?.[measure].comparisons[mode][x]?.tvd[level] ?? null})));
    const last = data.coverage[flow].at(-1);
    $("coverage").textContent = last == null ? "برای این جهت، گزارش ماهانه موجود نیست." : `آخرین گزارش ${$("flow").selectedOptions[0].text} در منبع تا ${monthText(last)} است.`;
    drawTable(state);
    if (chart) chart.destroy();
    chart = Highcharts.chart("heatmap", {
      lang: {resetZoom: "بازنشانی زوم", resetZoomTitle: "نمایش همهٔ ماه‌ها"},
      chart: {type: "heatmap", animation: false, zooming: {type: "x"}, style: {fontFamily: "Tahoma, Segoe UI, sans-serif"}},
      title: {text: null}, credits: {enabled: false},
      accessibility: {description: "ماه‌ها از چپ به راست و صنایع با ترتیب شماره از بالا به پایین قرار دارند."},
      legend: {align: "center", symbolWidth: 200, title: {text: "تغییر ساختاری (TVD)"}},
      xAxis: [{
        categories: Array.from({length: 60}, (_, x) => monthText(data.start + x)),
        reversed: false, minRange: 1, tickInterval: 1, startOnTick: false, endOnTick: false,
        labels: {step: 1, rotation: 0, style: {fontSize: "10px"}, formatter() { return fmt(this.pos % 12 + 1); }},
        title: {text: "ماه سال"}, gridLineWidth: 0, tickLength: 0,
        plotLines: [11.5, 23.5, 35.5, 47.5].map(value => ({value, color: "#49676a", width: 2, zIndex: 5}))
      }, {
        linkedTo: 0, opposite: true,
        tickPositioner() {
          const axis = this.chart.xAxis[0];
          const positions = [];
          for (let start = 0; start < 60; start += 12) {
            const first = Math.max(start, Math.ceil(axis.min));
            const last = Math.min(start + 11, Math.floor(axis.max));
            if (first <= last) positions.push((first + last) / 2);
          }
          return positions;
        },
        tickLength: 0, lineWidth: 0, gridLineWidth: 0,
        labels: {style: {fontWeight: "bold"}, formatter() { return years.format(1400 + Math.floor(this.pos / 12)); }}
      }],
      yAxis: {categories: industries.map(([n, title]) => fmt(+n) + " · " + title), reversed: true,
        title: {text: null}, gridLineWidth: 0, tickInterval: 1,
        labels: {step: 1, useHTML: true, formatter() { return '<span class="axis-title">' + esc(this.value) + "</span>"; }}},
      colorAxis: {min: 0, max: 100, tickPositions: [0, 25, 50, 75, 100],
        stops: [[0, "#eff8f3"], [0.35, "#9bd5c3"], [0.68, "#31988f"], [1, "#073e4e"]],
        labels: {formatter() { return pct(this.value); }}},
      tooltip: {useHTML: true, outside: true, animation: false, formatter() { return tooltip(this, state); }},
      plotOptions: {series: {animation: false}},
      series: [{name: "تغییر ساختاری", data: points, nullColor: "#d1d2cf", nullInteraction: true,
        borderWidth: 0.6, borderColor: "#fff", states: {hover: {borderWidth: 2, borderColor: "#182f37"}}}]
    });
  }

  for (const id of ["flow", "measure", "level", "mode"]) $(id).addEventListener("change", render);
  $("sort").addEventListener("click", () => { descending = !descending; drawTable(selection()); });
  render();
})();
