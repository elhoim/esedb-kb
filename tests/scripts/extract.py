#!/usr/bin/env python3
"""Tests for the script to extract an ESE database catalog."""

import os
import runpy
import types
import unittest

from dfvfs.lib import definitions as dfvfs_definitions

from esedbrc import resources
from esedbrc import schema_extractor
from esedbrc.scripts import extract

from tests import test_lib


class TestSchemaExtractor(schema_extractor.EseDbSchemaExtractor):
    """Schema extractor that records calls and returns predefined schemas.

    Attributes:
      exception (BaseException): exception to raise or None.
      instances (list[TestSchemaExtractor]): created schema extractors.
      results (list[tuple[str, list[EseTableDefinition]]]): database identifiers
          and schemas.
    """

    exception = None
    instances = []
    results = []

    # pylint: disable=super-init-not-called
    def __init__(self, artifact_definitions, mediator=None):
        """Initializes a schema extractor.

        Args:
          artifact_definitions (str): path of the artifact definitions.
          mediator (Optional[dfvfs.VolumeScannerMediator]): a volume scanner
              mediator.
        """
        self.artifact_definitions = artifact_definitions
        self.mediator = mediator
        self.options = None
        self.path = None
        self.instances.append(self)

    def ExtractSchemas(self, path, options=None):
        """Extracts database schemas from the path.

        Args:
          path (str): path of the source.
          options (Optional[dfvfs.VolumeScannerOptions]): volume scanner options.

        Yields:
          tuple[str, list[EseTableDefinition]]: database identifier and schema.
        """
        self.path = path
        self.options = options

        if self.exception:
            raise self.exception

        yield from self.results


class MainTest(test_lib.BaseTestCase):
    """Tests for the Main function."""

    def setUp(self):
        """Makes preparations before running an individual test."""
        TestSchemaExtractor.exception = None
        TestSchemaExtractor.instances = []
        TestSchemaExtractor.results = []

    def _RunWithTestExtractor(self, arguments):
        """Runs Main with the test schema extractor.

        Args:
          arguments (list[str]): command line arguments.

        Returns:
          tuple[int, str, str]: exit code, standard output and standard error.
        """
        extractor_class = schema_extractor.EseDbSchemaExtractor
        schema_extractor.EseDbSchemaExtractor = TestSchemaExtractor
        try:
            return self._RunScript(extract.Main, arguments)
        finally:
            schema_extractor.EseDbSchemaExtractor = extractor_class

    def _CreateSchema(self, table_name):
        """Creates a schema with a single table.

        Args:
          table_name (str): name of the table.

        Returns:
          list[EseTableDefinition]: schema.
        """
        return [resources.EseTableDefinition(table_name, None)]

    def _ReadTextFile(self, path):
        """Reads a text file.

        Args:
          path (str): path of the file.

        Returns:
          str: content of the file.
        """
        with open(path, "r", encoding="utf-8") as file_object:
            return file_object.read()

    def testMainWithoutSource(self):
        """Tests the Main function without a source."""
        exit_code, output, _ = self._RunWithTestExtractor([])

        self.assertEqual(exit_code, 1)
        self.assertTrue(output.startswith("Source value is missing.\n\n"))
        self.assertIn("usage: ", output)
        self.assertEqual(TestSchemaExtractor.instances, [])

    def testMainPrintsSchemas(self):
        """Tests the Main function writing schemas to standard output."""
        TestSchemaExtractor.results = [
            ("first", self._CreateSchema("FirstTable")),
            ("empty", []),
            ("second", self._CreateSchema("SecondTable")),
        ]

        exit_code, output, _ = self._RunWithTestExtractor(
            ["--artifact-definitions", "definitions.yaml", "source.raw"]
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            output,
            "# esedb-kb database schema.\n---\ntable: FirstTable\ncolumns:\n\n"
            "# esedb-kb database schema.\n---\ntable: SecondTable\ncolumns:\n\n",
        )

        extractor = TestSchemaExtractor.instances[0]
        self.assertEqual(extractor.artifact_definitions, "definitions.yaml")
        self.assertIsNotNone(extractor.mediator)
        self.assertEqual(extractor.path, "source.raw")
        self.assertEqual(extractor.options.partitions, [])
        self.assertEqual(extractor.options.snapshots, [])
        self.assertEqual(extractor.options.volumes, [])

    def testMainWithVolumeOptions(self):
        """Tests the Main function with volume scanner and back-end options."""
        back_end = dfvfs_definitions.PREFERRED_NTFS_BACK_END
        dfvfs_definitions.PREFERRED_NTFS_BACK_END = dfvfs_definitions.TYPE_INDICATOR_TSK
        try:
            exit_code, _, _ = self._RunWithTestExtractor(
                [
                    "--artifact_definitions=definitions.yaml",
                    "--back-end=NTFS",
                    "--partitions=1,3..4",
                    "--snapshots=2",
                    "--volumes=all",
                    "source.raw",
                ]
            )
            selected_back_end = dfvfs_definitions.PREFERRED_NTFS_BACK_END

        finally:
            dfvfs_definitions.PREFERRED_NTFS_BACK_END = back_end

        self.assertEqual(exit_code, 0)
        self.assertEqual(selected_back_end, dfvfs_definitions.TYPE_INDICATOR_NTFS)

        options = TestSchemaExtractor.instances[0].options
        self.assertEqual(options.partitions, [1, 3, 4])
        self.assertEqual(options.snapshots, [2])
        self.assertEqual(options.volumes, ["all"])

    def testMainWithoutSnapshots(self):
        """Tests the Main function with snapshots set to none."""
        exit_code, _, _ = self._RunWithTestExtractor(
            ["--artifact_definitions=definitions.yaml", "--snapshots=none", "source"]
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(TestSchemaExtractor.instances[0].options.snapshots, ["none"])

    def testMainWithDefaultArtifactDefinitions(self):
        """Tests the Main function with the artifact definitions of artifacts."""
        artifacts_module = extract.artifacts

        with test_lib.TempDirectory() as temp_directory:
            data_path = os.path.join(temp_directory.name, "data")
            os.mkdir(data_path)

            extract.artifacts = types.SimpleNamespace(
                __file__=os.path.join(temp_directory.name, "__init__.py")
            )
            try:
                exit_code, _, _ = self._RunWithTestExtractor(["source"])
            finally:
                extract.artifacts = artifacts_module

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            TestSchemaExtractor.instances[0].artifact_definitions, data_path
        )

    def testMainWithoutArtifactDefinitions(self):
        """Tests the Main function without artifact definitions."""
        shared_path = os.path.join("/", "usr", "share", "artifacts")
        if os.path.exists(shared_path):
            raise unittest.SkipTest("system artifact definitions are installed")

        artifacts_module = extract.artifacts

        with test_lib.TempDirectory() as temp_directory:
            extract.artifacts = types.SimpleNamespace(
                __file__=os.path.join(temp_directory.name, "__init__.py")
            )
            try:
                exit_code, output, _ = self._RunWithTestExtractor(["source"])
            finally:
                extract.artifacts = artifacts_module

        self.assertEqual(exit_code, 1)
        self.assertTrue(
            output.startswith("Path to artifact definitions is missing.\n\n")
        )
        self.assertIn("usage: ", output)
        self.assertEqual(TestSchemaExtractor.instances, [])

    def testMainWithOutputDirectory(self):
        """Tests the Main function writing schemas to an output directory."""
        TestSchemaExtractor.results = [("database", self._CreateSchema("First"))]

        with test_lib.TempDirectory() as temp_directory:
            output_path = os.path.join(temp_directory.name, "output")
            arguments = [
                "--artifact_definitions=definitions.yaml",
                "--output",
                output_path,
                "source",
            ]

            exit_code, output, _ = self._RunWithTestExtractor(arguments)
            self.assertEqual(exit_code, 0)
            self.assertEqual(output, "")
            self.assertEqual(os.listdir(output_path), ["database.1.yaml"])

            first_path = os.path.join(output_path, "database.1.yaml")
            first_output_text = self._ReadTextFile(first_path)
            self.assertEqual(
                first_output_text,
                "# esedb-kb database schema.\n---\ntable: First\ncolumns:\n",
            )

            # The same schema is not written again.
            exit_code, _, _ = self._RunWithTestExtractor(arguments)
            self.assertEqual(exit_code, 0)
            self.assertEqual(os.listdir(output_path), ["database.1.yaml"])

            # A different schema is written to the next file.
            TestSchemaExtractor.results = [("database", self._CreateSchema("Second"))]

            exit_code, _, _ = self._RunWithTestExtractor(arguments)
            self.assertEqual(exit_code, 0)
            self.assertEqual(
                sorted(os.listdir(output_path)),
                ["database.1.yaml", "database.2.yaml"],
            )
            self.assertEqual(self._ReadTextFile(first_path), first_output_text)
            self.assertIn(
                "table: Second",
                self._ReadTextFile(os.path.join(output_path, "database.2.yaml")),
            )

    def testMainWithOutputFile(self):
        """Tests the Main function with a file as output directory."""
        with test_lib.TempDirectory() as temp_directory:
            path = temp_directory.WriteFile("file", b"data")

            exit_code, output, _ = self._RunWithTestExtractor(
                [
                    "--artifact_definitions=definitions.yaml",
                    "--output",
                    path,
                    "source",
                ]
            )

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, f"{path:s} must be a directory\n\n")
        self.assertEqual(TestSchemaExtractor.instances, [])

    def testMainWithKeyboardInterrupt(self):
        """Tests the Main function when interrupted by the user."""
        TestSchemaExtractor.exception = KeyboardInterrupt()

        exit_code, output, error_output = self._RunWithTestExtractor(
            ["--artifact_definitions=definitions.yaml", "source"]
        )

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "\n")
        self.assertTrue(error_output.endswith("Aborted by user.\n"))

    def testMainWithMissingSourcePath(self):
        """Tests the Main function with a source that does not exist."""
        with test_lib.TempDirectory() as temp_directory:
            artifacts_path = temp_directory.WriteFile(
                "artifacts.yaml", test_lib.ARTIFACT_DEFINITIONS_DATA
            )
            source_path = os.path.join(temp_directory.name, "missing")

            exit_code, output, error_output = self._RunScript(
                extract.Main,
                [f"--artifact_definitions={artifacts_path:s}", source_path],
            )

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "\n")
        self.assertIn("[ERROR] ", error_output)
        self.assertIn(source_path, error_output)

    def testMainWithDatabase(self):
        """Tests the Main function on an ESE database."""
        database_path = self._GetTestFilePath(["WebCacheV01.dat"])
        self._SkipIfPathNotExists(database_path)

        with test_lib.TempDirectory() as temp_directory:
            artifacts_path = temp_directory.WriteFile(
                "artifacts.yaml", test_lib.ARTIFACT_DEFINITIONS_DATA
            )
            output_path = os.path.join(temp_directory.name, "output")

            exit_code, _, _ = self._RunScript(
                extract.Main,
                [
                    f"--artifact_definitions={artifacts_path:s}",
                    f"--output={output_path:s}",
                    database_path,
                ],
            )

            self.assertEqual(exit_code, 0)
            # The test data directory does not match a known artifact path.
            self.assertEqual(os.listdir(output_path), ["WebCacheV01.dat.1.yaml"])

            output_text = self._ReadTextFile(
                os.path.join(output_path, "WebCacheV01.dat.1.yaml")
            )
            self.assertEqual(output_text.count("\ntable: "), 10)
            self.assertIn("\ntable: MSysObjects\n", output_text)

    def testRunAsScript(self):
        """Tests running the module as a script."""
        with self.assertRaises(SystemExit) as context:
            self._RunScript(
                lambda: runpy.run_path(extract.__file__, run_name="__main__"), []
            )

        self.assertEqual(context.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
