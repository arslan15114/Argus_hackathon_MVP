/* Records the Argus demo walkthrough: drives the running dashboard scene by scene, captures the screen and
   writes the frames with their timing, the subtitle file and the scene durations.

   node tools/record_demo.js [URL=http://127.0.0.1:8000] [OUT=work/demo]
   Scene lengths come from OUT/durations.json when it exists (seconds per scene, e.g. measured from the
   voiceover files), otherwise from the word count in tools/demo_scenes.json.
   Then: tools/build_demo.sh  (frames -> MP4, optional voiceover)                                              */
const { chromium } = require(process.env.PLAYWRIGHT || 'playwright');
const fs = require('fs'), path = require('path');
const URL0 = process.argv[2] || 'http://127.0.0.1:8000', OUT = path.resolve(process.argv[3] || 'work/demo');
const SC = JSON.parse(fs.readFileSync(path.join(__dirname, 'demo_scenes.json'), 'utf8'));
const words = (t) => t.split(/\s+/).filter(Boolean).length;
const durFile = path.join(OUT, 'durations.json');
const given = fs.existsSync(durFile) ? JSON.parse(fs.readFileSync(durFile, 'utf8')) : null;
const DUR = SC.scenes.map((s, i) => (given && given[i]) ? given[i] + 0.4 : words(s.lines.join(' ')) / SC.words_per_second + SC.pad_seconds);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  fs.rmSync(path.join(OUT, 'frames'), { recursive: true, force: true }); fs.mkdirSync(path.join(OUT, 'frames'), { recursive: true });
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const ctx = await b.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1, locale: 'en-US' });
  const p = await ctx.newPage();
  await p.addInitScript(() => { try { localStorage.setItem('argus-lang', 'en'); localStorage.removeItem('argus-triage'); } catch (e) { /* ignore */ } });
  await p.goto(URL0 + '/index.html?lang=en'); await p.waitForSelector('#rows .row'); await sleep(2500);
  // a visible pointer and a subtitle band; the app is given the space above the band
  await p.addStyleTag({ content: `
    .work, .page, .uses { height: calc(100vh - 52px - 84px) !important; min-height: 0 !important; }
    #demoCap { position: fixed; left: 0; right: 0; bottom: 0; height: 84px; background: #0b1230; color: #fff; z-index: 99998; display: grid; place-items: center;
      font: 500 27px/1.25 "Golos Text", Arial, sans-serif; padding: 0 60px; text-align: center; }
    #demoCur { position: fixed; left: 0; top: 0; width: 26px; height: 26px; z-index: 99999; pointer-events: none; transform: translate(-3px, -2px); }
    #demoCur.down::after { content: ""; position: absolute; left: -12px; top: -12px; width: 44px; height: 44px; border-radius: 50%; border: 3px solid #f6b90f; opacity: .9; }` });
  await p.evaluate(() => {
    const c = document.createElement('div'); c.id = 'demoCap'; document.body.appendChild(c);
    const m = document.createElement('div'); m.id = 'demoCur';
    m.innerHTML = '<svg viewBox="0 0 24 24" width="26" height="26"><path d="M3 2 L3 20 L8 15.5 L11.5 23 L14.5 21.6 L11 14.3 L18 14.3 Z" fill="#fff" stroke="#101a3a" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    document.body.appendChild(m);
    document.addEventListener('mousemove', (e) => { m.style.left = e.clientX + 'px'; m.style.top = e.clientY + 'px'; }, true);
    document.addEventListener('mousedown', () => m.classList.add('down'), true);
    document.addEventListener('mouseup', () => setTimeout(() => m.classList.remove('down'), 260), true);
    window.dispatchEvent(new Event('resize'));
  });
  await sleep(600);

  // ---- capture
  const cdp = await ctx.newCDPSession(p); const frames = []; let n = 0, t0 = 0;
  cdp.on('Page.screencastFrame', (f) => {
    const t = Date.now() / 1000; if (!t0) t0 = t;
    const name = 'f' + String(n++).padStart(6, '0') + '.jpg';
    fs.writeFile(path.join(OUT, 'frames', name), Buffer.from(f.data, 'base64'), () => {}); frames.push({ t: t - t0, name });
    cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }).catch(() => {});
  });
  let mx = 960, my = 520;
  const pos = async (sel) => { const bx = await p.locator(sel).first().boundingBox({ timeout: 4000 }).catch(() => null);
    if (!bx) { console.log('not found:', sel); return { x: mx, y: my }; } return { x: bx.x + bx.width / 2, y: bx.y + bx.height / 2 }; };
  const move = async (to, ms) => {                                // the pointer follows the clock, however long a step takes
    const q = typeof to === 'string' ? await pos(to) : to, dur = ms || 700, t1 = Date.now(), x0 = mx, y0 = my;
    for (;;) { const k = Math.min(1, (Date.now() - t1) / dur), e = k * k * (3 - 2 * k); await p.mouse.move(x0 + (q.x - x0) * e, y0 + (q.y - y0) * e); if (k >= 1) break; await sleep(33); }
    mx = q.x; my = q.y; };
  const click = async (sel, ms) => { const c0 = Date.now(); await move(sel, ms); await sleep(180); await p.mouse.down(); await sleep(90); await p.mouse.up(); await sleep(250); if (process.env.DBG) console.log('  click', sel, ((Date.now() - c0) / 1000).toFixed(1), 's, planned', (((ms || 700) + 520) / 1000).toFixed(1)); };
  const subs = []; let clock = 0;
  const scene = async (i, act) => {
    const s = SC.scenes[i], d = DUR[i], tot = words(s.lines.join(' ')), start = Date.now(); let acc = 0; console.log('scene', s.id, d.toFixed(1), 's, frames so far', n);
    s.lines.forEach((ln) => { const a = clock + d * acc / tot; acc += words(ln); subs.push({ a, b: clock + d * acc / tot - 0.05, text: ln });
      setTimeout(() => p.evaluate((t) => { document.getElementById('demoCap').textContent = t; }, ln).catch(() => {}), (a - clock) * 1000); });
    await act();
    const left = d * 1000 - (Date.now() - start); if (left > 0) await sleep(left); else console.log('scene', s.id, 'ran over by', (-left / 1000).toFixed(1), 's');
    clock += d;
  };
  await p.mouse.move(mx, my);
  await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 88, everyNthFrame: 2 });
  await sleep(300); const zero = Date.now() / 1000 - t0;

  await scene(0, async () => {                                   // the whole area
    await move({ x: 760, y: 300 }, 1800); await sleep(2200); await move({ x: 1180, y: 520 }, 3200); await sleep(1500);
    const pin = await pos('#map'); await move({ x: pin.x + 60, y: pin.y - 40 }, 2000); await p.mouse.wheel(0, -60); await sleep(2200);
    await move({ x: pin.x + 150, y: pin.y + 40 }, 2600);
  });
  await scene(1, async () => {                                   // the queue
    await move('#railSum', 1200); await sleep(2600);
    for (const id of ['CHG-0001', 'CHG-0002', 'CHG-0003', 'CHG-0004', 'CHG-0005']) { await move('#rows .row[data-id="' + id + '"] .tt', 800); await sleep(650); }
    await move('#rows .row[data-id="CHG-0002"] .ar', 1200);
  });
  await scene(2, async () => {                                   // one site through time
    await click('#rows .row[data-id="CHG-0002"]', 500); await sleep(2200);
    await click('#frames button[data-i="0"]', 900); await sleep(1300);
    await click('#fPlay', 700); await move({ x: 900, y: 430 }, 1500);
  });
  await scene(3, async () => {                                   // the evidence
    await move({ x: 560, y: 905 }, 1200); await move({ x: 1040, y: 905 }, 4200); await move({ x: 1130, y: 930 }, 1500); await sleep(2800);
    await click('#segView [data-v="s2"]', 900); await sleep(1400);
    const g = await pos('#grip'); await move(g, 800); await p.mouse.down();
    await move({ x: g.x + 260, y: g.y }, 2000); await move({ x: g.x - 300, y: g.y }, 2800); await move({ x: g.x, y: g.y }, 1600); await p.mouse.up();
  });
  await scene(4, async () => {                                   // the site card
    await click('#segView [data-v="time"]', 800); await sleep(900);
    await move('#hA', 1000); await sleep(1200); await move('#hB', 900); await sleep(1300);
    await move('.s-ai .brief', 800); await sleep(1300);
    await p.evaluate(() => { document.getElementById('sheet').scrollTo({ top: 380, behavior: 'smooth' }); }); await sleep(900);
    await move('.s-next .next', 800); await sleep(1800);
    await click('#aVisit', 900); await sleep(1200); await move('#exportBtn', 1100);
  });
  await scene(5, async () => {                                   // the 3D dossier
    await click('#navD3', 900); await sleep(1400); await click('#rows .row[data-id="CHG-0002"]', 800); await sleep(1700);
    await click('#play3d', 800); await move('.how3d', 1500); await sleep(4300);
    await click('#spin3d', 900); await move({ x: 940, y: 520 }, 1200);
  });
  await scene(6, async () => {                                   // benchmarks
    await click('#navBench', 800); await sleep(1100);
    const rows = p.locator('table.bench tr'); const at = async (k) => { const bx = await rows.nth(k).boundingBox(); return { x: bx.x + 430, y: bx.y + bx.height / 2 }; };
    await move(await at(4), 1200); await sleep(2800); await move(await at(5), 1000); await sleep(2800); await move(await at(6), 1000); await sleep(2800);
    await p.evaluate(() => { document.getElementById('page').scrollTo({ top: 330, behavior: 'smooth' }); }); await sleep(800);
    await move({ x: 800, y: 420 }, 1000);
  });
  await scene(7, async () => {                                   // how it works
    await click('#navMethod', 800); await sleep(900);
    await p.evaluate(() => { document.getElementById('page').scrollTo({ top: 640, behavior: 'smooth' }); }); await sleep(1200);
    await move({ x: 760, y: 420 }, 1000); await sleep(2600); await move({ x: 760, y: 640 }, 1500); await sleep(2400);
  });
  await scene(8, async () => {                                   // the limits table
    await p.evaluate(() => { const hs = Array.from(document.querySelectorAll('#pageIn h2')), h = hs[hs.length - 2]; if (h) h.scrollIntoView({ behavior: 'smooth', block: 'start' }); }); await sleep(1300);
    await move({ x: 720, y: 330 }, 1000); await sleep(2600); await move({ x: 720, y: 470 }, 1500);
  });
  await scene(9, async () => {                                   // who it serves: three views of the same queue
    await click('#navUses', 800); await move({ x: 1150, y: 430 }, 1000); await sleep(3000);
    await click('.u-list [data-u="grid"]', 800); await move({ x: 1180, y: 400 }, 900); await sleep(1900);
    await click('.u-list [data-u="watch"]', 800); await sleep(900);
    await move({ x: 1240, y: 470 }, 900); await p.mouse.down(); await sleep(90); await p.mouse.up(); await sleep(1200);
  });
  await scene(10, async () => {                                  // the next three months, and back to the queue
    await p.evaluate(() => { const l = document.querySelector('.u-left'); if (l) l.scrollTo({ top: 400, behavior: 'smooth' }); }); await move('.u-road', 1200); await sleep(6000);
    await click('#navQueue', 800); await sleep(900);
  });
  await sleep(400);
  await cdp.send('Page.stopScreencast'); await sleep(300);
  const total = clock;
  // ---- outputs: frame list for ffmpeg, subtitles, timing
  let list = 'ffconcat version 1.0\n'; const fr = frames.filter((f) => f.t >= zero).map((f) => ({ t: f.t - zero, name: f.name }));
  fr.forEach((f, i) => { const d = Math.max(0.01, (i + 1 < fr.length ? fr[i + 1].t : total) - f.t); list += "file 'frames/" + f.name + "'\nduration " + d.toFixed(4) + '\n'; });
  list += "file 'frames/" + fr[fr.length - 1].name + "'\n"; fs.writeFileSync(path.join(OUT, 'frames.txt'), list);
  const ts = (x) => { const h = Math.floor(x / 3600), m = Math.floor(x / 60) % 60, s = x % 60; return String(h).padStart(2, '0') + ':' + String(m).padStart(2, '0') + ':' + s.toFixed(3).padStart(6, '0').replace('.', ','); };
  fs.writeFileSync(path.join(OUT, 'argus_demo.srt'), subs.map((s, i) => (i + 1) + '\n' + ts(s.a) + ' --> ' + ts(s.b) + '\n' + s.text + '\n').join('\n'));
  let acc = 0; fs.writeFileSync(path.join(OUT, 'timing.json'), JSON.stringify({ total, scenes: SC.scenes.map((s, i) => { const o = { id: s.id, start: +acc.toFixed(2), seconds: +DUR[i].toFixed(2) }; acc += DUR[i]; return o; }) }, null, 1));
  console.log('frames', fr.length, 'total', total.toFixed(1), 's');
  await b.close();
})();
