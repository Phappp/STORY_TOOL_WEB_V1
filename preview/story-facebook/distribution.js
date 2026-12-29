const accounts=[
 {name:'Minh Anh',browser:'Chrome',profile:'Studio 01',ok:true},
 {name:'Quốc Bảo',browser:'ixBrowser',profile:'Travel 02',ok:true},
 {name:'Hải Yến',browser:'GPMLogin',profile:'Home 03',ok:true},
 {name:'Hà My',browser:'Chrome',profile:'Kitchen 04',ok:false}
];
const sources=['Ren Muse','Orbit','Kho nội bộ'];
const settings=pages.map((p,i)=>({owner:i,enabled:true,auto:i!==3,category:p[4],source:i%2,mode:0,limit:4}));
const active=p=>settings[p].enabled&&accounts[settings[p].owner].ok;
const num=v=>Number(v).toLocaleString('vi-VN');
const stock=['Tiếng gọi mùa hè','Những chuyến tàu đêm','Nhà bên sườn đồi','Lời hẹn bên biển','Sớm trên đồng hoa','Chợ đêm phố Hội','Bên hiên nhà','Bình yên nơi đảo xa','Tìm lại mùa thu','Những lá thư cũ','Khoảnh khắc bình minh','Căn bếp tuổi thơ'].map((title,i)=>({title,p:i%4,source:i%2,art:i%6,status:i===5?'missing':i===8?'used':i===10?'failed':'ready'}));
const shots=['Nhịp sống phố phường','Bên dòng sông xanh','Bữa sáng ngày mưa','Con đường qua núi','Khung trời trong ô cửa'];
shots.forEach((title,j)=>{
 const i=addStory(title,title+'. Cùng khám phá câu chuyện hôm nay.',{photo:true,video:true,origin:sources[j%2],art:j});
 if(j<4)seed(i,[0,1,2,1][j],[-1,-2,-3,-4][j],'15:00','sent','reel')
});
stories[0].origin=sources[0];stories[0].video=true;rows[0].kind='reel';
stories[8].origin=sources[1];rows[8].kind='reel';
stories[9].text=stories[1].text;
addStory('Thung lũng mùa sương','Đón nắng đầu ngày trong thung lũng.',{workspace:'Travel Lab',art:3,photo:true});
rows.forEach(x=>{
 x.views=x.status==='sent'?[15640,21580,9300,4820,36120,7920][x.id%6]:0;
 x.comments=x.id%15+3;x.ep2=x.id%2===0;x.link=x.id===15;x.reply=x.link;
});
const plan={times:'08:00, 13:00, 18:00, 21:00',gap:3,parallel:5,budget:180,every:60,enabled:true,retry:true,days:30};
const thresholds=[{views:20000,comments:10,mode:0},{views:30000,comments:15,mode:0}];
const followable=x=>x.status==='sent'&&x.kind==='reel'&&!x.expired;
function hit(x,k=0){
 const t=thresholds[k],checks=[];
 if(t.views)checks.push(x.views>=t.views);
 if(t.comments)checks.push(x.comments>=t.comments);
 return !checks.length||(t.mode?checks.every(Boolean):checks.some(Boolean));
}
function accountView(){
 return heading('Tài khoản','Quản lý hồ sơ trình duyệt và quyền trên từng Trang.',btn('checkProfiles','Đối chiếu','check')+primary('scan','Quét hồ sơ','search'))+
 box('Hồ sơ trình duyệt',accounts.map((a,j)=>item(a.name,a.browser+' · '+a.profile+' · '+settings.filter(s=>s.owner===j).length+' Trang',tag(a.ok?'Sẵn sàng':'Checkpoint',a.ok?'sent':'issue')+btn('account:'+j,'Quản lý'),'<span class="user">'+esc(a.name[0])+'</span>')).join(''))+
 hint('Quét thử dùng hồ sơ giả. Quét GPM đầy đủ trong bản thật có thể dọn dữ liệu cũ nếu bật tùy chọn này.',true)
}
function fans(){
 return heading('Fanpage',settings.filter((_,j)=>active(j)).length+' Trang đang hoạt động · '+pages.length+' Trang đã gắn',btn('go:accounts','Tài khoản','users')+primary('scan','Quét Trang','search'))+
 '<div class="shelf">'+pages.map(([name,,color],p)=>{
 const c=settings[p];return `<article class="box fan" style="--shade:${color}"><div>${avatar(p)}<div><h3>${name}</h3><p>${esc(accounts[c.owner].name)} · ${accounts[c.owner].browser}</p></div></div>
 ${strip(tag(active(p)?'Đang hoạt động':'Tạm dừng',active(p)?'sent':'issue'),tag(c.auto?(c.mode?'Auto Repost':'Autopost'):'Thủ công'))}
 <small>${sources[c.source]} · ${esc(c.category)} · ${c.limit} bài/ngày</small>
 <footer>${btn('page:'+p,'Thiết lập','tune')}${btn('calendar:'+p,'Xem lịch','calendar')}</footer></article>`
 }).join('')+'</div>'
}
const stockLabels={ready:'Sẵn sàng',missing:'Thiếu link',used:'Đã dùng',failed:'Lỗi nguồn',held:'Đã giữ chỗ'};
const stockTones={ready:'sent',missing:'draft',used:'neutral',failed:'issue',held:'planned'};
function warehouse(){
 const k=subview||'all',arr=stock.filter(s=>onPage(s)&&(k==='all'||s.status===k));
 return heading('Kho nguồn','Nội dung từ Ren Muse, Orbit và kho nội bộ.',pageFilter()+primary('fill','Bổ sung kho','add'))+
 strip(btn('muse','Đồng bộ Muse','reset'),btn('routes','Gán chủ đề','stack'),btn('release','Bộ lỗi','warning'),btn('cleanup','Dọn kho','box'))+
 box('Tồn kho',arr.map(s=>item(s.title,sources[s.source]+' · '+pages[s.p][0]+' · '+settings[s.p].category,tag(stockLabels[s.status],stockTones[s.status])+mini('stockItem:'+stock.indexOf(s),'right','Chi tiết bộ'),thumb(s.art))).join(''),tabs({all:'Tất cả',...stockLabels},k))
}
function stockItem(j){
 const s=stock[j];
 modal(esc(s.title),'<div class="form">'+item(pages[s.p][0],sources[s.source],tag(stockLabels[s.status],stockTones[s.status]),thumb(s.art))+
 ['Video tập 1','Caption tập 1','Bình luận tập 2','Link đầy đủ'].map((k,i)=>item(k,i===3?'Blog':'File mẫu',tag(i===3&&s.status==='missing'||i===0&&s.status==='failed'?'Thiếu':'Đã có',i===3&&s.status==='missing'||i===0&&s.status==='failed'?'issue':'sent'))).join('')+
 (s.status==='ready'?primary('use:'+j,'Chuẩn bị Reel','reel'):s.status==='missing'?btn('fixLink:'+j,'Bổ sung link'):s.status==='failed'?btn('release','Xem lỗi'):s.status==='held'?btn('unhold:'+j,'Trả lại kho'):tag('Đã khóa chống trùng'))+'</div>')
}
function published(x){
 x.status='sent';x.failure='';
 x.views??=0;x.comments??=0;
 const source=stock.find(s=>s.i===x.i);
 if(source)source.status='used';
 logEvent('Xác minh',stories[x.i].title+' · '+pages[x.p][0]);
}
function reserve(s){
 if(s.i===undefined)s.i=addStory(s.title,s.title+' · Đón xem phần tiếp theo trong bình luận.',{photo:true,video:true,origin:sources[s.source],art:s.art,workspace,boundPage:s.p});
 s.status='held';return s.i
}
function addStock(p,source,n){
 for(let j=0;j<n;j++)stock.unshift({title:settings[p].category+' · Tập '+(stock.length+1),source,p,art:stock.length%6,status:'ready'})
}
function autoView(){
 return heading('Autopost','Lịch lặp theo tài khoản · GMT+7',btn('schedule','Giờ chạy','clock')+primary('cycle','Thử một lượt','bolt'))+
 box('Điều phối',item(plan.enabled?(plan.times||'Chưa có giờ chạy'):'Đã tạm dừng',plan.parallel+' tài khoản song song · cách '+plan.gap+' phút · tối đa '+plan.budget+' phút',btn('togglePlan',plan.enabled?'Tạm dừng':'Bật lịch'))+
 item('Theo dõi sau đăng','Mỗi '+plan.every+' phút · '+(plan.retry?'Có thử lại':'Không thử lại'),btn('go:follow','Follow-up')))+
 box('Theo Fanpage',settings.map((c,p)=>item(pages[p][0],(c.mode?'Auto Repost':sources[c.source])+' · '+stock.filter(s=>s.p===p&&s.status==='ready').length+' bộ sẵn sàng · '+c.limit+' bài/ngày',tag(!active(p)?'Bị chặn':c.auto?'Đã bật':'Đã tắt',!active(p)?'issue':c.auto?'sent':'neutral')+mini('page:'+p,'tune','Thiết lập'),avatar(p))).join(''))+logs('Autopost')
}
function eligibleFor(p){
 return rows.filter(x=>x.p===p&&followable(x)&&stories[x.i].origin&&stories[x.i].video).sort((a,b)=>b.views-a.views)
}
function candidates(){
 return settings.map((c,p)=>{
  const count=rows.filter(x=>x.p===p&&x.date===today&&['sent','planned','verify'].includes(x.status)).length;
  let skip=!active(p)?'Ngoài phạm vi':!c.auto?'Đã tắt':count>=c.limit?'Đủ hạn mức':'';
  const best=c.mode&&eligibleFor(p)[0];
  const s=(!c.mode||c.fallback)&&stock.find(s=>s.p===p&&s.status==='ready'&&s.source===c.source);
  return {p,best,s,skip:skip||(!best&&!s?'Chưa có nguồn phù hợp':'')}
 })
}
function stageReel(i,p,repost=false){
 let d=0,t;
 do{
  const list=rows.filter(x=>x.p===p&&x.date===daykey(date(d))&&x.status!=='deleted');
  t=list.length>=settings[p].limit?null:plan.times.split(',').map(t=>t.trim()).sort().find(t=>(d||t>'09:40')&&!list.some(x=>x.t===t));
  if(!t)d++;
 }while(!t&&d<31);
 if(!t)return false;
 const id=Math.max(0,...rows.map(r=>r.id))+1;
 rows.push({id,p,i,t,date:daykey(date(d)),status:'draft',kind:'reel',text:stories[i].text,ai:true,views:0,comments:0,repost});
 selected=daykey(date(d));return true;
}
function cycle(){
 const list=candidates();
 ask('Duyệt lượt Autopost',hint('Lượt thử chỉ tạo nháp theo các giờ trống. Bạn duyệt từng bài trong lịch.')+list.map(({p,best,s,skip})=>item(pages[p][0],skip||(best?stories[best.i].title:s.title),skip?tag('Bỏ qua','draft'):check('c'+p,'Chọn',true),avatar(p))).join(''),f=>{
  let n=0;
  for(const {p,best,s,skip} of list)if(!skip&&f['c'+p]){
   if(best&&rows.some(r=>r.i===best.i&&r.p===p&&!done(r)))continue;
   if(stageReel(best?best.i:reserve(s),p,!!best))n++;
   else if(!best)s.status='ready'
  }
  if(!n)return 'Không có bài mới. Kiểm tra lựa chọn, hạn mức và các bản nháp.';
  finish('Đã tạo '+n+' bản nháp','Autopost');go('calendar')
 },'Tạo nháp')
}
function follow(){
 const f=thresholds[0],set=rows.filter(x=>followable(x)&&onPage(x));
 return heading('Follow-up','Theo dõi Reel và bình luận sau đăng.',pageFilter()+primary('scanStats','Cập nhật','reset'))+
 box('Ngưỡng gắn link',item(num(f.views)+' lượt xem '+(f.mode?'và':'hoặc')+' '+f.comments+' bình luận','Theo dõi '+plan.days+' ngày · Loại bình luận của Trang',btn('threshold:0','Chỉnh ngưỡng','tune')))+
 box('Reel đang theo dõi',set.map(x=>item(stories[x.i].title,pages[x.p][0]+' · '+num(x.views)+' lượt xem · '+x.comments+' bình luận',tag(x.reply?'Đủ liên kết':!x.ep2?'Thiếu tập 2':hit(x)?'Đạt ngưỡng':'Đang chờ',x.reply?'sent':!x.ep2?'issue':'draft')+btn('followItem:'+x.id,'Xem'),thumb(stories[x.i].art))).join(''),btn('bulkFollow','Xử lý theo lô'))
}
function followItem(id){
 const x=byId(id);
 modal('Theo dõi sau đăng','<div class="form">'+item(stories[x.i].title,pages[x.p][0],tag(num(x.views)+' lượt xem'),thumb(stories[x.i].art))+
 ['Bình luận tập 2','Bình luận link','Trả lời dưới tập 2'].map((t,i)=>item(t,['Dùng bản tập 2 đã lưu','Khi đạt ngưỡng hoặc đến hạn','Sau khi có bình luận link'][i],x[['ep2','link','reply'][i]]?tag('Xong','sent'):btn('comment:'+id+':'+i,'Thử gửi'))).join('')+
 hint(x.note||'Lần đọc chỉ số gần nhất thành công.')+strip(btn('final:'+id,'Mô phỏng hết hạn'),btn('metric:'+id,'Thay số liệu'))+'</div>')
}
function repost(){
 const k=thresholds[1];
 return heading('Auto Repost','Chọn lại Reel đã đăng trên cùng một Trang.',btn('threshold:1','Ngưỡng đăng lại','tune')+primary('cycle','Thử một lượt','bolt'))+
 hint('Chế độ Top views lấy bài có lượt xem cao nhất. Các bộ lọc tuổi bài, thời gian chờ và giới hạn số lần chưa được luồng thật áp dụng.',true)+
 box('Chế độ theo Trang',pages.map((a,p)=>{
 const x=eligibleFor(p)[0];
 return item(a[0],x?stories[x.i].title+' · '+num(x.views)+' lượt xem':'Chưa có Reel đủ điều kiện',tag(settings[p].mode?'Top views':'Kho nguồn',settings[p].mode?'draft':'neutral')+btn('repostConfig:'+p,'Thiết lập'),avatar(p))}).join(''))+
 box('Đăng lại hôm sau',rows.filter(followable).map(x=>item(stories[x.i].title,pages[x.p][0]+' · '+num(x.views)+' lượt xem · '+x.comments+' bình luận',x.again?tag('Đã xếp','planned'):hit(x,1)?btn('again:'+x.id,'Xếp ngày mai'):tag('Chưa đạt'))).join(''),tag(num(k.views)+' views '+(k.mode?'và':'hoặc')+' '+k.comments+' BL'))
}
register({accounts:accountView,pages:fans,stock:warehouse,auto:autoView,follow,repost},{
 account:i=>{
 const a=accounts[i];
 ask('Hồ sơ · '+esc(a.name),select('browser','Trình duyệt',['Chrome','GPMLogin','ixBrowser'],['Chrome','GPMLogin','ixBrowser'].indexOf(a.browser))+field('profile','Tên hồ sơ mẫu',a.profile)+check('ok','Đã xác minh tài khoản',a.ok)+hint('Bỏ xác minh để thử checkpoint trên các Trang liên quan.',true),f=>{
 if(!f.profile.trim())return 'Cần tên hồ sơ';
 Object.assign(a,{profile:f.profile,browser:['Chrome','GPMLogin','ixBrowser'][f.browser],ok:!!f.ok});finish('Đã cập nhật hồ sơ mẫu')
 })
 },
 checkProfiles:()=>modal('Đối chiếu hồ sơ','<div class="pad">'+accounts.map((a,i)=>item(a.profile,a.browser,btn('account:'+i,a.ok?'Đã khớp':'Xác minh'))).join('')+'</div>'),
 scan:()=>ask('Quét hồ sơ mẫu',select('type','Phạm vi',['Chrome và GPM','ixBrowser','GPMLogin','Chrome'],0)+hint('Tạo một Trang mẫu mới. Không mở trình duyệt thật.'),f=>{
 const p=pages.length,j=[0,1,2,0][f.type];pages.push(['Trang mẫu '+p,'P'+p,'#4c6487',accounts[j].browser,'Du lịch']);settings.push({...settings[0],owner:j,auto:false});finish('Tìm thấy Trang mẫu '+p);go('pages')
 },'Quét thử'),
 page:i=>{
 const c=settings[i];
 ask(pages[i][0],select('owner','Tài khoản',accounts.map(a=>a.name+' · '+a.browser),c.owner)+pair(select('source','Nguồn',sources,c.source),field('category','Chủ đề',c.category))+field('limit','Hạn mức mỗi ngày',c.limit,'number','min="1" max="30" required')+check('enabled','Trong phạm vi cho phép',c.enabled)+check('auto','Tự động đăng',c.auto)+(!active(i)?hint('Kiểm tra tài khoản và quyền quản lý trước khi nhận lịch.',true):''),f=>{
 Object.assign(c,{owner:+f.owner,category:f.category,source:+f.source,limit:+f.limit,auto:!!f.auto,enabled:!!f.enabled});finish('Đã cập nhật Trang')
 })
 },
 stockItem,cycle,followItem,
 use:j=>{const s=stock[j];if(!active(s.p))return $('#dialogTitle').textContent='Trang đang tạm ngừng';
 const i=reserve(s);draft={p:s.p,i,kind:'reel',ai:true,text:stories[i].text,date:today,t:'20:00'};editor()},
 unhold:j=>{const s=stock[j];if(rows.some(x=>x.i===s.i&&x.status!=='deleted'))return $('#dialogTitle').textContent='Đã có bài trên lịch';s.status='ready';finish('Đã trả vào kho')},
 fill:()=>ask('Bổ sung kho',select('p','Trang',pages.map(p=>p[0]),page<0?0:page)+select('source','Nguồn',sources,1)+field('count','Số bộ',3,'number','min="1" max="15" required'),f=>{addStock(+f.p,+f.source,+f.count);page=-1;subview='';finish('Đã bổ sung '+f.count+' bộ')}),
 muse:()=>confirmMock('Đồng bộ Muse','Mô phỏng chuyển bộ hoàn chỉnh và bổ sung link blog. Không di chuyển file thật.',()=>{addStock(0,0,2);stock.filter(s=>!s.source&&s.status==='missing').forEach(s=>s.status='ready')}),
 routes:()=>ask('Phân phối theo chủ đề',field('topic','Chủ đề','Du lịch')+pages.map((p,i)=>check('p'+i,p[0],false)).join(''),f=>{settings.forEach((c,i)=>{if(f['p'+i]&&active(i)){c.category=f.topic;c.source=1}});finish('Đã gán nhóm Orbit cho Trang đủ quyền')}),
 fixLink:j=>ask('Bổ sung link',field('url','Blog','https://blog.example/story','url','required'),f=>{stock[j].url=f.url;stock[j].status='ready';finish('Đã lưu link')}),
 release:()=>modal('Giải phóng bộ lỗi','<div class="form">'+hint('Bản thật ghi nhận yêu cầu nhưng bộ lỗi vẫn bị loại. Chỉ mô phỏng ghi sổ, không cho đăng lại.',true)+stock.map((s,j)=>s.status==='failed'?item(s.title,pages[s.p][0],s.released?tag('Đã ghi sổ'):btn('releaseOne:'+j,'Ghi sổ')):'').join('')+btn('releaseOne:all','Ghi sổ tất cả')+'</div>'),
 releaseOne:j=>{stock.forEach((s,i)=>{if(s.status==='failed'&&(j==='all'||i==j))s.released=true});handlers.release()},
 cleanup:()=>confirmMock('Dọn kho thử','Mô phỏng dọn media cũ của các bộ đã dùng. Giữ lịch sử và nội dung gốc.',()=>stock.filter(s=>s.status==='used').forEach(s=>{s.cleaned=true;s.title+=' · Đã dọn'})),
 schedule:()=>ask('Lịch tự động',field('times','Giờ chạy hằng ngày',plan.times)+pair(field('parallel','Tài khoản song song',plan.parallel,'number','min="1" required'),field('gap','Khoảng cách (phút)',plan.gap,'number','min="0" step="0.5" required'))+pair(field('budget','Giới hạn lượt (phút)',plan.budget,'number','min="1" required'),field('every','Follow-up mỗi (phút)',plan.every,'number','min="1" required'))+check('retry','Thử lại sau khi xác minh',plan.retry)+hint('Mô phỏng lịch Windows. Bấm Thử một lượt để chạy trong tab.'),f=>{
 if(!f.times.split(',').every(t=>/^([01]\d|2[0-3]):[0-5]\d$/.test(t.trim())))return 'Nhập HH:MM, ngăn cách bằng dấu phẩy';
 Object.assign(plan,f,{retry:!!f.retry});finish('Đã cập nhật lịch thử')
 }),
 togglePlan:()=>{plan.enabled=!plan.enabled;finish(plan.enabled?'Đã bật lịch':'Đã dừng lịch')},
 threshold:j=>{const t=thresholds[j];ask(+j?'Ngưỡng đăng lại':'Ngưỡng gắn link',pair(field('views','Lượt xem',t.views,'number','min="0" required'),field('comments','Bình luận',t.comments,'number','min="0" required'))+select('mode','Quy tắc',['Đạt một điều kiện','Đạt cả hai'],t.mode)+field('days','Số ngày theo dõi',plan.days,'number','min="1" required'),f=>{
 thresholds[j]={views:+f.views,comments:+f.comments,mode:+f.mode};plan.days=+f.days;finish('Đã cập nhật ngưỡng')
 })},
 scanStats:()=>{rows.filter(followable).filter(onPage).forEach(x=>{x.views+=1250;x.comments+=2});finish('Đã cập nhật lượt xem mẫu')},
 metric:id=>{const x=byId(id);ask('Chỉ số mẫu',field('views','Lượt xem',x.views,'number','min="0"')+field('comments','Bình luận',x.comments,'number','min="0"'),f=>{x.views=+f.views;x.comments=+f.comments;finish('Đã cập nhật')})},
 comment:(id,k)=>{const x=byId(id);
 if(!active(x.p))x.note='Trang chưa sẵn sàng';
 else if(+k&&!hit(x))x.note='Chưa đạt ngưỡng';
 else if(+k===2&&(!x.ep2||!x.link))x.note='Cần bình luận tập 2 và link trước';
 else{x[['ep2','link','reply'][k]]=true;x.note='Đã gửi bình luận mẫu';logEvent('Follow-up',x.note)}
 render();followItem(id)},
 final:id=>confirmMock('Hoàn tất theo dõi','Mô phỏng lượt cuối, thêm liên kết và chuyển sang hết hạn.',()=>Object.assign(byId(id),{expired:true,ep2:true,link:true,reply:true})),
 bulkFollow:()=>confirmMock('Xử lý sau đăng','Bổ sung tập 2 và gắn link khi đạt ngưỡng cho các Trang đang hoạt động.',()=>rows.filter(followable).filter(onPage).filter(x=>active(x.p)).forEach(x=>{x.ep2=true;if(hit(x))x.link=x.reply=true})),
 repostConfig:i=>{const c=settings[i];ask('Chế độ · '+pages[i][0],select('mode','Nguồn bài',['Kho nguồn','Top views cùng Trang'],c.mode)+check('fallback','Dùng kho nếu thiếu ứng viên',c.fallback)+eligibleFor(+i).map(x=>item(stories[x.i].title,num(x.views)+' lượt xem')).join(''),f=>{c.mode=+f.mode;c.fallback=!!f.fallback;finish('Đã lưu chế độ')})},
 again:id=>{const x=byId(id);if(!active(x.p))return toast('Trang tạm dừng');const t=plan.times.split(',').map(s=>s.trim()).find(t=>!rows.some(y=>y.p===x.p&&y.t===t&&offset(y.date)===1));if(!t)return toast('Ngày mai đã kín lịch');
 x.again=true;rows.push({...x,id:Math.max(...rows.map(r=>r.id))+1,date:daykey(date(1)),t,status:'draft',views:0,comments:0,repost:true,ep2:false,link:false,reply:false});finish('Đã xếp bản nháp ngày mai')},
 notFound:id=>{draft={...byId(id),failure:'',status:'draft'};editor()},
 erase:id=>confirmMock('Gỡ Reel mẫu','Gỡ bài khỏi Trang mẫu. Lịch sử vẫn lưu trạng thái đã gỡ.',()=>byId(id).status='deleted')
});
