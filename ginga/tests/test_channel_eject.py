"""Tests of what a channel of the reference viewer does with a data object
that is dropped from its memory cache."""

import logging
import threading
from unittest import mock

import numpy as np
import pytest

from ginga.AstroImage import AstroImage
from ginga.misc import Datasrc, Settings
from ginga.rv.Channel import Channel, ChannelError

logger = logging.getLogger('test_channel_eject')


def test_datasrc_eject_cb():
    ejected = []
    src = Datasrc.Datasrc(2, eject_cb=lambda k, v: ejected.append((k, v)))
    for key in 'abc':
        src[key] = key.upper()
    assert ejected == [('a', 'A')]
    assert list(src.keys(sort='time')) == ['b', 'c']

    # not for items removed on purpose
    src.remove('b')
    assert ejected == [('a', 'A')]

    src['d'] = 'D'
    src.set_bufsize(1)
    assert ejected == [('a', 'A'), ('c', 'C')]
    assert list(src.keys(sort='time')) == ['d']


class Shell:
    """The parts of the reference viewer that a channel uses."""

    def __init__(self):
        self.logger = logger
        self.callbacks = []
        self.status = []
        self.load_image = mock.Mock()
        self.load_file = mock.Mock()

    def gui_do(self, method, *args, **kwargs):
        return method(*args, **kwargs)

    def nongui_do(self, method, *args, **kwargs):
        return method(*args, **kwargs)

    def make_async_gui_callback(self, name, *args):
        self.callbacks.append((name, args))

    def show_status(self, text):
        self.status.append(text)

    def removed(self):
        return [args[1] for name, args in self.callbacks
                if name == 'remove-image']


def make_channel(num_images=2, memory_limit_mb=None):
    settings = Settings.SettingGroup()
    settings.set(numImages=num_images, sort_order='loadtime')
    if memory_limit_mb is not None:
        settings.set(memoryLimitMB=memory_limit_mb)
    channel = Channel('Image', Shell(), settings)
    channel.viewer = mock.Mock()
    return channel


def make_image(name, path=None):
    image = AstroImage(np.zeros((4, 4)), logger=logger)
    image.set(name=name, path=path)
    return image


def test_eject():
    """An image that can't be loaded again is removed from the channel when
    it is dropped from memory; one that can is kept."""
    channel = make_channel()
    mosaic = make_image('mosaic')
    # e.g. shown in the channel viewer: it is removed from the channel all
    # the same (and still shown)
    channel.viewer.get_dataobj.return_value = mosaic
    for image in [mosaic, make_image('file1', path='/tmp/file1.fits'),
                  make_image('buffer')]:
        channel.add_image(image, silent=True)
    assert channel.can_reload('file1')
    assert not channel.can_reload('buffer')
    assert 'mosaic' not in channel.datasrc
    assert channel.get_image_names() == ['file1', 'buffer']
    assert channel.fv.removed() == ['mosaic']
    assert "'mosaic' was dropped from memory" in channel.fv.status[-1]
    channel.viewer.clear.assert_not_called()

    channel.add_image(make_image('other'), silent=True)
    # file1 can be loaded again
    assert channel.get_image_names() == ['file1', 'buffer', 'other']
    assert channel.fv.removed() == ['mosaic']

    # an image that is removed can be added again
    channel.add_image(mosaic, silent=True)
    assert 'mosaic' in channel.get_image_names()


def test_eject_added_again():
    """Nothing is removed if the image is back in memory by the time the
    channel acts on it."""
    channel = make_channel(num_images=1)
    deferred = []
    channel.fv.gui_do = lambda method, *args: deferred.append((method, args))
    image = make_image('buffer')
    channel.add_image(image, silent=True)
    channel.add_image(make_image('other'), silent=True)
    channel.add_image(image, silent=True)
    for method, args in deferred:
        method(*args)
    assert 'buffer' in channel.get_image_names()
    assert channel.fv.removed() == ['other']


def test_switch_name_unloadable():
    """Switching to an image that can't be loaded again removes it."""
    channel = make_channel(num_images=0)
    channel.add_image(make_image('buffer'), silent=True)
    channel.datasrc.remove('buffer')
    with pytest.raises(ChannelError, match="can't be loaded again"):
        channel.switch_name('buffer')
    assert channel.get_image_names() == []


def test_mosaic_removed():
    """The Mosaic plugin forgets its mosaic when it is removed from its
    channel (but not when an image with that name is removed from another
    channel)."""
    from ginga.rv.plugins.Mosaic import Mosaic

    plugin = Mosaic.__new__(Mosaic)
    plugin.fv = mock.Mock()
    plugin.fv.nongui_do = lambda method, *args: method(*args)
    plugin.fv.assert_nongui_thread = lambda: None
    plugin.mosaic_chname = 'Mosaic'
    plugin.ev_intr = threading.Event()
    plugin.mosaic_lock = threading.Lock()
    plugin.mosaicer = mock.Mock()
    img_mosaic = make_image('mosaic0')
    plugin.mosaicer.baseimage = plugin.img_mosaic = img_mosaic

    plugin._remove_image_cb(None, 'Image', 'mosaic0', None)
    plugin._remove_image_cb(None, 'Mosaic', 'other', None)
    assert not plugin.ev_intr.is_set()
    plugin.mosaicer.reset.assert_not_called()

    plugin._remove_image_cb(None, 'Mosaic', 'mosaic0', None)
    assert plugin.ev_intr.is_set()
    plugin.mosaicer.reset.assert_called_once()
    assert plugin.img_mosaic is None


def test_mosaic_channel_renamed():
    """The Mosaic plugin follows its channel when it is renamed (but not
    another channel)."""
    from ginga.rv.plugins.Mosaic import Mosaic

    plugin = Mosaic.__new__(Mosaic)
    plugin.mosaic_chname = 'Mosaic'

    plugin._rename_channel_cb(None, mock.Mock(name='B'), 'Image')
    assert plugin.mosaic_chname == 'Mosaic'

    channel = mock.Mock()
    channel.name = 'Science'
    plugin._rename_channel_cb(None, channel, 'Mosaic')
    assert plugin.mosaic_chname == 'Science'


def test_datasrc_memory_limit():
    ejected = []
    sizes = dict(a=40, b=30, c=50, d=200)
    src = Datasrc.Datasrc(0, eject_cb=lambda k, v: ejected.append(k),
                          max_bytes=100, size_fn=lambda v: sizes[v])
    for key in 'abc':
        src[key] = key
    # 120 bytes > 100: the oldest goes
    assert ejected == ['a']
    assert list(src.keys(sort='time')) == ['b', 'c']
    assert src.get_memory_use() == 80

    # the newest item is kept even if it alone is over the limit
    src['d'] = 'd'
    assert ejected == ['a', 'b', 'c']
    assert list(src.keys(sort='time')) == ['d']


def test_datasrc_memory_measured_when_checked():
    """Items are measured when the limit is checked, as they can grow."""
    sizes = dict(a=10, b=10)
    src = Datasrc.Datasrc(0, max_bytes=100, size_fn=lambda v: sizes[v])
    src['a'] = 'a'
    src['b'] = 'b'
    sizes['a'] = 95
    assert src.get_memory_use() == 105
    # lowering or setting the limit checks it
    src.set_max_bytes(100)
    assert list(src.keys(sort='time')) == ['b']
    # no limit
    src.set_max_bytes(0)
    src['a'] = 'a'
    assert list(src.keys(sort='time')) == ['b', 'a']


def test_datasrc_memory_limit_skips_items_without_memory():
    """Ejecting an item that uses no memory (e.g. data mapped from a file)
    would not help, so it is kept."""
    sizes = dict(a=0, b=60, c=0, d=60)
    src = Datasrc.Datasrc(0, max_bytes=100, size_fn=lambda v: sizes[v])
    for key in 'abcd':
        src[key] = key
    assert list(src.keys(sort='time')) == ['a', 'c', 'd']


def test_datasrc_both_limits():
    src = Datasrc.Datasrc(2, max_bytes=100, size_fn=lambda v: v)
    src['a'] = 10
    src['b'] = 10
    src['c'] = 10
    # the number of items
    assert list(src.keys(sort='time')) == ['b', 'c']
    src['d'] = 85
    # 95 bytes: within both limits
    assert list(src.keys(sort='time')) == ['c', 'd']
    src['e'] = 95
    # the memory
    assert list(src.keys(sort='time')) == ['e']


def test_datasrc_eject_and_time():
    """The pieces with which several caches could share one limit: the time
    each item was added, and ejecting a given item."""
    ejected = []
    src = Datasrc.Datasrc(0, eject_cb=lambda k, v: ejected.append((k, v)))
    src['a'] = 'A'
    src['b'] = 'B'
    assert src.get_time('a') <= src.get_time('b')
    assert src.eject('a') == 'A'
    assert ejected == [('a', 'A')]
    assert 'a' not in src
    with pytest.raises(KeyError):
        src.get_time('a')
    # remove() is not an ejection
    src.remove('b')
    assert ejected == [('a', 'A')]


def make_sized_image(name, nbytes, path=None):
    image = AstroImage(np.zeros(nbytes, dtype=np.uint8).reshape((1, nbytes)),
                       logger=logger)
    image.set(name=name, path=path)
    return image


MB = 1024 * 1024


def test_channel_memory_limit():
    channel = make_channel(num_images=0, memory_limit_mb=2)
    assert channel.datasrc.get_max_bytes() == 2 * MB
    for name in ['file1', 'file2', 'file3']:
        channel.add_image(make_sized_image(name, MB, path='/tmp/%s.fits' % (
            name)), silent=True)
    # 3 MB > 2 MB: file1 is dropped from memory, but it can be loaded again
    assert list(channel.datasrc.keys(sort='time')) == ['file2', 'file3']
    assert channel.get_image_names() == ['file1', 'file2', 'file3']

    # an image that can't be loaded again is removed
    channel.add_image(make_sized_image('buffer', MB), silent=True)
    for name in ['other1', 'other2']:
        channel.add_image(make_sized_image(name, MB, path='/tmp/%s.fits' % (
            name)), silent=True)
    assert 'buffer' not in channel.get_image_names()
    assert channel.fv.removed() == ['buffer']


def test_channel_memory_limit_setting_changed():
    channel = make_channel(num_images=0)
    # no limit by default
    assert channel.datasrc.get_max_bytes() == 0
    for name in ['file1', 'file2', 'file3']:
        channel.add_image(make_sized_image(name, MB, path='/tmp/%s.fits' % (
            name)), silent=True)
    assert len(channel.datasrc) == 3
    channel.settings.set(memoryLimitMB=1.5)
    assert channel.datasrc.get_max_bytes() == int(1.5 * MB)
    assert list(channel.datasrc.keys(sort='time')) == ['file3']


def test_channel_memory_buffers_across_channels():
    """An image in two channels is counted once when their memory is added
    up, as a limit for all channels together would need."""
    from ginga.util import memuse

    channel_1 = make_channel(num_images=0)
    channel_2 = make_channel(num_images=0)
    shared = make_sized_image('shared', 1000, path='/tmp/shared.fits')
    channel_1.add_image(shared, silent=True)
    channel_2.add_image(shared, silent=True)
    channel_2.add_image(make_sized_image('own', 500, path='/tmp/own.fits'),
                        silent=True)
    assert channel_1.datasrc.get_memory_use() == 1000
    assert channel_2.datasrc.get_memory_use() == 1500
    assert memuse.total(channel_1.get_memory_buffers(),
                        channel_2.get_memory_buffers()) == 1500
