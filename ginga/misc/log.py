#
# log.py -- logging routines for Ginga
#
# This is open-source software licensed under a BSD license.
# Please see the file LICENSE.txt for details.
#
"""
Logging routines for Ginga.

Logging areas
-------------
Ginga's code logs to one logger, which is passed to the objects that use
it, but some parts of it log to a child of that logger for their *area*,
so that the logging of each area can be turned up or down on its own:

* ``render``: the renderers, which draw the viewers' images and graphics
* ``viewer``: the viewers, and what they log with their logger, under
  ``viewer.image``, ``viewer.table`` and ``viewer.plot``
* ``data``: the data objects (images, tables and plots), under
  ``data.image``, ``data.table`` and ``data.plot``
* ``plugin``: the reference viewer's plugins, each in its own area under
  ``plugin``, named for what the plugin's ``str()`` gives (e.g.
  ``plugin.pick``)
* the reference viewer's shell (``ginga.rv.Control``), in the area named
  for its ``appname`` setting (``ginga`` by default)

An area that is part of another (e.g. ``viewer.image``, part of
``viewer``) follows that one's level unless it has a level of its own.
The level of the logger applies to every area that has not been given a
level of its own.  For example, to log the rendering, and the Pick plugin,
at the debug level while the rest is logged at the info level::

    ginga --loglevel=20 --log-areas=render=debug,plugin.pick=debug

or, in code, ``log.set_levels(logger, 'render=debug,plugin.pick=debug')``.
An area's records are written by the handlers of the logger (an area has
no handlers of its own), so they go to the same places.  Giving an area a
lower level than the logger's lowers the levels of the logger's handlers
as far as needed to let its records through; the logger's own level still
keeps the rest out.  Use :py:func:`set_level` rather than setting the
levels of the handlers to change the level of the logger.

One output of the logger (a handler, e.g. the ``Log`` plugin's pane) can be
given a level of its own with :py:func:`set_output_level`, to show more or
less than the others; the areas that have a level of their own have it in
every output.
"""
import itertools
import os
import logging
import logging.handlers
import threading
import queue
import time

LOG_FORMAT = '%(asctime)s | %(levelname)1.1s | %(filename)s:%(lineno)d (%(funcName)s) | %(message)s'

#: LOG_FORMAT with the logging area of the record (see :py:class:`AreaFormatter`)
LOG_AREA_FORMAT = '%(asctime)s | %(levelname)1.1s | %(area)s | %(filename)s:%(lineno)d (%(funcName)s) | %(message)s'

# max size of log file before rotating
log_maxsize = 20 * 1024 * 1024
log_backups = 4


class BatchingQueueListener:
    """Drain a logging queue on a background thread, delivering records to a
    handler in *batches* rather than one at a time.

    A batch is flushed when either ``max_records`` records have piled up or
    ``interval`` seconds have elapsed since the first record in the current
    batch -- whichever comes first.  This collapses many GUI / web-socket log
    writes into a single one, which matters when the GUI handler's sink is
    expensive (e.g. a websocket round-trip per line).

    The handler must implement ``handle_batch(records)``.  This is a
    thread-based listener (it owns its own daemon thread), so it is only
    suitable on backends that have threads -- i.e. not the in-situ/Pyodide
    case, which runs a single event loop.
    """

    _SENTINEL = object()

    def __init__(self, log_queue, handler, max_records=200, interval=0.25):
        self.queue = log_queue
        self.handler = handler
        self.max_records = max_records
        self.interval = interval
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._run,
                                        name="ginga-gui-log", daemon=True)
        self._thread.start()

    def stop(self):
        # wake the thread if it is blocked in get(), then wait for it to drain
        self.queue.put(self._SENTINEL)
        t = self._thread
        if t is not None:
            t.join()
            self._thread = None

    def _run(self):
        batch = []
        deadline = None
        while True:
            timeout = (None if deadline is None
                       else max(0.0, deadline - time.monotonic()))
            try:
                rec = self.queue.get(timeout=timeout)
            except queue.Empty:
                rec = None
            if rec is self._SENTINEL:
                break
            if rec is not None:
                if not batch:
                    # first record of a new batch -- start the clock
                    deadline = time.monotonic() + self.interval
                batch.append(rec)
            if batch and (len(batch) >= self.max_records or
                          (deadline is not None and
                           time.monotonic() >= deadline)):
                self._deliver(batch)
                batch = []
                deadline = None
        # flush whatever is left on shutdown
        if batch:
            self._deliver(batch)

    def _deliver(self, records):
        try:
            self.handler.handle_batch(records)
        except Exception:
            # never let a logging failure kill the listener thread
            pass


def _clear_level_caches(logger):
    """Forget the levels that `logger`, its children and theirs have cached
    (see :py:meth:`logging.Logger.isEnabledFor`)."""
    getattr(logger, '_cache', {}).clear()
    for child in getattr(logger, '_ginga_children', {}).values():
        _clear_level_caches(child)


class GingaLogger(logging.Logger):
    """The logger made by :py:func:`get_logger`.

    It is not registered with the :py:mod:`logging` module (not got with
    :py:func:`logging.getLogger`), so that each one has its own handlers:
    e.g. several viewers in one process, each logging to a different file.
    It differs from :py:class:`logging.Logger` in only two ways, which make
    logging areas (see the module's documentation) work without being
    registered:

    * :py:meth:`getChild` returns a child (for an area) that is not
      registered either, and whose records go to this logger's handlers;
    * :py:meth:`setLevel` takes effect at once for this logger and all its
      children (the logging module only does that for registered loggers).

    Its :py:attr:`level` can be lower than the level it was set to, if one
    of its handlers has been given a lower level with
    :py:func:`set_output_level` (see :py:func:`get_level`).
    """

    def getChild(self, suffix):
        """Return the child of this logger named ``<name>.<suffix>``, making
        it if need be.  `suffix` can name a child of a child: e.g.
        ``plugin.pick`` is the child ``pick`` of the child ``plugin``.
        """
        logger = self
        for part in suffix.split('.'):
            children = logger.__dict__.setdefault('_ginga_children', {})
            child = children.get(part)
            if child is None:
                child = GingaLogger('%s.%s' % (logger.name, part))
                child.parent = logger
                children[part] = child
            logger = child
        return logger

    def setLevel(self, level):
        self._ginga_level = logging._checkLevel(level)
        self._apply_level()

    def _apply_level(self):
        # the logger must make the records that any of its outputs wants
        level = min([get_level(self)] +
                    list(self.__dict__.get('_ginga_outputs', {}).values()))
        super().setLevel(level)
        # (the logging module clears only the caches of registered loggers)
        root = self
        while isinstance(root.parent, GingaLogger):
            root = root.parent
        _clear_level_caches(root)


def get_level(logger):
    """Return the level `logger` was set to: for a :py:class:`GingaLogger`
    this can be higher than its :py:attr:`level`, which is lowered as far
    as its outputs need (see :py:func:`set_output_level`).
    """
    return logger.__dict__.get('_ginga_level', logger.level)


def _area_level(top, name):
    """Return the level of the logging area of `top` that the records of
    the logger named `name` belong to: the level of the area, or of the
    nearest area it is part of that has one; NOTSET if none has (or `name`
    is not that of an area of `top`)."""
    prefix = top.name + '.'
    level = logging.NOTSET
    if not name.startswith(prefix):
        return level
    node = top
    for part in name[len(prefix):].split('.'):
        node = node.__dict__.get('_ginga_children', {}).get(part)
        if node is None:
            break
        if node.level != logging.NOTSET:
            level = node.level
    return level


class OutputFilter(logging.Filter):
    """Pass the records that an output (a handler of the logger `top`)
    should write: those of the logging areas that have a level of their own
    at or above that level, and the rest at or above `level` (or, if
    `level` is `None`, the level `top` was set to; see
    :py:func:`get_level`).
    """

    def __init__(self, top, level=None):
        super().__init__()
        self.top = top
        self.level = level

    def filter(self, record):
        level = _area_level(self.top, record.name)
        if level == logging.NOTSET:
            level = get_level(self.top) if self.level is None else self.level
        return record.levelno >= level


def _output_filter(hdlr):
    for filt in hdlr.filters:
        if isinstance(filt, OutputFilter):
            return filt
    return None


def _add_output_filters(top):
    """Once an output of `top` has its own level, keep the others to the
    level of `top` (whose :py:attr:`level` may now be lower)."""
    if not top.__dict__.get('_ginga_outputs'):
        return
    for hdlr in top.handlers:
        if _output_filter(hdlr) is None:
            hdlr.addFilter(OutputFilter(top))


def set_output_level(logger, hdlr, level):
    """Set the level of what the handler `hdlr` of `logger` writes, apart
    from the level of the logger (e.g. that of a log pane in a GUI, which
    can then show more, or less, than a log file).  The logging areas that
    have a level of their own still have it in this output too.

    The logger makes the records its outputs need: if `level` is lower than
    the logger's, the logger's :py:attr:`level` is lowered to it, and its
    other handlers are each given a filter (an :py:class:`OutputFilter`)
    that keeps them to the level of the logger.  This works only for a
    :py:class:`GingaLogger`; for any other logger it just sets the level of
    `hdlr`.
    """
    top = get_top(logger)
    level = logging._checkLevel(level)
    if not isinstance(top, GingaLogger):
        hdlr.setLevel(level)
        return
    top.__dict__.setdefault('_ginga_outputs', {})[hdlr] = level
    filt = _output_filter(hdlr)
    if filt is None:
        hdlr.addFilter(OutputFilter(top, level))
    else:
        filt.level = level
    _add_output_filters(top)
    top._apply_level()
    # the filter decides; the level of the handler must only let through
    # everything the filter might pass
    hdlr.setLevel(_lowest_level(top))


def get_output_level(logger, hdlr):
    """Return the level of what the handler `hdlr` of `logger` writes (see
    :py:func:`set_output_level`)."""
    top = get_top(logger)
    return top.__dict__.get('_ginga_outputs', {}).get(hdlr, hdlr.level)


def get_areas(logger):
    """Return the names of the logging areas of `logger` that have been
    made so far (including those that others are part of, e.g. ``viewer``
    for ``viewer.image``), sorted."""
    top = get_top(logger)
    areas = []

    def walk(node, prefix):
        for name, child in node.__dict__.get('_ginga_children', {}).items():
            areas.append(prefix + name)
            walk(child, prefix + name + '.')

    walk(top, '')
    return sorted(areas)


def get_area(logger, name):
    """Return the logging area of `logger` that the records of the logger
    named `name` belong to (e.g. ``viewer.image`` for
    ``ginga.viewer.image``), an empty string if those are the records of
    `logger` itself, or `name` if it is not that of one of its areas (e.g.
    ``astropy``)."""
    top_name = get_top(logger).name
    if name == top_name:
        return ''
    if name.startswith(top_name + '.'):
        return name[len(top_name) + 1:]
    return name


class AreaFormatter(logging.Formatter):
    """A formatter that can show the logging area of a record, as
    ``%(area)s`` (see :py:func:`get_area`; ``-`` for the records of
    `logger` itself).  The default format is :py:data:`LOG_AREA_FORMAT`.
    """

    def __init__(self, logger, fmt=LOG_AREA_FORMAT, **kwargs):
        super().__init__(fmt, **kwargs)
        self.logger = logger

    def format(self, record):
        record.area = get_area(self.logger, record.name) or '-'
        return super().format(record)


def _lowest_level(logger):
    """Return the lowest level set on `logger` or any of its logging areas
    (NOTSET if none is)."""
    levels = [logger.level] if logger.level != logging.NOTSET else []
    for child in getattr(logger, '_ginga_children', {}).values():
        level = _lowest_level(child)
        if level != logging.NOTSET:
            levels.append(level)
    return min(levels, default=logging.NOTSET)


def set_level(logger, level):
    """Set the level of `logger` and of its handlers, as Ginga has always
    done, except that a handler is not set higher than the level of any of
    the logging areas (see :py:func:`set_levels`), so that their records
    still get through.  The areas that don't have a level of their own
    follow the level of `logger`.
    """
    logger.setLevel(level)
    _add_output_filters(logger)
    lowest = _lowest_level(logger)
    for hdlr in logger.handlers:
        hdlr.setLevel(lowest)


def get_top(logger):
    """Return the logger that `logger` is the logger of a logging area of
    (see :py:func:`get_child`), or `logger` itself if it is not one.
    """
    return logger.__dict__.get('_ginga_top', logger) \
        if hasattr(logger, '__dict__') else logger


def get_child(logger, area):
    """Return the logger for the logging area `area` (e.g. ``'render'`` or
    ``'plugin.pick'``) of `logger`, the logger it is given to log to.

    If `logger` is itself the logger of an area, `area` is an area of the
    logger that one belongs to (see :py:func:`get_top`), not of it: e.g. a
    renderer given the logger of the ``viewer.image`` area logs in the
    ``render`` area, not ``viewer.image.render``.

    This is `logger` itself if it can't have areas: if it is not a
    :py:class:`logging.Logger` (e.g. a stand-in in a test), a
    :py:class:`NullLogger`, or a logger that is not registered with the
    :py:mod:`logging` module and is not a :py:class:`GingaLogger` (whose
    standard children would be registered loggers, not writing to its
    handlers).
    """
    top = get_top(logger)
    if isinstance(top, NullLogger):
        return top
    if not (isinstance(top, GingaLogger) or
            (isinstance(top, logging.Logger) and
             logging.Logger.manager.loggerDict.get(top.name) is top)):
        # a plain logger that is not registered -- can't have areas
        # (a registered one, e.g. from an application that embeds Ginga,
        # can: its areas are its standard children)
        return logger
    child = top.getChild(area)
    child._ginga_top = top
    return child


def parse_levels(spec):
    """Parse a specification of the levels of logging areas, such as
    ``'render=debug,plugin.pick=10'``, into a dict of area: level (int).
    A level is a number or a name (e.g. ``debug``, ``INFO``).
    """
    levels = {}
    for item in spec.split(','):
        item = item.strip()
        if not item:
            continue
        area, sep, level = item.partition('=')
        area, level = area.strip(), level.strip()
        if not sep or not area or not level:
            raise ValueError("expected AREA=LEVEL in the logging areas, "
                             "not '%s'" % (item))
        if level.isdigit():
            levels[area] = int(level)
        else:
            num = logging.getLevelName(level.upper())
            if not isinstance(num, int):
                raise ValueError("unknown logging level '%s' for area "
                                 "'%s'" % (level, area))
            levels[area] = num
    return levels


def set_levels(logger, levels):
    """Set the levels of logging areas of `logger`.

    Parameters
    ----------
    logger : `logging.Logger`
        The logger the areas belong to (see :py:func:`get_child`).

    levels : dict or str
        Area: level, or a string to parse with :py:func:`parse_levels`.
        A level of `None` (or ``logging.NOTSET``) makes an area follow the
        level of the logger again.
    """
    logger = get_top(logger)
    if isinstance(levels, str):
        levels = parse_levels(levels)
    for area, level in levels.items():
        child = get_child(logger, area)
        if child is logger:
            raise ValueError("logger '%s' can't have logging areas" % (
                getattr(logger, 'name', logger)))
        child.setLevel(logging.NOTSET if level is None else level)
    # let the areas' records through the handlers (the logger's own level
    # keeps out the rest)
    _add_output_filters(logger)
    lowest = _lowest_level(logger)
    for hdlr in logger.handlers:
        if hdlr.level > lowest:
            hdlr.setLevel(lowest)


#: What the hand-written NullLogger printed when given a file, kept so that
#: output looks the same as it did.
NULL_LOG_FORMAT = '| %(levelname)1.1s | %(message)s'


class NullLogger(logging.Logger):
    """A logger for code that has not been given one.

    Used in place of a real logger when logging should be suppressed, or to
    avoid the overhead of one.

    It is a real :py:class:`logging.Logger`, which is what makes it safe to
    put in place of one.  The stand-in it replaces accepted the level
    methods and little else, and what it did accept it did not always
    honour:

    * ``critical()`` could not be called at all -- its ``msg`` was declared
      keyword-only after ``*args``, so every call raised TypeError;
    * ``exception()``, ``log()``, ``isEnabledFor()`` and ``setLevel()`` were
      simply absent, so code written against the standard library got an
      AttributeError from the object meant to stand in for it;
    * ``error()`` accepted ``exc_info`` and ignored it;
    * arguments were accepted and dropped, so ``info("x %s", 1)`` logged the
      format string;
    * ``addHandler()`` did nothing, so a handler added to one was silently
      never used.

    Taking the arguments rather than a pre-formatted message is also what
    makes it cheap: a disabled logger never formats them, where a caller
    interpolating its own pays whether or not anything reads the result.

    :param name: As :py:class:`logging.Logger`.  One is invented when none
        is given, so that two throwaway loggers cannot share handlers.
    :param level: As :py:class:`logging.Logger`.  The default discards
        everything -- it is above CRITICAL, so no record is built at any
        level -- unless ``f_out`` says otherwise.
    :param f_out: Write records here instead of discarding them.
    """

    #: Names for the unnamed.  Deliberately not registered with the logging
    #: manager: these are throwaways, and a process that makes many should
    #: not accumulate them.
    _serial = itertools.count()

    def __init__(self, name=None, level=None, f_out=None):
        if name is None:
            name = 'ginga-null-%d' % (next(self._serial),)
        if level is None:
            # Nothing at all, unless somewhere was named to write it.
            level = (logging.DEBUG if f_out is not None
                     else logging.CRITICAL + 1)
        super().__init__(name, level)

        # This stands in for having no logger, not for a quiet route into
        # the root logger's handlers.
        self.propagate = False

        if f_out is None:
            self.addHandler(logging.NullHandler())
        else:
            handler = logging.StreamHandler(f_out)
            handler.setFormatter(logging.Formatter(NULL_LOG_FORMAT))
            self.addHandler(handler)

    def warn(self, msg, *args, **kwargs):
        """Kept because callers use it and Python 3.13 removed it."""
        return self.warning(msg, *args, **kwargs)

    def getChild(self, suffix):
        """A null logger has no logging areas: return itself (a standard
        child would be a registered logger, writing to the root logger's
        handlers)."""
        return self


def get_logger(name='ginga', level=None, null=False,
               options=None, log_file=None, log_stderr=False):

    if null or ((options is not None) and hasattr(options, 'nulllogger') and
                options.nulllogger):
        # User wants a Null Logger
        return NullLogger()

    # Create a logger
    logger = GingaLogger('ginga')

    if level is None:
        if (options is not None) and (options.loglevel is not None):
            level = options.loglevel
        else:
            level = logging.WARN
    # NOTE: the level is set on the logger (so that a call below it doesn't
    # even make a log record), as well as on its handlers (as it always
    # has been; see set_level()).  The levels of any logging areas are set
    # at the end, when the handlers are in place.
    logger.setLevel(level)

    fmt = logging.Formatter(LOG_FORMAT)
    if (not log_file) and (options is not None) and (options.logfile is not None):
        log_file = options.logfile

    if log_file is not None:
        if ((options is not None) and (getattr(options, 'rmlog', False)) and
                os.path.exists(log_file)):
            os.remove(log_file)
        maxsize = getattr(options, 'logsize', None)
        maxsize = log_maxsize if maxsize is None else maxsize
        backups = getattr(options, 'logbackups', None)
        backups = log_backups if backups is None else backups
        fileHdlr = logging.handlers.RotatingFileHandler(
            log_file, maxBytes=maxsize, backupCount=backups)
        fileHdlr.setLevel(level)
        fileHdlr.setFormatter(fmt)
        logger.addHandler(fileHdlr)

    if (not log_stderr) and (options is not None) and (options.logstderr):
        log_stderr = options.logstderr

    if log_stderr:
        stderrHdlr = logging.StreamHandler()
        stderrHdlr.setLevel(level)
        stderrHdlr.setFormatter(fmt)
        logger.addHandler(stderrHdlr)

    if ((options is not None) and hasattr(options, 'pidfile') and
        options.pidfile is not None):
        # user specified a path to a pid file
        with open(options.pidfile, 'w') as pid_f:
            pid_f.write("{}\n".format(os.getpid()))

    areas = getattr(options, 'logareas', None)
    if areas:
        set_levels(logger, areas)

    return logger


def addlogopts(parser):
    if hasattr(parser, 'add_option'):
        # older OptParse
        add_argument = parser.add_option
    else:
        # newer ArgParse
        add_argument = parser.add_argument

    add_argument("--log", dest="logfile", metavar="FILE",
                 help="Write logging output to FILE")
    add_argument("--loglevel", dest="loglevel", metavar="LEVEL",
                 default=20, type=int,
                 help="Set logging level to LEVEL")
    add_argument("--log-areas", dest="logareas", metavar="AREA=LEVEL,...",
                 default=None,
                 help="Set the logging level of logging areas, e.g. "
                 "render=debug,plugin.pick=debug (see ginga.misc.log)")
    add_argument("--lognull", dest="nulllogger", default=False,
                 action="store_true",
                 help="Use a null logger")
    add_argument("--logsize", dest="logsize", metavar="NUMBYTES",
                 type=int, default=log_maxsize,
                 help="Set maximum size of the log file to NUMBYTES")
    add_argument("--logbackups", dest="logbackups", metavar="NUM",
                 type=int, default=log_backups,
                 help="Set maximum number of backups to NUM")
    add_argument("--pidfile", dest="pidfile", metavar="FILE",
                 help="Write pid of process to FILE")
    add_argument("--rmlog", dest="rmlog", default=False,
                 action="store_true",
                 help="Remove log if present (don't append)")
    add_argument("--stderr", dest="logstderr", default=False,
                 action="store_true",
                 help="Copy logging also to stderr")
