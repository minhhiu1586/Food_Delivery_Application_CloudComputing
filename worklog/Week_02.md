# Worklog Tuần 2

* Sinh viên thực hiện: Nguyễn Minh Hiếu (MSSV: `24110211`)
* Đề tài: Food delivery application: real-time order status tracking
* Lớp học phần: Điện toán đám mây (`261CLCO332779_01`)
* Mục tiêu thời gian: 10.0 giờ (tối thiểu 8.0 giờ thực tế)
* Tổng thời gian thực tế tuần 2: `10.0 giờ`

## Nhật ký thực hiện

### 1. Lập kế hoạch tuần 2 và viết, triển khai 5 hàm Lambda nghiệp vụ (Mốc 1)
* Ngày: `17/12/2026`
* Thời lượng: `2.5 giờ`
* Nội dung đã làm:
  * Lập kế hoạch chi tiết tuần 2 tại `week2.md`, bám sát nhận xét giảng viên sau tuần 1 (bổ sung tổng số giờ, gắn link từng commit cụ thể và chạy sớm Load Test 500 client).
  * Viết 5 hàm Lambda Python 3.13 trong `code/Week_02/`: `ws_dispatcher.py`, `prepare_task.py`, `submit_transition.py`, `commit_transition.py`, `broadcast.py`.
  * Triển khai 5 hàm lên `us-east-1` bằng `LabRole` (`arn:aws:iam::533267012003:role/LabRole`), gắn tag `Project=FoodDeliveryRealtime`, `Owner=24110211`, và tạo SQS Event Source Mapping từ `fooddelivery-ws-push-queue` vào `fooddelivery-broadcast` (BatchSize `10`, UUID `7fb1d0fc-9a27-4425-aa8c-ae12de0780b7`).
  * Chụp minh chứng `evidence/Week_02/01-lambda-functions-list.jpg`.
* Commit: [5669e25](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/5669e25c41ae59941b36a500ea92ab6ef9a7bef2)
* Trạng thái: `[x] Hoàn thành`

### 2. Hoàn thiện Step Functions State Machine và nối API Gateway WebSocket (Mốc 2 & 2b)
* Ngày: `17/12/2026`
* Thời lượng: `2.0 giờ`
* Nội dung đã làm:
  * Viết định nghĩa ASL hoàn chỉnh `config/Week_02/order_workflow.asl.json` cho State Machine Standard `fooddelivery-order-workflow` (đủ 4 trạng thái `PLACED -> ACCEPTED -> DELIVERING -> COMPLETED`, 3 bước `.waitForTaskToken`, `Retry` và `Catch` sang `CancelledTimeoutFallback` / `FailedFallback`).
  * Chuyển tích hợp 3 route `$connect`, `$disconnect`, `$default` của API Gateway WebSocket `fooddelivery-ws` (`84pukm2ngk`) sang `fooddelivery-ws-dispatcher`, cấp quyền invoke và deploy lại stage `dev`.
  * Tạo mẫu payload kiểm thử `samples/Week_02/ws_payloads.json` và chụp 6 ảnh minh chứng `02a` đến `02f`.
* Commit: [351dc92](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/351dc92c34164fe63528fc6a442383ede32a74ca), [08bbf0c](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/08bbf0cb5f5ec096fc325937b850ceee46da2d60)
* Trạng thái: `[x] Hoàn thành`

### 3. Xây dựng giao diện Customer/Courier và kiểm thử TC-03 đến TC-06 (Mốc 3a, 3b, 3c)
* Ngày: `17/12/2026`
* Thời lượng: `2.0 giờ`
* Nội dung đã làm:
  * Xây dựng 2 trang web HTML/JS thuần `code/Week_02/customer.html` và `code/Week_02/driver.html`, tải lên S3 bucket `fooddelivery-web-24110211` (giữ Block Public Access và mã hóa SSE-S3).
  * Chạy kiểm thử E2E `TC-03` trên đơn `ORD-20261217-5C51A2`: luồng chạy đủ 4 trạng thái (`version` tăng `1 -> 4`, latency `841 ms`), Step Functions `ORD-20261217-5C51A2-f06607` đạt `Succeeded`, DynamoDB khớp trạng thái và nhận đủ 3 email SNS.
  * Chạy kiểm thử ca biên trên đơn `ORD-20261217-3D3BCC`: `TC-04` (2 tài xế `D001`/`D002` tranh nhận đơn cùng `version=1` trả `200 OK` và `409 Conflict`), `TC-05` (gửi lặp `eventId = evt-21022ea9-3a5` trả `200 IDEMPOTENT`), `TC-06` (`customer` gửi `ACCEPTED` và `D002` gửi `DELIVERING` đều bị chặn `403 Forbidden`).
  * Lưu 14 ảnh minh chứng (`03a` đến `03i` và `04a` đến `04e`).
* Commit: [6e57145](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/6e5714558c8cbfacfcc7fd13148c0542abd83a57), [8ba4ca0](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/8ba4ca015fff9797c9eea1b836295ca97569ec94), [84622f0](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/84622f09182599304977477dbe1ed3e8f8b2f7f1)
* Trạng thái: `[x] Hoàn thành`

### 4. Viết script và chạy Load Test sớm 100 -> 300 -> 500 clients, 1.000 sự kiện (Mốc 4a, 4b, 4c)
* Ngày: `17/12/2026`
* Thời lượng: `2.5 giờ`
* Nội dung đã làm:
  * Viết script Python bất đồng bộ `code/Week_02/load_test_ws.py` (`asyncio` + `websockets`), xử lý lỗi proxy cục bộ chặn WebSocket upgrade (`proxy=None`) và tắt tạm `ENABLE_SNS_NOTIFY` trong lúc đo tải.
  * Chạy đủ 3 mức tải tăng dần trên `us-east-1`:
    * `100` clients / `200` events: `100/100` kết nối, `2.000/2.000` tin (`0.00%` lỗi), `205.35 msg/s`, `p50=1712 ms`, `p95=3951.6 ms`, `p99=5550.15 ms`, `DLQ=0`.
    * `300` clients / `500` events: `300/300` kết nối, `5.994/6.000` tin (`0.10%` lỗi), `197.64 msg/s`, `p50=693 ms`, `p95=1432 ms`, `p99=1917.35 ms`, `DLQ=0`.
    * `500` clients / `1.000` events: `500/500` kết nối, `9.984/10.000` tin (`0.16%` lỗi), `243.29 msg/s`, `p50=755 ms`, `p95=1575 ms`, `p99=2110 ms`, `DLQ=0`.
  * Lưu kết quả vào `samples/Week_02/load_test_results.json` và chụp CloudWatch Metrics của `fooddelivery-broadcast` (`2.320` invocations, `0` lỗi, `0` throttle, `100%` success rate) cùng API Gateway Dashboard (`05a`, `05b`).
* Commit: [3213548](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/321354801a9c91cd482ada86fb1f6463f57cc617), [666b1b8](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/666b1b8eabdf303e2290b7693302508054661d7d), [3b71a90](https://github.com/minhhiu1586/Food_Delivery_Application_CloudComputing/commit/3b71a90efdb99d237d762665da15032ee66049e9)
* Trạng thái: `[x] Hoàn thành`

### 5. Kiểm tra chi phí, tổng hợp minh chứng và hoàn thiện báo cáo tuần 2 (Mốc 5)
* Ngày: `18/12/2026`
* Thời lượng: `1.0 giờ`
* Nội dung đã làm:
  * Kiểm tra AWS Console Home (Cost and Usage): chi phí tháng hiện tại `$0.00`, dự báo cuối tháng `$0.00`, lưu ảnh `evidence/Week_02/06-week2-cost-check.png`.
  * Đối chiếu toàn bộ 24 ảnh minh chứng trong `evidence/Week_02/`, cập nhật đầy đủ tổng số giờ (`10.0 giờ`) và link từng commit cụ thể vào `week2.md` và `worklog/Week_02.md`.
* Trạng thái: `[x] Hoàn thành`

## Tổng kết giờ làm tuần 2

| Hạng mục | Giờ làm |
| :--- | :---: |
| Mốc 1: Kế hoạch tuần 2 & 5 hàm Lambda nghiệp vụ + SQS Trigger | 2.5h |
| Mốc 2: Step Functions ASL & API Gateway WebSocket | 2.0h |
| Mốc 3: Giao diện Customer/Courier & Kiểm thử TC-03 đến TC-06 | 2.0h |
| Mốc 4: Script & Chạy Load Test 100/300/500 clients, 1.000 events | 2.5h |
| Mốc 5: Kiểm tra chi phí, tổng hợp minh chứng & Báo cáo tuần 2 | 1.0h |
| **Tổng cộng** | **10.0h** |
