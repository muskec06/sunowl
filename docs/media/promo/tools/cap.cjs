// node cap.cjs <outdir> [name=path ...] : 1920x1080 @2x screenshots of the running demo (English, dark)
const { chromium } = require('playwright');
(async () => {
  const [out, ...pairs] = process.argv.slice(2);
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2, timezoneId: 'Europe/Istanbul', locale: 'en-US' });
  await ctx.addInitScript(() => { localStorage.setItem('sunowl.lang', 'en'); localStorage.setItem('sunowl.theme', 'dark'); });
  const p = await ctx.newPage();
  p.on('pageerror', e => console.log('pageerror', e.message));
  await p.goto('http://127.0.0.1:4173/login');
  await p.getByLabel('Email').fill(process.env.U || 'operator@sunowl.io');
  await p.getByLabel('Password').fill('SunOwl-demo-1');
  await p.getByRole('button', { name: 'Sign in' }).click();
  await p.getByRole('navigation', { name: 'main' }).waitFor();
  for (const pr of pairs) {
    const [name, path, wait] = pr.split('=');
    await p.goto('http://127.0.0.1:4173' + path);
    await p.waitForLoadState('networkidle').catch(() => {});
    await p.waitForTimeout(+(wait || 2500));
    await p.screenshot({ path: `${out}/${name}.png`, fullPage: !!process.env.FULL });
    console.log('shot', name);
  }
  await b.close();
})().catch(e => { console.error(e.message); process.exit(1); });
