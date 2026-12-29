const connections={telegram:true,network:true,outbox:2,agent:true,supervisor:true};
let range=7;
function logs(k){
 const list=eventLog.filter(e=>!k||e[1]===k);
 return box('Nhật ký '+(k||'hoạt động'),list.slice(0,10).map(([time,type,text])=>item(text,time+' · '+type)).join(''),btn('logAll','Xem tất cả'))
}
function chart(days){
 const points=Array.from({length:days},(_,j)=>rows.filter(r=>r.status==='sent'&&r.date===daykey(date(j-days+1))&&onPage(r)).reduce((s,r)=>s+r.views,0));
 const max=Math.max(1,...points);
 return `<div class="chart"><strong>${num(points.reduce((a,b)=>a+b,0))} <small>lượt xem theo ngày đăng</small></strong><div class="bars">${points.map((v,j)=>`<div title="${num(v)} lượt xem"><b style="height:${Math.max(2,v/max*85)}%"></b><small>${days===7?md(daykey(date(j-days+1))).slice(0,2):j%5===0?j+1:''}</small></div>`).join('')}</div></div>`
}
function reports(){
 const list=rows.filter(onPage).filter(r=>r.status==='sent'&&offset(r.date)>-range&&offset(r.date)<=0);
 return heading('Báo cáo','Hiệu quả nội dung · '+range+' ngày',pageFilter()+btn('download','Xuất JSON','upload'))+
 box('Lượt xem',chart(range),tabs({7:'7 ngày',30:'30 ngày'},range,'range'))+
 box('Theo Fanpage',pages.map((a,p)=>{
 const set=list.filter(x=>x.p===p);
 return page>=0&&page!==p?'':item(a[0],set.length+' bài · '+num(set.reduce((s,x)=>s+x.comments,0))+' bình luận',tag(num(set.reduce((s,x)=>s+x.views,0))+' lượt xem','sent'),avatar(p))
 }).join(''))+logs()
}
function syncView(){
 return heading('Đồng bộ','Mô phỏng Dashboard Orbit và Telegram.',btn('network',connections.network?'Thử mất mạng':'Kết nối lại','link')+primary('push','Đồng bộ ngay','reset'))+
 box('Dashboard Orbit',item('Máy Studio 01',connections.agent?'Đã đăng ký · nhịp báo 5 phút':'Chưa đăng ký',tag(connections.network&&connections.agent?'Trực tuyến':'Ngoại tuyến',connections.network&&connections.agent?'sent':'issue')+btn('agent','Cấu hình'))+
 item('Hàng đợi gửi',connections.outbox+' gói đang chờ',btn('flush','Gửi lại'))+
 item('Lệnh từ Dashboard','Mẫu yêu cầu quét lại sau checkpoint',btn('rescan','Kiểm tra'))+
 item('Chi tiết series và media','7 kiểm thử chưa đạt',btn('audit','Xem đối chiếu')))+
 box('Telegram',item('Kênh thông báo',connections.telegram?'Đã bật · nhóm Studio':'Tắt',btn('telegram','Thiết lập')+btn('message','Gửi thử','send'))+
 item('Claude giám sát','Báo cáo lượt chạy và sự cố',btn('supervise',connections.supervisor?'Tắt':'Bật')))+logs('Đồng bộ')
}
function settingsView(){
 const tab=subview||'work';
 let body='';
 if(tab==='work')body=box('Workspace',workspaces.map(w=>item(w,stories.filter(s=>s.workspace===w&&!s.archived).length+' story',workspace===w?tag('Đang mở','sent'):btn('workspaces','Chuyển'),icon('folder'))).join(''),btn('workspaces','Thêm / đổi','add'))+
 box('Tình trạng hệ thống',item('Workspace · DATA · REFS · AUDIO','Thư mục mẫu trên máy',tag('Sẵn sàng','sent'))+item('FFmpeg','Dựng video B4',btn('ffmpeg','Thiết lập'))+item('FBPageManager','Chỉ dùng dữ liệu giả trong tab',btn('audit','Kiểm kê')))
 if(tab==='provider')body=box('Provider',providers.map((p,i)=>item(p.name,p.kind+' · '+p.model,tag(p.ok?'Sẵn sàng':'Mất kết nối',p.ok?'sent':'issue')+btn('probe:'+i,'Thử')+mini('provider:'+i,'edit','Chỉnh sửa')+mini('delProvider:'+i,'close','Xóa'),icon('spark'))).join(''),btn('provider','Thêm','add'))+
 box('Tài khoản Codex',item('Studio Demo','Hồ sơ riêng · 72% hạn mức còn lại',btn('login','Đăng nhập')+btn('quota','Hạn mức')))+box('Phân bổ',item('Provider theo bước','Caption · Ảnh · SEO',btn('pipeline','Cấu hình')))
 if(tab==='sites')body=box('Website',sites.map((site,i)=>item(site,'https://site-'+(i+1)+'.example',btn('site:'+i,'Sửa')+mini('delSite:'+i,'close','Xóa'))).join(''),btn('site','Thêm','add'))+btn('website','Mở hàng đợi website','link')
 if(tab==='archive')body=box('Đã lưu trữ',stories.map((s,i)=>s.archived?item(s.title,s.workspace,btn('restore:'+i,'Khôi phục')):'').join(''))
 return heading('Cấu hình','Tùy chỉnh môi trường thử nghiệm.',btn('health','Kiểm tra hệ thống','check'))+tabs({work:'Workspace',provider:'Providers',sites:'Website',archive:'Lưu trữ'},tab)+body
}
const toolsList=[
 ['Quét và dọn hồ sơ GPM','Kiểm tra Trang cũ và quyền, không xóa dữ liệu thật.','Đã rà 4 hồ sơ · 0 tệp bị xóa'],
 ['Sao lưu mã · snapshot','Tạo điểm khôi phục giả lập.','Đã tạo bản sao mẫu'],
 ['Đóng gói chuyển máy · pack','Bản thật có thể chứa cấu hình nhạy cảm. Không chuyển thông tin đăng nhập.','Đã lập danh sách tệp mẫu'],
 ['Chuyển kho Muse','Kiểm tra trùng đường dẫn, mô phỏng di chuyển và tiếp tục từ sổ chuyển kho.','12 bộ được đối chiếu · không xung đột'],
 ['Khôi phục tài sản tập 2','Chỉ dùng kết quả khớp duy nhất. Giữ các trường hợp mơ hồ.','Đã khớp 2 tài sản · 1 cần kiểm tra'],
 ['Xử lý lỗi bình luận cũ','Chỉ xử lý bản ghi đã có dấu bình luận tập 2.','Đã sao lưu và đối chiếu 1 bản ghi mẫu'],
 ['Chẩn đoán trình duyệt · look','Hiển thị kết quả mẫu của phiên trình duyệt và tab Muse. Không chạy script.','Phiên sẵn sàng · 2 tab mẫu'],
 ['Báo cáo thay đổi · change-report','Xem trước nội dung sẽ gửi duyệt qua Telegram.','Đã lập báo cáo thử'],
 ['Đề xuất nhánh · branch-push','Chỉ minh họa bước sau khi được duyệt.','Nhánh demo được đánh dấu chờ duyệt'],
 ['Cập nhật mã · sync-main','Mô phỏng kiểm tra phiên bản sau khi hợp nhất.','Bản mẫu đã đồng bộ'],
 ['Kiểm tra agent Orbit','Đối chiếu phiên bản, cài đặt lịch và kịch bản tự cập nhật.','Agent mẫu sẵn sàng'],
 ['Báo cáo giám sát lượt chạy','Phân loại lỗi tài khoản, lỗi nội dung và lỗi kỹ thuật.','Đã lập báo cáo lượt chạy mẫu']
];
const maintenance={};
function admin(){
 return heading('Bảo trì','Chỉ mô phỏng kết quả. Không thao tác với tài khoản hoặc tệp thật.',btn('audit','46 chức năng','list'))+
 box('Điều hành',item('Thử lại bài lỗi','Kiểm tra trạng thái trước khi thử lại',btn('retryFB','Đối soát'))+item('Chạy bù','Chọn Trang để tạo nháp',btn('cycle','Chọn Trang'))+item('Giải phóng bộ lỗi','Có giới hạn trong bản hiện tại',btn('release','Xem')))+
 box('Công cụ quản trị',toolsList.map(([t,d],i)=>item(t,maintenance[i]||d,btn('maintenance:'+i,'Mô phỏng'),icon('shield'))).join(''))
}
register({settings:settingsView,sync:syncView,reports,admin},{
 range:k=>{range=+k;render()},
 download:()=>downloadMock('bao-cao-mau.json',JSON.stringify({range,posts:rows.filter(onPage).filter(r=>r.status==='sent'&&offset(r.date)>-range&&offset(r.date)<=0),events:eventLog},null,2)),
 logAll:()=>modal('Nhật ký hoạt động','<div class="pad">'+eventLog.map(([t,k,d])=>item(d,t+' · '+k)).join('')+'</div>'),
 health:()=>modal('Kiểm tra hệ thống','<div class="form">'+hint('Workspace và FFmpeg mẫu sẵn sàng')+hint(accounts.filter(a=>!a.ok).length+' tài khoản cần kiểm tra',accounts.some(a=>!a.ok))+hint('Feed, giải phóng bộ lỗi và đồng bộ media còn giới hạn.',true)+btn('audit','Xem chi tiết')+'</div>'),
 audit:()=>modal('Đối chiếu chức năng','<div class="form">'+hint('37 lệnh · 54/62 kiểm thử đạt. Các lệnh quản trị chỉ mô phỏng.',true)+'<a href="kiem-ke.html" target="_blank" rel="noopener">Mở bảng kiểm kê 46 chức năng ↗</a></div>'),
 workspaces:()=>ask('Workspace',select('idx','Đổi workspace',workspaces,workspaces.indexOf(workspace))+field('add','Hoặc tạo workspace mẫu')+hint('Stories và hàng đợi lọc theo workspace. Fanpage và lịch dùng chung.'),f=>{
 workspace=f.add.trim()||workspaces[f.idx];if(!workspaces.includes(workspace))workspaces.push(workspace);pool='all';picked.clear();finish('Đã mở '+workspace)
 }),
 restore:i=>{stories[i].archived=false;finish('Đã khôi phục story')},
 ffmpeg:()=>ask('FFmpeg',field('name','Đường dẫn mẫu',defaults.ffmpeg||'Studio/ffmpeg.exe'),f=>{defaults.ffmpeg=f.name;finish('Đã lưu đường dẫn mẫu')}),
 provider:i=>{const p=providers[i]||{},k=['OpenAI compatible','Codex CLI','Gemini'];ask('Provider',field('name','Tên',p.name)+select('kind','Loại',k,k.indexOf(p.kind))+field('model','Model',p.model)+field('endpoint','Base URL mẫu',p.endpoint||'https://provider.example')+hint('Không nhập khóa API hoặc thông tin đăng nhập thật.'),f=>{
 if(!f.name.trim())return 'Cần đặt tên';providers[i??providers.length]={...f,kind:k[f.kind],ok:true};finish('Đã lưu provider')
 })},
 delProvider:i=>{if(providers.length<=1)return toast('Cần giữ một provider');confirmMock('Xóa provider mẫu','Các bước liên quan sẽ được gán lại.',()=>{
 providers.splice(i,1);const shift=v=>v==i?0:v>i?v-1:v;defaults.providers=defaults.providers.map(shift);stories.forEach(s=>Object.keys(s.overrides).forEach(k=>s.overrides[k]=shift(s.overrides[k])))
 })},
 probe:i=>ask('Thử kết nối',select('result','Kết quả mô phỏng',['Thành công · 128 ms','Lỗi kết nối'],0),f=>{providers[i].ok=f.result==='0';finish(providers[i].ok?'Đã kết nối':'Không thể kết nối')},'Chạy thử'),
 login:()=>finish('Đã đăng nhập hồ sơ Codex mẫu'),quota:()=>modal('Hạn mức Codex','<div class="form"><progress value="72" max="100"></progress>72% còn lại · Tài khoản mẫu</div>'),
 site:i=>ask('Website',field('name','Tên website',sites[i]),f=>{if(!f.name.trim())return 'Cần nhập tên';sites[i??sites.length]=f.name;finish('Đã lưu website')}),
 delSite:i=>{if(sites.length===1)return toast('Cần giữ một website');confirmMock('Xóa website mẫu',sites[i],()=>{sites.splice(i,1);siteIndex=0})},
 network:()=>{connections.network=!connections.network;finish('Đã đổi trạng thái mạng thử')},
 push:()=>{if(connections.network&&connections.agent){connections.outbox=0;finish('Đã mô phỏng gửi dữ liệu và nhịp báo')}else{connections.outbox++;finish('Đã thêm vào hàng đợi gửi')}},
 flush:()=>connections.network&&connections.agent?handlers.push():toast('Kết nối lại trước khi gửi'),
 agent:()=>ask('Agent Orbit',check('agent','Đăng ký máy và bật lịch',connections.agent)+hint('Mô phỏng heartbeat, dữ liệu Trang, tồn kho và cảnh báo.'),f=>{connections.agent=!!f.agent;finish('Đã cập nhật agent')}),
 rescan:()=>handlers.account(Math.max(0,accounts.findIndex(a=>!a.ok))),
 telegram:()=>ask('Telegram',check('enabled','Nhận thông báo',connections.telegram)+hint('Kênh Studio · Không nhập token thật'),f=>{connections.telegram=!!f.enabled;finish('Đã lưu kênh mẫu')}),
 message:()=>ask('Tin nhắn thử',area('message','Nội dung','Báo cáo lượt đăng · '+rows.filter(done).length+' bản ghi'),f=>{if(!connections.telegram||!connections.network)return 'Kênh đang tắt hoặc mất mạng';finish('Tin mẫu · '+f.message)},'Mô phỏng gửi'),
 supervise:()=>{connections.supervisor=!connections.supervisor;finish('Đã đổi chế độ giám sát')},
 maintenance:i=>confirmMock(toolsList[i][0],toolsList[i][1],()=>maintenance[i]=toolsList[i][2],'Mô phỏng'),
 retryFB:()=>modal('Đối soát trước khi thử lại','<div class="pad">'+(rows.filter(blocked).map(x=>item(stories[x.i].title,labels[x.status],btn('edit:'+x.id,x.status==='verify'?'Xác minh':'Xử lý'))).join('')||empty('Không có bài lỗi'))+'</div>')
});
render();
