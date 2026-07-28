class ServiceError(Exception):
    status_code = 500
    problem_type = "service-error"
    title = "Service error"
    detail = "The service could not complete the request."


class PaymentTimeoutError(ServiceError):
    status_code = 504
    problem_type = "payment-timeout"
    title = "Payment dependency timeout"
    detail = "The simulated payment dependency exceeded its timeout."


class InventoryFailureError(ServiceError):
    status_code = 503
    problem_type = "inventory-failure"
    title = "Inventory dependency unavailable"
    detail = "The simulated inventory dependency is unavailable."


class ControlledValidationError(ServiceError):
    status_code = 422
    problem_type = "controlled-validation"
    title = "Order validation failed"
    detail = "The simulated business validation rejected the order."
