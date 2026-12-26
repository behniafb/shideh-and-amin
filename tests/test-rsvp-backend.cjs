const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const rows = [['زمان ثبت', 'نام خانوادگی', 'شماره تلفن', 'حضور', 'تعداد نفرات', 'شناسه پاسخ']];
let locked = false;
let busy = false;
let failWrite = false;
let flushes = 0;
const sheet = {
  getLastRow: () => rows.length,
  getRange(row, column, height, width) {
    return {
      setValues(values) {
        if (failWrite) throw new Error('Private provider error');
        values.forEach((value, offset) => { rows[row - 1 + offset] = value; });
      },
      createTextFinder(value) {
        return { matchEntireCell: () => ({ findNext: () => rows.slice(1).some(item => item[5] === value) ? {} : null }) };
      }
    };
  }
};
const context = vm.createContext({
  console: { error() {} },
  PropertiesService: { getScriptProperties: () => ({ getProperty: () => 'private-sheet-id' }) },
  SpreadsheetApp: {
    openById(id) { assert.equal(id, 'private-sheet-id'); return { getSheetByName: () => sheet }; },
    flush() { flushes++; }
  },
  LockService: { getScriptLock: () => ({
    tryLock() { locked = !busy; return locked; },
    hasLock: () => locked,
    releaseLock() { locked = false; }
  }) },
  ContentService: {
    MimeType: { JSON: 'application/json' },
    createTextOutput(text) { return { setMimeType() { return JSON.parse(text); } }; }
  }
});
vm.runInContext(fs.readFileSync('google-apps-script/Code.gs', 'utf8'), context);
const payload = {
  family: 'احمدی', phone: '۰۹۱۲ ۳۴۵ ۶۷۸۹', attendance: 'yes', guests: '۳',
  requestId: '00000000-0000-4000-8000-000000000001'
};
function send(value) { return context.doPost({ postData: { contents: JSON.stringify(value) } }); }
assert.equal(send(payload).ok, true);
assert.equal(rows.length, 2);
assert.equal(rows[1][2], "'09123456789");
assert.equal(rows[1][4], 3);
assert.equal(flushes, 1);
assert.equal(locked, false);
assert.equal(send(payload).ok, true);
assert.equal(rows.length, 2, 'Retry cannot duplicate a response');
assert.equal(send({ ...payload, attendance: 'no', guests: 500, requestId: '00000000-0000-4000-8000-000000000002' }).ok, true);
assert.equal(rows[2][4], 0, 'Non-attendance always stores zero guests');
for (const change of [
  { family: ' ' }, { family: 'ا'.repeat(101) }, { phone: '123' },
  { guests: 0 }, { guests: 1.5 }, { guests: 1000 },
  { attendance: 'maybe' }, { requestId: 'invalid' }
]) {
  assert.equal(send({ ...payload, ...change }).ok, false);
}
assert.equal(rows.length, 3, 'Invalid responses cannot write rows');
assert.equal(send({ ...payload, family: '=1+1', requestId: '00000000-0000-4000-8000-000000000003' }).ok, true);
assert.equal(rows[3][1], "'=1+1", 'Names cannot inject a spreadsheet formula');
busy = true;
assert.equal(send({ ...payload, requestId: '00000000-0000-4000-8000-000000000004' }).ok, false);
busy = false;
failWrite = true;
const failed = send({ ...payload, requestId: '00000000-0000-4000-8000-000000000004' });
assert.equal(failed.ok, false);
assert.equal(JSON.stringify(failed).includes('Private'), false);
assert.equal(locked, false, 'Write failure releases the lock');
assert.equal(context.doPost({ postData: { contents: '{broken' } }).ok, false);
assert.equal(context.doPost({ postData: { contents: 'x'.repeat(4097) } }).ok, false);
assert.deepEqual(context.doGet(), { service: 'wedding-rsvp', ready: true });
assert.equal(JSON.stringify(context.doGet()).includes('private-sheet-id'), false);
console.log('Passed: Persian digits, phone preservation, storage acknowledgment, retry deduplication, non-attendance, validation, formula safety, locking, and private read behavior.');
