/* Verify the compat UI end-to-end in headless Edge: shim present, API answers,
   and the real page renders the analysis panel after loading a docx. */
const puppeteer = require('D:/deepseek/dsh-tools/node_modules/puppeteer-core');

const URL = 'http://127.0.0.1:8765/';
const SAMPLE = 'D:\\deepseek\\docx-naturalizer\\samples\\lab-report.docx';

(async () => {
  const browser = await puppeteer.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: 'new',
    args: ['--no-sandbox', '--disable-gpu'],
  });
  try {
    const page = await browser.newPage();
    await page.setViewport({ width: 1280, height: 950 });
    await page.goto(URL, { waitUntil: 'networkidle2', timeout: 30000 });
    await page.waitForSelector('#dropzone', { timeout: 10000 });

    const hasShim = await page.evaluate(
      () => typeof window.pywebview === 'object' && typeof window.pywebview.api === 'object'
    );
    const init = await page.evaluate(async () => await window.pywebview.api.initial());
    const loaded = await page.evaluate(async (p) => {
      if (typeof window.loadFile !== 'function') return 'no-loadFile';
      await window.loadFile(p);
      return 'ok';
    }, SAMPLE);
    await new Promise((r) => setTimeout(r, 1200));

    const panelVisible = await page.evaluate(
      () => !document.querySelector('#analysisPanel').classList.contains('hidden')
    );
    const statText = await page.evaluate(
      () => (document.querySelector('#analysisStats') || {}).innerText || ''
    );
    const runResult = await page.evaluate(async (p) => {
      const r = await window.pywebview.api.run(p, 'revision', 'standard', null, false);
      return { ok: r.ok, output: r.output, rewritten: r.report && r.report.rewritten_count };
    }, SAMPLE);

    await page.screenshot({ path: 'D:/deepseek/docx-naturalizer/build/shots/compat-headless.png' });

    console.log(JSON.stringify({
      hasShim,
      initOk: init.ok,
      tiers: init.tiers,
      loaded,
      panelVisible,
      statPreview: statText.slice(0, 60).replace(/\n/g, ' '),
      runOk: runResult.ok,
      rewritten: runResult.rewritten,
    }, null, 1));
  } finally {
    await browser.close();
  }
})();
