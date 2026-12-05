"""Offline smoke test with local headless Chrome. Run separately from unittest."""
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
CHECK = """
<script>
const select = (id, value) => {
  const input = document.getElementById(id);
  input.value = value;
  input.dispatchEvent(new Event('change'));
};
const check = (condition, message) => { if (!condition) throw Error(message); };
try {
  const chart = () => Highcharts.charts.filter(Boolean)[0];
  const initial = chart();
  check(initial.series[0].points.length === 780, 'Expected 13 x 60 cells');
  check(initial.xAxis[0].toPixels(0) < initial.xAxis[0].toPixels(59), 'Calendar order');
  const labelOrder = initial.yAxis[0].categories.join('|');
  const axis = initial.colorAxis[0];
  const colors = [0, 25, 50, 75, 100].map(x => axis.toColor(x));
  let combinations = 0;
  for (const flow of ['import', 'export']) {
    select('flow', flow);
    for (const measure of ['usd', 'kg']) {
      select('measure', measure);
      for (const mode of ['mom', 'yoy', 'rolling']) {
        select('mode', mode);
        for (let level = 0; level < 6; level++) {
          select('level', level);
          const c = chart(), color = c.colorAxis[0];
          check(color.min === 0 && color.max === 100, 'Color extremes');
          check([0,25,50,75,100].every((v,i) => color.toColor(v) === colors[i]), 'Color mapping');
          check(c.yAxis[0].categories.join('|') === labelOrder, 'Industry order');
          const cells = c.series[0].points;
          const expected = INDUSTRY_TVD.series[flow]['1'][measure].comparisons[mode][0]?.tvd[level] ?? null;
          check(cells[0].value === expected, 'Selected data');
          check(cells.at(-1).x === 59 && cells.at(-1).y === 12, 'Last month');
          check(document.querySelectorAll('#rows tr').length === 13, 'Summary rows');
          combinations++;
        }
      }
    }
  }
  const c = chart();
  c.tooltip.refresh(c.series[0].points[0]);
  check(document.querySelector('.tip').textContent.includes('وزن خالص'), 'Weight tooltip');
  document.getElementById('sort').click();
  check(document.getElementById('sort-col').getAttribute('aria-sort') === 'ascending', 'Sort');
  document.body.dataset.testResult = 'passed-' + combinations;
} catch (error) { document.body.dataset.testResult = 'failed-' + error.message; }
</script>
"""


def main():
    chrome = os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium")
    if not chrome:
        raise SystemExit("Set CHROME to a local Chrome/Chromium executable")
    with TemporaryDirectory() as temp:
        path = Path(temp) / "check.html"
        html = (HERE / "index.html").read_text().replace("<head>", f'<head><base href="{HERE.as_uri()}/">')
        path.write_text(html.replace("</body>", CHECK + "</body>"))
        result = subprocess.run([chrome, "--headless", "--disable-gpu", "--disable-background-networking",
                                 "--host-resolver-rules=MAP * ~NOTFOUND", f"--user-data-dir={temp}/profile",
                                 "--dump-dom", path.as_uri()], capture_output=True, text=True, timeout=160)
        if 'data-test-result="passed-72"' not in result.stdout:
            body = result.stdout.partition("<body")[2].partition(">")[0]
            raise SystemExit(f"Browser check failed ({result.returncode}): {body} {result.stderr[-500:]}")
    print("All 72 filter combinations passed in Chrome")


if __name__ == "__main__":
    main()
