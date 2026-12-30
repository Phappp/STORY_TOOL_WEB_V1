# Content Studio

Ứng dụng chính chạy ở [cổng 8501](http://127.0.0.1:8501/?view=overview). [Bản thử ở cổng 8770](http://127.0.0.1:8770/) chỉ dùng dữ liệu mẫu.

## Chạy trên máy

Trong thư mục gốc StoryTool trên Windows, dùng môi trường Python đã cài các gói trong `tools/fb_streamlit/requirements.txt`. Bản đã kiểm thử dùng Python 3.12 và Streamlit 1.69.

```powershell
.\.venv\Scripts\python.exe -m streamlit run tools/fb_streamlit/app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

Đặt hai thư mục dự án cạnh nhau hoặc đặt biến môi trường `FBPM_ROOT` trỏ tới thư mục gốc FBPageManager trước khi khởi động. Chỉ dùng bản cài tin cậy vì máy chủ chạy mã Python trong thư mục đó. Máy cần có các công cụ, tài khoản và hồ sơ trình duyệt mà FBPageManager yêu cầu. Khi chưa kết nối, phần sản xuất story vẫn dùng được.

## Từ story đến lịch

1. Mở **Kho story** để lọc caption B1, ảnh B2 hoặc video B4 trong workspace. Chọn dòng và bấm **Lập lịch**. Có thể mở cùng hộp thoại từ menu của từng dòng **Stories**, từ **Fanpage** hoặc từ **Lịch đăng**.
2. Chọn Trang đang hoạt động. Sửa caption trong hộp thoại chỉ thay bản Facebook. Định dạng mặc định ưu tiên Reel, sau đó ảnh và cuối cùng là chữ. Reel dùng trình duyệt và hồ sơ FBPageManager. Nếu muốn bình luận và gắn link khi đạt ngưỡng, nhập cả hai trong phần mở rộng.
3. Bấm **Xem trước**, kiểm tra Trang, nội dung, file và giờ Việt Nam. **Lưu nháp** giữ bản riêng. **Xác nhận lịch** cho phép đăng thật. Bật **Đăng ngay sau khi duyệt** để giao ở lượt kiểm tra kế tiếp. Không có chức năng tự lấy bài ngoài workspace.
4. **Autopost** phân lần lượt tối đa 30 story đã chọn cho các Trang, có khoảng nghỉ theo tài khoản và hạn mức theo ngày. Duyệt toàn bộ danh sách một lần. Nếu có xung đột lúc lưu thì cả lô chưa được duyệt. Khi tới giờ, mỗi bài vẫn phải qua kiểm tra quyền, hạn mức, tài khoản, thời gian và nội dung file. Hoạt động ở ngoài Studio cũng có thể làm hết hạn mức.
5. Lịch đã duyệt lưu ở `DATA/content-studio.sqlite3` trong home StoryTool. Sao lưu cả tệp đó và workspace. Lịch được tạo theo cơ chế nguồn cũ cần duyệt lại. Hủy lịch trước khi giao nếu muốn đổi. Studio kiểm tra 10 giây một lần khi máy chủ đã mở. Bài đến trễ hơn 60 giây chuyển thành quá giờ, kể cả khi đang bận xử lý bài trước.
6. **Bảo trì → Chạy bù và thử lại** mở lại từng bài bị chặn hoặc quá giờ để duyệt. Nếu chưa rõ kết quả, tra mã `studio-…` trong **Lịch sử**, dùng **Xác minh**, sau đó chọn **Đồng bộ kết quả**. Nếu chưa có mã bài hoặc bị ngắt trước khi có kết quả, đối chiếu thủ công trên Trang. Không tự giao lại bài đang đối soát.

## Kết nối và tác vụ nền

- Reel đi từ video B4 qua trình duyệt của tài khoản quản lý. Studio lưu dấu vết ở `pages/<slug>/posts/studio-<id>/post.json` sau khi nhận lịch. Giữ nguyên media đến khi xong. Các cờ chặn, phạm vi Trang, checkpoint và khóa tài khoản vẫn áp dụng.
- Bài chữ và ảnh cần Page ID, biến môi trường `FB_GRAPH_VERSION` dạng `vNN.0` phù hợp ứng dụng Meta và `FB_PAGE_TOKEN_<PageID>` tương ứng trước khi khởi động. Token cần quyền cho thao tác trên Trang. Thiếu cấu hình vẫn lưu được nháp. Studio đối chiếu danh tính Trang trước khi gửi. Page API trong bản này không gắn nhãn AI. Chỉ hỗ trợ sửa bài chữ đã xác minh qua Page API. Không mở lệnh sửa Reel đang bị khóa trong FBPageManager.
- **Bảo trì** có tùy chọn tạo hoặc gỡ lịch nền Windows riêng cho Studio, mỗi phút kiểm tra các lịch đã duyệt. **Follow-up** có tùy chọn mỗi giờ cho từng Trang. Tác vụ cần máy bật, phiên Windows đã đăng nhập và các biến môi trường cần thiết của tài khoản Windows. Tắt tác vụ Windows không hủy lịch đã duyệt trong Studio. Lịch Windows bên ngoài Studio độc lập.
- **Follow-up** chỉ xử lý Reel StoryTool đã xác minh. Chạy thử không ghi nhận số liệu hay bình luận. **Đăng lại** xếp theo lượt xem, kiểm tra ngưỡng, độ mới số liệu, thời gian nghỉ và số lần đăng lại. Chỉ chọn bản gốc trên chính Trang đã đăng.
- **Đồng bộ** hỗ trợ đối soát, cấu hình Telegram và gửi thông báo. **Bảo trì** có sao lưu, đóng gói và thao tác Git trên FBPageManager. Các thao tác gửi, cập nhật và chạy nền cần xác nhận riêng. Chỉ dùng máy chủ loopback tin cậy.

## Đăng BlogBio trực tiếp trong B5

1. Trong **Cấu hình → Website**, quản lý tên miền và token BlogBio. StoryTool lưu token bằng DPAPI của tài khoản Windows hiện tại trong `DATA/blogbio_profiles.json`. Khi chuyển máy hoặc đổi tài khoản Windows, hãy nhập lại token. Giữ riêng file ZIP gốc nếu có vì dữ liệu gốc có thể chứa token rõ.
2. Vào **Stories → B5 → BlogBio API**, chọn website rồi **Bật đăng tự động** và xác nhận đích đăng công khai. Thiết lập chỉ áp dụng cho workspace đang mở. Tắt B5 trước khi đổi website hoặc chuyển sang Chromium. Khi thay token cần chọn và xác nhận lại website.
3. Luồng tự động nhận story mới. Để chạy bản nháp cũ, dùng **Thêm bản nháp**. B1 cung cấp tiêu đề, B2 cung cấp ảnh bìa, B3 chuyển thành HTML. B4 cần có video cho luồng tự động. B5 gửi ảnh và nội dung trực tiếp cho BlogBio, lưu ID và liên kết trả về. Video B4 dành cho Reel. Bật B5 không bật đăng Facebook.
4. Nếu B1 dài hơn 200 ký tự, hệ thống ưu tiên tiêu đề H1 của B3, sau đó lấy dòng đầu B1 khi không có H1. Giữ ảnh bìa trong giới hạn 10 MiB và 25 triệu điểm ảnh. Khi thiếu cấu hình, kiểm tra thanh tiến độ phía trên lưới.
5. Nếu website trả 401, 403, 429 hoặc yêu cầu xác minh Cloudflare, hệ thống tạm giữ website đó. Kiểm tra quyền hoặc hạn mức trong **Cấu hình → Website** rồi tiếp tục. Với bài đã báo lỗi, chọn đúng website và bấm **Thử lại**. Nếu mất phản hồi sau khi gửi, đối chiếu đường dẫn trong trang quản trị và dùng **Lưu link** cho bài đã đăng để tránh tạo bản trùng.

## Kiểm thử cô lập

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tools/fb_streamlit -p test_studio.py
.\.venv\Scripts\python.exe -X utf8 tools/fb_streamlit/studio_browser_test.py
```

Hai lệnh tạo dữ liệu tạm. Kiểm thử giao diện dùng Edge. Để chạy bộ smoke cũ, đặt `FB_TOOL_HOME` vào thư mục tạm mới, `FBPM_ROOT` vào thư mục thử và chạy `smoke_test.py` từ `tools/fb_streamlit`. Bộ này ghi dữ liệu thử, tránh dùng home thật.
