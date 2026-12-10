import pytest
from pydantic import ValidationError

from identifiers.model import CenterFields


class TestIdentifierModels:
    def test_center_fields(self):
        messy_ptid = CenterFields(adcid=0, ptid=" 01 ")
        assert messy_ptid.ptid == "1"

    def test_ptid_with_other_special_characters(self):
        fields = CenterFields(adcid=0, ptid="A-b/c'd")
        assert fields.ptid == "A-b/c'd"

    def test_ptid_with_double_quote_rejected(self):
        with pytest.raises(ValidationError):
            CenterFields(adcid=0, ptid='AB"12')
