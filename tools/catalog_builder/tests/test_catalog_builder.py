import pathlib
import sys
import tempfile
import unittest
from unittest import mock

import yaml

# The unittest discovery adds this tests/ directory, not the catalog_builder/ directory.
# Add catalog_builder/ to the python import path so the standalone catalog_builder module
# and its sibling parsers module can be imported.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import catalog_builder


class TestCatalogBuilder(unittest.TestCase):
    def test_build_and_save_catalog(self):
        data_paths = ["/data/model"]
        exclude_patterns = ["*/temporary/*"]
        include_patterns = ["*.nc"]
        output_dir = "/output/catalogs"
        output_filename = "model_catalog"

        with mock.patch.object(catalog_builder, "Builder") as builder_class:
            builder = builder_class.return_value
            built_catalog = mock.Mock()
            builder.build.return_value = built_catalog
            catalog = catalog_builder.CatalogCMIP()

            catalog.cat_builder(
                data_paths=data_paths,
                exclude_patterns=exclude_patterns,
                include_patterns=include_patterns,
                dir_depth=3,
                nthreads=2,
            )
            catalog.call_build()
            catalog.call_save(output_dir, output_filename)

        builder_class.assert_called_once_with(
            paths=data_paths,
            depth=3,
            exclude_patterns=exclude_patterns,
            include_patterns=include_patterns,
            joblib_parallel_kwargs={"n_jobs": 2},
        )
        builder.build.assert_called_once_with(
            parsing_func=catalog_builder.parse_cmip6
        )
        built_catalog.save.assert_called_once_with(
            name=output_filename,
            directory=output_dir,
            path_column_name="path",
            variable_column_name="variable_id",
            data_format="netcdf",
            groupby_attrs=catalog.groupby_attrs,
            aggregations=[{"type": "union", "attribute_name": "variable_id"}],
        )

    def test_load_config_reads_yaml_file(self):
        config = {
            "convention": "cmip",
            "data_root_dirs": ["/data/model"],
            "dir_depth": 2,
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = pathlib.Path(temp_dir) / "builder.yml"
            config_path.write_text(yaml.safe_dump(config))

            self.assertEqual(catalog_builder.load_config(str(config_path)), config)


if __name__ == "__main__":
    unittest.main()
