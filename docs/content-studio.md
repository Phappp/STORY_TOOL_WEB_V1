# Content Studio

Ứng dụng chính chạy ở [cổng 8501](http://127.0.0.1:8501/?view=overview). [Bản thử ở cổng 8770](http://127.0.0.1:8770/) chỉ dùng dữ liệu mẫu.

## Chạy trên máy

Trong thư mục gốc StoryTool trên Windows, dùng môi trường Python đã cài các gói trong `tools/fb_streamlit/requirements.txt`. Bản đã kiểm thử dùng Python 3.12 và Streamlit 1.69.

```powershell
.\.venv\Scripts\python.exe -m streamlit run tools/fb_streamlit/app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Đặt hai thư mục dự án cạnh nhau hoặc đặt biến môi trường `FBPM_ROOT` trỏ tới thư mục gốc FBPageManager trước khi khởi động. Chỉ dùng bản cài tin cậy vì máy chủ chạy mã Python trong thư mục đó. Máy cần có các công cụ, tài khoản và hồ sơ trình duyệt mà FBPageManager yêu cầu. Khi chưa kết nối, phần sản xuất story vẫn dùng được.

## Từ story đến lịch

1. Tại **Stories**, mở menu từng dòng và chọn **Lập lịch Facebook**. Có thể chọn story đã lưu trong **Tạo story**, hoặc chọn **Kho nguồn → Ren Muse → Tạo story và mở lịch** để chép caption tập 1 và MP4 vào một story mới.
2. Chọn Trang trong phạm vi, caption, nhãn AI, định dạng, ngày và giờ Việt Nam. Caption Facebook được lưu riêng. Feed chữ và ảnh chỉ có thể lưu nháp vì trình đăng gốc chưa hỗ trợ.
3. Với Reel, video B4 phải khớp tệp xuất Muse đã xác minh trong kho gốc. Chọn **Xem trước** để kiểm tra lại. **Xác nhận lịch** cho phép đăng thật. Hủy trong **Lịch đăng** khi bài chưa được giao. Muốn đổi lịch đã duyệt, hủy rồi duyệt lại.
4. Máy chủ Streamlit phải chạy và đã được mở ít nhất một lần. Trình xử lý kiểm tra lịch mỗi 10 giây, lần lượt từng bài. Nếu lịch trễ quá 60 giây trước khi giao, phải duyệt lại. Khi nhiều bài cùng đến hạn, tác vụ trước có thể làm lượt sau quá giờ. Lịch Windows của Autopost vận hành riêng.
5. Mở **Lịch sử** để xem kết quả. Với bài chưa rõ kết quả, tìm mã `studio-...`, chọn dòng, **Xác minh**, rồi **Đọc lại kết quả** trong lịch. Khi trạng thái chưa xác định, hệ thống giữ khóa chống gửi trùng. Nếu máy dừng trước khi tạo thư mục bài, kiểm tra thủ công trước khi xử lý bản ghi bị kẹt.
6. Cấu hình sao lưu riêng cho tệp `DATA/content-studio.sqlite3` trong home StoryTool. Tệp chứa nội dung duyệt và đường dẫn tới media. Giữ nguyên cả video gốc và bản B4 đến khi đăng xong. Tránh dùng hai máy cho cùng một tài khoản.

## Phạm vi

- **Workspace và Sản xuất** giữ nguyên bộ xử lý B0–B4, Providers, âm thanh, Website, lưới, hàng đợi và preset. Có thể khôi phục folder trong thùng rác nếu ID còn trống.
- **Facebook** đọc profiles, phạm vi Trang, trạng thái và bài từ các tệp cục bộ. Có xác nhận trước khi quét, đổi hồ sơ, phân bổ nguồn, xác minh, gỡ hoặc đăng bài. Bảng số liệu phản ánh lần ghi gần nhất của FBPageManager. Bấm chuông để đọc lại.
- **Tự động hóa** hỗ trợ kho, bổ sung Orbit, đồng bộ Muse, đăng một lượt, chu kỳ, lịch Windows, Follow-up, hai bộ ngưỡng và chọn ứng viên Auto Repost. Chạy thử của công cụ gốc vẫn có thể mở trình duyệt hoặc ghi nhật ký.
- **Hệ thống** có báo cáo và xuất JSON, các lệnh Dashboard Orbit, thử Telegram, chạy bù GPM, sao lưu và khôi phục tệp Follow-up. Cần kiểm tra log của công cụ gốc kể cả khi lệnh kết thúc bình thường. Bản đóng gói có thể chứa thông tin riêng tư.
- **Khám phá** là mục lục. Việc sửa bài đã đăng bị khóa trong FBPageManager. Release bộ lỗi, dọn và di chuyển kho, cấu hình bí mật, chẩn đoán bằng script tùy ý và quản lý thay đổi mã vẫn do công cụ gốc đảm nhiệm. Không chạy lệnh tự sửa mã hoặc tự đồng bộ Git từ màn hình này. Các lệnh Dashboard phụ thuộc phiên bản và cấu hình của công cụ gốc.

## Kiểm thử cô lập

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tools/fb_streamlit -p test_studio.py
.\.venv\Scripts\python.exe -X utf8 tools/fb_streamlit/studio_browser_test.py
```

Hai lệnh tạo dữ liệu tạm. Kiểm thử giao diện dùng Edge. Để chạy bộ smoke cũ, đặt `FB_TOOL_HOME` vào thư mục tạm mới, `FBPM_ROOT` vào thư mục thử và chạy `smoke_test.py` từ `tools/fb_streamlit`. Bộ này ghi dữ liệu thử, tránh dùng home thật.
