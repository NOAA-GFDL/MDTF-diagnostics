import pathlib
import sys
import tempfile
import unittest
import unittest.mock

import yaml

########################################################################################
# NOTE:
# Import catalog_builder and its sibling parsers module as top-level modules.
# Add the directory containing both to sys.path.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import catalog_builder


class TestCatalogBuilder(unittest.TestCase):
    def test_catalog_classes_use_convention_defaults(self):
        """Lock down each convention's parser and grouping defaults.

        This catches accidental changes to catalog configuration.
        """
        catalog_defaults = (
            (
                catalog_builder.CatalogCMIP,
                catalog_builder.parse_cmip6,
                [
                    "activity_id",
                    "institution_id",
                    "source_id",
                    "experiment_id",
                    "frequency",
                    "member_id",
                    "table_id",
                    "grid_label",
                    "realm",
                    "variant_label",
                ],
            ),
            (
                catalog_builder.CatalogGFDL,
                catalog_builder.parsers.parse_gfdl_pp_ts,
                [
                    "activity_id",
                    "institution_id",
                    "experiment_id",
                    "frequency",
                    "member_id",
                    "realm",
                ],
            ),
            (
                catalog_builder.CatalogCESM,
                catalog_builder.parsers.parse_cesm,
                [
                    "activity_id",
                    "institution_id",
                    "experiment_id",
                    "frequency",
                    "member_id",
                    "realm",
                ],
            ),
        )

        for catalog_class, parser, groupby_attrs in catalog_defaults:
            # Check that all catalog classes use the expected parser and grouping attributes.
            with self.subTest(catalog_class=catalog_class.__name__):
                catalog = catalog_class()

                self.assertIs(catalog.file_parse_method, parser)
                self.assertEqual(catalog.groupby_attrs, groupby_attrs)

    def test_build_and_save_catalog(self):
        """Check forwarded settings with a mock, without running ecgtools.
        In other words, verify that the catalog builder is called with the expected arguments.
        """
        data_paths = ["/data/model"]
        exclude_patterns = ["*/temporary/*"]
        include_patterns = ["*.nc"]
        output_dir = "/output/catalogs"
        output_filename = "model_catalog"

        with unittest.mock.patch.object(catalog_builder, "Builder") as builder_class:
            builder = builder_class.return_value
            built_catalog = unittest.mock.Mock()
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
        """Verify a YAML config file is loaded as a Python mapping."""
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
