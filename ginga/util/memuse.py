#
# memuse.py -- estimate the memory held by data objects
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
"""Estimate the memory held by data objects, e.g. to limit the size of a
channel's cache of images.

Only memory that the process itself holds is counted.  An array mapped from
a file (e.g. a FITS file opened with ``memmap``) is not counted: its pages
are part of the file cache, which the operating system can drop and read
again, so they don't add to the memory pressure the way allocated memory
does.

The memory is reported as a dict of *buffers* ``{key: nbytes}``, where `key`
identifies the memory that an array uses, so that views of one array, and an
array held by more than one object (e.g. an image in two channels), are
counted once when the buffers of several objects are combined with
:func:`total`.
"""
import mmap

import numpy as np

__all__ = ['array_buffers', 'total']


def array_buffers(*arrays):
    """Return the buffers of memory held by `arrays`.

    Parameters
    ----------
    arrays : `numpy.ndarray` or None
        Arrays; `None` is ignored.

    Returns
    -------
    buffers : dict
        ``{key: nbytes}`` of the memory used by `arrays` that is not mapped
        from a file; `key` identifies the memory (the array that owns it).
        A view of another array counts the memory of the array it is a view
        of.
    """
    buffers = {}
    for arr in arrays:
        if arr is None:
            continue
        owner, mapped = _owner(arr)
        if mapped:
            continue
        nbytes = _nbytes(owner)
        if nbytes is None:
            # not an object that we can size; count the array itself
            owner, nbytes = arr, arr.nbytes
        buffers[id(owner)] = nbytes
    return buffers


def total(*buffer_dicts):
    """Return the number of bytes in the buffers of `buffer_dicts`.

    Parameters
    ----------
    buffer_dicts : dict
        Buffers as returned by :func:`array_buffers`; buffers in more than
        one of them are counted once.

    Returns
    -------
    nbytes : int
        Total number of bytes.
    """
    combined = {}
    for buffers in buffer_dicts:
        combined.update(buffers)
    return sum(combined.values())


def _owner(arr):
    """Return ``(owner, mapped)``: the object that owns the memory of `arr`,
    and whether that memory is mapped from a file."""
    obj = arr
    while True:
        if isinstance(obj, (np.memmap, mmap.mmap)):
            return obj, True
        if isinstance(obj, memoryview):
            # e.g. np.frombuffer() of an mmap
            base = obj.obj
        else:
            base = getattr(obj, 'base', None)
        if base is None:
            return obj, False
        obj = base


def _nbytes(obj):
    """Return the number of bytes of buffer object `obj`, or None."""
    if isinstance(obj, np.ndarray):
        return obj.nbytes
    try:
        with memoryview(obj) as view:
            return view.nbytes
    except TypeError:
        return None
