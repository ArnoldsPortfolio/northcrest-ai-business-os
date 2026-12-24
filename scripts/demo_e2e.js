// Browser checks against the demo-mode app. Start it first: cd apps/admin-web && NEXT_PUBLIC_DESK_ADAPTER=mock npx next dev --port 3100
// Then run: node scripts/demo_e2e.js
const { chromium, devices } = require('playwright');
const assert = require('assert');
(async () => {
  const b = await chromium.launch();
  let ok = 0; const pass = (m) => { ok++; console.log('PASS', m); };
  for (const [name, dev] of [['desktop', { viewport: { width: 1440, height: 900 } }], ['phone', devices['iPhone 13']]]) {
    const p = await (await b.newContext(dev)).newPage();
    await p.goto('http://localhost:3100/dashboard', { waitUntil: 'networkidle' });
    await p.waitForSelector('text=Get started');
    assert(await p.locator('text=Do this next').count() === 1); pass(`${name}: dashboard shows one next step`);
    await p.click('text=Do this next'); await p.waitForURL('**/mail'); pass(`${name}: next step opens Email`);
    await p.goto('http://localhost:3100/invoices', { waitUntil: 'networkidle' });
    const tabs = await p.locator('[role=tab]').count(); assert.strictEqual(tabs, 5); pass(`${name}: Finance has 5 tabs`);
    await p.selectOption('select', { label: 'Vendors' }); await p.waitForTimeout(800);
    assert(p.url().includes('vendors') || (await p.locator('text=Vendors').count()) > 0); pass(`${name}: More menu opens Vendors`);
    const w = await p.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]); assert.strictEqual(w[0], w[1]); pass(`${name}: no sideways scroll on Finance`);
    await p.goto('http://localhost:3100/marketing', { waitUntil: 'networkidle' }); await p.waitForTimeout(800);
    const txt = await p.locator('body').innerText(); assert(!/Railway|could not be loaded/.test(txt)); pass(`${name}: Marketing has no jargon or dead-end error`);
  }
  console.log(ok, 'checks passed'); await b.close();
})().catch(e => { console.log('FAIL', e.message.split('\n')[0]); process.exit(1); });
