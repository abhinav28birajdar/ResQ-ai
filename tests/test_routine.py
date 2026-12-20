from secrets import token_hex

import pytest
from sqlalchemy import select

from services.api.database import transaction
from services.api.delivery import plus
from services.api.routine import dispatch, queue, summaries
from services.api.schema_v1 import Notification
from services.api.schema_v2 import Device
from services.api.schema_v3 import Delivery, Installation


def test_T23_routine_and_quiet(api):
    at = "2026-06-01T02:30:00.000Z"
    api("/routine", body={"daily": True, "weekly": True, "hour": 1}, status=422)
    api("/routine", body={"daily": True, "weekly": True, "hour": 8})
    data = {
        "Pune": {
            "daily": [{"date": f"2026-06-0{i}", "rain_mm": 2} for i in range(1, 8)],
            "source": {"status": "fresh"},
        }
    }
    with transaction(write=True) as db:
        inst = db.scalar(select(Installation))
        dev = Device(
            uid=inst.uid,
            signature=token_hex(),
            label="exercise",
            expires=plus(at, 86400),
        )
        db.add(dev)
        db.flush()
        inst.device = dev.id
        inst.token = token_hex()
        inst.routine = True
        inst.quiet = [7, 9]
        for _ in range(2):
            summaries(db, data, at)
        assert len(db.scalars(select(Notification)).all()) == 2
        sent = []

        def send(i, kind, ref):
            sent.append((i.uid, kind, ref))

        dispatch(db, at, send)
        assert not sent
        inst.quiet = []
        dispatch(db, plus(at, 310), send)
        assert {k for _, k, _ in sent} == {"daily_weather", "weekly_weather"} and len(
            sent
        ) == 2
        with pytest.raises(ValueError):
            queue(db, inst, "sos", "unsafe", at)
        queue(db, inst, "tank_check", "once", at)
        dev.revoked = True
        dispatch(db, plus(at, 320), send)
        assert len(sent) == 2
        assert (
            db.scalar(select(Delivery.state).where(Delivery.kind == "tank_check"))
            == "suppressed"
        )
