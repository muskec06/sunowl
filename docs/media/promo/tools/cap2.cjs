// Interactive captures (English, dark, 1920x1080 @2x).
const { chromium, devices } = require('playwright');
const B = 'http://127.0.0.1:4173', out = process.argv[2];
async function ctxFor(b, user, opts = {}) {
  const ctx = await b.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 2, timezoneId: 'Europe/Istanbul', locale: 'en-US', ...opts });
  await ctx.addInitScript(() => { localStorage.setItem('sunowl.lang', 'en'); localStorage.setItem('sunowl.theme', 'dark'); });
  const p = await ctx.newPage(); p.on('pageerror', e => console.log('pageerror', e.message));
  await p.goto(B + '/login'); await p.waitForTimeout(800);
  if (!user) return p;
  await p.getByLabel('Email').fill(user); await p.getByLabel('Password').fill('SunOwl-demo-1');
  await p.getByRole('button', { name: 'Sign in' }).click(); await p.getByRole('navigation', { name: 'main' }).first().waitFor().catch(()=>{});
  return p;
}
const shot = async (p, name, full) => { await p.waitForTimeout(2500); await p.screenshot({ path: `${out}/${name}.png`, fullPage: !!full }); console.log('shot', name); };
const go = async (p, path) => { await p.goto(B + path); await p.waitForLoadState('networkidle').catch(()=>{}); };
(async () => {
  const b = await chromium.launch();
  const only = process.argv[3] ? process.argv[3].split(',') : null; const want = n => !only || only.includes(n);
  if (want('login')) { const p = await ctxFor(b, null); await p.getByLabel('Email').fill('operator@sunowl.io'); await shot(p, 'login'); await p.context().close(); }
  const p = await ctxFor(b, 'operator@sunowl.io');
  if (want('ov')) { await go(p, '/'); await shot(p, 'ov'); }
  for (const s of [3, 4, 5]) if (want('site' + s)) { await go(p, '/sites/' + s); await shot(p, 'site' + s, true); }
  if (want('site3st')) { await go(p, '/sites/3'); await p.getByText('Status', { exact: true }).first().click(); await shot(p, 'site3st'); }
  if (want('dev41')) { await go(p, '/devices/41'); await shot(p, 'dev41', true); }
  if (want('alarms')) { await go(p, '/alarms'); await shot(p, 'alarms'); }
  if (want('control')) { await go(p, '/control'); await p.getByLabel('Site').first().selectOption({ label: 'GES05' }).catch(e=>console.log(e.message)); await shot(p, 'control', true);
    await p.getByLabel('Site').first().selectOption({ label: 'GES04' }).catch(()=>{});
    await p.getByLabel('Command').selectOption({ index: 3 }).catch(e=>console.log(e.message)); await shot(p, 'control_pf');
    await p.getByRole('button', { name: 'Review' }).click().catch(e=>console.log(e.message)); await shot(p, 'control_review'); }
  if (want('plan')) { await go(p, '/plan'); await p.getByLabel('Site').first().selectOption({ label: 'GES07' }).catch(e=>console.log(e.message)); await shot(p, 'plan', true); }
  if (want('analytics')) { await go(p, '/analytics'); await shot(p, 'analytics', true); }
  if (want('charts')) { await go(p, '/charts'); await shot(p, 'charts'); }
  await p.context().close();
  const a = await ctxFor(b, 'admin@sunowl.io');
  for (const [n, path] of [['settings', '/settings'], ['audit', '/audit'], ['system', '/system']]) if (want(n)) { await go(a, path); await shot(a, n, true); }
  await a.context().close();
  if (want('mobile')) { const m = await ctxFor(b, 'operator@sunowl.io', { ...devices['iPhone 13'], viewport: devices['iPhone 13'].viewport }); await go(m, '/'); await shot(m, 'mobile', true); await go(m, '/sites/3'); await shot(m, 'mobile_site'); await m.context().close(); }
  await b.close();
})().catch(e => { console.error(e.message); process.exit(1); });
