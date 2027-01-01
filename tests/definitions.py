#!/usr/bin/env python3
"""Tests for the definitions."""

import unittest

import pyesedb

from esedbrc import definitions

from tests import test_lib


class DefinitionsTest(test_lib.BaseTestCase):
    """Tests for the definitions."""

    def testColumnTypeDescriptions(self):
        """Tests the COLUMN_TYPE_DESCRIPTIONS constant."""
        column_types = {
            getattr(pyesedb.column_types, name)
            for name in dir(pyesedb.column_types)
            if name.isupper()
        }
        self.assertEqual(set(definitions.COLUMN_TYPE_DESCRIPTIONS), column_types)

        # Column type values as defined by JET_coltyp.
        self.assertEqual(definitions.COLUMN_TYPE_DESCRIPTIONS[1], "Boolean")
        self.assertEqual(definitions.COLUMN_TYPE_DESCRIPTIONS[8], "Filetime")
        self.assertEqual(definitions.COLUMN_TYPE_DESCRIPTIONS[10], "Text")
        self.assertEqual(definitions.COLUMN_TYPE_DESCRIPTIONS[16], "GUID")

    def testColumnTypeIdentifiers(self):
        """Tests the COLUMN_TYPE_IDENTIFIERS constant."""
        # Column type values as defined by JET_coltyp.
        expected_identifiers = {
            0: "JET_coltypNil",
            1: "JET_coltypBit",
            2: "JET_coltypUnsignedByte",
            3: "JET_coltypShort",
            4: "JET_coltypLong",
            5: "JET_coltypCurrency",
            6: "JET_coltypIEEESingle",
            7: "JET_coltypIEEEDouble",
            8: "JET_coltypDateTime",
            9: "JET_coltypBinary",
            10: "JET_coltypText",
            11: "JET_coltypLongBinary",
            12: "JET_coltypLongText",
            13: "JET_coltypSLV",
            14: "JET_coltypUnsignedLong",
            15: "JET_coltypLongLong",
            16: "JET_coltypGUID",
            17: "JET_coltypUnsignedShort",
        }
        self.assertEqual(definitions.COLUMN_TYPE_IDENTIFIERS, expected_identifiers)


if __name__ == "__main__":
    unittest.main()
