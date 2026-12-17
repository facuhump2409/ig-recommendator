#!/usr/bin/env bash
set -euo pipefail

repo=$1
state_file="$(dirname "$repo")/deployed-revision"

git -C "$repo" fetch --quiet --no-tags origin refs/heads/deploy/pi
revision=$(git -C "$repo" rev-parse --verify FETCH_HEAD)
if [[ -f "$state_file" && "$revision" == "$(cat "$state_file")" ]]; then
    exit 0
fi

git -C "$repo" switch --detach "$revision"
docker compose --project-name ig-editor --file "$repo/ig-editor/docker-compose.yml" \
    up --detach --build --wait --wait-timeout 60
printf '%s\n' "$revision" > "$state_file"
