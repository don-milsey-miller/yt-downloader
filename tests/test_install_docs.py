from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REPO = "don-milsey-miller/yt-downloader"


@pytest.mark.parametrize("path", ["README.md", "docs/install-from-github.md"])
def test_first_command_runs_public_bootstrap_from_main(path):
    guide = (ROOT / path).read_text(encoding="utf-8")
    command = guide.split("```powershell\n", 1)[1].split("\n```", 1)[0]
    url = f"https://raw.githubusercontent.com/{REPO}/main/scripts/bootstrap.ps1"
    assert command == f"& ([scriptblock]::Create((Invoke-RestMethod {url})))"


def test_bootstrap_downloads_main_without_github_login():
    script = (ROOT / "scripts/bootstrap.ps1").read_text(encoding="utf-8")
    assert "[string]$Ref = 'refs/heads/main'" in script
    assert f'https://codeload.github.com/{REPO}/zip/$Ref"' in script
    for credential in ("gh.exe", "auth login", "auth status", "gh_token", "github_token"):
        assert credential not in script.lower()
