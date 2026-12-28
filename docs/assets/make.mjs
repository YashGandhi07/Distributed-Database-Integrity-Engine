// Draws every diagram and chart again from evidence/ and the .mmd files: npm install --no-save playwright mermaid && node docs/assets/make.mjs
import { readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { bars, blue, card, gray, green, ink, open, orange, red, soft } from "./style.mjs";

const here = fileURLToPath(new URL(".", import.meta.url)), evidence = here + "../../evidence/", read = f => JSON.parse(readFileSync(evidence + f));
const browser = await open(), median = v => v.sort((a, b) => a - b)[v.length >> 1];

await card(browser, here + "diagrams/cluster.png", { title: "Test setup", sub: "The toolkit judges any Cassandra build from outside and shares no code with it.", mermaid: here + "diagrams/cluster.mmd" });
await card(browser, here + "diagrams/verification.png", { title: "What the patch adds to a read", sub: "The checksums were always written to CRC.db. Reads and compaction never looked at them.", mermaid: here + "diagrams/verification.mmd" });

// What happened to ten damaged values, from two recorded runs with the same seed
const runs = [["Original", "original-propagation-off-1"], ["Patched", "patched16-propagation-off-1"]].map(([n, f]) => [n, read(`runs/${f}.json`).result]);
const node = (x, y, name, bad) => `<rect x="${x}" y="${y}" width="150" height="104" rx="8" fill="#fff" stroke="${bad ? red : "#c2c2c2"}"/><text x="${x + 75}" y="${y + 24}" text-anchor="middle" font-size="15" font-weight="600">${name}</text>` +
  Array.from({ length: 10 }, (_, i) => `<circle cx="${x + 27 + i % 5 * 24}" cy="${y + 46 + (i > 4) * 22}" r="8" fill="${i < bad ? red : "#fff"}" stroke="${i < bad ? red : green}" stroke-width="2"/>`).join("") +
  `<text x="${x + 75}" y="${y + 95}" text-anchor="middle" font-size="13" fill="${soft}">${bad ? `${bad} of 10 damaged` : "all 10 right"}</text>`;
const lane = ([name, r], i) => {
  const y = 40 + i * 150, mid = r.reads.wrong ? [red, `${r.reads.wrong} wrong answers`, "and no error"] : [ink, "0 wrong answers", `${r.reads.failed.toLocaleString("en")} of 2,000 reads fail`];
  return `<text x="0" y="${y + 48}" font-size="19" font-weight="650" fill="${i ? blue : orange}">${name}</text><text x="0" y="${y + 70}" font-size="13" fill="${soft}">${i ? "checks CRC.db" : "ignores CRC.db"}</text>` +
    node(120, y, "node 1", r.faults.length) + `<path d="M290 ${y + 52}H510" stroke="${soft}" stroke-width="1.5" marker-end="url(#a)"/><text x="398" y="${y + 38}" text-anchor="middle" font-size="16" font-weight="650" fill="${mid[0]}">${mid[1]}</text><text x="398" y="${y + 74}" text-anchor="middle" font-size="14" fill="${soft}">${mid[2]}</text>` +
    r.disks.map((d, k) => node(530 + k * 200, y, `node ${d.node}`, d.corrupt_values)).join("");
};
await card(browser, here + "diagrams/propagation.png", {
  title: "One damaged replica, before and after the patch", sub: "Ten values are damaged on node 1. Then every key is read once from all three replicas, and the files are inspected.",
  body: `<svg viewBox="0 0 1126 300" width="1126"><defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill="${soft}"/></marker></defs>
    <g font-size="13" fill="${soft}"><text x="195" y="22" text-anchor="middle">damage</text><text x="398" y="22" text-anchor="middle">reads at ALL</text><text x="805" y="22" text-anchor="middle">on disk afterwards: ten values per replica</text></g>${runs.map(lane).join("")}</svg>`,
  source: "Each circle is one of the ten damaged values. Records: evidence/runs/original-propagation-off-1.json, patched16-propagation-off-1.json. In the original, read repair copies the damage." });

// Silent errors in the random faults of every platform, by build
const faults = { original: [0, 0], patched: [0, 0] };
for (const d of ["runs", "linux", "x86", "x86-6.0"]) for (const f of readdirSync(evidence + d).filter(f => f.includes("random-faults-off"))) {
  const r = read(`${d}/${f}`), t = faults[["c2432d3e5ce6734d5fd0228838b1ee3db2dd5459", "b8351da35393a2b006d8746dc93e50ee6375bdb1"].includes(r.environment.cassandra_commit) ? "original" : "patched"];
  for (const { reads } of r.result.rounds) { t[1]++; if (reads.wrong + reads.missing) t[0]++; }
}
console.log("random faults", faults);
const soak = ["x86-soak-original-chaos-off-3027", "x86-soak-chaos-off-3027-2", "x86-soak-chaos-off-3027-3"].map(f => read(`x86/${f}.json`).result.counts);
await card(browser, here + "charts/silent-errors.png", { title: "How often damage went unnoticed", sub: "Share of random faults in uncompressed tables that gave wrong or missing data without any error",
  body: bars(Object.entries(faults).map(([k, [bad, all]]) => ({ label: k === "original" ? "Original Cassandra" : "Patched", value: bad / all * 100, text: `${bad} of ${all} faults${bad ? ` (${Math.round(bad / all * 100)}%)` : ""}`, color: k === "original" ? orange : blue })), { max: 100 }),
  source: `Bars run to 100%. In one-hour load tests with constant damage the original returned ${soak[0].reads_wrong.toLocaleString("en")} wrong values; the patched build none in two hours. Source: evidence/*/*random-faults-off*, evidence/x86/x86-soak-*.` });

const names = { "off original": "Uncompressed, original (unprotected)", "off patched": "Uncompressed, patched", "noop original": "NoopCompressor, original", "lz4 original": "LZ4, the default, original" };
const cost = (file, pick) => {
  const g = {};
  for (const r of read(file).rounds) (g[`${r.compression} ${/patched/.test(r.label) ? "patched" : r.label}`] ??= []).push(pick(r.result.read));
  return g;
};
const disk = [["Linux arm64", "linux/bench2-linux-disk.json"], ["Linux x86-64", "x86/bench-x86-disk.json"]].map(([n, f]) => [n, cost(f, r => r.disk_read_kb_per_op)]);
await card(browser, here + "charts/disk-per-read.png", { title: "Bytes read from disk for one small read", sub: "KB per operation, 500-byte values, data not in the page cache. Median of five rounds",
  body: disk.map(([n, g]) => `<div style="font-weight:600;margin:6px 0">${n}</div>` + bars(Object.entries(names).map(([k, label]) => { const v = median(g[k]); return { label, value: v, text: v.toFixed(1), color: k === "off patched" ? blue : gray }; }), { max: 24, row: 38 })).join(""),
  source: "Checking needs the whole 16 KiB chunk, so a small read costs 1.8 to 1.9 times the bytes: still less than the compressed formats, which always checked. Source: evidence/linux/bench2-linux-disk.json, evidence/x86/bench-x86-disk.json" });

const label = { original: "Original", "patched-64k": "Patched, file from before (64 KiB chunks)", "patched-16k": "Patched, new file (16 KiB chunks)" }, cpu = {};
for (const r of read("runs/bench-cached.json").rounds) (cpu[r.label] ??= []).push(r.result.read.cpu_us_per_op);
console.log(Object.keys(cpu), Object.keys(disk[0][1]), Object.keys(disk[1][1]));
await card(browser, here + "charts/cpu-per-read.png", { title: "CPU time of one small read", sub: "Microseconds of server CPU per read, data in the page cache. Median of five rounds; the black line is the range",
  body: bars(Object.entries(cpu).map(([k, v]) => { const m = median(v), o = median([...cpu.original]); return { label: label[k] ?? k, value: m, low: Math.min(...v), high: Math.max(...v), text: `${m.toFixed(1)}${k === "original" ? "" : ` (+${Math.round((m / o - 1) * 100)}%)`}`, color: k === "original" ? gray : blue }; })),
  source: "Apple M5, macOS, 235 MB table, 16 client threads. Containers and shared x86 machines were too noisy to show this difference. Source: evidence/runs/bench-cached.json" });
await browser.close();
