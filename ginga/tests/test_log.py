#
# test_log.py -- the logging helpers
#
"""NullLogger stands in for a logger when there is not one, so what matters
is that it can be used exactly like one.  The version it replaces could not:
critical() raised on every call, several standard methods were missing, and
arguments and handlers given to it were silently dropped.
"""

import io
import logging
import warnings
from argparse import ArgumentParser

import pytest

from ginga.misc import log
from ginga.misc.log import NullLogger, get_logger


def test_it_is_a_real_logger():
    assert isinstance(NullLogger(), logging.Logger)


def test_it_takes_the_constructor_arguments_a_logger_takes():
    logger = NullLogger('myname', logging.DEBUG)

    assert logger.name == 'myname'
    assert logger.level == logging.DEBUG


def test_it_can_be_built_with_nothing_at_all():
    """Which is how every caller builds it."""
    logger = NullLogger()

    assert logger.name
    assert not logger.isEnabledFor(logging.CRITICAL), 'discards by default'


def test_two_of_them_do_not_share_handlers():
    first, second = NullLogger(), NullLogger()

    assert first.name != second.name
    assert len(first.handlers) == 1 and len(second.handlers) == 1


def test_nothing_escapes_to_the_root_logger():
    """It stands in for having no logger, not for a quiet way into somebody
    else's output."""
    assert not NullLogger().propagate


# ------------------------------------------------ what used to be broken --

def test_critical_can_be_called_at_all():
    """It was declared critical(self, *args, msg), so msg was keyword-only
    and every ordinary call raised TypeError."""
    NullLogger().critical('the sky is falling')


@pytest.mark.parametrize('method,args', [
    ('exception', ('x',)),
    ('log', (logging.INFO, 'x')),
    ('isEnabledFor', (logging.DEBUG,)),
    ('setLevel', (logging.DEBUG,)),
    ('warn', ('x',)),
])
def test_the_methods_that_were_missing(method, args):
    """Code written against the standard library got an AttributeError from
    the object that exists to stand in for it."""
    getattr(NullLogger(), method)(*args)


def test_arguments_are_used_rather_than_dropped():
    """info("x %s", 1) used to log the format string."""
    stream = io.StringIO()
    NullLogger(f_out=stream).info('a %s and a %d', 'string', 2)

    assert 'a string and a 2' in stream.getvalue()


def test_exc_info_is_honoured_rather_than_accepted_and_ignored():
    stream = io.StringIO()
    logger = NullLogger(f_out=stream)
    try:
        raise RuntimeError('kaboom')
    except RuntimeError:
        logger.error('it failed', exc_info=True)

    written = stream.getvalue()
    assert 'it failed' in written
    assert 'kaboom' in written, 'the traceback should be there too'
    assert 'RuntimeError' in written


def test_a_handler_added_is_actually_used():
    """addHandler() did nothing, so anything added to one never saw a
    record."""
    records = []

    class Collecting(logging.Handler):
        def emit(self, record):
            records.append(record)

    logger = NullLogger(level=logging.DEBUG)
    logger.addHandler(Collecting())
    logger.info('heard')

    assert [r.getMessage() for r in records] == ['heard']


# ------------------------------------------------------------- output --

def test_the_output_format_is_unchanged():
    stream = io.StringIO()
    logger = NullLogger(f_out=stream)
    logger.debug('dee')
    logger.warning('dubya')
    logger.critical('see')

    assert stream.getvalue().splitlines() == ['| D | dee', '| W | dubya',
                                              '| C | see']


def test_given_a_file_it_writes_and_otherwise_it_does_not():
    stream = io.StringIO()
    assert NullLogger(f_out=stream).isEnabledFor(logging.DEBUG)
    assert not NullLogger().isEnabledFor(logging.DEBUG)


def test_get_logger_still_hands_one_back():
    assert isinstance(get_logger(null=True), NullLogger)


# -------------------------------------------- redirecting other loggers --

"""A library that configures its own handlers keeps its messages out of the
viewer's log.  astropy is the one that matters: it installs a StreamHandler
on stderr, so on the desktop its messages bypass the Log plugin, and in-situ
under Pyodide -- where stderr is rendered into the page -- they are painted
behind the viewer.  ReferenceViewer.redirect_logger() hands such a logger
the viewer's own handlers instead.
"""


def _collecting_viewer():
    """A ReferenceViewer whose logger just collects, as the GUI handler
    would once build_toplevel() has attached it."""
    from ginga.rv.main import ReferenceViewer

    records = []

    class Collecting(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())

    rv = ReferenceViewer()
    rv.logger = logging.Logger('ginga')
    rv.logger.addHandler(Collecting())
    return rv, records


def test_redirect_logger_hands_over_our_handlers():
    rv, records = _collecting_viewer()
    other = logging.getLogger('test_redirect_target')
    other.addHandler(logging.StreamHandler(io.StringIO()))

    rv.redirect_logger('test_redirect_target')

    assert other.handlers == rv.logger.handlers, \
        "the library's own handlers should be replaced by ours"
    other.warning('heard by the viewer')
    assert records == ['heard by the viewer']


def test_redirect_logger_keeps_the_messages_off_stderr(capsys):
    """The point of it: nothing lands on stderr, which under Pyodide is
    the page the viewer is drawn on."""
    rv, records = _collecting_viewer()
    other = logging.getLogger('test_redirect_stderr')
    other.addHandler(logging.StreamHandler())      # i.e. sys.stderr

    other.warning('before')
    assert 'before' in capsys.readouterr().err

    rv.redirect_logger('test_redirect_stderr')
    other.warning('after')

    assert capsys.readouterr().err == ''
    assert records == ['after']


def test_redirect_logger_catches_a_sublogger_too():
    """astropy logs from astropy.wcs, astropy.io.fits and friends; those
    propagate to the parent, so redirecting the parent is enough."""
    rv, records = _collecting_viewer()
    rv.redirect_logger('test_redirect_parent')

    logging.getLogger('test_redirect_parent.child').warning('from a child')

    assert records == ['from a child']


# ------------------------------------------------- warnings and the GUI --

"""Python warnings are a second stream of messages that has to end up
somewhere.  The reference viewer captures them into the 'py.warnings'
logger, but ``run()`` used to hand them straight back to stderr for the
life of the application -- fine on a desktop, where stderr is the
terminal, and wrong in-situ under Pyodide, where stderr is rendered into
the page the viewer is drawn on.  In-situ the capture is left in place so
they reach the Log plugin instead.
"""


def test_disable_warnings_sends_them_to_stderr(capsys):
    """What the desktop wants: a plain warning on the terminal."""
    from ginga.rv.main import disable_warnings

    try:
        disable_warnings()
        warnings.simplefilter('always')
        warnings.warn('axes sizes collapsed to zero', UserWarning)

        assert 'axes sizes collapsed to zero' in capsys.readouterr().err
    finally:
        logging.captureWarnings(False)


def test_captured_warnings_reach_the_viewers_log_not_stderr(capsys):
    """What in-situ needs: the same warning in the viewer's log, and
    nothing on stderr, since there stderr is the page."""
    rv, records = _collecting_viewer()
    try:
        logging.captureWarnings(True)
        rv.redirect_logger('py.warnings')
        warnings.simplefilter('always')
        warnings.warn('axes sizes collapsed to zero', UserWarning)

        assert capsys.readouterr().err == ''
        assert len(records) == 1
        assert 'axes sizes collapsed to zero' in records[0]
    finally:
        logging.captureWarnings(False)


def test_log_file_size_and_backups_from_options(tmp_path):
    argprs = ArgumentParser()
    log.addlogopts(argprs)
    logfile = str(tmp_path / 'ginga.log')
    for args, maxsize, backups in [
            ([], log.log_maxsize, log.log_backups),
            (['--logsize', '1000', '--logbackups', '2'], 1000, 2)]:
        options = argprs.parse_args(['--log', logfile] + args)
        logger = get_logger(options=options)
        handler = logger.handlers[0]
        assert handler.maxBytes == maxsize
        assert handler.backupCount == backups
        handler.close()
