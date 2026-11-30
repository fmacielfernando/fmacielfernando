const { chromium } = require('playwright');
(async () => { const b = await chromium.launch(); const p = await b.newPage();
await p.goto('file://' + __dirname + '/folder.html'); await p.waitForTimeout(1000);
await p.pdf({ path: __dirname + '/Folder-Escritorio-dos-Robos.pdf', format: 'A4', printBackground: true, preferCSSPageSize: true });
await b.close(); })();
