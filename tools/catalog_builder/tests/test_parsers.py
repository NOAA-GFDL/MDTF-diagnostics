import pathlib
import sys
import tempfile
import unittest
import unittest.mock

import click.testing
import xarray as xr
import yaml

# The unittest discovery adds this tests/ directory, not the catalog_builder/ directory.
# Add catalog_builder/ to the python import path so the standalone catalog_builder module
# and its sibling parsers module can be imported.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import catalog_builder
import parsers


class TestCustomCatalogParsers(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.data_dir = pathlib.Path(self.temp_dir.name)

    def test_cesm_timeslice_uses_filename_variable_and_infers_metadata(self):
        """Parse a temporary NetCDF fixture using its filename and contents."""
        file_path = self.data_dir / "cesm.case.with.dots.T.1hrPt.nc"
        dataset = xr.Dataset(
            {
                "T": (
                    ("time", "lat"),
                    [[280.0], [281.0]],
                    {"units": "K", "long_name": "Air temperature"},
                ),
                "hyam": (
                    ("lev",),
                    [1.0],
                    {"units": "1", "long_name": "hybrid A coefficient"},
                ),
            },
            coords={
                "time": (
                    "time",
                    [0.0, 1.0],
                    {"units": "days since 2000-01-01", "calendar": "no_leap"},
                ),
                "lat": [0.0],
                "lev": [1.0],
            },
            attrs={"case": "cesm_mdtfv3_timeslice"},
        )
        dataset.to_netcdf(file_path, engine="netcdf4")

        catalog = parsers.parse_cesm_mdtfv3_timeslice(str(file_path))

        self.assertNotIn(parsers.INVALID_ASSET, catalog)
        self.assertEqual(catalog["variable_id"], "T")
        self.assertEqual(catalog["frequency"], "1hr")
        self.assertEqual(catalog["cell_methods"], "time: point")
        self.assertEqual(catalog["experiment_id"], "cesm_mdtfv3_timeslice")
        self.assertEqual(catalog["units"], "K")
        self.assertEqual(catalog["standard_name"], "air_temperature")
        self.assertEqual(catalog["realm"], "atmos")
        self.assertEqual(catalog["time_range"], "20000101:000000-20000102:000000")

        # With no cell_methods attribute, the same data without "Pt" gets time: mean inferred.
        mean_time_path = self.data_dir / "cesm_mdtfv3_timeslice.T.1hr.nc"
        dataset.to_netcdf(mean_time_path, engine="netcdf4")
        mean_time_catalog = parsers.parse_cesm_mdtfv3_timeslice(
            str(mean_time_path)
        )
        self.assertEqual(mean_time_catalog["cell_methods"], "time: mean")

    def test_gfdl_fregrid_uses_cmip_fieldlist_for_missing_metadata(self):
        """Parse a temporary NetCDF fixture and fill missing metadata from CMIP."""
        file_path = self.data_dir / (
            "GFDL.CM4.AMIP.1979010100-1983123123.hfls.6hr.nc"
        )
        # units and standard_name are omitted; realm is absent, so the fieldlist fills them.
        dataset = xr.Dataset(
            {
                "hfls": (
                    ("lat",),
                    [5.0],
                    {
                        "long_name": "Surface latent heat flux",
                        "cell_methods": "time: mean",
                    },
                ),
                "lat_bnds": (
                    ("lat", "bnds"),
                    [[-1.0, 1.0]],
                    {"long_name": "Latitude bounds"},
                ),
            },
            coords={"lat": [0.0], "bnds": [0, 1]},
        )
        dataset.to_netcdf(file_path, engine="netcdf4")

        catalog = parsers.parse_gfdl_fregrid_ts(str(file_path))

        self.assertNotIn(parsers.INVALID_ASSET, catalog)
        self.assertEqual(catalog["activity_id"], "CMIP")
        self.assertEqual(catalog["variable_id"], "hfls")
        self.assertEqual(catalog["frequency"], "6hr")
        self.assertEqual(catalog["time_range"], "1979010100-1983123123")
        self.assertEqual(catalog["realm"], "atmos")
        self.assertEqual(
            catalog["standard_name"], "surface_upward_latent_heat_flux"
        )
        self.assertEqual(catalog["units"], "W m-2")
        self.assertEqual(catalog["cell_methods"], "time: mean")

    def test_gfdl_fregrid_falls_back_to_native_gfdl_fieldlist(self):
        """Parse a temporary NetCDF fixture using native GFDL metadata."""
        file_path = self.data_dir / (
            "GFDL.CM4.AMIP.1979010100-1983123123.slp.6hr.nc"
        )
        dataset = xr.Dataset(
            {
                "slp": (
                    ("lat",),
                    [100000.0],
                    {"units": "Pa", "long_name": "Sea level pressure"},
                ),
            },
            coords={"lat": [0.0]},
        )
        dataset.to_netcdf(file_path, engine="netcdf4")

        catalog = parsers.parse_gfdl_fregrid_ts(str(file_path))

        # slp is absent from the CMIP fieldlist. It comes from the GFDL fieldlist.
        self.assertNotIn(parsers.INVALID_ASSET, catalog)
        self.assertEqual(catalog["standard_name"], "air_pressure_at_mean_sea_level")
        self.assertEqual(catalog["realm"], "atmos")
        self.assertEqual(catalog["units"], "Pa")

    def test_custom_parsers_reject_malformed_filenames(self):
        """Verify both custom parsers reject filenames missing dot-delimited fields."""
        # CESM needs dot-delimited case, variable, and frequency components.
        cesm_catalog = parsers.parse_cesm_mdtfv3_timeslice(
            str(self.data_dir / "not-a-timeslice.nc")
        )
        # Fregrid needs dot-delimited time-range, variable, and frequency components.
        gfdl_catalog = parsers.parse_gfdl_fregrid_ts(
            str(self.data_dir / "not-a-fregrid-file.nc")
        )

        self.assertIn(parsers.INVALID_ASSET, cesm_catalog)
        self.assertIn(parsers.INVALID_ASSET, gfdl_catalog)


class TestDatasetParserSelection(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.config_path = pathlib.Path(self.temp_dir.name) / "config.yml"
        self.config = {
            "convention": None,
            "data_root_dirs": [self.temp_dir.name],
            "dir_depth": 1,
            "num_threads": 1,
            "output_dir": self.temp_dir.name,
            "output_filename": "test_catalog",
            "dataset_id": None,
        }

    def _assert_parser_selection(self, convention, dataset_id, expected_parser):
        self.config["convention"] = convention
        self.config["dataset_id"] = dataset_id
        self.config_path.write_text(yaml.safe_dump(self.config))

        with (
            unittest.mock.patch.object(catalog_builder.CatalogBase, "cat_builder"),
            unittest.mock.patch.object(catalog_builder.CatalogBase, "call_save"),
            unittest.mock.patch.object(catalog_builder.CatalogBase, "call_build") as build,
        ):
            result = click.testing.CliRunner().invoke(
                catalog_builder.main, ["--config", str(self.config_path)]
            )

        self.assertEqual(result.exit_code, 0, result.output)
        build.assert_called_once()
        self.assertIs(
            build.call_args.kwargs["file_parse_method"], expected_parser
        )

    def test_cesm_timeslice_dataset_id_selects_custom_parser(self):
        """Verify CESM timeslice dataset IDs select the matching parser."""
        self._assert_parser_selection(
            "cesm",
            "cesm_timeslice",
            catalog_builder.parsers.parse_cesm_mdtfv3_timeslice,
        )

    def test_gfdl_fregrid_dataset_id_selects_custom_parser(self):
        """Verify GFDL fregrid dataset IDs select the matching parser."""
        self._assert_parser_selection(
            "gfdl",
            "fregrid_ts",
            catalog_builder.parsers.parse_gfdl_fregrid_ts,
        )


if __name__ == "__main__":
    unittest.main()
