import argparse
import asyncio
import json
import math
import os
import time
import uuid
import boto3
import websockets

REGION = "us-east-1"
DEFAULT_WS_URL = "wss://84pukm2ngk.execute-api.us-east-1.amazonaws.com/dev"
QUEUE_NAME = "fooddelivery-ws-push-queue"
DLQ_NAME = "fooddelivery-ws-push-dlq"
BROADCAST_FN = "fooddelivery-broadcast"


def percentile(sorted_vals, pct):
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(float(sorted_vals[int(k)]), 2)
    return round(float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)), 2)


def set_sns_notify(lam_client, enabled: bool):
    cfg = lam_client.get_function_configuration(FunctionName=BROADCAST_FN)
    env = cfg.get("Environment", {}).get("Variables", {})
    env["ENABLE_SNS_NOTIFY"] = "true" if enabled else "false"
    lam_client.update_function_configuration(
        FunctionName=BROADCAST_FN,
        Environment={"Variables": env},
    )
    for _ in range(20):
        c = lam_client.get_function_configuration(FunctionName=BROADCAST_FN)
        if c.get("LastUpdateStatus") != "InProgress":
            break
        time.sleep(1)


def get_dlq_depth(sqs_client, dlq_url: str) -> int:
    attrs = sqs_client.get_queue_attributes(
        QueueUrl=dlq_url, AttributeNames=["ApproximateNumberOfMessages"]
    )["Attributes"]
    return int(attrs.get("ApproximateNumberOfMessages", "0"))


async def open_client(ws_url: str, user_id: str, order_id: str):
    url = f"{ws_url}?role=customer&userId={user_id}&orderId={order_id}"
    try:
        ws = await websockets.connect(
            url,
            open_timeout=25,
            close_timeout=5,
            ping_interval=30,
            ping_timeout=20,
            max_queue=256,
            proxy=None,
        )
        return ws, order_id, None
    except Exception as exc:
        return None, order_id, str(exc)


async def listen_client(ws, expected_count: int, latencies: list, recv_counter: list, stop_event: asyncio.Event):
    received_here = 0
    try:
        while not stop_event.is_set():
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=1.0)
            except asyncio.TimeoutError:
                if received_here >= expected_count:
                    break
                continue
            now_ms = int(time.time() * 1000)
            try:
                data = json.loads(raw)
                if data.get("type") == "orderStatusUpdated":
                    received_here += 1
                    recv_counter[0] += 1
                    sent_at = data.get("sentAt")
                    if sent_at:
                        lat = max(0, now_ms - int(sent_at))
                        latencies.append(lat)
            except Exception:
                pass
    except Exception:
        pass


def publish_events_to_sqs(sqs_client, queue_url: str, order_ids: list, total_events: int):
    statuses = ["PLACED", "ACCEPTED", "DELIVERING", "COMPLETED"]
    batch = []
    sent = 0
    for idx in range(total_events):
        order_id = order_ids[idx % len(order_ids)]
        st = statuses[idx % len(statuses)]
        payload = {
            "type": "orderStatusUpdated",
            "orderId": order_id,
            "status": st,
            "version": (idx // len(order_ids)) + 1,
            "courierId": "D-LOADTEST",
            "eventId": f"lt-evt-{idx}-{uuid.uuid4().hex[:6]}",
            "traceId": f"lt-trace-{order_id}",
            "sentAt": int(time.time() * 1000),
            "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        batch.append({"Id": str(len(batch)), "MessageBody": json.dumps(payload)})
        if len(batch) == 10 or idx == total_events - 1:
            resp = sqs_client.send_message_batch(QueueUrl=queue_url, Entries=batch)
            sent += len(resp.get("Successful", []))
            batch = []
    return sent


async def run_tier(ws_url: str, sqs_client, queue_url: str, dlq_url: str, clients_target: int, total_events: int, num_orders: int, ramp_per_sec: int = 50):
    run_tag = uuid.uuid4().hex[:6].upper()
    order_ids = [f"ORD-LT-{run_tag}-{i:02d}" for i in range(num_orders)]
    print(f"\n=== TIER: {clients_target} concurrent clients | {total_events} order-status events | {num_orders} orders ===")

    # 1. Ramp up WebSocket connections
    t_conn_start = time.time()
    sockets = []
    conn_errors = 0
    batch_size = max(10, ramp_per_sec // 2)  # every 0.5s

    for start in range(0, clients_target, batch_size):
        end = min(clients_target, start + batch_size)
        tasks = [
            open_client(ws_url, f"LT-{run_tag}-{i:04d}", order_ids[i % num_orders])
            for i in range(start, end)
        ]
        results = await asyncio.gather(*tasks)
        for ws, oid, err in results:
            if ws is not None:
                sockets.append((ws, oid))
            else:
                conn_errors += 1
        if end < clients_target:
            await asyncio.sleep(0.5)

    conn_elapsed = round(time.time() - t_conn_start, 2)
    connected = len(sockets)
    print(f"Connected: {connected}/{clients_target} (errors={conn_errors}) in {conn_elapsed}s")

    # Small settle pause so DynamoDB GSI ByOrderId is fully consistent
    await asyncio.sleep(2.0)

    # 2. Start listeners
    latencies = []
    recv_counter = [0]
    stop_event = asyncio.Event()

    # Count how many connected clients per order
    clients_per_order = {}
    for _, oid in sockets:
        clients_per_order[oid] = clients_per_order.get(oid, 0) + 1

    events_per_order = {oid: 0 for oid in order_ids}
    for idx in range(total_events):
        oid = order_ids[idx % num_orders]
        events_per_order[oid] += 1

    expected_deliveries = sum(
        clients_per_order.get(oid, 0) * events_per_order[oid] for oid in order_ids
    )

    listeners = [
        asyncio.create_task(
            listen_client(ws, events_per_order[oid], latencies, recv_counter, stop_event)
        )
        for ws, oid in sockets
    ]

    # 3. Publish order-status events into SQS
    t_pub_start = time.time()
    events_sent = await asyncio.to_thread(
        publish_events_to_sqs, sqs_client, queue_url, order_ids, total_events
    )
    print(f"Published {events_sent}/{total_events} events to SQS. Waiting for WebSocket deliveries (expected={expected_deliveries})...")

    # Wait until all expected messages arrive or idle timeout
    max_wait = 60.0
    last_count = 0
    idle_since = time.time()
    while time.time() - t_pub_start < max_wait:
        await asyncio.sleep(0.5)
        cur = recv_counter[0]
        if cur >= expected_deliveries:
            break
        if cur != last_count:
            last_count = cur
            idle_since = time.time()
        elif time.time() - idle_since >= 8.0:
            break

    elapsed_delivery = max(0.01, time.time() - t_pub_start)
    stop_event.set()
    await asyncio.gather(*listeners, return_exceptions=True)

    # 4. Close all sockets cleanly
    await asyncio.gather(*(ws.close() for ws, _ in sockets), return_exceptions=True)

    dlq_depth = get_dlq_depth(sqs_client, dlq_url)
    latencies.sort()
    received = recv_counter[0]
    delivery_err_rate = round(
        max(0.0, (expected_deliveries - received) / expected_deliveries * 100.0), 2
    ) if expected_deliveries else 0.0
    conn_err_rate = round(conn_errors / clients_target * 100.0, 2)
    throughput = round(received / elapsed_delivery, 2)

    summary = {
        "clientsTarget": clients_target,
        "clientsConnected": connected,
        "connectionErrors": conn_errors,
        "connectionErrorRatePct": conn_err_rate,
        "connectDurationSec": conn_elapsed,
        "eventsPublished": events_sent,
        "expectedDeliveries": expected_deliveries,
        "receivedDeliveries": received,
        "deliveryErrorRatePct": delivery_err_rate,
        "deliveryDurationSec": round(elapsed_delivery, 2),
        "throughputMsgPerSec": throughput,
        "latencyMs": {
            "min": round(latencies[0], 2) if latencies else 0.0,
            "p50": percentile(latencies, 50),
            "p95": percentile(latencies, 95),
            "p99": percentile(latencies, 99),
            "max": round(latencies[-1], 2) if latencies else 0.0,
            "avg": round(sum(latencies) / len(latencies), 2) if latencies else 0.0,
        },
        "dlqMessagesAfterTier": dlq_depth,
    }

    print(
        f"RESULT [{clients_target} clients / {events_sent} events]: "
        f"delivered={received}/{expected_deliveries} ({delivery_err_rate}% err) | "
        f"throughput={throughput} msg/s | "
        f"p50={summary['latencyMs']['p50']}ms, p95={summary['latencyMs']['p95']}ms, "
        f"p99={summary['latencyMs']['p99']}ms, max={summary['latencyMs']['max']}ms | "
        f"DLQ={dlq_depth}"
    )
    return summary


async def main():
    parser = argparse.ArgumentParser(description="FoodDelivery WebSocket Load Test (Week 2)")
    parser.add_argument("--ws-url", default=DEFAULT_WS_URL)
    parser.add_argument("--output", default="samples/Week_02/load_test_results.json")
    args = parser.parse_args()

    session = boto3.Session(region_name=REGION)
    sqs_client = session.client("sqs")
    lam_client = session.client("lambda")

    queue_url = sqs_client.get_queue_url(QueueName=QUEUE_NAME)["QueueUrl"]
    dlq_url = sqs_client.get_queue_url(QueueName=DLQ_NAME)["QueueUrl"]

    print("Disabling SNS email notifications temporarily during load test...")
    set_sns_notify(lam_client, False)

    tiers = [
        (100, 200, 10),
        (300, 500, 25),
        (500, 1000, 50),
    ]

    results = []
    try:
        for clients_target, total_events, num_orders in tiers:
            res = await run_tier(
                args.ws_url, sqs_client, queue_url, dlq_url, clients_target, total_events, num_orders
            )
            results.append(res)
            await asyncio.sleep(3.0)
    finally:
        print("\nRe-enabling SNS email notifications on fooddelivery-broadcast...")
        set_sns_notify(lam_client, True)

    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "region": REGION,
        "wsEndpoint": args.ws_url,
        "tiers": results,
    }
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"\nSaved load test report to {args.output}")


if __name__ == "__main__":
    asyncio.run(main())
