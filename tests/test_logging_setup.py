from __future__ import annotations

import io
import logging
import sys
from pathlib import Path

import pytest

from automation_core.logging_setup import ReopeningFileHandler, configure


class _DeadStream:
    """Stands in for a file handle on a share that has dropped."""

    def write(self, text: str) -> int:
        return len(text)

    def flush(self) -> None:
        raise OSError(22, "Invalid argument")

    def close(self) -> None:
        raise OSError(22, "Invalid argument")


def _file_handler() -> ReopeningFileHandler:
    return next(h for h in logging.getLogger().handlers if isinstance(h, ReopeningFileHandler))


def _kill_stream(handler: ReopeningFileHandler) -> None:
    handler.stream.close()
    handler.stream = _DeadStream()


def _redirect_stdout(monkeypatch, errors: str = "surrogateescape") -> io.BytesIO:
    """
    Give the test the stdout a bot has under the Control Room on a Windows host.

    The agent redirects the bot's output to a file, so Python opens stdout in the
    ANSI code page (cp1252) with the "surrogateescape" error handler, under which
    any character cp1252 lacks raises. Returns the bytes that reach the file.

    Ask for capsys before monkeypatch in a test that uses both, so that stdout is
    put back before capsys lets go of it.
    """
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252", errors=errors, newline="")
    monkeypatch.setattr(sys, "stdout", stream)
    return raw


@pytest.fixture
def clock() -> list[float]:
    return [1000.0]


def test_configure_attaches_two_handlers(tmp_path: Path):
    log_file = tmp_path / "test.log"
    configure(log_file, "TestProcess")
    root = logging.getLogger()
    assert len(root.handlers) == 2
    assert any(isinstance(h, ReopeningFileHandler) for h in root.handlers)
    assert any(type(h) is logging.StreamHandler for h in root.handlers)


def test_stale_handle_is_reopened_without_losing_the_line(tmp_path: Path, capsys):
    log_file = tmp_path / "test.log"
    configure(log_file, "TestProcess")
    logging.info("before the share dropped")
    _kill_stream(_file_handler())

    logging.info("after the share dropped")

    content = log_file.read_text(encoding="utf-8")
    assert "before the share dropped" in content
    assert "after the share dropped" in content
    assert "missing" not in content
    assert "Logging error" not in capsys.readouterr().err


def test_outage_counts_lines_and_notes_the_gap(tmp_path: Path, capsys, clock):
    log_file = tmp_path / "test.log"
    configure(log_file, "TestProcess")
    handler = _file_handler()
    handler.clock = lambda: clock[0]
    reopen = handler._open

    def unreachable():
        raise FileNotFoundError(2, "No such file or directory")

    handler._open = unreachable
    _kill_stream(handler)
    logging.info("lost one")          # fails: one traceback, retry blocked for 30s
    clock[0] += 5
    logging.info("lost two")          # inside the retry window: counted, no attempt
    clock[0] += 30
    logging.info("lost three")        # retried, still unreachable: counted quietly
    clock[0] += 31
    handler._open = reopen
    logging.info("share is back")

    content = log_file.read_text(encoding="utf-8")
    assert "lost" not in content
    assert "3 line(s) are missing" in content
    assert content.index("3 line(s) are missing") < content.index("share is back")
    assert capsys.readouterr().err.count("--- Logging error ---") == 1


def test_reopen_appends_even_in_write_mode(tmp_path: Path):
    log_file = tmp_path / "test.log"
    handler = ReopeningFileHandler(log_file, mode="w", encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(message)s"))
    try:
        handler.handle(logging.makeLogRecord({"msg": "first"}))
        _kill_stream(handler)
        handler.handle(logging.makeLogRecord({"msg": "second"}))
    finally:
        handler.close()
    assert log_file.read_text(encoding="utf-8").split() == ["first", "second"]


def test_console_writes_a_character_the_code_page_lacks(tmp_path: Path, capsys, monkeypatch):
    # Job 40636: a Playwright timeout quoting the page's pagination arrow, U+25B7.
    log_file = tmp_path / "test.log"
    raw = _redirect_stdout(monkeypatch)
    configure(log_file, "TestProcess")

    logging.error('Timeout waiting for get_by_role("link", name="\u25b7")')

    lines = raw.getvalue().decode("cp1252").splitlines()
    assert len(lines) == 1
    assert " | ERROR | " in lines[0]
    assert lines[0].endswith('name="\\u25b7")')
    assert "Logging error" not in capsys.readouterr().err
    # The log file is UTF-8 and has always held the character itself.
    assert 'name="\u25b7")' in log_file.read_text(encoding="utf-8")


def test_console_text_the_code_page_can_write_is_unchanged(tmp_path: Path, monkeypatch):
    raw = _redirect_stdout(monkeypatch)
    configure(tmp_path / "test.log", "TestProcess")

    logging.info("Refund of \u00a312.50 to Zo\u00eb")

    assert raw.getvalue().endswith("Refund of \u00a312.50 to Zo\u00eb\n".encode("cp1252"))


def test_print_after_configure_survives_the_same_character(tmp_path: Path, monkeypatch):
    raw = _redirect_stdout(monkeypatch)
    configure(tmp_path / "test.log", "TestProcess")

    print("next page \u25b7", flush=True)

    assert raw.getvalue() == b"next page \\u25b7\n"


def test_console_error_handler_that_already_copes_is_kept(tmp_path: Path, monkeypatch):
    raw = _redirect_stdout(monkeypatch, errors="replace")
    configure(tmp_path / "test.log", "TestProcess")

    logging.info("next page \u25b7")

    assert sys.stdout.errors == "replace"
    assert raw.getvalue().endswith(b"next page ?\n")


def test_stdout_that_cannot_be_reconfigured_does_not_fail_setup(tmp_path: Path, monkeypatch):
    stream = io.StringIO()
    assert not hasattr(stream, "reconfigure")
    monkeypatch.setattr(sys, "stdout", stream)

    configure(tmp_path / "test.log", "TestProcess")
    logging.info("still logged")

    assert "still logged" in stream.getvalue()


def test_closed_stdout_does_not_fail_setup(tmp_path: Path, monkeypatch):
    _redirect_stdout(monkeypatch)
    sys.stdout.close()

    configure(tmp_path / "test.log", "TestProcess")


def test_configure_twice_does_not_accumulate_handlers(tmp_path: Path):
    log_file = tmp_path / "test.log"
    configure(log_file, "TestProcess")
    configure(log_file, "TestProcess")
    root = logging.getLogger()
    assert len(root.handlers) == 2


def test_log_file_is_created(tmp_path: Path):
    log_file = tmp_path / "test.log"
    configure(log_file, "TestProcess")
    logging.info("hello from test")
    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "hello from test" in content


def test_root_logger_level_is_info(tmp_path: Path):
    log_file = tmp_path / "test.log"
    configure(log_file, "TestProcess")
    assert logging.getLogger().level == logging.INFO
