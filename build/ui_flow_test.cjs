/* Drive the compat UI: load file -> run -> inspect state.output -> click buttons. */
const puppeteer = require('D:/deepseek/dsh-tools/node_modules/puppeteer-core');

const PORT = process.argv[2];
const URL = `http://127.0.0.1:${PORT}/`;
const SAMPLE = 'D:\\deepseek\\docx-naturalizer\\samples\\lab-report.docx';

(async () => {
  const browser = await puppeteer.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: 'new',
    args: ['--no-sandbox', '--disable-gpu'],
  });
  try {
    const page = await browser.newPage();
    const requests = [];
    page.on('request', (r) => {
      if (r.url().includes('/api/')) requests.push(r.method() + ' ' + r.url().split('/api/')[1] + ' ' + (r.postData() || '').slice(0, 160));
    });
    const responses = [];
    page.on('response', async (r) => {
      if (r.url().includes('/api/')) {
        let body = '';
        try { body = (await r.text()).slice(0, 200); } catch (e) {}
        responses.push(r.status() + ' ' + r.url().split('/api/')[1] + ' ' + body);
      }
    });
    const consoleErrors = [];
    page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text()); });
    page.on('pageerror', (e) => consoleErrors.push('PAGEERROR ' + e.message));

    await page.goto(URL, { waitUntil: 'networkidle2', timeout: 30000 });
    await page.waitForSelector('#dropzone', { timeout: 10000 });
    await new Promise((r) => setTimeout(r, 500));

    await page.evaluate(async (p) => { await window.loadFile(p); }, SAMPLE);
    await new Promise((r) => setTimeout(r, 800));
    const s1 = await page.evaluate(() => ({ path: state.path, output: state.output, runDisabled: document.querySelector('#run').disabled }));

    await page.click('#run');
    await page.waitForFunction(() => state.output || !document.querySelector('#errorPanel').classList.contains('hidden'), { timeout: 60000 }).catch(() => {});
    await new Promise((r) => setTimeout(r, 800));
    const s2 = await page.evaluate(() => ({
      output: state.output,
      resultVisible: !document.querySelector('#resultPanel').classList.contains('hidden'),
      errorVisible: !document.querySelector('#errorPanel').classList.contains('hidden'),
      errorText: (document.querySelector('#errorText') || {}).textContent || '',
      pdfNote: (document.querySelector('#pdfNote') || {}).textContent || '',
    }));
    const fs = require('fs');
    const exists = s2.output ? fs.existsSync(s2.output) : false;

    await page.click('#toPdf');
    await new Promise((r) => setTimeout(r, 1500));
    const pdfNote = await page.evaluate(() => (document.querySelector('#pdfNote') || {}).textContent || '');

    console.log(JSON.stringify({
      afterLoad: s1, afterRun: s2, outputExists: exists, pdfNote,
      apiRequests: requests.slice(-12), apiResponses: responses.slice(-12), consoleErrors: consoleErrors.slice(0, 8),
    }, null, 1));
  } finally {
    await browser.close();
  }
})();
