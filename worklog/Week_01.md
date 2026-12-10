# Worklog Tuần 1

* Sinh viên thực hiện: Nguyễn Minh Hiếu (MSSV: `24110211`)
* Đề tài: Food delivery application: real-time order status tracking
* Lớp học phần: Điện toán đám mây (`261CLCO332779_01`)
* Mục tiêu thời gian: 10.0 giờ (tối thiểu 8.0 giờ thực tế)

## Nhật ký thực hiện

### 1. Khởi tạo repository và kế hoạch tuần 1
* Ngày: `11/12/2026`
* Thời lượng: `1.0 giờ`
* Nội dung đã làm:
  * Tạo cấu trúc thư mục repository cho nhóm 1 người (`Diagram/`, `docs/`, `code/Week_01/`, `config/Week_01/`, `infra/`, `samples/Week_01/`, `evidence/Week_01/`, `worklog/`).
  * Viết `.gitignore`, `README.md`, `week1.md` và kiểm tra cấu hình Git remote (`origin`).
* Minh chứng: Commit khởi tạo cấu trúc trên nhánh `main`.

### 2. Kiểm tra AWS Learner Lab và LabRole
* Ngày: `11/12/2026`
* Thời lượng: `0.5 giờ`
* Nội dung đã làm:
  * Khởi động AWS Academy Learner Lab, đăng nhập AWS Management Console tại region `us-east-1`.
  * Ghi nhận Account ID `533267012003`, ARN `arn:aws:iam::533267012003:role/LabRole`, chi phí hiện tại `$0.00` và ràng buộc không tạo IAM Role mới.
  * Viết báo cáo kiểm tra `docs/design/lab-check.md` và lưu ảnh minh chứng `evidence/Week_01/01-lab-context-and-role.jpg`, `evidence/Week_01/01a-console-account-cost.jpg`.
* Trạng thái: `[x] Hoàn thành`

### 3. Thiết kế kiến trúc, sơ đồ trạng thái và schema DynamoDB
* Ngày: `11/12/2026`
* Thời lượng: `1.5 giờ`
* Nội dung đã làm:
  * Tạo sơ đồ kiến trúc Serverless `Diagram/architecture.drawio` và sơ đồ vòng đời 4 trạng thái + 2 nhánh fallback (`CANCELLED_TIMEOUT`, `FAILED`) tại `Diagram/workflow_states.drawio`.
  * Viết tài liệu thiết kế 3 bảng DynamoDB, cơ chế `version`/`eventId` và phân quyền `customer`/`courier` tại `docs/design/schema.md`.
  * Viết kế hoạch kiểm thử chức năng và kế hoạch load test 500 client / 1.000 sự kiện tại `docs/design/test-plan.md`.
* Trạng thái: `[x] Hoàn thành`

### 4. Dựng nền tảng DynamoDB và S3
* Ngày: `11/12/2026`
* Thời lượng: `1.5 giờ`
* Nội dung đã làm:
  * Tạo 3 bảng DynamoDB On-Demand (`fooddelivery-orders`, `fooddelivery-connections` có GSI `ByOrderId` và TTL `expiresAt`, `fooddelivery-workflow-tasks`), gắn tag `Project=FoodDeliveryRealtime`, `Owner=24110211` và test ghi item mẫu (`samples/Week_01/order_sample.dynamodb.json`).
  * Tạo S3 bucket `fooddelivery-web-24110211` (Block Public Access, SSE-S3, gắn tag) và tải lên `code/Week_01/index.html` (947.0 B).
  * Lưu 2 ảnh minh chứng `02a-dynamodb-tables.png` và `02b-s3-bucket-upload.png`.
* Trạng thái: `[x] Hoàn thành`

### 5. Dựng WebSocket API và Lambda nền
* Ngày: `11/12/2026`
* Thời lượng: `1.5 giờ`
* Nội dung đã làm:
  * Tạo Lambda `fooddelivery-ws-foundation` (Python 3.13, `LabRole`, gắn tag `Project`/`Owner`), dán mã `code/Week_01/lambda_ws_foundation.py` và test độc lập với `test_connect.json`, `test_disconnect.json`.
  * Tạo API Gateway WebSocket `fooddelivery-ws` với 3 route `$connect`, `$disconnect`, `$default` (stage `dev`, endpoint `wss://84pukm2ngk.execute-api.us-east-1.amazonaws.com/dev/`).
  * Kiểm thử thành công `Connect -> Ping -> Pong -> Disconnect` qua `test_websocket.html` (`connectionId: gjaRji_v5QAYKEi1gA==`, `traceId: trace-a63d350763c9`) và lưu 2 ảnh minh chứng `03a-websocket-api-stage.png`, `03b-websocket-ping-pong.png`.
* Trạng thái: `[x] Hoàn thành`

### 6. Dựng Step Functions PoC, SNS, SQS/DLQ và VPC
* Ngày: `11/12/2026`
* Thời lượng: `2.0 giờ`
* Nội dung đã làm:
  * Tạo SNS Topic `fooddelivery-order-events` (Standard) và xác nhận Email Subscription `24110211@student.hcmute.edu.vn` (`Confirmed`).
  * Tạo SQS `fooddelivery-ws-push-queue` gắn Dead-Letter Queue `fooddelivery-ws-push-dlq` (`maxReceiveCount = 3`).
  * Tạo Lambda `fooddelivery-echo-poc` (`code/Week_01/lambda_echo.py`, `LabRole`) và State Machine Standard `fooddelivery-order-workflow-poc`, chạy thành công 3 kịch bản ASL (`tc01-pass-poc`, `tc02-invoke-lambda-poc`, `tc03-callback-timeout-fallback` đúng 45.129s chuyển sang nhánh fallback `CancelledTimeoutFallback`).
  * Tạo VPC `fooddelivery-vpc-vpc` (`vpc-00be17b89c495b29a`) gồm 2 public subnet trên `us-east-1a` và `us-east-1b`, không NAT Gateway (`$0`), gắn tag `Project`/`Owner`.
  * Lưu 5 ảnh minh chứng (`04a`, `04b`, `05a`, `05b`, `05c`).
* Trạng thái: `[x] Hoàn thành`

### 7. Viết và kiểm thử khung IaC (CloudFormation YAML) và chốt tuần 1
* Ngày: `11/12/2026`
* Thời lượng: `1.5 giờ`
* Nội dung đã làm:
  * Viết khung CloudFormation `infra/template.yaml` với 4 tham số (`Environment`, `ExistingLabRoleArn`, `Project`, `Owner`), không tạo IAM Role mới.
  * Upload và triển khai thành công stack `fooddelivery-foundation-dev` (`CREATE_COMPLETE` 4 tài nguyên: `OrderEventsTopic`, `OrderWorkflowSkeleton`, `WsPushDeadLetterQueue`, `WsPushQueue` dùng `LabRole`).
  * Xóa stack kiểm chứng cleanup (`DELETE_COMPLETE`), lưu 2 ảnh minh chứng `06a-iac-stack-create.jpg` và `06b-iac-stack-cleanup.png`.
  * Rà soát toàn bộ link/file trong `week1.md`, `README.md`, `docs/design/` và hoàn thiện khai báo AI hỗ trợ.
* Trạng thái: `[x] Hoàn thành`

## Tổng kết giờ làm tuần 1
* Tổng giờ thực tế: `9.5 / 10.0 giờ` *(đạt và vượt mức tối thiểu 8.0 giờ/tuần)*
