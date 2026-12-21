"""Exercise records with no display names, contact details or free text."""

from sqlalchemy import Column, ForeignKey, Integer, String
from sqlalchemy.orm import DeclarativeBase

from .database import Private, now
from .schema_v1 import User, field


class Base(DeclarativeBase):
    pass


class Pair(Base):
    __tablename__ = "checkins"
    id = Column(Integer, primary_key=True)
    owner = Column(Integer, ForeignKey(User.id), nullable=False, index=True)
    guest = Column(Integer, ForeignKey(User.id), index=True)
    secret = Column(String, unique=True)
    expires = field(index=True)
    owner_status = Column(Private)
    guest_status = Column(Private)
    updated = field(String, now)


class Notice(Base):
    __tablename__ = "community_board"
    id = Column(Integer, primary_key=True)
    uid = Column(Integer, ForeignKey(User.id), nullable=False, index=True)
    region = field(index=True)
    kind = field()
    category = field()
    state = field(String, "pending")
    expires = field(index=True)
