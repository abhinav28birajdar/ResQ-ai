import pytest

from services.api.database import transaction
from services.worker.cap import import_exercise, parse


def test_T22_cap_import(api):
    xml = b"""<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2"><identifier>drill</identifier><sender>drill.example.org</sender><sent>2026-07-19T08:00:00+05:30</sent><status>Exercise</status><scope>Public</scope><msgType>Alert</msgType><info><event>Rain exercise</event><urgency>Future</urgency><severity>Moderate</severity><certainty>Possible</certainty><expires>2026-07-19T20:00:00+05:30</expires><area><areaDesc>Pune</areaDesc><polygon>18,73 18,74 19,74 19,73 18,73</polygon></area></info></alert>"""
    args = ("drill.example.org", "Pune", "2026-07-19T03:00:00.000Z")
    with transaction(write=True) as db:
        assert import_exercise(db, xml, *args)
        assert not import_exercise(db, xml, *args)
    for invalid in (
        xml.replace(b"Exercise", b"Actual"),
        xml.replace(b"drill.example", b"other.example"),
        xml.replace(b"18,73", b"73,18"),
        xml.replace(b"+05:30", b""),
        xml.replace(b"Pune", b"Mumbai"),
        b"<!DOCTYPE invalid>" + xml,
    ):
        with pytest.raises(ValueError):
            parse(invalid, *args)
