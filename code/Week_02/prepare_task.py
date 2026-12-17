import json
import os
import time
import boto3

TASKS_TABLE = os.environ.get("TASKS_TABLE", "fooddelivery-workflow-tasks")

dynamodb = boto3.resource("dynamodb")
tasks_table = dynamodb.Table(TASKS_TABLE)


def log_json(level: str, message: str, **fields):
    record = {
        "level": level,
        "service": "prepare_task",
        "message": message,
        "ts": int(time.time()),
        **fields,
    }
    print(json.dumps(record, ensure_ascii=False))


def lambda_handler(event, context):
    order_id = event["orderId"]
    expected_action = event["expectedAction"]
    task_token = event["taskToken"]
    version = int(event.get("version", 1))
    trace_id = event.get("traceId", "unknown")
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    item = {
        "orderId": order_id,
        "expectedAction": expected_action,
        "taskToken": task_token,
        "status": "WAITING",
        "version": version,
        "traceId": trace_id,
        "updatedAt": now_iso,
    }
    tasks_table.put_item(Item=item)

    log_json(
        "INFO",
        "Saved Step Functions taskToken",
        orderId=order_id,
        expectedAction=expected_action,
        version=version,
        traceId=trace_id,
    )
    return {"saved": True, "orderId": order_id, "expectedAction": expected_action}
