/* Verify the compat shim forwards all six run() arguments (the v0.2.0 review
   found it dropped use_model).  Stubs fetch so no model is started. */
const puppeteer = require('D:/deepseek/dsh-tools/node_modules/puppeteer-core');

(async () => {
  const browser = await puppeteer.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: 'new',
    args: ['--no-sandbox', '--disable-gpu'],
  });
  try {
    const page = await browser.newPage();
    await page.goto('http://127.0.0.1:8765/', { waitUntil: 'networkidle2', timeout: 30000 });
    await page.waitForSelector('#dropzone', { timeout: 10000 });

    const captured = await page.evaluate(async () => {
      const seen = {};
      window.fetch = async (url, opts) => {
        seen.url = url;
        seen.body = opts && opts.body ? JSON.parse(opts.body) : null;
        return { json: async () => ({ ok: true, report: { model_error: '' }, output: '' }) };
      };
      await window.pywebview.api.run('C:/x.docx', 'revision', 'standard', null, true, true);
      return seen;
    });

    console.log(JSON.stringify({
      url: captured.url,
      use_model: captured.body && captured.body.use_model,
      remember: captured.body && captured.body.remember,
      mode: captured.body && captured.body.mode,
    }, null, 1));
  } finally {
    await browser.close();
  }
})();
