#!/usr/bin/env python3
"""Plan, verify and apply Yarn application upgrades."""
from collections import deque
import datetime as dt
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import socket
import subprocess as sp
import sys
import tempfile
import time
from urllib.parse import urlsplit

import click

HERE = Path(__file__).resolve().parent
STARTER_TREE = "a24106877b9c2031e7435b520914b9b5b05179cf"
STARTER_PATCH = HERE / "typescript-react-starter.patch"
PUBLIC = "https://registry.npmjs.org"
LEVELS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
AUDIT = dict(zip(LEVELS, ("low", "moderate", "high", "critical")))
VERSION = r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
PATH = click.Path(path_type=Path)
REPO = click.Path(exists=True, file_okay=False, path_type=Path)
# Official release lines as of November 2026. Expired entries drop out automatically.
LTS = {22: "2027-04-30", 24: "2028-04-30", 26: "2029-04-30"}


def fail(message):
    raise click.ClickException(message)


def git(repo, *args, raw=False):
    result = sp.run(["git", "-C", repo, *args], check=True, stdout=sp.PIPE)
    return result.stdout if raw else result.stdout.decode().strip()


def clean(repo):
    if Path(git(repo, "rev-parse", "--show-toplevel")).resolve() != repo:
        fail("Pass the Git root containing package.json and yarn.lock.")
    if git(repo, "status", "--porcelain"):
        fail("Commit or stash pending changes before planning or applying.")


def read(path):
    return json.loads(path.read_text())


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def stop(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        time.sleep(.15)
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.wait()


class Run:
    def __init__(self, repo, out, env, timeout):
        self.repo, self.out, self.env, self.timeout = repo, out, env, timeout

    def cmd(self, stage, args, *, cwd=None, capture=False):
        click.echo(stage, err=True)
        with tempfile.TemporaryFile() as buf, (self.out / "run.log").open("ab") as log:
            log.write(("\n[" + stage + "]\n").encode())
            log.flush()
            proc = sp.Popen(args, cwd=cwd or self.repo, env=self.env, stdout=buf if capture else log,
                            stderr=log if capture else sp.STDOUT, start_new_session=True)
            try:
                code = proc.wait(timeout=self.timeout)
            except sp.TimeoutExpired:
                fail(f"{stage} exceeded {self.timeout}s")
            finally:
                stop(proc)
                buf.seek(0)
                shutil.copyfileobj(buf, log)
            if code:
                fail(f"{stage} failed ({code}). See run.log.")
            if capture:
                buf.seek(0)
                return buf.read().decode().strip()


def toolchain(run, cfg, pkg):
    repo, env = run.repo, run.env
    pin = pkg.get("packageManager", "")
    if pin and not pin.startswith("yarn@"):
        fail(f"Manifest selects {pin}. A Yarn project is required.")
    nvmrc = repo / ".nvmrc"
    old = nvmrc.read_text().strip() if nvmrc.exists() else ""
    alt = repo / ".node-version"
    if not old and alt.is_file():
        old = alt.read_text().strip()
    major = cfg["node"]
    if major == "auto":
        first = re.fullmatch(r"v?(\d+)(?:\.\d+){0,2}", old)
        floor = int(first[1]) if first else 0
        engine = re.fullmatch(r"(?:>=|[~^=])?v?(\d+)(?:\.(?:\d+|x|\*)){0,2}", pkg.get("engines", {}).get("node", ""))
        if engine:
            floor = max(floor, int(engine[1]))
        live = [int(k) for k, end in cfg.get("lts", LTS).items()
                if end > str(dt.date.today()) and int(k) >= floor]
        if not live:
            fail("Set --node to a supported release line for this project.")
        major = str(min(live))
    actual = run.cmd("Select Node with nvm", ["bash", "-c",
        'source "$NVM_DIR/nvm.sh" --no-use && nvm install -b "$1" >&2 && nvm which "$1"',
        "nvm", major], capture=True)
    node = Path(actual.splitlines()[-1])
    if not node.is_absolute() or not node.is_file():
        fail("nvm did not return an installed node binary.")
    tools = run.out / "tools"
    tools.mkdir(exist_ok=True)
    env["PATH"] = os.pathsep.join([str(tools / "node_modules/.bin"), str(node.parent), env["PATH"]])
    actual = run.cmd("Read selected Node", [node, "-p", "process.versions.node"], capture=True)
    nvmrc.write_text(actual + "\n")
    if alt.exists():
        alt.write_text(actual + "\n")
    run.cmd("Provision pinned upgrade tools", ["npm", "install", "--prefix", tools,
        "--ignore-scripts", "--no-audit", "--no-fund", "--package-lock=false",
        "--registry", cfg["registry"], "corepack@" + cfg["corepack"],
        "yarn-audit-fix@" + cfg["fixer"], "semver@7.7.3", "@yarnpkg/lockfile@1.1.0"], cwd=run.out)
    engines = pkg.get("engines", {})
    if engines.get("node") and sp.run(["node", tools / "node_modules/semver/bin/semver.js",
            "-r", engines["node"], actual], env=env, stdout=sp.DEVNULL).returncode:
        engines["node"] = "^" + actual.split(".")[0] + ".0.0"
        save(repo / "package.json", pkg)
    version = cfg["yarn"] or pin.removeprefix("yarn@")
    vendored = (repo / ".yarnrc.yml").exists() and re.search(
        r"(?m)^yarnPath\s*:", (repo / ".yarnrc.yml").read_text())
    if not version and vendored:
        match = re.search(r"(?m)^yarnPath\s*:\s*([^#\n]+)", (repo / ".yarnrc.yml").read_text())
        release = (repo / match[1].strip().strip("\"'")).resolve()
        if not release.is_relative_to(repo) or not release.is_file():
            fail("Cannot locate the project yarnPath. Supply --yarn-version.")
        version = run.cmd("Discover vendored Yarn", [node, release, "--version"], capture=True)
    if not version:
        if "# yarn lockfile v1" not in (repo / "yarn.lock").read_text()[:200]:
            fail("Unpinned modern Yarn project. Supply --yarn-version X.Y.Z.")
        version = "1.22.22"
    if not re.fullmatch(VERSION + r"(?:\+sha(?:224|256|384|512)\.[0-9a-fA-F]+)?", version):
        fail("Use an exact stable --yarn-version.")
    if version.startswith("1."):
        env["YARN_REGISTRY"] = cfg["registry"]
    else:
        env.pop("YARN_REGISTRY", None)
    if pkg.get("packageManager") != "yarn@" + version:
        pkg["packageManager"] = "yarn@" + version
        save(repo / "package.json", pkg)
    env["YARN_IGNORE_PATH"] = "1" if cfg["yarn"] else env.get("YARN_IGNORE_PATH", "0")
    run.cmd("Enable Corepack Yarn shim", ["corepack", "enable", "--install-directory",
            tools / "node_modules/.bin", "yarn"])
    installed = run.cmd("Verify Yarn pin", ["corepack", "yarn", "--version"], capture=True)
    if installed != version.split("+")[0]:
        fail(f"Project's yarnPath selects {installed}, expected {version}. Align yarnPath.")
    if cfg["yarn"] and (repo / ".yarnrc").exists():
        classic_rc = repo / ".yarnrc"
        text = classic_rc.read_text()
        classic_rc.write_text(re.sub(r"(?m)^\s*yarn-path\s+[^\n]+\n?", "", text))
    if cfg["yarn"] and vendored:
        # Keep future invocations consistent outside this process.
        rc = repo / ".yarnrc.yml"
        rc.write_text(re.sub(r"(?m)^yarnPath\s*:.*\n?", "", rc.read_text()))
    return actual, installed


def scan(run, label, levels, cfg, filename="yarn.lock"):
    dest = run.out / (label + ".json")
    args = ["trivy", "fs", "--scanners", "vuln", "--include-dev-deps", "--offline-scan", "--no-progress",
            "--skip-version-check", "--disable-telemetry", "--skip-dirs", "node_modules",
            "--list-all-pkgs", "--ignorefile", "/dev/null", "--severity", ",".join(levels), "--format", "json", "--output", dest]
    if cfg["db"]:
        args += ["--db-repository", cfg["db"]]
    elif cfg["internal"]:
        args.append("--skip-db-update")
    run.cmd("Trivy " + label, args + ["."])
    rows = [r for r in read(dest).get("Results", []) if r.get("Target", "").removeprefix("./") == filename]
    if not rows or not any(r.get("Packages") for r in rows):
        fail(f"Trivy did not inventory {filename}. Check scanner version and lock format.")
    return [v for row in rows for v in row.get("Vulnerabilities", [])]


def fixed_versions(findings):
    """Handle registry/Trivy feed disagreement using Trivy's first fixed stable releases."""
    fixes = {}
    for finding in findings:
        installed = finding.get("InstalledVersion", "")
        if not re.fullmatch(VERSION, installed):
            continue
        def key(v):
            return tuple(map(int, v.split(".")))
        choices = [v.strip() for v in finding.get("FixedVersion", "").split(",")]
        choices = [v for v in choices if re.fullmatch(VERSION, v) and key(v) > key(installed)]
        if choices:
            pair = (finding["PkgName"], installed)
            first = min(choices, key=key)
            fixes[pair] = max(first, fixes.get(pair, first), key=key)
    return fixes


def reconcile_direct(run, fixes, cfg):
    # Check each old range using npm's semver implementation. Preserve workspace,
    # alias, peer and protocol declarations and leave incompatible fixes to repair.
    semver = run.out / "tools/node_modules/semver/bin/semver.js"
    paths = git(run.repo, "ls-files", "-z", "--", "package.json", ":(glob)**/package.json", raw=True)
    changed = False
    for raw in paths.split(b"\0"):
        if not raw:
            continue
        path = run.repo / os.fsdecode(raw)
        pkg = read(path)
        edits = False
        for (name, old), new in fixes.items():
            for section in ("dependencies", "devDependencies", "optionalDependencies"):
                spec = pkg.get(section, {}).get(name)
                if not spec or any(n == name for n, _ in cfg["targets"]):
                    continue
                def accepts(version):
                    return sp.run(["node", semver, "-r", spec, version], env=run.env,
                                  stdout=sp.DEVNULL, stderr=sp.DEVNULL).returncode == 0
                if accepts(old) and (accepts(new) or cfg["allow_major_fixes"]):
                    pkg[section][name] = new
                    click.echo(f"Trivy direct fix: {name} {spec} -> {new}", err=True)
                    edits = True
        if edits:
            save(path, pkg)
            changed = True
    return changed


def finding_summary(report, findings):
    """Show a shortest known owner chain for each finding in the root Yarn inventory."""
    packages = [p for r in report["Results"] if r["Target"].removeprefix("./") == "yarn.lock"
                for p in r.get("Packages", [])]
    edges = {p["ID"]: p.get("DependsOn", []) for p in packages}
    roots = [p["ID"] for p in packages if p.get("Relationship") == "root"]
    queue = deque(roots)
    parents = dict.fromkeys(roots)
    while queue:
        parent = queue.popleft()
        for child in edges.get(parent, []):
            if child not in parents:
                parents[child] = parent
                queue.append(child)
    lines = []
    for v in findings:
        line = (f"{v['Severity']} {v['PkgName']} {v['InstalledVersion']} "
                f"{v['VulnerabilityID']} fixed={v.get('FixedVersion') or 'unavailable'}")
        child = v.get("PkgID")
        chain = []
        while child in parents and parents[child] is not None:
            chain.append(child)
            child = parents[child]
        if chain:
            line += " via " + " > ".join(reversed(chain))
        lines.append(line)
    return lines


def smoke(run, args, url, seconds):
    target = urlsplit(url)
    if target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port:
        fail("Use an HTTP health URL with 127.0.0.1 and an explicit port.")
    with socket.socket() as guard:
        guard.bind((target.hostname, target.port))
    env = dict(run.env, PORT=str(target.port), HOST="127.0.0.1", BROWSER="none")
    with (run.out / "start.log").open("ab") as log:
        proc = sp.Popen(args, cwd=run.repo, env=env, stdout=log, stderr=sp.STDOUT,
                        start_new_session=True)
        try:
            until = time.monotonic() + seconds
            while proc.poll() is None and time.monotonic() < until:
                conn = http.client.HTTPConnection(target.hostname, target.port, timeout=1)
                try:
                    conn.request("GET", (target.path or "/") + ("?" + target.query if target.query else ""))
                    if 200 <= conn.getresponse().status < 300 and proc.poll() is None:
                        return
                except (OSError, http.client.HTTPException):
                    pass
                finally:
                    conn.close()
                time.sleep(.3)
            fail("Startup HTTP probe failed. See start.log.")
        finally:
            stop(proc)


def worker(repo, out, cfg):
    env = os.environ.copy()
    for key in list(env):
        if key.lower() == "npm_config_prefix":
            env.pop(key)
    registry = cfg["registry"]
    env.update(CI="true", NVM_DIR=env.get("NVM_DIR", str(Path.home() / ".nvm")),
               COREPACK_NPM_REGISTRY=registry, COREPACK_DEFAULT_TO_LATEST="0",
               npm_config_registry=registry,
               YARN_NPM_REGISTRY_SERVER=registry, YARN_NPM_AUDIT_REGISTRY=registry,
               YARN_ENABLE_TELEMETRY="0", COREPACK_ENABLE_AUTO_PIN="0")
    if cfg["mirror"]:
        env["NVM_NODEJS_ORG_MIRROR"] = cfg["mirror"]
    run = Run(repo, out, env, cfg["timeout"])
    pkg = read(repo / "package.json")
    lock = repo / "yarn.lock"
    source = cfg["source_lock"]
    files = {"npm": "package-lock.json", "pnpm": "pnpm-lock.yaml", "yarn": "yarn.lock"}
    existing = [name for name, file in files.items() if (repo / file).is_file()]
    if source == "auto":
        if existing != ["yarn"]:
            fail("Expected one Yarn lockfile. Choose --source-lock yarn, npm or pnpm explicitly.")
        source = "yarn"
    if source not in existing:
        fail(f"Missing selected source lockfile: {files[source]}")
    if source != "yarn" and lock.exists():
        fail("Both a source lock and yarn.lock exist. Resolve ownership before conversion.")
    if source == "pnpm" and (repo / "pnpm-workspace.yaml").exists() and not pkg.get("workspaces"):
        fail("Translate pnpm-workspace.yaml package patterns to Yarn workspaces before conversion.")
    if cfg["internal"] and lock.is_file() and not cfg.get("verify_only"):
        # Standard Classic tarball paths work with npm-compatible reverse proxies.
        data = lock.read_text()
        for origin in ("https://registry.yarnpkg.com/", "https://registry.npmjs.org/"):
            data = data.replace(origin, registry.rstrip("/") + "/")
        lock.write_text(data)
    levels = LEVELS[LEVELS.index(cfg["severity"]):]
    before = scan(run, "before", levels, cfg, files[source])
    if (not cfg.get("verify_only") and cfg.get("starter_migration", True)
            and git(repo, "rev-parse", "HEAD^{tree}") == STARTER_TREE):
        run.cmd("Migrate Microsoft TypeScript React Starter to React 19, Vite and Vitest",
                ["git", "apply", "--whitespace=nowarn", STARTER_PATCH])
        pkg = read(repo / "package.json")
    if source != "yarn":
        if not cfg["yarn"]:
            fail("Conversion needs an exact --yarn-version.")
        (repo / files[source]).unlink()
        pkg.pop("packageManager", None)
        save(repo / "package.json", pkg)
    node, yarn = toolchain(run, cfg, pkg)
    y = ["corepack", "yarn"]
    classic = yarn.startswith("1.")
    def install(frozen):
        args = ["--frozen-lockfile"] if classic else ["--immutable"]
        if not frozen and not classic:
            run.env["YARN_ENABLE_IMMUTABLE_INSTALLS"] = "false"
        run.cmd("Install locked dependencies" if frozen else "Resolve dependencies",
                y + ["install"] + (args if frozen else []))
    def migrate():
        pkg = read(repo / "package.json")
        for name, version in cfg["targets"]:
            sections = [s for s in ("dependencies", "devDependencies", "optionalDependencies",
                                    "peerDependencies") if name in pkg.get(s, {})]
            if not sections:
                fail(f"{name} is absent from the root manifest. Target an existing root dependency.")
            for section in sections:
                pkg[section][name] = version
        if cfg["targets"]:
            save(repo / "package.json", pkg)
        install(False)
        run.cmd("Remediate direct and transitive dependencies",
                ["yarn-audit-fix", "--registry", registry, "--audit-level",
                 AUDIT[levels[0]], "--engines.node"] + (["--force"] if cfg["allow_major_fixes"] else []))
    def verify():
        install(True)
        pkg = read(repo / "package.json")
        if pkg.get("packageManager", "").split("+")[0] != "yarn@" + yarn or (repo / ".nvmrc").read_text().strip() != node:
            fail("Candidate toolchain pins changed during repair.")
        for name, version in cfg["targets"]:
            if version not in [pkg.get(s, {}).get(name) for s in ("dependencies","devDependencies","optionalDependencies","peerDependencies")]:
                fail(f"Candidate lost requested target {name}@{version}")
        findings = scan(run, "after", levels, cfg)
        if findings and not cfg.get("verify_only"):
            fixes = fixed_versions(findings)
            changed = reconcile_direct(run, fixes, cfg)
            if classic and fixes:
                choices = out / "classic-fixes.json"
                save(choices, [dict(name=name, old=old, fixed=new) for (name, old), new in fixes.items()])
                count = run.cmd("Refresh compatible vulnerable Yarn Classic entries",
                                ["node", HERE / "refresh-classic.cjs", out / "tools", choices], capture=True)
                changed = changed or int(count) > 0
            if changed:
                install(False)
                install(True)
                findings = scan(run, "after", levels, cfg)
        if findings:
            summary = finding_summary(read(out / "after.json"), findings)
            (out / "remaining.txt").write_text("\n".join(summary) + "\n")
            fail(f"{len(findings)} selected findings remain. Full dependency paths in remaining.txt.\n"
                 + "\n".join(summary[:10]))
        commands = y + (["workspace", cfg["workspace"]] if cfg["workspace"] else [])
        app = pkg
        if cfg["workspace"]:
            paths = git(repo, "ls-files", "-z", "--", ":(glob)**/package.json", raw=True)
            matches = [read(repo / os.fsdecode(p)) for p in paths.split(b"\0") if p]
            app = next((m for m in matches if m.get("name") == cfg["workspace"]), {})
        scripts = app.get("scripts", {})
        typecheck = cfg["typecheck_script"] or ("typecheck" if "typecheck" in scripts else None)
        for script in filter(None, (typecheck, cfg["test"], cfg["build"])):
            run.cmd("Run " + script, commands + ["run", script])
        start = cfg["start"] or ("start" if "start" in scripts else "dev")
        args = list(cfg["start_args"])
        if re.match(r"^vite(?:\s|$)", scripts.get(start, "")) and not args:
            args = ["--host", "127.0.0.1", "--port", str(urlsplit(cfg["health"]).port), "--strictPort"]
        smoke(run, commands + ["run", start, *args], cfg["health"], cfg["startup_timeout"])
    migrated = bool(cfg.get("verify_only"))
    refresh_lock = False
    for attempt in range(cfg["repairs"] + 1):
        try:
            if not migrated:
                migrate()
                migrated = True
            if refresh_lock:
                install(False)
                refresh_lock = False
            verify()
            break
        except (click.ClickException, OSError) as exc:
            if attempt >= cfg["repairs"]:
                raise
            logs = []
            for name in ("run.log", "start.log"):
                path = out / name
                if path.exists():
                    with path.open("rb") as f:
                        f.seek(max(0, path.stat().st_size - 4000))
                        logs.append(f.read().decode(errors="replace"))
            prompt = (HERE / "SKILL.md").read_text() + "\nUpgrade context: " + json.dumps({
                "node": node, "yarn": yarn, "severity": levels, "registry": registry,
                "targets": cfg["targets"], "failure": str(exc)}) + "\n" + "\n".join(logs)
            run.cmd("Agent repair " + str(attempt + 1), shlex.split(cfg["agent"]) + [prompt])
            refresh_lock = migrated
    save(out / "verified.json", dict(node=node, yarn=yarn, severities=levels,
         original_findings=len(before), remaining_findings=0, startup=cfg["health"]))


def dispatch(candidate, out, cfg, env_file):
    try:
        launch(candidate, out, cfg, env_file)
    finally:
        shutil.rmtree(out / "tools", ignore_errors=True)


def launch(candidate, out, cfg, env_file):
    if cfg["internal"]:
        info = json.loads(sp.check_output(["docker", "network", "inspect", cfg["network"]]))[0]
        if not info["Internal"] or info["Driver"] != "bridge":
            fail("Expected a Docker bridge created with --internal.")
    if cfg["internal"] or cfg.get("container"):
        args = ["docker", "run", "--rm", "--pull=never", "--network", cfg.get("network") or "bridge",
                "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user", f"{os.getuid()}:{os.getgid()}",
                "-e", "HOME=/tmp/upgrade-home", "-v", f"{candidate}:/app:rw",
                "-v", f"{out}:/report:rw", "-v", f"{HERE / 'upgrade.py'}:/upgrader/upgrade.py:ro", "-v", f"{HERE / 'SKILL.md'}:/upgrader/SKILL.md:ro", "-w", "/app"]
        for resource in (STARTER_PATCH, HERE / "refresh-classic.cjs"):
            args += ["-v", f"{resource}:/upgrader/{resource.name}:ro"]
        if env_file:
            args += ["--env-file", env_file]
        result = sp.run(args + [cfg["image"], "python3", "/upgrader/upgrade.py", "_worker", "/app", "/report"])
        if result.returncode:
            fail(f"Container exited with status {result.returncode}. See the worker error above and reports in {out}.")
    else:
        worker(candidate, out, cfg)


@click.group()
def cli():
    """Rehearse a Yarn migration and apply its verified patch."""


@cli.command()
@click.argument("repo", type=REPO)
@click.option("--out", type=PATH, required=True, help="New report directory outside the repo.")
@click.option("--node", default="auto", show_default=True, help="LTS major or exact stable Node version.")
@click.option("--node-schedule", type=click.Path(exists=True, dir_okay=False, path_type=Path),
              help="Local nodejs/Release schedule.json for newly supported LTS majors.")
@click.option("--yarn-version", "yarn", help="Exact target Yarn version. Defaults to project pin.")
@click.option("--starter-migration/--no-starter-migration", default=True,
              help="Modernize the recognized Microsoft TypeScript React Starter snapshot.")
@click.option("--source-lock", type=click.Choice(["auto","yarn","npm","pnpm"]), default="auto",
              help="Explicit npm/pnpm conversion re-resolves the graph with Yarn.")
@click.option("--target", multiple=True, help="Root dependency upgrade, e.g. typescript@5.9.3. Repeatable.")
@click.option("--severity", type=click.Choice(["all", *LEVELS], case_sensitive=False), default="MEDIUM",
              show_default=True, help="Minimum severity. LOW or all includes every standard severity.")
@click.option("--registry", default=PUBLIC, show_default=True)
@click.option("--container", is_flag=True, help="Run the public workflow using the prepared Docker image.")
@click.option("--internal-network", envvar="UPGRADE_INTERNAL_NETWORK", help="Docker internal bridge with mirror endpoints.")
@click.option("--image", envvar="UPGRADE_IMAGE", default="node-upgrader:local", show_default=True)
@click.option("--env-file", type=click.Path(exists=True,dir_okay=False,path_type=Path),
              help="Docker environment file for internal credentials and agent configuration.")
@click.option("--node-mirror", "mirror", envvar="UPGRADE_NODE_MIRROR", help="nvm-compatible Node distribution base URL.")
@click.option("--trivy-db", "db", envvar="UPGRADE_TRIVY_DB", help="Trivy DB OCI reference, including tag.")
@click.option("--fixer", default="11.1.0", show_default=True)
@click.option("--corepack", default="0.36.0", show_default=True)
@click.option("--allow-major-fixes", is_flag=True, help="Allow the fixer to cross declared ranges; all gates still apply.")
@click.option("--typecheck-script", help="Explicit Yarn typecheck script. Defaults to typecheck if defined.")
@click.option("--workspace", help="Yarn workspace name for test, build and start scripts.")
@click.option("--test-script", "test", default="test", show_default=True)
@click.option("--build-script", "build", default="build", show_default=True)
@click.option("--start-script", "start", help="Defaults to start when present at root, otherwise dev.")
@click.option("--start-arg", "start_args", multiple=True, help="Argument forwarded to start script. Repeatable.")
@click.option("--health", default="http://127.0.0.1:3000/", show_default=True)
@click.option("--timeout", type=click.IntRange(1), default=900, show_default=True)
@click.option("--startup-timeout", type=click.IntRange(1), default=60, show_default=True)
@click.option("--repairs", type=click.IntRange(0, 5), default=0, show_default=True,
              help="Agent repair attempts. Enable to send diagnostics to the configured agent.")
@click.option("--agent", default="codex exec --sandbox workspace-write",
              help="Executable plus options; receives one final prompt argument in the candidate checkout.")
def plan(repo, out, target, internal_network, container, image, env_file, **cfg):
    """Dry run against committed HEAD. Tests and startup run in a disposable clone."""
    repo, out = repo.resolve(), out.resolve()
    clean(repo)
    if out.is_relative_to(repo) or out.exists():
        fail("--out must be a new directory outside the target repository.")
    registry = cfg["registry"].rstrip("/")
    cfg["registry"] = registry
    url = urlsplit(registry)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
        fail("Supply an HTTPS registry without embedded credentials.")
    cfg["internal"] = registry != PUBLIC or bool(internal_network)
    if cfg["internal"]:
        if not internal_network or not cfg["mirror"]:
            fail("Internal mode requires --internal-network and --node-mirror.")
    elif env_file and not container:
        fail("--env-file is for Docker. Export credentials for a host run.")
    schedule = cfg.pop("node_schedule")
    cfg["lts"] = LTS.copy()
    if schedule:
        today = str(dt.date.today())
        cfg["lts"] = {int(k[1:]): row["end"] for k, row in read(schedule).items()
                      if re.fullmatch(r"v\d+", k) and isinstance(row.get("lts"), str)
                      and row["lts"] <= today < row["end"]}
    if cfg["node"] != "auto" and not re.fullmatch(r"\d+(?:\.\d+\.\d+)?", cfg["node"]):
        fail("Use auto, a Node major or an exact release.")
    if cfg["node"] != "auto":
        line = int(cfg["node"].split(".")[0])
        if line not in cfg["lts"] or cfg["lts"][line] <= str(dt.date.today()):
            fail("Select a Node line that is still supported.")
    for key in ("fixer", "corepack"):
        if not re.fullmatch(VERSION, cfg[key]):
            fail(f"--{key} requires an exact version.")
    cfg["targets"] = []
    for item in target:
        name, sep, version = item.rpartition("@")
        if not sep or not re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+", name) or not re.fullmatch(VERSION, version):
            fail("--target expects name@X.Y.Z.")
        cfg["targets"].append((name, version))
    cfg["severity"] = "LOW" if cfg["severity"].lower() == "all" else cfg["severity"].upper()
    base = git(repo, "rev-parse", "HEAD")
    out.mkdir(mode=0o700, parents=True)
    cfg.update(network=internal_network, container=container, image=image)
    save(out / "settings.json", cfg)
    with tempfile.TemporaryDirectory(prefix="yarn-upgrade-") as tmp:
        candidate = Path(tmp) / "app"
        sp.run(["git", "clone", "--quiet", "--no-local", "--no-checkout", repo, candidate], check=True)
        git(candidate, "checkout", "--quiet", "--detach", base)
        git(candidate, "remote", "remove", "origin")
        if git(candidate, "ls-files", "--stage").startswith("160000") or (candidate / ".gitmodules").exists():
            fail("This release expects application source without Git submodules.")
        with (candidate / ".git/info/exclude").open("a") as f:
            f.write("\nnode_modules/\ndist/\nbuild/\ncoverage/\n.next/\n.yarn/unplugged/\n.yarn/install-state.gz\n.pnp.cjs\n.pnp.loader.mjs\n.env\n.env.local\n")
        dispatch(candidate, out, cfg, env_file)
        git(candidate, "add", "-A", "--", ".")
        patch = git(candidate, "diff", "--cached", "--binary", "--full-index", "--no-ext-diff", base, raw=True)
        (out / "upgrade.patch").write_bytes(patch)
        save(out / "plan.json", dict(base=base, sha256=hashlib.sha256(patch).hexdigest(),
                                     verified=read(out / "verified.json")))
        click.echo(git(candidate, "diff", "--cached", "--stat", base) or "No source changes")
    click.echo(f"Verified plan: {out}")


@cli.command(name="_worker", hidden=True)
@click.argument("repo", type=REPO)
@click.argument("out", type=REPO)
def inside(repo, out):
    home = Path.home()
    home.mkdir(parents=True, exist_ok=True)
    cfg = read(out / "settings.json")
    if cfg["internal"] and os.environ.get("NPM_TOKEN"):
        registry = cfg["registry"].rstrip("/") + "/"
        rc = home / ".npmrc"
        rc.write_text(f"registry={registry}\n//{registry.split('://', 1)[1]}:_authToken=" + "${NPM_TOKEN}\n")
        rc.chmod(0o600)
        os.environ["NPM_CONFIG_USERCONFIG"] = str(rc)
        os.environ.setdefault("COREPACK_NPM_TOKEN", os.environ["NPM_TOKEN"])
        os.environ.setdefault("YARN_NPM_AUTH_TOKEN", os.environ["NPM_TOKEN"])
    if not os.environ.get("NVM_DIR"):
        nvm = home / ".nvm"
        shutil.copytree("/opt/nvm", nvm, dirs_exist_ok=True)
    worker(repo, out, cfg)


def checked_patch(repo, directory):
    meta = read(directory / "plan.json")
    if meta["base"] != git(repo, "rev-parse", "HEAD"):
        fail("HEAD changed. Generate a fresh plan.")
    patch = (directory / "upgrade.patch").read_bytes()
    if hashlib.sha256(patch).hexdigest() != meta["sha256"]:
        fail("Patch differs from the verified plan.")
    return patch


@cli.command()
@click.argument("repo", type=REPO)
@click.option("--plan", "directory", required=True, type=REPO)
@click.option("--out", required=True, type=PATH)
@click.option("--env-file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
def verify(repo, directory, out, env_file):
    """Retest the saved patch from its base using a fresh install and current advisory data."""
    repo, out = repo.resolve(), out.resolve()
    patch = checked_patch(repo, directory)
    if out.exists() or out.is_relative_to(repo):
        fail("--out must be a new directory outside the target repository.")
    cfg = read(directory / "settings.json")
    previous = read(directory / "verified.json")
    cfg.update(node=previous["node"], yarn=None, source_lock="yarn", repairs=0, verify_only=True)
    out.mkdir(mode=0o700, parents=True)
    save(out / "settings.json", cfg)
    with tempfile.TemporaryDirectory(prefix="yarn-verify-") as temp:
        work = Path(temp) / "app"
        sp.run(["git", "clone", "--quiet", "--no-local", repo, work], check=True)
        git(work, "checkout", "--detach", "--quiet", read(directory / "plan.json")["base"])
        git(work, "remote", "remove", "origin")
        if patch:
            sp.run(["git", "-C", work, "apply", "--index", "-"], input=patch, check=True)
        dispatch(work, out, cfg, env_file)
        if git(work, "diff", "--name-only"):
            fail("Verification modified tracked source files. Review logs and regenerate the plan.")
    click.echo(f"Verified saved patch: {out}")


@cli.command()
@click.argument("repo", type=REPO)
@click.option("--plan", "directory", required=True, type=REPO)
def apply(repo, directory):
    """Apply the exact verified patch to its clean base, staged for review."""
    repo = repo.resolve()
    clean(repo)
    patch = checked_patch(repo, directory)
    if patch:
        for opts in (["--check"], []):
            sp.run(["git", "-C", repo, "apply", "--index", *opts, "-"], input=patch, check=True)
    click.echo("Applied verified plan." if patch else "Already up to date.")


cli.add_command(plan, "dry-run")


if __name__ == "__main__":
    try:
        cli()
    except (OSError, sp.CalledProcessError, ValueError, KeyError) as error:
        sys.exit(f"Upgrade failed: {error}")
