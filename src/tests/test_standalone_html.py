"""Unit tests for ``src/standalone_html.py``.

What is being tested, and why
-----------------------------
``src/standalone_html.py`` lets a notebook POD (for example
``diagnostics/blocking_neale_nb/blocking_main.ipynb``) run in three ways:

- **framework**: started by the MDTF framework (``./mdtf -f input.yml``);
- **headless**: started from the command line without Jupyter
  (``python -m src.standalone_html run <notebook> --config <input.yml>``);
- **interactive**: run cell by cell in Jupyter or VS Code, with the settings
  typed into the notebook.

In the two stand-alone modes (headless and interactive) the module does work
the framework would otherwise do: it reads the runtime config and the POD
settings, decides where output goes, finds the model data in an ESM-intake
catalog, translates the variable name to the model's naming convention, takes
the 500 hPa level, and writes the framework's output layout (POD page,
``index.html``, logs, tar file).

A mistake in any of these is easy to miss: a notebook run can finish and make
figures while having used the wrong level, the wrong settings file or the
wrong output folder. These tests check each step on its own, with known
inputs and known answers, so such mistakes show up as a failing test instead
of a wrong figure.

What is NOT tested here
-----------------------
- The science in the POD (the blocking indices): that is the POD's own code.
- A full notebook run on real data: that needs model and observational data
  (on NCAR GLADE for the blocking POD) and is checked by hand with a headless
  run, see ``diagnostics/blocking_neale_nb/blocking_notebook_example.yml``.
- The look of the html pages and the figures on them. The tests only check
  that the template values and the case table are filled in
  (``TestOutputLayout``); the pages themselves are checked by eye after a
  headless run.

How the tests work
------------------
- No real data are needed. Each test that writes files makes its own
  temporary directory (``TempDirTestCase``) and deletes it afterwards.
- Model data are tiny synthetic netCDF files (4 days on a 3 x 5 grid) listed
  in a small ESM-intake catalog written by the test
  (``TestOpenCatalogVar``). Because the test makes the data, it knows the
  right answer: for example, a 3D field built as (0.5 x Z, Z, 2 x Z) on 850,
  500 and 250 hPa must give back exactly Z at 500 hPa.
- The run mode is chosen from environment variables (see
  ``standalone_html.detect_run_mode``). ``clean_env()`` replaces
  ``os.environ`` for the duration of a test, so the tests give the same result
  whatever is set in the shell that runs them (for example inside a framework
  run, where ``POD_HOME`` is set).
- The POD settings and runtime config used by the tests are the text blocks
  ``POD_SETTINGS_TEXT`` and ``RUNTIME_YML_TEMPLATE`` below, in the same
  formats as a POD's ``settings.jsonc`` and an ``input_*.yml`` file.

How to run them
---------------
From the top of the MDTF-diagnostics repository, with the MDTF python
environment (``_MDTF_python3_base``, which has xarray and intake-esm):

    python -m unittest src.tests.test_standalone_html        # this file
    python -m unittest -v src.tests.test_standalone_html     # one line per test
    python -m unittest src.tests.test_standalone_html.TestRunMode   # one class

The run takes about 30 seconds, most of it importing the framework. The
catalog tests are skipped, not failed, if xarray or intake-esm is missing.
The framework prints many deprecation warnings while it imports; they are
not test failures. The last lines say how many tests ran and ``OK`` or
``FAILED``.

When to run them, and how to add one
------------------------------------
Run them after any change to ``src/standalone_html.py``, or to the framework
code it uses (``src/output_manager.py``, ``src/preprocessor.py``,
``src/translation.py``, ``src/util/path_utils.py``, the
``data/fieldlist_*.jsonc`` tables), and after changing how
``src/environment_manager.py`` runs notebooks (``TestNotebookKernel``). To add a test, add a method whose name
starts with ``test_`` to the class for that part of the module (or a new
class), give it a docstring that says what it checks and why it matters, and
use ``TempDirTestCase`` if it writes files and ``clean_env()`` if it depends
on the run mode.
"""
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import types
import unittest
from unittest import mock

import numpy as np

from src import standalone_html as sh
from src import util

try:
    import intake_esm  # noqa: F401
    import xarray as xr
    HAVE_DATA_LIBS = True
except ImportError:
    HAVE_DATA_LIBS = False

# Name of the made-up POD the tests use (also the name of its output folder)
POD = 'test_pod'

# POD settings in settings.jsonc format (// comments are allowed, as in the
# framework). One variable, as in blocking_neale_nb: daily geopotential height
# at 500 hPa. The POD's own convention is CMIP, so the variable is "zg" with a
# scalar coordinate lev = 500 hPa.
POD_SETTINGS_TEXT = """
// test POD settings
{
  "settings": {
    "driver": "test_pod.ipynb",
    "long_name": "Test POD",
    "convention": "cmip",       // the POD's own naming convention
    "runtime_requirements": {"python3": ["xarray"]},
    "pod_env_vars": {"MY_SEASON": "DJF", "MY_FLAG": true}
  },
  "dimensions": {
    "lat": {"standard_name": "latitude", "units": "degrees_north", "axis": "Y"},
    "lon": {"standard_name": "longitude", "units": "degrees_east", "axis": "X"},
    "lev": {"standard_name": "air_pressure", "units": "hPa", "positive": "down", "axis": "Z"},
    "time": {"standard_name": "time"}
  },
  "varlist": {
    "zg": {
      "standard_name": "geopotential_height",
      "units": "m",
      "realm": "atmos",
      "frequency": "day",
      "dimensions": ["time", "lat", "lon"],
      "scalar_coordinates": {"lev": 500}
    }
  }
}
"""

# Runtime config in input_*.yml format, with one CESM-convention case.
# The {placeholders} are filled in by TempDirTestCase.runtime_yml().
RUNTIME_YML_TEMPLATE = """
# runtime config in input_*.yml format
case_list:
  "test_case_A":
    model: "CESM"
    convention: "CESM"
    startdate: "00010101000000"
    enddate:   "00021231000000"
DATA_CATALOG: "{catalog}"
OBS_DATA_ROOT: "{obs_root}"
WORK_DIR: "{work_dir}"
overwrite: {overwrite}
"""

# Environment variables that decide the run mode (standalone_html.detect_run_mode)
# or change where settings and output come from
MODE_VARS = ('POD_HOME', 'case_env_file', sh.RUNTIME_CONFIG_ENV, sh.POD_SETTINGS_ENV,
             sh.OUTPUT_DIR_ENV, sh.DEFER_TAR_ENV)


def clean_env(**extra):
    """Context manager: ``os.environ`` without any of ``MODE_VARS``, plus *extra*.

    Use it around code that calls ``detect_run_mode`` or ``load_run_settings``,
    so the result does not depend on the shell the tests run in. The real
    environment is restored when the ``with`` block ends.
    """
    env = {k: v for k, v in os.environ.items() if k not in MODE_VARS}
    env.update(extra)
    return mock.patch.dict(os.environ, env, clear=True)


class TempDirTestCase(unittest.TestCase):
    """Base class for tests that write files.

    Each test gets a new empty directory, ``self.tmp``, which is also the run's
    WORK_DIR in ``runtime_yml()``. It is deleted after the test, whether the
    test passes or fails.
    """
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='test_standalone_html_')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def runtime_yml(self, overwrite=False, catalog='/dev/null/catalog.json', obs_root=''):
        """Runtime config text with WORK_DIR = ``self.tmp``. The default catalog
        path does not exist: tests that do not read data never open it."""
        return RUNTIME_YML_TEMPLATE.format(catalog=catalog, obs_root=obs_root,
                                           work_dir=self.tmp, overwrite=str(overwrite).lower())


class TestSettingsText(unittest.TestCase):
    """Reading the settings text.

    In an interactive run the settings are text typed into the notebook, in
    the same formats as the framework's files. These tests check that the text
    is read the way the framework reads the files, and that bad text gives a
    clear error instead of a failure later in the notebook.
    """
    def test_year_of(self):
        """Years come from the MDTF date formats used in case_list."""
        self.assertEqual(sh.year_of('19950101000000'), '1995')
        self.assertEqual(sh.year_of('0001-01-01'), '0001')    # model years keep 4 digits
        self.assertEqual(sh.year_of(19950101), '1995')        # YAML may give a number
        self.assertEqual(sh.year_of(''), '')

    def test_parse_pod_settings_allows_comments(self):
        """settings.jsonc text may contain // comments, as the framework allows."""
        s = sh.parse_pod_settings(POD_SETTINGS_TEXT)
        self.assertEqual(s['settings']['convention'], 'cmip')
        self.assertEqual(s['varlist']['zg']['scalar_coordinates'], {'lev': 500})

    def test_parse_runtime_yml(self):
        """input_*.yml text is read into a dict with the case list and paths."""
        cfg = sh.parse_runtime_yml(RUNTIME_YML_TEMPLATE.format(
            catalog='c.json', obs_root='', work_dir='/w', overwrite='false'))
        self.assertEqual(list(cfg['case_list']), ['test_case_A'])
        self.assertEqual(cfg['WORK_DIR'], '/w')

    def test_parse_runtime_yml_needs_case_list(self):
        """A runtime config without cases is refused at once: there would be
        nothing to analyse."""
        with self.assertRaises(ValueError):
            sh.parse_runtime_yml("WORK_DIR: /w\n")
        with self.assertRaises(ValueError):
            sh.parse_runtime_yml("just a string")

    def test_case_list_for_html(self):
        """The case list gets the keys the html templates use (CASENAME,
        FIRSTYR, LASTYR) and keeps the rest."""
        cfg = {'case_list': {'c1': {'startdate': '19790101', 'enddate': '19991231',
                                    'convention': 'CMIP'}}}
        cl = sh.case_list_for_html(cfg)
        self.assertEqual(cl['c1']['CASENAME'], 'c1')
        self.assertEqual((cl['c1']['FIRSTYR'], cl['c1']['LASTYR']), ('1979', '1999'))
        self.assertEqual(cl['c1']['convention'], 'CMIP')


class TestRunMode(unittest.TestCase):
    """Choosing the run mode.

    The notebook calls ``detect_run_mode()`` to decide where its settings come
    from. If it guessed wrong, a framework run could ignore the framework's
    settings, or a headless run could use the example settings typed in the
    notebook instead of the --config file. The rule: framework if POD_HOME and
    case_env_file are both set (the framework sets them), headless if
    MDTF_RUNTIME_CONFIG is set (the runner sets it), otherwise interactive.
    """
    def test_interactive(self):
        """No mode variables set: interactive."""
        with clean_env():
            self.assertEqual(sh.detect_run_mode(), 'interactive')

    def test_headless(self):
        """MDTF_RUNTIME_CONFIG set: headless."""
        with clean_env(**{sh.RUNTIME_CONFIG_ENV: '/some/input.yml'}):
            self.assertEqual(sh.detect_run_mode(), 'headless')

    def test_framework(self):
        """Framework variables win over a runtime config file."""
        with clean_env(POD_HOME='/pod', case_env_file='/w/case_info.yml',
                       **{sh.RUNTIME_CONFIG_ENV: '/some/input.yml'}):
            self.assertEqual(sh.detect_run_mode(), 'framework')

    def test_framework_needs_both_variables(self):
        """POD_HOME alone (e.g. left over in a user's shell) is not a framework run."""
        with clean_env(POD_HOME='/pod'):
            self.assertEqual(sh.detect_run_mode(), 'interactive')


class TestNotebookKernel(TempDirTestCase):
    """Which Python a framework or headless run of a notebook uses.

    The framework activates the POD's conda env and runs the notebook with
    nbconvert. nbconvert starts the kernel named in the notebook's saved
    metadata, and looks for kernels in the user's ~/.local/share/jupyter before
    the env's own, so without care the notebook can run in a different env from
    the one the framework chose. The framework therefore asks for the "python3"
    kernel and puts the env's kernels first on JUPYTER_PATH
    (``SubprocessRuntimePODWrapper.run_commands`` in ``src/environment_manager.py``),
    and the notebook checks the result (``standalone_html.check_kernel_env``,
    called by ``setup_run`` in framework runs). A headless run does the same
    with the env of the python that runs it (``standalone_html.notebook_kernel_options``).
    """
    def test_check_kernel_env_same_env(self):
        """The notebook's Python is the activated env: no error."""
        with mock.patch.dict(os.environ, {'CONDA_PREFIX': sys.prefix}):
            sh.check_kernel_env()

    def test_check_kernel_env_other_env(self):
        """The notebook's Python is not the activated env: a clear error at the
        start, instead of odd import errors or different results later."""
        with mock.patch.dict(os.environ, {'CONDA_PREFIX': os.path.join(self.tmp, 'other_env')}):
            with self.assertRaises(RuntimeError):
                sh.check_kernel_env()

    def test_check_kernel_env_no_conda(self):
        """No conda env activated (CONDA_PREFIX unset): nothing to check."""
        env = {k: v for k, v in os.environ.items() if k != 'CONDA_PREFIX'}
        with mock.patch.dict(os.environ, env, clear=True):
            sh.check_kernel_env()

    def _framework_command(self, language):
        """The shell commands the framework would run for a notebook POD whose
        saved kernel has *language*."""
        from src import environment_manager
        nb = os.path.join(self.tmp, 'pod.ipynb')
        with open(nb, 'w') as f:
            json.dump({'cells': [], 'nbformat': 4, 'nbformat_minor': 5,
                       'metadata': {'kernelspec': {'name': 'someones_kernel',
                                                   'language': language}}}, f)
        work_dir = os.path.join(self.tmp, 'work')
        os.makedirs(work_dir)
        pod = types.SimpleNamespace(program='jupyter', driver=nb,
                                    pod_env_vars={'WORK_DIR': work_dir})
        return ' && '.join(environment_manager.SubprocessRuntimePODWrapper(pod).run_commands())

    def test_framework_command_python_notebook(self):
        """Python notebook: run with the python3 kernel, the env's kernels first."""
        cmd = self._framework_command('python')
        self.assertIn('--ExecutePreprocessor.kernel_name=python3', cmd)
        self.assertIn('JUPYTER_PATH="$CONDA_PREFIX/share/jupyter', cmd)
        self.assertNotIn('someones_kernel', cmd)

    def test_framework_command_other_language(self):
        """A notebook in another language (e.g. R) keeps its own kernel."""
        cmd = self._framework_command('R')
        self.assertNotIn('kernel_name', cmd)
        self.assertNotIn('JUPYTER_PATH', cmd)

    def _notebook(self, language):
        nb = os.path.join(self.tmp, f'pod_{language}.ipynb')
        with open(nb, 'w') as f:
            json.dump({'cells': [], 'nbformat': 4, 'nbformat_minor': 5,
                       'metadata': {'kernelspec': {'name': 'someones_kernel',
                                                   'language': language}}}, f)
        return nb

    def test_headless_default_kernel(self):
        """Headless run, no --kernel: the python3 kernel of the runner's own env,
        found first on JUPYTER_PATH, whatever kernel the notebook was saved with.
        A new user only needs <env>/bin/python, no registered kernel."""
        env = {'JUPYTER_PATH': '/some/other/path'}
        opts = sh.notebook_kernel_options(self._notebook('python'), None, env)
        self.assertEqual(opts, ['--ExecutePreprocessor.kernel_name=python3'])
        self.assertEqual(env['JUPYTER_PATH'].split(os.pathsep),
                         [os.path.join(sys.prefix, 'share', 'jupyter'), '/some/other/path'])
        env = {}
        sh.notebook_kernel_options(self._notebook('python'), None, env)
        self.assertEqual(env['JUPYTER_PATH'], os.path.join(sys.prefix, 'share', 'jupyter'))

    def test_headless_kernel_option(self):
        """--kernel <name> is used as given, JUPYTER_PATH untouched."""
        env = {}
        self.assertEqual(sh.notebook_kernel_options(self._notebook('python'), 'mykernel', env),
                         ['--ExecutePreprocessor.kernel_name=mykernel'])
        self.assertNotIn('JUPYTER_PATH', env)

    def test_headless_other_language(self):
        """A notebook in another language (e.g. R) keeps its saved kernel."""
        env = {}
        self.assertEqual(sh.notebook_kernel_options(self._notebook('R'), None, env), [])
        self.assertNotIn('JUPYTER_PATH', env)


class TestLoadRunSettings(TempDirTestCase):
    """Collecting the run's settings and output paths (``load_run_settings``).

    This is the first thing the notebook does. It must read the right settings
    for the mode and put the output where the framework would: in
    ``<WORK_DIR>/MDTF_output/<pod>``, with a new version (MDTF_output.v1, ...)
    rather than overwriting an earlier run unless ``overwrite`` is set.
    """
    def test_interactive(self):
        """Interactive: settings from the notebook text; framework output paths."""
        obs_root = os.path.join(self.tmp, 'obs_data')
        with clean_env():
            run = sh.load_run_settings(POD, self.tmp, runtime_yml_text=self.runtime_yml(obs_root=obs_root),
                                       pod_settings_text=POD_SETTINGS_TEXT)
        self.assertEqual(run.mode, 'interactive')
        self.assertEqual(run.work_dir, os.path.join(self.tmp, 'MDTF_output'))
        self.assertEqual(run.pod_work_dir, os.path.join(self.tmp, 'MDTF_output', POD))
        self.assertEqual(run.obs_data, os.path.join(obs_root, POD))
        # pod_env_vars are strings, as when the framework passes them as
        # environment variables, so the notebook sees the same values either way
        self.assertEqual(run.pod_env_vars, {'MY_SEASON': 'DJF', 'MY_FLAG': 'True'})
        self.assertEqual(run.case_list['test_case_A']['FIRSTYR'], '0001')

    def test_setup_run(self):
        """setup_run(), called by the notebook's "Resolve the run settings"
        cell, adds the case years and the figure and netCDF folders to the run
        settings, creates the folders, and prints nothing when show=False."""
        with clean_env(), mock.patch('builtins.print') as printed:
            run = sh.setup_run(POD, self.tmp, runtime_yml_text=self.runtime_yml(),
                               pod_settings_text=POD_SETTINGS_TEXT, show=False)
        printed.assert_not_called()
        self.assertEqual((run.start_year, run.end_year), ('0001', '0002'))
        self.assertEqual(run.fig_dir, os.path.join(run.pod_work_dir, 'model'))
        self.assertEqual(run.fout_dir, os.path.join(run.pod_work_dir, 'model', 'netCDF'))
        self.assertTrue(os.path.isdir(run.fout_dir))
        self.assertTrue(os.path.isdir(os.path.join(run.pod_work_dir, 'obs', 'PS')))

    def test_interactive_needs_runtime_text(self):
        """Interactive without the runtime config text is a clear error."""
        with clean_env():
            with self.assertRaises(ValueError):
                sh.load_run_settings(POD, self.tmp, pod_settings_text=POD_SETTINGS_TEXT)

    def test_existing_output_gets_new_version(self):
        """An earlier run's output is not overwritten: the new run gets MDTF_output.v1."""
        os.makedirs(os.path.join(self.tmp, 'MDTF_output'))
        with clean_env():
            run = sh.load_run_settings(POD, self.tmp, runtime_yml_text=self.runtime_yml(),
                                       pod_settings_text=POD_SETTINGS_TEXT)
        self.assertEqual(os.path.basename(run.work_dir), 'MDTF_output.v1')

    def test_existing_output_kept_with_overwrite(self):
        """With overwrite: true the same MDTF_output directory is used again."""
        os.makedirs(os.path.join(self.tmp, 'MDTF_output'))
        with clean_env():
            run = sh.load_run_settings(POD, self.tmp, runtime_yml_text=self.runtime_yml(overwrite=True),
                                       pod_settings_text=POD_SETTINGS_TEXT)
        self.assertEqual(os.path.basename(run.work_dir), 'MDTF_output')

    def test_headless_reads_files(self):
        """Headless: settings come from the --config and --settings files, NOT
        from the text in the notebook, and the output directory chosen by the
        runner is used as it is."""
        yml = os.path.join(self.tmp, 'input_test.yml')
        jsonc = os.path.join(self.tmp, 'my_settings.jsonc')
        with io.open(yml, 'w') as f:
            f.write(self.runtime_yml())
        with io.open(jsonc, 'w') as f:
            f.write(POD_SETTINGS_TEXT.replace('"DJF"', '"JJA"'))   # differs from the notebook text
        out_dir = os.path.join(self.tmp, 'fixed', 'MDTF_output')
        with clean_env(**{sh.RUNTIME_CONFIG_ENV: yml, sh.POD_SETTINGS_ENV: jsonc,
                          sh.OUTPUT_DIR_ENV: out_dir}):
            run = sh.load_run_settings(POD, self.tmp, runtime_yml_text='not used',
                                       pod_settings_text='not used')
        self.assertEqual(run.mode, 'headless')
        self.assertEqual(run.pod_env_vars['MY_SEASON'], 'JJA')
        self.assertEqual(run.work_dir, out_dir)


class TestOutputLayout(TempDirTestCase):
    """Writing output the way the framework does.

    Stand-alone runs must give the same folders and files as a framework run,
    so the output can be read, compared and put on the web the same way.
    """
    def test_make_pod_work_dirs(self):
        """The POD folder gets the framework's model/ and obs/ subfolders."""
        pod_dir = os.path.join(self.tmp, 'MDTF_output', POD)
        sh.make_pod_work_dirs(pod_dir)
        for d in ('model/PS', 'model/netCDF', 'obs/PS', 'obs/netCDF'):
            self.assertTrue(os.path.isdir(os.path.join(pod_dir, d)), d)

    def test_make_output_tar(self):
        """MDTF_output.tar is written next to MDTF_output and holds its files."""
        out_dir = os.path.join(self.tmp, 'MDTF_output')
        os.makedirs(os.path.join(out_dir, POD))
        with io.open(os.path.join(out_dir, POD, 'page.html'), 'w') as f:
            f.write('<html></html>')
        tar = sh.make_output_tar(out_dir)
        self.assertEqual(tar, out_dir + '.tar')
        with tarfile.open(tar) as t:
            names = [os.path.normpath(n) for n in t.getnames()]
        self.assertIn(os.path.join(POD, 'page.html'), names)

    def test_make_output_tar_keeps_earlier_tar(self):
        """As in the framework, an existing tar file is kept unless overwrite is
        set: the next one is MDTF_output.v1.tar."""
        out_dir = os.path.join(self.tmp, 'MDTF_output')
        os.makedirs(out_dir)
        first = sh.make_output_tar(out_dir)
        self.assertEqual(sh.make_output_tar(out_dir), os.path.join(self.tmp, 'MDTF_output.v1.tar'))
        self.assertEqual(sh.make_output_tar(out_dir, overwrite=True), first)

    def test_pod_paths(self):
        """pod_paths() gives the framework's path manager for the POD: the same
        paths a framework run would use, with the POD code directory given, and
        the framework's output folders created."""
        work_dir = os.path.join(self.tmp, 'MDTF_output')
        code_dir = os.path.join(self.tmp, 'my_pod_code')
        obs = os.path.join(self.tmp, 'obs_data', POD)
        paths = sh.pod_paths(POD, work_dir, pod_code_dir=code_dir, obs_data=obs)
        self.assertEqual(paths.POD_WORK_DIR, os.path.join(work_dir, POD))
        self.assertEqual(paths.POD_CODE_DIR, code_dir)
        self.assertEqual(paths.POD_OBS_DATA, obs)
        self.assertTrue(os.path.isdir(os.path.join(work_dir, POD, 'model', 'netCDF')))
        # without obs data: a folder that does not exist, so obs file searches find nothing
        paths = sh.pod_paths(POD, work_dir)
        self.assertFalse(os.path.exists(paths.POD_OBS_DATA))

    def test_pod_paths_needs_mdtf_output(self):
        """The output folder must be an MDTF_output folder; otherwise the
        framework's path manager would add another MDTF_output level and the
        output would go somewhere the notebook does not expect."""
        with self.assertRaises(ValueError):
            sh.pod_paths(POD, self.tmp)

    def make_pod_code_dir(self):
        """A POD code folder with an html template that shows the template
        values the framework fills in."""
        code_dir = os.path.join(self.tmp, POD)
        os.makedirs(code_dir)
        with io.open(os.path.join(code_dir, POD + '.html'), 'w') as f:
            f.write("<html><body>\n"
                    "POD_HOME=[{{POD_HOME}}]\nOBS_DATA=[{{OBS_DATA}}]\n"
                    "WORK_DIR=[{{WORK_DIR}}]\nDATADIR=[{{DATADIR}}]\n"
                    "MY_SEASON=[{{MY_SEASON}}]\n</body></html>\n")
        return code_dir

    def test_pod_page_template_values(self):
        """The POD page is made from the POD's html template with the values the
        framework would fill in: POD_HOME, WORK_DIR, DATADIR, the POD's
        pod_env_vars, and OBS_DATA empty when the POD has no obs data (not
        a made-up path)."""
        code_dir = self.make_pod_code_dir()
        work_dir = os.path.join(self.tmp, 'MDTF_output')
        page = sh.make_standalone_pod_page(POD, code_dir, work_dir,
                                           sh.parse_pod_settings(POD_SETTINGS_TEXT), {},
                                           verify_links_flag=False)
        self.assertEqual(page, os.path.join(work_dir, POD, POD + '.html'))
        with io.open(page) as f:
            html = f.read()
        pod_dir = os.path.join(work_dir, POD)
        for line in (f'POD_HOME=[{code_dir}]', 'OBS_DATA=[]', f'WORK_DIR=[{pod_dir}]',
                     f'DATADIR=[{pod_dir}]', 'MY_SEASON=[DJF]'):
            self.assertIn(line, html)

    def test_index_page_case_table(self):
        """index.html lists each case with its dates and naming convention, as
        on a framework run's index page."""
        code_dir = self.make_pod_code_dir()
        with clean_env():
            run = sh.load_run_settings(POD, code_dir, runtime_yml_text=self.runtime_yml(),
                                       pod_settings_text=POD_SETTINGS_TEXT)
        with mock.patch('builtins.print'):
            index = sh.make_standalone_output(run, make_tar=False)
        with io.open(index) as f:
            html = f.read()
        self.assertIn('test_case_A', html)
        self.assertIn('Date Range: 00010101000000 - 00021231000000', html)
        self.assertIn('Data Convention: CESM', html)

    def test_export_run_settings(self):
        """The export cell writes the notebook's settings as files that repeat
        the run in batch: reading them back gives the same settings."""
        with clean_env():
            run = sh.load_run_settings(POD, self.tmp, runtime_yml_text=self.runtime_yml(),
                                       pod_settings_text=POD_SETTINGS_TEXT)
        with mock.patch('builtins.print'):     # it prints the batch commands
            out = sh.export_run_settings(run, dest_dir=os.path.join(self.tmp, 'export'))
        self.assertEqual(os.path.basename(out['runtime_yml']), 'input_test_case_A.yml')
        with io.open(out['runtime_yml']) as f:
            self.assertEqual(sh.parse_runtime_yml(f.read()), run.runtime_cfg)
        with io.open(out['settings_jsonc']) as f:
            self.assertEqual(sh.parse_pod_settings(f.read()), run.settings)


class TestTranslatePodVar(unittest.TestCase):
    """Variable names in each model's naming convention.

    The POD asks for "zg at 500 hPa"; each modelling centre names it
    differently. ``translate_pod_var`` uses the framework's translation tables
    (``data/fieldlist_*.jsonc``) so a stand-alone run looks for the same name
    a framework run would. If a table changes, this test shows it.
    """
    def test_translation_by_convention(self):
        """zg at 500 hPa is Z500 (CESM), zg500 (CMIP) and hght500 (GFDL)."""
        settings = sh.parse_pod_settings(POD_SETTINGS_TEXT)
        for convention, name in (('CESM', 'Z500'), ('CMIP', 'zg500'), ('GFDL', 'hght500')):
            with self.subTest(convention=convention):
                var = sh.translate_pod_var('zg', settings, convention, POD)
                self.assertEqual(var.name, 'zg')              # the POD's name is unchanged
                self.assertEqual(var.translation.name, name)  # the name in the model data


@unittest.skipUnless(HAVE_DATA_LIBS, "needs xarray and intake-esm")
class TestOpenCatalogVar(TempDirTestCase):
    """Reading model data through an ESM-intake catalog (``open_catalog_var``).

    This is where a wrong answer would be hardest to notice, so each test
    builds its own data with a known answer:

    - ``add_file`` writes a small netCDF file (4 days, 3 latitudes,
      5 longitudes) in a folder named after the case, as the catalog search
      requires the case name in the file path;
    - ``write_catalog`` writes a catalog (.csv and .json) listing those files;
    - ``open`` reads zg at 500 hPa for a case, as the notebook does.

    The values are random numbers around 5000 m (``self.z500``), fixed by a
    seed so every run uses the same data.
    """
    CASE = 'test_case_A'

    def setUp(self):
        super().setUp()
        self.settings = sh.parse_pod_settings(POD_SETTINGS_TEXT)
        self.var_settings = self.settings['varlist']['zg']
        rng = np.random.default_rng(0)
        self.z500 = 5000. + 500. * rng.random((4, 3, 5))     # (time, lat, lon), m
        self.rows = []                                       # catalog rows

    def _coords(self):
        """time, lat and lon coordinates with the CF attributes model files have
        (the framework finds the axes from them)."""
        time = xr.DataArray(np.arange(4.), dims='time', name='time',
                            attrs=dict(standard_name='time', axis='T',
                                       units='days since 0001-01-01 00:00:00', calendar='noleap'))
        lat = xr.DataArray([40., 50., 60.], dims='lat', name='lat',
                           attrs=dict(standard_name='latitude', units='degrees_north', axis='Y'))
        lon = xr.DataArray([0., 72., 144., 216., 288.], dims='lon', name='lon',
                           attrs=dict(standard_name='longitude', units='degrees_east', axis='X'))
        return time, lat, lon

    def add_file(self, var_id, data, zcoord=None, case=CASE):
        """Write one netCDF file of variable *var_id* in ``<tmp>/<case>/`` and add
        it to the catalog. *data* is (time, lat, lon), or (time, z, lat, lon)
        with *zcoord* the vertical coordinate."""
        time, lat, lon = self._coords()
        if zcoord is None:
            da = xr.DataArray(data, dims=('time', 'lat', 'lon'),
                              coords=dict(time=time, lat=lat, lon=lon))
        else:
            da = xr.DataArray(data, dims=('time', zcoord.name, 'lat', 'lon'),
                              coords={'time': time, zcoord.name: zcoord, 'lat': lat, 'lon': lon})
        da.attrs = dict(standard_name='geopotential_height', units='m', long_name='height')
        d = os.path.join(self.tmp, case)
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, f'{case}.{var_id}.nc')
        da.to_dataset(name=var_id).to_netcdf(path)
        self.rows.append(dict(activity_id='CESM', institution_id='NCAR', realm='atmos',
                              variable_id=var_id, standard_name='geopotential_height',
                              units='m', frequency='day', time_range='00010101-00010104',
                              path=path))

    def write_catalog(self):
        """Write the ESM-intake catalog (.csv of the files, .json header) for the
        files added so far; return the path of the .json."""
        cols = list(self.rows[0])
        csv = os.path.join(self.tmp, 'catalog.csv')
        with io.open(csv, 'w') as f:
            f.write(','.join(cols) + '\n')
            for r in self.rows:
                f.write(','.join(str(r[c]) for c in cols) + '\n')
        cat = os.path.join(self.tmp, 'catalog.json')
        with io.open(cat, 'w') as f:
            json.dump({
                'esmcat_version': '0.0.1',
                'attributes': [{'column_name': c, 'vocabulary': ''} for c in cols],
                'assets': {'column_name': 'path', 'format': 'netcdf'},
                'aggregation_control': {
                    'variable_column_name': 'variable_id',
                    'groupby_attrs': ['activity_id', 'institution_id', 'frequency', 'realm'],
                    'aggregations': [{'type': 'union', 'attribute_name': 'variable_id'}]},
                'id': 'test_catalog', 'description': 'synthetic test data',
                'catalog_file': csv}, f)
        return cat

    def open(self, catalog, case=CASE, convention='CESM'):
        """Read the POD's zg at 500 hPa for *case*, as the notebook does."""
        var = sh.translate_pod_var('zg', self.settings, convention, POD)
        return sh.open_catalog_var(catalog, case, self.var_settings, var=var, out_name='Z500')

    def pressure_axis(self, values, units):
        """A vertical coordinate on pressure levels, in *units* (Pa or hPa)."""
        return xr.DataArray(values, dims='plev', name='plev',
                            attrs=dict(standard_name='air_pressure', units=units,
                                       positive='down', axis='Z', long_name='pressure'))

    def test_field_at_500hPa(self):
        """A Z500 file is read as it is: same dimensions, same values."""
        self.add_file('Z500', self.z500)
        ds, files = self.open(self.write_catalog())
        self.assertEqual(len(files), 1)
        self.assertEqual(ds['Z500'].dims, ('time', 'lat', 'lon'))
        np.testing.assert_array_equal(ds['Z500'].values, self.z500)

    def test_500hPa_taken_from_full_field(self):
        """Without a Z500 file, 500 hPa is taken from the full 3D field (Z3 in
        CESM). The levels hold 0.5 x, 1 x and 2 x the 500 hPa values, so any
        other level, or a mix of levels, gives different numbers. Checked with
        the pressure coordinate in Pa and in hPa, as both occur in model output."""
        for units, levels in (('Pa', [85000., 50000., 25000.]), ('hPa', [850., 500., 250.])):
            with self.subTest(units=units):
                self.rows = []
                case = f'{self.CASE}_{units}'
                data = np.stack([0.5 * self.z500, self.z500, 2. * self.z500], axis=1)
                self.add_file('Z3', data, zcoord=self.pressure_axis(levels, units), case=case)
                ds, _ = self.open(self.write_catalog(), case=case)
                self.assertEqual(ds['Z500'].dims, ('time', 'lat', 'lon'))
                np.testing.assert_array_equal(ds['Z500'].values, self.z500)

    def test_model_levels_refused(self):
        """A field on model (hybrid) levels is refused with an error: 500 hPa
        would need vertical interpolation, which stand-alone runs do not do.
        Without this check a model level near 500 could be used as if it were
        500 hPa."""
        lev = xr.DataArray([850., 500., 250.], dims='lev', name='lev',
                           attrs=dict(standard_name='atmosphere_hybrid_sigma_pressure_coordinate',
                                      units='hPa', positive='down', long_name='hybrid level at midpoints'))
        data = np.stack([self.z500] * 3, axis=1)
        self.add_file('Z3', data, zcoord=lev)
        with self.assertRaises(util.DataRequestError):
            self.open(self.write_catalog())

    def test_case_not_in_catalog(self):
        """A case with no files in the catalog is a clear error, not empty data."""
        self.add_file('Z500', self.z500)
        with self.assertRaises(util.DataRequestError):
            self.open(self.write_catalog(), case='some_other_case')


if __name__ == '__main__':
    unittest.main()
