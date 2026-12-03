Use npm for this app and make the upgrade in this order: **baseline on Node 18 → convert the lockfile → jump directly to Node 24 → React 18.3 → React 19 → remaining dependencies**. Keep `yarn.lock` through the npm conversion. React 18.3 is the intermediate stop worth taking because it warns about APIs that React 19 removes. [npm Docs](https://docs.npmjs.com/cli/v12/commands/npm-install/?utm_source=chatgpt.com)

| Step | What I’d do | When to move on |
|---|---|---|
| **1. Establish the baseline** | Create an upgrade branch. On Node 18, run `yarn install --frozen-lockfile` for Yarn 1, or `yarn install --immutable` for Yarn 2+. Run the existing CI test command and production build. | You know which tests pass and whether any failures already exist. [Yarn](https://classic.yarnpkg.com/lang/en/docs/cli/install/?utm_source=chatgpt.com) |
| **2. Convert to npm on Node 18** | From the repo root, with `yarn.lock` present, run `npm install --package-lock-only`, then `npm ci`. If the project uses Yarn `resolutions`, patches, or private registry settings, carry those over first. Update scripts and CI that invoke Yarn. | Tests and build pass with npm. Commit `package-lock.json` and remove `yarn.lock` in that same commit. npm can use the Yarn lock as input, but still resolves its own dependency tree. [npm Docs](https://docs.npmjs.com/cli/v12/commands/npm-install/?utm_source=chatgpt.com) |
| **3. Move directly to Node 24** | Run `nvm install 24` and `nvm use 24`. Update `.nvmrc`, `engines.node` to `24.x`, and the Node version in CI and Docker where applicable. Run `npm ci`. Keep React at 17 while fixing any native module, bundler, or test-runner failures. | The React 17 app tests and builds on Node 24. Commit this checkpoint. |
| **4. Move React 17 to 18.3** | Run `npm install react@18.3 react-dom@18.3`. For TypeScript, update `@types/react` and `@types/react-dom` to major 18 in the same change. Switch `ReactDOM.render` to `createRoot`, or `hydrate` to `hydrateRoot` for SSR. | Tests and build pass. Start the app, exercise a main workflow, and fix the React deprecation warnings it produces. [React](https://react.dev/blog/2024/04/25/react-19-upgrade-guide?utm_source=chatgpt.com) |
| **5. Move React 18.3 to 19** | Run `npm install react@19 react-dom@19`. Move the React types to major 19 if used. Confirm the build uses the modern JSX transform. Run the codemods below and review their diff. | Tests, type checking, production build, and the same browser workflow pass. Commit the React 19 checkpoint. [React](https://react.dev/blog/2024/04/25/react-19-upgrade-guide?utm_source=chatgpt.com) |
| **6. Upgrade the remaining dependencies** | Run `npm outdated`, then use the interactive command below to select updates. Batch routine patch/minor updates. Take major updates one related family at a time, such as router, UI library, or test tooling. Run tests and build after each batch. | Each direct dependency is at its latest stable release compatible with Node 24 and React 19, or you know which package is holding it back. [npm Docs](https://docs.npmjs.com/cli/v8/commands/npm-outdated/?utm_source=chatgpt.com) |

**React 19 codemods** for step 5, from the app root. Adjust `./src` if your TypeScript sources live elsewhere. [React](https://react.dev/blog/2024/04/25/react-19-upgrade-guide?utm_source=chatgpt.com)

```bash
npx codemod@latest react/19/migration-recipe
npx types-react-codemod@latest preset-19 ./src   # TypeScript apps only
```

**Remaining dependency upgrades** for step 6. The first command previews available updates. The second lets you choose a batch and writes the selected ranges to `package.json`. [GitHub](https://github.com/raineorshine/npm-check-updates?utm_source=chatgpt.com)

```bash
npx npm-check-updates
npx npm-check-updates --interactive --format group --install never
npm install
```

**If npm reports `ERESOLVE` during either React upgrade**, read the package name in the error and check `npm view <package>@latest peerDependencies`. If an installed UI or testing library only supports React 17, edit its version **together with React, React DOM, and the React types** in `package.json`, then run one `npm install`. That avoids trying to install a temporarily incompatible combination. I’d resolve that conflict before using `--force` or `--legacy-peer-deps`.

**Final verification:** Run `npm update` to refresh dependencies within their allowed ranges, review the lockfile diff, then run `npm ci` and your full CI checks. Serve the **production build** and verify a direct page refresh plus one real workflow, such as signing in and saving a record. That catches routing, asset-path, and runtime configuration failures a passing unit suite can miss. [npm Docs](https://docs.npmjs.com/cli/v11/commands/npm-update/?utm_source=chatgpt.com)
