import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict


class ConditionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code_text: str | None
    clinical_status: str | None
    onset_date: date | None
