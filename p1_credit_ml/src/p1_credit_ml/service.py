"""Scoring API: one application in, its scorecard out (PD, band, cut-off, reasons).

uv run task p1-serve        then open http://127.0.0.1:8000/docs to try it in the browser

The model file path comes from P1_MODEL_PATH (default: the committed model). The API calls
the same score_applications as batch scoring.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field, model_validator

from p1_credit_ml.features.build import RAW_COLUMNS
from p1_credit_ml.scoring import load_model, score_applications

DEFAULT_MODEL = Path("p1_credit_ml/artifacts/model.joblib")


class Application(BaseModel):
    """The application fields the model uses, as named in the SBA 7(a) data."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "application_id": "demo-1",
                "loan_amount": 250000,
                "sba_guaranteed_amount": 187500,
                "jobs_supported": 6,
                "naics_code": "722511",
                "processing_method": "Preferred Lenders Program",
                "business_type": "CORPORATION",
                "business_age": "Existing or more than 2 years old",
                "franchise_code": None,
                "is_revolver": False,
                "has_collateral": True,
            }
        },
    )

    application_id: str | None = None
    loan_amount: float = Field(gt=0, description="Gross amount approved, USD")
    sba_guaranteed_amount: float = Field(ge=0, description="Amount the SBA guarantees, USD")
    jobs_supported: int = Field(ge=0)
    naics_code: str | None = Field(None, description="NAICS industry code, 2 to 6 digits")
    processing_method: str | None = Field(None, description="SBA processing method, as in SBA data")
    business_type: str | None = Field(None, description="CORPORATION, INDIVIDUAL or PARTNERSHIP")
    business_age: str | None = Field(None, description="SBA business age code, as in SBA data")
    franchise_code: str | None = Field(None, description="SBA franchise code; empty if none")
    is_revolver: bool = Field(description="Revolving line of credit, not a term loan")
    has_collateral: bool

    @model_validator(mode="after")
    def _guarantee_within_loan(self) -> Application:
        if self.sba_guaranteed_amount > self.loan_amount:
            raise ValueError("sba_guaranteed_amount cannot exceed loan_amount")
        return self


class Reason(BaseModel):
    feature: str
    text: str
    direction: str
    points_vs_average: float


class ScoreResult(BaseModel):
    application_id: str | None
    pd: float = Field(description="Probability of default within 36 months, calibrated")
    band: str
    cutoff: float = Field(description="Fast track when the PD is below this")
    score: float = Field(description="Scorecard points; more points mean lower risk")
    reasons: list[Reason]
    model_version: str
    config_hash: str
    scored_at: datetime


def to_raw(application: Application) -> pd.DataFrame:
    """One row with the raw SBA columns that features.build expects."""
    row = {
        "GrossApproval": application.loan_amount,
        "SBAGuaranteedApproval": application.sba_guaranteed_amount,
        "JobsSupported": application.jobs_supported,
        "NaicsCode": application.naics_code,
        "ProcessingMethod": application.processing_method,
        "BusinessType": application.business_type,
        "BusinessAge": application.business_age,
        "FranchiseCode": application.franchise_code or None,
        "RevolverStatus": application.is_revolver,
        "CollateralInd": application.has_collateral,
    }
    raw = pd.DataFrame([row])[RAW_COLUMNS]
    text = ["NaicsCode", "ProcessingMethod", "BusinessType", "BusinessAge", "FranchiseCode"]
    return raw.astype(dict.fromkeys(text, "object"))


def create_app(model: dict) -> FastAPI:
    app = FastAPI(
        title="SBA loan triage scorecard",
        description="Scores one small business loan application: PD, band and reasons.",
        version=model["version"],
    )

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "model_version": model["version"]}

    @app.post("/score")
    def score(application: Application) -> ScoreResult:
        scored = score_applications(to_raw(application), model).iloc[0]
        return ScoreResult(
            application_id=application.application_id,
            pd=round(float(scored["pd"]), 5),
            band=scored["band"],
            cutoff=round(model["cutoff"], 5),
            score=round(float(scored["score"]), 1),
            reasons=scored["reasons"],
            model_version=model["version"],
            config_hash=model["config_hash"],
            scored_at=datetime.now(UTC),
        )

    return app


def app_from_file() -> FastAPI:
    """App factory for uvicorn (--factory): loads the model named by P1_MODEL_PATH."""
    return create_app(load_model(Path(os.environ.get("P1_MODEL_PATH", DEFAULT_MODEL))))
