import asyncio
import logging
import time
import uuid

from app.config import Settings
from app.exceptions import (
    ControlledValidationError,
    InventoryFailureError,
    PaymentTimeoutError,
)
from app.models import FailureSimulation, OrderRequest, OrderResult
from app.telemetry import set_span_attributes


class OrderService:
    def __init__(self, settings: Settings, logger: logging.Logger) -> None:
        self.settings = settings
        self.logger = logger

    async def process(self, order: OrderRequest, request_id: str) -> OrderResult:
        start = time.perf_counter()
        failure = order.simulate_failure
        set_span_attributes(**{"app.operation": "process_order", "app.failure_type": failure.value})
        self.logger.info(
            "Order processing started",
            extra={"event_name": "order_processing_started", "failure_type": failure.value},
        )
        if failure == FailureSimulation.payment_timeout:
            await asyncio.sleep(self.settings.simulated_payment_timeout_ms / 1000)
            self.logger.warning(
                "Payment timeout simulated",
                extra={"event_name": "payment_timeout_simulated", "failure_type": failure.value},
            )
            raise PaymentTimeoutError
        if failure == FailureSimulation.inventory_failure:
            self.logger.error(
                "Inventory failure simulated",
                extra={"event_name": "inventory_failure_simulated", "failure_type": failure.value},
            )
            raise InventoryFailureError
        if failure == FailureSimulation.validation_error:
            raise ControlledValidationError
        if failure == FailureSimulation.slow_request:
            self.logger.info(
                "Slow request simulated",
                extra={"event_name": "slow_request_simulated", "failure_type": failure.value},
            )
            await asyncio.sleep(self.settings.simulated_slow_request_ms / 1000)
        elapsed = round((time.perf_counter() - start) * 1000, 2)
        result = OrderResult(
            order_id=f"ord_{uuid.uuid4().hex[:16]}",
            request_id=request_id,
            simulation=failure,
            processing_time_ms=elapsed,
            message="Order accepted successfully.",
        )
        self.logger.info(
            "Order processing completed",
            extra={
                "event_name": "order_processing_completed",
                "failure_type": failure.value,
                "latency_ms": elapsed,
            },
        )
        return result
