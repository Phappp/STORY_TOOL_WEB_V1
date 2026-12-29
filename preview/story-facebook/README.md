# SStoryTool × FBPageManager

Bản thiết kế tương tác dùng dữ liệu giả trong bộ nhớ của một tab. Tải lại trang để đặt lại. Mở index.html trực tiếp hoặc chạy lệnh sau từ thư mục gốc của SStoryTool rồi truy cập [bản thử](http://127.0.0.1:8770/).

```powershell
.\.venv\Scripts\python.exe -m http.server 8770 --bind 127.0.0.1 --directory preview/story-facebook
```

## Trải nghiệm Content Studio

Mở **Khám phá** trên thanh đầu trang để tìm theo tên tính năng hoặc lệnh. Có 65 lối tắt đến 19 màn hình và các hộp thoại, gồm 19 nhóm thao tác SStoryTool và 46 mục FBPageManager. Xem [bảng kiểm kê FBPageManager](./kiem-ke.html) để phân biệt chức năng đang có với giới hạn của công cụ gốc.

- **Sản xuất** — Chọn Tạo story, trích thử dữ liệu, chạy B0–B4 rồi mở Hàng đợi. Tạm dừng, tiếp tục, sửa bài lỗi. Mở Stories để lọc, chọn hàng loạt, kiểm tra trùng và xem từng bước.
- **Đăng theo lịch** — Chọn Tạo story → Lưu và lên lịch → Xem trước → Xác nhận lịch. Bản Facebook giữ caption riêng. Thử trùng giờ trên cùng Trang hoặc chọn Reel chưa đủ điều kiện.
- **Đối soát** — Mở bài 10:30 trong Lịch đăng → Mô phỏng đến giờ đăng. Chọn Chưa rõ kết quả rồi xác minh trong Lịch sử. Hoặc chọn Lỗi kết nối và mở lại bài để xác nhận trước khi lập lại lịch.
- **Phân phối** — Mở Tài khoản và Fanpage để xem phạm vi. Từ Kho nguồn, thử phân bổ, đặt lịch, chạy một chu kỳ Autopost, xem Follow-up và Auto Repost.
- **Vận hành** — Thử Báo cáo, Đồng bộ, Cấu hình và Bảo trì. Có thể chuyển workspace và thử chỉnh preset trong tab hiện tại.

## Giới hạn của bản thử

Ứng dụng dùng dữ liệu mẫu trong bộ nhớ. Tải lại trang để trở về trạng thái ban đầu. Không nhập khóa hoặc thông tin tài khoản thật. Chỉ thao tác tải xuống mới xuất tệp mẫu ra máy. Giao diện không kết nối hai ứng dụng, không gửi dữ liệu đến dịch vụ bên ngoài và không hẹn tác vụ nền. Ảnh là minh họa. AI, âm thanh, dựng video, đăng bài, tương tác, đồng bộ và sao lưu đều là mô phỏng.

## Phương án triển khai sau khi duyệt

Giữ hai dự án độc lập và dùng SStoryTool làm giao diện chung. Tách hàng đợi sản xuất B0–B4, lịch từng bài và Autopost. Từng Trang có trạng thái đăng riêng. Mỗi chức năng phụ thuộc vào khả năng thực tế của FBPageManager.

| Thành phần | Trách nhiệm |
| --- | --- |
| SStoryTool | Quản lý story gốc, preset, caption, ảnh, SEO và video |
| Bộ kết nối cục bộ đề xuất | Đọc danh sách Trang, lưu bản duyệt, lịch và khóa chống trùng, đồng bộ kết quả |
| FBPageManager | Kiểm tra phạm vi, nguồn, profile, tạo bài theo Trang, thực hiện đăng và xác minh |
| Lịch sử | Phân biệt kết quả theo workspace, story, Trang và bản duyệt. Hiển thị liên kết khi có |

### Hợp đồng dữ liệu đề xuất

- Đọc caption.txt B1 cho text. Dùng bản sao image.png B2 cho media khi đăng Feed ảnh. Feed chữ dùng media rỗng. Cho phép sửa caption và nhãn AI trên bản nháp. Giữ nguyên seo.md B3 và URL bài website.
- Chỉ nhận video B4 khi FBPageManager xác nhận nguồn. Giữ nguyên publish_block_reason, kiểm tra phạm vi Trang và chặn crosspost. Không giả mạo nguồn, dùng cờ của ứng dụng khác hay coi video B4 mặc nhiên hợp lệ.
- Lưu lịch riêng theo múi giờ Asia/Ho_Chi_Minh, khóa theo máy quản lý, workspace, story và Page ID. Lưu mã phiên bản nội dung đã duyệt, thời điểm, định dạng, trạng thái, thư mục bài và kết quả. Không ghi token hoặc sao chép hồ sơ trình duyệt.
- Mỗi lịch gắn đúng một Trang. Chụp lại nội dung khi duyệt. Nếu đổi Trang, caption, media hoặc giờ, cần duyệt lại trước khi chạy. Không đổi toàn bộ story sang posted nếu chỉ một Trang đăng thành công.
- Lịch theo từng story là chức năng mới. Lịch autopost hiện có của FBPageManager dùng nguồn riêng. Không đưa story vào lô autopost, không tạo bài ready trước giờ, tránh để lệnh đăng hàng loạt lấy nhầm.
- Đến giờ, bộ kết nối kiểm tra máy quản lý, quyền, nguồn, trạng thái và khóa theo tài khoản. Dùng cơ chế đăng hiện có cho đúng một bài đã duyệt. Nếu máy tắt làm quá giờ, chuyển sang chờ duyệt lại. Hủy lịch chỉ được thực hiện trước khi giao bài.
- Đối chiếu post.json, log.csv và kết quả verify. Với posting bị ngắt, lỗi chưa rõ kết quả hoặc posted chưa xác minh, khóa đăng lại đến khi đối soát. Không tự đăng lần hai. Tách lịch đã duyệt và lịch sử thực thi.
- Bắt đầu bằng đọc danh sách Trang và trạng thái. Chỉ mô phỏng Feed ảnh và chữ cho đến khi công cụ gốc hỗ trợ. Với Reel, cần kiểm tra nguồn hợp lệ và duyệt đúng bài, Trang và lịch trước khi cho phép đăng.

## Điểm đối chiếu trong mã nguồn

- SStoryTool dùng tools/fb_streamlit/stories.py để quản lý file story và tools/fb_streamlit/grid_actions.py để xử lý hàng đợi.
- FBPageManager dùng tools/fbpm.py với cmd_new, _validate, publish_block_reason, post_one, cmd_verify. tools/autopost.py quản lý lịch tự động riêng. Không dùng post --dry-run trong preview vì thao tác này vẫn có thể gọi trình duyệt và ghi nhật ký.
