"""One progress bar, with an estimate of the time left, for a job made of several steps.

Standard library only.
"""
import shutil
import sys
import threading
import time

WIDTH = 28
INTERVAL = 0.2  # seconds between redraws
TYPICAL_SPEED = 5e6  # bytes per second, assumed until the real speed is known


class Step:
    """Part of a job: a number of bytes to download, then some seconds of other work.

    A `measured` step reports the bytes it has received. Other steps are judged
    by the time they have been running.
    """

    def __init__(self, seconds=0, size=0, measured=False):
        self.seconds, self.size, self.measured = seconds, size, measured
        self.received = 0
        self.started = None
        self.finished = False

    def remaining(self, speed, now):
        if self.finished:
            return 0
        if self.measured:
            return max(self.size - self.received, 0) / speed + self.seconds
        expected = self.seconds + self.size / speed
        return max(expected - self.spent(now), expected * 0.05)  # late, but not done yet

    def spent(self, now):
        return now - self.started if self.started is not None else 0

    def late(self, speed, now):
        """Whether it has run for so long that its estimate means nothing."""
        expected = self.seconds + self.size / speed
        return not (self.finished or self.measured) and self.spent(now) > expected * 1.5 + 10


class Progress:
    """Draws the bar while a `with` block runs and calls begin() for each step.

    Without a terminal, such as in a log file, only the start and end are printed.
    """

    def __init__(self, title, clock=time.monotonic, **steps):
        self.succeeded = True  # set to False inside the block if the job failed
        self._title, self._steps, self._clock = title, steps, clock
        self._begun = clock()
        self._shown = 0.0
        self._network_bytes, self._network_time = 0, 0.0
        self._live = bool(sys.stdout and sys.stdout.isatty())
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._animate, daemon=True)
        try:
            "█░".encode(sys.stdout.encoding or "ascii")
            self._full, self._empty = "█", "░"
        except (AttributeError, UnicodeEncodeError):
            self._full, self._empty = "#", "-"

    def begin(self, name):
        """Start a step, which also ends the one before it."""
        for step in self._steps.values():
            if step.started is not None:
                step.finished = True
        self._steps[name].started = self._clock()

    def received(self, name, total, network_bytes=0, network_time=0.0):
        """Report a step's bytes so far, and what the last ones say about the speed."""
        self._steps[name].received = total
        self._network_bytes += network_bytes
        self._network_time += network_time

    def estimate(self):
        """Return (fraction done, seconds left). The fraction never goes down."""
        now, speed = self._clock(), self._speed()
        left = sum(step.remaining(speed, now) for step in self._steps.values())
        elapsed = now - self._begun
        self._shown = max(self._shown, min(elapsed / (elapsed + left or 1), 0.99))
        return self._shown, left

    def late(self):
        """Whether a step is taking much longer than expected."""
        now, speed = self._clock(), self._speed()
        return any(step.late(speed, now) for step in self._steps.values())

    def _speed(self):
        # Blending in two seconds at a typical speed steadies the first estimates.
        return (self._network_bytes + 2 * TYPICAL_SPEED) / (self._network_time + 2)

    def __enter__(self):
        if self._live:
            self._thread.start()
        else:
            print(f"{self._title}...", flush=True)
        return self

    def __exit__(self, error, *_):
        result = "done" if self.succeeded and not error else "failed"
        if self._live:
            self._stop.set()
            self._thread.join()
            self._write(f"{self._title}: {result}", end="\n")
        else:
            print(f"{self._title}: {result}", flush=True)

    def _animate(self):
        while not self._stop.wait(INTERVAL):
            fraction, left = self.estimate()
            note = "taking longer than expected" if self.late() else time_left(left)
            filled = int(WIDTH * fraction)
            bar = self._full * filled + self._empty * (WIDTH - filled)
            self._write(f"{self._title}  [{bar}] {fraction:4.0%}  {note}")

    @staticmethod
    def _write(text, end=""):
        columns = shutil.get_terminal_size().columns - 1  # a full line would wrap
        sys.stdout.write("\r" + text[:columns].ljust(columns) + end)
        sys.stdout.flush()


def time_left(seconds):
    """Describe an estimate without pretending to be exact."""
    if seconds < 8:
        return "a few seconds left"
    if seconds < 55:
        return f"about {round(seconds / 5) * 5} seconds left"
    minutes = max(round(seconds / 60), 1)
    return f"about {minutes} minute{'s' if minutes > 1 else ''} left"
