# IG Recommendator

The IG Editor app lives in [`ig-editor/`](ig-editor). Docker Compose builds the React frontend into the FastAPI image and serves both at port 8001.

To run it locally, set `OPENCLAW_TOKEN` in `ig-editor/.env` and run `docker compose up --build` from `ig-editor/`. The container reaches OpenClaw at `host.docker.internal:18789`. Instagram sessions are read from `~/.config/instaloader` on the host.

## Raspberry Pi deployment

GitHub Actions builds and verifies the app on ARM64 after each push to `master`. On success, it advances `deploy/pi`. A user-level systemd timer on the Pi checks that branch every minute and deploys a new commit with Docker Compose.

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
