# Yarn application upgrader

Use plan or its dry-run alias to rehearse a Node, React and TypeScript migration in a disposable local Git clone. A successful plan contains the exact patch, baseline commit, SHA-256, before/after Trivy reports, startup log and validation summary. Apply stages the patch for review. Nothing is pushed.

## Ubuntu 26.04 quick start

Install Git, Python 3 and Click on the host. For host execution install nvm and Trivy, with nvm.sh under NVM_DIR or ~/.nvm. The CLI provisions pinned Corepack, semver and yarn-audit-fix in a temporary tool directory and runs Yarn through Corepack. Host tool caches can change during a plan.

Alternatively, with Docker Engine available, use the included image. This route needs no host Node, Yarn, nvm or Trivy. Build once using your normal image provisioning process.

```bash
sudo apt-get install -y git python3 python3-click
docker build -t node-upgrader:local .
python3 upgrade.py plan /src/my-app --container --out /tmp/my-app-plan-01
git apply --stat /tmp/my-app-plan-01/upgrade.patch
python3 upgrade.py verify /src/my-app --plan /tmp/my-app-plan-01 --out /tmp/my-app-recheck-01
python3 upgrade.py apply /src/my-app --plan /tmp/my-app-plan-01
git -C /src/my-app diff --cached
```

Each output directory must be new and outside the application repository. Plan snapshots clean, committed HEAD including committed Yarn configuration and workspace sources. Verify reconstructs the saved patch against its original commit. Apply requires a clean tree at that commit and checks the patch digest. Rerun plan after committing subsequent changes. Use a trusted application and trusted report directory; tests, install scripts and optional agent execute project code.

## Microsoft TypeScript React Starter

From the extracted `node-upgrader` directory, run the following against the 2017 starter:

```bash
work=$(mktemp -d)
repo="$work/typescript-react-starter"
git clone https://github.com/microsoft/TypeScript-React-Starter.git "$repo"
git -C "$repo" switch --detach 19c71f2c6a2b874b1b2bb28a8526b19185b8eece
python3 upgrade.py plan "$repo" --container --node 22 --out "$work/plan"
python3 upgrade.py verify "$repo" --plan "$work/plan" --out "$work/recheck"
python3 upgrade.py apply "$repo" --plan "$work/plan"
```

For this exact Git tree, planning scans the original lockfile, then migrates the candidate from React 15, react-scripts-ts and Enzyme to React 19, Redux 5, Vite, TypeScript 5 and Vitest with React Testing Library. The patch ports the original six test cases, preserves the build output directory and supplies a typecheck script. Use `--no-starter-migration` to keep the original stack and attempt ordinary dependency remediation. Other source trees use the ordinary workflow automatically. Keep the bundled patch and JavaScript helper next to `upgrade.py` for host and container runs.

## Runtime and dependency policy

The default target is the nearest supported LTS in the bundled November 2026 schedule, considering simple numeric .nvmrc, .node-version or engines.node declarations. With no usable major hint it starts at 22. Override unusual ranges, aliases or deployment-specific requirements with --node. Supply an updated upstream nodejs/Release schedule.json using --node-schedule as new LTS lines appear. The run records the exact installed Node in .nvmrc and updates an incompatible root engines.node constraint. Inspect other pins in CI and deployment files.

Corepack uses the packageManager pin; an unpinned Classic lock defaults to 1.22.22. For ambiguous modern lockfiles supply an exact --yarn-version. Yarn may migrate the lockfile format when crossing generations. The fixer chooses compatible advisory fixes for direct and transitive packages. The fallback uses Trivy's fixed versions for direct manifest dependencies where the two advisory feeds differ. On Yarn Classic it also re-resolves vulnerable lock entries whose declared registry range admits the suggested fix. Yarn regenerates the lockfile and Trivy checks the resulting graph. For remaining findings, remaining.txt lists every advisory and a shortest dependency path when the inventory provides one. A blocked transitive fix can require upgrading its parent, agent assistance, or an upstream release. Package maintenance status beyond Node depends on upstream policy.

```bash
# Host execution. Set intentional app targets when changing React/TypeScript release lines.
python3 upgrade.py plan /src/my-app --out /tmp/app-react-upgrade \
  --node 24 --target react@19.2.0 --target react-dom@19.2.0 \
  --target typescript@5.9.3 --repairs 2

# Include LOW. Default MEDIUM covers MEDIUM, HIGH and CRITICAL.
python3 upgrade.py plan /src/my-app --out /tmp/app-all --severity all

# Opt in to re-resolving an npm project with Yarn. Review the complete new graph.
python3 upgrade.py plan /src/my-app --out /tmp/app-yarn \
  --source-lock npm --yarn-version 4.10.3
```

Example package versions illustrate exact target syntax. Select the versions you intend to validate. --target applies to existing root dependencies. --allow-major-fixes permits the fixer to cross dependency ranges. Without explicit targets, the tool focuses on security updates and runtime compatibility. It does not indiscriminately raise React or TypeScript to the newest major. For pnpm conversion use --source-lock pnpm and translate pnpm-specific workspace/catalog settings first. For competing root lockfiles select the authoritative source explicitly. npm/pnpm conversion starts from manifest constraints and replaces its selected lockfile. Mixed independent projects and Git submodules require a separate migration.

## Verification and repair

The default gate covers MEDIUM, HIGH and CRITICAL in the selected root Yarn lockfile, including dev dependencies. --severity LOW or all includes all four standard severities. HIGH includes HIGH and CRITICAL. CRITICAL selects only CRITICAL. Trivy UNKNOWN is outside these four levels. The registry updater maps MEDIUM to its moderate severity. The final decision uses Trivy with an empty ignore file so project .trivyignore entries cannot hide selected findings. An empty scanner inventory, unfixed selected finding, missing test or build, nonzero command result, timeout, or failed startup probe fails the plan. The output directory retains diagnostics. A successful HTTP probe requires a 2xx response from the configured loopback endpoint on a previously free port. The process group is stopped after the probe. Choose a health route that actually represents application readiness.

Scripts run via Corepack Yarn, optionally scoped to one workspace. The CLI runs typecheck when that script exists, then test, build and start (or dev). Use non-watch CI scripts and supply required service configuration. Vite startup gets the health port automatically for a plain vite script. For other launchers use explicit arguments if they ignore PORT.

```bash
python3 upgrade.py plan /src/frontend --out /tmp/frontend-check \
  --workspace @company/web --test-script test:ci --build-script build \
  --start-script dev --health http://127.0.0.1:4173/ready \
  --start-arg=--port --start-arg=4173 --startup-timeout 90
```

--repairs 2 enables two repair attempts after migration or verification failures. The default agent command is codex exec --sandbox workspace-write. Install and authenticate Codex in the execution environment first. The base Docker image contains the migration tools and does not include an agent. Extend it for containerized repairs. Use --agent to select a wrapper for your approved local model or enterprise agent. It receives the bundled SKILL.md instructions, selected targets, error and diagnostic tails as one final argument. The runner repeats the gates after each repair. With zero repairs, it runs entirely without a model. Registry/bootstrap and missing prerequisite errors are reported directly.

## Internal-only packages, scanners and agents

A registry URL controls npm metadata and advisory requests. Other traffic sources include old tarball URLs, Git dependencies, arbitrary install/test scripts, nvm downloads, Trivy DB updates and agent inference. Internal mode therefore runs the candidate on a Docker **internal bridge**, checks that network before each run, and disables automatic image pulls. Provision an internal-only registry or reverse proxy, Node distribution mirror and Trivy DB mirror reachable on that bridge. Allow only approved services on it; a general-purpose outbound proxy on the bridge would defeat isolation. The tool rewrites standard Classic public registry tarball prefixes to the configured registry path in the candidate. Custom public URLs or dependencies unavailable in the mirror fail closed.

```bash
# One-time topology setup. Your mirror services must also be attached to this bridge.
docker network create --internal upgrade-internal
export UPGRADE_INTERNAL_NETWORK=upgrade-internal
export UPGRADE_NODE_MIRROR=https://node-mirror.example.internal/dist
export UPGRADE_TRIVY_DB=registry.example.internal/security/trivy-db:2
export UPGRADE_IMAGE=node-upgrader:local

python3 upgrade.py plan /src/my-app --out /tmp/app-internal \
  --registry https://packages.example.internal/repository/npm-group/ \
  --env-file /etc/node-upgrader/worker.env

python3 upgrade.py verify /src/my-app --plan /tmp/app-internal \
  --out /tmp/app-internal-recheck --env-file /etc/node-upgrader/worker.env
```

The npm mirror must implement bulk advisories and serve the pinned tools, Yarn distributions, dependency metadata and tarballs. The Node mirror must serve the Node release index, archives and checksums. With no --trivy-db, internal mode uses a preloaded Trivy cache and disables DB downloads. Set TRIVY_CACHE_DIR to an appropriate writable preloaded location in your runner image. Keep that DB current. Configure your mirror to serve private CA chains trusted by the image; set NODE_EXTRA_CA_CERTS to the in-image PEM path where needed.

Use NPM_TOKEN in a protected Docker env file when the mirror needs authentication. The worker sets up registry-scoped npm credentials and Corepack/Yarn token variables. Reach private build services and an internal agent endpoint through the same network. Keep private configuration and diagnostics local. The supplied Dockerfile uses public sources at **image build time**. For disconnected builds, provision the image through your internal base image, APT, Trivy and nvm mirrors first. Runtime uses only the local image. Do not pass secrets in URLs, command arguments or tracked manifests.

## Scope

A passing plan covers the selected lockfile, scanner database, scripts and health URL. React or TypeScript migrations requiring source edits use the opt-in repair loop. Replacing an abandoned package may still require an engineer's decision. Nested independent lockfiles, other applications in a monorepo, browser workflows and infrastructure services are outside the default gates. Run separate plans for each app that needs validation.
