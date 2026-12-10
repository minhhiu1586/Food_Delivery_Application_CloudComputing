# Kiểm tra môi trường AWS Learner Lab và LabRole

* Thời điểm kiểm tra: `11/12/2026 00:54 - 01:05 (UTC+07:00)`
* Sinh viên thực hiện: Nguyễn Minh Hiếu (`24110211`)

## 1. Thông tin tài khoản và Region

* Account ID: `533267012003` (`5332-6701-2003`)
* IAM Session User: `arn:aws:sts::533267012003:assumed-role/voclabs/user5751587=24110211@student.hcmute.edu.vn`
* Region chính đã chốt: `us-east-1` (United States - N. Virginia), nằm trong danh sách cho phép (`us-east-1` / `us-west-2`).

## 2. Thông tin LabRole và quyền hạn

* LabRole ARN: `arn:aws:iam::533267012003:role/LabRole`
* LabInstanceProfile ARN: `arn:aws:iam::533267012003:instance-profile/LabInstanceProfile`
* Maximum session duration: `1 hour`
* Quyền gắn sẵn: 7 policies (4 AWS managed policies và 3 Customer managed policies do AWS Academy Learner Lab cấp sẵn cho account `533267012003`).
* Ràng buộc quan sát thực tế:
  * Khi mở phần *Generate policy based on CloudTrail events* trong IAM Console xuất hiện thông báo `Access denied to access-analyzer:ListPolicyGenerations` (đây là giới hạn mặc định của Learner Lab, không ảnh hưởng đến việc dùng `LabRole`).
  * Toàn bộ Lambda, Step Functions, API Gateway và CloudFormation/SAM sẽ truyền trực tiếp `arn:aws:iam::533267012003:role/LabRole`, không tạo IAM User hoặc IAM Role mới.

## 3. Baseline chi phí ban đầu

* Current month cost (tháng 12/2026): `$0.00`
* Forecasted month end: `$0.00`
* Chiến lược kiểm soát chi phí: dùng hoàn toàn kiến trúc Serverless (DynamoDB On-Demand, Lambda, API Gateway WebSocket, Step Functions, SQS, SNS, S3), không tạo EC2 và không tạo NAT Gateway trong VPC nền tảng.

## 4. Ảnh minh chứng

* Console Home (Account ID, Region `us-east-1`, chi phí `$0.00`): `evidence/Week_01/01a-console-account-cost.jpg`
* IAM `LabRole` Summary (ARN, Creation date `UTC+07:00`, Policies): `evidence/Week_01/01-lab-context-and-role.png`
