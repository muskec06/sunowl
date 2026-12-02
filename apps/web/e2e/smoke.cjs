// Phase 3 smoke test: login -> fleet -> site -> inverter -> charts, with paint timings and screenshots.
// Usage: node e2e/smoke.cjs <baseUrl> <screensDir> <email> <password>   (prints one JSON line)
const { chromium } = require("playwright");

const [base, shots, email, password] = process.argv.slice(2);

async function paint(page) {
  return page.evaluate(
    () =>
      new Promise((resolve) => {
        // buffered observers: entries may be recorded after "load" in headless Chromium
        let fcp = null;
        let lcp = null;
        new PerformanceObserver((l) => {
          for (const e of l.getEntries()) if (e.name === "first-contentful-paint") fcp = e.startTime;
        }).observe({ type: "paint", buffered: true });
        new PerformanceObserver((l) => {
          for (const e of l.getEntries()) lcp = e.startTime;
        }).observe({ type: "largest-contentful-paint", buffered: true });
        setTimeout(() => resolve({ fcp_ms: fcp && Math.round(fcp), lcp_ms: lcp && Math.round(lcp) }), 800);
      }),
  );
}

(async () => {
  const out = { steps: {}, errors: [], ok: false };
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "dark" });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => out.errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    // 401s before login are expected (session probe + refresh attempt)
    if (m.type() === "error" && !m.text().includes("401")) out.errors.push(`console: ${m.text()}`);
  });
  const step = async (name, fn) => {
    const t0 = Date.now();
    await fn();
    out.steps[name] = Date.now() - t0;
  };
  try {
    await step("login_page", async () => {
      await page.goto(`${base}/login`, { waitUntil: "load" });
      await page.getByLabel("E-posta").waitFor();
    });
    out.login_paint = await paint(page);
    await page.screenshot({ path: `${shots}/01-giris.png` });
    await step("login", async () => {
      await page.getByLabel("E-posta").fill(email);
      await page.getByLabel("Şifre").fill(password);
      await page.getByRole("button", { name: "Giriş" }).click();
      await page.getByRole("status").filter({ hasText: "Canlı" }).waitFor({ timeout: 15000 });
    });
    await step("overview_reload", async () => {
      await page.goto(`${base}/`, { waitUntil: "load" });
      await page.getByRole("status").filter({ hasText: "Canlı" }).waitFor({ timeout: 15000 });
    });
    out.overview_paint = await paint(page);
    out.overview_power = await page.getByRole("region", { name: "Anlık güç" }).innerText();
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${shots}/02-filo.png` });
    await step("site", async () => {
      await page.getByRole("link", { name: /^GES01 / }).click();
      await page.getByRole("region", { name: "İnverter ısı haritası" }).getByRole("link").first().waitFor();
    });
    await page.waitForTimeout(1500);
    await page.screenshot({ path: `${shots}/03-saha.png`, fullPage: true });
    await step("inverter", async () => {
      await page.getByRole("link", { name: /^GES01-INV12:/ }).click();
      await page.getByRole("heading", { name: "GES01-INV12" }).waitFor();
      await page.getByRole("region", { name: "Durum" }).getByText("Run").waitFor({ timeout: 10000 });
    });
    await page.screenshot({ path: `${shots}/04-inverter.png`, fullPage: true });
    await step("charts", async () => {
      await page.getByRole("link", { name: "Grafikler →" }).click();
      await page.getByText(/^Çözünürlük:/).waitFor({ timeout: 10000 });
    });
    await page.screenshot({ path: `${shots}/05-grafik.png` });

    const light = await browser.newContext({ viewport: { width: 1440, height: 900 }, colorScheme: "light" });
    await light.addCookies(await ctx.cookies());
    const lp = await light.newPage();
    await lp.goto(`${base}/`);
    await lp.getByRole("status").filter({ hasText: "Canlı" }).waitFor({ timeout: 15000 });
    await lp.waitForTimeout(1000);
    await lp.screenshot({ path: `${shots}/06-filo-acik.png` });
    const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, colorScheme: "dark" });
    await mobile.addCookies(await ctx.cookies());
    const mp = await mobile.newPage();
    await mp.goto(`${base}/sites/1`);
    await mp.getByRole("region", { name: "İnverter ısı haritası" }).getByRole("link").first().waitFor();
    await mp.waitForTimeout(1000);
    await mp.screenshot({ path: `${shots}/07-saha-mobil.png` });
    out.ok = out.errors.length === 0;
  } catch (e) {
    out.errors.push(`step failed: ${e.message.split("\n")[0]}`);
    await page.screenshot({ path: `${shots}/hata.png` }).catch(() => {});
  } finally {
    await browser.close();
  }
  console.log(JSON.stringify(out));
})();
