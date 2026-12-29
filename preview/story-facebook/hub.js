const handlers={},screens={},groups=[
 ['Workspace',['home','stories','queue']],
 ['Sản xuất',['create','media','audio','presets']],
 ['Facebook',['accounts','pages','calendar','history']],
 ['Tự động hóa',['stock','auto','follow','repost']],
 ['Hệ thống',['reports','sync','settings','admin']]
];
Object.assign(marks,{
 home:'M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z',
 list:'M8 6h12M8 12h12M8 18h8M3 6h.1M3 12h.1M3 18h.1',
 music:'M9 17V5l11-2v12M9 17a3 3 0 1 1-6 0 3 3 0 0 1 6 0M20 15a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
 users:'M15 20v-2a6 5 0 0 0-12 0v2M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M17 4a3 3 0 0 1 0 6m0 3q5 1 4 7',
 spark:'M10 2l2.3 6.5L19 11l-6.7 2.5L10 20l-2.3-6.5L1 11l6.7-2.5zM19 15v6m-3-3h6',
 chart:'M4 20h16M6 16v-5m6 5V4m6 12V8',
 chat:'M21 12a9 9 0 0 1-13 8l-5 1 1-5A9 9 0 1 1 21 12M8 10h8m-8 4h5',
 bolt:'M13 2 4 14h7l-1 8 10-13h-8z',
 upload:'M12 16V3M6 9l6-6 6 6M4 15v5h16v-5',
 tune:'M4 7h4m4 0h8M4 17h9m4 0h3M12 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
 shield:'M12 2 3 6v6q0 6 9 10 9-4 9-10V6zM8 12l3 3 5-6',
 box:'M3 7l9-5 9 5v10l-9 5-9-5zM3 7l9 5 9-5m-9 5v10M7 5l9 5',
 more:'M5 12h.1M12 12h.1M19 12h.1',
 arrow:'M5 12h14m-6-6 6 6-6 6'
});
Object.assign(nav,{
 home:['home','Tổng quan'],stories:['stack','Stories'],queue:['list','Hàng đợi'],create:['spark','Tạo story'],media:['image','Thư viện media'],audio:['music','Âm thanh'],presets:['tune','Presets'],
 accounts:['users','Tài khoản'],pages:['pages','Fanpage'],calendar:['calendar','Lịch đăng'],history:['history','Lịch sử'],stock:['box','Kho nguồn'],auto:['bolt','Autopost'],follow:['chat','Follow-up'],repost:['reset','Auto Repost'],reports:['chart','Báo cáo'],sync:['link','Đồng bộ'],settings:['tune','Cấu hình'],admin:['shield','Bảo trì']
});
Object.assign(labels,{deleted:'Đã gỡ'});
let subview='',workspace='Story Lab', onAccept;
const eventLog=[['09:39','Website','Đã đăng bài trên Nhật ký phố'],['09:31','Facebook','Một bài cần xác minh'],['09:15','Orbit','Đã nhận 3 bộ phim'],['08:00','Facebook','Reel đã xác minh']];
function logEvent(kind,title){
 eventLog.unshift([new Date().toLocaleTimeString('vi-VN',{hour:'2-digit',minute:'2-digit'}),kind,title]);
}
function finish(msg,kind=nav[view][1]){
 panel.close(); if(msg){logEvent(kind,msg);toast(msg)}render();
}
function register(routes,actions){Object.assign(screens,routes);Object.assign(handlers,actions)}
function tabs(labels,selected,cmd='tab'){
 return `<div class="tabs">${Object.entries(labels).map(([k,t])=>act(cmd+':'+k,esc(t),k==selected?'on':'')).join('')}</div>`
}
const tag=(text,tone='neutral')=>`<span class="pill ${tone}"><i></i>${esc(text)}</span>`;
const btn=(k,label,ic,cls='minor')=>act(k,(ic?icon(ic):'')+label,cls);
const primary=(k,t,i='add')=>btn(k,t,i,'primary');
const mini=(k,i,title)=>act(k,icon(i),'bare',title);
const empty=(t='Chưa có dữ liệu')=>`<p class="blank">${esc(t)}</p>`;
const strip=(...items)=>`<div class="strip">${items.join('')}</div>`;
const box=(title,body,action='')=>`<section class="box unit"><div class="bar"><h2>${title}</h2>${action}</div>${body||empty()}</section>`;
const item=(title,desc='',actions='',art='')=>`<div class="item">${art}<div class="grow"><strong>${esc(title)}</strong><small>${esc(desc)}</small></div>${actions}</div>`;
const thumb=i=>`<div class="thumb">${printArt(i)}</div>`;
const field=(key,label,v='',type='text',attrs='')=>`<label>${label}<input type="${type}" name="${key}" value="${esc(v)}" ${attrs}></label>`;
const area=(key,label,v='',num=3)=>`<label>${label}<textarea name="${key}" rows="${num}">${esc(v)}</textarea></label>`;
const select=(key,label,opts,v)=>`<label>${label}<select name="${key}">${(Array.isArray(opts)?opts.map((o,i)=>choice(i,o,v)):Object.entries(opts).map(([i,o])=>choice(i,o,v))).join('')}</select></label>`;
const check=(key,label,v)=>`<label class="inline"><input type="checkbox" name="${key}" ${v?'checked':''}>${label}</label>`;
const pair=(a,b)=>`<div class="pair">${a}${b}</div>`;
const hint=(msg,err=false)=>`<div class="hint ${err?'warn':''}">${icon(err?'warning':'check')}<span>${esc(msg)}</span></div>`;
function ask(title,fields,accept,label='Lưu',wide=false){
 onAccept=accept;
 modal(title,`<form id="ask" class="form">${fields}<div id="problem" role="alert"></div><footer>${act('close','Hủy','bare')}<button type="submit" class="primary">${label}</button></footer></form>`);
 if(wide)panel.classList.add('wide')
}
function confirmMock(title,desc,fn,label='Xác nhận'){
 ask(title,hint(desc,true),()=>{fn();finish(title)},label)
}
function readForm(form){return Object.fromEntries(new FormData(form))}
document.addEventListener('submit',e=>{
 e.preventDefault();
 if(e.target.id==='ask'){
  const problem=onAccept(readForm(e.target));
  if(typeof problem==='string'&&$('#problem'))$('#problem').textContent=problem;
 }
 if(e.target.id==='creator')createSubmit(e.target,e.submitter.value);
});
function render(){
 const counts={queue:activeJobs().length,stories:available().length,pages:pages.length,follow:rows.filter(followable).length};
 const section=groups.find(([,keys])=>keys.includes(view))[0];
 const rail=$('#rail'),y=rail.scrollTop;
 rail.innerHTML=`<div class="logo"><b>S</b><div>S<em>STORY</em>TOOL<small>CONTENT STUDIO</small></div>${mini('collapse','panel','Thu gọn / mở rộng')}</div>
 ${act('workspaces',icon('folder')+'<div><small>WORKSPACE</small>'+esc(workspace)+'</div>'+icon('down'),'workspace','Chọn workspace')}
 ${groups.map(([title,keys])=>'<small>'+title+'</small>'+keys.map(k=>act('go:'+k,icon(nav[k][0])+'<span>'+nav[k][1]+'</span>'+(counts[k]?'<b>'+counts[k]+'</b>':''),'nav '+(view===k?'active':''),nav[k][1])).join('')).join('')}`;
 rail.scrollTop=y;
 const alerts=rows.filter(blocked).length+accounts.filter(a=>!a.ok).length+stories.filter(s=>s.error&&!s.archived).length;
 $('#top').innerHTML=`${mini('mobile','menu','Menu').replace('class="bare"','class="bare mobile"')}<span>${section}</span>${icon('right')}<strong>${nav[view][1]}</strong>
 <span class="sample"><i></i>Dữ liệu mẫu</span>${btn('explore','Khám phá','list','minor guide')}${mini('finder','search','Tìm chức năng') }${act('inbox',icon('bell')+(alerts?'<b>'+alerts+'</b>':''),'bare','Cần xử lý')}${mini('restart','reset','Đặt lại bản thử')}<span class="user">SN</span>`;
 $('#work').innerHTML=screens[view]();
}
function problems(){
 return accounts.map((a,i)=>a.ok?'':item(a.name,'Cần xác minh tài khoản',btn('account:'+i,'Kiểm tra'),icon('users'))).join('')+
 rows.filter(blocked).map(x=>item(stories[x.i].title,pages[x.p][0]+' · '+labels[x.status],btn('edit:'+x.id,'Xem'),thumb(stories[x.i].art))).join('')+
 stories.map((s,i)=>!s.archived&&s.error?item(s.title,s.error,btn('detail:'+i+':2','Sửa'),thumb(s.art)):'').join('')||empty('Mọi việc đã xử lý xong')
}
function metrics(values){
 return '<div class="metrics">'+values.map(([key,name,value,desc,c])=>act('go:'+key,`<span>${icon(nav[key][0])}${name}</span><strong>${esc(value)}</strong><small>${esc(desc)}</small>`,'metric '+c)).join('')+'</div>';
}
function home(){
 const day=rows.filter(x=>x.date===today&&x.status!=='deleted').sort((a,b)=>a.t.localeCompare(b.t));
 const upcoming=day.filter(x=>!done(x));
 const sent=rows.filter(x=>x.status==='sent');
 return heading('Tổng quan','Hoạt động trong ngày · '+md(today)+' · Giờ Việt Nam',btn('go:calendar','Lịch đăng','calendar')+primary('go:create','Tạo story'))+
 metrics([['stories','Stories',available().length,activeJobs().length+' bài trong hàng đợi','planned'],['pages','Fanpage',pages.filter((_,p)=>active(p)).length+'/'+pages.length,'Trang đang hoạt động','sent'],['calendar','Lịch hôm nay',day.length,upcoming.length+' bài sắp tới','draft'],['reports','Lượt xem',num(sent.reduce((n,x)=>n+(x.views||0),0)),'Bài đã xác minh','cyan']])+
 `<div class="columns"><div>${box('Lịch hôm nay',day.map(x=>item(stories[x.i].title,x.t+' · '+pages[x.p][0],act('edit:'+x.id,badge(x.status),'bare'),thumb(stories[x.i].art))).join(''),mini('go:calendar','arrow','Xem lịch'))}</div>
 <div>${box('Hiệu suất 7 ngày',chart(7),mini('go:reports','arrow','Xem báo cáo'))}${box('Cần xử lý',problems(),mini('inbox','bell','Thông báo'))}</div></div>`
}
function historyView(){
 const list=rows.filter(onPage).filter(done).sort((a,b)=>(b.date+b.t).localeCompare(a.date+a.t));
 return heading('Lịch sử','Kiểm tra kết quả theo từng Trang.',pageFilter()+btn('retryFB','Đối soát','reset'))+timeline(list,true);
}
register({home,calendar,history:historyView},{
 tab:key=>{subview=key;render()},
 restart:()=>confirmMock('Đặt lại bản thử','Xóa thay đổi trong tab và khôi phục dữ liệu mẫu ban đầu.',()=>location.reload(),'Đặt lại'),
 inbox:()=>modal('Cần xử lý','<div class="pad">'+problems()+'</div>'),
 finder:()=>{modal('Tìm trong Studio','<div class="form"><input id="find" placeholder="Tên màn hình, story hoặc Fanpage"><div id="found"></div></div>');$('#find').oninput=()=>{
 const q=$('#find').value.toLowerCase();
 $('#found').innerHTML=[...Object.entries(nav).map(([k,[i,t]])=>[t,'go:'+k,i]),...stories.map((s,i)=>[s.title,'detail:'+i,'stack']),...pages.map((p,i)=>[p[0],'page:'+i,'pages'])].filter(([t])=>t.toLowerCase().includes(q)).map(([t,k,i])=>btn(k,esc(t),i,'nav')).join('')||empty()
 };$('#find').oninput();$('#find').focus()}
});
document.addEventListener('keydown',e=>{if(e.key==='Escape')document.body.classList.remove('mobileOpen')});
