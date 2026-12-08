#
# evloop.py -- asyncio/tornado event loop utilities.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import asyncio
import warnings


def get_event_loop():
    """Get the current asyncio event loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    return loop


def get_ioloop():
    """Get the current tornado ioloop.

    .. deprecated::
        Ginga no longer uses tornado's IOLoop; use `get_event_loop` (the
        asyncio event loop, which tornado's IOLoop wraps) instead.
    """
    warnings.warn("ginga.util.evloop.get_ioloop() is pending deprecation "
                  "and will be removed in a future release; use "
                  "get_event_loop() instead", PendingDeprecationWarning,
                  stacklevel=2)
    from tornado.ioloop import IOLoop

    loop = get_event_loop()

    # now we should be able to get the current tornado IOLoop,
    # which as of Tornado > v5 is a wrapper around the asyncio
    # event loop
    return IOLoop.current()
