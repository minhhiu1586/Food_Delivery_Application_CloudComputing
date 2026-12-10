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
* Viết khung IaC (CloudFormation YAML) tại [infra/template.yaml](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/infra/template.yaml) với các tham số `Environment`, `ExistingLabRoleArn`, `Project`, `Owner`; validate, deploy thử stack `fooddelivery-foundation-dev` (không tạo IAM Role mới) và kiểm tra cleanup.
* Kết quả thực tế: Đã xác minh môi trường Learner Lab (`Account ID: 533267012003`, region `us-east-1`, `LabRole ARN: arn:aws:iam::533267012003:role/LabRole`, chi phí `$0.00`), xác nhận SNS Email (`24110211@student.hcmute.edu.vn` - `Confirmed`), tạo SQS `fooddelivery-ws-push-queue` nối DLQ `fooddelivery-ws-push-dlq` (`maxReceiveCount=3`), chạy thành công 3 kịch bản Step Functions (`tc01-pass-poc`, `tc02-invoke-lambda-poc`, `tc03-callback-timeout-fallback` đúng 45.129s chuyển sang `CancelledTimeoutFallback`), dựng VPC `fooddelivery-vpc-vpc` (`vpc-00be17b89c495b29a`) 2 Subnet trên `us-east-1a`/`us-east-1b` không NAT Gateway, và triển khai thành công CloudFormation Stack `fooddelivery-foundation-dev` (`CREATE_COMPLETE` 4 tài nguyên bằng `LabRole`, sau đó xóa sạch `DELETE_COMPLETE`). Minh chứng: [04a-stepfunctions-3-executions.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/04a-stepfunctions-3-executions.jpg), [04b-stepfunctions-callback-fallback.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/04b-stepfunctions-callback-fallback.png), [05a-sns-confirmed.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/05a-sns-confirmed.png), [05b-sqs-and-dlq.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/05b-sqs-and-dlq.png), [05c-vpc-2-subnets.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/05c-vpc-2-subnets.jpg), [06a-iac-stack-create.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/06a-iac-stack-create.jpg), [06b-iac-stack-cleanup.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/06b-iac-stack-cleanup.png).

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
* CloudFormation Stack `fooddelivery-foundation-dev` triển khai thành công (`CREATE_COMPLETE` 4 tài nguyên bằng `LabRole`): [06a-iac-stack-create.jpg](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/06a-iac-stack-create.jpg)
* CloudFormation Stack `fooddelivery-foundation-dev` xóa sạch sau khi kiểm thử (`DELETE_COMPLETE`): [06b-iac-stack-cleanup.png](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/blob/main/evidence/Week_01/06b-iac-stack-cleanup.png)


### 2.3. Tài liệu thiết kế và sơ đồ kiến trúc
* Sơ đồ kiến trúc và luồng trạng thái (`Diagram/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/Diagram
* Tài liệu thiết kế (`docs/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/docs (gồm `lab-check.md`, `schema.md`, `test-plan.md` cho load test 500 client)

### 2.4. Mã nguồn kiểm thử nền
* Lambda và web kiểm thử (`code/Week_01/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/code/Week_01 (gồm `lambda_ws_foundation.py`, `lambda_echo.py`, `index.html`, `test_websocket.html`)

### 2.5. Cấu hình Step Functions và IaC
* Step Functions ASL (`config/Week_01/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/config/Week_01
* Khung CloudFormation YAML (`infra/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/infra

### 2.6. Dữ liệu mẫu kiểm thử
* JSON mẫu test Lambda, DynamoDB, Step Functions (`samples/Week_01/`): https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/tree/main/samples/Week_01 (gồm `test_connect.json`, `test_disconnect.json`, `order_sample.dynamodb.json`, `sfn_execution_input.json`)


## 3. AI hỗ trợ

### Google Antigravity — Gemini 4 Neon

**PROMPT**
> Giả sử bạn là giảng viên Điện toán đám mây đang hướng dẫn mình làm đồ án "Food delivery application: real-time order status tracking" (nhóm 1 người, đợt 2 HK1 2026-2027). Hiện tại là tuần 1, mình cần lập kế hoạch chi tiết, thiết kế kiến trúc đáp ứng yêu cầu cốt lõi (Step Functions dùng LabRole, API Gateway WebSocket, Lambda, DynamoDB, SNS, S3, VPC) và chuẩn bị nền tảng cho 4 yêu cầu nâng cao (load test >= 500 client / 1.000 event, CloudWatch Dashboard & SNS Alarms, SQS/DLQ + Step Functions fallback + DR Plan, IaC đa môi trường & Observability). Hãy giúp mình lên khung công việc tuần 1, cấu trúc thư mục GitHub và gợi ý mẫu cấu hình PoC để tham khảo.

**AI TẠO RA**
* Đề xuất cấu trúc thư mục repository tối ưu cho nhóm 1 người (`Diagram/`, `docs/design/`, `code/Week_01/`, `config/Week_01/`, `infra/`, `samples/Week_01/`, `evidence/Week_01/`, `worklog/`) và lộ trình chia nhỏ commit theo từng đầu việc.
* Gợi ý kiến trúc Serverless thời gian thực gồm S3 (tài nguyên tĩnh), API Gateway WebSocket (`$connect`, `$disconnect`, `$default`, `@connections`), Lambda xử lý & điều phối, Step Functions Standard chờ callback (`.waitForTaskToken`), 3 bảng DynamoDB (`Orders`, `Connections` có GSI `ByOrderId` & TTL `expiresAt`, `WorkflowTasks`), SQS + Dead-Letter Queue (retry WebSocket lỗi tối đa 3 lần), SNS Standard và CloudWatch Dashboard/Alarms.
* Đề xuất vòng đời 4 trạng thái đơn hàng (`PLACED` -> `ACCEPTED` -> `DELIVERING` -> `COMPLETED`) kèm 2 nhánh fallback (`CANCELLED_TIMEOUT`, `FAILED`) và cơ chế chống tranh chấp bằng `version` (Conditional Write), chống trùng bằng `eventId`.
* Gợi ý các đoạn mã kiểm thử nền tảng (PoC) để tham khảo: `lambda_ws_foundation.py`, `test_websocket.html`, `lambda_echo.py`, 3 file ASL mẫu (`01_pass_poc.asl.json`, `02_invoke_lambda_poc.asl.json`, `03_callback_fallback_poc.asl.json`) và khung CloudFormation `infra/template.yaml` dùng tham số `ExistingLabRoleArn`.
* Hướng dẫn danh sách tài nguyên cần dựng trên AWS Learner Lab (`us-east-1`, `LabRole`, gắn tag `Project = FoodDeliveryRealtime`, `Owner = 24110211`) và tiêu chuẩn chụp ảnh minh chứng không cắt (thấy Account ID, Region, thời gian).

**SV ĐÃ SỬA**
* Biên tập và rút gọn lại toàn bộ nội dung `week1.md` và `README.md` cho ngắn gọn, đúng trọng tâm tuần 1; loại bỏ các bảng chia ngày/lộ trình 4 tuần thừa và chuẩn hóa văn phong báo cáo cá nhân.
* Điều chỉnh lại sơ đồ kiến trúc và sơ đồ trạng thái sang bố cục ngang đen trắng tối giản (tách biệt với bố cục dọc của bài tham khảo) để thể hiện rõ luồng dữ liệu và khối `AWS Cloud (us-east-1 | LabRole)`.
* Trực tiếp thao tác trên AWS Academy Learner Lab: hoàn thành kiểm tra môi trường (`Account ID: 533267012003`, `LabRole ARN`, chi phí `$0.00`), tự tạo và kiểm tra từng tài nguyên thực tế trên AWS Console (3 bảng DynamoDB On-Demand + GSI `ByOrderId` + TTL `expiresAt`, S3 Bucket `fooddelivery-web-24110211` + SSE-S3, Lambda `fooddelivery-ws-foundation` & `fooddelivery-echo-poc`).
* Trực tiếp triển khai WebSocket API `fooddelivery-ws` (`wss://84pukm2ngk.execute-api.us-east-1.amazonaws.com/dev/`) và kiểm thử thành công luồng `$connect` -> `ping`/`pong` -> `$disconnect`.
* Trực tiếp xác nhận Email Subscription SNS (`24110211@student.hcmute.edu.vn`), tạo SQS + DLQ (`maxReceiveCount = 3`), chạy đủ 3 kịch bản Step Functions (`tc01-pass-poc`, `tc02-invoke-lambda-poc`, `tc03-callback-timeout-fallback` quan sát timeout 45.129s chuyển sang `CancelledTimeoutFallback`), dựng VPC `fooddelivery-vpc-vpc` 2 Subnet không NAT Gateway.
* Trực tiếp upload `infra/template.yaml` lên CloudFormation Console triển khai stack `fooddelivery-foundation-dev` (`CREATE_COMPLETE` 4 tài nguyên bằng `LabRole`, xác nhận không sinh IAM Role mới), sau đó xóa stack kiểm chứng cleanup (`DELETE_COMPLETE`).
* Tự rà soát, đối chiếu toàn bộ 11 ảnh minh chứng không cắt với nội dung báo cáo, quản lý và gộp gọn lịch sử commit bằng tiếng Việt trên GitHub.
