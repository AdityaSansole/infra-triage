const assert = require('node:assert/strict');
const Module = require('node:module');
const old = Module._load;
let provider;
const vscode = {
  EventEmitter: class { fire(){} },
  TreeItem: class {constructor(label){this.label=label}},
  ThemeIcon: class {},
  commands:{registerCommand(){}},
  window:{registerTreeDataProvider(id, p){provider=p}}
};
Module._load = function(name,...args){
  if(name==='vscode') return vscode;
  if(name==='node:fs/promises') return {readFile:async()=> 'mock'};
  return old.call(this,name,...args);
};
global.fetch=async()=>({ok:true,json:async()=>({
  reading:{cpu:4,memory:91,disk:40},pressure:[{resource:'Memory',used:91,sustained:false,tip:'Review apps'}],forecast:[],incidents:[],events:[],
  sources:{Docker:{status:'Connected',items:[{name:'demo',state:'access denied',issue:'Check identity'}]}}
})});
const ctx={subscriptions:[]};
require('../editor/extension').activate(ctx);
setImmediate(()=>{
  for(const sub of ctx.subscriptions) sub?.dispose?.();
  const rows=provider.getChildren();
  assert.match(rows[0].label,/CPU 4%/);
  assert.match(rows[1].label,/Memory high now: 91%/);
  assert.match(rows[3].label,/access denied/);
  assert.equal(rows[3].tooltip,'Check identity');
  console.log('Panel data and tooltip passed');
});
