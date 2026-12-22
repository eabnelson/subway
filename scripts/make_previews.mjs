// Draw the pictures and the video that apps show for a link to Subway, from site/card.html.
//
//     node scripts/make_previews.mjs            # everything
//     node scripts/make_previews.mjs --stills   # only the pictures
//
// Needs Node 22, Google Chrome and ffmpeg. Set CHROME if Chrome is somewhere unusual.
import {spawn, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

const ROOT = path.resolve(import.meta.dirname, '..');
const CARD = pathToFileURL(path.join(ROOT, 'site/card.html')).href;
const MARKS = fs.readFileSync(path.join(ROOT, 'subway/dashboard/marks.html'), 'utf8');
const CHROME = process.env.CHROME || (process.platform === 'darwin'
  ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' : 'google-chrome');
const FPS = 60;
const work = fs.mkdtempSync(path.join(os.tmpdir(), 'subway-previews-'));
const sleep = ms => new Promise(done => setTimeout(done, ms));

async function open(url, width, height, scale = 1) {
  const profile = fs.mkdtempSync(path.join(work, 'chrome-'));
  const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + profile,
    '--no-first-run', '--hide-scrollbars', '--allow-file-access-from-files', 'about:blank'], {stdio: 'ignore'});
  const portFile = path.join(profile, 'DevToolsActivePort');
  for (let i = 0; i < 100 && !(fs.existsSync(portFile) && fs.readFileSync(portFile, 'utf8').includes('\n')); i++) await sleep(100);
  const port = fs.readFileSync(portFile, 'utf8').split('\n')[0];
  const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(x => x.type === 'page');
  const socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise(done => socket.onopen = done);
  const waiting = new Map();
  let id = 0;
  socket.onmessage = event => {
    const message = JSON.parse(event.data);
    waiting.get(message.id)?.(message);
    waiting.delete(message.id);
  };
  const send = (method, params = {}) => new Promise((done, fail) => {
    waiting.set(++id, message => message.error ? fail(Error(message.error.message)) : done(message.result));
    socket.send(JSON.stringify({id, method, params}));
  });
  const run = async expression => {
    const {result, exceptionDetails} = await send('Runtime.evaluate', {expression, awaitPromise: true, returnByValue: true});
    if (exceptionDetails) throw Error(exceptionDetails.exception?.description || exceptionDetails.text);
    return result.value;
  };
  await send('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: scale, mobile: false});
  await send('Page.navigate', {url});
  while (!await run('document.readyState==="complete"')) await sleep(50);
  if (url.startsWith(CARD)) await run(`document.body.insertAdjacentHTML('afterbegin',${JSON.stringify(MARKS)});seek(0);Promise.all([...document.images].map(x=>x.decode())).then(()=>1)`);
  await sleep(400);
  return {
    run,
    shot: async (file, options = {format: 'png'}) =>
      fs.writeFileSync(file, Buffer.from((await send('Page.captureScreenshot', options)).data, 'base64')),
    close: async () => {
      const gone = new Promise(done => chrome.once('exit', done));
      chrome.kill();
      await gone;
    },
  };
}

function ffmpeg(...args) {
  const {status, stderr} = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', ...args], {encoding: 'utf8'});
  if (status) throw Error(stderr);
}

async function still(file, width, height, hash = '') {
  const page = await open(CARD + hash, width, height);
  await page.shot(path.join(ROOT, file), {format: 'jpeg', quality: 90});
  await page.close();
}

async function icon() {
  // iPhones round the corners themselves, so the icon fills its square.
  const svg = fs.readFileSync(path.join(ROOT, 'subway/dashboard/icon.svg'), 'utf8');
  const html = `<!doctype html><style>*{margin:0}body{background:#0755b8}svg{display:block;width:180px;height:180px}</style>${svg}`;
  const file = path.join(work, 'icon.html');
  fs.writeFileSync(file, html);
  const page = await open(pathToFileURL(file).href, 180, 180);
  await page.shot(path.join(ROOT, 'site/apple-touch-icon.png'));
  await page.close();
}

async function video() {
  const workers = Math.max(2, Math.min(5, os.cpus().length >> 1));
  const frames = path.join(work, 'frames');
  fs.mkdirSync(frames);
  let next = 0;
  await Promise.all(Array.from({length: workers}, async () => {
    const page = await open(CARD, 1200, 630);
    const total = Math.round(await page.run('LENGTH') * FPS);
    while (next < total) {
      const n = next++;
      await page.run(`seek(${n / FPS});new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(1))))`);
      await page.shot(path.join(frames, String(n).padStart(5, '0') + '.png'));
    }
    await page.close();
  }));
  ffmpeg('-framerate', String(FPS), '-i', path.join(frames, '%05d.png'),
    '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
    // One key frame: a second one would refresh the grain, which shows as a pulse.
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-aq-mode', '3', '-profile:v', 'high', '-g', '9999',
    '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
    '-movflags', '+faststart', '-an', path.join(ROOT, 'site/og.mp4'));
}

try {
  await Promise.all([
    still('site/og.jpg', 1200, 630),
    still('site/og-docs.jpg', 1200, 630, '#docs'),
    still('.github/social.jpg', 1280, 640),
    icon(),
  ]);
  if (!process.argv.includes('--stills')) await video();
} finally {
  fs.rmSync(work, {recursive: true, force: true});
}
