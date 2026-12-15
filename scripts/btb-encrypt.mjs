// Encrypts the rendered BTB attendance body so only the encrypted file is committed.
// Usage: start `BTB_RENDER=1 npx astro dev --port 4330`, then `BTB_PASSWORD=... node scripts/btb-encrypt.mjs http://localhost:4330`
import { pbkdf2Sync, randomBytes, createCipheriv } from 'node:crypto';
import { writeFileSync, mkdirSync } from 'node:fs';

const pw = process.env.BTB_PASSWORD;
if (!pw) throw new Error('Set BTB_PASSWORD');
const base = process.argv[2] || 'http://localhost:4323';
const res = await fetch(`${base}/real-world-ready/beyond-the-blueprint-attendance`);
const html = await res.text();
const sm = /<span id="btb-start"[^>]*><\/span>/.exec(html);
const em = /<span id="btb-end"[^>]*><\/span>/.exec(html);
if (!sm || !em) throw new Error('Markers not found: is the render dev server running?');
let fragment = html.slice(sm.index + sm[0].length, em.index);
fragment = fragment.replace(/ data-astro-source-(file|loc)="[^"]*"/g, '');
if (/<script/i.test(fragment)) throw new Error('Unexpected script in fragment');
if (!fragment.includes('Every student')) throw new Error('Student table missing: is src/data/btb-students.json present?');

const iter = 600000;
const salt = randomBytes(16);
const iv = randomBytes(12);
const key = pbkdf2Sync(pw, salt, iter, 32, 'sha256');
const c = createCipheriv('aes-256-gcm', key, iv);
const enc = Buffer.concat([c.update(fragment, 'utf8'), c.final()]);
const ct = Buffer.concat([enc, c.getAuthTag()]);
mkdirSync('public/real-world-ready', { recursive: true });
writeFileSync('public/real-world-ready/btb-attendance.enc.json', JSON.stringify({ v: 1, iter, salt: salt.toString('base64'), iv: iv.toString('base64'), ct: ct.toString('base64') }));
console.log(`Encrypted ${fragment.length} chars`);
