import json
import os
import time
import boto3
from botocore.exceptions import ClientError

ORDERS_TABLE = os.environ.get("ORDERS_TABLE", "fooddelivery-orders")
WS_QUEUE_URL = os.environ.get("WS_QUEUE_URL", "")

PREVIOUS_STATUS = {
    "ACCEPTED": "PLACED",
    "DELIVERING": "ACCEPTED",
    "COMPLETED": "DELIVERING",
}

dynamodb = boto3.resource("dynamodb")
orders_table = dynamodb.Table(ORDERS_TABLE)
sqs_client = boto3.client("sqs")


def log_json(level: str, message: str, **fields):
    record = {
        "level": level,
        "service": "commit_transition",
        "message": message,
        "ts": int(time.time()),
        **fields,
    }
    print(json.dumps(record, ensure_ascii=False))


def lambda_handler(event, context):
    order_id = event["orderId"]
    target_status = event["targetStatus"]
    trace_id = event.get("traceId", "unknown")
    event_id = event.get("eventId", f"sfn-{int(time.time())}")
    courier_id = event.get("courierId")
    sent_at = event.get("sentAt") or int(time.time() * 1000)
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    if target_status in ("CANCELLED_TIMEOUT", "FAILED"):
        resp = orders_table.update_item(
            Key={"orderId": order_id},
            UpdateExpression="SET #st = :to_st, #ver = #ver + :inc, lastEventId = :eid, updatedAt = :now",
            ExpressionAttributeNames={"#st": "status", "#ver": "version"},
            ExpressionAttributeValues={
                ":to_st": target_status,
                ":inc": 1,
                ":eid": event_id,
                ":now": now_iso,
            },
            ReturnValues="ALL_NEW",
        )
        new_version = int(resp["Attributes"]["version"])
    else:
        expected_from = PREVIOUS_STATUS[target_status]
        expected_version = int(event["expectedVersion"])

        update_expr = "SET #st = :to_st, #ver = #ver + :inc, lastEventId = :eid, updatedAt = :now"
        expr_values = {
            ":to_st": target_status,
            ":from_st": expected_from,
            ":expected_ver": expected_version,
            ":inc": 1,
            ":eid": event_id,
            ":now": now_iso,
        }
        if target_status == "ACCEPTED" and courier_id:
            update_expr += ", courierId = :cid"
            expr_values[":cid"] = courier_id

        try:
            resp = orders_table.update_item(
                Key={"orderId": order_id},
                UpdateExpression=update_expr,
                ConditionExpression="#st = :from_st AND #ver = :expected_ver",
                ExpressionAttributeNames={"#st": "status", "#ver": "version"},
                ExpressionAttributeValues=expr_values,
                ReturnValues="ALL_NEW",
            )
            new_version = int(resp["Attributes"]["version"])
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                log_json(
                    "ERROR",
                    "ConditionalCheckFailedException during commit",
                    orderId=order_id,
                    targetStatus=target_status,
                    expectedVersion=expected_version,
                    traceId=trace_id,
                )
                raise RuntimeError(f"409 Conflict: Không thể chuyển {order_id} sang {target_status}") from exc
            raise

    ws_payload = {
        "type": "orderStatusUpdated",
        "orderId": order_id,
        "status": target_status,
        "version": new_version,
        "courierId": resp["Attributes"].get("courierId"),
        "eventId": event_id,
        "traceId": trace_id,
        "sentAt": sent_at,
        "updatedAt": now_iso,
    }

    if WS_QUEUE_URL:
        sqs_client.send_message(
            QueueUrl=WS_QUEUE_URL,
            MessageBody=json.dumps(ws_payload, ensure_ascii=False),
        )

    log_json(
        "INFO",
        "Committed transition and enqueued WebSocket push",
        orderId=order_id,
        status=target_status,
        version=new_version,
        traceId=trace_id,
    )
    return ws_payload
