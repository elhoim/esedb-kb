"""Functions and classes for testing."""

import contextlib
import io
import logging
import os
import sys
import tempfile
import unittest

# Artifact definitions for two of the databases of known_databases.yaml.
ARTIFACT_DEFINITIONS_DATA = b"""\
name: InternetExplorerHistoryDatabaseFile
doc: Test definition.
sources:
- type: FILE
  attributes:
    paths: ['%%users.localappdata%%\\WebCache\\WebCacheV*.dat']
    separator: '\\'
supported_os: [Windows]
---
name: WindowsSystemResourceUsageMonitorDatabaseFile
doc: Test definition.
sources:
- type: FILE
  attributes:
    paths: ['%%environ_systemroot%%\\System32\\sru\\SRUDB.dat']
    separator: '\\'
supported_os: [Windows]
"""


class BaseTestCase(unittest.TestCase):
    """The base test case."""

    _TEST_DATA_PATH = os.path.join(os.getcwd(), "test_data")

    # Show full diff results, part of TestCase so does not follow our naming
    # conventions.
    maxDiff = None

    def _GetTestFilePath(self, path_segments):
        """Retrieves the path of a test file relative to the test data directory.

        Args:
          path_segments (list[str]): path segments inside the test data directory.

        Returns:
          str: path of the test file.
        """
        # Note that we need to pass the individual path segments to os.path.join
        # and not a list.
        return os.path.join(self._TEST_DATA_PATH, *path_segments)

    def _RunScript(self, main_function, arguments):
        """Runs the entry point of a console script.

        The command line arguments and the configuration of the root logger are
        restored afterwards.

        Args:
          main_function (function): entry point of the console script.
          arguments (list[str]): command line arguments, without the program name.

        Returns:
          tuple[int, str, str]: exit code, standard output and standard error.
        """
        argv = sys.argv
        root_logger = logging.getLogger()
        handlers = list(root_logger.handlers)
        level = root_logger.level

        output = io.StringIO()
        error_output = io.StringIO()

        try:
            sys.argv = ["script"] + arguments
            with contextlib.redirect_stdout(output):
                with contextlib.redirect_stderr(error_output):
                    exit_code = main_function()

        finally:
            sys.argv = argv
            root_logger.handlers = handlers
            root_logger.setLevel(level)

        return exit_code, output.getvalue(), error_output.getvalue()

    def _SkipIfPathNotExists(self, path):
        """Skips the test if the path does not exist.

        Args:
          path (str): path of a test file.

        Raises:
          SkipTest: if the path path does not exist and the test should be skipped.
        """
        if not os.path.exists(path):
            filename = os.path.basename(path)
            raise unittest.SkipTest(f"missing test file: {filename:s}")


class TempDirectory:
    """Temporary directory context manager."""

    def __init__(self):
        """Initializes a temporary directory."""
        super().__init__()
        self._temporary_directory = None
        self.name = ""

    def __enter__(self):
        """Makes the temporary directory available within a with statement."""
        # pylint: disable=consider-using-with
        self._temporary_directory = tempfile.TemporaryDirectory()
        self.name = self._temporary_directory.name
        return self

    def __exit__(self, exception_type, value, traceback):
        """Removes the temporary directory when leaving a with statement."""
        self._temporary_directory.cleanup()

    def WriteFile(self, filename, data):
        """Writes a file in the temporary directory.

        Args:
          filename (str): name of the file.
          data (bytes): content of the file.

        Returns:
          str: path of the file.
        """
        path = os.path.join(self.name, filename)
        with open(path, "wb") as file_object:
            file_object.write(data)

        return path


def CreatePartitionedImageData():
    """Creates a storage media image with a partition without a file system.

    Returns:
      bytes: 64 KiB of data, consisting of a Master Boot Record (MBR) with one
          partition of type 0x83 that starts at sector 1, followed by 0-byte values.
    """
    data = bytearray(65536)
    # Partition entry: flags, start CHS, type, end CHS, start LBA, number of sectors.
    data[446:462] = bytes.fromhex("00000200830020000100000040000000")
    data[510:512] = b"\x55\xaa"
    return bytes(data)
