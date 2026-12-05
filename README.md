# گالری نمودارهای Explore IRICA

این پوشه یک سایت ایستا برای GitHub Pages است. فایل‌ها با هم کار می‌کنند؛ هنگام بارگذاری، کل پوشه را در ریشهٔ مخزن قرار دهید.

## انتشار در GitHub Pages

1. در GitHub یک مخزن **Public** بسازید.
2. همهٔ محتویات این پوشه (`index.html`، `viewer.html` و پوشهٔ `charts/`) را در ریشهٔ شاخهٔ `main` مخزن قرار دهید.
3. در مخزن، به **Settings → Pages** بروید.
4. در بخش **Build and deployment**، گزینهٔ **Deploy from a branch** را انتخاب کنید؛ شاخهٔ `main` و پوشهٔ `/(root)` را تنظیم و ذخیره کنید.
5. پس از آماده‌شدن انتشار، GitHub نشانی سایت را در همان صفحه نشان می‌دهد. معمولاً شکل آن `https://<username>.github.io/<repository>/` است.

## دسترسی و وابستگی‌ها

GitHub Pages عمومی است؛ فایل‌های مخزن و سایت را هرکس می‌تواند ببیند. برای مدیر نیازی به ورود یا ثبت‌نام نیست. نمودارهای سه‌بعدی برای بارگیری ECharts یا Highcharts از CDN به اینترنت نیاز دارند. استفاده از Highcharts تابع شرایط مجوز آن است. پیش‌نمایش TVD از فایل فشردهٔ همراه همین پوشه استفاده می‌کند.

## Trade Churn

[نمودار گردش روابط تجاری](charts/trade_churn/index.html) از آمار تجمیعی همراه پروژه استفاده می‌کند و مستقیماً از روی دیسک هم باز می‌شود. برای بازسازی آمار از ریشهٔ پروژه، با محیط پایتون شامل `pandas`، `psycopg2` و `python-dotenv` اجرا کنید.

```sh
.venv/bin/python charts/trade_churn/build.py
```

این دستور با تنظیمات `.env` در یک تراکنش فقط‌خواندنی از `final_irica.public.trade_clean` می‌خواند و `charts/trade_churn/data.js` را پس از تکمیل محاسبه جایگزین می‌کند. ماه‌های مشترک سال‌ها و کامل‌بودن فصل‌ها از پوشش هر جهت تجارت به دست می‌آید. نسخهٔ محلی Highcharts 12.4.0 همراه این نمودار است.

## Trade Network TVD

[نمودار تغییر ساختار شبکهٔ تجارت](charts/trade_network_tvd/index.html) شش شاخص TVD را برای واردات و صادرات در چهار روش مقایسه نشان می‌دهد. نمودارها و آمار همراه پروژه‌اند و صفحه از روی دیسک باز می‌شود. برای ساخت دوباره از ریشهٔ پروژه، با محیط پایتون شامل `pandas`، `psycopg2` و `python-dotenv` اجرا کنید.

```sh
.venv/bin/python -B charts/trade_network_tvd/build.py
.venv/bin/python -B -m unittest discover -s charts/trade_network_tvd
```

ساخت در یک تراکنش فقط‌خواندنی از تنظیمات `.env` استفاده می‌کند و پس از تطبیق SQL، فایل `charts/trade_network_tvd/data.js` را جایگزین می‌کند. گزارش شواهد و روش در [گزارش تحلیل](charts/trade_network_tvd/REPORT.md) آمده است.

## نقشه حرارتی تغییرات ساختاری تجارت صنایع ایران

[نقشهٔ تعاملی صنایع](charts/industry_trade_instability/index.html) تغییر ترکیب واردات و صادرات را در ۱۳ صنعت و ۶۰ ماه، بر اساس ارزش دلاری یا وزن نشان می‌دهد. جدول زیر نقشه، سال ۱۴۰۴ را برای ماه‌های مشترک هر صنعت با چهار سال قبل مقایسه می‌کند. فایل HTML با داده و کتابخانه‌های محلی از روی دیسک یا GitHub Pages باز می‌شود. [روش محاسبه و اعتبارسنجی](charts/industry_trade_instability/METHODOLOGY.md)
