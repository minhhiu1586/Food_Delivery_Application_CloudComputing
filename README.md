# Ứng dụng Giao đồ ăn: Theo dõi trạng thái đơn hàng theo thời gian thực

## Thông tin sinh viên và đồ án

* Môn học: Điện toán đám mây (`261CLCO332779_01`)
* Học kỳ: HK1, năm học 2026-2027 (Đợt 2)
* Giảng viên hướng dẫn: TS. Huỳnh Xuân Phụng
* Đề tài: Food delivery application: real-time order status tracking (Group: Domain Apps)
* Sinh viên thực hiện: Nguyễn Minh Hiếu (MSSV: `24110211`)

## Các thành phần chính trong kiến trúc

1. Amazon S3 (Static Web Hosting): lưu trữ giao diện web tĩnh cho khách hàng đặt món và tài xế cập nhật trạng thái.
2. Amazon API Gateway (WebSocket API): kênh kết nối hai chiều (`$connect`, `$disconnect`, `$default`) nhận yêu cầu từ trình duyệt và đẩy cập nhật trạng thái qua `@connections`.
3. AWS Lambda (Xử lý yêu cầu và Workflow): xác thực quyền (`customer`/`courier`), kiểm tra dữ liệu trên DynamoDB, lưu `taskToken`, gọi `SendTaskSuccess`/`SendTaskFailure` tới Step Functions và đẩy thông báo.
4. AWS Step Functions (Standard): điều phối vòng đời đơn hàng (`PLACED` -> `ACCEPTED` -> `DELIVERING` -> `COMPLETED`) bằng cơ chế chờ callback (`.waitForTaskToken`) kèm `Retry`/`Catch` fallback.
5. Amazon DynamoDB: lưu trữ tập trung 3 bảng chế độ On-Demand (`Orders`, `Connections` có GSI `ByOrderId` và TTL `expiresAt`, `WorkflowTasks`).
6. Amazon SQS (kèm DLQ) và Amazon SNS: SQS + Dead-Letter Queue tách luồng đẩy WebSocket và retry khi gửi lỗi; SNS Standard gửi email thông báo và cảnh báo từ CloudWatch.
7. Amazon CloudWatch và IaC (SAM/CloudFormation): theo dõi active connections, lỗi Step Functions, Lambda throttling qua Dashboard/Alarms và triển khai hạ tầng đa môi trường bằng `LabRole`.

## Cấu trúc thư mục

```text
Food_Delivery_Application_CloudComputing/
├── README.md           # Giới thiệu đề tài, kiến trúc và kế hoạch 4 tuần
├── week1.md            # Báo cáo tiến độ và kế hoạch tuần 1
├── Diagram/            # Sơ đồ kiến trúc và vòng đời trạng thái đơn hàng
├── docs/               # Tài liệu kiểm tra Lab, schema DynamoDB và kế hoạch test
├── code/               # Mã nguồn Lambda và giao diện Web theo từng tuần
├── config/             # Cấu hình Step Functions (.asl.json)
├── infra/              # Mẫu IaC (SAM / CloudFormation)
├── samples/            # Dữ liệu JSON mẫu kiểm thử Lambda, DynamoDB, Step Functions
├── evidence/           # Ảnh chụp màn hình AWS Console/CLI và log minh chứng
└── worklog/            # Nhật ký công việc hàng tuần
```

## Kế hoạch 4 tuần

* Tuần 1: Khảo sát dịch vụ, kiểm tra `LabRole`, thiết kế kiến trúc, dựng hạ tầng nền (VPC, DynamoDB, S3, WebSocket, Step Functions PoC, SNS, SQS/DLQ), viết khung IaC và gắn tag `Project`/`Owner`.
* Tuần 2: Triển khai các hàm Lambda lõi, hoàn thiện State Machine callback và nhánh fallback, tích hợp SQS/DLQ, xây dựng giao diện khách hàng/tài xế và kiểm thử từng thành phần.
* Tuần 3: Tích hợp luồng end-to-end, hoàn thiện IaC đa môi trường, dựng CloudWatch Dashboard + SNS Alarms, bổ sung structured logs/trace 1 đơn hàng và tài liệu DR Plan.
* Tuần 4: Load test tối thiểu 500 client kết nối đồng thời và 1.000 sự kiện trạng thái, tối ưu chi phí, dọn dẹp tài nguyên, hoàn thiện báo cáo và video demo tối đa 10 phút.
