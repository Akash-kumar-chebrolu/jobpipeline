import pytest

from jobpipeline.ingest.normalize import normalize_company_key


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("  Cedar Labs  ", "cedar labs"),
        ("Cedar\t Labs\n Europe", "cedar labs europe"),
        ("Straße GmbH", "strasse gmbh"),
        ("A+B  C#", "a+b c#"),
        (" \t ", ""),
    ],
)
def test_normalize_company_key(name, expected):
    assert normalize_company_key(name) == expected
