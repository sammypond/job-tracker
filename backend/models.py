from pydantic import BaseModel
from typing import Optional
from datetime import datetime


class JobListing(BaseModel):
    id: str
    title: str
    company: str
    location: str
    remote: bool
    salary: str
    posted: str
    source: str
    url: str
    stage: str
    salary_listed: bool

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat()}
