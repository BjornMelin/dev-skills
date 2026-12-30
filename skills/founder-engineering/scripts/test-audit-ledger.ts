#!/usr/bin/env bun
/**
 * Per-Declaration R/F/C/D Test-Audit Ledger & Junk-Pattern Scanner.
 *
 * Scans target test files/directories, extracts every `it`/`test`/`it.each` declaration
 * with line numbers, and flags test quality signals:
 *   - inline mocks (especially owned relative/@ mocks)
 *   - mirror/source-grep readFileSync calls
 *   - real sleeps / waitForTimeout / timer-stepping loops
 *   - oversized files (>= 1,500 warning, >= 2,500 ceiling)
 *   - assertion-free declarations
 *
 * Usage:
 *   bun test-audit-ledger.ts <file-or-dir> [more...] [--json]
 */
import { existsSync, readdirSync, readFileSync, lstatSync } from "node:fs";
import path from "node:path";
import process from "node:process";

const argv = process.argv.slice(2);
const asJson = argv.includes("--json");
const targets = argv.filter((a) => !a.startsWith("--"));

if (targets.length === 0) {
  console.error("Usage: bun test-audit-ledger.ts <test-file-or-dir> [--json]");
  process.exit(1);
}

function collectTests(p: string, out: string[] = []): string[] {
  if (!existsSync(p)) return out;
  const st = lstatSync(p);
  if (st.isSymbolicLink()) return out;
  if (st.isFile()) {
    if (/\.(test|spec)\.[cm]?[jt]sx?$/.test(p)) out.push(p);
    return out;
  }
  for (const entry of readdirSync(p)) {
    if (entry === "node_modules" || entry === ".git" || entry === "dist") continue;
    collectTests(path.join(p, entry), out);
  }
  return out;
}

const files = [...new Set(targets.flatMap((t) => collectTests(t)))].sort();

type FileAudit = {
  file: string;
  loc: number;
  declarations: Array<{ line: number; kind: string; title: string }>;
  signals: string[];
};

const audits: FileAudit[] = [];

for (const file of files) {
  const content = readFileSync(file, "utf8");
  const lines = content.split("\n");
  const loc = lines.length;
  const declarations: FileAudit["declarations"] = [];
  const signals: string[] = [];

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const m = line.match(/\b(it|test)(\.each|\.concurrent|\.only|\.skip)?\s*\(\s*(?:['"`]([^'"`]+)['"`])?/);
    if (m) {
      declarations.push({
        line: i + 1,
        kind: `${m[1]}${m[2] ?? ""}`,
        title: m[3] ?? "(table/dynamic)",
      });
    }
  }

  const ownedMocks = (content.match(/\b(vi|jest)\.mock\s*\(\s*['"](\.\.?\/|@\/)/g) ?? []).length;
  const totalMocks = (content.match(/\b(vi|jest)\.mock\s*\(/g) ?? []).length;
  const readFileCalls = (content.match(/\breadFileSync\s*\(/g) ?? []).length;
  const sleeps = (content.match(/\bwaitForTimeout\s*\(|new\s+Promise\([^)]*setTimeout|\bBun\.sleep\s*\(/g) ?? []).length;
  const expects = (content.match(/\bexpect\s*\(/g) ?? []).length;
  const clerkMocks = (content.match(/\b(vi|jest)\.mock\s*\(\s*['"]@clerk\//g) ?? []).length;
  const stubEnvCalls = (content.match(/\bvi\.stubEnv\s*\(/g) ?? []).length;
  const skipped = (content.match(/\b(describe|it|test)\.(skip|only)\s*\(/g) ?? []).length;

  if (loc >= 2500) signals.push(`OVER_2500_LOC (${loc})`);
  else if (loc >= 1500) signals.push(`LARGE_TEST_FILE (${loc} LOC)`);
  if (ownedMocks > 0) signals.push(`OWNED_MODULE_MOCKS (${ownedMocks})`);
  if (totalMocks >= 5) signals.push(`HEAVY_MOCKING (${totalMocks} module mocks)`);
  if (clerkMocks > 0) signals.push(`INLINE_CLERK_MOCK (${clerkMocks})`);
  if (readFileCalls > 0) signals.push(`SOURCE_GREP_CANDIDATE (${readFileCalls} readFileSync)`);
  if (sleeps > 0) signals.push(`SLEEP_OR_WAIT (${sleeps})`);
  if (stubEnvCalls > 0) signals.push(`GLOBAL_STUB_ENV (${stubEnvCalls})`);
  if (skipped > 0) signals.push(`SKIP_OR_ONLY (${skipped})`);
  if (declarations.length > 0 && expects < declarations.length) {
    signals.push(`LOW_ASSERTION_RATIO (${expects} expect() / ${declarations.length} cases)`);
  }

  audits.push({ file, loc, declarations, signals });
}

if (asJson) {
  console.log(JSON.stringify({ fileCount: audits.length, totalLoc: audits.reduce((s, a) => s + a.loc, 0), audits }, null, 2));
  process.exit(0);
}

const totalLoc = audits.reduce((s, a) => s + a.loc, 0);
const totalDecls = audits.reduce((s, a) => s + a.declarations.length, 0);
const flagged = audits.filter((a) => a.signals.length > 0);

console.log(`# Test Audit Ledger Skeleton`);
console.log(`Files: ${audits.length} | Total LOC: ${totalLoc} | Declarations: ${totalDecls} | Flagged files: ${flagged.length}\n`);

console.log("## Priority Signals\n");
if (flagged.length === 0) {
  console.log("- None flagged by static heuristics (still read assertions before deciding R/F/C/D).");
} else {
  for (const a of flagged.sort((x, y) => y.loc - x.loc)) {
    console.log(`- \`${a.file}\` (${a.loc} LOC, ${a.declarations.length} cases): ${a.signals.join(", ")}`);
  }
}

console.log("\n## R / F / C / D Declaration Ledger\n");
console.log("| File:Line | Kind | Title | Mark (R/F/C/D) | Contract / Bug Caught / Absorbing Owner / Unlocked Seam |");
console.log("| --- | --- | --- | --- | --- |");
for (const a of audits) {
  for (const d of a.declarations) {
    const safeTitle = d.title.replace(/\|/g, "\\|").slice(0, 80);
    console.log(`| \`${a.file}:${d.line}\` | ${d.kind} | ${safeTitle} | [ ] | |`);
  }
}
