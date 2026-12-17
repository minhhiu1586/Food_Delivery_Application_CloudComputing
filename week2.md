# Báo cáo tiến độ và kết quả tuần 2

Đề tài: Food delivery application: real-time order status tracking (Group: Domain Apps)

* Lớp học phần: Điện toán đám mây (`261CLCO332779_01`)
* Giảng viên hướng dẫn: TS. Huỳnh Xuân Phụng
* GitHub Repository (Public): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing
* Sinh viên thực hiện: Nguyễn Minh Hiếu (MSSV: `24110211`)
* Tổng số giờ làm việc tuần 2: **`10.0 giờ`** (đạt yêu cầu tối thiểu `8h/tuần`, chi tiết tại [worklog/Week_02.md](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/worklog/Week_02.md))
* Chi phí AWS cuối tuần 2: **`$0.00`** (Account ID `533267012003`, Region `us-east-1`, dùng `LabRole`, 100% Serverless)

## 1. Mục tiêu và kết quả thực hiện tuần 2

Bám sát nhận xét của giảng viên sau tuần 1 và lộ trình đợt 2, tuần 2 đã hoàn thành toàn bộ 4 mục tiêu đề ra:

1. Ghép trọn luồng xử lý đơn hàng cốt lõi (`PLACED -> ACCEPTED -> DELIVERING -> COMPLETED`) trên AWS bằng Step Functions Standard (`.waitForTaskToken`), 5 hàm Lambda Python 3.13, 3 bảng DynamoDB On-Demand, SQS + DLQ, SNS và API Gateway WebSocket.
2. Hoàn thiện 2 trang web HTML/JS thuần cho khách hàng (`customer.html`) và tài xế (`driver.html`), tải lên S3 bucket `fooddelivery-web-24110211` (giữ Block Public Access và mã hóa SSE-S3).
3. Kiểm thử thành công toàn bộ ca E2E và ca biên (`TC-03` đến `TC-06`): chạy đủ 4 trạng thái kèm email SNS, chống tranh chấp bằng `version` (`409 Conflict`), chống xử lý trùng bằng `eventId` (`200 IDEMPOTENT`) và phân quyền `customer`/`courier` (`403 Forbidden`).
4. Chạy sớm Load Test theo `docs/design/test-plan.md` bằng Python (`asyncio` + `websockets`) với 3 mức tải tăng dần `100 -> 300 -> 500` concurrent connected customers và `1.000` order-status events, ghi nhận `500/500` kết nối thành công, throughput `243.29 msg/s`, `p50 = 755 ms`, `p95 = 1575 ms`, `p99 = 2110 ms`, tỷ lệ lỗi giao tin `0.16%` và `0` message rơi vào DLQ.

### 1.1. Chi tiết từng hạng mục triển khai

#### 1. Bộ 5 hàm Lambda nghiệp vụ và SQS Trigger (`code/Week_02/`)
* Viết và triển khai 5 hàm Lambda (Runtime `Python 3.13`, Role `arn:aws:iam::533267012003:role/LabRole`, gắn tag `Project=FoodDeliveryRealtime`, `Owner=24110211`):
  * `fooddelivery-ws-dispatcher` (`ws_dispatcher.py`): quản lý `$connect`, `$disconnect`, `$default` (`ping`, `createOrder`, `subscribeOrder`, `submitTransition`), kiểm tra phân quyền vai trò và xuất JSON log có `traceId`.
  * `fooddelivery-prepare-task` (`prepare_task.py`): lưu `taskToken` từ bước `.waitForTaskToken` của Step Functions vào `fooddelivery-workflow-tasks`.
  * `fooddelivery-submit-transition` (`submit_transition.py`): kiểm tra quyền sở hữu đơn của tài xế, kiểm tra `lastEventId` (idempotency), tiêu thụ `taskToken` có điều kiện và gọi `SendTaskSuccess`.
  * `fooddelivery-commit-transition` (`commit_transition.py`): cập nhật `fooddelivery-orders` với `ConditionExpression` kiểm tra `status` và `version` (trả `409 Conflict` khi đụng độ), đẩy payload sự kiện vào SQS `fooddelivery-ws-push-queue`.
  * `fooddelivery-broadcast` (`broadcast.py`): gắn SQS Trigger từ `fooddelivery-ws-push-queue` (Batch size `10`, UUID `7fb1d0fc-9a27-4425-aa8c-ae12de0780b7`), truy vấn GSI `ByOrderId` trên `fooddelivery-connections`, đẩy tin qua `@connections` (tự xóa connection `410 Gone`, lỗi khác để SQS retry tối đa 3 lần sang DLQ) và gửi email qua SNS `fooddelivery-order-events`.
* Commit: [5669e25](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/5669e25c41ae59941b36a500ea92ab6ef9a7bef2)
* Minh chứng: [01-lambda-functions-list.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/01-lambda-functions-list.jpg), [02f-sqs-trigger-broadcast.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02f-sqs-trigger-broadcast.png)

#### 2. Step Functions State Machine và API Gateway WebSocket (`config/Week_02/`)
* Tạo State Machine Standard `fooddelivery-order-workflow` từ [order_workflow.asl.json](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/config/Week_02/order_workflow.asl.json) gồm đủ 4 trạng thái (`WaitForAccept -> CommitAccepted -> WaitForDeliver -> CommitDelivering -> WaitForComplete -> CommitCompleted -> OrderCompleted`), kèm `Retry` backoff và `Catch` chuyển sang `CancelledTimeoutFallback` / `FailedFallback`.
* Cập nhật 3 route `$connect`, `$disconnect`, `$default` của WebSocket API `fooddelivery-ws` (`84pukm2ngk`) trỏ sang `fooddelivery-ws-dispatcher`, cấp quyền invoke và deploy lại stage `dev` (`wss://84pukm2ngk.execute-api.us-east-1.amazonaws.com/dev`).
* Tạo bộ payload kiểm thử tại [ws_payloads.json](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/samples/Week_02/ws_payloads.json).
* Commit: [351dc92](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/351dc92c34164fe63528fc6a442383ede32a74ca), [08bbf0c](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/08bbf0cb5f5ec096fc325937b850ceee46da2d60)
* Minh chứng: [02a-stepfunctions-graph-zoom.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02a-stepfunctions-graph-zoom.png), [02b-stepfunctions-full-console.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02b-stepfunctions-full-console.jpg), [02c-apigw-route-connect.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02c-apigw-route-connect.png), [02d-apigw-route-default.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02d-apigw-route-default.png), [02e-apigw-route-disconnect.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02e-apigw-route-disconnect.png)

#### 3. Giao diện Customer/Courier và kiểm thử `TC-03` đến `TC-06` (`code/Week_02/`)
* Hoàn thiện [customer.html](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/code/Week_02/customer.html) (`8.9 KB`) và [driver.html](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/code/Week_02/driver.html) (`7.4 KB`), tải lên S3 bucket `fooddelivery-web-24110211`.
* Kết quả kiểm thử chức năng và ca biên:

| Mã TC | Kịch bản thực hiện | Kết quả thực tế | Minh chứng |
| :---: | :--- | :--- | :--- |
| TC-03 | E2E đơn `ORD-20261217-5C51A2` (`C001` đặt, `D001` nhận/giao/hoàn tất) | Chạy đủ 4 trạng thái, `version = 4`, latency `841 ms`, Step Functions `ORD-20261217-5C51A2-f06607` đạt `Succeeded`, DynamoDB khớp và nhận đủ 3 email SNS (`ACCEPTED`, `DELIVERING`, `COMPLETED`) | [03b](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03b-e2e-customer-ui.jpg), [03c](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03c-e2e-driver-ui.jpg), [03d](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03d-sfn-execution-console.png), [03f](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03f-dynamodb-orders-completed.png), [03g-i](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/evidence/Week_02) |
| TC-04 | Race Condition trên `ORD-20261217-3D3BCC`: `D001` và `D002` cùng gửi `ACCEPTED` với `expectedVersion = 1` | `D001` thành công (`200 OK`), `D002` bị chặn với `409 Conflict` (`kỳ vọng 1, hiện tại là 2`) | [04b](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/04b-tc04-driver1-accept-200.jpg), [04c](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/04c-tc04-driver2-conflict-409.png) |
| TC-05 | Idempotency: `D001` gửi lặp `eventId = evt-21022ea9-3a5` | Trả `200 IDEMPOTENT`, không ghi trùng và không lỗi Step Functions | [04e](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/04e-tc05-idempotency-200.jpg) |
| TC-06 | Phân quyền: `C001` gửi `ACCEPTED`; `D002` gửi `DELIVERING` cho đơn của `D001` | Lambda chặn cả hai yêu cầu với mã `403 Forbidden` | [04a](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/04a-tc06-customer-forbidden-403.jpg), [04d](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/04d-tc06-driver2-forbidden-403.png) |

* Commit: [6e57145](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/6e5714558c8cbfacfcc7fd13148c0542abd83a57), [8ba4ca0](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/8ba4ca015fff9797c9eea1b836295ca97569ec94), [84622f0](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/84622f09182599304977477dbe1ed3e8f8b2f7f1)

#### 4. Load Test sớm 100 -> 300 -> 500 concurrent clients và 1.000 sự kiện (`code/Week_02/load_test_ws.py`)
* Viết script [load_test_ws.py](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/code/Week_02/load_test_ws.py) dùng Python `asyncio` + `websockets`, chạy từ máy local theo 3 nấc tải tăng dần và xuất báo cáo tại [load_test_results.json](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/samples/Week_02/load_test_results.json).
* Kết quả đo tải thực tế trên `us-east-1`:

| Mức tải | Kết nối thành công | Sự kiện gửi / Tin đẩy thành công | Tỷ lệ lỗi | Throughput | Latency (`p50` / `p95` / `p99` / `max`) | DLQ |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `100` clients | `100/100` (`0%`) | `200` events -> `2.000/2.000` tin | `0.00%` | `205.35 msg/s` | `1712.0` / `3951.6` / `5550.15` / `6221.0 ms` | `0` |
| `300` clients | `300/300` (`0%`) | `500` events -> `5.994/6.000` tin | `0.10%` | `197.64 msg/s` | `693.0` / `1432.0` / `1917.35` / `2992.0 ms` | `0` |
| `500` clients | `500/500` (`0%`) | `1.000` events -> `9.984/10.000` tin | `0.16%` | `243.29 msg/s` | `755.0` / `1575.0` / `2110.0` / `3500.0 ms` | `0` |

* Ghi nhận từ CloudWatch của Lambda `fooddelivery-broadcast` trong đợt đo tải: tổng `2.320` invocations (đỉnh `639/phút`), `Duration` trung bình `403 ms` (`min 5.29 ms`, `max 3.272 ms`), `0` lỗi (`Success rate: 100%`), `0` throttles, `21` concurrent executions. Ở mức `100` clients đầu tiên latency cao hơn (`p50 = 1712 ms`) do cold start của Lambda; sang mức `300` và `500` clients khi container đã ấm, `p50` giảm còn `693 - 755 ms`.
* Commit: [3213548](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/321354801a9c91cd482ada86fb1f6463f57cc617), [666b1b8](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/666b1b8eabdf303e2290b7693302508054661d7d), [3b71a90](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/3b71a90efdb99d237d762665da15032ee66049e9)
* Minh chứng: [05a-cloudwatch-lambda-broadcast-metrics.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/05a-cloudwatch-lambda-broadcast-metrics.png), [05b-apigw-websocket-dashboard.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/05b-apigw-websocket-dashboard.png)

## 2. Tổng hợp tiến độ, giờ làm và danh sách commit tuần 2

Tổng thời gian thực hiện tuần 2: **`10.0 giờ`**.

| Mốc | Nội dung công việc | Giờ làm | Trạng thái | Link Commit |
| :---: | :--- | :---: | :---: | :--- |
| 1 | Khởi tạo kế hoạch `week2.md` và triển khai 5 hàm Lambda nghiệp vụ (`code/Week_02/`) + SQS Trigger | 2.5h | Hoàn thành | [5669e25](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/5669e25c41ae59941b36a500ea92ab6ef9a7bef2) |
| 2 | Hoàn thiện Step Functions ASL `order_workflow.asl.json` và tích hợp API Gateway WebSocket stage `dev` | 1.5h | Hoàn thành | [351dc92](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/351dc92c34164fe63528fc6a442383ede32a74ca) |
| 2b | Bổ sung 6 ảnh minh chứng Step Functions, API Gateway WebSocket và SQS Trigger | 0.5h | Hoàn thành | [08bbf0c](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/08bbf0cb5f5ec096fc325937b850ceee46da2d60) |
| 3a | Xây dựng giao diện web `customer.html` và `driver.html` kết nối WebSocket | 1.0h | Hoàn thành | [6e57145](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/6e5714558c8cbfacfcc7fd13148c0542abd83a57) |
| 3b | Upload S3 và chạy kiểm thử E2E `TC-03` (`ORD-20261217-5C51A2`, 9 ảnh minh chứng) | 0.5h | Hoàn thành | [8ba4ca0](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/8ba4ca015fff9797c9eea1b836295ca97569ec94) |
| 3c | Kiểm thử ca biên `TC-04` (`409`), `TC-05` (`Idempotency`) và `TC-06` (`403`, 5 ảnh minh chứng) | 0.5h | Hoàn thành | [84622f0](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/84622f09182599304977477dbe1ed3e8f8b2f7f1) |
| 4a | Viết script Load Test WebSocket bất đồng bộ (`load_test_ws.py`) | 1.0h | Hoàn thành | [3213548](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/321354801a9c91cd482ada86fb1f6463f57cc617) |
| 4b | Chạy Load Test 3 mức `100/300/500` clients và `1.000` sự kiện, lưu `load_test_results.json` | 1.0h | Hoàn thành | [666b1b8](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/666b1b8eabdf303e2290b7693302508054661d7d) |
| 4c | Bổ sung ảnh minh chứng CloudWatch Lambda và API Gateway Dashboard sau Load Test | 0.5h | Hoàn thành | [3b71a90](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/3b71a90efdb99d237d762665da15032ee66049e9) |
| 5 | Kiểm tra chi phí (`$0.00`), hoàn thiện `worklog/Week_02.md` và báo cáo `week2.md` | 1.0h | Hoàn thành | *(commit chốt tuần 2)* |

## 3. Chi tiết GitHub và minh chứng tuần 2

* Báo cáo tuần 2: https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/week2.md
* Worklog tuần 2: https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/worklog/Week_02.md
* Mã nguồn tuần 2 (`code/Week_02/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/code/Week_02
* Cấu hình Step Functions (`config/Week_02/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/config/Week_02
* Dữ liệu mẫu và kết quả Load Test (`samples/Week_02/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/samples/Week_02
* Thư mục 24 ảnh minh chứng (`evidence/Week_02/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/evidence/Week_02
  * Danh sách 5 hàm Lambda tuần 2: [01-lambda-functions-list.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/01-lambda-functions-list.jpg)
  * Step Functions Graph View và Console: [02a-stepfunctions-graph-zoom.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02a-stepfunctions-graph-zoom.png), [02b-stepfunctions-full-console.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02b-stepfunctions-full-console.jpg)
  * API Gateway WebSocket 3 route và SQS Trigger: [02c-apigw-route-connect.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02c-apigw-route-connect.png), [02d-apigw-route-default.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02d-apigw-route-default.png), [02e-apigw-route-disconnect.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02e-apigw-route-disconnect.png), [02f-sqs-trigger-broadcast.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/02f-sqs-trigger-broadcast.png)
  * Upload S3 và E2E `TC-03` (`ORD-20261217-5C51A2`): [03a-s3-upload-ui.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03a-s3-upload-ui.jpg), [03b-e2e-customer-ui.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03b-e2e-customer-ui.jpg), [03c-e2e-driver-ui.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03c-e2e-driver-ui.jpg), [03d-sfn-execution-console.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03d-sfn-execution-console.png), [03e-sfn-execution-graph-zoom.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03e-sfn-execution-graph-zoom.png), [03f-dynamodb-orders-completed.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03f-dynamodb-orders-completed.png), [03g-sns-email-accepted.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03g-sns-email-accepted.png), [03h-sns-email-delivering.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03h-sns-email-delivering.png), [03i-sns-email-completed.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/03i-sns-email-completed.png)
  * Kiểm thử `TC-04`, `TC-05`, `TC-06` (`ORD-20261217-3D3BCC`): [04a-tc06-customer-forbidden-403.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/04a-tc06-customer-forbidden-403.jpg), [04b-tc04-driver1-accept-200.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/04b-tc04-driver1-accept-200.jpg), [04c-tc04-driver2-conflict-409.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/04c-tc04-driver2-conflict-409.png), [04d-tc06-driver2-forbidden-403.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/04d-tc06-driver2-forbidden-403.png), [04e-tc05-idempotency-200.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/04e-tc05-idempotency-200.jpg)
  * CloudWatch Metrics sau Load Test và kiểm tra chi phí `$0.00`: [05a-cloudwatch-lambda-broadcast-metrics.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/05a-cloudwatch-lambda-broadcast-metrics.png), [05b-apigw-websocket-dashboard.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/05b-apigw-websocket-dashboard.png), [06-week2-cost-check.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_02/06-week2-cost-check.png)

## 4. AI hỗ trợ

### Google Antigravity — Gemini 4 Neon

**PROMPT**
> Mình đang tiếp tục tuần 2 đề tài "Food delivery application: real-time order status tracking" môn Điện toán đám mây (nhóm 1 người, đợt 2 HK1 2026-2027). Dựa trên kiến trúc tuần 1 (`docs/design/schema.md`, `docs/design/test-plan.md`), các tài nguyên nền đã dựng trên AWS Learner Lab (`us-east-1`, `LabRole`) và nhận xét của giảng viên sau tuần 1 (bổ sung tổng số giờ làm việc, gắn link tới từng commit cụ thể, ghép trọn luồng `PLACED -> ACCEPTED -> DELIVERING -> COMPLETED` và bắt đầu chạy Load Test 500 client), hãy giúp mình lập kế hoạch chi tiết tuần 2, gợi ý mã nguồn 5 hàm Lambda Python 3.13, định nghĩa Step Functions ASL hoàn chỉnh, 2 giao diện web Customer/Courier và script Load Test WebSocket bất đồng bộ.

**AI TẠO RA**
* Đề xuất cấu trúc kế hoạch 5 mốc công việc cho tuần 2 (`week2.md`), cách chia nhỏ commit theo từng đầu việc hoàn chỉnh (`Mốc 1` đến `Mốc 5`) và danh mục minh chứng cần chụp trong `evidence/Week_02/`.
* Gợi ý khung mã nguồn 5 hàm Lambda Python 3.13 trong `code/Week_02/`: `ws_dispatcher.py` (xử lý `$connect`, `$disconnect`, `$default` và phân quyền `customer`/`courier`), `prepare_task.py` (lưu `taskToken`), `submit_transition.py` (kiểm tra `eventId` idempotency, quyền tài xế, gọi `SendTaskSuccess`), `commit_transition.py` (Conditional Write theo `version` chống tranh chấp, đẩy SQS) và `broadcast.py` (SQS trigger, truy vấn GSI `ByOrderId`, đẩy `@connections`, xử lý `410 Gone`, gửi SNS).
* Gợi ý định nghĩa Step Functions Standard hoàn chỉnh (`config/Week_02/order_workflow.asl.json`) gồm đủ 4 trạng thái (`WaitForAccept -> CommitAccepted -> WaitForDeliver -> CommitDelivering -> WaitForComplete -> CommitCompleted -> OrderCompleted`), 3 bước `.waitForTaskToken`, `Retry` backoff và `Catch` chuyển sang `CancelledTimeoutFallback` / `FailedFallback`.
* Gợi ý 2 trang web HTML/JS thuần (`code/Week_02/customer.html`, `code/Week_02/driver.html`) có sẵn thanh tiến trình 4 trạng thái, ô chỉnh `expectedVersion`, tùy chọn giữ `eventId` (test idempotency) và nút test phân quyền `403`, cùng file mẫu payload `samples/Week_02/ws_payloads.json`.
* Gợi ý script đo tải bất đồng bộ `code/Week_02/load_test_ws.py` (`asyncio` + `websockets`) tự động tắt/bật `ENABLE_SNS_NOTIFY`, chạy tăng dần 3 nấc (`100 -> 300 -> 500` clients, `200 -> 500 -> 1.000` events) và xuất báo cáo JSON (`throughput`, `p50/p95/p99/max`, tỷ lệ lỗi và độ sâu DLQ).

**SV ĐÃ SỬA**
* Chủ động chốt phương án lưu kế hoạch và báo cáo trực tiếp tại `week2.md`, tách riêng 2 trang giao diện HTML/JS thuần (`customer.html`, `driver.html`), chọn chạy Load Test tăng dần từ máy local và yêu cầu chia nhỏ lịch sử thành nhiều commit rõ ràng kèm đầy đủ ảnh minh chứng toàn màn hình.
* Trực tiếp khởi động AWS Academy Learner Lab (`Account ID: 533267012003`, `us-east-1`), cài đặt `boto3` và `websockets` trên môi trường Python 3.13, kiểm tra lại toàn bộ tài nguyên nền tuần 1 (3 bảng DynamoDB, SQS + DLQ, SNS, WebSocket API `84pukm2ngk`, S3 bucket `fooddelivery-web-24110211`).
* Trực tiếp triển khai và kiểm tra trên AWS Console toàn bộ 5 hàm Lambda tuần 2 bằng `LabRole` (`arn:aws:iam::533267012003:role/LabRole`, gắn đủ tag `Project = FoodDeliveryRealtime`, `Owner = 24110211`), gắn SQS Event Source Mapping (`UUID: 7fb1d0fc-9a27-4425-aa8c-ae12de0780b7`, `BatchSize = 10`, trạng thái `Enabled`), tạo State Machine `fooddelivery-order-workflow` và cập nhật lại 3 route `$connect`, `$disconnect`, `$default` trên WebSocket API stage `dev`.
* Trực tiếp xử lý sự cố `RequestTimeout` khi đẩy S3 bằng Python bằng cách upload `customer.html` (`8.9 KB`) và `driver.html` (`7.4 KB`) trực tiếp qua S3 Console (giữ Block Public Access và SSE-S3).
* Trực tiếp chạy kiểm thử thực tế trên trình duyệt: `TC-03` E2E trên đơn `ORD-20261217-5C51A2` (`PLACED -> ACCEPTED -> DELIVERING -> COMPLETED`, `version = 4`, latency `841 ms`, Step Functions `ORD-20261217-5C51A2-f06607` đạt `Succeeded`, DynamoDB khớp và nhận đủ 3 email SNS) cùng 3 ca biên trên đơn `ORD-20261217-3D3BCC` (`TC-04` trả `200 OK` cho `D001` và `409 Conflict` cho `D002`, `TC-05` trả `200 IDEMPOTENT`, `TC-06` chặn `403 Forbidden` cho cả `C001` và `D002`).
* Trực tiếp phát hiện và khắc phục lỗi `HTTP 403` do proxy cục bộ chặn WebSocket upgrade khi chạy Load Test (bổ sung `proxy=None`), chạy thành công 3 mức tải đạt `500/500` kết nối đồng thời và `1.000` sự kiện (`9.984/10.000` tin, `0.16%` lỗi, `243.29 msg/s`, `p50 = 755 ms`, `p95 = 1575 ms`, `p99 = 2110 ms`, `DLQ = 0`), kiểm tra CloudWatch Lambda `fooddelivery-broadcast` (`2.320` invocations, `0` lỗi, `0` throttle, `100%` success rate) và xác nhận chi phí cuối tuần 2 vẫn là `$0.00`.
* Tự chụp và đối chiếu toàn bộ 24 ảnh minh chứng không cắt trong `evidence/Week_02/`, ghi nhận đủ `10.0 giờ` trong `worklog/Week_02.md` và gắn link tới từng commit cụ thể trong `week2.md`.
