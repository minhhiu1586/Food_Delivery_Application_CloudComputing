# Kế hoạch và báo cáo tiến độ tuần 2

Đề tài: Food delivery application: real-time order status tracking (Group: Domain Apps)

* Lớp học phần: Điện toán đám mây (`261CLCO332779_01`)
* Giảng viên hướng dẫn: TS. Huỳnh Xuân Phụng
* GitHub Repository (Public): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing
* Sinh viên thực hiện: Nguyễn Minh Hiếu (MSSV: `24110211`)
* Tổng số giờ làm việc tuần 2: `4.5h / 10h` (dự kiến `10h`, tối thiểu `8h`; cập nhật số giờ thực tế sau mỗi phiên làm việc vào [worklog/Week_02.md](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/worklog/Week_02.md))

## 1. Mục tiêu tuần 2

Bám sát nhận xét của giảng viên sau tuần 1 và lộ trình đợt 2, tuần 2 tập trung hoàn thành 4 mục tiêu chính:

1. Ghép trọn luồng xử lý đơn hàng cốt lõi trên AWS (`PLACED` -> `ACCEPTED` -> `DELIVERING` -> `COMPLETED`) bằng Step Functions Standard (`.waitForTaskToken`), Lambda, DynamoDB, SQS + DLQ, SNS và API Gateway WebSocket.
2. Hoàn thiện 2 trang web HTML/JS thuần cho khách hàng (`customer.html`) và tài xế (`driver.html`), lưu trên S3 bucket `fooddelivery-web-24110211` và chạy thử trực tiếp với WebSocket API.
3. Kiểm thử chức năng end-to-end và các ca biên (`TC-03` đến `TC-06` trong `docs/design/test-plan.md`): chống tranh chấp bằng `version`, chống trùng lặp bằng `eventId` và phân quyền `customer` / `courier`.
4. Bắt đầu Load Test sớm từ máy local bằng Python (`asyncio` + `websockets`), nâng dần tải từ `100` -> `300` -> `500` kết nối đồng thời cùng `1.000` sự kiện cập nhật trạng thái để đo throughput, latency (`p50`/`p95`/`p99`) và phát hiện sớm nút thắt cổ chai.

Ràng buộc tiếp tục áp dụng trên AWS Learner Lab:
* Chỉ triển khai tại region `us-east-1`, Account ID `533267012003`.
* Dùng trực tiếp `arn:aws:iam::533267012003:role/LabRole` cho mọi Lambda và Step Functions, không tạo IAM User hoặc IAM Role mới.
* Gắn đủ tag `Project = FoodDeliveryRealtime`, `Owner = 24110211` cho mọi tài nguyên mới tạo.
* Giữ kiến trúc 100% Serverless (không dùng EC2 hay NAT Gateway) để duy trì chi phí gần `$0.00`.
* Mọi ảnh minh chứng trong `evidence/Week_02/` phải chụp toàn màn hình Console/CLI để hiển thị rõ Account ID, Region, email sinh viên và thời gian phiên lab.

## 2. Kế hoạch triển khai chi tiết

### 2.1. Mốc 1: Bộ hàm Lambda nghiệp vụ (`code/Week_02/`)

Viết 5 hàm Lambda Python 3.13 (dùng `LabRole`, xuất log JSON có `orderId` và `traceId`) khớp với sơ đồ trong `docs/design/schema.md`:

* `ws_dispatcher.py` (`fooddelivery-ws-dispatcher`):
  * Xử lý `$connect` (lưu `connectionId`, `role`, `userId`, `orderId`, `expiresAt` vào `fooddelivery-connections`), `$disconnect` (xóa `connectionId`) và `$default`.
  * Điều phối các lệnh: `ping`, `createOrder` (chỉ `customer`, tạo đơn `PLACED` với `version=1`, gọi `StartExecution`), `subscribeOrder` (cập nhật `orderId` để vào GSI `ByOrderId`), `submitTransition` (chuyển sang `submit_transition`).
  * Từ chối với mã `403 Forbidden` nếu `customer` gửi lệnh đổi trạng thái hoặc tài xế thao tác sai vai trò.
* `prepare_task.py` (`fooddelivery-prepare-task`):
  * Được Step Functions gọi ở các trạng thái `.waitForTaskToken` để lưu `taskToken`, `expectedAction` (`ACCEPT`, `DELIVER`, `COMPLETE`), `status = WAITING` và `version` vào `fooddelivery-workflow-tasks`.
* `submit_transition.py` (`fooddelivery-submit-transition`):
  * Kiểm tra quyền tài xế (đúng `courierId` đối với `DELIVER` và `COMPLETE`).
  * Kiểm tra `eventId` so với `lastEventId` trên `fooddelivery-orders` để xử lý idempotent khi client gửi lặp.
  * Đọc `taskToken` từ `fooddelivery-workflow-tasks`, cập nhật trạng thái token thành `CONSUMED` (có điều kiện chống tranh chấp) và gọi `SendTaskSuccess` về Step Functions.
* `commit_transition.py` (`fooddelivery-commit-transition`):
  * Thực hiện `UpdateItem` trên `fooddelivery-orders` với `ConditionExpression` kiểm tra đúng trạng thái hiện tại và `version = expectedVersion`, tăng `version + 1` và ghi `lastEventId`. Trả `409 Conflict` nếu gặp `ConditionalCheckFailedException`.
  * Đẩy payload sự kiện (kèm `sentAt`, `traceId`, `orderId`, `status`, `version`) vào SQS `fooddelivery-ws-push-queue`.
* `broadcast.py` (`fooddelivery-broadcast`):
  * Gắn Event Source Mapping từ `fooddelivery-ws-push-queue` (batch size nhỏ để giảm trễ).
  * Truy vấn GSI `ByOrderId` trên `fooddelivery-connections` để lấy danh sách `connectionId` đang theo dõi đơn hàng.
  * Gọi `post_to_connection` qua API Gateway `@connections`. Nếu gặp `GoneException` (`410`), xóa kết nối chết khỏi `fooddelivery-connections`; nếu lỗi mạng hoặc lỗi API khác, ném ngoại lệ để SQS tự retry tối đa 3 lần rồi chuyển vào `fooddelivery-ws-push-dlq`.
  * Gửi thông báo trạng thái đơn hàng qua SNS topic `fooddelivery-order-events` (có thể bật/tắt bằng biến môi trường `ENABLE_SNS_NOTIFY` khi chạy Load Test để tránh spam 1.000 email).

### 2.2. Mốc 2: Step Functions State Machine và cấu hình API Gateway (`config/Week_02/`)

* Hoàn thiện file định nghĩa ASL `config/Week_02/order_workflow.asl.json` cho State Machine Standard `fooddelivery-order-workflow`:
  * Trạng thái `PLACED` -> `WaitForAccept` (`.waitForTaskToken`, timeout cấu hình được, gọi `prepare_task`) -> `CommitAccepted` (`commit_transition`).
  * Trạng thái `ACCEPTED` -> `WaitForDeliver` (`.waitForTaskToken`) -> `CommitDelivering` (`commit_transition`).
  * Trạng thái `DELIVERING` -> `WaitForComplete` (`.waitForTaskToken`) -> `CommitCompleted` (`commit_transition`) -> `OrderCompleted`.
  * Gắn `Retry` (backoff cho lỗi tạm thời của Lambda/DynamoDB) và `Catch` chuyển về `CancelledTimeoutFallback` (khi quá hạn chờ nhận đơn) hoặc `FailedFallback` (khi lỗi hệ thống), ghi trạng thái cuối về `fooddelivery-orders` và đẩy thông báo qua SQS.
* Cập nhật API Gateway WebSocket `fooddelivery-ws` (stage `dev`):
  * Chuyển tích hợp các route `$connect`, `$disconnect`, `$default` sang Lambda `fooddelivery-ws-dispatcher`.
  * Deploy lại stage `dev` và lưu các payload mẫu kiểm thử vào `samples/Week_02/`.

### 2.3. Mốc 3: Giao diện Customer và Courier (`code/Week_02/`)

* `code/Week_02/customer.html`:
  * Form nhập endpoint WebSocket và `userId` (`role=customer`), kết nối trực tiếp tới `fooddelivery-ws`.
  * Chức năng đặt đơn mới (`createOrder`) chọn món và số lượng, tự động đăng ký theo dõi (`subscribeOrder`) theo `orderId` trả về.
  * Hiển thị 4 bước trạng thái (`PLACED` -> `ACCEPTED` -> `DELIVERING` -> `COMPLETED`), `version` hiện tại và khung nhật ký tin nhắn realtime kèm độ trễ nhận tin.
* `code/Week_02/driver.html`:
  * Kết nối WebSocket với `role=courier` và `userId` tài xế (ví dụ `D001`, `D002`).
  * Cho phép nhập `orderId` để theo dõi và bấm lần lượt các nút `Nhận đơn (ACCEPTED)`, `Bắt đầu giao (DELIVERING)`, `Hoàn tất (COMPLETED)` kèm `expectedVersion` và `eventId` tự sinh (kèm tùy chọn giữ nguyên `eventId` cũ để test idempotency).
  * Hiển thị rõ mã phản hồi thành công hoặc lỗi (`403 Forbidden`, `409 Conflict`).
* Tải `customer.html` và `driver.html` lên S3 bucket `fooddelivery-web-24110211` (giữ nguyên Block Public Access và mã hóa SSE-S3), chạy kiểm thử song song 2 cửa sổ trình duyệt.

### 2.4. Mốc 4: Kiểm thử chức năng E2E và các ca biên (`TC-03` đến `TC-06`)

Thực hiện lần lượt 4 nhóm kịch bản theo `docs/design/test-plan.md` và chụp minh chứng:

| Mã TC | Kịch bản kiểm thử | Kết quả cần xác minh |
| :---: | :--- | :--- |
| TC-03 | Chạy trọn vòng đời `PLACED` -> `ACCEPTED` -> `DELIVERING` -> `COMPLETED` giữa `customer.html` và `driver.html` | DynamoDB cập nhật đúng `status` và `version` (`1 -> 4`), khách nhận đủ 4 push realtime, email SNS gửi về hộp thư |
| TC-04 | Mở 2 phiên tài xế `D001` và `D002` cùng gửi `ACCEPT` cho 1 đơn ở `version=1` | Đúng 1 tài xế thành công (`200`), tài xế còn lại nhận `409 Conflict`, `fooddelivery-orders` không bị ghi đè |
| TC-05 | Gửi lặp cùng một `eventId` 2 lần cho cùng bước chuyển trạng thái | Hệ thống bỏ qua lần trùng, trả phản hồi idempotent, Step Functions không sinh lỗi |
| TC-06 | `customer` gửi lệnh `ACCEPTED` và tài xế `D002` gửi `DELIVER` cho đơn do `D001` nhận | Lambda chặn cả hai yêu cầu với mã `403 Forbidden` |

### 2.5. Mốc 5: Bắt đầu Load Test sớm (100 -> 300 -> 500 clients, 1.000 events)

* Viết script `code/Week_02/load_test_ws.py` dùng Python `asyncio` và `websockets`, chạy từ máy local hướng thẳng tới endpoint `wss://<api-id>.execute-api.us-east-1.amazonaws.com/dev`.
* Tạm đặt `ENABLE_SNS_NOTIFY=false` trên `broadcast` trong lúc đo tải để tránh gửi hàng nghìn email vào hộp thư sinh viên, bật lại sau khi đo xong.
* Chạy 3 mức tải tăng dần để theo dõi ngưỡng chịu tải và ghi log kết quả vào `samples/Week_02/load_test_results.json`:
  1. Mức 1 (Warm-up): `100` concurrent connected customers, `200` order-status events.
  2. Mức 2 (Trung bình): `300` concurrent connected customers, `500` order-status events.
  3. Mức 3 (Mục tiêu đợt 2): `500` concurrent connected customers (ramp-up `50` kết nối/giây), `1.000` order-status events.
* Các chỉ số bắt buộc thu thập ở từng mức:
  * Số kết nối mở thành công / tỷ lệ rớt kết nối (`%`).
  * Throughput (số tin nhắn WebSocket nhận được mỗi giây, `msg/s`).
  * Latency đầu-cuối (`receivedAt - sentAt`, tính `p50`, `p95`, `p99`, `max` theo ms).
  * Error rate (`%` sự kiện lỗi, timeout hoặc số message rơi vào `fooddelivery-ws-push-dlq`).
  * Ghi nhận các điểm nghẽn phát sinh (ví dụ: Lambda concurrent executions, throttling API Gateway hoặc SQS backlog) làm cơ sở tối ưu ở tuần 3 và chạy chốt ở tuần 4.

## 3. Phân bổ thời gian dự kiến và kế hoạch commit

Dự kiến thực hiện trong `10.0 giờ` (vượt mức tối thiểu `8h/tuần`), chia thành 5 cột mốc commit gọn trên nhánh `main`:

| Mốc | Nội dung công việc | Thời lượng dự kiến | Trạng thái | Link Commit |
| :---: | :--- | :---: | :---: | :--- |
| 1 | Khởi tạo cấu trúc tuần 2 và viết bộ 5 hàm Lambda nghiệp vụ (`code/Week_02/`) | 2.5h | Hoàn thành | [5669e25](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/5669e25c41ae59941b36a500ea92ab6ef9a7bef2) |
| 2 | Hoàn thiện Step Functions ASL `order_workflow.asl.json`, deploy Lambda + API Gateway WebSocket + SQS trigger | 2.0h | Hoàn thành | [351dc92](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/351dc92c34164fe63528fc6a442383ede32a74ca) |
| 3 | Xây dựng `customer.html`, `driver.html`, upload S3 và chạy kiểm thử `TC-03` đến `TC-06` | 2.0h | Chưa bắt đầu | *(cập nhật `/commit/<SHA>`)* |
| 4 | Viết `load_test_ws.py` và chạy đo tải tăng dần `100 -> 300 -> 500` clients, `1.000` events | 2.5h | Chưa bắt đầu | *(cập nhật `/commit/<SHA>`)* |
| 5 | Tổng hợp ảnh minh chứng (`evidence/Week_02/`), hoàn thiện `worklog/Week_02.md`, cập nhật báo cáo `week2.md` và kiểm tra chi phí | 1.0h | Chưa bắt đầu | *(cập nhật `/commit/<SHA>`)* |

## 4. Cấu trúc thư mục và danh sách minh chứng dự kiến

Các tệp sẽ được tạo và quản lý trong tuần 2:

```text
code/Week_02/
├── ws_dispatcher.py
├── prepare_task.py
├── submit_transition.py
├── commit_transition.py
├── broadcast.py
├── customer.html
├── driver.html
└── load_test_ws.py

config/Week_02/
└── order_workflow.asl.json

samples/Week_02/
├── ws_payloads.json
└── load_test_results.json

evidence/Week_02/
├── 01-lambda-functions-list.jpg
├── 02-stepfunctions-full-workflow.png
├── 03-e2e-customer-driver-realtime.png
├── 04-dynamodb-orders-connections.png
├── 05-sns-email-notification.png
├── 06-tc04-race-condition-409.png
├── 07-tc05-idempotency-tc06-403.png
├── 08-load-test-500-clients-cli.png
├── 09-cloudwatch-metrics-load-test.png
└── 10-week2-cost-check.png

worklog/Week_02.md
```

## 5. Kết quả thực tế tuần 2 (cập nhật sau khi triển khai)

* Tổng số giờ thực tế: *(điền sau khi hoàn thành `worklog/Week_02.md`)*
* Chi phí AWS cuối tuần 2: *(điền số thực tế từ AWS Billing / Cost Explorer)*
* Kết quả kiểm thử chức năng (`TC-03` -> `TC-06`): *(cập nhật sau Mốc 3)*
* Kết quả Load Test sơ bộ (`100` / `300` / `500` clients, `1.000` events):
  * Mức `100` clients: *(throughput, p50/p95/p99, error rate)*
  * Mức `300` clients: *(throughput, p50/p95/p99, error rate)*
  * Mức `500` clients: *(throughput, p50/p95/p99, error rate)*
* Danh sách commit tuần 2: *(gắn đầy đủ link `https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/<SHA>` cho từng mốc)*

## 6. AI hỗ trợ

* Công cụ sử dụng: Gemini — Gemini 4 Neon
* `PROMPT đã dùng`: Yêu cầu lập kế hoạch chi tiết tuần 2 bám sát kiến trúc `schema.md`, kịch bản kiểm thử `test-plan.md`, nhận xét giảng viên sau tuần 1 (bổ sung tổng số giờ, link commit cụ thể và đẩy sớm Load Test 500 client).
* `AI TẠO RA`: Gợi ý cấu trúc kế hoạch 5 mốc công việc, danh sách 5 hàm Lambda tương ứng kiến trúc tuần 1, lộ trình đo tải tăng dần `100 -> 300 -> 500` client và danh mục minh chứng `evidence/Week_02/`.
* `SV ĐÃ SỬA`: Chốt vị trí lưu trực tiếp tại `week2.md`, lựa chọn chạy Load Test tăng dần từ máy local bằng Python `asyncio` + `websockets`, tách 2 trang HTML/JS thuần (`customer.html`, `driver.html`), và trực tiếp triển khai, kiểm thử, ghi nhận số liệu thực tế trên AWS Learner Lab.
