# Copyright (C) 2026 Shahab Bahreini
# SPDX-License-Identifier: GPL-3.0-or-later
# Additional terms (credit and origin): see NOTICE

"""What every page of the boot menu has in common."""

from collections.abc import Callable

from textual.containers import Vertical
from textual.widget import Widget
from textual.widgets import Static

from rescuekit.core.errors import RescueError


class View(Vertical):
    """A page. Slow work runs in a thread, and a failure ends up in the message line."""

    DEFAULT_CSS = """
    View { padding: 0 1; }
    View > .message { height: auto; max-height: 4; }
    """
    TITLE = ""
    busy = False

    def refresh_data(self) -> None:
        """Called each time the page is opened."""

    def say(self, text: str, style: str = "") -> None:
        message = self.query_one(".message", Static)
        message.set_classes(f"message {style}")
        message.update(text)

    def in_background[T](
        self, label: str, work: Callable[[], T], done: Callable[[T], None] | None = None
    ) -> None:
        """Run `work` in a thread. A second job is refused while one is running."""
        if self.busy:
            self.say("Please wait for the current step to finish.", "warning")
            return
        self.busy = True
        self.say(label)

        def finish(result: T) -> None:
            self.busy = False
            self.say("")
            if done:
                done(result)

        def fail(error: BaseException) -> None:
            self.busy = False
            self.say(str(error) or type(error).__name__, "error")

        def job() -> None:
            try:
                result = work()
            except (RescueError, OSError, ValueError, KeyError) as error:
                self.app.call_from_thread(fail, error)
            else:
                self.app.call_from_thread(finish, result)

        self.run_worker(job, thread=True)

    def progress(self, text: str) -> None:
        """Update the message line from a background job."""
        self.app.call_from_thread(self.say, text)

    def focus_first(self) -> None:
        for widget in self.query(Widget):
            if widget.focusable and widget.display:
                widget.focus()
                return
