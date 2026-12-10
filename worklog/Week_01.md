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
  * Viết báo cáo kiểm tra `docs/design/lab-check.md` và lưu ảnh minh chứng `evidence/Week_01/01-lab-context-and-role.png`, `evidence/Week_01/01a-console-account-cost.jpg`.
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
* Trạng thái: `[ ] Chưa làm`

### 5. Dựng WebSocket API và Lambda nền
* Trạng thái: `[ ] Chưa làm`

### 6. Dựng Step Functions PoC, SNS, SQS/DLQ và VPC
* Trạng thái: `[ ] Chưa làm`

### 7. Viết và validate khung IaC (SAM/CloudFormation)
* Trạng thái: `[ ] Chưa làm`

## Tổng kết giờ làm tuần 1
* Tổng giờ thực tế: `3.0 / 10.0 giờ` *(cập nhật sau mỗi bước)*
