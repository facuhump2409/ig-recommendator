import json
import os
from pathlib import Path
import subprocess
import textwrap

import pytest


WORKFLOW = Path(__file__).resolve().parents[3] / ".github/workflows/dependabot-validate-and-merge.yml"


@pytest.mark.parametrize("changed", [None, "head", "base"])
def test_dependabot_revision_uses_current_base(tmp_path, changed):
    repo = tmp_path / "repo"
    repo.mkdir()
    env = os.environ.copy()
    env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")

    def git(*args):
        return subprocess.run(
            ["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True
        ).stdout.strip()

    git("init", "-b", "master")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.com")
    (repo / "original.txt").write_text("original")
    git("add", ".")
    git("commit", "-m", "original")
    original = git("rev-parse", "HEAD")
    git("checkout", "-b", "pr")
    (repo / "head.txt").write_text("head")
    git("add", ".")
    git("commit", "-m", "head")
    head = git("rev-parse", "HEAD")
    git("checkout", "master")
    (repo / "base.txt").write_text("base")
    git("add", ".")
    git("commit", "-m", "base")
    base = git("rev-parse", "HEAD")
    git("update-ref", "refs/remotes/origin/master", base)
    git("checkout", "--detach", head)

    pr = {
        "state": "open",
        "draft": False,
        "user": {"login": "dependabot[bot]"},
        "head": {"sha": original if changed == "head" else head, "repo": {"full_name": "owner/repo"}},
        "base": {"sha": original, "ref": "master"},
    }
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(
        '#!/bin/sh\ncase "$*" in\n'
        '  *pulls/1) printf "%s\\n" "$MOCK_PR" ;;\n'
        '  *git/ref/heads/master*) printf "%s\\n" "$MOCK_BASE" ;;\n'
        '  *) exit 1 ;;\nesac\n'
    )
    gh.chmod(0o755)
    output = tmp_path / "output"
    env.update(
        PATH=f"{bin_dir}:{env['PATH']}",
        GITHUB_REPOSITORY="owner/repo",
        GITHUB_OUTPUT=str(output),
        PR="1",
        MOCK_PR=json.dumps(pr),
        MOCK_BASE=original if changed == "base" else base,
    )
    workflow = WORKFLOW.read_text()
    step = workflow.split("      - id: revision\n", 1)[1]
    script = textwrap.dedent(step.split("        run: |\n", 1)[1].split("      - uses:", 1)[0])
    result = subprocess.run(["bash", "-c", script], cwd=repo, env=env, capture_output=True, text=True)

    if changed:
        assert result.returncode != 0
        assert "changed during checkout" in result.stdout
    else:
        assert result.returncode == 0, result.stderr
        values = dict(line.split("=", 1) for line in output.read_text().splitlines())
        assert values == {"head": head, "base": base, "tree": git("write-tree")}
        assert git("show", ":base.txt") == "base"
        assert git("show", ":head.txt") == "head"
