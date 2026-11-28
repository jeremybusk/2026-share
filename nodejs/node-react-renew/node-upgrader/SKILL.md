---
name: repair-yarn-upgrade
description: Repair a failed Node, Yarn, React, or TypeScript dependency upgrade in the candidate checkout produced by the Click upgrader. Use the selected severity policy and rerun the project's validation.
---

Read the supplied stage, diagnostic tail, target runtime, registry and selected severities. Work in the candidate directory. Preserve the exact Node and package-manager pins and user-requested dependency targets. Inspect the relevant workspace manifest, build tooling, peer constraints, tsconfig and actual CI scripts before changing source.

For a remaining Trivy finding, identify the installed version and its owner with the selected Corepack Yarn's why command. Prefer the lowest non-deprecated compatible patched version. If a transitive constraint blocks that version, raise its nearest direct parent to the first release permitting the fix. Coordinate react, react-dom and their type packages where peers require it. Use a narrow resolution only after verifying every affected consumer. If no upstream fix exists, report the advisory and owning chain.

For compile, test or startup failures, reproduce the first actionable diagnostic and make the smallest source or configuration change that preserves application behavior. For workspace projects use the actual application workspace. Align deployment pins that explicitly reference the obsolete runtime. Preserve test coverage, lockfile integrity, strict TLS, scanner policy and health assertions. Keep credentials and service configuration outside the patch.

Use the supplied registry for every download. Work within the runner's network restrictions. Use Corepack Yarn for lock updates. Leave the verification commands to the orchestrator after making the repair. Never commit, push, deploy, suppress findings, substitute a dummy server, change tests to unconditional success or copy output artifacts into source. Report files changed and any unresolved dependency chain or external service requirement.
