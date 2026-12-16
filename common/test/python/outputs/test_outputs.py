import pytest

from outputs.outputs import (
    StringCSVWriter,
    parse_column_list,
    prefix_columns_first,
    sorted_columns,
)


class TestStringCSVWriter:
    def test_writer(self):
        writer = StringCSVWriter()
        writer.write({"alpha": 1, "beta": "one"})
        content = writer.get_content()
        assert content == "alpha,beta\n1,one\n"

    def test_default_order_is_alphabetical(self):
        writer = StringCSVWriter()
        writer.write({"zeta": 1, "ptid": "a", "adcid": 2})
        assert writer.get_content() == "adcid,ptid,zeta\n2,a,1\n"

    def test_prefix_columns_come_first(self):
        writer = StringCSVWriter(prefix_columns_first(["naccid", "ptid"]))
        writer.write({"alpha": 1, "ptid": "p", "naccid": "n"})
        assert writer.get_content() == "naccid,ptid,alpha\nn,p,1\n"


class TestColumnOrder:
    def test_sorted_columns(self):
        assert sorted_columns({"b", "a", "c"}) == ["a", "b", "c"]

    def test_prefix_order_follows_list(self):
        order = prefix_columns_first(["adcid", "ptid", "naccid"])
        result = order({"visitdate", "naccid", "adcid", "ptid", "age"})
        assert result == ["adcid", "ptid", "naccid", "age", "visitdate"]

    def test_missing_prefix_keys_ignored(self):
        order = prefix_columns_first(["adcid", "ptid", "naccid"])
        assert order({"naccid", "age"}) == ["naccid", "age"]

    def test_empty_prefix_list_is_alphabetical(self):
        assert prefix_columns_first([])({"b", "a"}) == ["a", "b"]

    def test_duplicate_prefix_keys_appear_once(self):
        order = prefix_columns_first(["ptid", "ptid"])
        assert order({"a", "ptid"}) == ["ptid", "a"]

    def test_missing_prefix_keys_passed_to_handler(self):
        reported: list[list[str]] = []
        order = prefix_columns_first(
            ["adcid", "naccd", "ptid", "naccd"], on_missing=reported.append
        )
        assert order({"ptid", "age"}) == ["ptid", "age"]
        assert reported == [["adcid", "naccd"]]

    def test_handler_not_called_when_all_keys_present(self):
        reported: list[list[str]] = []
        order = prefix_columns_first(["ptid"], on_missing=reported.append)
        order({"ptid", "age"})
        assert reported == []

    def test_handler_not_called_when_no_columns(self):
        reported: list[list[str]] = []
        order = prefix_columns_first(["ptid"], on_missing=reported.append)
        assert order(set()) == []
        assert reported == []


class TestParseColumnList:
    @pytest.mark.parametrize(
        "value, expected",
        [
            ("adcid,ptid,naccid", ["adcid", "ptid", "naccid"]),
            (" adcid , ptid ,naccid ", ["adcid", "ptid", "naccid"]),
            ("adcid,,ptid,", ["adcid", "ptid"]),
            ("", []),
            ("  ", []),
            (",", []),
        ],
    )
    def test_parse(self, value, expected):
        assert parse_column_list(value) == expected
