"""Private identity and device records. No plaintext challenge or session credentials."""

from sqlalchemy import Boolean, Column, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase

from .database import Private, now
from .schema_v1 import User, field


class Base(DeclarativeBase):
    pass


class Row(Base):
    __abstract__ = True
    id = Column(Integer, primary_key=True)
    created_at = field(String, now, index=True)


class Account(Row):
    __tablename__ = "accounts"
    uid = Column(Integer, ForeignKey(User.id), nullable=False, unique=True)
    email = field(Private)
    subject = Column(String, unique=True)
    password = Column(String)
    verified = field(Boolean, False)
    challenge = Column(String, unique=True)
    deadline = Column(String)
    purpose = Column(String)
    totp = Column(Private)
    enrolled = field(Boolean, False)
    last_step = field(Integer, 0)
    requested = Column(String)
    failures = field(Integer, 0)
    locked_until = Column(String)


class Device(Row):
    __tablename__ = "devices"
    uid = Column(Integer, ForeignKey(User.id), nullable=False, index=True)
    signature = field(unique=True)
    label = field(Private)
    expires = field(index=True)
    revoked = field(Boolean, False)
    refreshed = field(String, now)
    provider = field(String, "local")
