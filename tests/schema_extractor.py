#!/usr/bin/env python3
"""Tests for the ESE database schema extractor."""

import io
import os
import unittest

import artifacts

from artifacts import errors as artifacts_errors

from dfvfs.helpers import command_line as dfvfs_command_line
from dfvfs.helpers import volume_scanner as dfvfs_volume_scanner

from esedbrc import resources
from esedbrc import schema_extractor

from tests import test_lib


class EseDbSchemaExtractorTest(test_lib.BaseTestCase):
    """Tests for the ESE database schema extractor."""

    # pylint: disable=protected-access

    _ARTIFACT_DEFINITIONS_PATH = os.path.join(
        os.path.dirname(artifacts.__file__), "data"
    )
    if not os.path.isdir(_ARTIFACT_DEFINITIONS_PATH):
        _ARTIFACT_DEFINITIONS_PATH = os.path.join("/", "usr", "share", "artifacts")

    def _CreateTestExtractor(self, artifact_path=None, mediator=None):
        """Creates a schema extractor with test artifact definitions.

        Args:
          artifact_path (Optional[str]): path of the Internet Explorer history
              artifact definition, which replaces the default.
          mediator (Optional[dfvfs.VolumeScannerMediator]): a volume scanner
              mediator.

        Returns:
          EseDbSchemaExtractor: schema extractor.
        """
        data = test_lib.ARTIFACT_DEFINITIONS_DATA
        if artifact_path:
            data = data.replace(
                b"%%users.localappdata%%\\WebCache\\WebCacheV*.dat",
                artifact_path.encode("utf-8"),
            )

        with test_lib.TempDirectory() as temp_directory:
            path = temp_directory.WriteFile("artifacts.yaml", data)
            with self.assertLogs(level="WARNING"):
                return schema_extractor.EseDbSchemaExtractor(path, mediator=mediator)

    def testInitialize(self):
        """Tests the __init__ function."""
        test_extractor = schema_extractor.EseDbSchemaExtractor(
            self._ARTIFACT_DEFINITIONS_PATH
        )
        self.assertIsNotNone(test_extractor)

    def testInitializeWithArtifactDefinitions(self):
        """Tests the __init__ function with a definitions file and directory."""
        with test_lib.TempDirectory() as temp_directory:
            path = temp_directory.WriteFile(
                "artifacts.yaml", test_lib.ARTIFACT_DEFINITIONS_DATA
            )

            for artifact_definitions in (path, temp_directory.name):
                with self.assertLogs(level="WARNING") as log_context:
                    test_extractor = schema_extractor.EseDbSchemaExtractor(
                        artifact_definitions
                    )

                self.assertEqual(
                    sorted(test_extractor._known_database_definitions),
                    ["windows_SRUDB.dat", "windows_WebCacheVXX.dat"],
                )
                messages = "\n".join(log_context.output)
                self.assertIn(
                    "Unknown artifact definition: WindowsSearchDatabaseFile", messages
                )
                self.assertNotIn("WindowsSystemResourceUsageMonitor", messages)

    def testInitializeWithoutArtifactDefinitions(self):
        """Tests the __init__ function without artifact definitions."""
        with test_lib.TempDirectory() as temp_directory:
            missing_path = os.path.join(temp_directory.name, "missing")

            for artifact_definitions in (None, missing_path):
                with self.assertLogs(level="WARNING"):
                    test_extractor = schema_extractor.EseDbSchemaExtractor(
                        artifact_definitions
                    )

                self.assertEqual(test_extractor._known_database_definitions, {})

        with test_lib.TempDirectory() as temp_directory:
            path = temp_directory.WriteFile("artifacts.yaml", b"bogus: value\n")

            with self.assertRaises(artifacts_errors.FormatError):
                schema_extractor.EseDbSchemaExtractor(path)

    def testCheckSignature(self):
        """Tests the _CheckSignature function."""
        test_extractor = schema_extractor.EseDbSchemaExtractor(
            self._ARTIFACT_DEFINITIONS_PATH
        )

        file_object = io.BytesIO(b"\x00\x00\x00\x00\xef\xcd\xab\x89")
        result = test_extractor._CheckSignature(file_object)
        self.assertTrue(result)

        file_object = io.BytesIO(b"\x00\x00\x00\x00\xff\xff\xff\xff")
        result = test_extractor._CheckSignature(file_object)
        self.assertFalse(result)

    def testCheckSignatureWithoutFileObject(self):
        """Tests the _CheckSignature function without a file-like object."""
        test_extractor = self._CreateTestExtractor()

        self.assertFalse(test_extractor._CheckSignature(None))
        self.assertFalse(test_extractor._CheckSignature(io.BytesIO(b"\x00" * 4)))

    def testFormatSchemaAsYAML(self):
        """Tests the _FormatSchemaAsYAML function."""
        test_extractor = schema_extractor.EseDbSchemaExtractor(
            self._ARTIFACT_DEFINITIONS_PATH
        )

        table_definition = resources.EseTableDefinition("MyTable", None)

        table_definition.AddColumnDefinition(1, "MyColumn", 4)

        yaml_data = test_extractor._FormatSchemaAsYAML([table_definition])

        expected_yaml_data = "\n".join(
            [
                "# esedb-kb database schema.",
                "---",
                "table: MyTable",
                "columns:",
                "- name: MyColumn",
                "  value_type: 4",
                "",
            ]
        )

        self.assertEqual(yaml_data, expected_yaml_data)

    def testFormatSchemaAsYAMLWithMultipleTables(self):
        """Tests the _FormatSchemaAsYAML function sorts tables by name."""
        test_extractor = self._CreateTestExtractor()

        second_table_definition = resources.EseTableDefinition("Second", None)
        second_table_definition.AddColumnDefinition(1, "Name", 10)
        second_table_definition.AddColumnDefinition(2, "Identifier", 4)

        first_table_definition = resources.EseTableDefinition("First", None)

        yaml_data = test_extractor._FormatSchemaAsYAML(
            [second_table_definition, first_table_definition]
        )

        expected_yaml_data = "\n".join(
            [
                "# esedb-kb database schema.",
                "---",
                "table: First",
                "columns:",
                "---",
                "table: Second",
                "columns:",
                "- name: Name",
                "  value_type: 10",
                "- name: Identifier",
                "  value_type: 4",
                "",
            ]
        )
        self.assertEqual(yaml_data, expected_yaml_data)

    def testGetDatabaseIdentifier(self):
        """Tests the _GetDatabaseIdentifier function."""
        test_extractor = self._CreateTestExtractor()

        test_values = [
            # Path segments, expected database identifier.
            (["", "Windows", "System32", "sru", "SRUDB.dat"], "windows_SRUDB.dat"),
            (["", "WINDOWS", "SYSTEM32", "SRU", "srudb.DAT"], "windows_SRUDB.dat"),
            (["System32", "sru", "SRUDB.dat"], "windows_SRUDB.dat"),
            # The artifact definition has a wildcard in the file name.
            (["", "WebCache", "WebCacheV24.dat"], "windows_WebCacheVXX.dat"),
            (["", "other", "WebCacheV24.dat"], None),
            # Fewer path segments than the artifact definition.
            (["sru", "SRUDB.dat"], None),
            # A path segment that does not match.
            (["", "Windows", "System32", "other", "SRUDB.dat"], None),
            (["", "Windows", "System32", "sru", "other.dat"], None),
        ]
        for path_segments, expected_identifier in test_values:
            database_identifier = test_extractor._GetDatabaseIdentifier(path_segments)
            self.assertEqual(database_identifier, expected_identifier, path_segments)

    def testGetDatabaseIdentifierWithoutParameter(self):
        """Tests the _GetDatabaseIdentifier function with an absolute path."""
        # A single % is a name and not a parameter.
        test_extractor = self._CreateTestExtractor(artifact_path="\\%\\history.dat")

        database_identifier = test_extractor._GetDatabaseIdentifier(
            ["%", "history.dat"]
        )
        self.assertEqual(database_identifier, "windows_WebCacheVXX.dat")

        database_identifier = test_extractor._GetDatabaseIdentifier(
            ["e", "history.dat"]
        )
        self.assertIsNone(database_identifier)

    def testGetDatabaseSchema(self):
        """Tests the _GetDatabaseSchema function."""
        test_extractor = schema_extractor.EseDbSchemaExtractor(
            self._ARTIFACT_DEFINITIONS_PATH
        )

        database_path = self._GetTestFilePath(["WebCacheV01.dat"])
        schema = test_extractor._GetDatabaseSchema(database_path)

        self.assertIsNotNone(schema)
        self.assertEqual(len(schema), 10)

        table_definition = schema[0]
        self.assertIsNotNone(table_definition)
        self.assertEqual(len(table_definition.aliases), 1)
        self.assertEqual(len(table_definition.column_definitions), 27)
        self.assertEqual(table_definition.name, "MSysObjects")
        self.assertIsNone(table_definition.template_table_name)

    def testGetDatabaseSchemaFromFileObject(self):
        """Tests the _GetDatabaseSchemaFromFileObject function."""
        test_extractor = schema_extractor.EseDbSchemaExtractor(
            self._ARTIFACT_DEFINITIONS_PATH
        )

        database_path = self._GetTestFilePath(["WebCacheV01.dat"])
        with open(database_path, "rb") as file_object:
            schema = test_extractor._GetDatabaseSchemaFromFileObject(file_object)

        self.assertIsNotNone(schema)
        self.assertEqual(len(schema), 10)

        table_definition = schema[0]
        self.assertIsNotNone(table_definition)
        self.assertEqual(len(table_definition.aliases), 1)
        self.assertEqual(len(table_definition.column_definitions), 27)
        self.assertEqual(table_definition.name, "MSysObjects")
        self.assertIsNone(table_definition.template_table_name)

    def testGetDisplayPath(self):
        """Tests the GetDisplayPath function."""
        test_extractor = self._CreateTestExtractor()

        display_path = test_extractor.GetDisplayPath(["", "Windows", "file.edb"])
        self.assertEqual(display_path, "/Windows/file.edb")

        display_path = test_extractor.GetDisplayPath(
            ["", "file\x01.edb"], data_stream_name="stream\x1b"
        )
        self.assertEqual(display_path, "/file\\x01.edb:stream\\x1b")

        self.assertEqual(test_extractor.GetDisplayPath([""]), "/")
        self.assertEqual(test_extractor.GetDisplayPath([]), "/")

    def testExtractSchemas(self):
        """Tests the ExtractSchemas function."""
        test_extractor = self._CreateTestExtractor(
            artifact_path="%%environ_systemroot%%\\test_data\\WebCacheV01.dat"
        )
        database_path = self._GetTestFilePath(["WebCacheV01.dat"])

        results = list(test_extractor.ExtractSchemas(database_path))

        self.assertEqual(len(results), 1)
        database_identifier, database_schema = results[0]
        self.assertEqual(database_identifier, "windows_WebCacheVXX.dat")
        self.assertEqual(len(database_schema), 10)
        self.assertEqual(database_schema[0].name, "MSysObjects")
        self.assertEqual(database_schema[0].aliases, ["MSysObjectsShadow"])

    def testExtractSchemasWithUnknownDatabase(self):
        """Tests the ExtractSchemas function with an unknown database."""
        test_extractor = self._CreateTestExtractor()
        database_path = self._GetTestFilePath(["WebCacheV01.dat"])

        with self.assertLogs(level="WARNING") as log_context:
            results = list(test_extractor.ExtractSchemas(database_path))

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0][0], "WebCacheV01.dat")
        self.assertEqual(len(results[0][1]), 10)
        self.assertEqual(len(log_context.output), 1)
        self.assertIn(
            "Unable to determine known database identifier", log_context.output[0]
        )

    def testExtractSchemasWithoutDatabases(self):
        """Tests the ExtractSchemas function skips other file entries."""
        test_extractor = self._CreateTestExtractor()

        with test_lib.TempDirectory() as temp_directory:
            # Has a signature but is smaller than the minimum file size.
            temp_directory.WriteFile(
                "short.edb", b"\x00\x00\x00\x00\xef\xcd\xab\x89" + bytes(7)
            )
            temp_directory.WriteFile("other.bin", bytes(64))
            os.mkdir(os.path.join(temp_directory.name, "directory"))

            results = list(test_extractor.ExtractSchemas(temp_directory.name))

        self.assertEqual(results, [])

    def testExtractSchemasWithoutBasePathSpecs(self):
        """Tests the ExtractSchemas function on an image without file system."""
        mediator = dfvfs_command_line.CLIVolumeScannerMediator()
        test_extractor = self._CreateTestExtractor(mediator=mediator)

        options = dfvfs_volume_scanner.VolumeScannerOptions()
        options.partitions = ["all"]

        with test_lib.TempDirectory() as temp_directory:
            path = temp_directory.WriteFile(
                "image.raw", test_lib.CreatePartitionedImageData()
            )
            with self.assertLogs(level="WARNING") as log_context:
                results = list(test_extractor.ExtractSchemas(path, options=options))

        self.assertEqual(results, [])
        self.assertEqual(len(log_context.output), 1)
        self.assertIn(
            "Unable to determine base path specifications", log_context.output[0]
        )

    def testFormatSchema(self):
        """Tests the FormatSchema function."""
        test_extractor = self._CreateTestExtractor()

        table_definition = resources.EseTableDefinition("MyTable", None)

        output_text = test_extractor.FormatSchema([table_definition], "yaml")
        self.assertEqual(
            output_text,
            "# esedb-kb database schema.\n---\ntable: MyTable\ncolumns:\n",
        )

        with self.assertRaisesRegex(RuntimeError, "Unsupported output format: text"):
            test_extractor.FormatSchema([table_definition], "text")


if __name__ == "__main__":
    unittest.main()
