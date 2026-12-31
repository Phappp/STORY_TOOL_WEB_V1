# Dữ liệu quốc gia

Giao diện dùng dữ liệu cục bộ, không gửi tên workspace hoặc Fanpage ra ngoài để tra cứu.

- `flags.json` chứa cờ SVG tỉ lệ 3×2 mã hóa base64, lấy từ [country-flag-icons 1.6.22](https://www.npmjs.com/package/country-flag-icons/v/1.6.22). Xem LICENSE-country-flag-icons.
- `locales.json` chứa tên tiếng Anh, tên tiếng Việt và gợi ý ngôn ngữ theo mã vùng. Dữ liệu lấy từ [Babel 2.19.0](https://babel.pocoo.org/) và [Unicode CLDR](https://cldr.unicode.org/). Xem LICENSE-babel và [giấy phép Unicode](https://www.unicode.org/license.txt).
- Gợi ý ưu tiên ngôn ngữ chính thức có tỷ lệ người dùng cao. Người dùng có thể sửa ngôn ngữ cho từng workspace.

## Lưu trữ

Liên kết Fanpage và hồ sơ workspace nằm ở `DATA/workspace-countries.sqlite3` trong thư mục dữ liệu của Studio. Khi sao lưu, giữ cả tệp này, lịch của Studio và các thư mục workspace. Chỉ sao chép một thư mục story không chuyển quyền đăng.

Các story đã được nhận diện giữ mã workspace và mã quốc gia gốc trong `story.json`. Mỗi lần gỡ hoặc chuyển Trang sẽ vô hiệu hóa liên kết cũ. Lịch hằng ngày tiếp tục với các Trang còn hợp lệ. Lượt đã bắt đầu đăng có thể hoàn tất.
