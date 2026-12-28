"""Optional integration with Skald (Android player), all of it behind EDDA_SKALD=true.

api    — what Skald reads under /api/skald/*
facts  — the Wikipedia intro and the fun fact (from the AI) about each album, and their editing
What was saved stays in DATA_DIR while the module is off.
"""
from fastapi import APIRouter, Depends, HTTPException

from .. import config
from . import api, facts


def skald_on():
    if not config.SKALD:
        raise HTTPException(404, "the Skald integration is off (EDDA_SKALD)")


router = APIRouter(dependencies=[Depends(skald_on)])
router.include_router(api.router)
router.include_router(facts.router)
