# Thiết kế kiến trúc, Schema DynamoDB và Phân quyền

## 1. Sơ đồ kiến trúc tổng quan (Mermaid)

```mermaid
flowchart LR
    subgraph Clients["Web Clients (Amazon S3 - SSE-S3)"]
        C["customer.html (Khách hàng)"]
        D["driver.html (Tài xế)"]
    end

    subgraph Edge["API Gateway WebSocket (us-east-1)"]
        WS["fooddelivery-ws ($connect / $disconnect / $default / @connections)"]
    end

    subgraph Compute["AWS Lambda (LabRole)"]
        DISP["ws_dispatcher (Xác thực & điều phối)"]
        PREP["prepare_task (Lưu TaskToken)"]
        SUB["submit_transition (Kiểm tra & SendTaskSuccess)"]
        COMM["commit_transition (Ghi trạng thái & version)"]
        BCAST["broadcast (Đẩy WebSocket & SNS)"]
    end

    subgraph Orchestration["AWS Step Functions (Standard)"]
        SFN["fooddelivery-order-workflow (PLACED -> ACCEPTED -> DELIVERING -> COMPLETED + Fallback)"]
    end

    subgraph Data["Amazon DynamoDB (On-Demand)"]
        T1[("fooddelivery-orders")]
        T2[("fooddelivery-connections (GSI: ByOrderId, TTL: expiresAt)")]
        T3[("fooddelivery-workflow-tasks")]
    end

    subgraph Resilience["Hàng đợi, Thông báo & Giám sát"]
        SQS["SQS: fooddelivery-ws-push-queue"]
        DLQ["DLQ: fooddelivery-ws-push-dlq (maxReceiveCount=3)"]
        SNS["SNS: fooddelivery-order-events"]
        CW["CloudWatch Dashboard + Alarms"]
    end

    C <--> WS
    D <--> WS
    WS --> DISP
    DISP <--> T1
    DISP <--> T2
    DISP --> SUB
    DISP --> SFN
    SFN --> PREP --> T3
    SUB <--> T3
    SUB --> SFN
    SFN --> COMM --> T1
    COMM --> SQS
    SQS --> BCAST
    SQS -. "Lỗi > 3 lần" .-> DLQ
    BCAST --> WS
    BCAST --> SNS
    CW --> SNS
```

## 2. Vòng đời đơn hàng (Step Functions Standard)

```mermaid
stateDiagram-v2
    [*] --> PLACED: Khách đặt đơn (StartExecution)
    PLACED --> ACCEPTED: Tài xế nhận đơn (SendTaskSuccess)
    PLACED --> CANCELLED_TIMEOUT: Quá thời gian chờ nhận đơn (Heartbeat/Timeout)
    ACCEPTED --> DELIVERING: Tài xế bắt đầu giao (SendTaskSuccess)
    DELIVERING --> COMPLETED: Tài xế xác nhận hoàn tất (SendTaskSuccess)

    PLACED --> FAILED: Lỗi hệ thống / Commit lỗi sau Retry (Catch)
    ACCEPTED --> FAILED: Lỗi hệ thống / Commit lỗi sau Retry (Catch)
    DELIVERING --> FAILED: Lỗi hệ thống / Commit lỗi sau Retry (Catch)

    COMPLETED --> [*]
    CANCELLED_TIMEOUT --> [*]
    FAILED --> [*]
```

## 3. Thiết kế 3 bảng Amazon DynamoDB (On-Demand)

Tất cả các bảng đều gắn tag `Project = FoodDeliveryRealtime` và `Owner = 24110211`.

### 3.1. Bảng `fooddelivery-orders`
Lưu trạng thái chuẩn hiện tại (*Single Source of Truth*) của từng đơn hàng.

* Partition Key: `orderId` (String, ví dụ `ORD-20261211-0001`)
* Các thuộc tính chính:
  * `customerId` (String): mã khách hàng đặt đơn
  * `courierId` (String | null): mã tài xế nhận đơn (gán khi chuyển sang `ACCEPTED`)
  * `items` (List): danh sách món ăn và số lượng
  * `status` (String): `PLACED` | `ACCEPTED` | `DELIVERING` | `COMPLETED` | `CANCELLED_TIMEOUT` | `FAILED`
  * `version` (Number): số phiên bản tăng dần (`1, 2, 3...`), dùng cho Conditional Write chống race condition
  * `lastEventId` (String): mã sự kiện gần nhất đã xử lý, dùng để chống xử lý trùng (idempotency)
  * `executionArn` (String): ARN của execution Step Functions tương ứng
  * `traceId` (String): mã truy vết end-to-end dùng cho structured logs
  * `createdAt`, `updatedAt` (String ISO-8601)

### 3.2. Bảng `fooddelivery-connections`
Lưu các kết nối WebSocket đang hoạt động để phục vụ đẩy cập nhật thời gian thực.

* Partition Key: `connectionId` (String)
* Global Secondary Index (GSI): `ByOrderId`
  * Partition Key: `orderId` (String)
  * Sort Key: `connectionId` (String)
  * Mục đích: truy vấn nhanh toàn bộ client đang theo dõi một đơn hàng cụ thể mà không cần `Scan` toàn bảng.
* Time-To-Live (TTL): bật trên thuộc tính `expiresAt` (Number, Unix epoch seconds, mặc định +2 giờ kể từ lúc kết nối) để tự động dọn kết nối chết.
* Các thuộc tính khác: `role` (`customer` | `courier`), `userId` (String), `connectedAt` (String ISO-8601).

### 3.3. Bảng `fooddelivery-workflow-tasks`
Lưu `taskToken` do Step Functions sinh ra ở bước `.waitForTaskToken` để Lambda callback đánh thức workflow.

* Partition Key: `orderId` (String)
* Các thuộc tính chính:
  * `expectedAction` (String): hành động đang chờ (`ACCEPT` | `DELIVER` | `COMPLETE`)
  * `taskToken` (String): token callback của Step Functions
  * `status` (String): `WAITING` | `CONSUMED` | `EXPIRED`
  * `version` (Number): khớp với `version` hiện tại của đơn hàng
  * `updatedAt` (String ISO-8601)

## 4. Cơ chế chống tranh chấp (`version`), chống trùng (`eventId`) và phân quyền

* **Chống Race Condition (`version`):** Khi 2 tài xế cùng bấm nhận 1 đơn hàng đang ở trạng thái `PLACED` (`version = 1`), Lambda thực hiện `UpdateItem` với `ConditionExpression = "#st = :placed AND #ver = :expectedVersion"`. Chỉ yêu cầu đến trước thành công và tăng `version = 2`; yêu cầu thứ hai nhận `ConditionalCheckFailedException` và trả về lỗi `409 Conflict`.
* **Chống trùng lặp (`eventId`):** Mỗi yêu cầu chuyển trạng thái từ client mang theo `eventId` (UUID). Nếu `eventId == order.lastEventId`, backend trả kết quả idempotent (không chạy lại transition).
* **Phân quyền `customer` vs `courier` (thực hiện ở Lambda backend):**
  * `customer`: chỉ được tạo đơn (`createOrder`), đăng ký theo dõi đơn của mình (`subscribeOrder`), và không được gửi lệnh nhận đơn/giao hàng/hoàn tất.
  * `courier`: được nhận đơn (`ACCEPT` khi đơn đang `PLACED`), chuyển đang giao (`DELIVER` khi là đúng `courierId` đã nhận) và hoàn tất (`COMPLETE`).
