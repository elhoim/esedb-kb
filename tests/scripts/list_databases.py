#!/usr/bin/env python3
"""Tests for the script to list file entries that contain an ESE database."""

import os
import runpy
import unittest

from dfvfs.lib import definitions as dfvfs_definitions

from esedbrc import file_entry_lister
from esedbrc.scripts import list_databases

from tests import test_lib


class TestFileEntryLister(file_entry_lister.ESEDatabaseFileEntryLister):
    """File entry lister that records calls and returns predefined results.

    Attributes:
      exception (BaseException): exception to raise or None.
      instances (list[TestFileEntryLister]): created file entry listers.
    """

    exception = None
    instances = []

    def __init__(self, mediator=None):
        """Initializes a file entry lister.

        Args:
          mediator (Optional[dfvfs.VolumeScannerMediator]): a volume scanner
              mediator.
        """
        super().__init__(mediator=mediator)
        self.mediator = mediator
        self.options = None
        self.source_path = None
        self.instances.append(self)

    def GetBasePathSpecs(self, source_path, options=None):
        """Determines the base path specifications.

        Args:
          source_path (str): source path.
          options (Optional[dfvfs.VolumeScannerOptions]): volume scanner options.

        Returns:
          list[str]: placeholder for the base path specifications.
        """
        self.source_path = source_path
        self.options = options
        return ["path_spec"]

    # pylint: disable=unused-argument
    def ListDatabaseFileEntries(self, base_path_specs):
        """Lists file entries that contain an ESE database.

        Args:
          base_path_specs (list[str]): base path specifications.

        Yields:
          tuple[None, list[str]]: file entry and path segments.
        """
        if self.exception:
            raise self.exception

        yield None, ["", "Windows", "first.edb"]
        yield None, ["", "second.edb"]


class MainTest(test_lib.BaseTestCase):
    """Tests for the Main function."""

    def setUp(self):
        """Makes preparations before running an individual test."""
        TestFileEntryLister.exception = None
        TestFileEntryLister.instances = []

    def _RunWithTestLister(self, arguments):
        """Runs Main with the test file entry lister.

        Args:
          arguments (list[str]): command line arguments.

        Returns:
          tuple[int, str, str]: exit code, standard output and standard error.
        """
        lister_class = file_entry_lister.ESEDatabaseFileEntryLister
        file_entry_lister.ESEDatabaseFileEntryLister = TestFileEntryLister
        try:
            return self._RunScript(list_databases.Main, arguments)
        finally:
            file_entry_lister.ESEDatabaseFileEntryLister = lister_class

    def testMain(self):
        """Tests the Main function."""
        exit_code, output, _ = self._RunWithTestLister(["source.raw"])

        self.assertEqual(exit_code, 0)
        self.assertEqual(output, "/Windows/first.edb\n/second.edb\n")

        lister = TestFileEntryLister.instances[0]
        self.assertIsNotNone(lister.mediator)
        self.assertEqual(lister.source_path, "source.raw")
        self.assertEqual(lister.options.partitions, [])
        self.assertEqual(lister.options.snapshots, [])
        self.assertEqual(lister.options.volumes, [])

    def testMainWithVolumeOptions(self):
        """Tests the Main function with volume scanner and back-end options."""
        back_end = dfvfs_definitions.PREFERRED_NTFS_BACK_END
        dfvfs_definitions.PREFERRED_NTFS_BACK_END = dfvfs_definitions.TYPE_INDICATOR_TSK
        try:
            exit_code, _, _ = self._RunWithTestLister(
                [
                    "--back_end=NTFS",
                    "--partitions=2",
                    "--snapshots=1..3",
                    "--volumes=1,4",
                    "source.raw",
                ]
            )
            selected_back_end = dfvfs_definitions.PREFERRED_NTFS_BACK_END

        finally:
            dfvfs_definitions.PREFERRED_NTFS_BACK_END = back_end

        self.assertEqual(exit_code, 0)
        self.assertEqual(selected_back_end, dfvfs_definitions.TYPE_INDICATOR_NTFS)

        options = TestFileEntryLister.instances[0].options
        self.assertEqual(options.partitions, [2])
        self.assertEqual(options.snapshots, [1, 2, 3])
        self.assertEqual(options.volumes, [1, 4])

    def testMainWithoutSnapshots(self):
        """Tests the Main function with snapshots set to none."""
        exit_code, _, _ = self._RunWithTestLister(["--snapshots=none", "source.raw"])

        self.assertEqual(exit_code, 0)
        self.assertEqual(TestFileEntryLister.instances[0].options.snapshots, ["none"])

    def testMainWithoutSource(self):
        """Tests the Main function without a source."""
        exit_code, output, _ = self._RunWithTestLister([])

        self.assertEqual(exit_code, 1)
        self.assertTrue(output.startswith("Source value is missing.\n\n"))
        self.assertIn("usage: ", output)
        self.assertEqual(TestFileEntryLister.instances, [])

    def testMainWithKeyboardInterrupt(self):
        """Tests the Main function when interrupted by the user."""
        TestFileEntryLister.exception = KeyboardInterrupt()

        exit_code, output, error_output = self._RunWithTestLister(["source.raw"])

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "\n")
        self.assertTrue(error_output.endswith("Aborted by user.\n"))

    def testMainWithMissingSourcePath(self):
        """Tests the Main function with a source that does not exist."""
        with test_lib.TempDirectory() as temp_directory:
            source_path = os.path.join(temp_directory.name, "missing")

            exit_code, output, error_output = self._RunScript(
                list_databases.Main, [source_path]
            )

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "\n")
        self.assertIn("[ERROR] ", error_output)
        self.assertIn(source_path, error_output)

    def testMainWithoutFileSystem(self):
        """Tests the Main function on an image without a file system."""
        with test_lib.TempDirectory() as temp_directory:
            path = temp_directory.WriteFile(
                "image.raw", test_lib.CreatePartitionedImageData()
            )

            exit_code, output, _ = self._RunScript(
                list_databases.Main, ["--partitions=all", path]
            )

        self.assertEqual(exit_code, 1)
        self.assertEqual(output, "No supported file system found in source.\n\n")

    def testRunAsScript(self):
        """Tests running the module as a script."""
        with self.assertRaises(SystemExit) as context:
            self._RunScript(
                lambda: runpy.run_path(list_databases.__file__, run_name="__main__"), []
            )

        self.assertEqual(context.exception.code, 1)


if __name__ == "__main__":
    unittest.main()
