#!/usr/bin/env python3
"""Tests for the ESE database resources."""

import unittest

from esedbrc import resources

from tests import test_lib


class DatabaseDefinitionTest(test_lib.BaseTestCase):
    """Tests for the database definition."""

    def testInitialize(self):
        """Tests the __init__ function."""
        database_definition = resources.DatabaseDefinition()
        self.assertIsNotNone(database_definition)


class EseColumnDefinitionTest(test_lib.BaseTestCase):
    """Tests for the ESE database column definition."""

    def testInitialize(self):
        """Tests the __init__ function."""
        column_definition = resources.EseColumnDefinition("identifier", "name", "type")
        self.assertIsNotNone(column_definition)

    def testCopyToDict(self):
        """Tests the CopyToDict function."""
        column_definition = resources.EseColumnDefinition("identifier", "name", "type")

        expected_dict = {"identifier": "identifier", "name": "name", "type": "type"}
        self.assertEqual(column_definition.CopyToDict(), expected_dict)


class EseTableDefinitionTest(test_lib.BaseTestCase):
    """Tests for the ESE table definition."""

    def testInitialize(self):
        """Tests the __init__ function."""
        table_definition = resources.EseTableDefinition("name", "template_name")
        self.assertIsNotNone(table_definition)

    def testAddColumnDefinition(self):
        """Tests the AddColumnDefinition function."""
        table_definition = resources.EseTableDefinition("name", "template_name")
        table_definition.AddColumnDefinition(1, "first", 4)
        table_definition.AddColumnDefinition(2, "second", 10)

        column_values = [
            column_definition.CopyToDict()
            for column_definition in table_definition.column_definitions
        ]
        self.assertEqual(
            column_values,
            [
                {"identifier": 1, "name": "first", "type": 4},
                {"identifier": 2, "name": "second", "type": 10},
            ],
        )

    def testGetCommonName(self):
        """Tests the GetCommonName function."""
        test_values = [
            # Table name, aliases, expected common name.
            ("Containers", [], "Containers"),
            ("Container_1", [], "Container_1"),
            ("Container_1", ["Container_2", "Container_13"], "Container_#"),
            ("AppCache_12", ["AppCache_34"], "AppCache_#"),
            ("TableFirst", ["TableSecond"], "Table"),
            # The common part is not at the start of the table name.
            ("FirstData_1", ["OtherData_1"], "Data_1"),
        ]
        for table_name, aliases, expected_common_name in test_values:
            table_definition = resources.EseTableDefinition(table_name, None)
            table_definition.aliases = aliases

            common_name = table_definition.GetCommonName()
            self.assertEqual(common_name, expected_common_name)

            # The common name is cached.
            table_definition.aliases = ["0"]
            self.assertEqual(table_definition.GetCommonName(), expected_common_name)

    def testGetCommonNameWithoutCommonPart(self):
        """Tests the GetCommonName function with an unrelated alias."""
        table_definition = resources.EseTableDefinition("abc", None)
        table_definition.aliases = ["xyz"]

        self.assertIsNone(table_definition.GetCommonName())


if __name__ == "__main__":
    unittest.main()
