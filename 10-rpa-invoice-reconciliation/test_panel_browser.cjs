/* Chromium regression against the real local WSGI demo, synthetic CSVs only. */
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { createInterface } = require('node:readline');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const header = 'invoice_id,po_number,amount_brl\n';
const oldCSV = header + 'NF-old,PO-101,999.00\n';
const manualCSV = header + 'NF-manual,PO-101,100.00\n';
const newCSV = header + 'NF-new,PO-101,100.00\n';
const file = (name, csv) => ({name, mimeType:'text/csv', buffer:Buffer.from(csv)});
const server = spawn(process.env.PYTHON || 'python', ['-u', '-c',
  "from wsgiref.simple_server import make_server; from panel import application; s=make_server('127.0.0.1',0,application); print(s.server_port,flush=True); s.serve_forever()"],
  {cwd:__dirname,stdio:['ignore','pipe','inherit']});
const lines = createInterface({input:server.stdout});

async function main() {
  let browser, timeout;
  try {
    const port = await Promise.race([
      once(lines,'line').then(([line])=>line),
      once(server,'exit').then(([code])=>{throw Error('Server exited: '+code)}),
      new Promise((_,reject)=>{timeout=setTimeout(()=>reject(Error('Server startup timed out')),5000)})
    ]);
    clearTimeout(timeout);
    assert.match(port,/^\d+$/);
    const url = 'http://127.0.0.1:'+port+'/';
    browser = await chromium.launch(process.env.CHROMIUM_PATH ? {
      executablePath:process.env.CHROMIUM_PATH, args:['--no-sandbox']
    } : {});
    const ctx = await browser.newContext({acceptDownloads:true});
    await ctx.route('**/*',route=>route.request().url().startsWith(url)?route.continue():route.abort());
    const page = await ctx.newPage();
    page.setDefaultTimeout(7000);
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.addInitScript(()=>{
      const real=File.prototype.text;
      window.pendingReads={};
      File.prototype.text=function(){
        if(!this.name.startsWith('slow')) return real.call(this);
        return new Promise((resolve,reject)=>{window.pendingReads[this.name]={resolve,reject};});
      };
    });
    const startRead=async()=>{
      assert((await page.goto(url)).ok());
      await page.locator('#fi').setInputFiles(file('slow.csv',oldCSV));
      await page.waitForFunction(()=>Boolean(window.pendingReads['slow.csv']));
    };
    const assertInput=async(expected)=>{
      assert.equal(await page.locator('#invoices').inputValue(),expected);
      assert.equal(await page.locator('#invoices').evaluate(el=>el.validationMessage),'');
    };
    const compareAndExport=async(id)=>{
      await page.getByRole('button',{name:'Comparar CSVs'}).click();
      assert.match(await page.locator('table').innerText(),new RegExp(id));
      const pending=page.waitForEvent('download');
      await page.getByRole('button',{name:'Exportar CSV'}).click();
      const dl=await pending;
      assert.equal(dl.suggestedFilename(),'conciliacao.csv');
      const chunks=[];
      for await(const chunk of await dl.createReadStream())chunks.push(chunk);
      const text=Buffer.concat(chunks).toString('utf8');
      assert.match(text,new RegExp(id)); assert.doesNotMatch(text,/NF-old/);
    };

    await startRead();
    await page.locator('#invoices').fill(manualCSV);
    await page.evaluate(value=>window.pendingReads['slow.csv'].resolve(value),oldCSV);
    await assertInput(manualCSV);
    await compareAndExport('NF-manual');
    console.log('PASS manual edit survives a delayed read and exports');

    await startRead();
    await page.locator('#fi').setInputFiles(file('new.csv',newCSV));
    await page.waitForFunction(value=>document.querySelector('#invoices').value===value,newCSV);
    await page.evaluate(()=>window.pendingReads['slow.csv'].reject(new Error('simulated stale read')));
    await assertInput(newCSV);
    await compareAndExport('NF-new');
    console.log('PASS latest file survives previous failure and exports');

    await startRead();
    await page.locator('#fi').setInputFiles([]);
    await page.evaluate(()=>window.pendingReads['slow.csv'].reject(new Error('cleared')));
    assert.equal(await page.locator('#invoices').evaluate(el=>el.validationMessage),'');
    // An already-reviewed table must not silently describe different data
    // from the export after an edit, scope change or file replacement.
    await page.goto(url);
    const compareButton=page.getByRole('button',{name:'Comparar CSVs'});
    const exportButton=page.getByRole('button',{name:'Exportar CSV'});
    const assertStale=async()=>{
      assert.equal(await page.locator('table').isVisible(),false);
      assert.equal(await exportButton.isVisible(),false);
      assert.equal(await page.getByText('Dados alterados. Compare novamente antes de exportar.').isVisible(),true);
    };
    await compareButton.click();
    assert.equal(await exportButton.isVisible(),true);
    await page.locator('#invoices').fill(manualCSV);
    await assertStale();
    await compareAndExport('NF-manual');
    await page.locator('input[name=scope]').check();
    await assertStale();
    await compareButton.click();
    assert.equal(await exportButton.isVisible(),true);
    assert.doesNotMatch(await page.locator('table').innerText(),/NF-manual/);
    await page.locator('#fi').setInputFiles(file('slow-replace.csv',newCSV));
    await page.waitForFunction(()=>Boolean(window.pendingReads['slow-replace.csv']));
    await assertStale();
    await page.evaluate(value=>window.pendingReads['slow-replace.csv'].resolve(value),newCSV);
    await page.waitForFunction(value=>document.querySelector('#invoices').value===value,newCSV);
    await assertStale();
    await page.locator('input[name=scope]').uncheck();
    await compareAndExport('NF-new');
    console.log('PASS changed input, filter and new file invalidate previous results and export');
    assert.deepEqual(errors,[]);
    console.log('PASS clearing the selection cancels stale errors');
    await ctx.close();
  } finally {
    clearTimeout(timeout);
    if(browser) await browser.close();
    lines.close();
    if(server.exitCode===null) {server.kill(); await once(server,'exit');}
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
