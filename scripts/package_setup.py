"""Build Setup.exe on Windows from a clean, relocatable CPython distribution."""

import importlib.metadata
import subprocess
import sys
import tempfile
import tomllib
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"]


def runtime_file(path: Path) -> bool:
    if "__pycache__" in path.parts or path.suffix in {".pyc", ".pdb", ".lib", ".pyi"}:
        return False
    if path.name == "direct_url.json" or path.parts[0] in {"bin", "Scripts", "include", "libs"}:
        return False  # Build-host paths and generated console wrappers are not relocatable.
    if path.parts[0] != "PySide6":
        return True
    # Only the dynamic Qt modules and plugins used by this Widgets application.
    if len(path.parts) > 2:
        return path.parts[1] == "plugins" and path.parts[2] in {
            "platforms",
            "styles",
            "imageformats",
            "iconengines",
            "platforminputcontexts",
        }
    if path.name.startswith("Qt"):
        return path.stem in {
            "QtCore",
            "QtGui",
            "QtWidgets",
            "QtSvg",
            "QtNetwork",
            "Qt6Core",
            "Qt6Gui",
            "Qt6Widgets",
            "Qt6Svg",
            "Qt6Network",
        }
    return path.suffix in {".py", ".dll", ".txt"} and path.name not in {
        "pyside6qml.abi3.dll",
        "opengl32sw.dll",
    }


def add_files(archive: ZipFile, source: Path, prefix: str) -> None:
    for item in sorted(source.rglob("*")):
        rel = item.relative_to(source)
        if item.is_file() and runtime_file(rel):
            archive.write(item, prefix + rel.as_posix())


def package(work: Path, node: Path, target: Path, csc: Path) -> None:
    site = work / "packages"
    subprocess.run(
        [
            sys.executable,
            "-IB",
            "-m",
            "pip",
            "--isolated",
            "--disable-pip-version-check",
            "install",
            "--target",
            str(site),
            "--only-binary=:all:",
            "--no-compile",
            "--quiet",
            "--no-input",
            "PySide6-Essentials==6.12.1",
            str(ROOT),
        ],
        check=True,
    )
    versions = {d.name: d.version for d in importlib.metadata.distributions(path=[str(site)])}
    assert not {"faster-whisper", "av", "ctranslate2", "onnxruntime"} & versions.keys()
    assert versions["yt-downloader"] == VERSION
    # Use the same icon as the installed application, even on a headless CI runner.
    sys.path.insert(0, str(site))
    from PySide6.QtWidgets import QApplication

    from youtube_downloader.appearance import icon

    app = QApplication(["Setup", "-platform", "offscreen"])
    ico = work / "setup.ico"
    if not icon("brand").pixmap(256).save(str(ico)):
        raise RuntimeError("Could not generate installer icon")
    app.quit()

    payload = work / "payload.zip"
    with ZipFile(payload, "w", compression=ZIP_DEFLATED, compresslevel=5) as archive:
        for name in (
            "install.ps1",
            "scripts/Dependencies.ps1",
            "scripts/repair-tools.ps1",
            "scripts/uninstall.ps1",
            "scripts/verify_install.py",
            "docs/start-here.pdf",
        ):
            archive.write(ROOT / name, name)
        add_files(archive, Path(sys.executable).parent, "runtime/")
        add_files(archive, node, "runtime/node/")
        add_files(archive, site, "runtime/Lib/site-packages/")
        add_files(archive, HERE / "licenses", "runtime/licenses/")
        archive.writestr(
            "runtime/packages.txt",
            "".join(f"{name}=={version}\n" for name, version in sorted(versions.items())),
        )
    version_cs = work / "Version.cs"
    with payload.open("rb") as stream:
        digest = sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    version_cs.write_text(
        f'[assembly: System.Reflection.AssemblyVersion("{VERSION}.0")]\n'
        f'[assembly: System.Reflection.AssemblyInformationalVersion("{VERSION}")]\n'
        'internal static class Payload { public const string Sha256 = "'
        + digest.hexdigest().upper()
        + '"; }\n',
        encoding="ascii",
    )
    subprocess.run(
        [
            str(csc),
            "/nologo",
            "/optimize+",
            "/platform:x64",
            "/target:winexe",
            "/reference:System.IO.Compression.dll",
            "/reference:System.Windows.Forms.dll",
            "/reference:System.Drawing.dll",
            "/codepage:65001",
            f"/win32icon:{ico}",
            f"/out:{target}",
            f"/resource:{payload},payload.zip",
            str(HERE / "Setup.cs"),
            str(version_cs),
        ],
        check=True,
    )
    with target.open("rb") as stream:
        digest = sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    target.with_suffix(".exe.sha256").write_bytes(f"{digest.hexdigest()}  Setup.exe\n".encode())
    print(f"Built {target} ({target.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    # The build subprocess loads Qt DLLs. A separate process owns and cleans the staging folder.
    if len(sys.argv) == 5:
        package(
            Path(sys.argv[4]), Path(sys.argv[1]), Path(sys.argv[2]) / "Setup.exe", Path(sys.argv[3])
        )
    else:
        with tempfile.TemporaryDirectory(prefix="yt-build-") as tmp:
            subprocess.run([sys.executable, "-IB", __file__, *sys.argv[1:], tmp], check=True)
