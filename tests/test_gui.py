"""Exercise the desktop pages and real queued Qt signals without external services."""

from dataclasses import replace
from time import monotonic
from unittest.mock import Mock, call

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog

from youtube_downloader import gui
from youtube_downloader.config import load_settings
from youtube_downloader.errors import AppError
from youtube_downloader.history import History
from youtube_downloader.pipeline import JobResult, Pipeline
from youtube_downloader.state import QueueCheckpoint

FIRST = "https://youtu.be/first"
SECOND = "https://youtu.be/second"


@pytest.fixture(scope="module")
def qt():
    with pytest.MonkeyPatch.context() as env:
        env.setenv("QT_QPA_PLATFORM", "offscreen")
        yield QApplication.instance() or QApplication([])


def wait_until_idle(window):
    """Pump Qt until the UI has handled all terminal events, with a hard timeout."""
    deadline = monotonic() + 5
    while window.checking or window.lookup or window.runner:
        if monotonic() >= deadline:
            pytest.fail("The desktop did not return to idle")
        QTest.qWait(5)


@pytest.fixture
def open_window(qt, monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(gui, "require_media_tools", lambda: None)
    monkeypatch.setattr(gui, "detect_javascript_runtime", lambda: {})
    monkeypatch.setattr(gui.Application, "warn", Mock())
    monkeypatch.setattr(gui.Application, "confirm", Mock(return_value=False))
    monkeypatch.setattr(Pipeline, "preflight", lambda self: None)
    monkeypatch.setattr(Pipeline, "process", Mock(side_effect=AssertionError("Unexpected job")))
    windows = []

    def create():
        window = gui.Application()
        windows.append(window)
        window.show()
        wait_until_idle(window)
        return window

    yield create
    for window in windows:
        window.close()
        window.deleteLater()
    qt.processEvents()


def test_navigation_and_saved_preferences(open_window, tmp_path):
    window = open_window()
    assert window.home.isVisible()
    assert window.home.audio.isChecked()
    assert not window.home.transcript.isChecked()
    assert window.home.start.text() == "Download"
    assert window.home.path.text() == str(tmp_path / "Videos" / "yt_downloader")
    pages = (window.home, window.queue, window.recent, window.preferences, window.diag)
    for index, page in enumerate(pages):
        window.tabs.button(index).click()
        assert page.isVisible()
        assert window.tabs.checkedId() == index

    window.tabs.button(3).click()
    form = window.preferences
    form.model.setCurrentIndex(form.model.findData("medium.en"))
    form.fragments.setValue(2)
    form.delays[1].setValue(form.delays[2].value() + 1)
    window.save_preferences()
    window.warn.assert_called_once()
    assert load_settings().model_name == "small.en"

    form.delays[1].setValue(5)
    window.save_preferences()
    window.close()
    reopened = open_window()
    assert reopened.preferences.model.currentData() == "medium.en"
    assert reopened.preferences.fragments.value() == 2
    assert reopened.preferences.delays[1].value() == 5


def test_diagnostics_recheck_after_missing_tool(open_window, monkeypatch):
    tools = Mock(side_effect=[AppError("Missing FFmpeg"), None])
    monkeypatch.setattr(gui, "require_media_tools", tools)
    window = open_window()
    window.health.click()
    assert window.diag.isVisible()
    assert "Missing FFmpeg" in window.diag.health.text()
    browser = Mock(return_value=True)
    monkeypatch.setattr(gui.QDesktopServices, "openUrl", browser)
    window.diag.setup.click()
    assert browser.call_args.args[0].toString() == gui.SETUP_URL
    window.diag.recheck.click()
    wait_until_idle(window)
    assert tools.call_count == 2
    assert "Missing FFmpeg" not in window.diag.health.text()
    assert window.diag.recheck.isEnabled()


def test_invalid_edit_during_channel_import_preserves_input_and_controls(open_window, monkeypatch):
    profile = "https://www.youtube.com/@example"
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: (profile, True))
    lookup = Mock(return_value=[FIRST, SECOND])
    monkeypatch.setattr(gui.Downloader, "list_profile_videos", lookup)
    window = open_window()
    home = window.home
    home.urls.setPlainText(FIRST)
    home.channel.click()
    assert not home.start.isEnabled()
    # The user can edit links while the channel result is waiting in Qt's event queue.
    home.urls.setPlainText(f"{FIRST}\ninvalid")
    wait_until_idle(window)
    lookup.assert_called_once_with(profile)
    window.warn.assert_called_once()
    assert home.lines() == [FIRST, "invalid"]
    assert home.start.isEnabled() and home.channel.isEnabled()

    home.start.click()
    assert window.warn.call_count == 2
    assert not window.checkpoint.path.exists()
    home.urls.setPlainText(FIRST)
    home.channel.click()
    wait_until_idle(window)
    assert home.lines() == [FIRST, SECOND]


def audio_result(root, url):
    folder = root / url.rsplit("/", 1)[-1]
    return JobResult(url, folder, None, folder / "clip_audio.mp3", None, ())


def test_transcript_failure_keeps_open_history_and_retry(open_window, monkeypatch, tmp_path):
    saved = replace(audio_result(tmp_path, FIRST), video=tmp_path / "clip_video.mp4")
    process = Mock(
        side_effect=[
            replace(saved, transcript_error="Speech unavailable"),
            replace(saved, transcript=tmp_path / "clip_transcript.txt"),
        ]
    )
    monkeypatch.setattr(Pipeline, "process", process)
    window = open_window()
    window.home.urls.setPlainText(FIRST)
    window.home.bundle.click()
    window.home.transcript.click()
    window.home.start.click()
    wait_until_idle(window)
    queue = window.queue
    assert not load_settings().audio_only and load_settings().include_transcript
    assert queue.status.text() == "Media saved"
    assert queue.table.item(0, 1).text() == "Transcript failed"
    assert queue.table.cellWidget(0, 2).text() == "Open"
    assert queue.detail.text() == "Speech unavailable"
    assert History().items[0].folder == str(saved.directory)
    # Editing options for another job must not change what Retry failed retries.
    window.home.audio.click()
    window.home.transcript.click()
    queue.retry.click()
    wait_until_idle(window)
    assert not load_settings().audio_only and load_settings().include_transcript
    assert queue.table.item(0, 1).text() == "Complete"
    assert not queue.errors and len(History().items) == 1
    window.close()
    reopened = open_window()
    assert reopened.home.transcript.isChecked() and reopened.home.bundle.isChecked()


def test_audio_batch_keeps_errors_visible_and_retries_only_failed_jobs(
    open_window, monkeypatch, tmp_path
):
    first = audio_result(tmp_path, FIRST)
    second = audio_result(tmp_path, SECOND)
    process = Mock(side_effect=[AppError("Unavailable"), second, first])
    monkeypatch.setattr(Pipeline, "process", process)
    window = open_window()
    window.home.audio.click()
    assert not window.home.bundle.isChecked()
    window.home.urls.setPlainText(f"{FIRST}\n\n# Comment\n{SECOND}\n{FIRST}")
    assert window.home.count.text() == "2"
    window.home.start.click()
    assert not window.home.start.isEnabled()
    wait_until_idle(window)

    queue = window.queue
    assert queue.isVisible() and queue.retry.isVisible()
    assert "error" in queue.status.text().lower()
    assert "Unavailable" in queue.detail.text()
    assert queue.table.item(0, 1).text() == "Failed"
    assert queue.table.item(1, 1).text() == "Complete"
    assert load_settings().audio_only
    assert [item.folder for item in History().items] == [str(second.directory)]

    queue.retry.click()
    wait_until_idle(window)
    assert process.call_args_list == [call(FIRST), call(SECOND), call(FIRST)]
    assert not queue.retry.isVisible()
    assert not queue.errors
    assert window.home.start.isEnabled()
    window.close()
    reopened = open_window()
    assert reopened.home.audio.isChecked()
    reopened.tabs.button(2).click()
    recent = reopened.recent
    assert recent.table.rowCount() == 2
    assert recent.table.item(0, 0).text() == first.directory.name
    recent.clear.click()
    assert recent.table.rowCount() == 2
    reopened.confirm.return_value = True
    recent.clear.click()
    assert recent.placeholder.isVisible()
    assert not History().items
    assert load_settings().audio_only


def test_failed_setup_preserves_saved_queue_for_resume(open_window, monkeypatch, tmp_path):
    saved = QueueCheckpoint()
    saved.start([FIRST, SECOND])
    saved.advance()
    saved.mark_paused()
    window = open_window()
    assert window.queue.isVisible()
    assert window.queue.table.rowCount() == 1
    checks = Mock(side_effect=[AppError("Missing FFmpeg"), None])
    process = Mock(return_value=audio_result(tmp_path, SECOND))
    monkeypatch.setattr(Pipeline, "preflight", checks)
    monkeypatch.setattr(Pipeline, "process", process)

    window.queue.resume.click()
    wait_until_idle(window)
    process.assert_not_called()
    assert saved.pending_urls() == [SECOND]
    assert window.queue.resume.isVisible() and window.queue.resume.isEnabled()
    assert "Missing FFmpeg" in window.queue.message.text()
    window.queue.resume.click()
    wait_until_idle(window)
    process.assert_called_once_with(SECOND)
    assert not saved.path.exists()
    assert not window.queue.resume.isVisible()


def test_saved_queue_discard_requires_confirmation(open_window):
    saved = QueueCheckpoint()
    saved.start([FIRST])
    window = open_window()
    window.queue.cancel.click()
    assert saved.pending_urls() == [FIRST]
    window.confirm.return_value = True
    window.queue.cancel.click()
    assert not saved.pending_urls()
    assert not window.queue.resume.isVisible()
    window.queue.new.click()
    assert window.home.isVisible() and window.home.start.isEnabled()
