/* Render a 1242x1660 (3:4) Xiaohongshu project card and screenshot it. */
const fs = require('fs');
const path = require('path');
const puppeteer = require('D:/deepseek/dsh-tools/node_modules/puppeteer-core');

const ROOT = 'D:\\deepseek\\docx-naturalizer';
const ICON = path.join(ROOT, 'build', 'icon-src.webp');
const OUT = path.join(ROOT, 'build', 'shots', '9rain-card.png');

const iconB64 = fs.readFileSync(ICON).toString('base64');
const iconUri = 'data:image/webp;base64,' + iconB64;

const html = `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<style>
  * { margin:0; padding:0; box-sizing:border-box; }
  body {
    width:1242px; height:1660px; overflow:hidden;
    background:#080a12;
    font-family:"Microsoft YaHei","Segoe UI",system-ui,sans-serif;
    color:#e9edf6;
    position:relative;
  }
  .bg1, .bg2, .grid { position:absolute; inset:0; }
  .bg1 { background:radial-gradient(820px 620px at 12% 6%, rgba(79,124,255,.28), transparent 62%); }
  .bg2 { background:radial-gradient(760px 620px at 92% 96%, rgba(110,231,183,.16), transparent 60%); }
  .grid {
    background-image:linear-gradient(rgba(255,255,255,.035) 1px, transparent 1px),
                     linear-gradient(90deg, rgba(255,255,255,.035) 1px, transparent 1px);
    background-size:56px 56px;
    mask-image:linear-gradient(180deg, rgba(0,0,0,.85), rgba(0,0,0,.15));
  }
  .wrap { position:relative; padding:78px 72px 64px; height:100%; display:flex; flex-direction:column; }

  .top { display:flex; align-items:center; gap:22px; }
  .avatar {
    width:96px; height:96px; border-radius:30px; overflow:hidden;
    border:2px solid rgba(255,255,255,.16);
    box-shadow:0 10px 34px rgba(79,124,255,.28);
    flex:none;
  }
  .avatar img { width:100%; height:100%; object-fit:cover; }
  .brand { font-size:52px; font-weight:800; letter-spacing:1px; }
  .tag { margin-top:6px; font-size:22px; color:#8d96ab; letter-spacing:4px; }

  .headline { margin-top:64px; font-size:82px; line-height:1.28; font-weight:800; letter-spacing:1px; }
  .headline em { font-style:normal; color:#7cf5c8; }
  .sub { margin-top:26px; font-size:31px; color:#98a1b6; letter-spacing:1px; }

  .list { margin-top:56px; display:flex; flex-direction:column; gap:20px; }
  .item {
    display:flex; gap:26px; align-items:flex-start;
    padding:30px 34px; border-radius:24px;
    background:linear-gradient(180deg, rgba(255,255,255,.055), rgba(255,255,255,.025));
    border:1px solid rgba(255,255,255,.09);
  }
  .num {
    flex:none; width:62px; height:62px; border-radius:18px;
    display:flex; align-items:center; justify-content:center;
    font-size:26px; font-weight:800; color:#0a1020;
    background:linear-gradient(135deg,#7cf5c8,#4f7cff);
  }
  .it-title { font-size:36px; font-weight:700; }
  .it-desc { margin-top:10px; font-size:24px; color:#96a0b5; line-height:1.5; }

  .spacer { flex:1; }

  .stats { display:flex; gap:20px; margin-top:16px; }
  .pill {
    flex:1; padding:26px 20px; border-radius:22px; text-align:center;
    background:rgba(255,255,255,.045); border:1px solid rgba(255,255,255,.09);
  }
  .pill b { display:block; font-size:44px; font-weight:800; color:#eaf1ff; }
  .pill span { display:block; margin-top:8px; font-size:21px; color:#8b93a7; }

  .note { margin-top:22px; font-size:20px; color:#5f687d; }
  .foot { margin-top:18px; font-size:22px; color:#727b90; letter-spacing:2px; }
</style></head>
<body>
  <div class="bg1"></div><div class="bg2"></div><div class="grid"></div>
  <div class="wrap">
    <div class="top">
      <div class="avatar"><img src="${iconUri}"></div>
      <div>
        <div class="brand">9rain</div>
        <div class="tag">OFFLINE · MIT</div>
      </div>
    </div>

    <div class="headline">把文档改干净<br>把句子改<em>自然</em></div>
    <div class="sub">论文格式清洗 · 写作自然化 · 全程离线</div>

    <div class="list">
      <div class="item">
        <div class="num">01</div>
        <div>
          <div class="it-title">清掉格式残留</div>
          <div class="it-desc">Markdown 符号 · 零宽字符 · 软换行 · 重复标点</div>
        </div>
      </div>
      <div class="item">
        <div class="num">02</div>
        <div>
          <div class="it-title">删掉模板套话</div>
          <div class="it-desc">综上所述 · 值得注意的是 · 首先其次最后</div>
        </div>
      </div>
      <div class="item">
        <div class="num">03</div>
        <div>
          <div class="it-title">重排句式 + Word 修订稿</div>
          <div class="it-desc">每一处改动都能逐条接受或拒绝</div>
        </div>
      </div>
      <div class="item">
        <div class="num">04</div>
        <div>
          <div class="it-title">中英文都能用</div>
          <div class="it-desc">英文同样删套话、拆长句，缩写不会误断</div>
        </div>
      </div>
    </div>

    <div class="spacer"></div>

    <div class="stats">
      <div class="pill"><b>0.0%</b><span>AIGC 实测</span></div>
      <div class="pill"><b>100%</b><span>本地运行</span></div>
      <div class="pill"><b>14MB</b><span>轻量版</span></div>
    </div>
    <div class="note">* 单样本实测，不承诺任何检测结果</div>
    <div class="foot">A .docx TOOL FOR CLEANER, MORE HUMAN WRITING</div>
  </div>
</body></html>`;

(async () => {
  const browser = await puppeteer.launch({
    executablePath: 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    headless: 'new',
    args: ['--no-sandbox', '--disable-gpu', '--font-render-hinting=none'],
  });
  try {
    const page = await browser.newPage();
    await page.setViewport({ width: 1242, height: 1660, deviceScaleFactor: 1 });
    await page.setContent(html, { waitUntil: 'networkidle0' });
    await new Promise((r) => setTimeout(r, 400));
    fs.mkdirSync(path.dirname(OUT), { recursive: true });
    await page.screenshot({ path: OUT, type: 'png' });
    console.log('saved', OUT);
  } finally {
    await browser.close();
  }
})();
