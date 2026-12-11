#
# Datasrc.py -- implementation of a queue type data source
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
# TODO: use (or subclass) python collections.deque instead?
#
import threading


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
        to keep within `length` (not for items removed with `remove()` or
        `pop()`), after the cache has been updated.
    """
    def __init__(self, length=0, eject_cb=None):
        self.length = length
        self.eject_cb = eject_cb
        self.cursor = -1
        self.datums = {}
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
            ejected = self._eject_old()

            self.newdata.set()
            self.cond.notify()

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

            self.sortedkeys = list(self.datums.keys())
            self.sortedkeys.sort()
            return val

    def _eject_old(self):
        """Eject the oldest items, if there are too many, and return a list
        of the (key, value) of each item ejected."""
        ejected = []
        # Eject oldest cache unless there is no cache limit
        if (self.length is not None) and (self.length > 0):
            while len(self.history) > self.length:
                oldest = self.history.pop(0)
                ejected.append((oldest, self.datums.pop(oldest)))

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

    def get_bufsize(self):
        with self.cond:
            return self.length

    def set_bufsize(self, length):
        with self.cond:
            self.length = length
            ejected = self._eject_old()

        if self.eject_cb is not None:
            for key, value in ejected:
                self.eject_cb(key, value)

#END
