#!/usr/bin/env bun
/**
 * 1-Command Pre-Code Archaeology Snapshot.
 *
 * Inspects live workspace packages, recent git co-change hotspots on target dirs,
 * and LOC + neighboring test inventory
 * before Edit #1.
 *
 * Usage:
 *   bun precode-archaeology.ts [path1 path2 ...]
 */
import { execFileSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, lstatSync } from "node:fs";
import path from "node:path";
import process from "node:process";

const targets = process.argv.slice(2);

function run(cmd: string, args: string[]): string | null {
  try {
    return execFileSync(cmd, args, { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
  } catch {
    return null;
  }
}

console.log("# Pre-Code Archaeology Snapshot\n");

// 1. Live workspace discovery
if (existsSync("package.json")) {
  const rootPkg = JSON.parse(readFileSync("package.json", "utf8")) as {
    workspaces?: string[] | { packages?: string[] };
  };
  const ws = Array.isArray(rootPkg.workspaces)
    ? rootPkg.workspaces
    : (rootPkg.workspaces?.packages ?? []);
  console.log("## Workspaces\n", ws.map((w) => `- \`${w}\``).join("\n"), "\n");
}

// 2. Git co-change hotspots on target directories
const logArgs = ["log", "--name-only", "--pretty=format:__COMMIT__", "-n", "40"];
if (targets.length > 0) logArgs.push("--", ...targets);
const rawLog = run("git", logArgs);
if (rawLog) {
  const commits = rawLog
    .split("__COMMIT__")
    .map((block) => block.split("\n").map((s) => s.trim()).filter(Boolean))
    .filter((files) => files.length > 0 && files.length <= 25);

  const freq = new Map<string, number>();
  const pairs = new Map<string, number>();
  for (const files of commits) {
    const unique = [...new Set(files)];
    for (const f of unique) freq.set(f, (freq.get(f) ?? 0) + 1);
    for (let i = 0; i < unique.length; i++) {
      for (let j = i + 1; j < unique.length; j++) {
        const key = unique[i] < unique[j] ? `${unique[i]} <-> ${unique[j]}` : `${unique[j]} <-> ${unique[i]}`;
        pairs.set(key, (pairs.get(key) ?? 0) + 1);
      }
    }
  }

  console.log("## Churn Hotspots (Last 40 Commits)\n");
  for (const [f, count] of [...freq.entries()].sort((a, b) => b[1] - a[1]).slice(0, 12)) {
    console.log(`- ${count}x \`${f}\``);
  }

  const topPairs = [...pairs.entries()].filter(([, c]) => c >= 3).sort((a, b) => b[1] - a[1]).slice(0, 10);
  if (topPairs.length > 0) {
    console.log("\n## Evolutionary Co-Change Pairs (>= 3 Co-Edits)\n");
    for (const [pair, count] of topPairs) {
      console.log(`- ${count}x ${pair}`);
    }
  }
  console.log("");
}

// 3. Target file LOC + neighboring test inventory
function walk(p: string, out: string[] = []): string[] {
  if (!existsSync(p)) return out;
  const st = lstatSync(p);
  if (st.isSymbolicLink()) return out;
  if (st.isFile()) {
    if (/\.[cm]?[jt]sx?$/.test(p)) out.push(p);
    return out;
  }
  for (const entry of readdirSync(p)) {
    if (entry === "node_modules" || entry === ".git" || entry === "dist" || entry === "_generated") continue;
    walk(path.join(p, entry), out);
  }
  return out;
}

if (targets.length > 0) {
  const files = targets.flatMap((t) => walk(t));
  const prodFiles: Array<{ file: string; loc: number }> = [];
  const testFiles: Array<{ file: string; loc: number; cases: number }> = [];

  for (const file of files) {
    const content = readFileSync(file, "utf8");
    const loc = content.split("\n").length;
    if (/\.(test|spec)\.[cm]?[jt]sx?$/.test(file)) {
      const cases = (content.match(/\b(it|test)(\.each|\.concurrent)?\s*\(/g) ?? []).length;
      testFiles.push({ file, loc, cases });
    } else {
      prodFiles.push({ file, loc });
    }
  }

  console.log("## Target Inventory\n");
  console.log(
    `- Production files: ${prodFiles.length} (${prodFiles.reduce((s, f) => s + f.loc, 0)} LOC)`
  );
  console.log(
    `- Test files: ${testFiles.length} (${testFiles.reduce((s, f) => s + f.loc, 0)} LOC, ${testFiles.reduce((s, f) => s + f.cases, 0)} declarations)`
  );
  const largestProd = prodFiles.sort((a, b) => b.loc - a.loc).slice(0, 8);
  if (largestProd.length > 0) {
    console.log("\nLargest production files in target scope:");
    for (const f of largestProd) console.log(`- ${f.loc} LOC: \`${f.file}\``);
  }
  const largestTests = testFiles.sort((a, b) => b.loc - a.loc).slice(0, 8);
  if (largestTests.length > 0) {
    console.log("\nLargest test files in target scope (audit neighbors before adding any case):");
    for (const f of largestTests) console.log(`- ${f.loc} LOC (${f.cases} cases): \`${f.file}\``);
  }
}
