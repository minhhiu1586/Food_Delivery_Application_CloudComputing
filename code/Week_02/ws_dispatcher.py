import json
import os
import time
import uuid
from decimal import Decimal
import boto3
from botocore.exceptions import ClientError

ORDERS_TABLE = os.environ.get("ORDERS_TABLE", "fooddelivery-orders")
CONNECTIONS_TABLE = os.environ.get("CONNECTIONS_TABLE", "fooddelivery-connections")
STATE_MACHINE_ARN = os.environ.get(
    "STATE_MACHINE_ARN",
    "arn:aws:states:us-east-1:533267012003:stateMachine:fooddelivery-order-workflow",
)
SUBMIT_LAMBDA_NAME = os.environ.get("SUBMIT_LAMBDA_NAME", "fooddelivery-submit-transition")
TTL_SECONDS = int(os.environ.get("CONNECTION_TTL_SECONDS", "7200"))

dynamodb = boto3.resource("dynamodb")
orders_table = dynamodb.Table(ORDERS_TABLE)
connections_table = dynamodb.Table(CONNECTIONS_TABLE)
sfn_client = boto3.client("stepfunctions")
lambda_client = boto3.client("lambda")


class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return int(obj) if obj % 1 == 0 else float(obj)
        return super().default(obj)


def log_json(level: str, message: str, **fields):
    record = {
        "level": level,
        "service": "ws_dispatcher",
        "message": message,
        "ts": int(time.time()),
        **fields,
    }
    print(json.dumps(record, ensure_ascii=False, cls=DecimalEncoder))


def send_to_connection(domain_name: str, stage: str, connection_id: str, payload: dict):
    if not domain_name or not stage or connection_id == "unknown":
        return
    endpoint_url = f"https://{domain_name}/{stage}"
    mgmt = boto3.client("apigatewaymanagementapi", endpoint_url=endpoint_url)
    try:
        mgmt.post_to_connection(
            ConnectionId=connection_id,
            Data=json.dumps(payload, ensure_ascii=False, cls=DecimalEncoder).encode("utf-8"),
        )
    except ClientError as exc:
        log_json("ERROR", "Failed to post_to_connection", connectionId=connection_id, error=str(exc))


def handle_connect(connection_id: str, query_params: dict, trace_id: str):
    now = int(time.time())
    role = query_params.get("role", "customer")
    if role not in ("customer", "courier"):
        role = "customer"

    item = {
        "connectionId": connection_id,
        "orderId": query_params.get("orderId", "UNSUBSCRIBED"),
        "role": role,
        "userId": query_params.get("userId", f"{role}-anon"),
        "connectedAt": now,
        "expiresAt": now + TTL_SECONDS,
    }
    connections_table.put_item(Item=item)
    log_json("INFO", "Saved WebSocket connection", traceId=trace_id, **item)
    return {"statusCode": 200, "body": "Connected"}


def handle_disconnect(connection_id: str, trace_id: str):
    connections_table.delete_item(Key={"connectionId": connection_id})
    log_json("INFO", "Removed WebSocket connection", traceId=trace_id, connectionId=connection_id)
    return {"statusCode": 200, "body": "Disconnected"}


def handle_create_order(conn_item: dict, body: dict, domain_name: str, stage: str, trace_id: str):
    connection_id = conn_item["connectionId"]
    if conn_item.get("role") != "customer":
        err = {"type": "error", "code": 403, "message": "Chỉ khách hàng (customer) mới được tạo đơn hàng.", "traceId": trace_id}
        send_to_connection(domain_name, stage, connection_id, err)
        return {"statusCode": 403, "body": json.dumps(err, ensure_ascii=False)}

    order_id = body.get("orderId") or f"ORD-{time.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    event_id = body.get("eventId") or f"evt-{uuid.uuid4().hex[:12]}"
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    items = body.get("items") or [{"name": "Cơm tấm sườn bì", "qty": 1}]
    customer_id = conn_item.get("userId", "C001")

    sfn_input = {
        "orderId": order_id,
        "customerId": customer_id,
        "items": items,
        "traceId": trace_id,
        "eventId": event_id,
        "version": 1,
    }
    exec_name = f"{order_id}-{uuid.uuid4().hex[:6]}"
    sfn_resp = sfn_client.start_execution(
        stateMachineArn=STATE_MACHINE_ARN,
        name=exec_name,
        input=json.dumps(sfn_input, ensure_ascii=False),
    )

    order_item = {
        "orderId": order_id,
        "customerId": customer_id,
        "courierId": None,
        "items": items,
        "status": "PLACED",
        "version": 1,
        "lastEventId": event_id,
        "executionArn": sfn_resp["executionArn"],
        "traceId": trace_id,
        "createdAt": now_iso,
        "updatedAt": now_iso,
    }
    orders_table.put_item(
        Item=order_item,
        ConditionExpression="attribute_not_exists(orderId)",
    )

    connections_table.update_item(
        Key={"connectionId": connection_id},
        UpdateExpression="SET orderId = :oid, expiresAt = :exp",
        ExpressionAttributeValues={":oid": order_id, ":exp": int(time.time()) + TTL_SECONDS},
    )

    reply = {
        "type": "orderCreated",
        "orderId": order_id,
        "status": "PLACED",
        "version": 1,
        "traceId": trace_id,
        "sentAt": int(time.time() * 1000),
    }
    send_to_connection(domain_name, stage, connection_id, reply)
    log_json("INFO", "Created order and started workflow", traceId=trace_id, orderId=order_id, executionArn=sfn_resp["executionArn"])
    return {"statusCode": 200, "body": json.dumps(reply, ensure_ascii=False)}


def handle_subscribe_order(conn_item: dict, body: dict, domain_name: str, stage: str, trace_id: str):
    connection_id = conn_item["connectionId"]
    order_id = body.get("orderId")
    if not order_id:
        err = {"type": "error", "code": 400, "message": "Thiếu orderId để theo dõi.", "traceId": trace_id}
        send_to_connection(domain_name, stage, connection_id, err)
        return {"statusCode": 400, "body": json.dumps(err, ensure_ascii=False)}

    connections_table.update_item(
        Key={"connectionId": connection_id},
        UpdateExpression="SET orderId = :oid, expiresAt = :exp",
        ExpressionAttributeValues={":oid": order_id, ":exp": int(time.time()) + TTL_SECONDS},
    )
    order_resp = orders_table.get_item(Key={"orderId": order_id})
    reply = {
        "type": "subscribed",
        "orderId": order_id,
        "order": order_resp.get("Item"),
        "traceId": trace_id,
        "ts": int(time.time()),
    }
    send_to_connection(domain_name, stage, connection_id, reply)
    log_json("INFO", "Subscribed connection to order", traceId=trace_id, orderId=order_id, connectionId=connection_id)
    return {"statusCode": 200, "body": json.dumps(reply, ensure_ascii=False, cls=DecimalEncoder)}


def handle_submit_transition(conn_item: dict, body: dict, domain_name: str, stage: str, trace_id: str):
    connection_id = conn_item["connectionId"]
    if conn_item.get("role") != "courier":
        err = {"type": "error", "code": 403, "message": "Chỉ tài xế (courier) mới được cập nhật trạng thái đơn.", "traceId": trace_id}
        send_to_connection(domain_name, stage, connection_id, err)
        log_json("WARN", "Unauthorized transition attempt", traceId=trace_id, role=conn_item.get("role"), connectionId=connection_id)
        return {"statusCode": 403, "body": json.dumps(err, ensure_ascii=False)}

    payload = {
        "orderId": body.get("orderId"),
        "targetStatus": body.get("targetStatus"),
        "expectedVersion": body.get("expectedVersion"),
        "eventId": body.get("eventId") or f"evt-{uuid.uuid4().hex[:12]}",
        "courierId": conn_item.get("userId"),
        "traceId": trace_id,
        "sentAt": body.get("sentAt") or int(time.time() * 1000),
    }

    resp = lambda_client.invoke(
        FunctionName=SUBMIT_LAMBDA_NAME,
        InvocationType="RequestResponse",
        Payload=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
    )
    result = json.loads(resp["Payload"].read().decode("utf-8"))
    status_code = result.get("statusCode", 200)
    if status_code >= 400:
        err_body = json.loads(result.get("body", "{}")) if isinstance(result.get("body"), str) else result
        send_to_connection(
            domain_name,
            stage,
            connection_id,
            {"type": "error", "code": status_code, "orderId": body.get("orderId"), **err_body},
        )
    else:
        ok_body = json.loads(result.get("body", "{}")) if isinstance(result.get("body"), str) else result
        send_to_connection(
            domain_name,
            stage,
            connection_id,
            {"type": "transitionAck", "code": status_code, **ok_body},
        )
    return {"statusCode": status_code, "body": result.get("body", "{}")}


def lambda_handler(event, context):
    request_ctx = event.get("requestContext", {})
    route_key = request_ctx.get("routeKey", "$default")
    connection_id = request_ctx.get("connectionId", "unknown")
    domain_name = request_ctx.get("domainName")
    stage = request_ctx.get("stage")
    query_params = event.get("queryStringParameters") or {}
    trace_id = query_params.get("traceId") or f"trace-{uuid.uuid4().hex[:12]}"

    if route_key == "$connect":
        return handle_connect(connection_id, query_params, trace_id)
    if route_key == "$disconnect":
        return handle_disconnect(connection_id, trace_id)

    raw_body = event.get("body") or "{}"
    try:
        body = json.loads(raw_body)
    except json.JSONDecodeError:
        body = {"action": "invalid"}

    trace_id = body.get("traceId") or trace_id
    action = body.get("action") or "ping"

    if action == "ping":
        reply = {
            "type": "pong",
            "connectionId": connection_id,
            "traceId": trace_id,
            "ts": int(time.time()),
        }
        send_to_connection(domain_name, stage, connection_id, reply)
        return {"statusCode": 200, "body": json.dumps(reply, ensure_ascii=False)}

    conn_resp = connections_table.get_item(Key={"connectionId": connection_id})
    conn_item = conn_resp.get("Item") or {
        "connectionId": connection_id,
        "role": query_params.get("role", "customer"),
        "userId": query_params.get("userId", "anon"),
    }

    if action == "createOrder":
        return handle_create_order(conn_item, body, domain_name, stage, trace_id)
    if action == "subscribeOrder":
        return handle_subscribe_order(conn_item, body, domain_name, stage, trace_id)
    if action == "submitTransition":
        return handle_submit_transition(conn_item, body, domain_name, stage, trace_id)

    err = {"type": "error", "code": 400, "message": f"Action không hợp lệ: {action}", "traceId": trace_id}
    send_to_connection(domain_name, stage, connection_id, err)
    return {"statusCode": 400, "body": json.dumps(err, ensure_ascii=False)}
