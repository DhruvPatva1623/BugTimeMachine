"""Bug Time Machine.

Typical use inside a Lambda function::

    import bugtime

    @bugtime.capture
    def handler(event, context):
        ...
"""

from bugtime._version import VERSION as __version__
from bugtime.capture import CaptureMiddleware, capture, configure, get_capturer

__all__ = ["__version__", "capture", "configure", "get_capturer", "CaptureMiddleware"]
