# upgrade-react-18.py
```
def run(repo, *args, capture=False):
    click.echo("+ " + shlex.join(args), err=True)
    try:
        return subprocess.run(
            args, cwd=repo, check=True, text=True,
            stdout=subprocess.PIPE if capture else None,
            env={**os.environ, "CI": "true", "COREPACK_ENABLE_AUTO_PIN": "0"},
        ).stdout
    except FileNotFoundError as exc:
        raise click.ClickException(f"Missing command: {args[0]}") from exc
    except subprocess.CalledProcessError as exc:
        raise click.ClickException(f"{args[0]} exited {exc.returncode}. See output above.") from exc


@click.command(context_settings={"show_default": True})
@click.argument("repo", type=click.Path(exists=True, file_okay=False, path_type=Path))
@click.option("--apply", is_flag=True, help="Execute. Default is a read-only plan.")
@click.option("--stage", type=click.Choice(["all", "node", "react", "deps"]), default="all")
@click.option("--test-script", default="test", help="Non-watching package.json test script.")
@click.option("--build-script", default="build")
@click.option("--smoke-script", help="Final finite package.json startup/health check.")
@click.option("--entry", help="Single legacy client entry file to migrate to createRoot.")
@click.option("--types-dir", type=str, help="Source directory for the React 18 types recipe (opt-in).")
def main(repo, apply, stage, test_script, build_script, smoke_script, entry, types_dir):
    """Migrate REPO to Node 22, React 18, and in-range dependency updates."""
    repo = repo.resolve()
    try:
        manifest = json.loads((repo / "package.json").read_text())
        classic = "# yarn lockfile v1" in (repo / "yarn.lock").read_text()[:256]
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    if not classic or "workspaces" in manifest:
        raise click.ClickException("Expected a single-package app with a Yarn Classic lockfile.")
    sections = ("dependencies", "devDependencies", "optionalDependencies")
    targets = {}
    for name in ("react", "react-dom", "@types/react", "@types/react-dom",
                 "react-test-renderer", "@types/react-test-renderer"):
        for section in sections:
            if name in manifest.get(section, {}):
                targets[name] = section
    if not {"react", "react-dom"} <= targets.keys():
        raise click.ClickException("Expected direct react and react-dom dependencies.")
    scripts = manifest.get("scripts", {})
    for script in filter(None, (test_script, build_script, smoke_script)):
        if script not in scripts:
            raise click.ClickException(f"Missing package.json script: {script}")
    if entry:
        path = (repo / entry).resolve()
        if not path.is_file() or repo not in path.parents or path.suffix not in {".js", ".jsx", ".ts", ".tsx"}:
            raise click.ClickException("Select a JS/TS entry file inside the repository.")
    for directory in filter(None, (types_dir,)):
        path = (repo / directory).resolve()
        if not path.is_dir() or repo not in path.parents:
            raise click.ClickException("Select a source subdirectory inside the repository.")
    if types_dir and "@types/react" not in targets:
        raise click.ClickException("--types-dir requires a direct @types/react dependency.")
    stages = ["node", "react", "deps"] if stage == "all" else [stage]
    if (entry or types_dir) and "react" not in stages:
        raise click.ClickException("Codemod options require --stage react or all.")
    for step in stages:
        click.echo({
            "node": "Node: pin active Node 22 and Yarn 1.22.22; frozen install.",
            "react": "React: set major 18 for " + ", ".join(targets) + "; install.",
            "deps": "Dependencies: refresh versions within manifest ranges; frozen install.",
        }[step])
    if entry:
        click.echo(f"Migrate the client root in {entry}")
    if types_dir:
        click.echo(f"Apply types-react-codemod preset-18 to {types_dir}")
    checks = [test_script, build_script]
    if "typecheck" in scripts:
        checks.insert(0, "typecheck")
    click.echo("After each stage: " + ", ".join(checks) + ".")
    if smoke_script:
        click.echo(f"Final check: {smoke_script}")
    if not apply:
        return

    version = run(repo, "node", "--version", capture=True).strip()
    if not version.startswith("v22."):
        raise click.ClickException("Activate Node 22 first, e.g. nvm install 22 && nvm use 22.")
    yarn = ("corepack", "yarn@1.22.22")
    if run(repo, *yarn, "--version", capture=True).strip() != "1.22.22":
        raise click.ClickException("Expected Yarn Classic 1.22.22.")
    for step in stages:
        click.echo(f"Running {step} stage", err=True)
        if step == "node":
            run(repo, "npm", "pkg", "set", "engines.node=22.x", "packageManager=yarn@1.22.22")
            (repo / ".nvmrc").write_text(version + "\n")
            run(repo, *yarn, "install", "--frozen-lockfile", "--force", "--production=false", "--non-interactive")
        elif step == "react":
            run(repo, "npm", "pkg", "set", *(f"{section}.{name}=^18.0.0" for name, section in targets.items()))
            run(repo, *yarn, "install", "--production=false", "--non-interactive")
            if entry:
                with tempfile.TemporaryDirectory() as tmp:
                    transform = Path(tmp) / "client-root.cjs"
                    transform.write_text(ROOT_TRANSFORM)
                    run(repo, "npx", "--yes", "jscodeshift@17.4.0", "--run-in-band",
                        "--fail-on-error", "--parser", "tsx" if entry.endswith((".ts", ".tsx")) else "babel",
                        "--extensions", "js,jsx,ts,tsx", "-t", str(transform), str((repo / entry).resolve()))
            if types_dir:
                run(repo, "npx", "--yes", "types-react-codemod@3.5.3", "preset-18",
                    str((repo / types_dir).resolve()), "--yes")
        else:
            run(repo, *yarn, "upgrade", "--non-interactive")
            run(repo, *yarn, "install", "--frozen-lockfile", "--production=false", "--non-interactive")
        if step != "node":
            run(repo, "node", "-e", """
const versions = ['react', 'react-dom'].map(p => require(p + '/package.json').version);
if (!versions[0].startsWith('18.') || versions[0] !== versions[1]) {
  throw new Error('Expected matching React 18 packages, found ' + versions.join(', '));
}
""".strip())
        for script in checks:
            run(repo, *yarn, "run", script)
    if smoke_script:
        run(repo, *yarn, "run", smoke_script)


if __name__ == "__main__":
    main()

```


# use

```
cd /src/my-app
git switch -c chore/node22-react18

nvm install 22
nvm use 22

python3 -m venv ~/.venvs/react-upgrade
~/.venvs/react-upgrade/bin/pip install click

upgrade() {
  ~/.venvs/react-upgrade/bin/python ~/Downloads/upgrade_react18.py "$@"
}

# Preview the stages without changing files
upgrade .

# Apply them, including the client entry-point migration
```
upgrade . --apply --entry src/index.tsx
