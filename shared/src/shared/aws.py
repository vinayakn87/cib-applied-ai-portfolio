"""The one place that turns settings into an AWS session."""

from __future__ import annotations

import boto3

from shared.config import Settings


def boto3_session(settings: Settings) -> boto3.Session:
    """Session for AWS_PROFILE and AWS_REGION; anything unset falls back to the AWS defaults."""
    return boto3.Session(profile_name=settings.aws_profile, region_name=settings.aws_region)
