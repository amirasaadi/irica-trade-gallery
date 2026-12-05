(() => {
  "use strict";

  const $ = id => document.getElementById(id);
  if (typeof TRADE_NETWORK_TVD === "undefined" || typeof Highcharts === "undefined") {
    $("error").hidden = false;
    $("error").textContent = "فایل آمار یا فایل‌های نمودار در دسترس نیستند.";
    return;
  }

  const data = TRADE_NETWORK_TVD;
  const months = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
  const metrics = ["کالا", "کشور", "گمرک", "شبکهٔ تأمین‌کننده", "شبکهٔ گمرکی", "شبکهٔ کامل"];
  const colors = ["#5377a7", "#9c4686", "#986018", "#46782b", "#6a549f", "#006963"];
  const modes = {mom: "ماه‌به‌ماه", yoy: "ماه مشابه سال قبل", rolling: "سه‌ماههٔ متحرک", annual: "سالانه با ماه‌های مشترک"};
  const visible = metrics.map((_, i) => i === 5);
  const numberFormat = new Intl.NumberFormat("fa-IR", {maximumFractionDigits: 2});
  const shortFormat = new Intl.NumberFormat("fa-IR", {maximumFractionDigits: 1});
  const countFormat = new Intl.NumberFormat("fa-IR", {maximumFractionDigits: 0});
  const yearFormat = new Intl.NumberFormat("fa-IR", {useGrouping: false});
  const signedFormat = new Intl.NumberFormat("fa-IR", {maximumFractionDigits: 2, signDisplay: "exceptZero"});
  const format = (v, formatter = numberFormat) => v == null ? "—" : formatter.format(v);
  const percent = v => v == null ? "تعریف‌نشده" : `${format(v)}٪`;
  const monthKey = (y, m) => `${y}-${String(m).padStart(2, "0")}`;
  const yearText = y => yearFormat.format(y);
  const monthText = (y, m) => `${months[m - 1]} ${yearText(y)}`;
  const fromKey = key => key.split("-").map(Number);
  const range = months.slice(0, data.end);

  function periodText(key) {
    const [kind, end] = key.split(":");
    const [year, month] = fromKey(end);
    if (kind === "month") return monthText(year, month);
    if (kind === "annual") return data.end === 1 ? monthText(year, 1) : `فروردین تا ${monthText(year, month)}`;
    const start = year * 12 + month - 3;
    return `${monthText(Math.floor(start / 12), start % 12 + 1)} تا ${monthText(year, month)}`;
  }

  Object.entries(data.industries).forEach(([key, title]) => $("industry").add(new Option(title, key)));
  metrics.forEach((metric, i) => $("metric").add(new Option(metric, i, i === 5, i === 5)));

  Highcharts.setOptions({
    lang: {
      resetZoom: "بازنشانی زوم",
      resetZoomTitle: "بازگشت به بازهٔ کامل",
      accessibility: {
        chartContainerLabel: "نمودار تعاملی تغییر ساختار تجارت",
        svgContainerLabel: "نمودار تعاملی",
        graphicContainerLabel: "نمودار تعاملی",
        screenReaderSection: {
          beforeRegionLabel: "شرح نمودار", afterRegionLabel: "پایان نمودار",
          endOfChartMarker: "پایان نمودار"
        },
        axis: {
          xAxisDescriptionSingular: "محور افقی زمان است.",
          yAxisDescriptionSingular: "محور عمودی مقدار شاخص را نشان می‌دهد.",
          timeRangeDays: "بازهٔ زمانی شامل {range} روز است.",
          rangeCategories: "بازه شامل {numCategories} دوره است.",
          rangeFromTo: "بازه از {rangeFrom} تا {rangeTo} است."
        },
        legend: {legendLabel: "راهنمای خطوط", legendItem: "نمایش یا پنهان‌کردن {itemName}"},
        chartTypes: {
          lineSingle: "نمودار خطی",
          lineMultiple: "نمودار خطی با {numSeries} خط",
          defaultSingle: "نمودار تغییر ساختار تجارت",
          combinationChart: "نمودار مقایسهٔ تاریخی"
        },
        series: {nullPointValue: "تعریف‌نشده"},
        zoom: {resetZoomButton: "بازنشانی زوم"}
      }
    },
    chart: {animation: false, style: {fontFamily: "Tahoma, Segoe UI, sans-serif"}, spacing: [10, 4, 10, 4]},
    title: {text: null},
    credits: {enabled: false},
    legend: {itemStyle: {color: "#203943", fontSize: "12px"}, rtl: true},
    plotOptions: {series: {animation: false, connectNulls: false, marker: {enabled: false}}},
    tooltip: {useHTML: true, padding: 8},
    accessibility: {enabled: true, landmarkVerbosity: "disabled"}
  });

  const linearAxis = {
    min: 0, max: 100, tickInterval: 25,
    title: {text: "TVD (درصد)"},
    labels: {formatter() { return format(this.value); }}
  };
  const timeAxis = {
    title: {text: null}, tickLength: 0,
    labels: {style: {color: "#465e65"}}
  };

  function context() {
    return {
      scope: data.series[$("flow").value][$("industry").value],
      size: ["HS2", "HS4", "HS6", "HS8"].indexOf($("hs").value),
      mode: $("mode").value,
      metric: Number($("metric").value)
    };
  }

  function tooltip(scope, item, size, metric) {
    if (!item) return "";
    const a = scope.periods[item.base];
    const b = scope.periods[item.current];
    const value = item.tvd?.[size][metric] ?? null;
    const change = a.net != null && a.net !== 0 && b.net != null ? 100 * (b.net / a.net - 1) : null;
    const row = (label, before, after, style) => `<tr><th scope="row">${label}</th><td>${format(before, style)}</td><td>${format(after, style)}</td></tr>`;
    return `<div class="tip"><strong>${metrics[metric]} · ${percent(value)}</strong>
      <table><thead><tr><th></th><th>مبنا<br>${periodText(item.base)}</th><th>بررسی<br>${periodText(item.current)}</th></tr></thead><tbody>
      ${row("ارزش خالص (دلار)", a.net, b.net, numberFormat)}
      ${row("ارزش مثبت (دلار)", a.positive, b.positive, numberFormat)}
      ${row("روابط فعال", a.active?.[size][metric], b.active?.[size][metric], countFormat)}
      </tbody></table>تغییر ارزش کل خالص ${percent(change)}</div>`;
  }

  const charts = {};
  function renderChart(id, config) {
    charts[id]?.destroy();
    charts[id] = Highcharts.chart(id, config);
  }

  function renderTrend({scope, mode, size}) {
    const items = Object.values(scope.comparisons[mode]);
    const annual = mode === "annual";
    const categories = items.map(({current}) => {
      const [y, m] = fromKey(current.split(":")[1]);
      return annual ? yearText(y) : monthText(y, m);
    });
    renderChart("trend", {
      chart: {zooming: {type: "x", resetButton: {position: {align: "left", x: 8, y: 0}}}},
      accessibility: {description: $("trend-note").textContent},
      xAxis: {
        ...timeAxis, categories,
        labels: {...timeAxis.labels, autoRotation: [-30, -45]},
        tickPositioner: annual ? undefined : function () {
          const first = Math.max(0, Math.ceil(this.min));
          const last = Math.min(categories.length - 1, Math.floor(this.max));
          const target = Math.max(4, Math.floor(this.len / 77));
          const step = [1, 2, 3, 6, 12].find(n => (last - first) / n <= target) ?? 12;
          const ticks = [];
          for (let i = Math.ceil(first / step) * step; i <= last; i += step) ticks.push(i);
          return ticks;
        }
      },
      yAxis: linearAxis,
      tooltip: {
        formatter() { return tooltip(scope, items[this.x], size, this.series.options.custom.metric); }
      },
      series: metrics.map((name, metric) => ({
        name, custom: {metric}, color: colors[metric], visible: visible[metric],
        lineWidth: metric === 5 ? 3.75 : 2,
        zIndex: metric === 5 ? 2 : 1,
        marker: {enabled: annual, radius: metric === 5 ? 4 : 3},
        data: items.map(item => item.tvd?.[size][metric] ?? null),
        events: {
          show() { visible[metric] = true; },
          hide() { visible[metric] = false; }
        }
      }))
    });
  }

  function renderHistory({scope, size, metric, mode}) {
    const annual = mode === "annual";
    $("history-card").hidden = annual;
    const heading = annual ? $("heat-heading") : $("history-card").firstElementChild;
    if ($("history-control").parentElement !== heading) heading.append($("history-control"));
    if (annual) {
      charts.history?.destroy();
      delete charts.history;
      return;
    }
    $("history-note").textContent = "نوار رنگی کمینه و بیشینهٔ هر ماه را در سال‌های ۱۴۰۰ تا ۱۴۰۳، در صورت وجود هر چهار مشاهده، نشان می‌دهد.";
    const comparisons = scope.comparisons[mode];
    const historicalColors = ["#849aaf", "#a38bae", "#779a8a", "#b28c65"];
    const lines = data.years.map((year, i) => {
      const latest = i === data.years.length - 1;
      return {
        name: yearText(year), color: latest ? colors[5] : historicalColors[i],
        lineWidth: latest ? 3.75 : 1.8, zIndex: latest ? 3 : 2,
        dashStyle: latest ? "Solid" : ["ShortDash", "ShortDot", "Dash", "ShortDashDot"][i],
        marker: {enabled: latest, radius: 3},
        data: months.map((_, j) => comparisons[monthKey(year, j + 1)].tvd?.[size][metric] ?? null)
      };
    });
    const band = months.map((_, j) => {
      const values = lines.slice(0, -1).map(series => series.data[j]);
      return values.every(v => v != null) ? [Math.min(...values), Math.max(...values)] : [null, null];
    });
    renderChart("history", {
      accessibility: {description: $("history-note").textContent},
      xAxis: {...timeAxis, categories: months},
      yAxis: linearAxis,
      tooltip: {
        formatter() {
          const index = this.series.index - 1;
          return tooltip(scope, comparisons[monthKey(data.years[index], this.x + 1)], size, metric);
        }
      },
      series: [{
        type: "arearange", name: "دامنهٔ تاریخی", data: band, color: "#9cbdb7",
        fillOpacity: 0.32, lineWidth: 0, enableMouseTracking: false, zIndex: 0,
        accessibility: {enabled: false}
      }, ...lines]
    });
  }

  function renderHeat({scope, size, metric, mode}) {
    const annual = mode === "annual";
    const comparisons = scope.comparisons[mode];
    const count = annual ? 1 : months.length;
    const points = data.years.flatMap((year, y) => Array.from({length: count}, (_, x) => {
      const item = comparisons[monthKey(year, annual ? data.end : x + 1)];
      return {x, y, value: item.tvd?.[size][metric] ?? null, custom: {item}};
    }));
    $("heat-note").textContent = annual
      ? `${metrics[metric]} · هر خانه مقایسهٔ کل بازهٔ ${range[0]} تا ${range.at(-1)} با همان بازه در سال پیش است.`
      : `${metrics[metric]} · خانهٔ خاکستری یعنی TVD برای آن ماه تعریف نشده است.`;
    renderChart("heatmap", {
      chart: {type: "heatmap"},
      accessibility: {description: $("heat-note").textContent},
      xAxis: {...timeAxis, categories: annual ? ["مقایسهٔ سالانه"] : months},
      yAxis: {categories: data.years.map(yearText), reversed: true, title: {text: null}},
      colorAxis: {
        min: 0, max: 100, tickInterval: 25,
        stops: [[0, "#e1f3ed"], [0.45, "#70b5a5"], [1, "#004943"]],
        labels: {formatter() { return percent(this.value); }}
      },
      tooltip: {formatter() { return tooltip(scope, this.options.custom.item, size, metric); }},
      series: [{
        name: `TVD ${metrics[metric]}`, data: points,
        marker: {enabled: true},
        borderWidth: 2, borderColor: "#fff", nullColor: "#e5e9ec", nullInteraction: true,
        dataLabels: {
          enabled: true, allowOverlap: true, align: "center",
          style: {fontSize: "11px", color: "contrast", textOutline: "none"},
          formatter() { return format(this.point.value, shortFormat); },
          nullFormatter() { return "—"; }
        }
      }],
      responsive: {rules: [{condition: {maxWidth: 520}, chartOptions: {
        xAxis: {labels: {rotation: -55}},
        plotOptions: {series: {dataLabels: {style: {fontSize: "9px"}}}}
      }}]}
    });
  }

  function tableRow(target, fields, head = false) {
    const row = target.insertRow();
    fields.forEach((field, i) => {
      const cell = document.createElement(head || i === 0 ? "th" : "td");
      if (cell.tagName === "TH") cell.scope = head ? "col" : "row";
      cell.textContent = field;
      if (target.closest(".summary") && i === 5) cell.className = "latest";
      row.append(cell);
    });
  }

  function renderSummary({scope, size, mode}) {
    const summaryMode = mode === "annual" ? "yoy" : mode;
    const summary = scope.summary[summaryMode];
    const common = summary.months.map(m => months[m - 1]);
    const units = "واحد درصد";
    const title = `میانگین فاصله‌های ماهانه به روش ${modes[summaryMode]} در ${format(common.length)} ماه مشترک از ${format(data.end)} ماه نخست`;
    $("summary-note").textContent = common.length
      ? `${title} (${common.join("، ")}) در هر سال. ستون آخر شمار ماه‌های ۱۴۰۴ بالاتر از بیشینهٔ چهار سال پیش در همان ماه را نشان می‌دهد.`
      : `${title}. مشاهدهٔ مشترک معتبری برای هر پنج سال وجود ندارد.`;
    $("summary-head").replaceChildren();
    $("summary-body").replaceChildren();
    tableRow($("summary-head"), ["شاخص TVD", ...data.years.map(yearText), `اختلاف ۱۴۰۴ (${units})`, "ماه بالاتر از بیشینهٔ تاریخی"], true);
    summary.metrics[size].forEach((row, i) => {
      tableRow($("summary-body"), [metrics[i], ...row.means.map(v => v == null ? "—" : percent(v)),
        format(row.delta, signedFormat),
        row.above == null ? "—" : `${format(row.above)} از ${format(common.length)}`]);
    });
  }

  function renderAdjustments({scope, mode}) {
    const target = $("adjustments");
    target.replaceChildren();
    for (const {base, current} of Object.values(scope.comparisons[mode])) {
      const cells = [base, current].flatMap(key => {
        const period = scope.periods[key];
        return [periodText(key), format(period.negativeCount, countFormat), format(period.negativeUSD)];
      });
      tableRow(target, cells);
    }
  }

  function renderAll() {
    const state = context();
    const available = Object.entries(data.coverage[$("flow").value]).filter(([, m]) => !m.invalidRows);
    const latest = available.map(([key]) => key).sort().at(-1);
    $("coverage").textContent = `آخرین ماه معتبر ${latest ? monthText(...fromKey(latest)) : "—"} · بازهٔ سالانه ${range[0]} تا ${range.at(-1)} (${format(data.end)} ماه مشترک)`;
    renderTrend(state);
    renderHistory(state);
    renderHeat(state);
    renderSummary(state);
    renderAdjustments(state);
  }

  $("validation").textContent = `SQL مستقل با ${format(data.validation.periods)} نقطهٔ ماه‌به‌ماه واردات در شبکهٔ کامل هشت‌رقمی، از ${monthText(...fromKey(data.validation.first))} تا ${monthText(...fromKey(data.validation.last))}، تطبیق داده شد.`;
  ["flow", "industry", "hs", "mode"].forEach(id => $(id).addEventListener("change", renderAll));
  $("metric").addEventListener("change", () => {
    const state = context();
    renderHistory(state);
    renderHeat(state);
  });
  renderAll();
})();
