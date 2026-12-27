# Shideh and Amin wedding invitation: AI developer handoff

## Start here

- Live site: https://behniafb.github.io/shideh-and-amin/
- Repository: https://github.com/behniafb/shideh-and-amin
- Hosting: GitHub Pages, `main`, repository root. No custom domain.
- Original workspace: `D:\Library\Desktop\wedding-simple` (files were published through the GitHub API; this directory is not a Git checkout).
- Keep this a small, free static site. No framework, bundler, paid service, or new features without a concrete need. Preserve owner changes and the approved cream/olive design.

## Implemented

1. Persian RTL invitation, responsive up to a 560px card width. Both postal-card images and the opening video have matching 16px corner radii.
2. Owner-supplied cover and second-page JPGs in `images/`.
3. Opening MP4 plays inline and muted on cover activation. JavaScript pauses it at approximately 4 seconds; the source file itself is still 5 seconds. The second page fades in, with playback-error/stall fallback, repeated-tap protection, keyboard activation, and return/replay behavior.
4. Owner-supplied MP3 requests audible playback immediately when the page loads and retries once on `canplay` if it has not succeeded. Browsers may still require guest interaction for audible playback; retain click/keypress fallback. Website code cannot guarantee audible autoplay on a fresh browser visit. Background music continues independently of the muted transition. Browser tests mock playback and verify attempts/fallback, not actual permission or audible output.
5. Animated GIF scroll cue smoothly scrolls to the venue anchor (native hash navigation, with instant scrolling for reduced-motion preferences), and footer `شیده❤امین`.
6. Venue section matching the supplied reference: باغ عمارت صدرا; شهریار، بزرگراه باغستان، جاده رضی آباد، باغ عمارت صدرا; reception text; Google Maps iframe and marker; navigation buttons in RTL reading order: Balad, Google Maps, Neshan, Waze. Map center: `35.661053261663,51.096483972102`. Icons are self-hosted.
7. Classic Farsi RSVP: full name (`نام و نام خانوادگی`), required contact phone, and attendance yes/no. Name/phone fields have no example placeholders; the guest-count control is removed. To remain compatible with the existing deployed Google endpoint, the frontend retains the `family` payload key for the full name and sends legacy `guests: 1` for yes, `0` for no. New values count respondents, not family size; older rows may still contain family counts. Sheet columns and Google deployment are unchanged.
8. Real Google Apps Script integration storing rows in the owner's private Google Sheet. A success message requires a matching server acknowledgment. Persian/Arabic digits normalize; leading phone zeroes are preserved. Server validation, formula escaping, a write lock, and request-ID retry deduplication are implemented.
9. Typography: self-hosted IRZeytoon for editable non-Nastaliq Persian UI; existing Noto Nastaliq Urdu styling retained for the RSVP and footer. The phone field uses Zeytoon. Text baked into JPG/video assets and text inside Google's cross-origin map are outside CSS font control.
10. Sharing: static Open Graph title, description, canonical site URL, and the existing `images/first-page-postal.jpg` cover (941×1672) are included in the HTML head. Publish `index.html` before testing Telegram/WhatsApp previews. Messaging apps control caching, cropping, and whether a preview appears; actual previews in those apps have not been verified.

## Files and architecture

| File | Purpose |
| --- | --- |
| `index.html` | Layout, inline CSS, images, venue/map/navigation, RSVP markup, music element and autoplay fallback |
| `invitation.js` | Opening transition and cover/second-page navigation |
| `rsvp.js` | Form validation, digit normalization, POST, acknowledgment, retry/error UI; `RSVP_ENDPOINT` is configured here |
| `images/` | Owner media, scroll GIF, and navigation icons |
| `fonts/` | Font binaries and provenance/license notes; `OFL.txt` applies to Noto, not IRZeytoon |
| `google-apps-script/Code.gs` | Google-side source; NOT executed by GitHub Pages |
| `google-apps-script/SETUP.md` | Owner setup instructions in Persian |
| `tests/` | Backend mocks and Windows headless Chrome UI checks |
| `work/` | Local QA output, screenshots, and pre-change snapshots; excluded from Git |

`Shideh & Amin.html` in the original workspace is the original supplied file, not the live entry point. The live entry point is `index.html`.

## Google backend and ownership

- The anonymous append endpoint is intentionally public and is configured in `rsvp.js`; it is not a Google account credential.
- The Sheet must remain **Restricted**, owned by the user. The private Sheet URL/ID and Google authentication are not held in this repository. Ask the owner privately for access when needed.
- Tab: `پاسخ مهمان‌ها`. Columns: timestamp, family name, phone, attendance, guest count, hidden request ID.
- `setupRsvp()` stores the private ID in the Apps Script property `RSVP_SPREADSHEET_ID`. `doGet()` exposes only readiness, not guest data. `doPost()` appends validated data.
- Apps Script deployment: execute as owner, access Anyone. Updating files on GitHub does **not** update Google. Edit the existing Apps Script project and deploy a new version of its existing deployment to retain the `/exec` URL.
- Integration was confirmed with real browser POSTs from the public site. A synthetic non-attendance row titled `آزمایش اتصال سایت — حذف شود` was used with a reused request ID; it may remain in the Sheet. Do not delete other responses.
- Retry deduplication currently covers an unchanged submission within the same page session. Reloading and submitting again creates a new ID and may produce another row. This is not a full family/phone uniqueness policy.
- No complete spam/rate-limit protection is implemented. No admin dashboard, guest accounts, or email/SMS service is implemented.

## Run and validate

There is no production package installation or build step. From the repository root:

```powershell
python -m http.server 8000
# Open http://localhost:8000/
node --check invitation.js
node --check rsvp.js
node tests/test-rsvp-backend.cjs
python -X utf8 tests/check-rsvp-browser.py
```

The browser script needs Windows, Chrome at its configured path, Python, and the `websocket-client` Python package. It creates an isolated temporary Chrome profile. Default RSVP calls are mocked; the external map is real. It checks success/error handling, retry IDs, digit handling, blank full-name/phone fields, absence of the count control, legacy yes/no count values, sharing metadata and cover dimensions, fonts, map links, and 320/390/736px overflow.

Additional flags:

- `--transition`: actual local video playback; verify opening cutoff/return/failure handling.
- `--live-transition`: actual public-site video playback, with mock form checks.
- `--live-address`: public-site address/map check, with mock form checks.
- `--live` or `--live-site`: **writes a synthetic response to the real Google backend**. Run only within owner-authorized testing. The local `work/rsvp-live-test.json` reuses a test ID; a fresh machine may create another labeled test row.

Prior checks covered the opening video, typography, mobile layouts, navigation links, backend validation/locking/deduplication, and real RSVP acknowledgment. Tests in mobile emulation are not physical iPhone/Safari testing. The map can be missing in a clipped full-page screenshot even while rendered correctly in the actual viewport; inspect the viewport before diagnosing a map failure.

Deploy only intentional changes to `main`, preserve unrelated files, wait for the Pages build for the new commit, then check the live assets and relevant browser flow. Never commit tokens, private Sheet IDs/URLs, guest responses, or QA output. Backend changes also require the separate Google deployment described above.

## Remaining improvements, in priority order

1. **Owner/device acceptance:** verify the final venue/date/text and font appearance; physically test iPhone Safari and Android Chrome on a slow/mobile connection. Check music restrictions, four-second opening, scroll cue, map apps, and a real yes/no RSVP in the private Sheet. Remove only clearly labeled test rows. Check the Sheet's timestamp timezone.
2. **Response integrity and abuse controls:** agree on whether repeated family/phone submissions should update or append. If needed, implement minimal server-side duplicate/update rules and abuse controls. Preserve private read access and clear confirmation/error handling; do not rely on client-only limits.
3. **Owner data operations:** document the private Sheet location outside the public repo, enable useful Sheet filters/totals, and agree on response backup and retention. Prefer Sheet features to a custom dashboard.
4. **Media delivery:** trim the actual source video to four seconds, remove its unused audio stream and optimize for progressive playback; consider WOFF2 fonts and careful image compression. Preserve original media and verify the first/last-frame handoff. Confirm font reuse rights before broader reuse; IRZeytoon provenance is recorded in `fonts/ZEYTOON-SOURCE.md`.
5. **Accessibility:** consider a small music pause control and reduced-motion/skip behavior; review keyboard/focus states, contrast, readable font sizes, and touch targets. Avoid adding unrelated controls.
6. **Sharing and maintenance:** publish and verify the configured cover-image preview in Telegram/WhatsApp; consider a favicon; make tests portable and add lightweight CI if continued development warrants it. Keep the existing static architecture and free hosting unless a specific requirement justifies a change.

Suggested next-AI prompt: “Read HANDOFF.md, inspect the current branch and user changes, and implement only the priority I select. Preserve the existing design, free hosting, private Google Sheet, and small static architecture. Do not expose credentials or guest data.”
