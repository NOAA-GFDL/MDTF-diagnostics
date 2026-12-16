"""Unit tests for the output tar file and the main log link in ``src/output_manager.py``.

What is being tested
--------------------
- ``main_log_link``: ``index.html`` links to the main log (``MDTF_main.<date>.log``)
  with a path relative to the output folder, so the link still works after the
  output is copied, unpacked from the tar file or posted on a web server. (It used
  to be an absolute path on the machine that made the run.)
- ``pp_data_dirs`` and ``HTMLOutputManager.make_tar_file``: the tar file holds the
  web pages, figures, logs (including the main log) and the PODs' own output
  files, and leaves out the preprocessed model data (``MDTF_<case>...``
  directories, often GB in size) and PostScript files. (The old exclude patterns,
  such as ``--exclude=.nc``, matched nothing.)

How to run them
---------------
From the top of the MDTF-diagnostics repository, with the MDTF python environment::

    python -m unittest src.tests.test_output_manager -v
"""
import io
import os
import shutil
import tarfile
import tempfile
import types
import unittest

from src import output_manager

MAIN_LOG = 'MDTF_main.2026-12-10:13.31.23.log'   # the framework's name, colons included
PP_DIR = 'MDTF_GFDL-CM4_19810101000000_20001231235959'
POD = 'example_pod'


def _touch(path, text='x'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, 'w') as f:
        f.write(text)


class OutputDirTestCase(unittest.TestCase):
    """Makes a framework-like output folder in a temporary directory."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='mdtf_test_om_')
        self.work_dir = os.path.join(self.tmp, 'MDTF_output')
        for f in ('index.html', 'config_save.json', MAIN_LOG, 'MDTF_postprocessed_data.csv',
                  os.path.join(POD, f'{POD}.html'),
                  os.path.join(POD, 'model', 'fig.png'),
                  os.path.join(POD, 'model', 'netCDF', 'result.nc'),
                  os.path.join(POD, 'model', 'PS', 'fig.ps'),
                  os.path.join(POD, 'obs', 'PS', 'fig.eps'),
                  os.path.join(PP_DIR, 'day', 'GFDL-CM4.zg500.day.nc'),
                  os.path.join('MDTF_casename', 'day', 'casename.Z500.day.nc')):
            _touch(os.path.join(self.work_dir, f))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_tar(self):
        """Call HTMLOutputManager.make_tar_file with a stand-in for the output manager."""
        om = types.SimpleNamespace(
            WORK_DIR=self.work_dir,
            _tarball_file_path=self.work_dir + '.tar',
            file_overwrite=True,
            obj=types.SimpleNamespace(log=output_manager._log, full_name='test'),
        )
        tar = output_manager.HTMLOutputManager.make_tar_file(om)
        with tarfile.open(tar) as t:
            return {os.path.normpath(n) for n in t.getnames()}


class TestMainLogLink(OutputDirTestCase):

    def test_relative_link(self):
        """The link is the log's name, not an absolute path."""
        self.assertEqual(output_manager.main_log_link(self.work_dir), MAIN_LOG)

    def test_missing_log(self):
        os.remove(os.path.join(self.work_dir, MAIN_LOG))
        with self.assertRaises(AssertionError):
            output_manager.main_log_link(self.work_dir)


class TestTarFile(OutputDirTestCase):

    def test_pp_data_dirs(self):
        """Only the preprocessed data directories, not MDTF_* files such as the main log."""
        self.assertEqual(output_manager.pp_data_dirs(self.work_dir), sorted(['MDTF_casename', PP_DIR]))
        self.assertEqual(output_manager.pp_data_dirs(os.path.join(self.tmp, 'missing')), [])

    def test_tar_contents(self):
        names = self.make_tar()
        for kept in ('index.html', 'config_save.json', MAIN_LOG, 'MDTF_postprocessed_data.csv',
                     os.path.join(POD, f'{POD}.html'),
                     os.path.join(POD, 'model', 'fig.png'),
                     os.path.join(POD, 'model', 'netCDF', 'result.nc')):
            self.assertIn(kept, names)
        for left_out in (PP_DIR, 'MDTF_casename',
                         os.path.join(POD, 'model', 'PS', 'fig.ps'),
                         os.path.join(POD, 'obs', 'PS', 'fig.eps')):
            self.assertFalse(any(n == left_out or n.startswith(left_out + os.sep) for n in names),
                             left_out)

    def test_main_log_link_works_in_tar(self):
        """The link index.html uses names a file in the tar file."""
        self.assertIn(output_manager.main_log_link(self.work_dir), self.make_tar())


if __name__ == '__main__':
    unittest.main()
