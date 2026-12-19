const vscode = require('vscode');
const fs = require('node:fs/promises');
const path = require('node:path');
const os = require('node:os');

async function request(body) {
  const token = (await fs.readFile(path.join(os.homedir(), '.infra-triage', 'token'), 'utf8')).trim();
  const result = await fetch('http://127.0.0.1:8765/' + (body ? 'ask' : 'status'), {
    method: body ? 'POST' : 'GET', redirect: 'error',
    signal: AbortSignal.timeout(4500),
    headers: {Authorization: 'Bearer ' + token, 'Content-Type':'application/json'},
    body: body ? JSON.stringify(body) : undefined
  });
  if (!result.ok) throw new Error('Service unavailable');
  return result.json();
}

function activate(context) {
  const events = new vscode.EventEmitter();
  const offline = 'Start python -m copilot on this computer';
  let rows = [], busy = false;
  function row(title, icon, detail, incident) {
    const item = new vscode.TreeItem(title);
    item.iconPath = new vscode.ThemeIcon(icon);
    item.tooltip = detail || title;
    if (incident) item.command = {command:'infraTriage.details', title:'View evidence', arguments:[incident]};
    return item;
  }
  async function refresh() {
    if (busy) return;
    busy = true;
    try {
      const data = await request();
      const r = data.reading;
      rows = [row(r ? 'CPU ' + r.cpu + '%   RAM ' + r.memory + '%   Disk ' + r.disk + '%' : data.message, 'pulse')];
      for (const item of data.pressure || []) {
        if (!item.sustained) rows.push(row(item.resource + ' high now: ' + item.used + '%', 'warning', item.tip));
      }
      for (const text of data.forecast) rows.push(row(text, 'graph'));
      for (const [name, source] of Object.entries(data.sources)) {
        rows.push(row(name + ' · ' + source.status, 'server'));
        for (const i of source.items.filter(i => i.issue)) rows.push(row(i.name + ' · ' + i.state, 'warning', i.issue));
      }
      for (const i of data.incidents.filter(i => i.status !== 'Resolved'))
        rows.push(row('#' + i.id + ' ' + i.title, 'warning', i.tip, i));
      for (const e of data.events.slice(0, 4))
        rows.push(row(e.time.slice(11,19) + ' UTC · ' + e.message, 'history', e.tip));
    } catch { rows = [row(offline, 'debug-disconnect')]; }
    finally { busy = false; events.fire(undefined); }
  }
  const timer = setInterval(refresh, 5000);
  context.subscriptions.push(events, {dispose:()=>clearInterval(timer)},
    vscode.window.registerTreeDataProvider('infraTriage', {
      onDidChangeTreeData:events.event, getTreeItem:x=>x, getChildren:()=>rows
    }),
    vscode.commands.registerCommand('infraTriage.ask', async () => {
      const question = await vscode.window.showInputBox({prompt:'Ask about CPU, memory, disk, or recent failures'});
      if (!question) return;
      try { vscode.window.showInformationMessage((await request({question:question.slice(0,400)})).answer); }
      catch { vscode.window.showWarningMessage(offline); }
    }),
    vscode.commands.registerCommand('infraTriage.details', async i => {
      const content = [i.title, i.tip, ...i.timeline.map(t=>t.join('  '))].join('\n\n');
      const doc = await vscode.workspace.openTextDocument({content, language:'plaintext'});
      await vscode.window.showTextDocument(doc, {preview:true});
    }));
  refresh();
}
module.exports = {activate};
