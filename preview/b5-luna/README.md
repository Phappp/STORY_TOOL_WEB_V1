# B5 · Đăng blog qua Luna Media Studio

Mở `index.html` bằng Edge hoặc Chrome. Bản mô phỏng chạy ngoại tuyến. Chọn **Đã cấp quyền** để thử đăng mẫu. Chọn **Mất kết nối sau khi gửi** để xem cách khóa gửi lại và đối soát. Đổi website sẽ yêu cầu kiểm tra quyền riêng cho đích mới.

## Kết luận từ gói Windows

Luna chạy Flask qua Waitress tại `127.0.0.1:5010` theo `server.py`. Trong `blogbio.py`, Luna dùng token Bearer của từng website để xin URL tải ảnh, tải ảnh tới kho lưu trữ rồi tạo bài trên BlogBio. Các yêu cầu đi từ máy chạy Luna. Cài Luna trên chính máy chạy StoryTool không thay đổi quyền IP.

Mã Luna lưu token trong cột TEXT của bảng sites. Gói ZIP chứa `Data/blogbio.sqlite3`. Chưa kiểm tra nội dung DB. Cần giữ riêng ZIP và thư mục Data. Không đưa chúng vào Git, gói hỗ trợ hay workspace. Nếu bản có token thật từng được chia sẻ ngoài phạm vi cấp quyền, đề nghị quản trị viên thu hồi và cấp lại.

## Thiết kế kết nối

1. Trong **Cấu hình → Website**, thêm phương thức Luna bên cạnh Chromium hiện tại. Chỉ máy chủ StoryTool cục bộ gọi Luna, cố định địa chỉ loopback, tắt chuyển hướng và proxy môi trường cho kết nối này. Trình duyệt người dùng không gửi bài sang cổng 5010.
2. `GET /api/sites` lấy id, tên, URL và `has_token`. Xác minh chính xác tên miền HTTPS đã chọn. Chỉ lưu phương thức, site id, URL và phiên bản cấu hình trong lựa chọn B5. Không lấy token BlogBio từ DB. Kiểm tra kết nối chỉ cho biết Luna đang chạy và có cấu hình, chưa chứng minh website cho phép đăng.
3. Xác nhận một lần theo workspace và website trước khi bật tự động. Khi đổi phương thức, site id hoặc URL, vô hiệu hóa quyền tự đăng cũ. Đối chiếu lại ngay trước khi gửi. Giữ cơ chế B5 hiện có cho bài đủ B1–B4, chưa có link, chưa đăng, còn trong hàng đợi và không bị tạm dừng.
4. Dùng giao thức cục bộ của Luna như trong `static/studio.js`. Lấy giá trị CSRF từ trang chính, giữ trong bộ nhớ, gửi bằng header `X-CSRF-Token` cùng nguồn hợp lệ. CSRF chỉ phục vụ ứng dụng Luna trên máy. Không ghi thông tin xác thực vào log, giao diện, tệp story hoặc URL.
5. Qua `news_runner.py`, gọi bộ đăng Luna riêng thay cho thao tác mở trình duyệt khi chọn Luna. Gửi một lần `POST /api/publish` dạng multipart. Chỉ cần một lần gọi, vì Luna tự xử lý ảnh. Theo dõi bằng `GET /api/publish-progress/<progress_id>` khi cần. Giữ nguyên `web_publisher.py` cho Chromium. Không tự chuyển kênh khi có lỗi.

| Trường Luna | Dữ liệu StoryTool |
|---|---|
| site_id | ID từ Luna trùng URL đã xác nhận |
| title | B1 tối đa 200 ký tự. Nếu dài, dùng tiêu đề H1 hợp lệ từ B3. Nếu vẫn thiếu, giữ bài để kiểm tra |
| content | B3 từ seo.md chuyển thành HTML an toàn, tối đa 250.000 ký tự |
| image | File B2 dạng JPEG, PNG, WebP hoặc GIF, tối đa 10 MiB và 25 triệu pixel |
| draft_id | UUID 32 ký tự hex riêng cho bản nội dung, dùng lại cho cùng bản nháp |
| progress_id | UUID 32 ký tự hex mới cho từng lượt, chỉ dùng theo dõi |
| permalink, seokeyword | Tùy chọn. Để trống nếu chưa cấu hình |
| Video B4 | Kiểm tra trước khi chạy B5 tự động. Giữ file cho Facebook Reel |

## Quyền truy cập và xử lý lỗi

Quản trị viên cần xác nhận chính sách cho website đích, gồm hai thao tác POST tại `/api/uploads/presigned-image-url` và `/api/posts`. Nếu có quy tắc IP, đề nghị cấp quyền giới hạn cho các đường dẫn cần thiết. Nếu dùng Cloudflare Access, quản trị viên có thể thiết lập Service Auth. Mã Luna khảo sát chưa có hỗ trợ riêng cho thông tin xác thực Access.

| Kết quả | Xử lý đề xuất |
|---|---|
| Luna chưa mở hoặc thiếu token | Chờ cấu hình. Tự kiểm tra lại kết nối nội bộ, không gửi bài thử |
| HTTP 403 cục bộ | Kiểm tra Host, Origin và CSRF. Không gán lỗi này cho Cloudflare |
| Luna trả 502 kèm lỗi BlogBio 401 hoặc 403 | Tạm giữ B5 theo website. Kiểm tra token, quyền và sự kiện Cloudflare. Riêng 403 chưa xác định nguyên nhân |
| 429 | Tạm hoãn theo website. Không gửi dồn cả lô |
| Timeout sau khi gửi, lỗi không rõ giai đoạn hoặc link sai đích | Ghi `needs_review`, kiểm tra lịch sử và website trước mọi lần gửi lại |
| Thành công | Chỉ ghi `done` và `link` khi có `success=true` và `article_url` HTTPS đúng website. Giữ `article_id` nếu có |

Trước khi POST, lưu trạng thái `saving` và mã lượt bền vững. Nếu ứng dụng tắt đột ngột, không gửi lại tự động. `draft_id` và `progress_id` không đảm bảo chống đăng trùng. `GET /api/history` chỉ hỗ trợ đối chiếu. Không tự gắn bài chỉ vì trùng tiêu đề. Khi B5 nằm trong quy trình bắt buộc, giữ gói ở trạng thái chờ đến khi đã xác nhận link.

## Giới hạn kiểm chứng

Đã đọc mã nguồn và thử giao diện bằng dữ liệu mẫu. Chưa chạy Luna, gọi BlogBio hay xác nhận IP bằng yêu cầu thật. Luna hiện gộp nhiều lỗi upstream thành HTTP 502 và không chuyển tiếp đầy đủ dấu hiệu Cloudflare. Để phân loại chính xác hơn, có thể bổ sung mã lỗi có cấu trúc và Ray ID ở phía Luna, không chuyển tiếp nội dung phản hồi hoặc URL tải ảnh có chữ ký.

Tham khảo [quy tắc IP](https://developers.cloudflare.com/waf/tools/ip-access-rules/), [Cloudflare Access Service Tokens](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/) và [nhận biết trang thử thách](https://developers.cloudflare.com/cloudflare-challenges/challenge-types/challenge-pages/detect-response/).
