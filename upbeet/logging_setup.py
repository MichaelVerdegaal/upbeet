"""Route loguru and the standard library's logging to stderr.

beets and NiceGUI both log through the standard ``logging`` module, and beets
leaves its ``beets`` logger without a handler, so its messages go nowhere by
default. An :class:`_InterceptHandler` on the root logger forwards those records
into loguru, so a stalled import shows where it stopped in the container logs.

The level comes from ``UPBEET_LOG_LEVEL`` (default ``INFO``). Set it to ``DEBUG``
to also see beets' per-track "Looking up" lines, which is where an autotag import
blocks when the MusicBrainz/AcoustID lookup cannot reach the network.
"""

from __future__ import annotations

import logging
import os
import sys

from loguru import logger

_configured = False


class _InterceptHandler(logging.Handler):
    """Forward standard-library log records into loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # Walk back to the frame that issued the log call so loguru attributes
        # the message to the real caller instead of this handler.
        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def setup_logging() -> None:
    """Send loguru and all standard-library logging to stderr, once."""
    global _configured
    if _configured:
        return
    _configured = True

    level = os.environ.get("UPBEET_LOG_LEVEL", "INFO").upper()

    logger.remove()
    logger.add(sys.stderr, level=level, backtrace=False, diagnose=False)

    logging.basicConfig(handlers=[_InterceptHandler()], level=level, force=True)

    # beets' logger is created without a handler and defaults to WARNING, so its
    # INFO/DEBUG records would be dropped before reaching the root handler. Fetch
    # it through beets so it is the BeetsLogger, whose records carry {}-style
    # messages the InterceptHandler can render; a plain logger here would feed
    # those to %-formatting and raise. Its level is thread-local, so
    # set_global_level covers the importer threads too.
    from beets import logging as beets_logging

    beets_logger = beets_logging.getLogger("beets")
    beets_logger.set_global_level(logging.getLevelName(level))
