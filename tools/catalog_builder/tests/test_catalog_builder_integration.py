import csv
import pathlib
import sys
import tempfile
import unittest

import xarray as xr

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import catalog_builder

class TestCatalogBuilderIntegration(unittest.TestCase):
    def test_build_and_save_catalog_from_netcdf_file(self):
        """Build and save a catalog from one NetCDF file using ecgtools.

        1. Creates temporary input and output directories.
        2. Builds a small xarray dataset with 'tas' on time, latitude, and
           longitude dimensions, plus CMIP-like metadata. Then writes it as a
           NetCDF file.
        3. Instantiates CatalogCMIP and runs the builder, build, and save steps.
           CatalogCMIP uses ecgtools parse_cmip6 parser (catalog_builder.py).
        4. Checks that CSV and JSON catalog files were created, and that the CSV
           has one row with the expected variable, model ID, and file path.
        """
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = pathlib.Path(temp_dir)
            data_dir = temp_path / "data"
            output_dir = temp_path / "catalog"
            data_dir.mkdir()
            output_dir.mkdir()

            # Use a CMIP-style filename so CatalogCMIP's real parser can process it.
            # Example similar to one found here:
            #    https://raw.githubusercontent.com/WCRP-CMIP/CMIP6_CVs/main/CMIP6_DRS.json
            # variable: tas, table: day, source: TestModel, experiment: historical,
            # member: r1i1p1f1, grid label: gn, and optional time range: 20000101-20000102
            data_file = data_dir / (
                "tas_day_TestModel_historical_r1i1p1f1_gn_20000101-20000102.nc"
            )
            # This fabricated fixture has one variable, two time steps, and a
            # small 2-by-3 latitude-longitude grid.
            dataset = xr.Dataset(
                {
                    "tas": (
                        ("time", "lat", "lon"),
                        [
                            [[280.0, 281.0, 282.0], [283.0, 284.0, 285.0]],
                            [[281.0, 282.0, 283.0], [284.0, 285.0, 286.0]],
                        ],
                        {
                            "standard_name": "air_temperature",
                            "long_name": "Near-Surface Air Temperature",
                            "units": "K",
                            "cell_methods": "time: mean",
                        },
                    )
                },
                coords={
                    "time": (
                        "time",
                        [0.5, 1.5],
                        {
                            "standard_name": "time",
                            "units": "days since 2000-01-01",
                            "calendar": "standard",
                        },
                    ),
                    "lat": (
                        "lat",
                        [-45.0, 45.0],
                        {
                            "standard_name": "latitude",
                            "units": "degrees_north",
                            "axis": "Y",
                        },
                    ),
                    "lon": (
                        "lon",
                        [0.0, 120.0, 240.0],
                        {
                            "standard_name": "longitude",
                            "units": "degrees_east",
                            "axis": "X",
                        },
                    ),
                },
                # Supply the CMIP metadata the parser and catalog grouping need.
                # These identifiers are test values, not metadata from a real model.
                attrs={
                    "activity_id": "CMIP",
                    "institution_id": "TestInstitute",
                    "source_id": "TestModel",
                    "experiment_id": "historical",
                    "frequency": "day",
                    "variant_label": "r1i1p1f1",
                    "table_id": "day",
                    "variable_id": "tas",
                    "grid_label": "gn",
                    "realm": "atmos",
                },
            )
            dataset.to_netcdf(data_file, engine="netcdf4")

            catalog = catalog_builder.CatalogCMIP()
            catalog.cat_builder(
                data_paths=[str(data_dir)],
                dir_depth=1,
                nthreads=1,
            )
            catalog.call_build()
            catalog.call_save(str(output_dir), "test_catalog")

            csv_path = output_dir / "test_catalog.csv"
            json_path = output_dir / "test_catalog.json"
            self.assertTrue(csv_path.is_file())
            self.assertTrue(json_path.is_file())

            with csv_path.open(newline="") as catalog_file:
                rows = list(csv.DictReader(catalog_file))

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["variable_id"], "tas")
            self.assertEqual(rows[0]["source_id"], "TestModel")
            self.assertEqual(rows[0]["path"], str(data_file))


if __name__ == "__main__":
    unittest.main()
