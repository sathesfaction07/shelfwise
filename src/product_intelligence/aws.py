"""AWS clients: real AWS, or the local Floci stand-in with dummy keys."""
import os

from product_intelligence import config


def client(service: str):
    if config.AI_MODE == "off":
        raise RuntimeError("AWS is switched off (AWS_MODE=off)")
    try:
        import boto3
        from botocore.config import Config
    except ImportError:
        raise RuntimeError('The AI needs one more package: pip install -e ".[aws]"') from None

    # Retries are off here: llm.py decides, so that every paid attempt is counted.
    settings = {"connect_timeout": 5, "read_timeout": config.AI_TIMEOUT_SECONDS,
                "retries": {"total_max_attempts": 1}}
    options = {"region_name": config.AWS_REGION, "config": Config(**settings)}
    endpoint = (os.environ.get("AWS_ENDPOINT_URL_" + service.upper().replace("-", "_"))
                or config.AWS_ENDPOINT_URL)
    if config.AI_MODE == "floci":
        endpoint = endpoint or "http://localhost:4566"
        # Never pick up real AWS keys from this computer when working locally.
        options.update(aws_access_key_id="test", aws_secret_access_key="test",
                       aws_session_token="test")
    if endpoint:
        options["endpoint_url"] = endpoint
    return boto3.client(service, **options)
