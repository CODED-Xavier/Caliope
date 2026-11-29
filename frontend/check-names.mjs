// node check-names.mjs : names used but never declared (the build does not catch them; the screen goes blank).
// Uses the parser Vite's React plugin already installs.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const babel = require("@babel/core");
const traverse = require("@babel/traverse").default;
const KNOWN = new Set(Object.getOwnPropertyNames(globalThis).concat(("window document localStorage sessionStorage navigator " +
  "location history alert confirm requestAnimationFrame cancelAnimationFrame ResizeObserver MutationObserver IntersectionObserver " +
  "Audio Image FileReader File Node NodeFilter Element HTMLElement CSS getComputedStyle matchMedia speechSynthesis " +
  "SpeechSynthesisUtterance DOMParser WeakRef").split(" ")));

const files = [];
const walk = (dir) => readdirSync(dir).forEach((n) => {
  const p = join(dir, n);
  if (statSync(p).isDirectory()) walk(p); else if (/\.jsx?$/.test(n)) files.push(p);
});
walk("src");

let bad = 0;
for (const file of files) {
  const ast = babel.parseSync(readFileSync(file, "utf8"), { filename: file, babelrc: false, configFile: false, parserOpts: { plugins: ["jsx"] } });
  traverse(ast, {
    ReferencedIdentifier(path) {
      const { name } = path.node;
      if (path.isJSXIdentifier() && /^[a-z]/.test(name)) return;
      if (path.parentPath.isJSXMemberExpression() && path.key === "property") return;
      if (!path.scope.hasBinding(name) && !KNOWN.has(name)) { console.log(`${file}:${path.node.loc.start.line} ${name}`); bad++; }
    },
  });
}
console.log(bad ? `${bad} undeclared names` : "no undeclared names");
process.exit(bad ? 1 : 0);
