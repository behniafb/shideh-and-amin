const RSVP_SHEET = 'پاسخ مهمان‌ها';
const RSVP_HEADERS = ['زمان ثبت', 'نام خانوادگی', 'شماره تلفن', 'حضور', 'تعداد نفرات', 'شناسه پاسخ'];

// Run once from Extensions > Apps Script in the destination spreadsheet.
function setupRsvp() {
  const spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
  if (!spreadsheet) throw new Error('Open this script from the destination Google Sheet.');
  const sheet = spreadsheet.getSheetByName(RSVP_SHEET) || spreadsheet.insertSheet(RSVP_SHEET);
  if (sheet.getLastRow() === 0) {
    sheet.getRange(1, 1, 1, RSVP_HEADERS.length).setValues([RSVP_HEADERS]);
  } else {
    const headers = sheet.getRange(1, 1, 1, RSVP_HEADERS.length).getValues()[0];
    if (JSON.stringify(headers) !== JSON.stringify(RSVP_HEADERS)) {
      throw new Error('Destination tab has different columns; no data was changed.');
    }
  }
  sheet.setFrozenRows(1);
  sheet.setRightToLeft(true);
  sheet.getRange('B:C').setNumberFormat('@');
  sheet.hideColumns(6);
  PropertiesService.getScriptProperties().setProperty('RSVP_SPREADSHEET_ID', spreadsheet.getId());
  console.log('Response sheet: ' + spreadsheet.getUrl());
}

function doGet() {
  // Never expose guest names, phone numbers, or the spreadsheet ID publicly.
  return jsonReply_({ service: 'wedding-rsvp', ready: Boolean(PropertiesService.getScriptProperties().getProperty('RSVP_SPREADSHEET_ID')) });
}

function doPost(event) {
  let lock;
  try {
    if (!event || !event.postData || event.postData.contents.length > 4096) {
      return jsonReply_({ ok: false });
    }
    const input = JSON.parse(event.postData.contents);
    if (!input || typeof input !== 'object' || Array.isArray(input)) return jsonReply_({ ok: false });
    const family = String(input.family || '').trim().replace(/\s+/g, ' ');
    const phone = normalizeDigits_(String(input.phone || '')).replace(/[\s()\-]/g, '');
    const requestId = String(input.requestId || '');
    const attendance = input.attendance;
    const guestText = normalizeDigits_(String(input.guests));
    const guests = attendance === 'no' ? 0 : Number(guestText);
    if (!family || family.length > 100 || /[\u0000-\u001f\u007f]/.test(family) ||
        !/^\+?\d{7,15}$/.test(phone) || !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(requestId) ||
        !['yes', 'no'].includes(attendance) ||
        (attendance === 'yes' && !/^[1-9]\d{0,2}$/.test(guestText))) {
      return jsonReply_({ ok: false });
    }
    const spreadsheetId = PropertiesService.getScriptProperties().getProperty('RSVP_SPREADSHEET_ID');
    if (!spreadsheetId) return jsonReply_({ ok: false });
    lock = LockService.getScriptLock();
    if (!lock.tryLock(10000)) return jsonReply_({ ok: false });
    const sheet = SpreadsheetApp.openById(spreadsheetId).getSheetByName(RSVP_SHEET);
    if (!sheet) return jsonReply_({ ok: false });
    const lastRow = sheet.getLastRow();
    // A retry must not add another family or inflate the guest count.
    if (lastRow > 1 && sheet.getRange(2, 6, lastRow - 1, 1).createTextFinder(requestId).matchEntireCell(true).findNext()) {
      return jsonReply_({ ok: true, requestId });
    }
    // Treat names and phone numbers as text, preserving + and leading zeroes.
    const safeFamily = /^[=+\-@']/.test(family) ? "'" + family : family;
    sheet.getRange(lastRow + 1, 1, 1, 6).setValues([[
      new Date(), safeFamily, "'" + phone, attendance === 'yes' ? 'بله' : 'خیر', guests, requestId
    ]]);
    SpreadsheetApp.flush();
    return jsonReply_({ ok: true, requestId });
  } catch (error) {
    console.error('RSVP save failed.');
    return jsonReply_({ ok: false });
  } finally {
    if (lock && lock.hasLock()) lock.releaseLock();
  }
}

function normalizeDigits_(value) {
  return value.replace(/[۰-۹]/g, digit => String(digit.charCodeAt(0) - 1776))
    .replace(/[٠-٩]/g, digit => String(digit.charCodeAt(0) - 1632));
}

function jsonReply_(value) {
  return ContentService.createTextOutput(JSON.stringify(value)).setMimeType(ContentService.MimeType.JSON);
}
