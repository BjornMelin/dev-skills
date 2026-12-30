# dev-skills Documentation

This directory documents the research, subagent, operating-layer, and
skill-authoring systems added to this repository:

- [Ads](../skills/ads/SKILL.md): paid ads planning, execution, and audit with
  channel, budget, CPA, and kill-or-keep decisions.
- [AI SEO](../skills/ai-seo/SKILL.md): get cited in AI answers through AEO,
  GEO, llms.txt, and agent-readable pages.
- [Code Quality](../skills/code-quality/SKILL.md): scoped implementation and
  review with reuse, precise contracts, proportional verification, and simplification.
- [Code Review (BRM)](../skills/code-review-brm/SKILL.md): read-only review of
  changes since a fixed point against repo standards and the originating spec.
- [Codebase Design (BRM)](../skills/codebase-design-brm/SKILL.md): deep-module
  design vocabulary for interfaces, seams, adapters, and testability.
- [Codex Utils](../skills/codex-utils/SKILL.md): session-aware tool discovery,
  safe parallel reads, clarification, and source verification.
- [Cold Email](../skills/cold-email/SKILL.md): B2B cold outbound, follow-ups,
  replies, sending domains, and deliverability.
- [Customer Research](../skills/customer-research/SKILL.md): interviews, surveys,
  review mining, personas, and jobs-to-be-done.
- [Docs Cleaner](../skills/docs-cleaner/SKILL.md): post-change documentation
  governance and evidence-preserving consolidation.
- [Improve Codebase Architecture (BRM)](../skills/improve-codebase-architecture-brm/SKILL.md):
  read-only scan for ranked deepening opportunities.
- [Improve Retention](../skills/improve-retention/SKILL.md): diagnose churn and
  onboarding drop-off with the B=MAP behavior model.
- [Mom Test](../skills/mom-test/SKILL.md): customer interview questions that
  separate real demand from politeness.
- [Monetizing Innovation](../skills/monetizing-innovation/SKILL.md): pricing and
  packaging from willingness to pay.
- [Obviously Awesome](../skills/obviously-awesome/SKILL.md): product positioning
  from competitive alternatives and best-fit customers.
- [Top Design](../skills/top-design/SKILL.md): Awwwards-level marketing sites with
  art direction and performant motion.
- `codex-research`: Rust CLI for evidence-first research helpers.
- `codex-dev`: current CLI for local task capsule lifecycle, structured
  evidence, subspawn plan/outcome/synthesis capture, repo-native policy gates,
  profile-aware validation manifests, read-only skill inventory, PR evidence
  capture, Bun platform audits/remediation, and apply-gated PR agent actions.
- `codex-dev-tui`: optional Ratatui workbench for `codex-dev` capsules with
  Overview, Evidence, Subagents, PR, PR Agent, Validation, and Help panels.
- `deep-researcher`: skill and Focused Six subagent pack for deep cited
  research.
- [Prompt Library](../skills/prompt-library/SKILL.md): hybrid full-text and semantic
  search, verbatim prompt retrieval, and duplicate-checked ingest for a personal
  prompt library stored in Cloudflare D1 and Vectorize v2.
- `parallel-cli`: consolidated skill for Parallel web data work (URL
  extraction, deep research, enrichment, entity discovery, memory recall,
  web monitoring) that routes general search to the parallel-search MCP
  server and escalates to `parallel-cli search` only when MCP is
  insufficient.
- Rust skill suite: layered Rust skills for core Rust, CLI/Clap, Ratatui TUI,
  Tauri v2 apps, Axum/Tokio services, and explicit broad architecture planning.
- `subagent-creator`: skill and Python helper for authoring, installing,
  validating, diffing, syncing, backing up, and smoke-testing Codex custom
  agents with GPT-5.6 multi-agent V2 routing.
- `subspawn`: hardened subagent delegation policy with planner-generated
  prompts, strict wait, and evidence-first synthesis.

The docs are handwritten and tracked. Generated Rust docs and build output stay
out of version control.

## Start Here

- [Onboarding](guides/onboarding.md): install, inspect, validate, and run the
  first research workflow.
- [System Overview](architecture/overview.md): how skills, subagents, and the
  CLI work together.
- [Research Architecture](architecture/research-system.md): provider routing,
  evidence ledgers, cache policy, and Firecrawl/GitHub/Context7 lanes.
- [codex-dev Operating Layer](specs/codex-dev-operating-layer.md): task capsule
  schema, ownership map, branch graph, and validation expectations for the
  development control plane.
- [codex-dev PR-Agent Safety Model](specs/codex-dev-pr-agent-safety-model.md):
  token, trust-boundary, dry-run, `--apply`, idempotency, and review-comment
  verification policy for hosted PR automation.
- [dev-skills v0.3/v1 Roadmap](specs/dev-skills-v0.3-roadmap.md): canonical
  issue ledger and execution order for the next local CLI/TUI, PR-agent,
  release, and future-surface wave.
- [Future Local App Surfaces](specs/future-local-surfaces.md): gated decision
  record for deferred Tauri desktop and Axum local web service options.
- [codex-dev CLI Reference](reference/codex-dev-cli.md): command guide for
  local task capsule lifecycle, evidence appenders, subspawn
  plan/outcome/synthesis capture, policy gates, local readiness and skill
  inventory reports, public Agent Skills Lab catalog generation, Bun platform
  workflows, PR evidence capture, and apply-gated PR actions and closeout
  readiness reports.
- [Agent Skills Lab Catalog Pipeline](reference/agent-skills-catalog-pipeline.md):
  end-to-end, cross-repo flow that carries a skill change from this repo to the
  public catalog at `bjornmelin.io/agent-skills` — generation, the verify +
  `repository_dispatch` step, the platform sync PR, deploy, and the ops runbook
  (force a resync, debug a failed verify, rotate the dispatch token).
- [codex-dev Core Reference](reference/codex-dev-core.md): shared Rust
  contract/read-model crate for capsule files, schema validation, and PR/policy
  evidence shapes.
- [Bun Platform Reference](reference/bun-platform.md): native `codex-dev bun`
  commands, config, state, and skill integration.
- [expo-motion-audit Reference](reference/expo-motion-audit.md): Expo and React
  Native motion auditing for Reanimated worklets, reduced motion, gestures,
  lists, layout transitions, and configuration.
- [gsap-audit Reference](reference/gsap-audit.md): optional oxc-based companion
  CLI for the standalone `gsap` skill that audits GSAP usage in JS/TS/JSX/TSX,
  with scan/doctor/completions commands, rule categories, and the scan
  exit-code contract.
- [audit-gate Reference](reference/audit-gate.md): the shared CI-gate layer
  behind the three motion auditors, covering path exclusion, finding baselines,
  and SARIF output.
- [motion-token-audit Reference](reference/motion-token-audit.md): cross-stack
  motion-token drift and orphan analysis across CSS, R3F, Reanimated, and GSAP.
- [claude-config-audit Reference](reference/claude-config-audit.md): drift audit
  for a Claude Code configuration estate, covering broken skill symlinks, stale
  skill overrides, duplicate agent names, oversized guides and skill bodies, and
  descriptions past the frontmatter cap.
- [codex-dev TUI Reference](reference/codex-dev-tui.md): optional Ratatui
  workbench for local capsule scanning across Overview, Evidence, Subagents,
  PR, PR Agent, Validation, and Help panels.
- [AI Stack Scanner](reference/ai-stack-scanner.md): offline `ai_stack_scan.v1`
  scanner for AI SDK, Streamdown, Zod v4, and Supabase TypeScript migration and
  safety signals.
- [UI Audit Schema](reference/ui-audit-schema.md): shared `ui_audit.v1`
  contract for Dash, DMC, and Streamlit audit evidence.
- [`kimi-ui-agent`](reference/kimi-ui-agent.md): explicit Kimi-powered frontend/UI
  repo profiling, adapter setup, and plan-first worktree orchestration skill and
  CLI.
- [Distribution Surface Gates](reference/distribution-surface-gates.md):
  `distribution_surface_gate.v1` contract for crates.io, signed binaries,
  cargo-vet, Tauri, and Axum escalation decisions.
- [codex-research CLI Reference](reference/codex-research-cli.md): full command guide for
  `codex-research`.
- [Crate Reference](reference/codex-research-crate.md): Rust crate structure,
  data model, provider behavior, and extension points.
- [Validation](runbooks/validation.md): local gates including research evals,
  bootstrap pack rendering, and Codex subagent smoke checks.
- [Global CLI Workflow](runbooks/global-cli-workflow.md): install/update,
  completion, manpage, and isolated install smoke checks for the Rust CLIs.
- [Local Release and Supply Chain](runbooks/local-release-supply-chain.md):
  MSRV, cargo-deny, audit, package dry-run, duplicate dependency, and global
  local install baseline for the Rust CLIs.
- [codex-research v0.2 Spec](specs/codex-research-v0.2.md): implemented
  follow-up plan covering config, budgets, GitHub hydration, source cache,
  privacy, evals, and research-agent contracts.

## Skill References

- [Deep Researcher Skill](reference/deep-researcher-skill.md)
- [Firecrawl Skill](../skills/firecrawl/SKILL.md)
- [Founder Engineering](../skills/founder-engineering/SKILL.md) covers architecture,
  product craft, and maintenance. Its optional Bun scripts inspect churn,
  test coverage patterns, and branch size.
- [Expo Motion Skill](../skills/expo-motion/SKILL.md): manifest-driven Expo and
  React Native motion guidance for Reanimated, Worklets, gestures, assets, and
  reduced motion.
- [Expo Motion Audit Reference](reference/expo-motion-audit.md)
- [Interface Skill Suite](../skills/better-interface/SKILL.md): cross-discipline
  interface review and build across accessibility, layout, writing, typography,
  color, UI polish, and [motion](../skills/better-motion/SKILL.md). Four modes
  (`quick`, `core`, `full`, `build`), a
  detect/judge/consolidate lane pipeline with JSON hand-back schemas in
  `skills/better-interface/references/`, and the lane roles in
  [`subagents/claude`](../subagents/claude/ROLE_CATALOG.md) — taste and consolidator are
  read-only by tool scope; the evidence lane holds `Bash` and is non-mutating by instruction.
  The suite includes seven explicitly invoked workflows:
  [interface-review](../skills/interface-review/SKILL.md),
  [viewport-audit](../skills/viewport-audit/SKILL.md),
  [state-machine](../skills/state-machine/SKILL.md),
  [break](../skills/break/SKILL.md),
  [variant](../skills/variant/SKILL.md),
  [explain-interface](../skills/explain-interface/SKILL.md), and
  [upskill](../skills/upskill/SKILL.md).
- [`kimi-ui-agent`](reference/kimi-ui-agent.md)
- [Rust Skill Suite](reference/rust-skill-suite.md)
- [Subagent Creator Skill](reference/subagent-creator.md)
- [Subspawn Skill](reference/subspawn.md)
- [Sentry CLI Skill](../skills/sentry-cli/SKILL.md)
- [Sentry CLI Fix Issues Skill](../skills/sentry-cli-fix-issues/SKILL.md)
- [Subagent Templates](reference/subagent-templates.md): authority model for
  reusable templates, packaged fallback copies, duplicate-role validation, and
  skill packaging rules.
- [Skill and Subagent Eval Lab](reference/skill-subagent-eval-lab.md)
- [TanStack Current Authority](reference/tanstack-current-authority.md)
- [Design Review Skill](../skills/design-review/SKILL.md): adversarial design,
  frontend, and motion review for web or mobile branches, proven in a real
  browser or device with motion, performance, and accessibility measurement.
- [Finalize Branch Skill](../skills/finalize-branch/SKILL.md): pre-merge
  branch and PR closeout covering follow-up work, hard cuts, validation
  coverage, docs alignment, and merge-readiness fixes.
- [QA Router Skill](../skills/qa-router/SKILL.md): validation routing and
  test-failure triage, including gate selection, deterministic tests, CI
  failure reproduction, and flaky-suite diagnosis.
- [shadcn Skill](../skills/shadcn/SKILL.md): shadcn/ui component workflows
  (add, search, fix, style, compose) with registry and component docs,
  Bun-first with pnpm/npm fallbacks.

## Cookbooks

- [Deep Research Workflow](cookbooks/deep-research-workflow.md)
- [GitHub Archaeology](cookbooks/github-archaeology.md)
- [Context7 and Source Validation](cookbooks/context7-source-validation.md)
- [Claude Code Motion Plugins](cookbooks/claude-code-motion-plugins.md)
- [Grok and Kimi Plugin Install](cookbooks/grok-kimi-plugin-install.md)
- [Subagent Fanout](cookbooks/subagent-fanout.md)
- [Evidence Ledgers and Reports](cookbooks/evidence-ledgers.md)
- [Repo Bootstrap Packs](cookbooks/repo-bootstrap-packs.md)
- [Memory Guidance Proposals](cookbooks/memory-guidance-proposals.md)

## Prompt Library

- [Codex Scenario Prompts](prompts/codex-scenario-prompts.md): copy-paste
  prompts for using the new tools and skills in real Codex sessions.

## Runbooks

- [Validation](runbooks/validation.md): required checks for docs, skills, and
  Rust changes.
- [Global CLI Workflow](runbooks/global-cli-workflow.md): install and update
  the Rust CLIs, generate completions/manpages, and run isolated install
  smokes.
- [Local Release and Supply Chain](runbooks/local-release-supply-chain.md):
  audited local release and install checks for the Rust CLIs.
- [Troubleshooting](runbooks/troubleshooting.md): common failures and recovery
  steps.
- [Maintenance](runbooks/maintenance.md): how to update templates, rebuild
  bundles, install agents, and keep docs aligned.

## Core Rule

Search results and prior memory are leads. Evidence is hydrated source material
tied to claims, freshness, confidence, and a ledger.
