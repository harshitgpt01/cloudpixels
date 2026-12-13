"""API Gateway HTTP API v2 Lambda entry point."""
import base64
import binascii
import json
import os

import boto3

from worker.jobs import Jobs
from .service import ApiError, Service


def response(status, body):
    return {"statusCode": status, "headers": {"content-type": "application/json", "cache-control": "no-store"}, "body": json.dumps(body, default=int)}


def dispatch(event, service):
    try:
        owner = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {}).get("sub")
        if not isinstance(owner, str) or not owner:
            raise ApiError(401, "Authentication required")
        route = event.get("routeKey")
        if route == "POST /jobs":
            body = event.get("body") or ""
            if event.get("isBase64Encoded"):
                body = base64.b64decode(body, validate=True).decode("utf-8")
            return response(201, service.create(owner, json.loads(body)))
        if route == "GET /jobs":
            return response(200, service.list_jobs(owner, (event.get("queryStringParameters") or {}).get("cursor")))
        job_id = (event.get("pathParameters") or {}).get("id", "")
        if route == "GET /jobs/{id}":
            return response(200, service.status(owner, job_id))
        if route == "GET /jobs/{id}/download":
            query = event.get("queryStringParameters") or {}
            return response(200, service.download(owner, job_id, query.get("variant", "thumbnail"), query.get("disposition", "inline")))
        raise ApiError(404, "Route not found")
    except ApiError as exc:
        return response(exc.status, {"error": exc.message})
    except (ValueError, TypeError, UnicodeDecodeError, binascii.Error):
        return response(400, {"error": "Invalid request"})


def handler(event, context):
    service = Service(Jobs(boto3.client("dynamodb"), os.environ["JOBS_TABLE"]), boto3.client("s3"),
                      os.environ["INPUT_BUCKET"], os.environ["OUTPUT_BUCKET"])
    return dispatch(event, service)
