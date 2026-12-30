"""A one-line progress bar for the terminal. Standard library only."""
import shutil
import sys
import threading
import time

WIDTH = 24
INTERVAL = 0.12  # seconds between redraws


class Progress:
    """Shows what is happening while a `with` block runs.

    The bar fills up when the total is known and moves back and forth when it
    isn't. Without a terminal, such as in a log file, only the label is printed.
    """

    def __init__(self, label):
        self.succeeded = True  # set to False inside the block if the step failed
        self._title = label
        self._label, self._done, self._total = label, 0, 0
        self._live = bool(sys.stdout and sys.stdout.isatty())
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._animate, daemon=True)
        try:
            "█░".encode(sys.stdout.encoding or "ascii")
            self._full, self._empty = "█", "░"
        except (AttributeError, UnicodeEncodeError):
            self._full, self._empty = "#", "-"

    def update(self, label, done=0, total=0):
        self._label, self._done, self._total = label, done, total

    def __enter__(self):
        if self._live:
            self._thread.start()
        else:
            print(f"{self._title}...", flush=True)
        return self

    def __exit__(self, error, *_):
        if self._live:
            self._stop.set()
            self._thread.join()
            result = "done" if self.succeeded and not error else "failed"
            self._write(f"{self._title}: {result}", end="\n")

    def _animate(self):
        start = time.monotonic()
        while not self._stop.wait(INTERVAL):
            self._write(self.line(time.monotonic() - start))

    def line(self, elapsed):
        label, done, total = self._label, self._done, self._total
        if total:
            filled = min(WIDTH, WIDTH * done // total)
            bar = self._full * filled + self._empty * (WIDTH - filled)
            return f"[{bar}] {100 * done // total:3}%  {label} ({done / 1e6:.0f} of {total / 1e6:.0f} MB)"
        block, travel = 6, WIDTH - 6
        position = abs(int(elapsed * 12) % (2 * travel) - travel)
        bar = self._empty * position + self._full * block + self._empty * (travel - position)
        return f"[{bar}]       {label} ({int(elapsed)}s)"

    @staticmethod
    def _write(text, end=""):
        columns = shutil.get_terminal_size().columns - 1  # a full line would wrap
        sys.stdout.write("\r" + text[:columns].ljust(columns) + end)
        sys.stdout.flush()
