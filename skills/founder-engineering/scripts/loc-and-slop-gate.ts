#!/usr/bin/env bun
/**
 * Deterministic Rename-Aware LOC, Circuit-Breaker, File-Ceiling & Slop Gate.
 *
 * Usage:
 *   bun loc-and-slop-gate.ts [--base origin/main] [--allow-prod-net] [--allow-test-net] [--allow-route-cap] [--json]
 *
 * Env overrides:
 *   FOUNDER_ENGINEERING_BASE_REF          Base ref (default: origin/main)
 *   FOUNDER_ENGINEERING_REUSE_RECEIPT     Non-empty 1-line proof per net-new PRD file (unlocks PROD_NET > 0 up to circuit-breaker)
 *   FOUNDER_ENGINEERING_TEST_GAP_PROOF    Non-empty fail-first invariant proof (unlocks TEST_NET > 0)
 *   FOUNDER_ENGINEERING_ROUTE_GLUE_CAP    Max net LOC in apps/{web,mobile} routes before flagging (default: 350)
 *   FOUNDER_ENGINEERING_PROD_BREAKER      Hard non-test LOC circuit-breaker (default: 400)
 *   FOUNDER_ENGINEERING_TOTAL_BREAKER     Hard total LOC circuit-breaker (default: 800)
 */
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import process from "node:process";

const argv = process.argv.slice(2);
const flags = new Set(argv);
const baseIdx = argv.indexOf("--base");
const baseRef =
  baseIdx >= 0 && argv[baseIdx + 1]
    ? argv[baseIdx + 1]
    : (process.env.FOUNDER_ENGINEERING_BASE_REF ?? "origin/main");

const asJson = flags.has("--json");
const allowProdNet =
  flags.has("--allow-prod-net") || Boolean(process.env.FOUNDER_ENGINEERING_REUSE_RECEIPT?.trim());
const allowTestNet =
  flags.has("--allow-test-net") || Boolean(process.env.FOUNDER_ENGINEERING_TEST_GAP_PROOF?.trim());
const allowRouteCap = flags.has("--allow-route-cap");
const routeGlueCap = Number(process.env.FOUNDER_ENGINEERING_ROUTE_GLUE_CAP ?? 350);
const prodBreaker = Number(process.env.FOUNDER_ENGINEERING_PROD_BREAKER ?? 400);
const totalBreaker = Number(process.env.FOUNDER_ENGINEERING_TOTAL_BREAKER ?? 800);

function git(args: string[]): string {
  return execFileSync("git", args, { encoding: "utf8", maxBuffer: 50 * 1024 * 1024 });
}

const isDoc = (f: string) => /\.(md|mdx)$/i.test(f) || f.startsWith("docs/");
const isGeneratedOrLock = (f: string) =>
  /(^|\/)(bun\.lock|package-lock\.json|pnpm-lock\.yaml|yarn\.lock|uv\.lock)$/.test(f) ||
  f.includes("/_generated/") ||
  f.endsWith("worker-configuration.d.ts") ||
  f.endsWith(".snap");
const isTest = (f: string) =>
  /\.(test|spec)\.[cm]?[jt]sx?$/.test(f) ||
  /(^|\/)(__tests__|testkit|test_utils|testing|e2e)\//.test(f);
const isAppRoute = (f: string) =>
  /^apps\/(web|mobile)\//.test(f) && !isTest(f) && !isDoc(f) && !isGeneratedOrLock(f);

const numstatRaw = git(["diff", "-M", `${baseRef}...HEAD`, "--numstat"]).trim();

let prodAdd = 0, prodDel = 0;
let testAdd = 0, testDel = 0;
let docAdd = 0, docDel = 0;
let genAdd = 0, genDel = 0;
let appRouteNet = 0;

const touchedFiles: string[] = [];
const prodPositiveFiles: Array<{ file: string; net: number }> = [];
const testPositiveFiles: Array<{ file: string; net: number }> = [];

for (const line of numstatRaw ? numstatRaw.split("\n") : []) {
  const parts = line.split("\t");
  if (parts.length < 3) continue;
  const [addStr, delStr] = parts;
  const rawPath = parts.slice(2).join("\t");
  const file = rawPath.includes(" => ")
    ? rawPath.replace(/\{[^}]*=>\s*([^}]*)\}/g, "$1").split(" => ").pop()!.trim()
    : rawPath.trim();
  if (!file || addStr === "-") continue;
  const add = Number(addStr);
  const del = Number(delStr);
  const net = add - del;
  touchedFiles.push(file);

  if (isGeneratedOrLock(file)) {
    genAdd += add; genDel += del;
  } else if (isDoc(file)) {
    docAdd += add; docDel += del;
  } else if (isTest(file)) {
    testAdd += add; testDel += del;
    if (net > 0) testPositiveFiles.push({ file, net });
  } else {
    prodAdd += add; prodDel += del;
    if (isAppRoute(file)) appRouteNet += net;
    if (net > 0) prodPositiveFiles.push({ file, net });
  }
}

const prodNet = prodAdd - prodDel;
const testNet = testAdd - testDel;
const docNet = docAdd - docDel;
const totalHandNet = prodNet + testNet;

const violations: string[] = [];
const warnings: string[] = [];

// 1. File size ceilings (<1,000 prod, <2,500 test)
for (const file of touchedFiles) {
  if (!existsSync(file) || isDoc(file) || isGeneratedOrLock(file) || file.endsWith(".json")) continue;
  const lines = readFileSync(file, "utf8").split("\n").length;
  if (isTest(file)) {
    if (lines >= 2500) {
      violations.push(
        `[TEST_FILE_CEILING] ${file} is ${lines} LOC (>= 2,500 cap). Run R/F/C/D pruning and consolidate duplicate cases.`
      );
    }
  } else if (lines >= 1000) {
    violations.push(
      `[PROD_FILE_CEILING] ${file} is ${lines} LOC (>= 1,000 cap). Consolidate duplicates or extract a deep cohesive owner.`
    );
  }
}

// 2. Hard LOC circuit-breaker (+400 non-test or +800 total)
if (prodNet > prodBreaker) {
  violations.push(
    `[LOC_CIRCUIT_BREAKER_PROD] PROD_NET is +${prodNet} (exceeds +${prodBreaker} hard circuit-breaker). STOP coding and run a forced deletion/consolidation pass across the touched subsystem and adjacent shared packages.`
  );
}
if (totalHandNet > totalBreaker) {
  violations.push(
    `[LOC_CIRCUIT_BREAKER_TOTAL] Hand-authored PROD+TEST net is +${totalHandNet} (exceeds +${totalBreaker} hard circuit-breaker). Cut duplicate engines, wrappers, and test slop before continuing.`
  );
}

// 3. Net-negative LOC gates (G1B, G2B, G3A)
if (prodNet > 0 && !allowProdNet) {
  const top = prodPositiveFiles
    .sort((a, b) => b.net - a.net)
    .slice(0, 6)
    .map((x) => `${x.file} (+${x.net})`)
    .join(", ");
  violations.push(
    `[PROD_NET_GATE] PROD_NET is +${prodNet} (target <= 0). Top net-positive files: ${top}. Run 4-axis reuse/inline/hard-cut first, or set FOUNDER_ENGINEERING_REUSE_RECEIPT for genuinely net-new PRD capabilities.`
  );
}

if (appRouteNet > routeGlueCap && !allowRouteCap) {
  warnings.push(
    `[APP_ROUTE_GLUE_CAP] apps/{web,mobile} route net delta is +${appRouteNet} (target <= +${routeGlueCap}). Promote reusable UI, headless hooks, and motion primitives into shared packages without cutting craft or 8 screen states.`
  );
}

if (testNet > 0 && !allowTestNet) {
  const top = testPositiveFiles
    .sort((a, b) => b.net - a.net)
    .slice(0, 6)
    .map((x) => `${x.file} (+${x.net})`)
    .join(", ");
  violations.push(
    `[TEST_NET_GATE] TEST_NET is +${testNet} (default <= 0). Top net-positive test files: ${top}. Run scripts/test-audit-ledger.ts and purge R/F/C/D junk patterns in touched/neighboring tests, or set FOUNDER_ENGINEERING_TEST_GAP_PROOF for a fail-first critical invariant.`
  );
}

// 4. New barrel file ban
const addedFiles = git(["diff", "-M", `${baseRef}...HEAD`, "--name-only", "--diff-filter=A"])
  .trim()
  .split("\n")
  .filter(Boolean);

for (const file of addedFiles) {
  if (!/(^|\/)index\.[cm]?[jt]sx?$/.test(file) || !existsSync(file) || isGeneratedOrLock(file)) continue;
  const body = readFileSync(file, "utf8");
  if (/export\s+(\*|\{[^}]+\})\s+from\s+['"]/.test(body)) {
    violations.push(
      `[BARREL_BAN] New re-export barrel ${file}. Export 2-4 word domain symbols via direct subpaths or package.json "exports".`
    );
  }
}

// 5. Added-line slop, cast-laundering & test-junk scanner
const unifiedDiff = git([
  "diff", "-M", `${baseRef}...HEAD`, "-U0", "--", ".",
  ":(exclude)*.md", ":(exclude)docs/*", ":(exclude)*.lock",
  ":(exclude)*/_generated/*", ":(exclude)*loc-and-slop-gate.ts",
]);

type Rule = { id: string; re: RegExp; fix: string; scope: "all" | "prod" | "test" };
const rules: Rule[] = [
  {
    id: "CAST_LAUNDERING",
    re: /\bas\s+(any|unknown\s+as)\b/,
    fix: "Decode once at trust boundary via Convex v.* or Effect Schema; zero cast laundering.",
    scope: "all",
  },
  {
    id: "SUPPRESSION_BAN",
    re: /@(ts-ignore|ts-nocheck)|oxlint-disable|eslint-disable/,
    fix: "Fix the root type or lint error; zero new suppressions.",
    scope: "all",
  },
  {
    id: "FOCUSED_OR_SKIPPED_TEST",
    re: /\b(describe|it|test)\.(only|skip)\s*\(/,
    fix: "Delete skipped tests or fix root defects; never commit .only or .skip.",
    scope: "test",
  },
  {
    id: "SLEEP_THEATER",
    re: /\bwaitForTimeout\s*\(|new\s+Promise\([^)]*setTimeout|\bBun\.sleep\s*\(/,
    fix: "Use deterministic state assertions, useFrozenClock, or stubbed backoff delays.",
    scope: "test",
  },
  {
    id: "OWNED_MODULE_MOCK",
    re: /\b(vi|jest)\.mock\s*\(\s*['"](\.\.?\/|@\/)/,
    fix: "Never mock owned workspace modules; test public contracts and mock external providers only.",
    scope: "test",
  },
  {
    id: "MIRROR_SOURCE_GREP_TEST",
    re: /\breadFileSync\s*\([^)]*\.(ts|tsx|md|json)['"]/,
    fix: "Avoid mirror/source-grep tests; prove behavior via executable contracts or lint/type checks.",
    scope: "test",
  },
  {
    id: "EXCUSE_COMMENT",
    re: /\/\/.*\b(TODO(?!\s*\(#\d+\))|FIXME|HACK|workaround|for now|temporary)\b/i,
    fix: "Fix the root cause now or link an explicit GitHub issue TODO(#123); delete excuse comments.",
    scope: "all",
  },
  {
    id: "UNINDEXED_COLLECT_FILTER",
    re: /\.collect\(\)\s*\.\s*filter\(/,
    fix: "Use an orgId-prefixed .withIndex(...) query instead of .collect().filter(...).",
    scope: "prod",
  },
];

let currentFile = "";
for (const rawLine of unifiedDiff.split("\n")) {
  if (rawLine.startsWith("+++ b/")) {
    currentFile = rawLine.slice(6);
    continue;
  }
  if (!rawLine.startsWith("+") || rawLine.startsWith("+++") || !currentFile) continue;
  const code = rawLine.slice(1);
  const fileIsTest = isTest(currentFile);
  for (const rule of rules) {
    if (rule.scope === "test" && !fileIsTest) continue;
    if (rule.scope === "prod" && fileIsTest) continue;
    if (rule.re.test(code)) {
      violations.push(`[${rule.id}] ${currentFile}: "${code.trim().slice(0, 100)}" -> ${rule.fix}`);
    }
  }
}

const report = {
  baseRef,
  ok: violations.length === 0,
  metrics: {
    prod: { add: prodAdd, del: prodDel, net: prodNet },
    appRouteNet,
    test: { add: testAdd, del: testDel, net: testNet },
    doc: { add: docAdd, del: docDel, net: docNet },
    generatedOrLock: { add: genAdd, del: genDel, net: genAdd - genDel },
    totalHandNet,
  },
  warnings,
  violations,
};

if (asJson) {
  console.log(JSON.stringify(report, null, 2));
} else {
  const fmt = (n: number) => (n >= 0 ? `+${n}` : `${n}`);
  console.log(
    `[founder-gate] base=${baseRef} PROD_NET=${fmt(prodNet)} (+${prodAdd}/-${prodDel}) APP_ROUTE_NET=${fmt(appRouteNet)} TEST_NET=${fmt(testNet)} (+${testAdd}/-${testDel}) DOC_NET=${fmt(docNet)}`
  );
  if (warnings.length > 0) {
    console.warn(`\nWarnings (${warnings.length}):`);
    for (const w of warnings) console.warn(`  ! ${w}`);
  }
  if (violations.length > 0) {
    console.error(`\nFAILED with ${violations.length} violation(s):`);
    for (const v of violations) console.error(`  x ${v}`);
  } else {
    console.log("[founder-gate] PASSED.");
  }
}

process.exit(violations.length > 0 ? 2 : 0);
