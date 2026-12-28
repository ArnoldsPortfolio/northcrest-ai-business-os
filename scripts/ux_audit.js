// UX audit for the demo-mode app. Fails on: sideways scroll at 390 px, not exactly one h1, unlabeled fields, icon buttons with no name.
// Start the demo first: cd apps/admin-web && NEXT_PUBLIC_DESK_ADAPTER=mock npx next dev --port 3100, then: node scripts/ux_audit.js
const { chromium, devices } = require("playwright");
const ROUTES = ["dashboard", "mail", "sales", "customers", "dispatch", "invoices", "marketing", "teammates", "approvals", "settings", "settings/lead-intake", "settings/phone-sms", "settings/texting", "settings/voice", "get-started", "login"];
const BASE = process.env.BASE || "http://localhost:3100";
function scan() {
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const named = (e) => (e.getAttribute("aria-label") || e.getAttribute("title") || e.textContent || "").trim();
  const fields = [...document.querySelectorAll("input:not([type=hidden]),select,textarea")].filter(vis);
  return {
    h1: [...document.querySelectorAll("h1")].filter(vis).length,
    sideways: document.documentElement.scrollWidth > innerWidth,
    unlabeled: fields.filter((f) => !(f.getAttribute("aria-label") || f.getAttribute("aria-labelledby") || (f.id && document.querySelector(`label[for="${CSS.escape(f.id)}"]`)) || f.closest("label"))).length,
    nameless: [...document.querySelectorAll("button,a[href]")].filter(vis).filter((b) => !named(b) && !b.querySelector("img[alt]")).length,
  };
}
(async () => {
  const browser = await chromium.launch();
  let bad = 0;
  for (const [vp, opts] of [["desktop", { viewport: { width: 1440, height: 900 } }], ["phone", { ...devices["iPhone 13"] }]]) {
    const page = await (await browser.newContext(opts)).newPage();
    for (const route of ROUTES) {
      await page.goto(`${BASE}/${route}`, { waitUntil: "networkidle" });
      await page.waitForTimeout(600);
      const r = await page.evaluate(scan);
      const problems = [];
      if (r.h1 !== 1) problems.push(`${r.h1} h1`);
      if (r.sideways && vp === "phone") problems.push("sideways scroll");
      if (r.unlabeled) problems.push(`${r.unlabeled} unlabeled fields`);
      if (r.nameless) problems.push(`${r.nameless} buttons or links with no name`);
      if (problems.length) bad++;
      console.log(`${problems.length ? "FAIL" : "PASS"} ${vp} /${route}${problems.length ? ": " + problems.join(", ") : ""}`);
    }
  }
  await browser.close();
  console.log(bad ? `${bad} screens need work` : "all screens pass");
  process.exit(bad ? 1 : 0);
})();
