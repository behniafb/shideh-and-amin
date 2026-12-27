import base64
import functools
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import uuid

import websocket

ROOT = Path(__file__).resolve().parents[1]
(ROOT / 'work').mkdir(exist_ok=True)
CHROME = Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe')
ENDPOINT = 'https://script.google.com/macros/s/test-rsvp/exec'


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path in ('/rsvp-fixture.html', '/rsvp-fixture.js', '/rsvp-unconfigured.html', '/rsvp-unconfigured.js'):
            if self.path.endswith('.html'):
                script_path = '/rsvp-unconfigured.js' if 'unconfigured' in self.path else '/rsvp-fixture.js'
                text = (ROOT / 'index.html').read_text(encoding='utf-8').replace('src="rsvp.js"', f'src="{script_path}"')
                content_type = 'text/html; charset=utf-8'
            else:
                endpoint = '' if 'unconfigured' in self.path else ENDPOINT
                text, replacements = re.subn(r'''const RSVP_ENDPOINT\s*=\s*(?:'[^']*'|"[^"]*")\s*;''', f'const RSVP_ENDPOINT = {json.dumps(endpoint)};', (ROOT / 'rsvp.js').read_text(encoding='utf-8'), count=1)
                assert replacements == 1, 'Endpoint declaration was not found'
                content_type = 'text/javascript; charset=utf-8'
            data = text.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            super().do_GET()


class DevTools:
    def __init__(self, url):
        self.socket = websocket.create_connection(url, timeout=45, suppress_origin=True)
        self.counter = 0

    def call(self, method, params=None):
        self.counter += 1
        current = self.counter
        self.socket.send(json.dumps({'id': current, 'method': method, 'params': params or {}}))
        while True:
            result = json.loads(self.socket.recv())
            if result.get('id') == current:
                if 'error' in result:
                    raise RuntimeError(result['error'])
                return result.get('result', {})

    def evaluate(self, expression):
        result = self.call('Runtime.evaluate', {'expression': expression, 'awaitPromise': True, 'returnByValue': True})
        if result.get('exceptionDetails'):
            raise AssertionError(result['exceptionDetails'])
        return result.get('result', {}).get('value')


server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Handler, directory=str(ROOT)))
threading.Thread(target=server.serve_forever, daemon=True).start()
profile = Path(tempfile.mkdtemp(prefix='wedding-rsvp-browser-')).resolve()
process = None
browser = None
try:
    process = subprocess.Popen([
        str(CHROME), '--headless=new', '--disable-gpu', '--mute-audio', '--no-first-run',
        '--no-default-browser-check', '--remote-debugging-port=0', f'--user-data-dir={profile}', 'about:blank'
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    port_file = profile / 'DevToolsActivePort'
    deadline = time.monotonic() + 15
    while not port_file.exists():
        if process.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError('Headless browser did not start.')
        time.sleep(0.1)
    port = port_file.read_text().splitlines()[0]
    targets = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json/list'))
    target = next(item for item in targets if item['type'] == 'page')
    browser = DevTools(target['webSocketDebuggerUrl'])
    browser.call('Page.enable')
    browser.call('Runtime.enable')
    browser.call('Emulation.setDeviceMetricsOverride', {'width': 390, 'height': 844, 'deviceScaleFactor': 1, 'mobile': True})
    browser.call('Page.addScriptToEvaluateOnNewDocument', {'source': '''
      if (window.top === window) {
      window.rsvpRequests = [];
      window.rsvpReply = 'success';
      window.originalRsvpFetch = window.fetch.bind(window);
      window.originalMediaPlay = HTMLMediaElement.prototype.play;
      window.musicPlayAttempts = 0;
      HTMLMediaElement.prototype.play = function () {
        if (this.tagName === 'AUDIO') {
          window.musicPlayAttempts++;
          if (sessionStorage.getItem('mockMusicBlocked')) return Promise.reject(new DOMException('Synthetic autoplay block', 'NotAllowedError'));
        }
        if (this.tagName === 'VIDEO') setTimeout(() => this.dispatchEvent(new Event('ended')), 0);
        return Promise.resolve();
      };
      window.fetch = async (url, options) => {
        const payload = JSON.parse(options.body);
        window.rsvpRequests.push(payload);
        if (window.rsvpReply === 'network') {
          window.rsvpReply = 'success';
          throw new TypeError('Synthetic network error');
        }
        return { ok: true, json: async () => ({ ok: window.rsvpReply !== 'failure', requestId: window.rsvpReply === 'mismatch' ? 'wrong-id' : payload.requestId }) };
      };
      }
    '''})

    def load(configured=True):
        path = '/index.html' if configured is None else ('/rsvp-fixture.html' if configured else '/rsvp-unconfigured.html')
        url = 'https://behniafb.github.io/shideh-and-amin/' if configured is None and any(flag in sys.argv for flag in ['--live-site', '--live-transition', '--live-address']) else f'http://127.0.0.1:{server.server_port}{path}'
        browser.call('Page.navigate', {'url': url})
        deadline = time.monotonic() + 10
        while not browser.evaluate("document.readyState === 'complete' && Boolean(document.getElementById('rsvp-form'))"):
            if time.monotonic() > deadline:
                raise RuntimeError('Page did not load.')
            time.sleep(0.1)

    base = '''
      const check = (condition, message) => { if (!condition) throw new Error(message); };
      const form = document.getElementById('rsvp-form');
      const status = document.getElementById('rsvp-status');
      const submit = document.getElementById('rsvp-submit');
      const tick = () => new Promise(resolve => setTimeout(resolve, 0));
      document.querySelector('.cover-panel').click();
      await new Promise(resolve => setTimeout(resolve, 400));
      check(getComputedStyle(document.querySelector('.rsvp')).display === 'block', 'RSVP appears on second page');
      form.elements.family.value = 'مهمان آزمایشی';
      form.elements.phone.value = '۰۹۱۲ ۳۴۵ ۶۷۸۹';
    '''

    def scenario(body):
        return browser.evaluate('(async () => {' + base + body + '; return true; })()')

    if '--transition' in sys.argv or '--live-transition' in sys.argv:
        def wait_for(expression, seconds=10):
            deadline = time.monotonic() + seconds
            while not browser.evaluate(expression):
                if time.monotonic() > deadline:
                    raise AssertionError('Timed out: ' + expression)
                time.sleep(0.1)

        load(None if '--live-transition' in sys.argv else True)
        assert browser.evaluate("document.querySelector('.cover-panel img').naturalWidth === 941 && document.querySelector('.invite-panel img').naturalWidth === 1366")
        assert browser.evaluate("getComputedStyle(document.querySelector('.rsvp')).display === 'none'")
        browser.evaluate("const transitionVideo = document.getElementById('opening-video'); transitionVideo.play = function () { return window.originalMediaPlay.call(this); }; document.querySelector('.cover-panel').click();")
        wait_for("document.getElementById('opening-video').currentTime > 1.8")
        assert browser.evaluate("document.querySelector('.stage').classList.contains('is-opening') && !document.getElementById('toggle').checked"), 'The second page must wait for the clip'
        assert browser.evaluate("document.getElementById('opening-video').muted && document.getElementById('opening-video').playsInline")
        assert browser.evaluate("(() => { const before = transitionVideo.currentTime; document.querySelector('.cover-panel').click(); return transitionVideo.currentTime >= before; })()"), 'Repeated taps must not restart the clip'
        rect = browser.evaluate("(() => { const r = document.querySelector('.card-frame').getBoundingClientRect(); return { x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height, scale: 1 }; })()")
        shot = browser.call('Page.captureScreenshot', {'format': 'png', 'clip': rect, 'captureBeyondViewport': True})
        (ROOT / 'work' / 'opening-transition.png').write_bytes(base64.b64decode(shot['data']))
        wait_for("document.getElementById('toggle').checked && !document.querySelector('.stage').classList.contains('is-opening')")
        assert browser.evaluate("document.getElementById('opening-video').paused && document.getElementById('opening-video').currentTime >= 4 && document.getElementById('opening-video').currentTime < 4.5"), 'The opening video must pause at four seconds'
        assert browser.evaluate("getComputedStyle(document.querySelector('.rsvp')).display === 'block' && !document.getElementById('rsvp-submit').disabled")
        assert browser.evaluate("Math.abs(document.querySelector('.card-frame').getBoundingClientRect().height - document.querySelector('.invite-panel').offsetHeight) < 2")
        browser.evaluate("document.querySelector('.invite-panel').click()")
        assert browser.evaluate("!document.getElementById('toggle').checked && document.getElementById('opening-video').currentTime === 0")
        browser.evaluate("document.querySelector('.cover-panel').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));")
        wait_for("document.querySelector('.stage').classList.contains('is-opening')")
        browser.evaluate("document.getElementById('opening-video').dispatchEvent(new Event('ended'))")
        wait_for("document.getElementById('toggle').checked && !document.querySelector('.stage').classList.contains('is-opening')")
        browser.evaluate("document.querySelector('.invite-panel').click(); transitionVideo.play = () => Promise.reject(new DOMException('Synthetic playback failure', 'NotSupportedError')); document.querySelector('.cover-panel').click();")
        wait_for("document.getElementById('toggle').checked && !document.querySelector('.stage').classList.contains('is-opening')")
        print('Passed transition checks: supplied JPGs, actual four-second inline video playback, deferred reveal, repeated taps, return/replay, keyboard opening, and playback-error fallback.')

    load()
    assert browser.evaluate("musicPlayAttempts > 0 && !document.getElementById('toggle').checked && document.getElementById('wedding-music').autoplay && !document.getElementById('wedding-music').muted"), 'Audible music is requested immediately, before any guest interaction (playback mocked)'
    assert browser.evaluate("Array.from(document.querySelectorAll('.panel img, .opening-video')).every(media => getComputedStyle(media).borderRadius === '16px')"), 'Both card images and the video have matching rounded corners'
    browser.evaluate("sessionStorage.setItem('mockMusicBlocked', '1')")
    load()
    assert browser.evaluate('''(async () => {
      const before = musicPlayAttempts;
      document.getElementById('wedding-music').dispatchEvent(new Event('canplay'));
      await Promise.resolve();
      // The real preload may have fired canplay before this evaluation.
      const retriedWhenReady = before > 1 || musicPlayAttempts > before;
      sessionStorage.removeItem('mockMusicBlocked');
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
      await Promise.resolve();
      const after = musicPlayAttempts;
      document.dispatchEvent(new Event('click'));
      return retriedWhenReady && after > before && musicPlayAttempts === after;
    })()'''), 'Blocked autoplay retries when ready and on interaction; successful playback removes fallback listeners'
    print('Passed music startup checks with playback mocked; browser autoplay permissions still apply.')
    load()
    assert browser.evaluate('''(() => {
      const form = document.getElementById('rsvp-form');
      return document.querySelector('label[for="rsvp-family"]').textContent === 'نام و نام خانوادگی'
        && form.elements.family.autocomplete === 'name'
        && [form.elements.family, form.elements.phone].every(input => !input.placeholder && !input.value)
        && !form.elements.namedItem('guests') && !document.getElementById('rsvp-count-field');
    })()'''), 'Full-name label, blank fields, and removal of guest-count control'
    assert browser.evaluate('''(async () => {
      const meta = name => document.querySelector(`meta[property="${name}"]`)?.content;
      const image = new Image();
      image.src = new URL(meta('og:image')).pathname.replace('/shideh-and-amin/', '/');
      await image.decode();
      return meta('og:type') === 'website' && meta('og:locale') === 'fa_IR'
        && meta('og:title') === document.title && Boolean(meta('og:description'))
        && meta('og:url') === 'https://behniafb.github.io/shideh-and-amin/'
        && meta('og:image') === meta('og:url') + 'images/first-page-postal.jpg'
        && image.naturalWidth === Number(meta('og:image:width'))
        && image.naturalHeight === Number(meta('og:image:height'));
    })()'''), 'Static sharing metadata points to the existing cover with accurate dimensions'
    assert scenario('''
      check(!submit.disabled, 'Configured form is enabled');
      form.requestSubmit(); await tick();
      check(status.dataset.state === 'success', 'Server acknowledgment produces success');
      check(rsvpRequests[0].phone === '09123456789', 'Persian phone digits normalize');
      check(rsvpRequests[0].family === 'مهمان آزمایشی' && rsvpRequests[0].guests === 1, 'Full name and one attending respondent reach the existing endpoint');
      check(document.getElementById('toggle').checked, 'Form does not close the invitation');
      check(submit.disabled, 'Successful submission cannot double submit');
    ''')
    load()
    assert scenario('''
      form.querySelector('input[value="no"]').click();
      form.requestSubmit(); await tick();
      check(rsvpRequests[0].guests === 0, 'No attendance sends zero');
    ''')
    load()
    assert scenario('''
      window.rsvpReply = 'network';
      form.requestSubmit(); await tick();
      check(status.dataset.state === 'error' && !submit.disabled, 'Network failure permits retry without claiming success');
      form.requestSubmit(); await tick();
      check(status.dataset.state === 'success', 'Retry succeeds');
      check(rsvpRequests[0].requestId === rsvpRequests[1].requestId, 'Retry preserves request ID');
    ''')
    for reply in ['failure', 'mismatch']:
        load()
        assert scenario(f'''window.rsvpReply = {json.dumps(reply)};
          form.requestSubmit(); await tick();
          check(status.dataset.state === 'error', 'Unconfirmed responses cannot claim success');
        ''')
    load()
    assert scenario('''
      form.elements.phone.value = '123';
      form.requestSubmit(); await tick();
      check(rsvpRequests.length === 0 && !form.elements.phone.validity.valid, 'Invalid phones are not sent');
    ''')
    load()
    assert scenario('''
      form.elements.family.value = '   ';
      form.requestSubmit(); await tick();
      check(rsvpRequests.length === 0 && !form.elements.family.validity.valid, 'Whitespace-only full names are not sent');
      check(form.elements.family.validationMessage === 'لطفاً نام و نام خانوادگی را وارد کنید.', 'Validation asks for the full name');
      form.elements.family.value = 'مهمان آزمایشی';
      form.elements.family.dispatchEvent(new Event('input'));
      form.elements.phone.value = '٠٩١٢٣٤٥٦٧٨٩';
      form.requestSubmit(); await tick();
      check(status.dataset.state === 'success' && rsvpRequests[0].phone === '09123456789', 'Corrected name and Arabic phone digits submit');
    ''')
    load(False)
    assert scenario('''
      check(submit.disabled, 'Unconfigured form is disabled');
      form.dispatchEvent(new Event('submit', { cancelable: true })); await tick();
      check(rsvpRequests.length === 0, 'No endpoint means no submission');
    ''')

    if '--live' in sys.argv or '--live-site' in sys.argv:
        record_path = ROOT / 'work' / 'rsvp-live-test.json'
        if record_path.exists():
            record = json.loads(record_path.read_text(encoding='utf-8'))
        else:
            record = {'requestId': str(uuid.uuid4())}
            record_path.write_text(json.dumps(record), encoding='utf-8')
        load(None)
        browser.evaluate('''window.fetch = (url, options) => {
          window.rsvpRequests.push(JSON.parse(options.body));
          return window.originalRsvpFetch(url, options);
        };''')
        browser.evaluate('crypto.randomUUID = () => ' + json.dumps(record['requestId']))
        result = scenario('''
          form.elements.family.value = 'آزمایش اتصال سایت — حذف شود';
          form.elements.phone.value = '۰۰۰۰۰۰۰۰۰۰۰';
          form.querySelector('input[value="no"]').click();
          form.requestSubmit();
          const deadline = Date.now() + 35000;
          while (form.getAttribute('aria-busy') === 'true' && Date.now() < deadline) {
            await new Promise(resolve => setTimeout(resolve, 100));
          }
          check(status.dataset.state === 'success', 'Real Apps Script did not confirm the response: ' + status.textContent);
          check(rsvpRequests.length === 1 && rsvpRequests[0].guests === 0, 'Exactly one synthetic non-attendance response was sent');
        ''')
        assert result
        print('Live browser POST confirmed by Google Apps Script; one labeled synthetic non-attendance response, reused across checks.')

    load(None if '--live-address' in sys.argv else True)
    assert browser.evaluate("getComputedStyle(document.getElementById('eventaddress')).display === 'none'")
    assert browser.evaluate('''(async () => {
      document.querySelector('.cover-panel').click();
      await new Promise(resolve => setTimeout(resolve, 400));
      window.scrollTo({ top: 0, behavior: 'instant' });
      const target = document.getElementById('eventaddress').getBoundingClientRect().top + scrollY - 20;
      document.querySelector('.scroll-cue').click();
      const positions = [];
      const deadline = performance.now() + 2500;
      while (performance.now() < deadline) {
        await new Promise(resolve => requestAnimationFrame(resolve));
        positions.push(scrollY);
        if (Math.abs(scrollY - target) < 2) break;
      }
      return location.hash === '#eventaddress'
        && positions.some(y => y > 0 && y < target - 2)
        && Math.abs(scrollY - target) < 2;
    })()'''), 'Scroll cue animates through intermediate positions and reaches the venue anchor'
    browser.call('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-reduced-motion', 'value': 'reduce'}]})
    assert browser.evaluate("getComputedStyle(document.documentElement).scrollBehavior === 'auto'"), 'Reduced-motion preference disables smooth scrolling'
    browser.call('Emulation.setEmulatedMedia', {'features': [{'name': 'prefers-reduced-motion', 'value': 'no-preference'}]})
    load(None if '--live-address' in sys.argv else True)
    browser.evaluate("(async () => { document.querySelector('.cover-panel').click(); await new Promise(resolve => setTimeout(resolve, 400)); document.querySelectorAll('.panel').forEach(panel => panel.style.display = 'none'); })()")
    assert browser.evaluate("getComputedStyle(document.getElementById('eventaddress')).display === 'block' && document.querySelectorAll('.lt1-event__link').length === 4")
    assert browser.evaluate("Array.from(document.querySelectorAll('.lt1-event__link')).every(link => link.target === '_blank' && link.rel.includes('noopener') && link.querySelector('img').getAttribute('src').startsWith('images/navigation/'))")
    assert browser.evaluate("Array.from(document.querySelectorAll('.lt1-event__link span'), span => span.textContent).join('|') === 'بلد|گوگل مپ|نشان|ویز'"), 'Google Maps and Neshan positions are swapped with their icons and URLs'
    assert browser.evaluate("document.querySelector('.lt1-event__map iframe').src.includes('35.661053261663%2C51.096483972102') && document.querySelector('.scroll-cue').hash === '#eventaddress'")
    browser.evaluate("document.getElementById('eventaddress').scrollIntoView();")
    time.sleep(10)
    assert browser.evaluate("Array.from(document.querySelectorAll('#eventaddress img')).every(image => image.complete && image.naturalWidth > 0)")
    rect = browser.evaluate("(() => { const r = document.getElementById('eventaddress').getBoundingClientRect(); return { x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height, scale: 1 }; })()")
    shot = browser.call('Page.captureScreenshot', {'format': 'png', 'clip': rect, 'captureBeyondViewport': True})
    (ROOT / 'work' / 'address-mobile.png').write_bytes(base64.b64decode(shot['data']))
    print('Passed address checks: smooth anchor scrolling, reduced motion, second-page visibility, map coordinates, reordered navigation links, and local icons.')
    browser.evaluate('document.fonts.ready.then(() => true)')
    for width in [320, 390, 736]:
        browser.call('Emulation.setDeviceMetricsOverride', {'width': width, 'height': 844, 'deviceScaleFactor': 1, 'mobile': True})
        assert browser.evaluate(f'document.documentElement.scrollWidth <= {width}'), f'Overflow at {width}px'
    browser.call('Emulation.setDeviceMetricsOverride', {'width': 390, 'height': 844, 'deviceScaleFactor': 1, 'mobile': True})
    assert browser.evaluate("Array.from(document.fonts).some(face => face.family === 'Wedding Nastaliq' && face.status === 'loaded')"), 'Nastaliq font did not load'
    rect = browser.evaluate("(() => { const r = document.querySelector('.rsvp').getBoundingClientRect(); return { x: r.x + scrollX, y: r.y + scrollY, width: r.width, height: r.height, scale: 1 }; })()")
    shot = browser.call('Page.captureScreenshot', {'format': 'png', 'clip': rect, 'captureBeyondViewport': True})
    (ROOT / 'work' / 'rsvp-mobile.png').write_bytes(base64.b64decode(shot['data']))
    assert browser.evaluate("getComputedStyle(document.querySelector('.hint')).fontFamily.startsWith('\"Wedding Zeytoon\"') && getComputedStyle(document.querySelector('.lt1-section')).fontFamily.startsWith('\"Wedding Zeytoon\"')")
    assert browser.evaluate("Array.from(document.fonts).some(face => face.family === 'Wedding Zeytoon' && face.status === 'loaded')")
    print('Passed browser checks: blank full-name/phone fields, no guest-count control, sharing metadata/cover, name/phone validation, Persian/Arabic digits, yes/no compatibility, success/failure, retry IDs, disabled setup state, fonts, and 320/390/736px layouts.')
    print('Screenshot: work/rsvp-mobile.png')
finally:
    if browser:
        try:
            browser.call('Browser.close')
        except Exception:
            pass
        browser.socket.close()
    if process:
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=5)
    server.shutdown()
    # Only remove the unique browser profile created by this test in system temp.
    if profile.parent == Path(tempfile.gettempdir()).resolve() and profile.name.startswith('wedding-rsvp-browser-'):
        shutil.rmtree(profile, ignore_errors=True)
