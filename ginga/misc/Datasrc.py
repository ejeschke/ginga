#
# Datasrc.py -- implementation of a queue type data source
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
# TODO: use (or subclass) python collections.deque instead?
#
import threading
import time


class TimeoutError(Exception):
    pass


class Empty(Exception):
    pass


class Datasrc:
    """Class to handle internal data cache.

    Parameters
    ----------
    length : int or None
        The most items to hold; when there are more, the oldest (first
        added) items are ejected.  0 or None means no limit.

    eject_cb : callable or None
        If given, ``eject_cb(key, value)`` is called for each item ejected
        to keep within the limits, or with `eject()` (not for items removed
        with `remove()` or `pop()`), after the cache has been updated.

    max_bytes : int or None
        The most memory, in bytes, that the items may use, as measured by
        `size_fn`; when they use more, the oldest items that use memory are
        ejected, but never the newest one.  0 or None means no limit.

    size_fn : callable or None
        ``size_fn(value)`` returns the number of bytes of memory used by an
        item; needed for `max_bytes`.

    Notes
    -----
    The time each item was added is kept (see `get_time()`), so that items
    can be compared across caches, e.g. to keep the items of several caches
    within a common limit by ejecting the oldest of them with `eject()`.
    """
    def __init__(self, length=0, eject_cb=None, max_bytes=None,
                 size_fn=None):
        self.length = length
        self.eject_cb = eject_cb
        self.max_bytes = max_bytes
        self.size_fn = size_fn
        self.cursor = -1
        self.datums = {}
        self.times = {}
        self.history = []
        self.sortedkeys = []
        self.cond = threading.Condition()
        self.newdata = threading.Event()

    def __getitem__(self, key):
        with self.cond:
            return self.datums[key]

    def __setitem__(self, key, value):
        self.push(key, value)

    def __contains__(self, key):
        with self.cond:
            return key in self.datums

    # TODO: Should deprecate this and encourage __contains__ like Python dict
    def has_key(self, key):
        with self.cond:
            return key in self.datums

    def __delitem__(self, key):
        self.remove(key)

    def __len__(self):
        with self.cond:
            return len(self.history)

    def push(self, key, value):
        with self.cond:
            if key in self.history:
                self.history.remove(key)

            self.history.append(key)

            self.datums[key] = value
            self.times[key] = time.monotonic()
            ejected = self._eject_old()

            self.newdata.set()
            self.cond.notify()

        self._call_eject_cb(ejected)

    def _call_eject_cb(self, ejected):
        # (outside of the lock, so that the callback can use the cache)
        if self.eject_cb is not None:
            for key, value in ejected:
                self.eject_cb(key, value)

    def pop_one(self):
        with self.cond:
            if len(self.history) == 0:
                raise Empty("No items")
            return self.remove(self.history[0])

    def pop(self, *args):
        if len(args) == 0:
            return self.pop_one()

        if len(args) != 1:
            raise ValueError("Too many parameters to pop()")
        return self.remove(args[0])

    def remove(self, key):
        with self.cond:
            val = self.datums[key]
            self.history.remove(key)
            del self.datums[key]
            self.times.pop(key, None)

            self.sortedkeys = list(self.datums.keys())
            self.sortedkeys.sort()
            return val

    def eject(self, key):
        """Eject the item `key`, as if to keep within a limit: unlike
        `remove()`, `eject_cb` is called for it.

        Parameters
        ----------
        key : object
            Key of the item.

        Returns
        -------
        value : object
            The item.
        """
        with self.cond:
            value = self.remove(key)
        self._call_eject_cb([(key, value)])
        return value

    def _pop_oldest_locked(self):
        oldest = self.history.pop(0)
        self.times.pop(oldest, None)
        return (oldest, self.datums.pop(oldest))

    def _eject_old(self):
        """Eject the oldest items, if there are too many, or they use too
        much memory, and return a list of the (key, value) of each item
        ejected."""
        ejected = []
        # Eject oldest cache unless there is no cache limit
        if (self.length is not None) and (self.length > 0):
            while len(self.history) > self.length:
                ejected.append(self._pop_oldest_locked())

        if (self.max_bytes is not None) and (self.max_bytes > 0):
            # NOTE: the sizes are measured now, rather than when the items
            # were added, as an item can grow (e.g. a mosaic)
            sizes = [(key, self._size(self.datums[key]))
                     for key in self.history]
            used = sum(size for key, size in sizes)
            # eject the oldest items that use memory (ejecting one that
            # doesn't would not help), but never the newest one
            for key, size in sizes[:-1]:
                if used <= self.max_bytes:
                    break
                if size <= 0:
                    continue
                self.history.remove(key)
                self.times.pop(key, None)
                ejected.append((key, self.datums.pop(key)))
                used -= size

        # Update sorted keys regardless
        self.sortedkeys = list(self.datums.keys())
        self.sortedkeys.sort()
        return ejected

    def index(self, key):
        with self.cond:
            return self.history.index(key)

    def index2key(self, index):
        with self.cond:
            return self.history[index]

    def index2value(self, index):
        with self.cond:
            return self.datums[self.history[index]]

    def youngest(self):
        return self.datums[self.history[-1]]

    def oldest(self):
        return self.datums[self.history[0]]

    def pop_oldest(self):
        return self.pop(self.history[0])

    def pop_youngest(self):
        return self.pop(self.history[-1])

    def keys(self, sort='alpha'):
        with self.cond:
            if sort == 'alpha':
                return self.sortedkeys
            elif sort == 'time':
                return self.history
            else:
                return self.datums.keys()

    def wait(self, timeout=None):
        with self.cond:
            self.cond.wait(timeout=timeout)

            if not self.newdata.is_set():
                raise TimeoutError("Timed out waiting for datum")

            self.newdata.clear()
            return self.history[-1]

    def get_time(self, key):
        """Return the time (`time.monotonic`) when item `key` was added."""
        with self.cond:
            return self.times[key]

    def _size(self, value):
        if self.size_fn is None:
            return 0
        return self.size_fn(value)

    def _memory_use_locked(self):
        return sum(self._size(self.datums[key]) for key in self.history)

    def get_memory_use(self):
        """Return the number of bytes of memory used by the items, as
        measured by `size_fn` (0 without one)."""
        with self.cond:
            return self._memory_use_locked()

    def get_bufsize(self):
        with self.cond:
            return self.length

    def set_bufsize(self, length):
        with self.cond:
            self.length = length
            ejected = self._eject_old()

        self._call_eject_cb(ejected)

    def get_max_bytes(self):
        """Return the limit of memory, in bytes (0 or None: no limit)."""
        with self.cond:
            return self.max_bytes

    def set_max_bytes(self, max_bytes):
        """Set the limit of memory, in bytes (0 or None: no limit); items are
        ejected now if they use more."""
        with self.cond:
            self.max_bytes = max_bytes
            ejected = self._eject_old()

        self._call_eject_cb(ejected)

#END
