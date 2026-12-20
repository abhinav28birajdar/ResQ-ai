"""Delivery ledger, saved plans and private conversations."""

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase

from .database import Private, now
from .schema_v1 import Organization, User, field
from .schema_v2 import Device


class Base(DeclarativeBase):
    pass


class Row(Base):
    __abstract__ = True
    id = Column(Integer, primary_key=True)
    created_at = field(String, now, index=True)


def ref(model, optional=False):
    return Column(Integer, ForeignKey(model.id), index=True, nullable=optional)


class Subscription(Row):
    __tablename__ = "subscriptions"
    uid = ref(User)
    tag = field()
    region = field(index=True)
    point = Column(Private)
    expires = Column(String, index=True)
    __table_args__ = (UniqueConstraint("uid", "tag"),)


class Installation(Row):
    __tablename__ = "installations"
    uid = ref(User)
    device = ref(Device, True)
    handle = field(unique=True)
    token = Column(Private)
    active = field(Boolean, True)
    routine = field(Boolean, False)
    quiet = field(JSON, list)
    language = field(String, "en")


class Bulletin(Row):
    __tablename__ = "regional_bulletins"
    event = field(index=True)
    revision = field(Integer)
    region = field(index=True)
    org = ref(Organization, True)
    message = field(Private)
    polygon = Column(JSON)
    issued = field()
    received = field()
    onset = Column(String)
    expires = field(index=True)
    cancelled = field(Boolean, False)
    current = field(Boolean, True, index=True)
    original = Column(Private)
    __table_args__ = (UniqueConstraint("event", "revision"),)


class Delivery(Row):
    __tablename__ = "deliveries"
    bulletin = ref(Bulletin, True)
    installation = ref(Installation)
    uid = ref(User)
    kind = field()
    channel = field()
    identity = field(unique=True)
    due = field(index=True)
    expiry = field()
    state = field(String, "queued", index=True)
    reasons = field(JSON, list)
    attempts = field(Integer, 0)
    attempted = Column(String)
    received = Column(String)
    opened = Column(String)
    acknowledged = Column(String)
    __table_args__ = (Index("ix_delivery_claim", "state", "due"),)


class Plan(Row):
    __tablename__ = "water_plans"
    uid = ref(User)
    details = field(Private)
    reminder = Column(String, index=True)


class Thread(Row):
    __tablename__ = "district_threads"
    uid = ref(User)
    region = field(index=True)
    category = field()
    status = field()
    assigned = ref(User, True)
    acknowledged = Column(String)
    escalated = field(Boolean, False)


class Post(Row):
    __tablename__ = "district_posts"
    thread = ref(Thread)
    uid = ref(User)
    body = field(Private)
    language = field()
    read = field(Boolean, False)
