import json
import os
import time
import uuid
import boto3
from botocore.exceptions import ClientError

CONNECTIONS_TABLE = os.environ.get("CONNECTIONS_TABLE", "fooddelivery-connections")
TTL_SECONDS = int(os.environ.get("CONNECTION_TTL_SECONDS", "7200"))

dynamodb = boto3.resource("dynamodb")
connections_table = dynamodb.Table(CONNECTIONS_TABLE)


def log_json(level: str, message: str, **fields):
    record = {
        "level": level,
        "message": message,
        "ts": int(time.time()),
        **fields,
    }
    print(json.dumps(record, ensure_ascii=False))


def send_to_connection(domain_name: str, stage: str, connection_id: str, payload: dict):
    endpoint_url = f"https://{domain_name}/{stage}"
    mgmt = boto3.client("apigatewaymanagementapi", endpoint_url=endpoint_url)
    mgmt.post_to_connection(
        ConnectionId=connection_id,
        Data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
    )


def lambda_handler(event, context):
    request_ctx = event.get("requestContext", {})
    route_key = request_ctx.get("routeKey", "$default")
    connection_id = request_ctx.get("connectionId", "unknown")
    domain_name = request_ctx.get("domainName")
    stage = request_ctx.get("stage")
    query_params = event.get("queryStringParameters") or {}
    trace_id = query_params.get("traceId") or f"trace-{uuid.uuid4().hex[:12]}"

    log_json(
        "INFO",
        "Received WebSocket event",
        traceId=trace_id,
        routeKey=route_key,
        connectionId=connection_id,
    )

    if route_key == "$connect":
        now = int(time.time())
        item = {
            "connectionId": connection_id,
            "orderId": query_params.get("orderId", "UNSUBSCRIBED"),
            "role": query_params.get("role", "customer"),
            "userId": query_params.get("userId", "demo-user"),
            "connectedAt": now,
            "expiresAt": now + TTL_SECONDS,
        }
        connections_table.put_item(Item=item)
        log_json("INFO", "Saved connection to DynamoDB", traceId=trace_id, item=item)
        return {"statusCode": 200, "body": "Connected"}

    if route_key == "$disconnect":
        connections_table.delete_item(Key={"connectionId": connection_id})
        log_json("INFO", "Removed connection from DynamoDB", traceId=trace_id, connectionId=connection_id)
        return {"statusCode": 200, "body": "Disconnected"}

    # $default route (supports ping -> pong test)
    raw_body = event.get("body") or "{}"
    try:
        body = json.loads(raw_body)
    except json.JSONDecodeError:
        body = {"raw": raw_body}

    action = body.get("action") or body.get("message") or "echo"
    reply = {
        "type": "pong" if str(action).lower() == "ping" else "echo",
        "received": body,
        "connectionId": connection_id,
        "traceId": trace_id,
        "ts": int(time.time()),
    }

    if domain_name and stage and connection_id != "unknown":
        try:
            send_to_connection(domain_name, stage, connection_id, reply)
            log_json("INFO", "Pushed reply via @connections", traceId=trace_id, replyType=reply["type"])
        except ClientError as exc:
            log_json("ERROR", "Failed to post_to_connection", traceId=trace_id, error=str(exc))

    return {"statusCode": 200, "body": json.dumps(reply, ensure_ascii=False)}
