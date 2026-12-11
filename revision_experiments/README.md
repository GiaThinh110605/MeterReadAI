# Thực nghiệm bổ sung khi chỉnh sửa bài báo SSRC (12/2026)

Thư mục này gom các notebook **đã chạy kèm output** và file kết quả của những thực nghiệm làm thêm theo góp ý của phản biện B và C cho bài *"MeterReadAI: Phân đoạn vùng số và nhận dạng chỉ số đồng hồ nước bằng YOLO và CRNN"*. Các notebook chạy trên Kaggle, nên đường dẫn dữ liệu trong notebook có dạng `/kaggle/input/...`. Số liệu dưới đây khớp với bản bài báo đã chỉnh sửa.

| Thư mục | Notebook | Nội dung | Kết quả chính | Vị trí trong bài |
| :--- | :--- | :--- | :--- | :--- |
| [`01_crnn_huan_luyen_lai`](01_crnn_huan_luyen_lai) | `CRNN_HuanLuyenLai_BanDau.ipynb`, `CRNN_HuanLuyenLai_MoRong.ipynb` | Sửa lỗi mất mát xác thực (trước đây chỉ tính trên batch cuối); mất mát, SA, CER xác thực tính trên toàn bộ tập xác thực; lịch cosine, cắt chuẩn gradient, tăng cường nhẹ; chọn checkpoint theo SA xác thực, patience 30 | Phiên ban đầu (2.400 ảnh test): epoch 147, SA 95,96%, CER 0,98%. Phiên mở rộng (2.669 ảnh test): epoch 74, SA 89,96%, CER 3,71% | Mục III-E, IV-E, Bảng VIII |
| [`02_do_nhay_rw_rh_D3`](02_do_nhay_rw_rh_D3) | `KhaoSat_rw_rh_D3.ipynb` | Khảo sát độ nhạy của Asymmetric Inner-CIoU trên D3: 6 cặp (r_w, r_h), mỗi cặp 3 seed, giữ nguyên cấu hình huấn luyện D3 | Mask mAP50–95 test 0,886–0,890; Welch p ≥ 0,27 so với cặp (0,70; 0,85) | Mục IV-B |
| [`03_danh_gia_dau_cuoi_D3`](03_danh_gia_dau_cuoi_D3) | `DanhGiaDauCuoi_D3.ipynb` | Đánh giá đầu cuối trên 125 ảnh test D3 với 6 cấu hình phân đoạn; tinh chỉnh CRNN phiên mở rộng trên 5.328 vùng cắt từ ảnh huấn luyện D3, xoay vùng cắt bị dựng đứng; cách đọc được chọn trên 124 ảnh xác thực | Đúng phần nguyên 65,6–72,0%, khớp chuỗi theo độ dài nhãn 32,8–37,6%, CER 19,32–21,52%; Tesseract đúng phần nguyên tối đa 0,8% | Mục IV-F, Bảng IX |
| [`04_nan_phoi_canh`](04_nan_phoi_canh) | `NanPhoiCanh_D3.ipynb` | Nắn phối cảnh vùng cắt (tứ giác xấp xỉ từ bao lồi mặt nạ, đổi về 200 × 60 điểm ảnh) trên D3; Mask mAP trên tập con D3 và ảnh Việt Nam sau khi bỏ ảnh gần trùng | D3 test: nắn cho 68,0–77,6% đúng phần nguyên, 20,0–25,6% khớp chuỗi (không được chọn trên tập xác thực). Ảnh Việt Nam bỏ d ≤ 10: Mask mAP50–95 0,671 / 0,739 / 0,753 | Mục IV-D, IV-F |
| [`05_danh_gia_dau_cuoi_VietNam`](05_danh_gia_dau_cuoi_VietNam) | `DanhGiaDauCuoi_VietNam.ipynb` | Lấy nhãn chuỗi cho 24 ảnh xác thực và 24 ảnh test Việt Nam (khớp 48/48 ảnh); chọn 1 trong 9 tổ hợp (3 CRNN × 3 cách cắt) trên tập xác thực | Test: SA 45,8–62,5%, CER 9,77–13,80%; nắn phối cảnh cải thiện có ý nghĩa với mô hình đóng băng mô-đun 0–8 (McNemar p = 0,016) | Mục IV-F, Bảng X |
| [`06_kiem_tra_bang_VII`](06_kiem_tra_bang_VII) | `KiemTra_BangVII.ipynb` | Tái lập Bảng VII trên 24 ảnh test Việt Nam với kích thước lô 32 | Mask mAP50–95: 0,688 / 0,736 / 0,755 | Mục IV-D |
| [`07_danh_gia_bo_sung_phan_bien_C`](07_danh_gia_bo_sung_phan_bien_C) | `DanhGiaBoSung_PhanBienC.ipynb` | pHash 64 bit giữa ảnh xác thực, kiểm thử và ảnh huấn luyện cùng nguồn; chấm lại khi bỏ ảnh gần trùng; chấm lại D1 khi bỏ 445 ảnh D4 | d ≤ 8: 552/13.391 ảnh D2, 3/125 ảnh D3, 9/445 ảnh D4, 1/24 ảnh Việt Nam. D1 bỏ D4: Mask mAP50–95 0,734–0,741; D1 bỏ d ≤ 10: 0,682 | Mục III-B, IV-B, IV-F |

## Trọng số

| File | Mô tả |
| :--- | :--- |
| [`../models_baseline/crnn_after_aug/best_model.pth`](../models_baseline/crnn_after_aug/best_model.pth) | CRNN phiên mở rộng sau khi huấn luyện lại (epoch 74, MD5 `4cf35138f67a512bb1bfa5a8652f4f26`); backend dùng checkpoint này |
| [`01_crnn_huan_luyen_lai/weights/ban_dau_best_model.pth`](01_crnn_huan_luyen_lai/weights) | CRNN phiên Word-Wheel ban đầu sau khi huấn luyện lại (epoch 147) |
| [`03_danh_gia_dau_cuoi_D3/weights/crnn_d3_w100.pth`](03_danh_gia_dau_cuoi_D3/weights) | CRNN tinh chỉnh trên vùng cắt D3 (độ rộng đầu vào 100), dùng cho Bảng IX |

Trọng số của 18 lượt khảo sát r_w, r_h không được đưa vào repo (khoảng 108 MB); thư mục `02_do_nhay_rw_rh_D3/results` giữ `results.csv`, `args.yaml` và `result.json` của từng lượt.

## Ghi chú

- Lượt tinh chỉnh Tesseract bằng `tesstrain` chưa hoàn tất (bước `lstmtraining` không nạp được các tệp `.lstmf`), nên kết quả Tesseract trong bài và trong README chính là của mô hình `eng` gốc (OEM 1, PSM 7, chỉ nhận chữ số 0–9).
- Backend chưa tích hợp CRNN tinh chỉnh trên vùng cắt D3 và bước nắn phối cảnh ở Bảng X.
