#
# test_evloop.py -- event loop utilities
#
import asyncio

import pytest

from ginga.util import evloop


def test_get_event_loop_is_the_running_loop():
    async def main():
        return evloop.get_event_loop() is asyncio.get_running_loop()

    assert asyncio.run(main())


def test_get_ioloop_is_pending_deprecation():
    pytest.importorskip('tornado')

    async def main():
        with pytest.warns(PendingDeprecationWarning, match='get_event_loop'):
            ioloop = evloop.get_ioloop()
        # (still the tornado wrapper of the running asyncio loop)
        return ioloop.asyncio_loop is asyncio.get_running_loop()

    assert asyncio.run(main())
