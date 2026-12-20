"""Encrypted references for short-lived cloud sessions. Never store the ID token."""

from sqlalchemy import Column, ForeignKey, Integer
from sqlalchemy.orm import DeclarativeBase

from .database import Private
from .schema_v2 import Device


class Base(DeclarativeBase):
    pass


class CloudSession(Base):
    __tablename__ = "cloud_sessions"
    device = Column(
        Integer, ForeignKey(Device.id, ondelete="CASCADE"), primary_key=True
    )
    subject = Column(Private, nullable=False)
    authenticated = Column(Integer, nullable=False)
