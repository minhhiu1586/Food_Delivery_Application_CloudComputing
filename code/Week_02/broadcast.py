import json
import os
import time
import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

CONNECTIONS_TABLE = os.environ.get("CONNECTIONS_TABLE", "fooddelivery-connections")
WS_API_ENDPOINT = os.environ.get(
    "WS_API_ENDPOINT",
    "https://84pukm2ngk.execute-api.us-east-1.amazonaws.com/dev",
)
SNS_TOPIC_ARN = os.environ.get(
    "SNS_TOPIC_ARN",
    "arn:aws:sns:us-east-1:533267012003:fooddelivery-order-events",
)
ENABLE_SNS_NOTIFY = os.environ.get("ENABLE_SNS_NOTIFY", "true").lower() == "true"

dynamodb = boto3.resource("dynamodb")
connections_table = dynamodb.Table(CONNECTIONS_TABLE)
sns_client = boto3.client("sns")
mgmt_client = boto3.client("apigatewaymanagementapi", endpoint_url=WS_API_ENDPOINT)


def log_json(level: str, message: str, **fields):
    record = {
        "level": level,
        "service": "broadcast",
        "message": message,
        "ts": int(time.time()),
        **fields,
    }
    print(json.dumps(record, ensure_ascii=False))


def push_to_order_connections(payload: dict):
    order_id = payload["orderId"]
    trace_id = payload.get("traceId", "unknown")

    resp = connections_table.query(
        IndexName="ByOrderId",
        KeyConditionExpression=Key("orderId").eq(order_id),
    )
    items = resp.get("Items", [])
    data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    pushed = 0
    for conn in items:
        conn_id = conn["connectionId"]
        try:
            mgmt_client.post_to_connection(ConnectionId=conn_id, Data=data_bytes)
            pushed += 1
        except ClientError as exc:
            error_code = exc.response["Error"]["Code"]
            if error_code == "GoneException" or exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 410:
                connections_table.delete_item(Key={"connectionId": conn_id})
                log_json("INFO", "Deleted stale connection (410 Gone)", connectionId=conn_id, orderId=order_id, traceId=trace_id)
            else:
                log_json("ERROR", "Failed post_to_connection, triggering SQS retry", connectionId=conn_id, orderId=order_id, error=str(exc), traceId=trace_id)
                raise

    log_json("INFO", "Broadcasted order update", orderId=order_id, status=payload.get("status"), pushedCount=pushed, traceId=trace_id)


def lambda_handler(event, context):
    for record in event.get("Records", []):
        payload = json.loads(record["body"])
        push_to_order_connections(payload)

        if ENABLE_SNS_NOTIFY and SNS_TOPIC_ARN:
            subject = f"[FoodDelivery] Đơn {payload['orderId']} -> {payload['status']}"
            message = (
                f"Đơn hàng {payload['orderId']} vừa chuyển sang trạng thái {payload['status']} "
                f"(version {payload.get('version')}).\n"
                f"Tài xế: {payload.get('courierId') or 'Chưa gán'}\n"
                f"TraceId: {payload.get('traceId')}\n"
                f"Thời gian: {payload.get('updatedAt')}"
            )
            sns_client.publish(TopicArn=SNS_TOPIC_ARN, Subject=subject[:100], Message=message)

    return {"processed": len(event.get("Records", []))}
