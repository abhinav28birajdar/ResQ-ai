"""Public endpoints for local weather, observations, and attributed guidance."""

from typing import Literal

from fastapi import APIRouter, Query

from services.regions import Region

from .guidance import contacts, facilities, retrieve

router = APIRouter(tags=["public"])
Language = Literal["en", "hi", "mr"]


@router.get("/guidance")
def guidance(language: Language = "en", q: str = Query("", max_length=240)):
    return retrieve(language, q)


@router.get("/contacts")
def directory(region: Region = "Pune", language: Language = "en"):
    return contacts(language)


@router.get("/facilities")
def hospitals(region: Region = "Pune"):
    return facilities(region)


@router.get("/live")
async def live(region: Region = "Pune", language: Language = "en"):
    from .feeds import latest

    return await latest(region, language)
