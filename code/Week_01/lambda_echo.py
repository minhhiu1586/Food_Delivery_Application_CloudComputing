import json
import os
import time
import boto3

TASKS_TABLE = os.environ.get("TASKS_TABLE", "fooddelivery-workflow-tasks")
dynamodb = boto3.resource("dynamodb")
tasks_table = dynamodb.Table(TASKS_TABLE)


def lambda_handler(event, context):
    now = int(time.time())
    order_id = event.get("orderId", "ORD-POC-001")
    task_token = event.get("taskToken")

    log_entry = {
        "level": "INFO",
        "message": "fooddelivery-echo-poc invoked",
        "orderId": order_id,
        "hasTaskToken": bool(task_token),
        "ts": now,
    }
    print(json.dumps(log_entry, ensure_ascii=False))

    # Nếu được gọi theo chế độ .waitForTaskToken thì lưu token vào DynamoDB
    if task_token:
        tasks_table.put_item(
            Item={
                "orderId": order_id,
                "expectedAction": event.get("expectedAction", "ACCEPT"),
                "taskToken": task_token,
                "status": "WAITING",
                "updatedAt": now,
            }
        )

    return {
        "orderId": order_id,
        "status": event.get("targetStatus", "PLACED"),
        "echoedAt": now,
        "hasTaskToken": bool(task_token),
    }
