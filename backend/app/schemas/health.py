from pydantic import BaseModel


class HealthCheckResponse(BaseModel):
    status: str = "ok"
    service: str = "HireFlow Backend API"
    environment: str
    version: str = "0.1.0"
