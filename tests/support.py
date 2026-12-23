"""Shared test helper."""
import gc
import tempfile

from nightjar_weather.replay import ReplayIndex
from nightjar_weather.storage import Store


class TemporaryDirectory(tempfile.TemporaryDirectory):
    """Closes the app's databases first; Windows cannot delete an open file."""

    def cleanup(self):
        for item in gc.get_objects():
            if isinstance(item, (Store, ReplayIndex)) and item.path.is_relative_to(self.name):
                item.close()
        super().cleanup()
