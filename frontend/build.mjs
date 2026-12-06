// Build: bundle React/TS with esbuild and compile Tailwind v4 via its compile() API
// (works without the separate @tailwindcss/cli package). Output -> backend/static.
import { build } from "esbuild";
import { compile } from "tailwindcss";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.join(here, "..", "backend", "static");
const require = createRequire(import.meta.url);
const twDir = path.dirname(require.resolve("tailwindcss/package.json"));

fs.rmSync(path.join(out, "assets"), { recursive: true, force: true });
fs.mkdirSync(path.join(out, "assets"), { recursive: true });

await build({
  entryPoints: [path.join(here, "src", "main.tsx")],
  bundle: true, minify: true, sourcemap: false, format: "esm", target: "es2022",
  jsx: "automatic", outfile: path.join(out, "assets", "app.js"),
  define: { "process.env.NODE_ENV": '"production"' }, logLevel: "warning",
});

// Tailwind: collect candidate class names from the sources, then generate only those utilities.
const files = [];
const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).forEach((e) =>
  e.isDirectory() ? walk(path.join(d, e.name)) : /\.(tsx?|html)$/.test(e.name) && files.push(path.join(d, e.name)));
walk(path.join(here, "src"));
const candidates = new Set();
// Split only on characters that can never appear inside a class name, so arbitrary values such as
// grid-cols-[minmax(0,3fr)_minmax(0,2fr)] survive intact.
for (const f of files) for (const t of fs.readFileSync(f, "utf8").split(/[\s"'`{}<>=;\\]+/)) if (t) candidates.add(t);

const input = fs.readFileSync(path.join(here, "src", "styles.css"), "utf8");
const compiler = await compile(input, {
  base: here,
  loadStylesheet: async (id) => {
    const file = path.join(twDir, id === "tailwindcss" ? "index.css" : id.replace(/^tailwindcss\//, ""));
    return { path: file, base: path.dirname(file), content: fs.readFileSync(file, "utf8") };
  },
});
fs.writeFileSync(path.join(out, "assets", "app.css"), compiler.build([...candidates]));
fs.copyFileSync(path.join(here, "src", "index.html"), path.join(out, "index.html"));
console.log("built ->", path.relative(process.cwd(), out));
