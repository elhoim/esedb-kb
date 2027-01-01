#!/usr/bin/env python3
"""Tests for the volume scanner for ESE databases."""

import io
import unittest

from esedbrc import file_entry_lister

from tests import test_lib


class TestCustomFormatFileEntryLister(file_entry_lister.ESEDatabaseFileEntryLister):
    """File entry lister that reads its format definition from another directory."""

    def __init__(self, definition_files_path):
        """Initializes a file entry lister.

        Args:
          definition_files_path (str): path of the directory containing format.yaml.
        """
        # pylint: disable=invalid-name
        self._DEFINITION_FILES_PATH = definition_files_path
        super().__init__()


class TestDataTypeMap:
    """Data type map without a size hint."""

    def GetSizeHint(self):
        """Retrieves a hint about the size."""
        return None


class TestFileEntry:
    """File entry for testing."""

    def __init__(self, data, size=None):
        """Initializes a file entry.

        Args:
          data (bytes): file content or None if the file entry has no file object.
          size (Optional[int]): size of the file entry, defaults to the data size.
        """
        super().__init__()
        self._data = data
        self.number_of_file_object_requests = 0
        self.size = len(data or b"") if size is None else size

    def GetFileObject(self):
        """Retrieves a file-like object.

        Returns:
          io.BytesIO: file-like object or None if not available.
        """
        self.number_of_file_object_requests += 1
        if self._data is None:
            return None

        return io.BytesIO(self._data)


class TestDatabaseFileEntryLister(file_entry_lister.ESEDatabaseFileEntryLister):
    """File entry lister with predefined file entries and data formats."""

    def __init__(self, file_entries):
        """Initializes a file entry lister.

        Args:
          file_entries (list[tuple[TestFileEntry, list[str]]]): file entries and
              path segments.
        """
        super().__init__()
        self._file_entries = file_entries
        self.base_path_specs = None

    def _DetermineDataFormat(self, file_object):
        """Determines the data format.

        Args:
          file_object (file): file-like object.

        Returns:
          str: format version or None if the data does not start with "ESE".
        """
        if file_object.read(3) != b"ESE":
            return None

        return "0x620"

    def ListFileEntries(self, base_path_specs):
        """Lists file entries in the base path specifications.

        Args:
          base_path_specs (list[dfvfs.PathSpec]): source path specifications.

        Yields:
          tuple[TestFileEntry, list[str]]: file entry and path segments.
        """
        self.base_path_specs = base_path_specs
        yield from self._file_entries


class ESEDatabaseFileEntryListerTest(test_lib.BaseTestCase):
    """Tests for the ESE database file entry lister."""

    # pylint: disable=protected-access

    def testDetermineDataFormat(self):
        """Tests the _DetermineDataFormat function with unsupported data."""
        test_lister = file_entry_lister.ESEDatabaseFileEntryLister()

        # Too small to contain a file header.
        file_object = io.BytesIO(b"\x00\x00\x00\x00\xef\xcd\xab\x89")
        self.assertIsNone(test_lister._DetermineDataFormat(file_object))

        # Signature mismatch.
        file_object = io.BytesIO(bytes(128))
        self.assertIsNone(test_lister._DetermineDataFormat(file_object))

    def testDetermineDataFormatWithoutLayout(self):
        """Tests the _DetermineDataFormat function with an incomplete definition."""
        format_definitions = [
            # Format without a layout.
            b"name: esedb\ntype: format\nattributes:\n  byte_order: little-endian\n",
            # Layout element without an offset.
            (
                b"name: esedb\ntype: format\nattributes:\n"
                b"  byte_order: little-endian\nlayout:\n- data_type: byte\n"
                b"---\nname: byte\ntype: integer\nattributes:\n"
                b"  size: 1\n  units: bytes\n"
            ),
        ]
        for format_definition in format_definitions:
            with test_lib.TempDirectory() as temp_directory:
                temp_directory.WriteFile("format.yaml", format_definition)
                test_lister = TestCustomFormatFileEntryLister(temp_directory.name)

            file_object = io.BytesIO(bytes(128))
            self.assertIsNone(test_lister._DetermineDataFormat(file_object))
            self.assertEqual(file_object.tell(), 0)

    def testGetDataTypeMap(self):
        """Tests the _GetDataTypeMap function."""
        test_lister = file_entry_lister.ESEDatabaseFileEntryLister()

        data_type_map = test_lister._GetDataTypeMap("esedb_file_header")
        self.assertEqual(data_type_map.name, "esedb_file_header")

        # The data type map is cached.
        self.assertIs(test_lister._GetDataTypeMap("esedb_file_header"), data_type_map)

    def testReadDataTypeFabricDefinitionFile(self):
        """Tests the _ReadDataTypeFabricDefinitionFile function."""
        test_lister = file_entry_lister.ESEDatabaseFileEntryLister()

        data_type_fabric = test_lister._ReadDataTypeFabricDefinitionFile("format.yaml")
        data_type_map = data_type_fabric.CreateDataTypeMap("esedb_file_header")
        self.assertEqual(data_type_map.GetSizeHint(), 56)

        self.assertIsNone(test_lister._ReadDataTypeFabricDefinitionFile(None))
        self.assertIsNone(test_lister._ReadDataTypeFabricDefinitionFile(""))

        with self.assertRaises(FileNotFoundError):
            test_lister._ReadDataTypeFabricDefinitionFile("bogus.yaml")

    def testReadStructureFromFileObject(self):
        """Tests the _ReadStructureFromFileObject function."""
        test_lister = file_entry_lister.ESEDatabaseFileEntryLister()
        data_type_map = test_lister._GetDataTypeMap("esedb_file_header")

        file_header_data = b"".join(
            [
                b"\x01\x02\x03\x04",  # checksum
                b"\xef\xcd\xab\x89",  # signature
                b"\x20\x06\x00\x00",  # format version
                b"\x01\x00\x00\x00",  # file type
                bytes(8),  # database time
                bytes(28),  # database signature
                b"\x03\x00\x00\x00",  # database state
            ]
        )
        file_object = io.BytesIO(b"\xff" * 16 + file_header_data)

        structure_values = test_lister._ReadStructureFromFileObject(
            file_object, 16, data_type_map
        )
        self.assertEqual(structure_values.checksum, 0x04030201)
        self.assertEqual(structure_values.format_version, 0x620)
        self.assertEqual(structure_values.file_type, 1)
        self.assertEqual(structure_values.database_state, 3)

        # Data too small.
        file_object = io.BytesIO(file_header_data[:-1])
        structure_values = test_lister._ReadStructureFromFileObject(
            file_object, 0, data_type_map
        )
        self.assertIsNone(structure_values)

        # Signature mismatch.
        file_object = io.BytesIO(bytes(56))
        structure_values = test_lister._ReadStructureFromFileObject(
            file_object, 0, data_type_map
        )
        self.assertIsNone(structure_values)

    def testReadStructureFromFileObjectWithoutSizeHint(self):
        """Tests the _ReadStructureFromFileObject function with a variable size."""
        test_lister = file_entry_lister.ESEDatabaseFileEntryLister()

        data_type_map = TestDataTypeMap()

        file_object = io.BytesIO(b"\x01\x02")
        structure_values = test_lister._ReadStructureFromFileObject(
            file_object, 1, data_type_map
        )
        self.assertIsNone(structure_values)
        self.assertEqual(file_object.tell(), 0)

    def testListDatabaseFileEntries(self):
        """Tests the ListDatabaseFileEntries function."""
        empty_file_entry = TestFileEntry(b"ESE", size=0)
        file_entries = [
            (empty_file_entry, ["", "empty"]),
            (TestFileEntry(None, size=3), ["", "without_file_object"]),
            (TestFileEntry(b"text"), ["", "other"]),
            (TestFileEntry(b"ESE first"), ["", "first.edb"]),
            (TestFileEntry(b"ESE second"), ["", "second.edb"]),
        ]
        test_lister = TestDatabaseFileEntryLister(file_entries)

        results = list(test_lister.ListDatabaseFileEntries(["path_spec"]))

        self.assertEqual(results, [file_entries[3], file_entries[4]])
        self.assertEqual(test_lister.base_path_specs, ["path_spec"])
        self.assertEqual(empty_file_entry.number_of_file_object_requests, 0)

    def testListDatabaseFileEntriesWithoutDatabases(self):
        """Tests the ListDatabaseFileEntries function on files without database."""
        test_lister = file_entry_lister.ESEDatabaseFileEntryLister()
        test_values = [
            ("empty.edb", b""),
            ("short.edb", b"\x00\x00\x00\x00\xef\xcd\xab\x89"),
            ("text.txt", b"text" * 32),
        ]
        with test_lib.TempDirectory() as temp_directory:
            for filename, data in test_values:
                path = temp_directory.WriteFile(filename, data)
                base_path_specs = test_lister.GetBasePathSpecs(path)

                results = list(test_lister.ListDatabaseFileEntries(base_path_specs))
                self.assertEqual(results, [], filename)


if __name__ == "__main__":
    unittest.main()
