"""The shared parts of a background job (making a video, finding captions):
one job at a time, its current state for the page to ask about, and safe
updates from the background thread."""

import threading

from pydantic import BaseModel


class JobRunner:
    # The states in which the job is still working. Set by each kind of job.
    BUSY_STATES: tuple[str, ...] = ()

    def __init__(self, idle: BaseModel):
        self._lock = threading.Lock()
        self._job = idle

    def status(self):
        """A copy of the job's current state (safe to hand to the page)."""
        with self._lock:
            return self._job.model_copy(deep=True)

    def is_running(self) -> bool:
        with self._lock:
            return self._job.state in self.BUSY_STATES

    def _begin(self, first: BaseModel, work, *args) -> bool:
        """Start `work(*args)` in the background with `first` as the job's state.
        Returns False (and does nothing) if a job is already working."""
        with self._lock:
            if self._job.state in self.BUSY_STATES:
                return False
            self._job = first
        threading.Thread(target=work, args=args, daemon=True).start()
        return True

    def _update(self, **changes) -> None:
        with self._lock:
            self._job = self._job.model_copy(update=changes)
