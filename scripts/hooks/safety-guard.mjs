#!/usr/bin/env node
// Claude Code PreToolUse hook. Reads the hook JSON on stdin. Exit 2 = blocked, exit 0 = no objection.
// Blocks force/no-verify pushes, hard resets, secret files, deletes and writes outside the repo, and pipe-to-shell.
// shortcut: this reads command text, it does not run it. Aliases, script files and paths built at run time get past it.
// Use an OS sandbox when the agent itself is not trusted. Paths a recursive delete cannot resolve are blocked.
import { existsSync, readFileSync, realpathSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const WIN = process.platform === 'win32';
const REPO = real(path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..'));
const WRITE_ROOTS = [REPO, real(path.join(os.homedir(), '.t3', 'grokbot-briefs')), real(os.tmpdir())];

class Denied extends Error {}
const deny = reason => { throw new Denied(reason); };

// ---- Paths ----

// Follows links in the part of the path that exists, so a link inside the repo cannot lead outside it.
function real(p) {
  let head = path.resolve(p);
  const tail = [];
  while (!existsSync(head) && path.dirname(head) !== head) {
    tail.unshift(path.basename(head));
    head = path.dirname(head);
  }
  try { head = realpathSync.native(head); } catch { /* unreadable: keep the lexical path */ }
  return path.join(head, ...tail);
}
// Git Bash spells C:\x as /c/x.
function toNative(p) { return WIN ? p.replace(/^\/(?:cygdrive\/)?([a-z])(?=\/|$)/i, '$1:/') : p; }
function isInside(root, p) {
  const rel = path.relative(root, p);
  return rel !== '..' && !rel.startsWith('..' + path.sep) && !path.isAbsolute(rel);
}

const SAFE_ENV = /^\.env\.(example|sample|template|schema|defaults)$/; // the only readable .env.* files
const SECRET = /^(\.env(\..+)?|.*\.(pem|key)|id_rsa.*|id_ed25519.*|credentials\.json|\.npmrc|\.netrc|secrets\..+)$/;
function isSecret(p) {
  // Windows opens ".env.", ".env " and ".env::$DATA" as .env.
  const name = baseName(p).replace(/(?<=.):.*$/, '').replace(/[. ]+$/, '');
  return !SAFE_ENV.test(name) && SECRET.test(name);
}
function denySecret(p) { if (isSecret(p)) deny(`"${p}" is a secret file. Use .env.example for variable names.`); }
function baseName(p) { return (p.split(/[\\/]/).filter(Boolean).pop() ?? '').toLowerCase(); }

// Can this file pattern match a SECRET name? `quoted` patterns reach only programs that expand them on their own
// (`loose`: PowerShell, find). There * also matches a leading dot.
// Broad patterns such as *.json, s* or *test* are normal work, so most rules ask for some characters that fit exactly.
function globHitsSecret(pattern, loose, quoted) {
  const name = baseName(pattern);
  const tokens = globTokens(name);
  const dot = name.startsWith('.');
  if (dot || loose) {
    const need = !dot ? 3 : quoted ? 2 : 0;
    if (['.env', '.npmrc', '.netrc'].some(f => consume(tokens, f).at(-1) >= need)) return true;
    const suffixes = consume(tokens, '.env.').flatMap((fit, i) => fit >= need ? [tokens.slice(i)] : []);
    if (suffixes.some(rest => !SAFE_ENV.test('.env.' + rest.map(t => t.char ?? '*').join('')))) return true;
    if (loose && /^\*+\.(local|test|dev\w*|prod\w*|staging)$/.test(name)) return true;
  }
  if (['id_rsa', 'id_ed25519', 'secrets.'].some(prefix => Math.max(...consume(tokens, prefix)) > 2)) return true;
  const literal = name.replace(/\[[^\]]*\]/g, '').replace(/\W/g, '');
  const usual = ['credentials.json', 'secrets.json', 'secrets.toml', 'secrets.yaml', 'secrets.yml'];
  if (!name.startsWith('*') && literal.length > 2 && usual.some(f => consume(tokens, f).at(-1) >= 0)) return true;
  if (Math.max(...consume(tokens, 'credentials')) > 2 && consume(tokens, 'credentials.json').at(-1) >= 0) return true;
  const ext = name.includes('.') ? name.split('.').pop() : '';
  if (/[a-z]/.test(ext) && ['pem', 'key'].some(e => consume(globTokens(ext), e).at(-1) >= 0)) return true;
  return ['mep.', 'yek.'].some(ending => Math.max(...consume(tokens.toReversed(), ending)) > 2); // *pem, a?pem
}
// One token per matched character, or a star. `char` is set for a literal, `exact` for a literal or a short list [ab].
function globTokens(glob) {
  return [...glob.matchAll(/\[([!^]?)(\]?[^\]]*)\]|[^]/g)].map(([c, not, set]) => {
    if (c === '*') return { star: true };
    if (c === '?') return { test: () => true, exact: 0 };
    if (set === undefined) return { test: x => x === c, exact: 1, char: c };
    try {
      const re = new RegExp(`[${not && '^'}${set.replace(/[\\\]^[]/g, '\\$&')}]`);
      return { test: x => re.test(x), exact: not || set.includes('-') ? 0 : 1 };
    } catch { return { test: () => true, exact: 0 }; }
  });
}
// Feeds `text` through the pattern. Entry i is -1 if the pattern cannot be at token i afterwards,
// otherwise the most characters of `text` that exact tokens matched on the way. The last entry means a full match.
function consume(tokens, text) {
  const skipStars = fit => { tokens.forEach((t, i) => { if (t.star) fit[i + 1] = Math.max(fit[i + 1], fit[i]); }); return fit; };
  const none = () => Array(tokens.length + 1).fill(-1);
  let fit = none();
  fit[0] = 0;
  skipStars(fit);
  for (const x of text) {
    const next = none();
    tokens.forEach((t, i) => {
      if (fit[i] < 0) return;
      if (t.star) next[i] = Math.max(next[i], fit[i]);
      else if (t.test(x)) next[i + 1] = Math.max(next[i + 1], fit[i] + t.exact);
    });
    fit = skipStars(next);
  }
  return fit;
}
// a{b,c} -> ab ac. A range such as {a..z} becomes a wildcard.
function expandBraces(word) {
  const done = [], todo = [word.replace(/\{\w+\.\.\w+\}/g, '*')];
  while (todo.length) {
    if (done.length + todo.length > 1000) deny('This brace expansion is too large to check.');
    const w = todo.pop();
    const m = /^([^]*)\{([^{}]*,[^{}]*)\}([^]*)$/.exec(w);
    if (m) todo.push(...m[2].split(',').map(part => m[1] + part + m[3]));
    else done.push(w);
  }
  return done;
}
function denySecretWord({ v, glob }, ps, loose) {
  const isPattern = glob || loose;
  // Bash drops an unquoted backslash, so .e\nv is .env. The word also stays as is, for C:\dir\.env.
  for (const word of ps ? [v] : [v, v.replace(/\\/g, '')]) {
    const plain = word.replace(/\[[^\]]*\[:\w+:\][^\]]*\]/g, '?').replace(/\[([^\]!^])\]/g, '$1'); // [e] is e
    for (const p of (isPattern ? expandBraces(plain) : [word]).flatMap(fileParts)) {
      if (isSecret(p)) deny(`"${v}" is a secret file. Use .env.example for variable names.`);
      if (isPattern && /[*?[]/.test(p) && globHitsSecret(p, loose, !glob)) deny(`"${v}" can match a secret file. Name the files you need.`);
    }
  }
}
// The parts of a word that may be a file: --file=.env, HEAD:.env, @.env, -F.env
function fileParts(word) {
  if (/\s/.test(word)) return [word];
  const attached = /^-\w[^\\/]*$/.test(word) ? [...word].map((_, i) => word.slice(i)).slice(2) : [];
  return [word, ...word.split(/[=:,@]/), ...attached];
}

// ---- Shell text ----

// Splits shell text into operators ({ op }) and words ({ v, redirect, glob, nested }).
// `glob` marks an unquoted pattern, `nested` holds the $(...) and `...` bodies.
function lex(text, ps) {
  const items = [];
  let word = null, redirect = false, glob = false, nested = [];
  const add = s => { word = (word ?? '') + s; };
  const flush = () => {
    if (word === null) return;
    items.push({ v: word, redirect, glob, nested });
    word = null; redirect = false; glob = false; nested = [];
  };
  const op = o => { flush(); redirect = false; items.push({ op: o }); };
  const substitution = i => { // text[i] is the "(" of "$("; returns the index of its ")"
    let depth = 0, j = i;
    for (; j < text.length; j++) {
      if (text[j] === '(') depth++;
      else if (text[j] === ')' && --depth === 0) break;
    }
    nested.push(text.slice(i + 1, j));
    add('$()');
    return j;
  };
  const backticks = i => {
    const end = text.indexOf('`', i + 1);
    const j = end < 0 ? text.length : end;
    nested.push(text.slice(i + 1, j));
    add('$()');
    return j;
  };
  const escape = ps ? '`' : '\\';
  for (let i = 0; i < text.length; i++) {
    const c = text[i], next = text[i + 1];
    if (c === "'") {
      const end = text.indexOf("'", i + 1);
      const j = end < 0 ? text.length : end;
      add(text.slice(i + 1, j));
      i = j;
    } else if (c === '"') {
      add('');
      for (i++; i < text.length && text[i] !== '"'; i++) {
        if (text[i] === escape && (ps || /["$`\\\n]/.test(text[i + 1]))) add(text[++i] ?? '');
        else if (text[i] === '$' && text[i + 1] === '(') i = substitution(i + 1);
        else if (text[i] === '`') i = backticks(i);
        else add(text[i]);
      }
    } else if (c === escape) {
      if (next === '\r' && text[i + 2] === '\n') i += 2;
      else if (next === '\n') i++;
      // Bash would drop this backslash. Keeping it lets an unquoted C:\dir still read as a path.
      else if (!ps && /[\w.\\]/.test(next ?? '')) { add('\\'); if (next === '\\') i++; }
      else { add(next ?? ''); i++; }
    } else if (c === '`') i = backticks(i);
    else if (c === '$' && next === '(') i = substitution(i + 1);
    else if (c === '#' && word === null) { while (i + 1 < text.length && text[i + 1] !== '\n') i++; }
    else if ((c === '<' || c === '>') && next === '(') { op('('); i++; }
    else if (c === '<' || c === '>' || (c === '&' && next === '>')) {
      if (/^\d$/.test(word ?? '')) word = null; // the 2 in 2>file
      flush();
      while (/[<>&|]/.test(text[i + 1] ?? '')) i++;
      redirect = true;
    } else if (c === '\n') op(';');
    else if (/\s/.test(c)) flush();
    else if ((c === '|' || c === '&') && next === c) { op(c + c); i++; }
    else if (c === '|') { op('|'); if (next === '&') i++; }
    else if (c === '&' || c === ';') op(';');
    else if (c === '(' || c === ')') op(c);
    else if (ps && (c === '{' || c === '}')) op(c);
    else if (ps && c === ',') flush();
    else { add(c); glob ||= /[*?[{]/.test(c); }
  }
  flush();
  return items;
}

// Takes heredoc bodies out of the command, so file content and commit messages are not read as commands.
function splitHeredocs(text) {
  const bodies = [];
  const re = /^(.*(?<!<)<<-?[ \t]*(['"\\]?)(\w+)['"]?.*)\r?\n([\s\S]*?)^[ \t]*\3[ \t]*\r?$/m;
  for (let m; (m = re.exec(text));) {
    bodies.push({ line: m[1], body: m[4], expands: !m[2] });
    const line = m[1].replace(/(?<!<)<<-?[ \t]*['"\\]?\w+['"]?(?!.*(?<!<)<<)/, '');
    text = text.slice(0, m.index) + line + text.slice(m.index + m[0].length);
  }
  return { text, bodies };
}

const SHELL = /^(ba|z|da|k)?sh$/;
const POWERSHELL = /^(powershell|pwsh)$/;
const EVAL = /^(eval|iex|invoke-expression|source|\.)$/;
const CODE = /^(python[\d.]*|py|node|deno|bun|perl|ruby|php)$/;
const DELETE = /^(rm|rmdir|rd|del|erase|ri|remove-item)$/;
const DOWNLOAD = /^(curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)$/;
const WRAPPER = /^(sudo|env|command|builtin|exec|nohup|time|timeout|nice|xargs|busybox|winpty|start|then|do|else|elif|if|while|until|foreach-object|function|coproc|%|!|\{|[-$].*|\w+=.*)$/i;
// Words that leave the exit status of the command after them unchanged.
const KEYWORD = /^(then|do|else|elif|if|while|until|time|command|builtin|\{)$/;
const REPEAT = /^(for|while|until|select|foreach|foreach-object|%|function)$/i;
const CHANGE_DIR = /^(cd|chdir|pushd|popd|sl|set-location|push-location|pop-location)$/;
const FETCH_AND_RUN = /(?:^|[\s;|&(])(?:iex|invoke-expression|eval|source|(?:ba|z|da|k)?sh)\b[^;|\n]*?[(`]\s*(?:(?:curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)\b|.*downloadstring)/i;

function commandName(word) { return word.split(/[\\/]/).pop().toLowerCase().replace(/\.(exe|cmd|com|bat)$/, ''); }

// Command name pattern -> check(args, ctx, name). The first match wins.
const CHECKS = [
  [/^git$/, checkGit],
  [DELETE, checkDelete],
  [/^find$/, checkFind],
  [CHANGE_DIR, changeDir],
  [/^(format|diskpart|shutdown)$/, (args, ctx, name) => deny(`"${name}" is a system command.`)],
  [SHELL, (args, ctx) => {
    noPipedDownload(ctx);
    const flag = args.findIndex(a => /^-[a-z]*c[a-z]*$/.test(a)); // -c, -lc, -ce
    if (flag >= 0) args.slice(flag + 1).forEach(a => checkShell(a, { ...ctx, ps: false })); // options may come first
  }],
  [POWERSHELL, (args, ctx) => {
    noPipedDownload(ctx);
    const flag = args.findIndex(a => /^[-/]c(o(m(m(a(nd?)?)?)?)?)?$/i.test(a));
    const options = flag < 0 ? args : args.slice(0, flag); // after -Command, -Force is not -File
    if (options.some(a => /^[-/]f(ile?|i)?$/i.test(a))) return;
    if (options.some(a => /^[-/]e(c|n\w*)?$/i.test(a))) deny('An encoded PowerShell command cannot be checked. Write it as plain text.');
    checkShell(args.slice(flag + 1).join(' '), { ...ctx, ps: true });
  }],
  [/^cmd$/, (args, ctx) => {
    noPipedDownload(ctx);
    checkShell(args.filter(a => !/^\/{1,2}[a-z]$/i.test(a) || /^\/{1,2}[sq]$/i.test(a)).join(' '), { ...ctx, ps: true });
  }],
  [EVAL, (args, ctx) => { noPipedDownload(ctx); ctx.moved = union(ctx.dirs, checkShell(args.join(' '), ctx).dirs); }],
  [/^trap$/, (args, ctx) => args.forEach(a => checkShell(a, { ...ctx, dirs: union(ctx.dirs, [null]) }))],
  [CODE, (args, ctx) => {
    const stdin = args.indexOf('-');
    const before = stdin < 0 ? args : args.slice(0, stdin);
    const hasProgram = before.some(a => /^-[cemp]|^--(eval|print)|\.\w+$/.test(a)) || (stdin < 0 && before.some(a => !a.startsWith('-')));
    if (!hasProgram) noPipedDownload(ctx);
  }],
];

function noPipedDownload(ctx) {
  if (ctx.download) deny('Piping a download into an interpreter runs unreviewed code. Save it to a file and read it first.');
}

const union = (...sets) => [...new Set(sets.flat())];

// Checks every command in the text. ctx.dirs lists every folder the shell may be in, with null for "unknown".
// A cd can fail or be skipped, so each command yields the folders after success and after failure.
// && continues from the first, || from the second, and anything else from both.
// Returns the folders the shell may end in, and whether the text downloads something.
function checkShell(source, outer) {
  const { text, bodies } = splitHeredocs(source.replace(/@(['"])\r?\n[\s\S]*?\r?\n\1@/g, "''"));
  if (FETCH_AND_RUN.test(text)) noPipedDownload({ download: true });
  // Variables set in the command do not have the value this process's environment gives them.
  const assigned = [...text.matchAll(/(?:^|[\s;&|($])(\w+)\s*=/g)].map(m => m[1].toLowerCase());
  const ctx = { ...outer, assigned: union(outer.assigned ?? [], assigned), movers: [...(outer.movers ?? [])], download: false };
  const items = lex(text, ctx.ps);
  const lastMove = items.findLastIndex(({ v }) => v !== undefined && (CHANGE_DIR.test(commandName(v)) || EVAL.test(commandName(v))));
  // Bash runs ( ) in a subshell. PowerShell does not, and the ) of a case pattern closes nothing.
  const parensLeak = ctx.ps || items.some(({ v }) => v === 'case');
  const newList = dirs => ({ dirs, via: ';', skipped: [], piped: false, result: null });
  let list = newList(ctx.dirs), words = [], seen = ctx.dirs, downloaded = false;
  const stack = [];

  const setResult = (ok, fail) => { list.result = { ok: union(list.result?.ok ?? [], ok), fail: union(list.result?.fail ?? [], fail) }; };
  const endSegment = () => {
    if (!words.length) return;
    let fetched = false;
    for (const inner of words.flatMap(w => w.nested)) {
      const result = checkShell(inner, { ...ctx, dirs: list.dirs });
      if (ctx.ps) list.dirs = union(list.dirs, result.dirs);
      fetched ||= result.downloaded;
    }
    Object.assign(ctx, { dirs: list.dirs, moved: null, exact: false });
    checkSegment(words, ctx);
    ctx.download ||= fetched;
    downloaded ||= ctx.download;
    const both = union(list.dirs, ctx.moved ?? []);
    setResult(ctx.moved && ctx.exact ? ctx.moved : both, ctx.exact ? list.dirs : both);
  };
  const endCommand = op => {
    let { ok, fail } = list.result ?? { ok: list.dirs, fail: list.dirs };
    if (list.piped || op === '|') ok = fail = union(list.dirs, ok, fail);
    if (op !== '|') {
      if (list.via === '&&') fail = union(fail, list.skipped);
      if (list.via === '||') ok = union(ok, list.skipped);
      list.skipped = op === '&&' ? fail : op === '||' ? ok : [];
      list.via = op;
    }
    list.dirs = op === '&&' ? ok : op === '||' ? fail : union(ok, fail);
    list.piped = op === '|';
    list.result = null;
    seen = union(seen, list.dirs);
  };

  items.forEach((item, i) => {
    const { op, v } = item;
    // A loop or function body can run again from wherever its own cd left the shell.
    const definesFunction = op === ')' && items[i - 1]?.op === '(';
    if (i < lastMove && (definesFunction || (REPEAT.test(v) && words.every(w => KEYWORD.test(w.v))))) {
      list.dirs = union(list.dirs, [null]);
      const name = definesFunction ? items[i - 2]?.v : /^function$/i.test(v) && items[i + 1]?.v;
      if (name) ctx.movers.push(name);
      if (definesFunction && stack.length) stack.at(-1).dirs = union(stack.at(-1).dirs, [null]);
    }
    if (!op) { words.push(item); return; }
    const closesGroup = /^(\}|\)|done|fi|esac)$/.test(words[0]?.v ?? items[i - 1]?.op);
    endSegment();
    const empty = !words.length && !list.result;
    words = [];
    if (op === '(') {
      stack.push(list);
      list = newList(list.dirs);
    } else if (op === ')' && stack.length) {
      endCommand(';');
      const inner = list.dirs;
      list = stack.pop();
      if (parensLeak) list.dirs = union(list.dirs, inner);
      setResult(list.dirs, list.dirs);
    } else if (op === '|') {
      endCommand('|');
      if (closesGroup) ctx.download = downloaded; // { curl x; } | sh
    } else if (!empty || op === '&&' || op === '||') { // a newline may follow && or |
      endCommand(/^[&|]{2}$/.test(op) ? op : ';');
      if (!/[{})]/.test(op)) ctx.download = false;
    }
  });
  endSegment();
  endCommand(';');
  for (const { line, body, expands } of bodies) {
    const names = line.split(/[\s|;&]+/).map(commandName);
    const ps = names.some(n => POWERSHELL.test(n));
    if (ps || names.some(n => SHELL.test(n))) checkShell(body, { ...ctx, dirs: seen, ps });
    else if (names.some(n => CODE.test(n))) checkCode(body);
    else if (expands) checkShell(`: "${body.replace(/"/g, '')}"`, { ...ctx, dirs: seen, ps: false });
  }
  return { dirs: union(list.dirs, ...stack.map(l => l.dirs)), downloaded };
}

function checkSegment(words, ctx) {
  const argWords = words.filter(w => !w.redirect);
  const messages = gitMessages(argWords);
  const loose = ctx.ps || argWords.some(w => commandName(w.v) === 'find');
  for (const w of words) if (!messages.has(w)) denySecretWord(w, ctx.ps, loose);
  const args = argWords.map(w => w.v);
  if (!args.length) return;
  if (args.some(a => CODE.test(commandName(a)))) argWords.filter(w => !messages.has(w)).forEach(w => checkCode(w.v));
  const first = args.findIndex(a => !KEYWORD.test(a));
  if (/^(env|sudo)$/.test(commandName(args[first] ?? '')) && args.some(a => /^(-C|-D|--chdir)/.test(a))) ctx.dirs = [null];
  // After a wrapper such as sudo or xargs, the real command can be any later word.
  const starts = WRAPPER.test(args[0]) || WRAPPER.test(commandName(args[0])) ? [...args.keys()] : [0];
  for (const i of starts) {
    const name = commandName(args[i]);
    if (ctx.movers.includes(args[i])) ctx.moved = union(ctx.moved ?? [], ctx.dirs, [null]);
    const found = CHECKS.find(([pattern]) => pattern.test(name));
    if (!found) continue;
    if (i === first && CHANGE_DIR.test(name)) ctx.exact = true; // its exit status says whether the folder changed
    found[1](args.slice(i + 1), ctx, name);
  }
  if (args.some(a => DOWNLOAD.test(commandName(a)) || /downloadstring/i.test(a))) ctx.download = true;
}

// Options that take a value, per git command. `value` and `long` use the next word, `attached` only the rest of its own.
const GIT_OPTIONS = {
  commit: {
    value: 'mFcCtU', attached: 'Su',
    long: ['message', 'file', 'author', 'date', 'reedit-message', 'reuse-message', 'fixup', 'squash', 'trailer', 'template',
      'cleanup', 'unified', 'inter-hunk-context', 'pathspec-from-file'],
  },
  tag: {
    value: 'mFu', attached: 'n',
    long: ['message', 'file', 'trailer', 'cleanup', 'local-user', 'contains', 'no-contains', 'merged', 'no-merged', 'sort',
      'points-at', 'format'],
  },
  merge: { value: 'msXF', attached: 'S', long: ['message', 'cleanup', 'strategy', 'strategy-option', 'file', 'into-name'] },
  'cherry-pick': { value: 'mX', attached: 'S', long: ['mainline', 'strategy', 'strategy-option', 'cleanup', 'empty'] },
  push: { value: 'o', attached: '', long: ['push-option', 'repo', 'receive-pack', 'exec', 'recurse-submodules'] },
  reset: { value: 'U', attached: '', long: ['unified', 'inter-hunk-context', 'pathspec-from-file'] },
  notes: { value: 'mFcC', attached: '', long: ['message', 'file', 'reedit-message', 'reuse-message', 'ref'] },
  stash: { value: 'mU', attached: '', long: ['message', 'unified', 'inter-hunk-context', 'pathspec-from-file'] },
  am: {
    value: 'pC', attached: 'S',
    long: ['directory', 'exclude', 'include', 'whitespace', 'patch-format', 'empty', 'quoted-cr'],
  },
};
const GIT_GLOBAL_VALUE = /^(-C|-c|--git-dir|--work-tree|--namespace|--config-env|--attr-source)$/;

// Splits the words after `git`. Each option has its name without dashes and `holder`, the word its value is in.
function parseGit(words) {
  const settings = [], options = [], operands = [];
  let i = 0;
  for (; words[i]?.v.startsWith('-'); i++) {
    if (GIT_GLOBAL_VALUE.test(words[i].v)) i++;
    settings.push(words[i]?.v.replace(/^--config-env=/, '') ?? '');
  }
  const command = words[i]?.v;
  const { value, attached, long } = Object.hasOwn(GIT_OPTIONS, command ?? '') ? GIT_OPTIONS[command] : { value: '', attached: '', long: [] };
  for (i++; i < words.length; i++) {
    const word = words[i], { v } = word;
    if (v === '--') {
      operands.push(...words.slice(i + 1).map(w => w.v));
      break;
    }
    if (v.startsWith('--')) {
      const [given] = v.slice(2).split('=');
      const known = long.find(l => l === given) ?? long.find(l => l.startsWith(given)); // git accepts a unique prefix
      options.push({ name: known ?? given, holder: v.includes('=') ? word : known && words[++i] });
    } else if (/^-./.test(v)) {
      for (let k = 1; k < v.length; k++) {
        const takesValue = value.includes(v[k]);
        options.push({ name: v[k], holder: takesValue ? (k + 1 < v.length ? word : words[++i]) : undefined });
        if (takesValue || attached.includes(v[k])) break;
      }
    } else operands.push(v);
  }
  return { settings, command, options, operands };
}

// The words that are literal message text of a git command. Substitutions inside them are still checked.
function gitMessages(words) {
  const start = words.findIndex(w => !WRAPPER.test(w.v));
  if (start < 0 || commandName(words[start].v) !== 'git') return new Set();
  const { command, options } = parseGit(words.slice(start + 1));
  if (!/^(commit|tag|merge|notes|stash)$/.test(command)) return new Set();
  return new Set(options.filter(o => /^(m|message|trailer)$/.test(o.name)).map(o => o.holder));
}

// In program text only a quoted path counts, so secrets.token_hex() and event.key stay usable.
function checkCode(code) {
  for (const m of code.matchAll(/(?<=['"`/\\])[\w.-]+(?=['"`])/g)) denySecret(m[0]);
}

function checkGit(args) {
  const { settings, command, options, operands } = parseGit(args.map(v => ({ v })));
  if (settings.some(s => /^core\.hookspath(=|$)/i.test(s))) deny('Overriding core.hooksPath skips the local gate.');
  const has = pattern => options.some(o => pattern.test(o.name));
  // --mirror overwrites every remote branch. Shortened names such as --no-veri work in git too.
  if (command === 'push' && (has(/^(f|force|force-w.*|m.*)$/) || operands.some(r => r.startsWith('+')))) {
    deny('Force push rewrites shared history. Push normally, or ask Manraj.');
  }
  if (has(/^no-veri/) || (/^(commit|am)$/.test(command) && has(/^n$/))) {
    deny(command === 'push' ? '--no-verify skips the local gate. Fix the gate failure instead.'
      : '--no-verify skips the git hooks. Fix the hook failure instead.');
  }
  if (command === 'reset' && has(/^h(a.*)?$/)) {
    deny('git reset --hard destroys uncommitted work. Use git stash or git restore <file>.');
  }
}

// Absolute path of a shell word seen from `dir`, or null when it depends on something this guard cannot know.
function resolveWord(word, dir, ctx) {
  let known = true;
  const variable = (whole, a, b, c, d) => {
    const name = a ?? b ?? c ?? d;
    const value = /^home$/i.test(name) ? os.homedir() : /^pwd$/i.test(name) ? dir : process.env[name];
    if (!value || /^oldpwd$/i.test(name) || ctx.assigned.includes(name.toLowerCase())) known = false;
    return value || whole;
  };
  const p = word.replace(/^~(?=$|[\\/])/, () => os.homedir())
    .replace(/\$\{(?:env:)?(\w+)\}|\$env:(\w+)|\$(\w+)|%(\w+)%/gi, variable);
  if (!known || /^~|[$`{]/.test(p)) return null;
  const native = toNative(p);
  if (!path.isAbsolute(native) && !dir) return null;
  return path.resolve(dir ?? REPO, native);
}
const resolveAll = (word, ctx) => union(ctx.dirs.map(dir => resolveWord(word, dir, ctx)));

function checkDelete(args, ctx, name) {
  const slashFlags = /^(rmdir|rd|del|erase)$/.test(name);
  const targets = [];
  let recursive = false, options = true;
  for (const a of args) {
    if (options && a === '--') options = false;
    else if (options && slashFlags && /^(\/{1,2}[a-z](:[\w-]+)?)+$/i.test(a)) recursive ||= /\/s/i.test(a);
    else if (options && a.startsWith('-') && a !== '-') {
      recursive ||= /^--?r/i.test(a) || /^-[rfdiv]*r[rfdiv]*$/i.test(a);
      const value = /^-(?:literal)?path:(.+)/i.exec(a);
      if (value) targets.push(value[1]);
    } else targets.push(a);
  }
  if (!recursive) return;
  if (!targets.length) deny('Recursive delete without a readable target. Name the folder inside the repo.');
  for (const target of targets) {
    for (const p of resolveAll(target, ctx)) {
      if (p === null) deny(`Recursive delete of "${target}" cannot be checked. Use a literal absolute path inside the repo.`);
      const full = real(p);
      if (full === REPO || !isInside(REPO, full)) {
        deny(`Recursive delete of "${target}" is not limited to a path inside the repo. After a cd, join with && or use an absolute path.`);
      }
    }
  }
}

function checkFind(args, ctx) {
  const deletes = args.includes('-delete')
    || args.some((a, i) => /^-(exec|ok)/.test(args[i - 1] ?? '') && DELETE.test(commandName(a)));
  if (!deletes) return;
  let from = 0;
  while (/^-([HLP]+|O\d|D|-)$/.test(args[from])) from += args[from] === '-D' ? 2 : 1; // options before the start folders
  const starts = args.slice(from, args.findIndex((a, i) => i >= from && /^[-(!]/.test(a)));
  // Unlike rm, a find that starts at the repo root is normal (find . -name '*.pyc' -delete).
  for (const start of starts.length ? starts : ['.']) {
    if (resolveAll(start, ctx).some(p => p === null || !isInside(REPO, real(p)))) deny(`find would delete under "${start}", which is not inside the repo.`);
  }
}

function changeDir(args, ctx, name) {
  // PowerShell options take values, so every plain word may be the target.
  const targets = args.filter(a => !/^(-.+|\/d)$/i.test(a));
  const unknown = /^pop/.test(name) || targets.some(t => /^(-|\+\d+)$/.test(t))
    || ((ctx.assigned.includes('cdpath') || process.env.CDPATH) && targets.some(t => !path.isAbsolute(toNative(t))));
  const found = unknown ? [null] : (targets.length ? targets : ['~']).flatMap(t => resolveAll(t, ctx));
  // `cd ..` leaves a linked folder by its name, while `rm ../x` leaves it by its real location.
  ctx.moved = union(ctx.moved ?? [], found.flatMap(p => p === null ? [null] : [p, real(p)]));
}

// ---- Entry point ----

const PS_WORDS = /\b(remove-item|invoke-\w+|set-location|iwr|irm|iex|rd|rmdir|del|erase)\b/i;

function check({ tool_name: tool, tool_input: input, cwd }) {
  if (typeof tool !== 'string') deny('Hook input has no tool_name.');
  const base = cwd || process.cwd();
  if (tool === 'Bash' || tool === 'PowerShell') {
    const command = input?.command;
    if (typeof command !== 'string') deny('Hook input has no command.');
    if (tool === 'Bash') checkShell(command, { dirs: [base], ps: false });
    // Windows commands sent through Bash are also read with Windows quoting, where C:\dir\ ends in a plain backslash.
    if (tool === 'PowerShell' || PS_WORDS.test(command)) checkShell(command, { dirs: [base], ps: true });
  } else if (/^(Read|Edit|Write|MultiEdit|NotebookEdit)$/.test(tool)) {
    const file = input?.file_path ?? input?.notebook_path;
    if (typeof file !== 'string') deny('Hook input has no file path.');
    const full = real(path.resolve(base, toNative(file.replace(/^~(?=[\\/])/, () => os.homedir()))));
    denySecret(file);
    denySecret(full);
    if (tool !== 'Read' && !WRITE_ROOTS.some(root => isInside(root, full))) {
      deny(`"${file}" is outside the repo. Writes are limited to the repo, ~/.t3/grokbot-briefs and the temp folder.`);
    }
  }
}

try {
  check(JSON.parse(readFileSync(0, 'utf8').replace(/^\uFEFF/, '')));
} catch (e) {
  // Unreadable input and bugs in this file block too: a guard that fails open is no guard.
  const reason = `[safety-guard] ${e instanceof Denied ? e.message : `could not check this call: ${e.message}`}`;
  console.log(JSON.stringify({
    hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: reason },
  }));
  console.error(reason); // Claude Code shows stderr to the model on exit 2
  process.exitCode = 2;
}
