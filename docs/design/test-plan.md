# Kế hoạch kiểm thử và đo tải (Test Plan)

## 1. Giao thức lệnh WebSocket

Endpoint dạng `wss://<api-id>.execute-api.us-east-1.amazonaws.com/dev?role=<customer|courier>&userId=<id>&orderId=<optional>`

| Lệnh (`action`) | Vai trò được phép | Payload mẫu | Phản hồi kỳ vọng |
| :--- | :--- | :--- | :--- |
| `ping` | `customer`, `courier` | `{"action":"ping"}` | `{"type":"pong","ts":"..."}` |
| `createOrder` | `customer` | `{"action":"createOrder","items":[...],"eventId":"..."}` | Tạo item `PLACED` (`version=1`), start Step Functions, trả `orderId` |
| `subscribeOrder` | `customer`, `courier` | `{"action":"subscribeOrder","orderId":"ORD-001"}` | Gắn `orderId` vào `fooddelivery-connections` (GSI `ByOrderId`) |
| `submitTransition` | `courier` | `{"action":"submitTransition","orderId":"ORD-001","targetStatus":"ACCEPTED","expectedVersion":1,"eventId":"..."}` | Gửi `SendTaskSuccess`, cập nhật DynamoDB, đẩy qua SQS -> WebSocket + SNS |

## 2. Ma trận kiểm thử chức năng và khả năng chịu lỗi

| Mã TC | Nhóm kiểm thử | Kịch bản kiểm thử | Kết quả kỳ vọng |
| :---: | :--- | :--- | :--- |
| TC-01 | Nền tảng (Tuần 1) | Kết nối WebSocket `$connect` -> gửi `ping` -> `$disconnect` | Lưu và xóa `connectionId` trong `fooddelivery-connections`; nhận `pong` |
| TC-02 | Workflow PoC (Tuần 1) | Chạy 3 kịch bản ASL: `Pass`, `Invoke Lambda`, `.waitForTaskToken` + fallback | Cả 3 execution chạy đúng nhánh, timeout rơi vào `CANCELLED_TIMEOUT` |
| TC-03 | E2E (Tuần 2-3) | Chạy đủ vòng đời `PLACED -> ACCEPTED -> DELIVERING -> COMPLETED` | Trạng thái khớp trên DynamoDB, khách nhận push realtime và email SNS |
| TC-04 | Race Condition (Tuần 2) | 2 tài xế (`D001`, `D002`) gửi `ACCEPT` đồng thời cùng `expectedVersion=1` | Đúng 1 tài xế thắng (`200`), tài xế còn lại nhận `409 Conflict` |
| TC-05 | Idempotency (Tuần 2) | Gửi lặp lại cùng `eventId` 2 lần | Không cập nhật trùng, không sinh lỗi workflow |
| TC-06 | Phân quyền (Tuần 2) | `customer` gửi lệnh `ACCEPTED` hoặc `courier` khác cập nhật đơn không phải của mình | Lambda từ chối (`403 Forbidden`) |
| TC-07 | Resilience SQS/DLQ (Tuần 3) | Giả lập lỗi đẩy WebSocket (`GoneException` hoặc lỗi mạng) quá 3 lần | Message tự retry trên SQS rồi chuyển vào `fooddelivery-ws-push-dlq`, kích hoạt CloudWatch Alarm |
| TC-08 | Observability (Tuần 3) | Truy vết 1 đơn hàng duy nhất theo `orderId` / `traceId` trên CloudWatch Logs | Thấy trọn chuỗi JSON logs từ `ws_dispatcher` -> `Step Functions` -> `commit_transition` -> `broadcast` |

## 3. Kế hoạch Load Test (Yêu cầu nâng cao Đợt 2 - Thực hiện ở Tuần 4)

* **Mục tiêu bắt buộc:** Tối thiểu **500 khách hàng kết nối WebSocket đồng thời** (`>= 500 concurrent connected customers`) và **tối thiểu 1.000 sự kiện cập nhật trạng thái đơn hàng** (`>= 1,000 order-status events`).
* **Công cụ dự kiến:** Script Python bất đồng bộ (`asyncio` + `websockets`) chạy từ máy local hoặc EC2 `t3.small` tạm thời trong `us-east-1` (xóa ngay sau khi đo xong).
* **Kịch bản đo:**
  1. Mở dần 500 kết nối WebSocket (`ramp-up` 50 kết nối/giây để tránh nghẽn đột ngột) và đăng ký theo dõi nhóm đơn hàng test.
  2. Bắn liên tục 1.000 sự kiện chuyển trạng thái (mỗi sự kiện gắn `sentAt` timestamp).
  3. Ghi nhận thời điểm client nhận được tin nhắn (`receivedAt`) và đếm số lỗi kết nối/timeout.
* **Chỉ số bắt buộc báo cáo:**
  * **Throughput:** số thông điệp WebSocket/giây (msg/s).
  * **Latency:** độ trễ đầu-cuối (ms) theo `p50`, `p95`, `p99`, `max`.
  * **Error rate:** tỷ lệ `%` kết nối rớt, thông điệp mất hoặc rơi vào DLQ.
  * Ảnh chụp **CloudWatch Dashboard** ghi nhận spike của `ActiveConnections`, `Lambda Invocations/Throttles` và `Step Functions Executions`.
