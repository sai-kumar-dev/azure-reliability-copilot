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
from app.telemetry_store import SessionTelemetryStore


class OrderService:
    def __init__(
        self, settings: Settings, logger: logging.Logger, store: SessionTelemetryStore | None = None
    ) -> None:
        self.settings = settings
        self.logger = logger
        self.store = store

    async def process(self, order: OrderRequest, request_id: str) -> OrderResult:
        start = time.perf_counter()
        failure = order.simulate_failure

        def event(name: str, message: str) -> None:
            if self.store:
                self.store.record(name, request_id, message, failure_type=failure.value)

        event("order_processing_started", "Order processing started")
        set_span_attributes(**{"app.operation": "process_order", "app.failure_type": failure.value})
        self.logger.info(
            "Order processing started",
            extra={"event_name": "order_processing_started", "failure_type": failure.value},
        )
        if failure == FailureSimulation.payment_timeout:
            event("payment_timeout_simulated", "Payment timeout simulated")
            await asyncio.sleep(self.settings.simulated_payment_timeout_ms / 1000)
            self.logger.warning(
                "Payment timeout simulated",
                extra={"event_name": "payment_timeout_simulated", "failure_type": failure.value},
            )
            raise PaymentTimeoutError
        if failure == FailureSimulation.inventory_failure:
            event("inventory_failure_simulated", "Inventory failure simulated")
            self.logger.error(
                "Inventory failure simulated",
                extra={"event_name": "inventory_failure_simulated", "failure_type": failure.value},
            )
            raise InventoryFailureError
        if failure == FailureSimulation.validation_error:
            event("validation_error_simulated", "Validation error simulated")
            raise ControlledValidationError
        if failure == FailureSimulation.slow_request:
            event("slow_request_simulated", "Slow request simulated")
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
        event("order_processing_completed", "Order processing completed")
        return result
