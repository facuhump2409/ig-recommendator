# IG Recommendator

The IG Editor app lives in [`ig-editor/`](ig-editor). Docker Compose builds the React frontend into the FastAPI image and serves both on `127.0.0.1:8001`.

To run it locally, set `OPENCLAW_TOKEN` in `ig-editor/.env` and run `docker compose up --build` from `ig-editor/`. The container reaches OpenClaw at `host.docker.internal:18789`.

To run the backend tests:

```sh
cd ig-editor/backend
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q
```

## How feed analysis works

Feed recommendations are driven by two inputs: the target vibe saved in **Perfil** and the latest valid snapshot of the current Instagram feed. Analysis is blocked until both exist. Each result records the vibe, snapshot, rubric version, and model it used, so changing the vibe affects only later analyses. Retries reuse the original vibe and snapshot.

Up to 10 photos are analyzed in parallel. Pairs of photos are scored independently against a fixed rubric: target-vibe fit (45%), technical quality (30%), and current-feed cohesion (25%). At the same time, one whole-set call views a numbered contact sheet of all photos to plan posting order, captions, and summary. The backend computes final scores, ranking, and inclusion deterministically. If some photos fail, the result is marked incomplete, is not saved, and can be retried without reanalyzing successful photos. Progress streams to the browser as NDJSON. The browser resizes photos to 1024 px before upload.

### Import a private Instagram export

In **Feed**, select **Importar ZIP** and choose an Instagram **HTML** export (up to 250 MB). The importer uses images referenced by the export's posts pages in their listed order, omitting exact duplicates and unreferenced media. It replaces the feed photo cache with metadata-stripped JPEGs in the configured data directory; the ZIP may be temporarily spooled during upload but is not retained. Captions and other account information are not imported. Keep the ZIP and data directory private.

Importing automatically starts a feed-profile analysis of all imported images. Check progress or errors in **Perfil**; future recommendations use the new snapshot only after every image has been analyzed. If analysis fails, the last valid snapshot remains active and can be retried with **Actualizar perfil**. Creating a snapshot sends the imported images to the configured OpenClaw vision service.

To obtain the ZIP, open Instagram → **Settings and privacy** → **Accounts Center** → **Your information and permissions** → **Download your information**. Choose the Instagram account, download information to your device, include posts/media, select HTML and request the download. When Instagram makes it available, download the ZIP without extracting it and import it in **Feed**. Menu names can vary by Instagram version.

New installations start with an editable travel-editorial vibe and a text-only initial profile, based on a local AI analysis and manual review of the 16 unique post images in the supplied export. No exported photos or captions are bundled. Import the ZIP to add the actual feed images and replace that summary with a fresh AI snapshot; existing saved vibes and snapshots are never overwritten by the defaults.

### OpenClaw setup

The app calls a dedicated OpenClaw agent, `ig-editor`, rather than the default agent. It has an empty workspace, no tools or skills, and no bootstrap context. It uses low thinking, fast mode, and `github-copilot/gpt-6.3-astra` with `github-copilot/gpt-6.2-sol` as fallback. Its model allowlist is `github-copilot/*`. Parallel analysis requires gateway-wide `agents.defaults.maxConcurrent` to be at least 6 (12 on the Pi). Defaults are set in `ig-editor/docker-compose.yml`, and these variables can override them: `OPENCLAW_AGENT`, `IG_FEED_MODEL`, `OPENCLAW_PHOTOS_PER_CALL`, `OPENCLAW_IMAGE_SIDE`, `OPENCLAW_MAX_CONCURRENCY`, and `OPENCLAW_TIMEOUT`.

```sh
openclaw agents add ig-editor --workspace ~/.openclaw/workspace-ig-editor --model github-copilot/gpt-6.3-astra --non-interactive
openclaw config set agents.entries.ig-editor.model '{"primary":"github-copilot/gpt-6.3-astra","fallbacks":["github-copilot/gpt-6.2-sol"]}' --strict-json
openclaw config set agents.entries.ig-editor.modelPolicy '{"allow":["github-copilot/*"]}' --strict-json
openclaw config set agents.entries.ig-editor.tools '{"deny":["*"]}' --strict-json
openclaw config set agents.entries.ig-editor.skills '[]' --strict-json
openclaw config set agents.entries.ig-editor.contextInjection '"never"' --strict-json
openclaw config set agents.entries.ig-editor.thinkingDefault '"low"' --strict-json
openclaw config set agents.entries.ig-editor.fastModeDefault true --strict-json
openclaw config set agents.defaults.maxConcurrent 12 --strict-json
```

The gateway stores every API call as a session that includes its images. As these sessions accumulate on the SD card, every gateway write slows down. A user-level timer deletes finished `ig-editor` sessions:

```sh
install -m 755 deploy/openclaw-session-cleanup.sh "$HOME/.local/share/ig-recommendator/openclaw-session-cleanup.sh"
install -m 644 deploy/ig-editor-openclaw-cleanup.service deploy/ig-editor-openclaw-cleanup.timer "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable --now ig-editor-openclaw-cleanup.timer
```

To return feed analysis to the previous model, set `IG_FEED_MODEL=github-copilot/gpt-5.6-luna` in `~/.config/ig-recommendator/deploy.env` and redeploy. To use the default agent, also set `OPENCLAW_AGENT=openclaw/default` and add the model to that agent's `modelPolicy.allow`. Stories still use the gateway's default agent and model.

## Raspberry Pi deployment

GitHub Actions runs the backend and frontend tests, then builds and verifies the app on ARM64 after each push to `master`. On success, it advances `deploy/pi`. A user-level systemd timer on the Pi checks that branch every minute and deploys a new commit with Docker Compose.

Dependabot pull requests targeting `master` are checked serially with the backend tests and ARM64 app build before being squash-merged. Validation combines the current `master` with the PR head rather than relying on GitHub's potentially stale PR base or merge ref. A scheduled scan also picks up existing open PRs and retries those that were blocked or changed during validation. Only same-repository Dependabot PRs are eligible; failing checks, conflicts, changed revisions, or branch protection can block a merge. GitHub's merge API cannot atomically verify the base SHA: if the base changes during the merge, the workflow reports the mismatch and does not dispatch deployment, but the merge itself must be reviewed. The merge job explicitly dispatches deployment because merges performed with `GITHUB_TOKEN` do not trigger the push workflow. Repository Actions settings must allow the workflow to request write permissions for contents and Actions; a failed deployment dispatch requires manually running **Deploy IG Editor**.

On the Pi, use a user with Docker access and a configured `github-personal` SSH alias. Create `~/.config/ig-recommendator/deploy.env` with mode `0600` and set `OPENCLAW_TOKEN` and `IG_EDITOR_DATA_DIR` to the existing data directory's absolute path. From a checkout of this repository, install the deployment files:

```sh
install -d "$HOME/.local/share/ig-recommendator" "$HOME/.config/systemd/user"
git clone --no-checkout git@github-personal:facuhump2409/ig-recommendator.git \
    "$HOME/.local/share/ig-recommendator/repo"
install -m 755 deploy/pi-deploy.sh "$HOME/.local/share/ig-recommendator/deploy.sh"
install -m 644 deploy/ig-recommendator-deploy.service deploy/ig-recommendator-deploy.timer \
    "$HOME/.config/systemd/user/"
loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable --now ig-recommendator-deploy.timer
```

The deployment uses the existing `ig-editor` Compose project so it replaces the previous container without moving its data. To inspect deployment logs, run `journalctl --user -u ig-recommendator-deploy.service`.

To roll back the app, push a revert to `master`. To roll back immediately without CI, run `git -C ~/.local/share/ig-recommendator/repo switch --detach <known-good-sha>` and then `docker compose --project-name ig-editor --file ~/.local/share/ig-recommendator/repo/ig-editor/docker-compose.yml up -d --build` with `deploy.env` loaded. The timer redeploys `deploy/pi` when that branch changes again.

## Private remote access (Tailscale)

The app has no login, so it is never exposed to the internet. Docker publishes it only on `127.0.0.1:8001`. Tailscale Serve provides HTTPS only to devices in your tailnet, which contains only your devices. Do not use `tailscale funnel` or router port forwarding.

One-time setup:

1. In the Tailscale admin console, enable **HTTPS certificates** (DNS page) and **Serve**. If they are disabled, `tailscale serve` prints the approval link.
2. On the Pi: `sudo tailscale serve --bg 8001`, then `tailscale serve status`.
3. On your phone or laptop, install Tailscale, sign in with the same account, and open `https://raspi.<tailnet>.ts.net/`. The exact URL appears in `tailscale serve status`.

If you ever share the tailnet, restrict access to the Pi's port 443 with a tailnet policy grant before adding other users.
