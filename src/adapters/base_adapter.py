import re
from abc import ABC, abstractmethod
from urllib.parse import urlparse


def make_page_signature(url_or_activity: str, platform: str) -> str:
    """Generate stable page signature for interaction_cache key.

    Normalizes URLs/Activity names to enable cache hits across
    similar pages with different dynamic parameters.
    """
    if platform == "web":
        parsed = urlparse(url_or_activity)
        path = parsed.path
        # Replace UUIDs
        path = re.sub(
            r'/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}',
            '/{uuid}',
            path,
        )
        # Replace numeric IDs
        path = re.sub(r'/\d+', '/{id}', path)
        return f"web:{path}"
    elif platform == "android":
        # Remove inner class suffix
        activity = url_or_activity.split('$')[0]
        return f"android:{activity}"
    elif platform == "miniprogram":
        # Remove query parameters
        path = url_or_activity.split('?')[0]
        return f"mp:{path}"
    return f"unknown:{url_or_activity}"


class BaseAdapter(ABC):
    """Abstract base class for platform-specific adapters."""

    @property
    @abstractmethod
    def platform(self) -> str:
        """Platform identifier (web / android / miniprogram)."""
        ...

    @abstractmethod
    def connect(self, target: str, **kwargs) -> bool:
        """Connect adapter to target (URL / package / AppID)."""
        ...

    @abstractmethod
    def screenshot(self) -> bytes:
        """Capture current screen state as PNG bytes."""
        ...

    @abstractmethod
    def act(self, action: str, target: str, value: str = "") -> bool:
        """Execute an action (tap / input / scroll / back)."""
        ...

    @abstractmethod
    def get_page_info(self) -> dict:
        """Return current page metadata (title, url, platform)."""
        ...

    @abstractmethod
    def wait_for_stable(self, timeout_ms: int = 3000):
        """Wait for page to stabilize after action."""
        ...

    @abstractmethod
    def disconnect(self):
        """Disconnect and release resources."""
        ...
