# SStoryTool Redesign Preview

Đây là bản preview UI/UX độc lập, dùng dữ liệu mẫu. Preview không import module của ứng dụng chính, không gọi API, không đọc/ghi database và không sửa `REUP-FB-TOOL`.

## Mở preview

Từ thư mục này:

```powershell
python -m http.server 8765 --bind 127.0.0.1
```

Sau đó mở:

```text
http://127.0.0.1:8765/
```

Trong workspace hiện tại, preview đã được khởi động ở cổng `8765`.

## Các màn hình đã mô phỏng

- Tổng quan workspace: metrics, pipeline overview, hàng đợi và activity.
- Stories / Grid: filter trạng thái, tìm kiếm, stage pills B0–B4, modal chi tiết.
- Tạo story: Story brief, provider/model panel, B1 Caption, B2 Ảnh, B3 SEO, B4 Video.
- Hàng đợi: job progress, trạng thái worker và log phiên.
- Media library: ảnh, audio, video và asset tabs.
- Audio library: collection, track, workspace defaults và FFmpeg status.
- Cấu hình: Workspace, Providers, Presets, Âm thanh, Website.

## Tương tác mẫu

- Chuyển màn hình bằng sidebar.
- Lọc và tìm story trong Story Grid.
- Mở modal bằng nút mắt ở từng hàng, đổi tab B0–B4.
- Chạy pipeline mẫu để xem trạng thái loading và toast success.
- Thử filter, tab, provider sync, workspace settings và các action button.

## Ngôn ngữ thiết kế

Preview lấy cảm hứng từ design system của `REUP-FB-TOOL`: graphite dark surfaces, amber primary action, cyan local-mode signal, green/red status semantics, sidebar cố định, topbar tối giản, card/pill/table rõ ràng, radius vừa phải, border mảnh và animation nhẹ. Cấu trúc thông tin được tổ chức lại cho workflow SStoryTool thay vì sao chép bố cục của dự án tham chiếu.
