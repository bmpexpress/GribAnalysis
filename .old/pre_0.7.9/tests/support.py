"""Shared test helper."""
import gc
import tempfile
import time

from nightjar_weather.replay import ReplayIndex
from nightjar_weather.storage import Store


class TemporaryDirectory(tempfile.TemporaryDirectory):
    """Closes the app's databases first; Windows cannot delete an open file."""

    def cleanup(self):
        # Select first: a reference to any other object can include a database
        # statement, and an unreleased statement keeps the closed file open.
        databases = [item for item in gc.get_objects()
                     if isinstance(item, (Store, ReplayIndex)) and item.path.is_relative_to(self.name)]
        for database in databases:
            database.close()
        gc.collect()
        for _ in range(20):
            try:
                return super().cleanup()
            except PermissionError:
                time.sleep(0.1)  # Windows can release a closed file slightly late.
        super().cleanup()
