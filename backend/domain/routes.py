"""Assemble console routing, gesture interpretation and proof intake."""
from fastapi import APIRouter
from domain import allocation_routes,channel_routes,gesture_routes,transfer_routes,reconciliation_routes
router=APIRouter()
for section in (channel_routes,allocation_routes,gesture_routes,transfer_routes,reconciliation_routes):
    router.include_router(section.router)
