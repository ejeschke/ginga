#
# JpHelp.py -- Jupyter web notebook help routines.
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
import asyncio
import threading

from ginga.misc import Bunch, Callback
from ginga.util.evloop import get_event_loop


class Timer(Callback.Callbacks):
    """Abstraction of a GUI-toolkit implemented timer.

    The timer runs on the asyncio event loop of the Jupyter kernel (the
    loop running when the timer is first set, e.g. in a notebook cell or a
    widget callback), or on `loop` if one is given.  It can be set or
    stopped from another thread.
    """

    def __init__(self, duration=0.0, loop=None):
        """Create a timer set to expire after `duration` sec.
        """
        super(Timer, self).__init__()

        self.duration = duration
        # For storing aritrary data with timers
        self.data = Bunch.Bunch()

        self._loop = loop
        self._handle = None
        self._lock = threading.RLock()

        for name in ('expired', 'canceled'):
            self.enable_callback(name)

    def _get_loop(self):
        if self._loop is None:
            self._loop = get_event_loop()
        return self._loop

    def _in_loop(self, func):
        # call `func` in the loop's thread
        loop = self._get_loop()
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop or not loop.is_running():
            func()
        else:
            loop.call_soon_threadsafe(func)

    def start(self, duration=None):
        """Start the timer.  If `duration` is not None, it should
        specify the time to expiration in seconds.
        """
        if duration is None:
            duration = self.duration

        self.set(duration)

    def set(self, duration):
        def _set():
            with self._lock:
                self._cancel_handle()
                self._handle = self._get_loop().call_later(duration,
                                                           self._expired)
        self._in_loop(_set)

    def _cancel_handle(self):
        if self._handle is not None:
            self._handle.cancel()
            self._handle = None

    def _expired(self):
        with self._lock:
            self._handle = None
        self.make_callback('expired')

    def is_set(self):
        with self._lock:
            return self._handle is not None

    def stop(self):
        def _stop():
            with self._lock:
                self._cancel_handle()
        self._in_loop(_stop)

    def cancel(self):
        """Cancel this timer.  If the timer is not running, there
        is no error.
        """
        self.stop()
        self.make_callback('canceled')

    clear = cancel
