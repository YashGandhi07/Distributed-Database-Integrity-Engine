// Draws what record.py kept, as a picture or as a GIF in which long waiting is shortened: node docs/assets/terminal.mjs
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import { open } from "./style.mjs";

const here = fileURLToPath(new URL(".", import.meta.url)) + "demo/", browser = await open();
const page = await browser.newPage({ viewport: { width: 1200, height: 560 }, deviceScaleFactor: 1.5 });
const colors = { 31: "#ff7b7c", 32: "#7ccf7e", 33: "#fbb315" }, escape = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
const html = s => escape(s.replace(/\r/g, "")).split(/\x1b\[/).map((p, i) => { const m = i && p.match(/^([\d;]*)m([^]*)/); if (!i) return p; if (!m) return p.replace(/^[\d;?]*[A-Za-z]/, ""); const c = colors[m[1].split(";").find(x => colors[x])]; return c ? `<span style="color:${c}">${m[2]}</span>` : m[2]; }).join("");
const prompt = c => `<span style="color:#7fb4f0">$</span> <b>${escape(c)}</b>`;
await page.setContent(`<style>body{margin:0;background:#191919}pre{margin:0;padding:20px 24px;color:#e6e6e6;font:14.5px/1.45 Menlo,Consolas,monospace;white-space:pre-wrap;word-break:break-word;width:1200px;box-sizing:border-box}i{color:#9c9c9c;font-style:normal}</style><pre id="t"></pre>`);
const draw = text => page.evaluate(x => { t.innerHTML = x; scrollTo(0, document.body.scrollHeight); }, text);
const load = f => JSON.parse(readFileSync(here + f));

await draw(load("tests.json").map(r => `${prompt(r.command)}\n${html(r.chunks.map(c => c[1]).join(""))}`).join("\n"));
await page.locator("#t").screenshot({ path: here + "tests.png" });

const frames = mkdtempSync(`${tmpdir()}/frames-`), list = [];
const frame = async (text, seconds) => { await draw(text); const f = `${frames}/${list.length}.png`; await page.screenshot({ path: f }); list.push(`file '${f}'\nduration ${seconds}`); };
let done = `<i># Three real Cassandra nodes. Ten values are damaged on one of them, then all keys are read.</i>\n`;
for (const r of load("propagation.json")) {
  for (let i = 0; i < r.command.length; i += 3) await frame(done + prompt(r.command.slice(0, i)) + "▋", 0.05);
  done += prompt(r.command) + "\n";
  for (let s = 0; s < r.seconds; s += 2) await frame(`${done}<i>${s} s</i>`, 0.12);
  done += html(r.chunks.map(c => c[1]).join("")) + `<i># took ${r.seconds} s, exit status ${r.status}</i>\n\n`;
  await frame(done, 4.5);
}
list.push(list.at(-1).split("\n")[0]);
writeFileSync(`${frames}/list.txt`, list.join("\n"));
execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", `${frames}/list.txt`, "-vf", "fps=10,scale=1200:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=48[p];[b][p]paletteuse=dither=none", here + "propagation.gif"]);
rmSync(frames, { recursive: true });
await browser.close();
