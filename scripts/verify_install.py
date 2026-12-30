"""Prepare the isolated runtime and verify the installed wheel before switching shortcuts."""

import os
import sys
import sysconfig
from pathlib import Path


def configure_paths(media_dir: str, node_dir: str) -> None:
    # Applies to CLI and windowed entry points without editing the user's PATH.
    site = Path(sysconfig.get_path("purelib"))
    tool_paths = Path(sys.prefix) / "tool-paths.txt"
    tool_paths.write_text(os.pathsep.join((media_dir, node_dir)), encoding="utf-8")
    # PySide ships the Visual C++ DLLs used by Whisper on PCs without the redistributable.
    # Keep the directory handle alive for this interpreter only.
    (site / "_yt_desktop_runtime.py").write_text(
        "import os, sys\nfrom pathlib import Path\n"
        'tools = Path(sys.prefix) / "tool-paths.txt"\n'
        "if tools.is_file():\n"
        '    os.environ["PATH"] = tools.read_text(encoding="utf-8") + os.pathsep'
        ' + os.environ.get("PATH", "")\n'
        f"_dlls = os.add_dll_directory({ascii(str(site / 'PySide6'))})\n",
        encoding="ascii",
    )
    (site / "yt_downloader_tools.pth").write_text(
        "import _yt_desktop_runtime\n",
        encoding="ascii",
    )


def verify() -> None:
    import yt_dlp  # noqa: F401
    import yt_dlp_ejs  # noqa: F401
    from PySide6.QtWidgets import QApplication

    from youtube_downloader import __version__, gui
    from youtube_downloader.appearance import icon
    from youtube_downloader.downloader import detect_javascript_runtime
    from youtube_downloader.media import require_media_tools

    require_media_tools()
    detect_javascript_runtime()
    # The optional speech tools run their own decoder check before first use.
    app = QApplication(["YT Downloader", "-platform", "offscreen"])
    if not callable(gui.main) or not icon("brand").pixmap(256).save(
        str(Path(sys.prefix) / "download.ico")
    ):
        raise RuntimeError("Unable to initialize the installed desktop interface.")
    app.quit()
    print(f"YT Downloader {__version__} passed startup checks.")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        configure_paths(*sys.argv[1:])
    else:
        verify()
