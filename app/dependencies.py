from typing import cast

from fastapi import Request

from app.services.incident_summarizer import IncidentSummarizer
from app.services.order_service import OrderService


def get_order_service(request: Request) -> OrderService:
    return cast(OrderService, request.app.state.order_service)


def get_summarizer(request: Request) -> IncidentSummarizer:
    return cast(IncidentSummarizer, request.app.state.summarizer)
