#!/usr/bin/env node
// Repo-side shim: run a heavy command under Manraj's machine-wide lock when fleet-ops is installed,
// otherwise run it directly (CI runners elsewhere, other machines).
// Usage in package.json: "check": "node scripts/with-heavy-lock.mjs node scripts/check.mjs"
import { existsSync } from 'node:fs';
import { spawn } from 'node:child_process';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const cmd = process.argv.slice(2);
if (!cmd[0]) { console.error('usage: node scripts/with-heavy-lock.mjs <command> [args...]'); process.exit(2); }
const ops = process.env.FLEET_OPS || (process.env.USERPROFILE ? path.join(process.env.USERPROFILE, 'Documents', 'fleet-ops') : '');
const lock = ops ? path.join(ops, 'heavy-lock.mjs') : '';
if (process.env.FLEET_HEAVY_LOCK_HELD !== '1' && lock && existsSync(lock)) {
  const { withHeavyLock } = await import(pathToFileURL(lock).href);
  process.exit(await withHeavyLock(cmd));
} else {
  const child = spawnCmd(cmd, { stdio: 'inherit', env: { ...process.env, FLEET_HEAVY_LOCK_HELD: '1' } });
  child.on('error', e => { console.error('[heavy-lock] ' + e.message); process.exit(1); });
  child.on('exit', (code, signal) => process.exit(code ?? (signal ? 1 : 0)));
}

// Arguments reach the command verbatim: no shell, Node does the Windows quoting.
function spawnCmd(cmd, opts) {
  if (/^node(\.exe)?$/i.test(cmd[0])) return spawn(process.execPath, cmd.slice(1), opts);
  const batch = process.platform === 'win32' && findBatch(cmd[0]);
  if (!batch) return spawn(cmd[0], cmd.slice(1), opts);
  // Windows can only start .cmd/.bat files (npm, npx) through cmd.exe, so escape every character it treats as special.
  const line = [caret(batch), ...cmd.slice(1).map(batchArg)].join(' ');
  return spawn(process.env.ComSpec || 'cmd.exe', ['/d', '/s', '/c', `"${line}"`], { ...opts, windowsVerbatimArguments: true });
}
// Full path of the .cmd/.bat that Windows would run for this name, or undefined if it is an .exe/.com or not found.
function findBatch(name) {
  const dirs = /[\\/]/.test(name) ? [''] : ['', ...(process.env.PATH || '').split(path.delimiter)];
  const exts = /\.(com|exe|bat|cmd)$/i.test(name) ? [''] : ['.com', '.exe', '.bat', '.cmd'];
  const hit = dirs.flatMap(d => exts.map(e => path.resolve(d, name + e))).find(f => existsSync(f));
  return /\.(bat|cmd)$/i.test(hit) ? hit : undefined;
}
function caret(s) { return s.replace(/[()\][%!^"`<>&|;, *?]/g, '^$&'); }
// Backslashes before a quote are doubled for the program; carets go on twice because the batch file's %* is parsed again.
function batchArg(a) { return caret(caret('"' + a.replace(/(\\*)"/g, '$1$1\\"').replace(/(\\+)$/, '$1$1') + '"')); }
