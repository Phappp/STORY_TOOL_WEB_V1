const $=s=>document.querySelector(s);
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const pad=x=>String(x).padStart(2,'0');
const base=new Date(new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Ho_Chi_Minh'}).format(new Date())+'T12:00:00');
base.setHours(12,0,0,0);
function date(offset){
  const d=new Date(base);
  d.setDate(d.getDate()+offset);
  return d;
}
const daykey=d=>[d.getFullYear(),pad(d.getMonth()+1),pad(d.getDate())].join('-');
const today=daykey(base);
const offset=k=>Math.round((new Date(k+'T12:00:00')-base)/86400000);
const md=k=>k.slice(8)+'/'+k.slice(5,7);
const dayTitle=k=>k===today?'Hôm nay':offset(k)===1?'Ngày mai':offset(k)===-1?'Hôm qua':md(k);
const pages=[
  ['Chuyện Hà Nội','HN','#256567','Chrome','Hà Nội'],
  ['Trốn Phố','TP','#995a3b','ixBrowser','Du lịch'],
  ['Một Góc Nhỏ','GN','#675481','GPMLogin','Đời sống'],
  ['Bếp Nhà','BN','#933d48','Chrome','Ẩm thực']
];
const stories=[
  ['Phố cổ một sớm bình yên','Sáu giờ sáng, những cánh cửa gỗ vừa hé mở. Phố còn thưa người, chỉ nghe tiếng chổi tre quét lá.'],
  ['Cà phê bên ô cửa nắng','Một chiếc bàn nhỏ, cà phê ấm và chút nắng cuối chiều. Góc ngồi yêu thích của bạn ở đâu?'],
  ['Một ngày trên vịnh Lan Hạ','Rời bến từ sáng sớm, chúng mình chèo qua những khe núi đá và dừng ở một bãi cát nhỏ.'],
  ['Đường qua rừng thông','Chuyến đi bắt đầu từ một con đường nhỏ dưới tán thông. Hãy nhớ mang theo áo ấm nhé.'],
  ['Đèn lên, phố cũng lên hương','Hàng quán bắt đầu đỏ lửa. Một bát mì nóng là đủ để thấy mình đang ở nhà.'],
  ['Đêm ở căn nhà trên đồi','Từ hiên nhà nhìn xuống, đèn thị trấn lấp lánh sau rặng thông.'],
  ['Hà Nội sau cơn mưa','Gió mang theo mùi đất ẩm. Trong những vũng nước nhỏ, phố ngược lên trời.'],
  ['Ba quán cà phê ngắm hoàng hôn','Ba điểm dừng chân cho những buổi chiều muốn đi chậm.'],
  ['Theo cánh buồm ra biển','Chúng mình ra khơi trước lúc mặt trời lên. Biển lúc ấy trong như một tấm kính.'],
  ['Lối về qua con dốc','Đi hết con dốc này là tới mùa hoa dại.']
].map(([title,text],i)=>({title,text,art:i,photo:i!==9,video:[2,3,5,8].includes(i)}));
const kinds={image:'Bài ảnh',text:'Bài chữ',reel:'Reel'};
const labels={sent:'Đã đăng',planned:'Đã lên lịch',draft:'Chờ duyệt',issue:'Cần xử lý',verify:'Cần xác minh'};
const nav={};
const rows=[];
function seed(i,p,d,t,status,kind='image'){
  rows.push({id:rows.length+1,i,p,date:daykey(date(d)),t,status,kind,text:stories[i].text,ai:true});
}
seed(0,0,0,'08:00','sent');
seed(1,2,0,'10:30','planned');
seed(2,1,0,'13:00','draft');
seed(3,1,0,'16:30','issue','reel');
seed(4,0,0,'19:00','planned');
seed(5,2,0,'21:00','draft');
seed(6,0,-1,'17:30','verify');
seed(7,2,-1,'09:30','sent');
seed(8,1,1,'08:30','planned');
seed(9,0,1,'11:00','draft','text');
seed(0,1,2,'14:30','draft');
seed(5,0,3,'20:00','planned');
seed(4,2,4,'18:00','draft');
seed(2,0,-2,'10:30','sent');
let view='home',selected=today,page=-1,filter='all',draft,storyQuery='',timer;
const byId=id=>rows.find(x=>x.id===Number(id));
const onPage=x=>page===-1||x.p===page;
const done=x=>['sent','verify','deleted'].includes(x.status);
const blocked=x=>['issue','verify'].includes(x.status);
const act=(action,body,cls='',title='')=>`<button type="button" class="${cls}" data-do="${action}" ${title?'title="'+title+'" aria-label="'+title+'"':''}>${body}</button>`;
const badge=x=>`<span class="pill ${x}"><i></i>${labels[x]}</span>`;
const avatar=p=>`<span class="face" style="--shade:${pages[p][2]}">${pages[p][1]}</span>`;
const pageName=p=>`<span class="pageName">${avatar(p)}${pages[p][0]}</span>`;
const choice=(val,name,current,disabled=false)=>`<option value="${val}" ${val==current?'selected':''} ${disabled?'disabled':''}>${esc(name)}</option>`;
function toast(msg){
  clearTimeout(timer); $('#notice').textContent=msg; $('#notice').classList.add('show');
  timer=setTimeout(()=>$('#notice').classList.remove('show'),3000);
}
function go(key){
  panel.close();view=key; filter='all';page=-1; storyQuery=''; subview=''; render();window.scrollTo(0,0);
}
function heading(name,sub,buttons=''){
  return `<div class="heading"><div><h1>${name}</h1><p>${sub}</p></div><div class="actions">${buttons}</div></div>`;
}
const pageFilter=()=>`<select id="pageFilter" aria-label="Lọc Fanpage">${choice(-1,'Tất cả Fanpage',page)}${pages.map((p,j)=>choice(j,p[0],page)).join('')}</select>`;
const add=()=>act('new',icon('add')+'Lên lịch','primary');
function calendar(){
  const d=new Date(selected+'T12:00:00'), first=offset(selected)-(d.getDay()+6)%7;
  const list=rows.filter(onPage).filter(x=>x.status!=='deleted'&&x.date===selected).sort((a,b)=>a.t.localeCompare(b.t));
  const shown=list.filter(x=>filter==='all'||(filter==='issue'?blocked(x):x.status===filter));
  return heading('Lịch đăng','Quản lý bài Facebook theo ngày và Fanpage.',pageFilter()+add())+
  `<div class="week box"><div class="month"><strong>Tháng ${d.getMonth()+1}, ${d.getFullYear()}</strong><span>GMT+7</span>
  ${act('today','Hôm nay','minor')}${act('week:-7',icon('left'),'bare','Tuần trước')}${act('week:7',icon('right'),'bare','Tuần sau')}</div>
  <div class="days">${Array.from({length:7},(_,j)=>{
    const a=date(first+j), key=daykey(a), items=rows.filter(x=>onPage(x)&&x.status!=='deleted'&&x.date===key);
    return act('day:'+key,`<span>${j===6?'CN':'Th '+(j+2)}</span><strong>${pad(a.getDate())}</strong><div>${items.slice(0,6).map(x=>'<i class="'+x.status+'"></i>').join('')}</div>`,'date '+(key===selected?'chosen ':'')+(key===today?'today':''),md(key)+' · '+items.length+' bài');
  }).join('')}</div></div>
  <div class="listhead"><h2>${dayTitle(selected)} <span>· ${list.length} bài</span></h2><div class="tabs">${['all','planned','draft','issue','sent'].map(k=>act('filter:'+k,labels[k]||'Tất cả',k===filter?'on':'')).join('')}</div></div>
  ${timeline(shown)}`;
}
function timeline(list,dates=false){
  return list.length?`<div class="box timeline">${list.map(x=>{
    const s=stories[x.i];
    return act('edit:'+x.id,`<div class="hour">${x.t}${dates?'<small>'+md(x.date)+'</small>':''}</div>
    <div class="thumb">${printArt(s.art)}</div><div class="copy"><strong>${esc(s.title)}</strong><small>${icon(x.kind)}${kinds[x.kind]}<em>·</em>Story ${pad(x.i+1)}</small></div>
    ${pageName(x.p)}${badge(x.status)}${icon('right')}`,'post');
  }).join('')}</div>`:`<div class="empty box">${icon('calendar')}<h2>Chưa có bài phù hợp</h2>${filter==='all'?add():act('filter:all','Xem tất cả')}</div>`;
}
const panel=$('#panel');
function modal(title,body){
  panel.classList.remove('wide');panel.scrollTop=0;
  panel.innerHTML=`<div class="cap"><h2 id="dialogTitle">${title}</h2>${act('close',icon('close'),'bare','Đóng')}</div>${body}`;
  if(!panel.open) panel.showModal();
}
function warning(){
  const x=draft,s=stories[x.i];
  if(!active(x.p))return "Trang chưa sẵn sàng. Hãy kiểm tra tài khoản và phạm vi.";
  if(!x.text.trim())return 'Hãy nhập caption.';
  if(x.kind==='image'&&!s.photo)return 'Story chưa có ảnh B2. Chọn bài chữ.';
  if(x.kind==='reel'&&(!s.origin||!s.video))return s.video?'Video B4 chưa được xác nhận nguồn. Chọn Reel từ Kho nguồn.':'Story chưa có video B4.';
  if(!x.date||!x.t||x.date+x.t<=today+'09:40')return 'Chọn giờ sau 09:40 hôm nay.';
  if(rows.filter(r=>r.id!==x.id&&r.p===x.p&&r.date===x.date&&['sent','planned','verify'].includes(r.status)).length>=settings[x.p].limit)return 'Trang đã đủ hạn mức. Chọn ngày khác.';
  if(!x.repost&&rows.some(r=>r.status!=='deleted'&&r.id!==x.id&&x.p===r.p&&r.i===x.i))return 'Story đã có trên Trang này. Chọn story hoặc Trang khác.';
  if(rows.some(r=>r.status!=='deleted'&&r.id!==x.id&&x.p===r.p&&r.date===x.date&&r.t===x.t))return 'Trang đã có bài vào giờ này.';
  if(x.kind==='reel'&&s.boundPage!=null&&s.boundPage!==x.p)return 'Bộ này đã được giao cho Trang khác.';
  if(x.kind==='reel'&&rows.some(r=>r.i===x.i&&r.p!==x.p&&r.kind==='reel'&&r.status!=='deleted'))return 'Không đăng chéo Reel từ Trang khác.';
  return '';
}
function editor(){
  const x=draft;
  const story=stories[x.i];
  if(x.failure)return modal('Kiểm tra trước khi thử lại','<div class="form">'+hint(x.failure,true)+item(story.title,pages[x.p][0],badge('issue'))+strip(btn('verify:'+x.id,'Đã thấy bài','check'),btn('notFound:'+x.id,'Chưa có bài · Lập lại lịch','reset'))+'</div>');
  modal(x.id?'Chi tiết bài đăng':'Lên lịch Facebook',`<div class="form edit">
  <label>Story<select id="story" ${x.id?'disabled':''}>${stories.map((s,j)=>choice(j,s.title,x.i,!!s.archived||s.workspace!==workspace)).join('')}</select></label>
  <div class="pair"><label>Fanpage<select id="dest">${pages.map(([name],j)=>choice(j,name+(!active(j)?' · Tạm khóa':''),x.p,!active(j))).join('')}</select></label>
  <label>Định dạng<select id="kind">${Object.entries(kinds).map(([k,l])=>choice(k,l,x.kind)).join('')}</select></label></div>
  <div class="caption">${x.kind!=='text'&&story.photo?printArt(story.art):''}<label>Caption Facebook<textarea id="caption" rows="3">${esc(x.text)}</textarea></label></div>
  <div class="pair"><label>Ngày đăng<input id="date" type="date" min="${today}" value="${x.date}"></label><label>Giờ Việt Nam<input id="time" type="time" value="${x.t}"></label></div>
  <label class="inline"><input type="checkbox" id="ai" ${x.ai?'checked':''}>Gắn nhãn nội dung AI</label>
  <small id="kindNote">${x.kind==='reel'?'Reel · Kiểm tra nguồn trước khi giao bài.':'Feed chỉ mô phỏng. FBPageManager hiện chỉ đăng Reel.'}</small>
  <div id="reason" role="status"></div>
  ${x.status==='planned'?act('simulate',icon('clock')+'Mô phỏng đến giờ đăng','minor'):''}
  <footer>${x.id?act('remove','Gỡ bài','danger bare'):''}${act('save',x.status==='planned'?'Về nháp':'Lưu nháp')}${act('review','Xem trước '+icon('right'),'primary')}</footer></div>`);
  validate();
}
function validate(){
  const reason=warning();
  $('#reason').textContent=reason;
  $('[data-do="review"]').disabled=!!reason;
  $('[data-do="save"]').disabled=!!reason;
  const simulate=$('[data-do="simulate"]');
  if(simulate)simulate.hidden=!!reason||JSON.stringify(draft)!==JSON.stringify(byId(draft.id));
}
function review(x,readonly=false){
  modal(readonly?'Kết quả đăng':'Duyệt bài Facebook',`<div class="form"><article class="box preview">
  ${pageName(x.p)}<p>${esc(x.text)}</p>${x.kind==='text'?'':printArt(stories[x.i].art)}</article>
  <div class="summary">${icon('clock')}${x.t} · ${md(x.date)} · ${kinds[x.kind]} ${x.ai?'· Nhãn AI':''}</div>
  ${readonly?badge(x.status):'<p>Bản thử chỉ ghi lịch trong tab này.</p>'}
  ${x.status==='verify'?'<p>Chưa có xác nhận từ Facebook. Kiểm tra bài cũ trước khi đăng lại.</p>':''}
  <footer>${readonly?(x.status==='verify'?act('verify:'+x.id,'Xác minh thử','primary'):x.status==='sent'?act('erase:'+x.id,'Gỡ bài mẫu','danger')+act('close','Đóng'):act('close','Đóng')):act('back','Chỉnh sửa')+act('approve',icon('check')+'Xác nhận lịch','primary')}</footer></div>`);
}
function save(status){
  if(warning())return editor();
  const x={views:0,comments:0,...draft,status};
  if(x.id)Object.assign(byId(x.id),x);
  else {x.id=Math.max(0,...rows.map(r=>r.id))+1; rows.push(x)}
  logEvent('Lịch đăng',stories[x.i].title+' · '+labels[status]);
  panel.close(); selected=x.date; go('calendar');toast(status==='planned'?'Đã lưu lịch mẫu · '+pages[x.p][0]:'Đã lưu bản nháp');
}
document.addEventListener('click',e=>{
  const btn=e.target.closest('[data-do]');
  if(!btn)return;
  e.preventDefault();
  const [action,arg,...rest]=btn.dataset.do.split(':');
  if(handlers[action])return handlers[action](arg,...rest);
  if(action!=='mobile')document.body.classList.remove('mobileOpen');
  switch(action){
    case 'go':return go(arg);
    case 'collapse':document.body.classList.toggle('compact');return;
    case 'mobile':document.body.classList.toggle('mobileOpen');return;
    case 'close':return panel.close();
    case 'filter':filter=arg;break;
    case 'day':selected=arg;filter='all';break;
    case 'week':selected=daykey(date(offset(selected)+Number(arg)));filter='all';break;
    case 'today':selected=today;filter='all';break;
    case 'calendar':go('calendar');page=Number(arg);selected=today;break;
    case 'alerts':return modal('Cần xử lý',`<div class="alerts">${rows.filter(blocked).map(x=>act('edit:'+x.id,`<div><strong>${esc(stories[x.i].title)}</strong><small>${pages[x.p][0]} · ${md(x.date)}</small></div>${badge(x.status)}`)).join('')||'<p>Không có bài cần xử lý.</p>'}</div>`);
    case 'new':{
      const free=available().find(s=>!rows.some(r=>r.p===(page<0?0:page)&&r.i===s.i))||available()[0];
      if(!free)return toast('Hãy tạo story trong workspace này');
      const i=arg===undefined?free.i:Number(arg);
      const p=stories[i].boundPage??(page<0?Math.max(0,settings.findIndex((_,j)=>active(j))):page);
      draft={p,i,text:stories[i].text,kind:stories[i].origin?'reel':stories[i].photo?'image':'text',date:selected<today?today:selected,t:'18:30',ai:true};
      return editor();
    }
    case 'edit':draft={...byId(arg)};return done(draft)?review(draft,true):editor();
    case 'back':return editor();
    case 'review':return warning()?validate():review(draft);
    case 'save':return save('draft');
    case 'approve':return save('planned');
    case 'simulate':
      return modal('Mô phỏng đến giờ đăng',`<div class="form">${pageName(draft.p)}
        <h3>${esc(stories[draft.i].title)}</h3>
        <p>Thử kết quả lúc ${draft.t} ngày ${md(draft.date)}. Không gửi dữ liệu lên Facebook.</p>
        <footer>${act('result:failed','Lỗi kết nối')}${act('result:verify','Chưa rõ kết quả')}${act('result:sent','Đăng thành công','primary')}</footer></div>`);
    case 'result':{
      const x=byId(draft.id);
      x.status=arg==='failed'?'issue':arg;
      x.failure=arg==='failed'?'Mất kết nối trước khi hoàn tất. Cần kiểm tra trước khi thử lại.':'';
      if(arg==='sent')published(x);
      logEvent('Facebook',stories[draft.i].title+' · '+labels[x.status]);
      panel.close();go(x.failure?'calendar':'history');toast('Kết quả mô phỏng · '+labels[x.status]);return;
    }
    case 'verify':published(byId(arg));panel.close();toast('Mô phỏng đã tìm thấy bài trên Trang');break;
    case 'remove':return modal('Gỡ khỏi lịch?',`<div class="form"><p>${esc(stories[draft.i].title)} · ${pages[byId(draft.id).p][0]}</p><p>Story gốc vẫn nằm trong kho.</p><footer>${act('back','Quay lại')}${act('confirmRemove','Gỡ khỏi lịch','danger')}</footer></div>`);
    case 'confirmRemove':rows.splice(rows.findIndex(x=>x.id===draft.id),1);panel.close();toast('Đã gỡ khỏi lịch mẫu');break;
  }
  render();
});
document.addEventListener('input',e=>{
  const {id,value,checked}=e.target;
  if(id==='query'){storyQuery=value;return}
  if(id==='pageFilter'){page=Number(value);render();return}
  if(!panel.open)return;
  switch(id){
    case 'story':draft.i=Number(value);draft.text=stories[draft.i].text;draft.kind=stories[draft.i].origin?'reel':stories[draft.i].photo?'image':'text';return editor();
    case 'kind':draft.kind=value;return editor();
    case 'dest':draft.p=Number(value);break;
    case 'time':draft.t=value;break;
    case 'date':draft.date=value;break;
    case 'ai':draft.ai=checked;break;
    case 'caption':draft.text=value;break;
    default:return;
  }
  validate();
});
// operations.js starts the preview after registering all views.
