// Let Yarn choose a patched transitive version only for registry ranges that allow it.
const fs = require('node:fs');
const path = require('node:path');
const { createRequire } = require('node:module');
const [toolsDir, fixesPath] = process.argv.slice(2);
const fromTools = createRequire(path.resolve(toolsDir, 'package.json'));
const lockfile = fromTools('@yarnpkg/lockfile');
const semver = fromTools('semver');
const fixes = new Map(JSON.parse(fs.readFileSync(fixesPath, 'utf8'))
  .map(({ name, old, fixed }) => [name + '@' + old, fixed]));
const parsed = lockfile.parse(fs.readFileSync('yarn.lock', 'utf8'));
if (parsed.type !== 'success') throw new Error('Cannot refresh a conflicted Yarn Classic lockfile');
let refreshed = 0;
for (const [selector, entry] of Object.entries(parsed.object)) {
  const at = selector.indexOf('@', 1); // Skip the leading @ of a scoped package.
  if (at < 0) continue;
  const name = selector.slice(0, at);
  const range = selector.slice(at + 1);
  const fixed = fixes.get(name + '@' + entry.version);
  if (fixed && range && semver.satisfies(fixed, range)) {
    delete parsed.object[selector];
    console.error('Re-resolving ' + selector + ' (locked at ' + entry.version + ')');
    refreshed++;
  }
}
if (refreshed) fs.writeFileSync('yarn.lock', lockfile.stringify(parsed.object));
console.log(refreshed);
