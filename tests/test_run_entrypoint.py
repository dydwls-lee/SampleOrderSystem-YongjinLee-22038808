"""Tests for run.py's top-level Ctrl+C handling.

`run.build_app()` is monkeypatched to a fake app so this never touches
the real repo-root-pinned data/ directory.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import run


def test_keyboard_interrupt_during_run_is_caught_and_shows_farewell_message(monkeypatch):
    fake_app = MagicMock()
    fake_app.run.side_effect = KeyboardInterrupt
    monkeypatch.setattr(run, "build_app", lambda: fake_app)

    run.main()  # must not raise

    fake_app.production_scheduler.check_and_complete.assert_called_once()
    shown_messages = [call.args[0] for call in fake_app.io.show.call_args_list]
    assert any("종료" in message for message in shown_messages)


def test_normal_run_without_interrupt_does_not_show_farewell_message(monkeypatch):
    fake_app = MagicMock()
    monkeypatch.setattr(run, "build_app", lambda: fake_app)

    run.main()

    fake_app.run.assert_called_once()
    shown_messages = [call.args[0] for call in fake_app.io.show.call_args_list]
    assert not any("Ctrl+C" in message for message in shown_messages)
