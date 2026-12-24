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
        logger.exception('it failed')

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


# ------------------------------------------------------ logging areas --

"""Parts of Ginga log to a child of the logger they are given, for their
*area* ('render', 'plugin.<Name>'), so that each area's level can be set on
its own, while its records still go to the logger's handlers."""


class Collect(logging.Handler):
    def __init__(self, level=logging.NOTSET):
        super().__init__(level)
        self.records = []

    def emit(self, record):
        self.records.append((record.name, record.levelname,
                             record.getMessage()))


def _logger(level=logging.INFO):
    from ginga.misc import log
    logger = log.get_logger(level=level)
    hdlr = Collect(level)
    logger.addHandler(hdlr)
    return logger, hdlr


def test_an_area_logs_to_the_loggers_handlers():
    from ginga.misc import log
    logger, hdlr = _logger()
    render = log.get_child(logger, 'render')
    assert render.name == 'ginga.render'
    assert log.get_child(logger, 'render') is render
    render.info("drawn %d", 3)
    render.debug("not logged")
    assert hdlr.records == [('ginga.render', 'INFO', 'drawn 3')]


def test_an_area_can_log_more_than_the_logger():
    from ginga.misc import log
    logger, hdlr = _logger()
    log.set_levels(logger, 'render=debug,plugin.Pick=10')
    log.get_child(logger, 'render').debug("render debug")
    log.get_child(logger, 'plugin.Pick').debug("Pick debug")
    log.get_child(logger, 'plugin.Cuts').debug("Cuts debug")
    logger.debug("ginga debug")
    assert [r[2] for r in hdlr.records] == ['render debug', 'Pick debug']
    # nested areas: Pick is in the 'plugin' area
    assert log.get_child(logger, 'plugin.Pick').parent is \
        log.get_child(logger, 'plugin')


def test_an_area_can_log_less_than_the_logger():
    from ginga.misc import log
    logger, hdlr = _logger(logging.DEBUG)
    log.set_levels(logger, {'plugin': logging.WARNING})
    log.get_child(logger, 'plugin.Pick').info("quiet")
    log.get_child(logger, 'render').debug("loud")
    assert [r[2] for r in hdlr.records] == ['loud']


def test_levels_changed_later_take_effect():
    """The logging module only refreshes the levels cached by registered
    loggers; Ginga's are not registered."""
    from ginga.misc import log
    logger, hdlr = _logger()
    render = log.get_child(logger, 'render')
    render.debug("1")                   # caches 'debug not enabled'
    log.set_levels(logger, {'render': logging.DEBUG})
    render.debug("2")
    log.set_levels(logger, {'render': None})       # follow the logger
    render.debug("3")
    log.set_level(logger, logging.DEBUG)
    render.debug("4")
    assert [r[2] for r in hdlr.records] == ['2', '4']


def test_set_level_sets_the_handlers_but_not_above_an_area():
    from ginga.misc import log
    logger, hdlr = _logger()
    log.set_level(logger, logging.WARNING)
    assert logger.level == hdlr.level == logging.WARNING
    log.set_levels(logger, 'render=debug')
    assert hdlr.level == logging.DEBUG
    log.set_level(logger, logging.ERROR)
    assert hdlr.level == logging.DEBUG
    logger.warning("no")
    log.get_child(logger, 'render').debug("yes")
    assert [r[2] for r in hdlr.records] == ['yes']


def test_handler_levels_are_as_they_were():
    """Code outside Ginga reads and sets the levels of the handlers of the
    loggers get_logger() makes (e.g. to pass them on to another logger)."""
    from ginga.misc import log
    logger = log.get_logger(level=logging.INFO, log_stderr=True)
    assert [h.level for h in logger.handlers] == [logging.INFO]
    assert logger.level == logging.INFO


def test_a_call_below_the_level_makes_no_record():
    logger, hdlr = _logger()
    made = []
    logger.addFilter(lambda rec: made.append(rec) or True)
    logger.debug("x")
    assert made == [] and not logger.isEnabledFor(logging.DEBUG)


def test_the_areas_option():
    import argparse
    from ginga.misc import log
    parser = argparse.ArgumentParser()
    log.addlogopts(parser)
    options = parser.parse_args(['--loglevel=30',
                                 '--log-areas=render=debug,plugin.Pick=info'])
    logger = log.get_logger(options=options)
    assert logger.level == logging.WARNING
    assert log.get_child(logger, 'render').getEffectiveLevel() == \
        logging.DEBUG
    assert log.get_child(logger, 'plugin.Pick').getEffectiveLevel() == \
        logging.INFO
    assert log.get_child(logger, 'plugin.Cuts').getEffectiveLevel() == \
        logging.WARNING


@pytest.mark.parametrize('spec', ['render', 'render=', '=debug',
                                  'render=loud'])
def test_bad_areas(spec):
    from ginga.misc import log
    with pytest.raises(ValueError):
        log.parse_levels(spec)


def test_loggers_that_cant_have_areas():
    from unittest import mock
    from ginga.misc import log
    null = NullLogger()
    assert log.get_child(null, 'render') is null
    stand_in = mock.Mock()
    assert log.get_child(stand_in, 'render') is stand_in
    # an unregistered logger that isn't Ginga's: its standard children
    # would be registered ones, not logging to its handlers
    plain = logging.Logger('plain')
    assert log.get_child(plain, 'render') is plain
    with pytest.raises(ValueError):
        log.set_levels(plain, 'render=debug')


def test_a_registered_logger_has_standard_areas():
    """e.g. the logger of an application that embeds Ginga."""
    from ginga.misc import log
    app = logging.getLogger('test_log_app')
    assert log.get_child(app, 'render') is \
        logging.getLogger('test_log_app.render')


def test_an_area_of_an_area_is_an_area_of_the_top_logger():
    from ginga.misc import log
    logger, hdlr = _logger()
    viewer = log.get_child(logger, 'viewer.image')
    assert log.get_top(viewer) is logger
    assert log.get_top(logger) is logger
    # e.g. a renderer given a viewer's logger logs in 'render'
    render = log.get_child(viewer, 'render')
    assert render is log.get_child(logger, 'render')
    assert render.name == 'ginga.render'
    # and setting the areas of an area's logger sets those of the top one
    log.set_levels(viewer, 'render=debug')
    assert render.level == logging.DEBUG


def test_an_area_of_a_registered_area_is_an_area_of_the_top_logger():
    from ginga.misc import log
    app = logging.getLogger('test_log_app2')
    viewer = log.get_child(app, 'viewer.image')
    assert viewer is logging.getLogger('test_log_app2.viewer.image')
    assert log.get_top(viewer) is app
    assert log.get_child(viewer, 'render') is \
        logging.getLogger('test_log_app2.render')


def test_a_part_of_an_area_follows_its_level():
    from ginga.misc import log
    logger, hdlr = _logger()
    image = log.get_child(logger, 'viewer.image')
    log.set_levels(logger, 'viewer=debug')
    image.debug("logged")
    log.set_levels(logger, 'viewer.image=warning')
    image.info("not logged")
    assert [r[2] for r in hdlr.records] == ["logged"]


def test_renderers_and_plugins_log_in_their_areas():
    from unittest import mock
    from ginga.misc import log
    from ginga.pilw.ImageViewPil import CanvasView
    from ginga.GingaPlugin import LocalPlugin, GlobalPlugin
    logger, hdlr = _logger()
    viewer = CanvasView(logger=logger)
    assert viewer.logger is log.get_child(logger, 'viewer.image')
    # not 'viewer.image.render'
    assert viewer.renderer.logger is log.get_child(logger, 'render')
    # the stages of its pipeline log in the same area
    assert all(stage.logger is viewer.renderer.logger
               for stage in viewer.renderer.pipeline)

    class Pick(LocalPlugin):
        pass

    class Thing(GlobalPlugin):
        def __str__(self):
            return 'thing'

    fv = mock.Mock()
    fv.logger = logger
    # named by str(plugin) -- the ident it is given by the plugin manager
    plugin = Pick(fv, viewer, ident='pick2')
    assert plugin.logger is log.get_child(logger, 'plugin.pick2')
    # ...or by its class if it has no name
    plugin = Pick(fv, viewer)
    assert plugin.logger is log.get_child(logger, 'plugin.pick')
    plugin = Thing(fv, ident='other')
    assert plugin.logger is log.get_child(logger, 'plugin.thing')
    # a plugin given the logger of an area still logs in its own
    fv.logger = log.get_child(logger, 'ginga')
    plugin = Thing(fv)
    assert plugin.logger is log.get_child(logger, 'plugin.thing')


@pytest.mark.parametrize('area, make', [
    ('viewer.table', lambda lg: _table_viewer(lg)),
    ('data.image', lambda lg: _image(lg)),
    ('data.image', lambda lg: _astro_image(lg)),
    ('data.table', lambda lg: _table(lg)),
    ('data.plot', lambda lg: _plotable(lg)),
])
def test_viewers_and_data_log_in_their_areas(area, make):
    from ginga.misc import log
    logger, hdlr = _logger()
    assert make(logger).logger is log.get_child(logger, area)


def _table_viewer(logger):
    from ginga.table.TableView import TableViewBase
    return TableViewBase(logger=logger)


def _image(logger):
    from ginga.BaseImage import BaseImage
    return BaseImage(logger=logger)


def _astro_image(logger):
    from ginga.AstroImage import AstroImage
    return AstroImage(logger=logger)


def _table(logger):
    from ginga.table.AstroTable import AstroTable
    return AstroTable(logger=logger)


def _plotable(logger):
    from ginga.plot.Plotable import Plotable
    return Plotable(logger=logger)


def test_the_plot_viewer_has_its_area():
    # (making one needs matplotlib and a GUI toolkit)
    from ginga.plot.PlotView import PlotViewBase
    assert PlotViewBase.log_area == 'viewer.plot'


def test_viewers_and_data_without_a_logger():
    from ginga.misc import log
    from ginga.BaseImage import BaseImage
    from ginga.pilw.ImageViewPil import CanvasView
    assert isinstance(CanvasView().logger, log.NullLogger)
    assert BaseImage().logger is \
        logging.getLogger('BaseImage').getChild('data.image')


def _two_outputs(level=logging.INFO):
    # a logger with two handlers: e.g. a log file, and a GUI log pane
    from ginga.misc import log
    logger = log.get_logger(level=level)
    out_file, pane = Collect(level), Collect(level)
    logger.addHandler(out_file)
    logger.addHandler(pane)
    return logger, out_file, pane


def _messages(hdlr):
    return [r[2] for r in hdlr.records]


def test_an_output_can_show_more_than_the_logger():
    from ginga.misc import log
    logger, out_file, pane = _two_outputs()
    log.set_output_level(logger, pane, logging.DEBUG)
    assert log.get_output_level(logger, pane) == logging.DEBUG
    assert log.get_level(logger) == logging.INFO
    viewer = log.get_child(logger, 'viewer.image')
    logger.debug("top debug")
    viewer.debug("area debug")
    logger.info("top info")
    assert _messages(pane) == ["top debug", "area debug", "top info"]
    assert _messages(out_file) == ["top info"]


def test_an_output_can_show_less_than_the_logger():
    from ginga.misc import log
    logger, out_file, pane = _two_outputs()
    log.set_output_level(logger, pane, logging.WARNING)
    # the logger makes no more records than before
    assert logger.level == logging.INFO
    logger.info("info")
    logger.warning("warning")
    assert _messages(pane) == ["warning"]
    assert _messages(out_file) == ["info", "warning"]


def test_areas_have_their_level_in_every_output():
    from ginga.misc import log
    logger, out_file, pane = _two_outputs()
    log.set_output_level(logger, pane, logging.WARNING)
    log.set_levels(logger, 'render=debug')
    render = log.get_child(logger, 'render')
    render.debug("render debug")
    logger.info("top info")
    logger.debug("top debug")
    assert _messages(pane) == ["render debug"]
    assert _messages(out_file) == ["render debug", "top info"]
    # and when the pane shows more than the logger
    log.set_output_level(logger, pane, logging.DEBUG)
    logger.debug("top debug 2")
    assert _messages(pane) == ["render debug", "top debug 2"]
    assert _messages(out_file) == ["render debug", "top info"]


def test_the_other_outputs_follow_the_logger_level():
    # e.g. a program that sets the level of the logger (and its handlers)
    # after an output has been given a level of its own
    from ginga.misc import log
    logger, out_file, pane = _two_outputs()
    log.set_output_level(logger, pane, logging.DEBUG)
    logger.setLevel(logging.WARNING)
    out_file.setLevel(logging.WARNING)
    logger.info("info")
    assert _messages(out_file) == []
    assert _messages(pane) == ["info"]
    log.set_level(logger, logging.DEBUG)
    logger.debug("debug")
    assert _messages(out_file) == ["debug"]


def test_raising_an_output_level_raises_the_logger_level_again():
    from ginga.misc import log
    logger, out_file, pane = _two_outputs()
    log.set_output_level(logger, pane, logging.DEBUG)
    assert logger.level == logging.DEBUG
    log.set_output_level(logger, pane, logging.ERROR)
    assert logger.level == logging.INFO
    assert not logger.isEnabledFor(logging.DEBUG)


def test_output_level_of_a_plain_logger_sets_the_handler():
    from ginga.misc import log
    logger = logging.Logger('test_log_plain')
    hdlr = Collect()
    logger.addHandler(hdlr)
    log.set_output_level(logger, hdlr, logging.WARNING)
    assert hdlr.level == logging.WARNING
    assert log.get_output_level(logger, hdlr) == logging.WARNING


def test_area_formatter_and_areas():
    from ginga.misc import log
    logger, out_file, pane = _two_outputs()
    fmt = log.AreaFormatter(logger, fmt='%(area)s: %(message)s')
    texts = []

    class Format(logging.Handler):
        def emit(self, record):
            texts.append(fmt.format(record))

    logger.addHandler(Format())
    viewer = log.get_child(logger, 'viewer.image')
    viewer.info("in viewer")
    logger.info("in top")
    logging.getLogger('test_log_other').addHandler(logger.handlers[-1])
    logging.getLogger('test_log_other').warning("elsewhere")
    assert texts == ["viewer.image: in viewer", "-: in top",
                     "test_log_other: elsewhere"]
    assert log.get_area(viewer, 'ginga.viewer.image') == 'viewer.image'
    assert log.get_areas(viewer) == ['viewer', 'viewer.image']
    # the log file's format is unchanged
    assert '%(area)s' not in log.LOG_FORMAT
