// Mapping from the audited inventory to interactive routes.
const guideItems=[
 [
  "Chuyển workspace",
  "Dữ liệu · lưu trữ",
  "settings/workspaces"
 ],
 [
  "Stories và hàng đợi",
  "Chọn nhiều · bộ lọc · cột",
  "stories"
 ],
 [
  "Trích bài Facebook",
  "B0 · ảnh tham chiếu",
  "create"
 ],
 [
  "Nhập / Xuất",
  "Dán dòng · file mẫu · JSON",
  "stories/import"
 ],
 [
  "Chạy pipeline",
  "B0 · B1 · B2 · B3 · B4",
  "queue"
 ],
 [
  "Provider theo bước",
  "Đồng bộ và ghi đè từng bước",
  "stories/pipeline"
 ],
 [
  "So sánh trùng",
  "Ngưỡng caption",
  "stories/dups"
 ],
 [
  "Caption và dịch",
  "Chọn preset · thử dịch",
  "stories/detail:1:1"
 ],
 [
  "Tạo và tìm ảnh",
  "Ảnh mẫu · từ khóa · tham chiếu",
  "stories/detail:1:2"
 ],
 [
  "Viết SEO",
  "Link bài website",
  "stories/detail:1:3"
 ],
 [
  "Ghép video",
  "Âm thanh · thời lượng · link",
  "stories/detail:1:4"
 ],
 [
  "Đóng gói",
  "Markdown · HTML · TXT",
  "stories/package:1"
 ],
 [
  "Quản lý website",
  "Đăng · thử lại · đối soát",
  "queue/website"
 ],
 [
  "Thư viện media",
  "Tham chiếu · ảnh · video",
  "media"
 ],
 [
  "Bộ sưu tập âm thanh",
  "File mẫu · mặc định · FFmpeg",
  "audio"
 ],
 [
  "Kiểm tra biến",
  "Prompt · presets",
  "presets/preset:0"
 ],
 [
  "Providers",
  "Codex · hạn mức · kết nối",
  "settings/tab:provider"
 ],
 [
  "Thiết lập website",
  "Thêm · đổi · xóa",
  "settings/tab:sites"
 ],
 [
  "Khôi phục story",
  "Lưu trữ",
  "settings/tab:archive"
 ],
 [
  "Dò tài khoản và Trang",
  "scan",
  "accounts/scan",
  "Quản trị",
  "Chrome, GPMLogin, ixBrowser. Quét một hồ sơ hoặc theo trình duyệt. --all chỉ gồm Chrome và GPM, giữ nguyên ixBrowser. Quét có thể thay đổi phạm vi và ghi dữ liệu."
 ],
 [
  "Danh sách Trang",
  "pages",
  "pages",
  "Đọc trước",
  "Hiển thị Trang, tài khoản quản lý, hồ sơ, tình trạng và thống kê bài. Phải đối chiếu đúng cặp slug và UID trong danh sách cho phép cùng trạng thái active."
 ],
 [
  "Quản lý GPMLogin",
  "gpm-check · gpm-link",
  "accounts/checkProfiles",
  "Quản trị",
  "Đối chiếu mã hồ sơ mà không mở trình duyệt. Có chế độ ghi lại mã mới và gắn hồ sơ vào tài khoản. Cần tách thao tác xem và ghi."
 ],
 [
  "Quản lý ixBrowser",
  "ix-check · ix-link",
  "accounts/account:1",
  "Quản trị",
  "Liệt kê hồ sơ, kiểm tra kết nối cho hồ sơ được chọn, xác minh UID trước khi chuyển. Tôn trọng phiên đang bận và loại hồ sơ nguồn Orbit khỏi đợt quét."
 ],
 [
  "Phạm vi và sự cố tài khoản",
  "",
  "accounts/account:3",
  "Đọc trước",
  "Thiếu danh sách cho phép thì không chọn Trang. Checkpoint tạm loại các Trang thuộc tài khoản đó. Mất quyền trên một Trang được xử lý riêng. Phát hiện Trang mới trong một số lượt chạy."
 ],
 [
  "Dọn dữ liệu GPM cũ",
  "",
  "admin/maintenance:0",
  "Quản trị",
  "Khi bật prune_stale_gpm_data, quét GPM đầy đủ có thể xóa thư mục Trang cùng bài và các tham chiếu cũ. Tách khỏi nút làm mới giao diện."
 ],
 [
  "Khởi tạo bài nháp",
  "new",
  "calendar/new",
  "Có điều kiện",
  "Tạo thư mục theo ngày và tên, chứa post.json, text, media hoặc video, trạng thái draft và history. Có cấu trúc nháp Feed và Reel."
 ],
 [
  "Tra cứu bài",
  "status",
  "history",
  "Đọc trước",
  "Đọc tình trạng theo Trang hoặc toàn bộ. Phân biệt draft, ready, posting, posted, failed, deleted. Cần hiển thị riêng URL và cờ verified."
 ],
 [
  "Đăng Reel",
  "post",
  "stock",
  "Có điều kiện",
  "Kiểm tra bài ready, nguồn video và phạm vi Trang. Chuyển sang đúng Trang, tải video, caption, nhãn AI nếu yêu cầu, tắt quảng bá ở luồng thông thường. Chuyển qua Bulk khi caption vượt giới hạn. Có ghi lỗi và thử lấy URL."
 ],
 [
  "Bài chữ và bài ảnh",
  "",
  "calendar/new",
  "Chưa hỗ trợ",
  "Bộ kiểm tra đầu vào nhận feed. Khi thực thi, trình đăng Facebook từ chối mọi loại khác reel. Bản thử 8770 đang mô phỏng khả năng tương lai."
 ],
 [
  "Nguồn video và sao chép",
  "",
  "stock",
  "Có điều kiện",
  "Chặn bản sao chéo Trang, kiểm tra video Muse đã xuất hoặc Orbit đúng kho, chủ đề và nhóm. Có đường riêng cho gói REUP Studio khi được bật. Video B4 của SStoryTool chưa có hợp đồng nguồn riêng."
 ],
 [
  "Xác minh đã đăng",
  "verify",
  "history/retryFB",
  "Có điều kiện",
  "Tìm lại bài qua nội dung đầu caption và thứ tự khi trùng caption. Có thể ghi URL và chuyển posting hoặc failed thành posted. Đây là tác vụ có ghi dữ liệu."
 ],
 [
  "Gỡ bài Facebook",
  "delete",
  "history",
  "Quản trị",
  "Thao tác thật trên Facebook rồi ghi deleted và log. Cần xác nhận đúng Trang và bài. Khác với hủy một lịch chưa chạy."
 ],
 [
  "Sửa bài đã đăng",
  "edit",
  "history",
  "Đang khóa",
  "Lệnh thoát ngay vì luồng cũ từng tạo bài mới thay vì sửa Reel. Chỉ nên cho sửa nháp chưa phát hành."
 ],
 [
  "Thư viện và tồn kho",
  "lib",
  "stock",
  "Đọc trước",
  "Xem danh mục, bộ phim, nơi đã dùng, kho local và web. Tùy chọn có thể đổi thư mục hoặc chính sách yêu cầu link. Một bộ gồm video tập 1, chữ tập 1, chữ tập 2 và series.json."
 ],
 [
  "Gán nguồn cho Trang",
  "assign",
  "pages/page:0",
  "Có điều kiện",
  "Gán hoặc gỡ danh mục, chia nguồn local tự động và bật tắt autopost. Kiểm tra cả nguồn và trạng thái bật trước khi dự đoán bài kế tiếp."
 ],
 [
  "Bổ sung kho Orbit",
  "source",
  "stock/fill",
  "Có điều kiện",
  "Lọc theo Trang, danh mục, nhóm, số lượng hoặc mục tiêu tồn kho. Có bước tải, mã hóa lại và kiểm trùng. Phụ thuộc hồ sơ nguồn và FFmpeg."
 ],
 [
  "Quản lý chủ đề Orbit",
  "",
  "stock/routes",
  "Đọc trước",
  "Gộp danh mục, ánh xạ chủ đề sang Trang trong phạm vi, đối chiếu video và bổ sung theo nhu cầu. Có logic làm mới danh mục và giữ thông tin cũ nếu cập nhật lỗi."
 ],
 [
  "Đồng bộ Ren Muse Studio",
  "",
  "stock/muse",
  "Quản trị",
  "Phát hiện bộ đã xuất, điều phối kho chung, chuyển thư mục, bổ sung link blog nếu đã cấu hình, cách ly bộ thiếu link và thử lại. Có thể đăng blog thật và di chuyển file."
 ],
 [
  "Chống dùng trùng bộ",
  "",
  "stock",
  "Có điều kiện",
  "Đối chiếu khóa bộ và UID với các bài đã có. Kho Muse dùng chung có bước giữ chỗ bằng SQLite. Không dùng tên file làm định danh duy nhất."
 ],
 [
  "Cho phép dùng lại bộ lỗi",
  "series-release · series-release-all",
  "stock/release",
  "Cần sửa",
  "Ghi sổ giải phóng từng bộ hoặc nhiều bộ. Hàm used_series vẫn tính bài failed sau khi giải phóng. Một kiểm thử tái hiện sai lệch này."
 ],
 [
  "Vòng đời file",
  "",
  "stock/cleanup",
  "Quản trị",
  "Luồng tự đăng gọi cleanup_series_files, có thể xóa video và hai file chữ ở cả nguồn local khi đủ điều kiện. Có cơ chế giữ dữ liệu tập 2 và phục hồi một số video. Không trỏ kho dọn dẹp vào workspace gốc."
 ],
 [
  "Chọn và đăng theo lượt",
  "autopost",
  "auto/cycle",
  "Có điều kiện",
  "Chọn theo Trang hoặc tài khoản. Với WAREHOUSE, ưu tiên bài autopost ready còn lại, bài đăng lại đến hạn, rồi bộ khả dụng. Có quota theo ngày, khoảng cách giữa các lần đăng, hạn thời gian và xử lý song song theo nhóm tài khoản."
 ],
 [
  "Chạy một chu kỳ",
  "cycle",
  "auto/cycle",
  "Có điều kiện",
  "Ghép tự đăng và theo dõi sau đăng, chia nhóm tài khoản, quản lý hàng đợi và thời gian. Có Trang không đăng lượt này nhưng vẫn được theo dõi."
 ],
 [
  "Quản lý giờ chạy",
  "schedule",
  "auto/schedule",
  "Quản trị",
  "Windows Task Scheduler quản lý các giờ chạy hằng ngày và lịch followup riêng theo phút. Có thể thay thế hoặc xóa lịch. Đọc lịch trước khi đề xuất thay đổi."
 ],
 [
  "Điều phối lượt theo lịch",
  "run-scheduled",
  "auto",
  "Quản trị",
  "Đồng bộ Muse, chạy cycle, cập nhật danh mục Orbit nếu có, báo cáo, tùy chọn giám sát và thử lại. Một lệnh có thể kích hoạt nhiều dịch vụ."
 ],
 [
  "Lượt theo dõi độc lập",
  "followup-scheduled",
  "follow",
  "Có điều kiện",
  "Bỏ lượt khi đang đăng hoặc còn lượt theo dõi hoạt động. Tận dụng khóa để tránh tranh chấp và gửi báo cáo."
 ],
 [
  "Thử lại có đối soát",
  "retry",
  "history/retryFB",
  "Có điều kiện",
  "Lọc lỗi từ một mốc, loại một số lỗi xác minh danh tính hoặc nội dung bị từ chối. Xác minh trước khi đăng lại và tránh chạy tiếp tài khoản đang có vấn đề."
 ],
 [
  "Chạy bù có chọn lọc",
  "",
  "admin/cycle",
  "Quản trị",
  "Tiện ích riêng chạy một lượt cho danh sách Trang hợp lệ. Vẫn gọi luồng autopost thật."
 ],
 [
  "Hẹn giờ từng story",
  "",
  "calendar/new",
  "Chưa hỗ trợ",
  "Chưa có lệnh cốt lõi nhận cặp story và Trang với giờ riêng như bản thiết kế. Cần cơ chế lưu lịch, duyệt và chống gửi trùng, phối hợp với lịch đang chạy."
 ],
 [
  "Theo dõi hiệu quả",
  "followup",
  "follow",
  "Có điều kiện",
  "Đọc lượt xem và số bình luận sau khi trừ bình luận của Trang. Ghi lần thử gần nhất, lý do lỗi, lịch sử xử lý. Phân biệt việc đọc số liệu với việc gửi bình luận thật."
 ],
 [
  "Tập 2 và link bài đầy đủ",
  "",
  "follow",
  "Có điều kiện",
  "Bình luận tập 2 ngay sau đăng khi có dữ liệu, tối đa 1.000 từ. Bù phần thiếu, bình luận link và trả lời dưới tập 2 khi đạt ngưỡng. Có xử lý lượt cuối khi hết hạn. Cần ánh xạ riêng tập 2 và URL, không tự lấy toàn bộ SEO làm bình luận."
 ],
 [
  "Hai bộ ngưỡng",
  "threshold",
  "follow/threshold:0",
  "Đọc trước",
  "Cấu hình riêng cho gắn link và đăng lại. Từng bộ có lượt xem, số bình luận và chế độ đạt một hoặc cả hai. Lấy cấu hình hiệu lực vì giá trị mẫu và mặc định mã có khác biệt."
 ],
 [
  "Đăng lại theo ngưỡng",
  "",
  "repost",
  "Có điều kiện",
  "Một bài đủ hiệu quả có thể được xếp cho hôm sau trên cùng Trang. Theo dõi bài gốc và bản đăng lại. Có điều kiện loại trừ nguồn bị chặn và AUTO_REPOST."
 ],
 [
  "Chọn bài nhiều lượt xem",
  "auto-repost-config · auto-repost-candidates",
  "repost/repostConfig:0",
  "Có điều kiện",
  "Chế độ WAREHOUSE hoặc AUTO_REPOST theo Trang. Xem ứng viên và lý do loại, dự phòng bỏ qua hoặc quay về kho. Có SQLite theo dõi nguồn, số liệu, tác vụ và giữ chỗ. Ứng viên đầu tiên vẫn phải qua kiểm tra media và nguồn."
 ],
 [
  "Giới hạn của AUTO_REPOST",
  "",
  "repost",
  "Cần sửa",
  "Luồng thực thi chọn bài nhiều lượt xem nhất trên cùng Trang. Hàm xếp hạng này bỏ qua nhiều bộ lọc có trong cấu hình như tuổi bài, cooldown, ngưỡng, quyền và số lần. Bản chuẩn bị dùng caption cũ, chưa thấy bước viết lại AI. Cần thống nhất trước khi bật các tùy chọn trên UI."
 ],
 [
  "Báo cáo theo thời gian",
  "report",
  "reports",
  "Đọc trước",
  "Tổng hợp từ mốc đã chọn, gồm bài đăng, lỗi, bình luận và cảnh báo. Hỗ trợ JSON. Có thể dùng cho màn hình vận hành. Chưa có lệnh phân tích toàn diện mọi chỉ số Trang."
 ],
 [
  "Thông báo Telegram",
  "telegram · notify-test · tg",
  "sync/telegram",
  "Quản trị",
  "Cấu hình bot và chat, gửi thử, gửi nội dung từ file. Có thông báo bài đăng, link, bình luận, cảnh báo và ảnh lỗi. Phải tách trạng thái kết nối khỏi thao tác gửi."
 ],
 [
  "Dashboard Orbit",
  "",
  "sync",
  "Quản trị",
  "Agent riêng có enroll, install, version, check, heartbeat, push, flush, tick. Đồng bộ tài khoản, Trang, bài, tồn kho nếu khả dụng, cảnh báo và lượt chạy. Có hàng đợi gửi lại SQLite, nhận yêu cầu quét lại tài khoản và cơ chế tự cập nhật."
 ],
 [
  "Chi tiết series và video trên Dashboard",
  "",
  "sync",
  "Cần sửa",
  "Bảy kiểm thử lỗi vì thiếu hàm tương ứng trong bản hiện tại, gồm series_records, series_chunks, thumbnail_for, local_library_root. Chưa thể xác nhận luồng gửi media theo yêu cầu. Không suy rộng lỗi này sang mọi chức năng Dashboard."
 ],
 [
  "Sửa nguồn tập 2",
  "",
  "admin/maintenance:4",
  "Quản trị",
  "Tìm tài sản theo danh mục và mã bộ, phục hồi khi khớp duy nhất, báo trường hợp mơ hồ. Có công cụ riêng sao lưu và xử lý lỗi thiếu tập 2 khi đã có dấu bình luận."
 ],
 [
  "Di chuyển kho và quan sát Muse",
  "",
  "admin/maintenance:3",
  "Quản trị",
  "Lập kế hoạch chuyển kho, kiểm tra xung đột, viết lại đường dẫn, đối chiếu và tiếp tục từ sổ di chuyển. Tiện ích quan sát tab Muse phục vụ chẩn đoán."
 ],
 [
  "Chẩn đoán trình duyệt",
  "look",
  "admin/maintenance:6",
  "Quản trị",
  "Chạy mã chẩn đoán theo Trang hoặc tài khoản. Có khả năng thực thi mã và truy cập phiên đăng nhập, nên giữ ngoài giao diện người dùng thông thường."
 ],
 [
  "Giám sát theo bài và theo lượt",
  "",
  "sync",
  "Quản trị",
  "Tùy cấu hình, gọi Claude khi có lỗi hoặc sau chu kỳ, ghi log và gửi báo cáo. Có hướng dẫn riêng về phân loại sự cố, phản hồi và lưu bài học."
 ],
 [
  "Đóng gói và sao lưu",
  "pack · snapshot",
  "admin/maintenance:1",
  "Quản trị",
  "Snapshot sao lưu mã tools. Pack tạo ZIP chuyển máy, ngay cả gói mặc định cũng có thể chứa cấu hình Telegram. Bản đầy đủ có thêm hồ sơ, Page và kho. Không tự gửi gói ra ngoài."
 ],
 [
  "Quản lý thay đổi mã",
  "change-report · branch-push · sync-main",
  "admin",
  "Quản trị",
  "Tạo đề xuất kèm diff qua Telegram, đưa thay đổi đã duyệt lên nhánh riêng, cập nhật main sau khi hợp nhất. Tách khỏi vận hành nội dung."
 ]
];
let guideMode=0;
function explore(mode=0){
 guideMode=Number(mode);
 modal('Khám phá tính năng','<div class="form guideBody">'+tabs(['SStoryTool · 19 nhóm','FBPageManager · 46 mục'],guideMode,'explore')+'<input id="guideQuery" placeholder="Tìm tên chức năng hoặc lệnh…"><div id="results"></div></div>');
 panel.classList.add('wide');
 const input=$('#guideQuery');
 input.oninput=()=>{
 const key=t=>t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replaceAll('đ','d');
 $('#results').innerHTML=guideItems.map(([name,sub,k,type,note],i)=>{
 if((i<19)===!!guideMode||!key(name+' '+sub).includes(key(input.value)))return '';
 return '<article>'+item(name,sub||nav[k.split('/')[0]][1],(type?tag(type,['Chưa hỗ trợ','Đang khóa','Cần sửa'].includes(type)?'issue':'neutral'):'')+btn('jump:'+i,'Mở','arrow'))+(note?'<details><summary>Chi tiết bản thật</summary><p>'+esc(note)+'</p></details>':'')+'</article>'
 }).join('')||empty('Không có kết quả')
 };input.oninput();input.focus()
}
register({},{
 explore,
 jump:j=>{
 const [k,a]=guideItems[j][2].split('/');
 go(k);
 if(!a)return;
 const [h,...args]=a.split(':');
 if(handlers[h])handlers[h](...args);else document.querySelector('[data-do="'+a+'"]')?.click();
 }
});
