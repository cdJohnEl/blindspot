// Builds the API-free site into out/ and makes every path relative, so it works from any folder or subpath.
import { execSync } from "node:child_process";
import { readFileSync, readdirSync, renameSync, rmSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";

rmSync("out", { recursive: true, force: true });
execSync("npx next build", { stdio: "inherit", env: { ...process.env, STATIC_EXPORT: "1", NEXT_PUBLIC_API_URL: "" } });
// Some hosts reserve or hide paths that start with an underscore.
renameSync("out/_next", "out/assets");
const walk = (d) => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));
for (const f of walk("out").filter((f) => /\.(html|js|css|txt)$/.test(f))) {
  const s = readFileSync(f, "utf8");
  const t = s.replaceAll('"/_next/', '"./assets/').replaceAll('\\"/_next/', '\\"./assets/').replaceAll('="/icon.svg', '="./icon.svg').replaceAll('"/icon.svg', '"./icon.svg');
  if (t !== s) writeFileSync(f, t);
}
