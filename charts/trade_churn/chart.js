(() => {
  "use strict";
  const el = id => document.getElementById(id);
  if (typeof TRADE_CHURN === "undefined") {
    el("error").textContent = "فایل آمار تجمیعی بارگیری نشد.";
    return;
  }
  const db = TRADE_CHURN;
  const number = new Intl.NumberFormat("fa-IR", { maximumFractionDigits: 1 });
  const fmt = n => n == null ? "—" : number.format(n);
  const pct = n => n == null ? "تعریف‌نشده" : fmt(n) + "٪";
  const months = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"];
  const quarters = ["بهار", "تابستان", "پاییز", "زمستان"];
  const headings = ["دورهٔ مبنا", "دورهٔ بررسی", "روابط مبنا", "روابط فعلی", "جدید", "حذف‌شده", "پایدار", "خالص تغییر", "نرخ گردش"];
  const rendered = [];
  const controls = Array.from(document.querySelectorAll("select"));
  Object.entries(db.industries).forEach(([id, title]) =>
    el("industry").add(new Option(fmt(Number(id)) + " — " + title, id)));
  el("head").innerHTML = "<tr>" + headings.map(h => "<th scope='col'>" + h + "</th>").join("") + "</tr>";

  function periodLabel(id, mode, long = false) {
    if (mode === "annual") return yearText(id) +
      (long ? " (ماه‌های ۱ تا " + fmt(db.end) + ")" : "");
    const names = mode === "month" ? months : quarters;
    return names[id % names.length] + " " + yearText(Math.floor(id / names.length));
  }

  function yearText(year) {
    return String(year).replace(/\d/g, d => "۰۱۲۳۴۵۶۷۸۹"[d]);
  }

  function metrics(triple) {
    if (!triple) return null;
    const [prev, curr, persistent] = triple;
    const added = curr - persistent, lost = prev - persistent;
    const union = prev + added;
    const share = n => union ? 100 * n / union : null;
    return { prev, curr, added, lost, persistent, net: added - lost,
      addedShare: share(added), lostShare: share(lost), rate: share(added + lost) };
  }

  function reportAudit() {
    const a = db.audit;
    el("quality").textContent = `در ${fmt(a.rows)} ردیف سال‌های ۱۳۹۹ تا ۱۴۰۴، ${fmt(a.negative)} ردیف منفی، ${fmt(a.zero)} ردیف صفر و ${fmt(a.missingUSD)} ردیف فاقد ارزش دلاری ثبت شد. تعداد ردیف‌های فاقد کد کالا، کشور و گمرک به‌ترتیب ${fmt(a.missing_hs)}، ${fmt(a.missing_country)} و ${fmt(a.missing_customs_name)} بود. ${fmt(a.missingIndustry)} ردیف شماره یا عنوان صنعت نداشت. در کلید «ماه × جهت تجارت × کالا × کشور × گمرک» تعداد ردیف‌های اضافهٔ تکراری ${fmt(a.duplicateExtras)} بود. ${fmt(a.multiSource)} ردیف جدول از بیش از یک ردیف منبع ساخته شده است.`;
    function variant(label, v) {
      const pair = v.example.length ? " (مانند «" + v.example[0].join("» و «") + "»)" : "";
      return fmt(v.count) + " گروه املایی برای " + label + pair;
    }
    el("labels").textContent = "با یکسان‌سازی ی و ک، فاصله و نیم‌فاصله، " +
      variant("کشور", a.countryVariants) + " و " + variant("گمرک", a.customs_nameVariants) +
      " در رکوردهای این بازه یافت شد. شمارش نمودار بر اساس نام ثبت‌شده است. تفاوت املا یا تغییر نام رسمی می‌تواند به‌صورت ورود و خروج ظاهر شود.";
    const changes = Object.entries(a.nameChanges).map(([flow, names]) => {
      const direction = flow === "export" ? "صادرات" : "واردات";
      const [countryIn, countryOut] = names.country;
      const [customsIn, customsOut] = names.customs_name;
      return `در ${direction}، ${fmt(countryIn)} نام کشور اضافه و ${fmt(countryOut)} نام حذف شد. برای گمرک‌ها این تعداد به‌ترتیب ${fmt(customsIn)} و ${fmt(customsOut)} بود.`;
    });
    el("nameChanges").textContent = "در ماه‌های مشترک ۱۴۰۴ و ۱۴۰۳، نام‌های متمایز ثبت‌شده در کل ردیف‌های هر جهت تجارت را هم مقایسه کردیم. " +
      changes.join(" ") + " از روی نام به‌تنهایی نمی‌توان تغییر نام را از تغییر پوشش تجارت تشخیص داد.";
    el("codes").textContent = "برای بررسی تغییر تعرفه، در ماه‌های مشترک هر دو جهت تجارت، جفت کدهای HS8 خروجی و ورودی با شرح یکسان پس از یکسان‌سازی نگارش را شمردیم. شرح باید در هر سال به یک کد یکتا مربوط باشد. تعداد جفت‌های مشکوک نسبت به سال قبل، " +
      Object.entries(a.codePairs).map(([year, n]) => yearText(year) + " (" + fmt(n) + " جفت)").join("، ") +
      " بود. تأیید تغییر کد به جدول تطبیق رسمی تعرفه‌ها نیاز دارد.";
  }

  function render() {
    const flow = el("flow").value, mode = el("frequency").value;
    const level = el("level").value, hs = el("hs").value.slice(2);
    const percent = el("unit").value === "percent";
    const ids = db.calendar[flow][mode];
    const records = db.series[flow][el("industry").value][[hs, level, mode].join("/")].map(metrics);
    const labels = ids.map(id => periodLabel(id, mode));
    const cells = ids.map((id, i) => {
      const r = records[i];
      return [periodLabel(id - 1, mode, true), periodLabel(id, mode, true),
        ...(r ? [r.prev, r.curr, r.added, r.lost, r.persistent, r.net].map(fmt).concat(pct(r.rate))
          : Array(7).fill("—"))];
    });
    const window = mode === "annual" ? "برای هر سال، ماه‌های ۱ تا " + fmt(db.end) + " با همین ماه‌ها در سال قبل مقایسه شده‌اند."
      : mode === "quarter" ? "هر فصل کامل با فصل بلافاصله قبل مقایسه شده است."
        : "هر ماه گزارش‌شده با ماه بلافاصله قبل مقایسه شده است.";
    el("coverage").textContent = window + (ids.length ? " آخرین دورهٔ بررسی " + labels.at(-1) + " است." : "");
    el("rows").innerHTML = cells.map(values => "<tr>" + values.map(v => "<td>" + v + "</td>").join("") + "</tr>").join("");
    const latest = records.at(-1)?.rate;
    const previousRates = records.slice(0, -1).map(r => r?.rate).filter(r => r != null);
    el("finding").textContent = latest == null ? "نرخ گردش برای آخرین مقایسهٔ انتخاب‌شده قابل محاسبه نیست."
      : "نرخ گردش در " + labels.at(-1) + " برابر " + pct(latest) + " بود." +
        (mode === "annual" && previousRates.length ? " دامنهٔ چهار سال پیش از آن در این انتخاب " +
          pct(Math.min(...previousRates)) + " تا " + pct(Math.max(...previousRates)) + " بود." : "");

    if (typeof Highcharts === "undefined") {
      el("error").textContent = "Highcharts بارگیری نشد. ارقام در جدول مقایسهٔ دوره‌ها در دسترس‌اند.";
      return;
    }
    while (rendered.length) rendered.pop().destroy();
    const compact = el("columns").clientWidth < 540;
    const step = Math.max(1, Math.ceil(labels.length / (compact ? 5 : 10)));
    const common = {
      chart: { style: { fontFamily: 'Tahoma, sans-serif' }, animation: false, marginLeft: compact ? 53 : 78, marginRight: 12 },
      title: { text: undefined }, credits: { enabled: false }, legend: { enabled: false },
      xAxis: { categories: labels, reversed: false, tickLength: 0, crosshair: true,
        labels: { step, autoRotation: [], style: { fontSize: "11px" } } },
      tooltip: { shared: true, useHTML: true, style: { fontFamily: 'Tahoma, sans-serif' },
        formatter: function () {
          const values = cells[this.x];
          return "<div class='tip' lang='fa'>" + headings.map((h, j) =>
            "<div><span>" + h + "</span><b>" + values[j] + "</b></div>").join("") + "</div>";
        } },
      plotOptions: { series: { animation: false, states: { inactive: { opacity: 1 } } } }
    };
    const upper = records.map(r => r ? (percent ? r.addedShare : r.added) : null);
    const lower = records.map(r => {
      const n = r && (percent ? r.lostShare : r.lost);
      return n == null ? null : -n;
    });
    const yTitle = percent ? "درصد از اجتماع دو دوره" : "تعداد روابط";
    rendered.push(Highcharts.chart("columns", Highcharts.merge(common, {
      chart: { type: "column" },
      yAxis: { title: { text: compact ? undefined : yTitle }, allowDecimals: percent,
        labels: { formatter() { return fmt(this.value) + (percent ? "٪" : ""); } },
        gridLineColor: "#e8eded", plotLines: [{ value: 0, color: "#2c424a", width: 2, zIndex: 5 }] },
      plotOptions: { column: { grouping: false, borderWidth: 0, borderRadius: 0, maxPointWidth: 56 } },
      series: [{ name: "روابط جدید", color: "#168360", data: upper },
        { name: "روابط حذف‌شده", color: "#bd4745", data: lower }]
    })));
    rendered.push(Highcharts.chart("rates", Highcharts.merge(common, {
      chart: { type: "line" },
      yAxis: { title: { text: compact ? undefined : "نرخ گردش (٪)" }, min: 0, max: 100, tickPositions: [0, 25, 50, 75, 100],
        gridLineColor: "#e8eded", labels: { formatter() { return fmt(this.value) + "٪"; } } },
      series: [{ name: "نرخ گردش", color: "#245e83", lineWidth: 2.5,
        marker: { enabled: true, radius: mode === "month" ? 2 : 3.5 }, data: records.map(r => r?.rate ?? null) }]
    })));
  }

  reportAudit();
  controls.forEach(control => control.addEventListener("change", render));
  render();
})();
