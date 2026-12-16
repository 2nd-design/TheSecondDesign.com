// Encrypts the rendered BTB attendance body so only the encrypted file is committed.
// Two locks: BTB_PASSWORD opens the page (no student names); BTB_NAMES_PASSWORD opens the student table and the unmatched-names list.
// Usage: start `BTB_RENDER=1 npx astro dev --port 4330`, then `BTB_PASSWORD=... BTB_NAMES_PASSWORD=... node scripts/btb-encrypt.mjs http://localhost:4330`
import { pbkdf2Sync, randomBytes, createCipheriv } from 'node:crypto';
import { writeFileSync, mkdirSync } from 'node:fs';

const pw = process.env.BTB_PASSWORD;
const pw2 = process.env.BTB_NAMES_PASSWORD;
if (!pw || !pw2) throw new Error('Set BTB_PASSWORD and BTB_NAMES_PASSWORD');
if (pw === pw2) throw new Error('The two passwords must differ');
const base = process.argv[2] || 'http://localhost:4323';
const res = await fetch(`${base}/real-world-ready/beyond-the-blueprint-attendance`);
const html = await res.text();
const mark = (id) => { const m = new RegExp(`<span id="${id}"[^>]*></span>`).exec(html); if (!m) throw new Error(`Marker ${id} not found: is the render dev server running?`); return m; };
const clean = (f) => f.replace(/ data-astro-source-(file|loc)="[^"]*"/g, '');
const [s1, e1, n1s, n1e, n2s, n2e] = ['btb-start', 'btb-end', 'btb-names-start', 'btb-names-end', 'btb-names2-start', 'btb-names2-end'].map(mark);
const slice = (a, b) => clean(html.slice(a.index + a[0].length, b.index));
const names1 = slice(n1s, n1e);
const names2 = slice(n2s, n2e);
const gate = `<section id="btb-names-slot" class="rounded-2xl bg-white/[0.04] border border-white/10 p-6 sm:p-8 max-w-md"><p class="text-xs font-bold uppercase tracking-widest text-violet-400 mb-3">Second password</p><h2 class="text-xl font-bold text-white">Student names are locked</h2><p class="mt-2 text-sm text-slate-400">Enter the second password to see the student table and the unmatched names.</p><form id="btb-names-form" class="mt-5 flex gap-2"><input id="btb-names-pw" type="password" autocomplete="off" required placeholder="Second password" class="flex-1 rounded-lg bg-white/[0.06] border border-white/10 px-3 py-2 text-white placeholder-slate-500" /><button type="submit" class="rounded-lg bg-violet-500 px-4 py-2 font-semibold text-white hover:bg-violet-400">Unlock names</button></form><p id="btb-names-err" class="hidden mt-3 text-sm text-red-300">That password did not work.</p></section>`;
// Main fragment: everything between btb-start and btb-end, with the two names ranges swapped for placeholders.
let main = clean(html.slice(s1.index + s1[0].length, n1s.index)) + gate + clean(html.slice(n1e.index + n1e[0].length, n2s.index)) + '<span id="btb-names2-slot" hidden></span>' + clean(html.slice(n2e.index + n2e[0].length, e1.index));
const namesFragment = names1 + '<!--btb-split-->' + names2;
for (const [label, f] of [['main', main], ['names', namesFragment]]) if (/<script/i.test(f)) throw new Error(`Unexpected script in ${label} fragment`);
if (!names1.includes('Every student')) throw new Error('Student table missing: is src/data/btb-students.json present?');

// Safety: no student or Meet name may appear in the main fragment.
import { readFileSync } from 'node:fs';
const data = JSON.parse(readFileSync('src/data/btb-students.json', 'utf8'));
const leaked = (data.students || []).map((s) => s.name).concat((data.unmatched || []).map((u) => u.name)).filter((n) => n && main.includes(n));
if (leaked.length) throw new Error(`Names leaked into the main fragment: ${leaked.slice(0, 3).join(', ')}`);

const iter = 600000;
function encrypt(password, fragment, file) {
  const salt = randomBytes(16), iv = randomBytes(12);
  const key = pbkdf2Sync(password, salt, iter, 32, 'sha256');
  const c = createCipheriv('aes-256-gcm', key, iv);
  const ct = Buffer.concat([Buffer.concat([c.update(fragment, 'utf8'), c.final()]), c.getAuthTag()]);
  mkdirSync('public/real-world-ready', { recursive: true });
  writeFileSync(`public/real-world-ready/${file}`, JSON.stringify({ v: 1, iter, salt: salt.toString('base64'), iv: iv.toString('base64'), ct: ct.toString('base64') }));
  console.log(`Encrypted ${fragment.length} chars to ${file}`);
}
encrypt(pw, main, 'btb-attendance.enc.json');
encrypt(pw2, namesFragment, 'btb-names.enc.json');
