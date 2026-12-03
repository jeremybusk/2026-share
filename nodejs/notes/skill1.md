---
name: upgrade-react-app
description: Plan or apply a Node.js and React application upgrade. Detect npm or Yarn, preserve the workspace lockfile, migrate source with applicable codemods, and verify the upgraded app with its own tests and build.
---

# Upgrade a React application

## Inputs and defaults

- Use the app directory and target versions from the request. Default to the
  current directory, Node 24.x, and React 19.x. Select stable patch releases
  within the requested versions.
- Honor the requested dependency scope. By default, upgrade React and the
  dependencies needed for compatibility. If asked to upgrade all dependencies,
  include direct dependencies and devDependencies at their latest compatible
  stable versions. Report anything held back and why.
- In plan mode, inspect the repository and return the proposed changes and
  commands without modifying files or installing packages. In apply mode,
  carry the upgrade through verification.
- Honor the configured registry, scoped registries, and any internal-only
  requirement for both dependencies and migration tools.

## 1. Find the workspace and select the package manager

Start at the requested app and find the workspace root that owns its dependency
install. In a monorepo, use workspace declarations and the app's CI working
directory to identify the correct lockfile. Scope source edits to the requested
app and any shared packages required for its migration.

| Evidence at the owning workspace | Action |
|---|---|
| Exact `packageManager` pin | Use the declared manager and version, including any integrity hash. |
| No manifest pin | Check `devEngines.packageManager`, the configured Yarn binary (`yarn-path` or `yarnPath`), and the app's CI or Docker build for an exact pin. Treat version ranges as constraints. |
| `yarn.lock` with the `# yarn lockfile v1` header | Use Yarn Classic. Honor a known exact pin. Otherwise, if compatible with the repo's constraints, select `1.22.22`. In apply mode, record the fallback as `"packageManager": "yarn@1.22.22"` in the workspace-root `package.json`. |
| Modern `yarn.lock` with top-level `__metadata` | Use modern Yarn. Resolve its version from project configuration, the configured binary, or CI. The Classic fallback applies only to v1 lockfiles. |
| `package-lock.json` or `npm-shrinkwrap.json` | Use npm. Honor an exact repo pin. Otherwise use the npm bundled with the active Node version and record `npm --version`. |
| Both Yarn and npm lockfiles | Check which lockfile the app's CI install consumes. Use it when the manifest and CI agree, or CI clearly resolves the ambiguity. Preserve the other file unless cleanup was requested. |
| No lockfile or conflicting evidence | Use an unambiguous manifest or CI declaration. If the manager or a required version remains ambiguous, report the evidence and ask for that choice before writing a lockfile. |

If the project declares another manager such as pnpm, surface that finding.
Switch package managers only when the request explicitly includes a migration.

Before installation, verify the effective Node and package-manager versions
from the workspace root. Use Corepack or the repo-configured Yarn binary when
appropriate. A globally installed `yarn --version` alone does not establish
which version the project historically used.

## 2. Establish the baseline

1. Inspect the app's manifests, Node version files, CI workflow, Dockerfile,
   build tooling, and scripts. Identify the actual test, type-check, build,
   and start commands.
2. On the original toolchain, reproduce the install using the existing lockfile
   and run the app's checks. Record existing failures. If the original runtime
   or lockfile is unavailable, report which baseline checks could be verified.
3. In plan mode, list these commands and the evidence for the manager selection,
   then stop before executing them.

## 3. Apply the upgrade

1. Align the Node pins used by development, CI, and the container build with
   the requested target. Keep existing version-management conventions. Upgrade
   build tooling alongside Node where compatibility requires it.
2. For a React 17 to 19 upgrade, move `react` and `react-dom` together through
   React 18.3. Run tests and exercise the app to expose deprecation warnings.
   Address affected code before moving to React 19. Skip stages already passed.
3. Apply the official React 19 `react/19/migration-recipe` to the app's source.
   For TypeScript, align `@types/react` and `@types/react-dom` with the React
   major and apply `types-react-codemod preset-19` to the relevant source and
   tests. Review the diff, including client initialization or hydration and the
   JSX transform. Use `jscodeshift` when a dependency supplies a transform
   that requires it.
4. Upgrade remaining dependencies within the requested scope. Check Node engine
   and React peer requirements. Resolve conflicts by selecting compatible
   versions or migrating the affected code. Preserve existing registry settings
   and package overrides unless a specific change is justified.
5. Use the selected manager to update its existing lockfile. Keep manifest,
   lockfile, and source changes together. Run the relevant checks after each
   major stage so a regression can be traced to the change that introduced it.

## 4. Verify and report

Verify from a clean install of the upgraded working tree under the target Node
version. Use the same install flags and configuration the project needs in CI.

| Package manager | Final lockfile verification |
|---|---|
| npm | `npm ci` |
| Yarn Classic | `yarn install --frozen-lockfile` |
| Modern Yarn | `yarn install --immutable` |

Run the app's type-check and lint scripts when present, its tests in CI mode,
and its production build. Start the app using its documented command. Prefer
an existing browser smoke test or load a representative route and verify that
it renders. Stop any process started for verification.

Report the before and after versions, package-manager selection and evidence,
lockfile updated, codemods applied, and dependencies held back. List each
verification command with its result. Distinguish existing failures, new
regressions, and checks that could not run.
