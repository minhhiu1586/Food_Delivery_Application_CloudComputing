# Báo cáo tiến độ và kế hoạch tuần 1

Đề tài: Food delivery application: real-time order status tracking (Group: Domain Apps)

* Lớp học phần: Điện toán đám mây (`261CLCO332779_01`)
* Giảng viên hướng dẫn: TS. Huỳnh Xuân Phụng
* GitHub Repository (Public): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing
* Sinh viên thực hiện: Nguyễn Minh Hiếu (MSSV: `24110211`)

## 1. Mục tiêu và kết quả tuần 1

### 1.1. Mục tiêu và nội dung cần tìm hiểu

Tìm hiểu các dịch vụ AWS:
* AWS Step Functions (Standard): chạy 1 execution cho mỗi đơn hàng, dùng `.waitForTaskToken` để chờ thao tác thật từ tài xế và khách hàng thay vì dùng sleep, kèm cấu hình `Retry`/`Catch` và trạng thái fallback.
* Amazon API Gateway (WebSocket API) và AWS Lambda: quản lý kết nối hai chiều (`$connect`, `$disconnect`, `$default`), đẩy cập nhật qua `@connections`, kiểm tra quyền `customer` và `courier` ở tầng Lambda.
* Amazon DynamoDB: tạo 3 bảng ở chế độ On-Demand (`Orders`, `Connections` có GSI `ByOrderId` và TTL `expiresAt`, `WorkflowTasks`), dùng `version` (Conditional Write) để tránh ghi đè khi tranh chấp và `eventId` để bỏ trùng.
* Amazon SQS (kèm DLQ) và Amazon SNS: tách phần đẩy WebSocket qua SQS có Dead-Letter Queue để retry khi gửi lỗi; dùng SNS Standard cho thông báo email và cảnh báo CloudWatch.
* Amazon S3 và Amazon VPC: lưu trang web tĩnh (chặn public access, mã hóa SSE-S3) và tạo mạng VPC nền.

Ràng buộc trên AWS Learner Lab:
* Chỉ dùng region `us-east-1` (trong danh sách `us-east-1`/`us-west-2` được phép).
* Dùng `LabRole` có sẵn, không tạo IAM User hay IAM Role mới.
* Gắn tag `Project = FoodDeliveryRealtime` và `Owner = 24110211` cho toàn bộ tài nguyên. Không dùng EC2 hay NAT Gateway để tránh tốn phí, và dọn tài nguyên sau mỗi phiên làm việc.

Dựng thử (PoC) từng tài nguyên nền và khung IaC trên Learner Lab để kiểm tra trước khi ghép luồng chính ở tuần 2.

### 1.2. Chi tiết công việc và kết quả

#### 1. Thiết kế kiến trúc và luồng trạng thái
* Tạo GitHub Repository (`Food_Delivery_Application_CloudComputing`).
* Vẽ sơ đồ kiến trúc Serverless bằng Draw.io gồm S3, API Gateway WebSocket, Lambda, Step Functions, DynamoDB, SQS + DLQ, SNS, CloudWatch Dashboard và Alarms.
* Vẽ luồng 4 trạng thái đơn hàng (`PLACED` -> `ACCEPTED` -> `DELIVERING` -> `COMPLETED`), nhánh lỗi/timeout fallback (`FAILED` / `CANCELLED_TIMEOUT`) và cách chống race condition bằng `version`, `eventId`.
* Kết quả thực tế: Đã hoàn thành sơ đồ kiến trúc [02-architecture.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/Diagram/02-architecture.png), sơ đồ luồng trạng thái [03-workflow-design.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/Diagram/03-workflow-design.png) (kèm file gốc `.drawio`), tài liệu schema [schema.md](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/docs/design/schema.md) và kế hoạch kiểm thử/load test 500 client [test-plan.md](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/docs/design/test-plan.md).

#### 2. Cơ sở dữ liệu DynamoDB và Amazon S3
* Tạo 3 bảng DynamoDB ở chế độ On-Demand và gắn tag `Project`, `Owner`:
  * `fooddelivery-orders`: lưu thông tin đơn hàng, `status`, `version`, `updatedAt`.
  * `fooddelivery-connections`: lưu `connectionId`, `orderId`, `role` (`customer`/`courier`); thêm GSI `ByOrderId` và bật TTL trên trường `expiresAt`.
  * `fooddelivery-workflow-tasks`: lưu `taskToken` của Step Functions để gọi `SendTaskSuccess` hoặc `SendTaskFailure`.
* Tạo S3 bucket `fooddelivery-web-24110211` (bật Block Public Access, mã hóa SSE-S3, gắn tag) và tải lên file tĩnh `index.html`.
* Kết quả thực tế: Đã tạo thành công 3 bảng DynamoDB ở chế độ On-Demand (`fooddelivery-orders`, `fooddelivery-connections` có GSI `ByOrderId` và TTL `expiresAt`, `fooddelivery-workflow-tasks`) và S3 bucket `s3://fooddelivery-web-24110211` (upload thành công `index.html` 947.0 B, gắn đủ tag `Project`/`Owner`). Minh chứng: [02a-dynamodb-tables.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/02a-dynamodb-tables.png), [02b-s3-bucket-upload.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/02b-s3-bucket-upload.png).

#### 3. Giao tiếp thời gian thực (API Gateway WebSocket và Lambda)
* Tạo WebSocket API `fooddelivery-ws` với 3 route `$connect`, `$disconnect`, `$default` (stage `dev`).
* Gắn Lambda `fooddelivery-ws-foundation` (Python 3.13, dùng `LabRole`) để lưu `connectionId` vào `fooddelivery-connections` lúc `$connect`, xóa lúc `$disconnect`, trả lời `ping` -> `pong` qua `test_websocket.html` và ghi JSON log lên CloudWatch Logs.
* Kết quả thực tế: Đã triển khai thành công WebSocket API `fooddelivery-ws` (stage `dev`, endpoint `wss://84pukm2ngk.execute-api.us-east-1.amazonaws.com/dev/`) nối với Lambda `fooddelivery-ws-foundation`. Test trực tiếp trên `test_websocket.html` nhận phản hồi `pong` (`connectionId: gjaRji_v5QAYKEi1gA==`, `traceId: trace-a63d350763c9`) và ngắt kết nối sạch. Minh chứng: [03a-websocket-api-stage.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/03a-websocket-api-stage.png), [03b-websocket-ping-pong.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/03b-websocket-ping-pong.png).

#### 4. Step Functions, SQS/DLQ, SNS, VPC và khung IaC
* Kiểm tra quyền `LabRole` (`arn:aws:iam::533267012003:role/LabRole`), Account ID `533267012003`, region `us-east-1` và chi phí ban đầu (`$0.00`) vào [docs/design/lab-check.md](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/docs/design/lab-check.md).
* Tạo SNS Topic `fooddelivery-order-events` (Standard) và xác nhận Email Subscription.
* Tạo SQS Queue `fooddelivery-ws-push-queue` nối với Dead-Letter Queue `fooddelivery-ws-push-dlq` (`maxReceiveCount = 3`) để dùng cho cơ chế retry WebSocket ở tuần 2.
* Tạo State Machine Standard (`fooddelivery-order-workflow-poc`, dùng `LabRole`) và chạy thử 3 kịch bản ASL: luồng `Pass`, gọi `Task: Invoke Lambda`, và chờ `Task: Callback (.waitForTaskToken)` có `Retry`/`Catch` chuyển sang nhánh fallback khi lỗi hoặc timeout.
* Tạo VPC nền gồm 2 Subnet trên 2 AZ (`us-east-1a`, `us-east-1b`), gắn đủ tag và không tạo NAT Gateway để giữ chi phí bằng \$0.
* Viết khung IaC (SAM / CloudFormation) tại `infra/template.yaml` với các tham số `Environment`, `ExistingLabRoleArn`, `Project`, `Owner`; chạy `validate` và kiểm tra không tạo IAM Role mới.
* Kết quả thực tế: Đã xác minh môi trường Learner Lab (`Account ID: 533267012003`, region `us-east-1`, `LabRole ARN: arn:aws:iam::533267012003:role/LabRole`, chi phí `$0.00`), xác nhận SNS Email (`24110211@student.hcmute.edu.vn` - `Confirmed`), tạo SQS `fooddelivery-ws-push-queue` nối DLQ `fooddelivery-ws-push-dlq` (`maxReceiveCount=3`), chạy thành công 3 kịch bản Step Functions (`tc01-pass-poc`, `tc02-invoke-lambda-poc`, `tc03-callback-timeout-fallback` đúng 45.129s chuyển sang `CancelledTimeoutFallback`), và dựng VPC `fooddelivery-vpc-vpc` (`vpc-00be17b89c495b29a`) 2 Subnet trên `us-east-1a`/`us-east-1b` không NAT Gateway. *(Còn bước cuối: validate khung IaC tại `infra/template.yaml`).*

## 2. Chi tiết GitHub tuần 1

### 2.1. Worklog và báo cáo tuần
* Báo cáo và kế hoạch tuần 1: https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/week1.md
* Worklog tuần 1: https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/worklog/Week_01.md

### 2.2. Ảnh minh chứng tuần 1
Thư mục lưu ảnh: https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/evidence/Week_01

* Kiểm tra tài khoản, Region `us-east-1` và chi phí ban đầu (`$0.00`): [01a-console-account-cost.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/01a-console-account-cost.jpg)
* Kiểm tra IAM `LabRole` (ARN và thời gian phiên lab): [01-lab-context-and-role.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/01-lab-context-and-role.jpg)
* Sơ đồ kiến trúc Serverless tổng thể: [02-architecture.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/Diagram/02-architecture.png)
* Sơ đồ vòng đời 4 trạng thái và nhánh fallback: [03-workflow-design.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/Diagram/03-workflow-design.png)
* Danh sách 3 bảng DynamoDB (On-Demand, GSI `ByOrderId`): [02a-dynamodb-tables.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/02a-dynamodb-tables.png)
* S3 Bucket `fooddelivery-web-24110211` và kết quả upload `index.html`: [02b-s3-bucket-upload.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/02b-s3-bucket-upload.png)
* WebSocket API `fooddelivery-ws` (stage `dev`, endpoint `wss://84pukm2ngk...`): [03a-websocket-api-stage.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/03a-websocket-api-stage.png)
* Kết quả test WebSocket `$connect` -> `ping`/`pong` -> `$disconnect`: [03b-websocket-ping-pong.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/03b-websocket-ping-pong.png)
* Step Functions `fooddelivery-order-workflow-poc` chạy thành công 3 kịch bản ASL: [04a-stepfunctions-3-executions.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/04a-stepfunctions-3-executions.jpg)
* Step Functions Graph View kịch bản `.waitForTaskToken` timeout chuyển nhánh `CancelledTimeoutFallback`: [04b-stepfunctions-callback-fallback.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/04b-stepfunctions-callback-fallback.png)
* SNS Topic `fooddelivery-order-events` và Email Subscription `Confirmed`: [05a-sns-confirmed.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/05a-sns-confirmed.png)
* SQS `fooddelivery-ws-push-queue` và DLQ `fooddelivery-ws-push-dlq`: [05b-sqs-and-dlq.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/05b-sqs-and-dlq.png)
* VPC `fooddelivery-vpc-vpc` (`vpc-00be17b89c495b29a`) 2 Subnet trên `us-east-1a` và `us-east-1b`: [05c-vpc-2-subnets.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/05c-vpc-2-subnets.jpg)
* Sơ đồ kiến trúc Serverless tổng thể: [02-architecture.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/Diagram/02-architecture.png)
* Sơ đồ vòng đời 4 trạng thái và nhánh fallback: [03-workflow-design.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/Diagram/03-workflow-design.png)
* Danh sách 3 bảng DynamoDB (On-Demand, GSI `ByOrderId`): [02a-dynamodb-tables.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/02a-dynamodb-tables.png)
* S3 Bucket `fooddelivery-web-24110211` và kết quả upload `index.html`: [02b-s3-bucket-upload.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/02b-s3-bucket-upload.png)
* WebSocket API `fooddelivery-ws` (stage `dev`, endpoint `wss://84pukm2ngk...`): [03a-websocket-api-stage.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/03a-websocket-api-stage.png)
* Kết quả test WebSocket `$connect` -> `ping`/`pong` -> `$disconnect`: [03b-websocket-ping-pong.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/03b-websocket-ping-pong.png)
* Step Functions `fooddelivery-order-workflow-poc` chạy thành công 3 kịch bản ASL: [04a-stepfunctions-3-executions.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/04a-stepfunctions-3-executions.jpg)
* Step Functions Graph View kịch bản `.waitForTaskToken` timeout chuyển nhánh `CancelledTimeoutFallback`: [04b-stepfunctions-callback-fallback.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/04b-stepfunctions-callback-fallback.png)
* SNS Topic `fooddelivery-order-events` và Email Subscription `Confirmed`: [05a-sns-confirmed.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/05a-sns-confirmed.png)
* SQS `fooddelivery-ws-push-queue` và DLQ `fooddelivery-ws-push-dlq`: [05b-sqs-and-dlq.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/05b-sqs-and-dlq.png)
* VPC `fooddelivery-vpc-vpc` (`vpc-00be17b89c495b29a`) 2 Subnet trên `us-east-1a` và `us-east-1b`: [05c-vpc-2-subnets.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/05c-vpc-2-subnets.jpg)


### 2.3. Tài liệu thiết kế và sơ đồ kiến trúc
* Sơ đồ kiến trúc và luồng trạng thái (`Diagram/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/Diagram
* Tài liệu thiết kế (`docs/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/docs (gồm `lab-check.md`, `schema.md`, `test-plan.md` cho load test 500 client)

### 2.4. Mã nguồn kiểm thử nền
* Lambda và web kiểm thử (`code/Week_01/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/code/Week_01 (gồm `lambda_ws_foundation.py`, `lambda_echo.py`, `index.html`, `test_websocket.html`)

### 2.5. Cấu hình Step Functions và IaC
* Step Functions ASL (`config/Week_01/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/config/Week_01
* Khung SAM / CloudFormation (`infra/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/infra

### 2.6. Dữ liệu mẫu kiểm thử
* JSON mẫu test Lambda, DynamoDB, Step Functions (`samples/Week_01/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/samples/Week_01 (gồm `test_connect.json`, `test_disconnect.json`, `order_sample.dynamodb.json`, `sfn_execution_input.json`)


## 3. AI hỗ trợ

### Lần 1: Lập kế hoạch và khung triển khai tuần 1

**Công cụ:** ChatGPT / Google Antigravity

**PROMPT**
> Đọc repository tham khảo của đợt trước và các yêu cầu môn Điện toán đám mây đợt 2 (gồm yêu cầu cốt lõi và 4 yêu cầu nâng cao: load test 500 client / 1.000 event, CloudWatch Dashboard & SNS Alarms, SQS/DLQ + Step Functions fallback + DR Plan, IaC đa môi trường & Observability). Tôi làm nhóm 1 người, giúp tôi phân tích cấu trúc dự án phù hợp và lập kế hoạch công việc chi tiết cho tuần 1 bám sát quy định AWS Learner Lab (`us-east-1`, `LabRole`, gắn tag `Project`/`Owner`).

**AI TẠO RA**
* Phân tích cấu trúc thư mục và kiến trúc 7 thành phần của bài tham khảo đợt 15 (S3, API Gateway WebSocket, Lambda, Step Functions, DynamoDB, SNS).
* Đề xuất cấu trúc thư mục gọn cho nhóm 1 người (bỏ chia nhánh theo 2 thành viên) và lộ trình chia nhỏ commit theo từng đầu việc.
* Gợi ý bổ sung các thành phần cho yêu cầu nâng cao đợt 2: SQS + Dead-Letter Queue cho retry WebSocket, nhánh `Retry`/`Catch` fallback trong Step Functions và khung IaC dùng tham số `ExistingLabRoleArn`.
* Đề xuất danh sách 6 ảnh minh chứng tuần 1 cần chụp kèm Account ID, Region và thời gian.

**SV ĐÃ SỬA**
* Rà soát lại toàn bộ kế hoạch tuần 1, lược bỏ phần phân chia theo ngày/buổi và bảng lộ trình 4 tuần thừa ra khỏi `week1.md` để tập trung đúng vào nội dung tuần 1.
* Điền thông tin cá nhân (`Nguyễn Minh Hiếu - 24110211`), mã lớp học phần (`261CLCO332779_01`), đường dẫn GitHub thật và thống nhất quy ước commit bằng tiếng Việt có dấu.
* Tự kiểm tra cấu hình Git local, khởi tạo khung thư mục dự án, chốt tên tài nguyên AWS (`fooddelivery-orders`, `fooddelivery-connections`, `fooddelivery-workflow-tasks`, `fooddelivery-web-24110211`...) và tự kiểm soát trạng thái tiến độ thực tế (không dùng dữ liệu hay ảnh từ bài mẫu).

*(Các lần hỏi AI hỗ trợ xử lý lỗi hoặc kiểm tra cấu hình AWS trong quá trình làm thực tế ở các bước tiếp theo sẽ được ghi bổ sung tiếp tại đây theo đúng cấu trúc PROMPT / AI TẠO RA / SV ĐÃ SỬA).*
