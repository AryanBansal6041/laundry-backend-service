import uuid

from fastapi import HTTPException, status

from app.core.config import settings


def _get_s3_client():
    if not settings.AWS_S3_BUCKET or not settings.AWS_ACCESS_KEY_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="S3 not configured",
        )
    try:
        import boto3
    except ImportError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="boto3 not installed",
        )
    return boto3.client(
        "s3",
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.AWS_REGION,
    )


def generate_presigned_upload_url(challan_id: uuid.UUID, extension: str = "jpg") -> tuple[str, str]:
    client = _get_s3_client()
    s3_key = f"challans/{challan_id}/{uuid.uuid4().hex}.{extension}"
    url = client.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": settings.AWS_S3_BUCKET,
            "Key": s3_key,
            "ContentType": f"image/{extension}",
        },
        ExpiresIn=600,
    )
    return url, s3_key


def generate_presigned_download_url(s3_key: str) -> str:
    client = _get_s3_client()
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.AWS_S3_BUCKET, "Key": s3_key},
        ExpiresIn=3600,
    )
