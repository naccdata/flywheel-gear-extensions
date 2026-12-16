"""Defines utilities for writing data files."""

from abc import ABC, abstractmethod
from csv import QUOTE_MINIMAL, DictWriter
from io import StringIO
from typing import Any, Callable, Dict, Iterable, List, Optional, TextIO

SimpleJSONObject = Dict[str, Optional[int | str | bool | float]]


class CSVWriter:
    """Wrapper for DictWriter that ensures header is written."""

    def __init__(
        self, stream: TextIO, fieldnames: List[str], extrasaction: str = "raise"
    ) -> None:
        self.__writer = DictWriter(
            stream,
            fieldnames=fieldnames,
            dialect="unix",
            quoting=QUOTE_MINIMAL,
            extrasaction=extrasaction,  # type: ignore
        )
        self.__header_written = False

    def __write_header(self):
        """Writes the header to the output stream."""
        if self.__header_written:
            return

        self.__writer.writeheader()
        self.__header_written = True

    def write(self, json_object: SimpleJSONObject) -> None:
        """Writes the dictionary to the stream.

        Dictionary is assumed to correspond to a row from a CSV file, and so
        the values all must have primitive types.

        Args:
          json_object: dictionary with only primitive values
        """
        self.__write_header()
        self.__writer.writerow(json_object)


class JSONWriter(ABC):
    """Abstract base class for writing JSON objects."""

    @abstractmethod
    def write(self, dict_obj: Dict[str, Any]) -> None:
        """Writes the dictionary object as JSON.

        Args:
          object: the dictionary object
        """


class ListJSONWriter(JSONWriter):
    """Collects objects in a list."""

    def __init__(self) -> None:
        self.__objects: List[Dict[str, Any]] = []

    def write(self, dict_obj: Dict[str, Any]) -> None:
        """Captures object for writing to file.

        Args:
          object: a dictionary object
        """
        self.__objects.append(dict_obj)

    def object_list(self) -> List[Dict[str, Any]]:
        """Returns list of accumulated dict objects.

        Returns:
          List of dictionary objects
        """
        return self.__objects


ColumnOrder = Callable[[Iterable[str]], List[str]]


def sorted_columns(fieldnames: Iterable[str]) -> List[str]:
    """Orders column names alphabetically.

    Args:
      fieldnames: the column names
    Returns:
      the column names in alphabetical order
    """
    return sorted(fieldnames)


def prefix_columns_first(prefix_keys: List[str]) -> ColumnOrder:
    """Creates a column ordering that puts the given keys first.

    Keys in the list that are present in the columns come first, in the order
    of the list. The remaining columns follow in alphabetical order. Keys in
    the list that are not present in the columns are ignored.

    Args:
      prefix_keys: the column names to place first, in order
    Returns:
      function that orders a collection of column names
    """

    def order(fieldnames: Iterable[str]) -> List[str]:
        names = set(fieldnames)
        leading = [key for key in dict.fromkeys(prefix_keys) if key in names]
        return leading + sorted(names.difference(leading))

    return order


class StringCSVWriter:
    """Accumulates list of row objects to determine fieldnames, and then writes
    to a string on request."""

    def __init__(self, column_order: ColumnOrder = sorted_columns) -> None:
        """Initializes the writer.

        Args:
          column_order: function that determines the order of the columns
            from the set of column names. Default is alphabetical.
        """
        self.__fieldnames: set[str] = set()
        self.__column_order = column_order
        self.__writer = ListJSONWriter()

    def write(self, row: SimpleJSONObject) -> None:
        """Writes the dictionary as a row to the CSV string.

        Uses the keys of the first row as the header.

        Args:
          row: dictionary to write as CSV
        """
        self.__fieldnames.update(row.keys())
        self.__writer.write(row)

    def get_content(self) -> str:
        """Returns the CSV content written as a string."""
        stream = StringIO()
        row_list = self.__writer.object_list()
        writer = CSVWriter(
            stream=stream, fieldnames=self.__column_order(self.__fieldnames)
        )
        for row in row_list:
            writer.write(row)
        return stream.getvalue()


def write_csv_to_stream(headers: List[str], data: List[Dict[str, Any]]) -> StringIO:
    """Takes a header and data pair and uses CSVWriter to write the CSV
    contents to a StringIO stream.

    Args:
        headers: The header values
        data: The data values, expected to be a list of JSON dicts

    Returns:
        StringIO object containing the contents.
    """
    stream = StringIO()
    writer = CSVWriter(stream, headers)
    for row in data:
        writer.write(row)

    return stream
