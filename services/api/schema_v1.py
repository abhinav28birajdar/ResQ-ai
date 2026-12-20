"""Initial schema. Changes after first release require a new revision."""

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase

from .database import Private, now


class Base(DeclarativeBase):
    pass


def fk(to, optional=False):
    return Column(Integer, ForeignKey(to + ".id"), nullable=optional, index=True)


def field(kind=String, default=None, **kw):
    return Column(kind, nullable=False, default=default, **kw)


class Record(Base):
    __abstract__ = True
    id = Column(Integer, primary_key=True)
    created_at = field(String, now, index=True)


class Jurisdiction(Base):
    __tablename__ = "jurisdictions"
    name = Column(String, primary_key=True)


class Role(Base):
    __tablename__ = "roles"
    name = Column(String, primary_key=True)


class Regional(Record):
    __abstract__ = True
    region = Column(
        String, ForeignKey("jurisdictions.name"), nullable=False, index=True
    )


class Organization(Regional):
    __tablename__ = "organizations"
    name = field(unique=True)


class User(Regional):
    __tablename__ = "users"
    role = Column(String, ForeignKey("roles.name"), nullable=False, index=True)
    org_id = fk("organizations", True)
    address_key = field(unique=True)
    name = field(Private)
    language = field(String, "en")
    consent = field(Boolean, False)
    notifications = field(Boolean, False)
    bookmarks = field(JSON, list)
    approved = field(Boolean, False)
    demo = field(Boolean, False)
    deleted = field(Boolean, False)
    __table_args__ = (CheckConstraint("role!='ngo' OR org_id IS NOT NULL"),)


class Consent(Record):
    __tablename__ = "consents"
    uid = fk("users")
    granted = field(Boolean)
    purpose = field(String, "feedback")


class Mutation(Record):
    __tablename__ = "mutations"
    uid = fk("users")
    nonce = field()
    fingerprint = field()
    result = field(Private)
    __table_args__ = (UniqueConstraint("uid", "nonce"),)


class Event(Regional):
    __tablename__ = "events"
    hazard = field()
    label = field()
    drill = field(Boolean, True)
    __table_args__ = (UniqueConstraint("hazard", "region", "label"),)


class Report(Regional):
    __tablename__ = "reports"
    uid = fk("users")
    event_id = fk("events")
    client_id = field()
    hazard = field()
    description = field(Private)
    location = field(Private, "")
    lat = Column(Float)
    lng = Column(Float)
    accuracy = Column(Float)
    captured_at = Column(String)
    people = Column(Integer)
    needs = field(JSON, list)
    receipt = field(String, "received")
    review = field(String, "pending")
    status = field(String, "received", index=True)
    priority = Column(String)
    version = field(Integer, 1)
    updated_at = field(String, now)
    responder_id = fk("users", True)
    linked_id = fk("reports", True)
    analysis = Column(Private)
    withdrawn = field(Boolean, False)
    __table_args__ = (
        UniqueConstraint("uid", "client_id"),
        CheckConstraint("people IS NULL OR people>=0"),
        CheckConstraint(
            "(lat IS NULL AND lng IS NULL) OR (lat IS NOT NULL AND lng IS NOT NULL AND lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180)"
        ),
        CheckConstraint("linked_id IS NULL OR linked_id!=id"),
        Index("ix_reports_geo", "region", "lat", "lng"),
        Index("ix_reports_queue", "region", "status", "updated_at"),
    )


class Incident(Record):
    __tablename__ = "incidents"
    report_id = fk("reports")
    state = field()
    __table_args__ = (UniqueConstraint("report_id"),)


class Assignment(Record):
    __tablename__ = "assignments"
    incident_id = fk("incidents")
    responder_id = fk("users")
    dispatcher_id = fk("users")
    state = field()
    updated_at = field(String, now)


class Review(Record):
    __tablename__ = "reviews"
    report_id = fk("reports")
    actor_id = fk("users")
    role = field()
    action = field()
    note = field(Private, "")
    version = field(Integer)
    snapshot = field(Private)
    __table_args__ = (UniqueConstraint("report_id", "version"),)


class Evidence(Record):
    __tablename__ = "evidence"
    report_id = fk("reports")
    actor_id = fk("users")
    digest = field()
    type = field()
    expires_at = field(index=True)
    analysis = Column(Private)
    __table_args__ = (UniqueConstraint("report_id", "digest"),)


class Media(Record):
    __tablename__ = "media"
    evidence_id = fk("evidence")
    content = field(LargeBinary)
    __table_args__ = (UniqueConstraint("evidence_id"),)


class Shelter(Regional):
    __tablename__ = "shelters"
    name = field()
    location = field()
    lat = field(Float)
    lng = field(Float)
    capacity = Column(Integer)
    verified = field(Boolean, False)
    updated_at = field(String, now)
    __table_args__ = (
        UniqueConstraint("region", "name"),
        CheckConstraint("capacity IS NULL OR capacity>=0"),
    )


class Stock(Record):
    __tablename__ = "stock"
    org_id = fk("organizations")
    item = field()
    quantity = field(Integer, 0)
    committed = field(Integer, 0)
    travel_minutes = field(Integer, 0)
    capacity = Column(Integer)
    compatible_with = field(JSON, list)
    __table_args__ = (
        UniqueConstraint("org_id", "item"),
        CheckConstraint("quantity>=committed AND committed>=0"),
    )


class SupplyRequest(Regional):
    __tablename__ = "requests"
    org_id = fk("organizations")
    report_id = fk("reports", True)
    actor_id = fk("users")
    item = field()
    quantity = field(Integer)
    status = field()
    accessible = field(Boolean, False)
    committed = field(Integer, 0)
    delivered = field(Integer, 0)
    max_minutes = field(Integer, 1440)
    capacity = Column(Integer)
    __table_args__ = (
        CheckConstraint(
            "quantity>0 AND committed>=0 AND delivered>=0 AND quantity>=committed+delivered"
        ),
    )


class Reservation(Record):
    __tablename__ = "reservations"
    request_id = fk("requests")
    stock_id = fk("stock")
    actor_id = fk("users")
    quantity = field(Integer)
    status = field()
    __table_args__ = (CheckConstraint("quantity>0"),)


class Allocation(Record):
    __tablename__ = "allocations"
    reservation_id = fk("reservations")
    quantity = field(Integer)
    actor_id = fk("users")
    __table_args__ = (CheckConstraint("quantity>0"), UniqueConstraint("reservation_id"))


class Movement(Record):
    __tablename__ = "movements"
    stock_id = fk("stock")
    actor_id = fk("users")
    action = field()
    delta = field(Integer)
    committed_delta = field(Integer)
    note = field(Private, "")


class Alert(Regional):
    __tablename__ = "alerts"
    title = field()
    message = field(Text)
    translations = field(JSON, dict)
    hazard = field()
    expires_at = field(index=True)
    actor_id = fk("users")
    status = field(String, "draft")
    version = field(Integer, 1)
    updated_at = field(String, now)


class AlertRevision(Record):
    __tablename__ = "alert_revisions"
    alert_id = fk("alerts")
    actor_id = fk("users")
    snapshot = field(JSON)
    action = field()


class Notification(Record):
    __tablename__ = "notifications"
    uid = fk("users")
    message = field()
    read = field(Boolean, False)
    report_id = fk("reports", True)
    alert_id = fk("alerts", True)


class Audit(Record):
    __tablename__ = "audit"
    actor_id = fk("users", True)
    role = field()
    action = field()
    target = field()
    changes = field(JSON, dict)
    region = Column(String, index=True)


class Feedback(Record):
    __tablename__ = "feedback"
    actor_id = fk("users")
    kind = field()
    message = field(Private)
    status = field(String, "pending")
    consent = field(Boolean, False)


class Job(Record):
    __tablename__ = "jobs"
    kind = field()
    token = field(unique=True)
    payload = field(JSON)
    status = field(String, "pending")
    version = field(Integer, 1)
    attempts = field(Integer, 0)
    error = Column(String)
    due_at = field(String, now)
    updated_at = field(String, now)
    depends_on = fk("jobs", True)
    output = Column(Private)
    __table_args__ = (Index("ix_jobs_pending", "status", "due_at"),)


class Source(Record):
    __tablename__ = "sources"
    name = field(unique=True)
    status = field()
    updated_at = field(String, now)


class Observation(Record):
    __tablename__ = "observations"
    source_id = fk("sources")
    event_id = fk("events")
    observed_at = field()
    metadata_json = field(JSON)


class ModelVersion(Record):
    __tablename__ = "model_versions"
    hazard = field()
    name = field()
    checksum = field(unique=True)
    validated = field(Boolean, False)


class Experiment(Record):
    __tablename__ = "experiments"
    model_id = fk("model_versions")
    manifest = field(JSON)


class Prediction(Record):
    __tablename__ = "predictions"
    experiment_id = fk("experiments")
    observation_id = fk("observations")
    result = field(JSON)
