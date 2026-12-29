const assert = require('node:assert/strict');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const markup = execFileSync(process.env.PYTHON || 'python', ['-c', 'from panel import render, INVOICE_DEMO, ORDER_DEMO; print(render(INVOICE_DEMO, ORDER_DEMO))'], {cwd: __dirname, encoding: 'utf8'});
const code = markup.split('<script>')[1].split('</script>')[0];
function fresh() {
  const elements = {};
  for (const id of ['fi','fo','invoices','orders','file-info','review-scope','comparison-result','export-csv','stale-result']) {
    elements[id] = {files:[], value:'', validity:'', textContent:'', hidden:id==='stale-result', events:{},
      addEventListener(name, cb){this.events[name]=cb;},
      setCustomValidity(s){this.validity=s;}};
  }
  vm.runInNewContext(code,{document:{getElementById:id=>elements[id]}});
  return elements;
}
function pending() {
  let resolve,reject;
  const promise=new Promise((res,rej)=>{resolve=res;reject=rej});
  return {file:{size:50,text:()=>promise},resolve,reject};
}
async function checkManual() {
  const e=fresh(), old=pending();
  e.fi.files=[old.file]; const work=e.fi.events.change();
  e.invoices.value='manual'; e.invoices.events.input();
  old.resolve('old data'); await work;
  assert.equal(e.invoices.value,'manual'); assert.equal(e.invoices.validity,'');
}
async function checkOldFailure() {
  const e=fresh(),old=pending(),current=pending();
  e.fi.files=[old.file]; const first=e.fi.events.change();
  e.fi.files=[current.file]; const second=e.fi.events.change();
  current.resolve('new data'); await second;
  old.reject(new Error('stale')); await first;
  assert.equal(e.invoices.value,'new data');assert.equal(e.invoices.validity,'');
}
async function checkClearedSelection() {
  const e=fresh(),old=pending();
  e.fi.files=[old.file]; const first=e.fi.events.change();
  e.fi.files=[]; await e.fi.events.change();
  old.reject(new Error("cancelled")); await first;
  assert.equal(e.invoices.validity,"");
}
async function checkCurrentFailure() {
  const e=fresh(),cur=pending();
  e.fo.files=[cur.file]; const work=e.fo.events.change();
  cur.reject(new Error('current')); await work;
  assert.notEqual(e.orders.validity,'');
  e.orders.value='manual orders';e.orders.events.input();
  assert.equal(e.orders.validity,'');
}
async function checkStaleResults() {
  for(const change of [e=>e.invoices.events.input(), e=>e.orders.events.input(),
   e=>e['review-scope'].events.change(), async e=>{e.fi.files=[{size:1,text:async()=> 'new'}]; await e.fi.events.change();}]) {
    const e=fresh();
    await change(e);
    assert.equal(e['comparison-result'].hidden,true);
    assert.equal(e['export-csv'].hidden,true);
    assert.equal(e['stale-result'].hidden,false);
  }
}
(async()=>{let failed=0;
 for(const f of [checkManual,checkOldFailure,checkClearedSelection,checkCurrentFailure,checkStaleResults]){
  try{await f();console.log('PASS',f.name)}catch(e){failed++;console.log('FAIL',f.name,e.message)}
 }process.exitCode=failed?1:0;})();
