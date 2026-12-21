"""Restricted offline CAP 1.2 import. Public live data follows the read-only adapter."""

import json
from datetime import datetime
from xml.etree import ElementTree

from shapely.geometry import Polygon, mapping
from shapely.ops import unary_union

from services.api.common import digest
from services.api.database import iso
from services.api.delivery import geometry, ingest
from services.api.schema_v3 import Bulletin
from services.regions import REGIONS

NS = "{urn:oasis:names:tc:emergency:cap:1.2}"


def parse(raw, issuer, region, at):
    """Only process a reviewed exercise from a server-trusted issuer in one explicit district."""
    if len(raw) > 250000 or b"<!" in raw or b"\0" in raw:
        raise ValueError("Unsafe markup")
    root = ElementTree.fromstring(raw.decode("utf-8-sig"))

    def field(el, name, required=True):
        value = (el.findtext(NS + name) or "").strip()
        if required and not value:
            raise ValueError("Missing " + name)
        return value

    def stamp(text):
        d = datetime.fromisoformat(text)
        if d.tzinfo is None:
            raise ValueError("Timestamp lacks zone")
        return iso(d)

    if root.tag != NS + "alert" or not issuer or field(root, "sender") != issuer:
        raise ValueError("Untrusted source")
    status = field(root, "status")
    if status not in {"Exercise", "Test"} or field(root, "scope") != "Public":
        raise ValueError("Quarantine non-exercise message")
    identifier = field(root, "identifier")
    sent = stamp(field(root, "sent"))
    kind = field(root, "msgType")
    if kind not in {"Alert", "Update", "Cancel"}:
        raise ValueError("Unsupported message type")
    infos = root.findall(NS + "info")
    if len(infos) != 1:
        raise ValueError("Manual language review required")
    info = infos[0]
    attrs = {k: field(info, k) for k in ("severity", "certainty", "urgency", "event")}
    attrs.update(
        {
            k: field(info, k, False)
            for k in ("instruction", "language", "headline", "description", "web")
        }
    )
    effective = stamp(field(info, "effective", False) or sent)
    if effective > at:
        raise ValueError("Future effective time")
    expires = stamp(field(info, "expires"))
    onset = field(info, "onset", False)
    polygons = []
    for area in info.findall(NS + "area"):
        if field(area, "areaDesc") != region or area.find(NS + "circle") is not None:
            raise ValueError("Ambiguous jurisdiction")
        for polygon in area.findall(NS + "polygon"):
            pairs = [tuple(map(float, p.split(","))) for p in polygon.text.split()]
            if len(pairs) < 4 or pairs[0] != pairs[-1]:
                raise ValueError("Unclosed polygon")
            if any(not (15 <= y <= 23 and 70 <= x <= 82) for y, x in pairs):
                raise ValueError("Coordinates outside supported exercise area")
            polygons.append(geometry(mapping(Polygon([(x, y) for y, x in pairs]))))
    if region not in REGIONS or not info.findall(NS + "area"):
        raise ValueError("Missing explicit district")
    origin = identifier
    if kind != "Alert":
        refs = field(root, "references").split()
        if len(refs) != 1:
            raise ValueError("Ambiguous revision")
        sender, origin, previous = refs[0].split(",")
        if sender != issuer or stamp(previous) >= sent:
            raise ValueError("Invalid reference")
    return Bulletin(
        event=digest(f"{issuer}|{status}|{origin}|{region}"),
        revision=int(datetime.fromisoformat(sent).timestamp()),
        region=region,
        message="DRILL · अभ्यास · सराव · " + (attrs["headline"] or attrs["event"]),
        polygon=mapping(unary_union(polygons)) if polygons else None,
        issued=sent,
        onset=stamp(onset) if onset else None,
        expires=expires,
        cancelled=kind == "Cancel",
        original=json.dumps(
            {
                "metadata": {**attrs, "message_type": kind},
                "original": raw.decode("utf8"),
            },
            ensure_ascii=False,
        ),
    )


def import_exercise(db, raw, issuer, region, at):
    return ingest(db, parse(raw, issuer, region, at), at)
