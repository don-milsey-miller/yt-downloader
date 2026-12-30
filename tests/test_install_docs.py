from pathlib import Path


def test_pasteable_installer_matches_bootstrap():
    """Keep the command users paste in sync with the reviewed script."""
    root = Path(__file__).resolve().parents[1]
    guide = (root / "docs/install-from-github.md").read_text(encoding="utf-8")
    script = (root / "scripts/bootstrap.ps1").read_text(encoding="utf-8")
    command = guide.split("```powershell\n", 1)[1].split("\n```", 1)[0]
    body = script[script.index("[CmdletBinding()]") :].strip()
    assert command.splitlines() == ["& {", *body.splitlines(), "}"]


def test_github_installers_follow_main():
    root = Path(__file__).resolve().parents[1]
    script = (root / "scripts/bootstrap.ps1").read_text(encoding="utf-8")
    guide = (root / "docs/install-from-github.md").read_text(encoding="utf-8")
    assert "[string]$Ref = 'main'" in script
    assert 'repos/don-milsey-miller/yt-downloader/zipball/$Ref"' in script
    assert "-Ref " not in guide
    assert "--branch main;" in guide
