# Local demo testing

Use this runbook to reproduce the browser-to-transformer journey with a repository test fixture and collect evidence for the [semester MVP plan](semester-mvp-plan.md). Copy the [demo evidence template](templates/demo-evidence.md) for each run.

## Set up both repositories

Use separate terminals from the roots of [hsds-transformer](https://github.com/stevensblueprint/hsds-transformer) and [hsds-transformer-ui](https://github.com/stevensblueprint/hsds-transformer-ui). Start with clean checkouts and record `git rev-parse HEAD` in each. The commands below use Bash, Python 3.13, uv 0.11.21, Node 22.23.5 and npm 11.19.0. Provision the locked dependencies and Chromium before switching to an offline environment.

In the backend checkout, follow the [pinned dependency setup](../README.md#dependency-setup). Install and start the API:

```bash
uv sync --locked --extra api
uv run --locked --extra api uvicorn src.api.app:app --host 127.0.0.1 --port 8000
```

From another terminal, confirm liveness. Expect HTTP 200 with `"status":"ok"`.

```bash
curl --fail --silent --show-error http://localhost:8000/health
```

The backend's focused API regression can run separately without the dev server. It exercises CSV/JSON ZIP responses, liveness, and error handling.

```bash
uv run --locked --extra api python -m pytest tests/test_api_transform.py -v
```

In the UI checkout, install and start the UI using its [pinned setup](https://github.com/stevensblueprint/hsds-transformer-ui/blob/da35fff09afa5e6346f6a7c40356c9c2b1069508/README.md). The commands assume `nvm` is available. Open the exact browser origin `http://localhost:5173` because backend CORS allows that origin. `VITE_API_URL` is public client configuration.

```bash
nvm install
nvm use
npm install --global npm@11.19.0
npm ci
npx playwright install chromium
VITE_API_URL=http://localhost:8000 npm run dev -- --host localhost --port 5173 --strictPort
```

## Real browser-to-API smoke

Use the bundled `orgs.json` and its supplied mapping via **Need a working repository input? → Use repository JSON**. This upstream test fixture differs from Demo A's `clean_orgs.csv` and Demo B's five-defect fixture. Use only repository test inputs or purpose-built synthetic fixtures.

1. Inspect the source and mapping. Mark pending rows reviewed, select **Approve mapping**, then **Run transformation**. Confirm one real `POST /transform` returns HTTP 201 and the returned `organization_1.json` includes “Test Organization.”
2. Select **Review current mapping → Inspect source values → Correct source values**. Change the source name to “Reviewed Organization,” enter a reason, review the proposed change, and approve it. Confirm the new source version requires fresh mapping approval.
3. Review and approve the current mapping and rerun. Confirm another real HTTP 201, the changed name and preserved fields in the returned JSON, and the earlier output still available for comparison in the session.
4. Use **Download output ZIP** and record its member list and integrity check. Inspect the returned JSON against fixture expectations. Browser previews are bounded. **Download current inputs** can retain the source and mappings if needed. The browser's approval receipt and history are session-local.

With both servers running, the existing [UI smoke script](https://github.com/stevensblueprint/hsds-transformer-ui/blob/da35fff09afa5e6346f6a7c40356c9c2b1069508/scripts/verify-local-transform.mjs) exercises this flow. Run it from a disposable UI checkout because it writes under `docs/evidence/interactions/` and can overwrite tracked evidence. Record HTTP statuses from the actual requests or API logs and inspect the downloaded archive separately.

```bash
node scripts/verify-local-transform.mjs
python3 -m zipfile -t docs/evidence/interactions/actual-corrected-output.zip
```

## Mocked browser tests and MVP acceptance

Run `npm run test:e2e` from the UI checkout separately. Playwright starts its own UI server and the browser suite stubs HTTP. Stop the manual UI server first to avoid a port collision. Report these checks as mocked browser evidence.

The earlier local walkthrough reported real HTTP 201 responses, a reviewed correction and rerun, a ZIP download, and UI hot reload. Its recorded checkout pair was UI `da35fff09afa5e6346f6a7c40356c9c2b1069508` and API `6486294a7aac8fbce1bb4e021fe6e810c1f335df`. The [checked-in UI verification](https://github.com/stevensblueprint/hsds-transformer-ui/blob/da35fff09afa5e6346f6a7c40356c9c2b1069508/docs/verification.md) records a real local smoke and a separate ZIP CRC check for that fixture. Its backend used existing installed dependencies.

For MVP acceptance use the two fixtures, approval guards, output comparison, defect counts, and pinned validator described in the [MVP plan](semester-mvp-plan.md). The browser smoke proves local transport and the observed JSON correction journey. Five-defect diagnostics, schema compliance, deployment, and production readiness require their own evidence.
