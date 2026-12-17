import json
import os
import time
import boto3
from botocore.exceptions import ClientError

ORDERS_TABLE = os.environ.get("ORDERS_TABLE", "fooddelivery-orders")
TASKS_TABLE = os.environ.get("TASKS_TABLE", "fooddelivery-workflow-tasks")

STATUS_TO_ACTION = {
    "ACCEPTED": "ACCEPT",
    "DELIVERING": "DELIVER",
    "COMPLETED": "COMPLETE",
}

dynamodb = boto3.resource("dynamodb")
orders_table = dynamodb.Table(ORDERS_TABLE)
tasks_table = dynamodb.Table(TASKS_TABLE)
sfn_client = boto3.client("stepfunctions")


def log_json(level: str, message: str, **fields):
    record = {
        "level": level,
        "service": "submit_transition",
        "message": message,
        "ts": int(time.time()),
        **fields,
    }
    print(json.dumps(record, ensure_ascii=False))


def response(status_code: int, body: dict):
    return {"statusCode": status_code, "body": json.dumps(body, ensure_ascii=False)}


def lambda_handler(event, context):
    order_id = event.get("orderId")
    target_status = event.get("targetStatus")
    expected_version = event.get("expectedVersion")
    event_id = event.get("eventId")
    courier_id = event.get("courierId")
    trace_id = event.get("traceId", "unknown")
    sent_at = event.get("sentAt") or int(time.time() * 1000)

    if not order_id or target_status not in STATUS_TO_ACTION:
        return response(400, {"message": "Thiếu orderId hoặc targetStatus không hợp lệ.", "traceId": trace_id})

    expected_action = STATUS_TO_ACTION[target_status]

    order_resp = orders_table.get_item(Key={"orderId": order_id})
    order = order_resp.get("Item")
    if not order:
        return response(404, {"message": f"Không tìm thấy đơn hàng {order_id}.", "traceId": trace_id})

    # Chống xử lý trùng lặp (Idempotency)
    if event_id and order.get("lastEventId") == event_id:
        log_json("INFO", "Idempotent event ignored", orderId=order_id, eventId=event_id, traceId=trace_id)
        return response(
            200,
            {
                "idempotent": True,
                "orderId": order_id,
                "status": order.get("status"),
                "version": int(order.get("version", 1)),
                "message": "Sự kiện đã được xử lý trước đó (idempotent).",
                "traceId": trace_id,
            },
        )

    # Kiểm tra đúng tài xế đã nhận đơn khi chuyển DELIVERING / COMPLETED
    if target_status in ("DELIVERING", "COMPLETED") and order.get("courierId") != courier_id:
        log_json(
            "WARN",
            "Courier ownership mismatch",
            orderId=order_id,
            assignedCourier=order.get("courierId"),
            requestCourier=courier_id,
            traceId=trace_id,
        )
        return response(403, {"message": "Đơn hàng này thuộc tài xế khác.", "traceId": trace_id})

    # Kiểm tra version sớm trước khi lấy taskToken
    current_version = int(order.get("version", 1))
    if expected_version is not None and current_version != int(expected_version):
        log_json(
            "WARN",
            "Version conflict detected",
            orderId=order_id,
            expectedVersion=expected_version,
            currentVersion=current_version,
            traceId=trace_id,
        )
        return response(
            409,
            {
                "message": f"Xung đột phiên bản: kỳ vọng {expected_version}, hiện tại là {current_version}.",
                "currentVersion": current_version,
                "currentStatus": order.get("status"),
                "traceId": trace_id,
            },
        )

    task_resp = tasks_table.get_item(Key={"orderId": order_id})
    task = task_resp.get("Item")
    if not task or task.get("status") != "WAITING" or task.get("expectedAction") != expected_action:
        return response(
            409,
            {
                "message": f"Đơn hàng chưa sẵn sàng cho thao tác {expected_action}.",
                "traceId": trace_id,
            },
        )

    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        tasks_table.update_item(
            Key={"orderId": order_id},
            UpdateExpression="SET #st = :consumed, updatedAt = :now",
            ConditionExpression="#st = :waiting AND expectedAction = :act",
            ExpressionAttributeNames={"#st": "status"},
            ExpressionAttributeValues={
                ":consumed": "CONSUMED",
                ":waiting": "WAITING",
                ":act": expected_action,
                ":now": now_iso,
            },
        )
    except ClientError as exc:
        if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return response(409, {"message": "Tác vụ đã được tài xế khác xử lý.", "traceId": trace_id})
        raise

    sfn_output = {
        "orderId": order_id,
        "targetStatus": target_status,
        "expectedVersion": current_version,
        "eventId": event_id,
        "courierId": courier_id,
        "traceId": trace_id,
        "sentAt": sent_at,
    }
    sfn_client.send_task_success(
        taskToken=task["taskToken"],
        output=json.dumps(sfn_output, ensure_ascii=False),
    )

    log_json(
        "INFO",
        "Sent SendTaskSuccess to Step Functions",
        orderId=order_id,
        targetStatus=target_status,
        courierId=courier_id,
        traceId=trace_id,
    )
    return response(
        200,
        {
            "orderId": order_id,
            "targetStatus": target_status,
            "message": "Đã gửi xác nhận chuyển trạng thái.",
            "traceId": trace_id,
        },
    )
