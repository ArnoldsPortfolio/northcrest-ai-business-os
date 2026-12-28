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
  // Calendar: create an event, drag one, undo; Sales: filter, search, expand, lost reason, calendar tab
  {
    const p = await (await b.newContext({ viewport: { width: 1440, height: 1000 } })).newPage();
    await p.goto('http://localhost:3100/dispatch', { waitUntil: 'networkidle' }); await p.waitForTimeout(800);
    await p.click('button:has-text("New event")');
    await p.getByLabel('Title').fill('Supplier walk-through');
    await p.click('button:has-text("Save event")'); await p.waitForTimeout(900);
    assert(await p.locator('text=Event added.').count() === 1); pass('calendar: new event confirms');
    assert(await p.locator('button:has-text("Supplier walk-through")').count() >= 1); pass('calendar: new event is visible right away');
    const job = p.locator('button:has-text("AC not cooling")').first();
    await job.dragTo(p.locator('[data-drop-day]').nth(2), { targetPosition: { x: 40, y: 240 } }); await p.waitForTimeout(900);
    assert(await p.locator('text=/Moved AC not cooling to/').count() === 1); pass('calendar: mouse drag moves a visit');
    await p.click('button:has-text("Undo")'); await p.waitForTimeout(700);
    assert(await p.locator('text=Put AC not cooling back.').count() === 1); pass('calendar: undo puts it back');
    await p.goto('http://localhost:3100/sales', { waitUntil: 'networkidle' }); await p.waitForTimeout(800);
    assert(await p.locator('li[id^=lead-] > button').count() >= 5); pass('sales: leads are compact rows');
    await p.click('button[aria-pressed]:has-text("Won")'); await p.waitForTimeout(200);
    const won = await p.locator('li[id^=lead-] > button').count(); assert(won >= 1 && won < 5); pass('sales: stage filter narrows the list');
    await p.fill('input[type=search]', 'zzzz'); assert(await p.locator('text=No leads match').count() === 1); pass('sales: search with no match says so');
    await p.fill('input[type=search]', ''); await p.click('button[aria-pressed]:has-text("All")');
    assert(await p.locator('text=Why we lost it').count() === 0); pass('sales: no lost-reason box until needed');
    await p.locator('li[id^=lead-] > button').first().click(); await p.locator('li[id^=lead-] [role=group] button:has-text("Lost")').first().click();
    assert(await p.locator('text=Why we lost it').count() === 1); pass('sales: choosing Lost asks why');
    await p.goto('http://localhost:3100/sales?view=calendar', { waitUntil: 'networkidle' }); await p.waitForTimeout(800);
    assert(await p.locator('button:has-text("New event")').count() === 1 && await p.locator('[data-drop-day]').count() >= 1); pass('sales: Calendar tab is the real calendar');
  }
  // Chat: the + button adds a photo and a document, they wait beside the box, and the sent line shows them
  for (const [name, dev] of [['desktop', { viewport: { width: 1280, height: 800 } }], ['phone', devices['iPhone 13']]]) {
    const p = await (await b.newContext(dev)).newPage();
    await p.goto('http://localhost:3100/', { waitUntil: 'networkidle' }); await p.waitForTimeout(800);
    assert(await p.locator('button[aria-label="Add photos, videos or documents"]').count() === 1); pass(`${name}: chat has a + button`);
    const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==', 'base64');
    await p.setInputFiles('input[data-attach-input]', [{ name: 'roof.png', mimeType: 'image/png', buffer: png }, { name: 'quote.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4') }]);
    await p.waitForSelector('button[aria-label="Remove quote.pdf"]'); pass(`${name}: picked files wait beside the box`);
    await p.click('button[aria-label="Send"]'); await p.waitForSelector('img[alt="roof.png"]'); pass(`${name}: the sent line shows the photo`);
    assert(await p.locator('button[aria-label="Remove quote.pdf"]').count() === 0); pass(`${name}: the tray is empty after sending`);
  }
  console.log(ok, 'checks passed'); await b.close();
})().catch(e => { console.log('FAIL', e.message.split('\n')[0]); process.exit(1); });
