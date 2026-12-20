import pytest
from test_operations import action, sos

from services.intelligence import guidance


@pytest.mark.parametrize(
    ("hazard", "phrases"),
    [
        ("heat", ["extreme heat", "लू", "उष्णतेची लाट"]),
        ("drought", ["drought", "सूखा", "दुष्काळ"]),
        ("storm", ["lightning", "बिजली", "वीज"]),
    ],
)
def test_additional_hazard(api, hazard, phrases):
    for language, query in zip(("en", "hi", "mr"), phrases, strict=True):
        answer = guidance.retrieve(language, query)
        assert answer["guides"][0]["hazard"] == hazard
        assert answer["guides"][0]["url"].startswith("https://")
    receipt = api("/reports", body=sos(hazard=hazard))
    assert api("/reports?hazard=" + hazard, "operator")[0]["id"] == receipt["id"]
    updated = action(api, receipt, "acknowledge", priority="high")
    assert updated["status"] == "acknowledged" and updated["hazard"] == hazard
