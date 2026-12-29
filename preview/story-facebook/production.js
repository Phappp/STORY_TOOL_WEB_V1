const stages=['Nguồn','Caption','Ảnh','SEO','Video'];
const jobs=[9,1,4],picked=new Set();
const tracks=['Guitar buổi sáng','Piano chiều muộn','Âm thanh phố'];
const presets=[{name:'Du lịch chậm',desc:'Giọng kể gần gũi',caption:'Kể lại <CAPTION CŨ> bằng giọng kể nhẹ nhàng.',image:'Minh họa <CAPTION MỚI TẠO>',seo:'Viết bài về <DỮ LIỆU>'},{name:'Ẩm thực',desc:'Bài giới thiệu món ăn',caption:'Viết lại <DỮ LIỆU>',image:'Ảnh món ăn trong <CAPTION MỚI TẠO>',seo:'Mô tả <CAPTION MỚI TẠO>'}];
const providers=[{name:'Studio AI',kind:'OpenAI compatible',model:'Text · Demo',ok:true},{name:'Codex Lab',kind:'Codex CLI',model:'Image · Demo',ok:true}];
const sites=['Nhật ký phố','Đi để nhớ'];
const defaults={preset:0,track:0,seconds:18,providers:[0,1,0],fallback:true,auto:false,cols:true};
const workspaces=['Story Lab','Travel Lab'];
let paused=false,running=false,batch=[],pool='all',currentCollection=0,playTimer;
const collections=['Chill','Bản nhạc khác'];
const audioGroups=[0,0,1];
function prime(s){
 s.input??=s.text;s.source??='';s.preset??=0;s.track??=0;s.seconds??=18;s.refs??=[s.art];
 s.seo??=s.photo?'# '+s.title+'\n\n'+s.text+'\n\nHành trình bắt đầu từ những điều nhỏ bé.':'';s.site??='';s.workspace??='Story Lab';s.overrides??={};
 return s
}
stories.forEach(prime);stories[9].error='B2 · Chưa có ảnh';stories[0].site='https://nhatky.example/pho-co';stories[4].webError='Chưa xác minh';
const available=()=>stories.map((s,i)=>({...s,i})).filter(s=>s.workspace===workspace&&!s.archived);
const activeJobs=()=>jobs.filter(i=>stories[i].workspace===workspace);
function addStory(title,text,opt={}){
 const s=prime({title,text,art:stories.length%6,photo:false,video:false,track:defaults.track,seconds:defaults.seconds,preset:defaults.preset,workspace,...opt});
 stories.push(s);return stories.length-1
}
function queue(i){if(!jobs.includes(i))jobs.push(i)}
function unqueue(i){if(jobs.includes(i))jobs.splice(jobs.indexOf(i),1);batch=batch.filter(j=>j!==i)}
function steps(s){return [s.input,s.text,s.photo,s.seo,s.video]}
function provider(s,b){return providers[s.overrides[b]??defaults.providers[b-1]]}
function runStep(s,b){
 if(b>=1&&b<=3&&!provider(s,b)?.ok){s.error='B'+b+' · Kiểm tra provider';return false}
 if(b===0){s.input=s.input||s.title;s.refs=[s.art]}
 if(b===1)s.text=s.title+' — '+s.input.slice(0,260);
 if(b===2){s.photo=true;s.art=(s.art+1)%6}
 if(b===3)s.seo='# '+s.title+'\n\n'+s.text+'\n\n## Kinh nghiệm\n\n'+s.input;
 if(b===4){if(!s.photo){s.error='B2 · Thiếu ảnh để ghép';return false}s.video=true}
 if(s.error?.startsWith('B'+b))s.error='';
 return true
}
function start(ids){
 if(running)return toast('Đang chạy lô hiện tại');
 if(!ids.length)return toast('Chọn ít nhất một story');
 batch=[...ids];running=true;paused=false;panel.close();go('queue');
 const tick=()=>{
  if(!running)return;
  if(paused)return setTimeout(tick,400);
  const i=batch.shift();
  if(i!==undefined){
   const s=stories[i];
   if(!s.archived)for(let b=0;b<5;b++)if(!steps(s)[b]&&!runStep(s,b))break;
   logEvent('AI',s.title+' · '+(s.error||'Hoàn tất'));
  }
  if(!batch.length){running=false;toast('Đã xử lý xong lô mẫu')}
  if(['queue','home','stories'].includes(view)&&!panel.open)render();
  if(running)setTimeout(tick,1150)
 };setTimeout(tick,1200)
}
const stepDots=s=>'<div class="stages">'+steps(s).map((ok,b)=>act('detail:'+s.i+':'+b,'B'+b,s.error?.startsWith('B'+b)?'bad':ok?'ok':'',stages[b])).join('')+'</div>';
function gridRows(){
 const all=available().filter(s=>(s.title+' '+s.text+' '+s.source+' '+pad(s.i+1)).toLowerCase().includes(storyQuery.toLowerCase()));
 const list=all.filter(s=>pool==='all'||(pool==='queue'?jobs.includes(s.i):pool==='error'?s.error:steps(s).every(Boolean)));
 return list.reverse().map(s=>`<div class="item gridrow"><input type="checkbox" data-pick="${s.i}" aria-label="Chọn story ${s.i+1}" ${picked.has(s.i)?'checked':''}>${thumb(s.art)}
 <button class="grow titlebtn" data-do="detail:${s.i}"><strong>${esc(s.title)}</strong><small>${pad(s.i+1)} · ${s.error|| (s.posted?'Đã đánh dấu đăng':s.site?'Đã lên website':jobs.includes(s.i)?'Đã xếp hàng':esc(s.origin||s.workspace))}</small></button>
 ${defaults.cols?stepDots(s):''}
 ${mini('pick:'+s.i,jobs.includes(s.i)?'check':'add',jobs.includes(s.i)?'Bỏ khỏi hàng đợi':'Xếp hàng')}
 ${mini('new:'+s.i,'calendar','Lên lịch Facebook') }${mini('more:'+s.i,'more','Thao tác khác')}</div>`).join('')||empty('Không có story phù hợp');
}
function gridBar(){
 return strip(btn('addPicked','Xếp hàng · '+picked.size,'add'),mini('all','check','Chọn tất cả đang hiện'),mini('dups','stack','So caption trùng'),mini('retryJobs','warning','Xếp bài lỗi'),mini('mark','check','Đánh dấu cả hàng đợi đã đăng'),mini('audioQueue','music','Âm thanh hàng đợi'),btn('website','Website','link'),mini('columns','panel','Ẩn / hiện các bước'),mini('pipeline','tune','Cấu hình pipeline'),btn('run','Chạy '+activeJobs().length,'bolt','primary'))
}
setInterval(()=>{
 const rows=document.getElementById('gridRows');
 if(!defaults.auto||!rows||panel.open||document.hidden||rows.contains(document.activeElement))return;
 rows.innerHTML=gridRows();
 const clock=document.getElementById('gridClock');
 if(clock)clock.textContent='Đã cập nhật '+new Date().toLocaleTimeString('vi-VN')
},5000);
function library(){
 return heading('Stories','Quản lý từng bước từ nguồn đến video.',(defaults.auto?'<small id="gridClock">Làm mới mỗi 5 giây</small>':'')+btn('import','Nhập / Xuất','upload')+primary('go:create','Tạo story'))+
 `<div class="box"><div class="bar">${tabs({all:'Tất cả',queue:'Hàng đợi',error:'Có lỗi',ready:'Hoàn tất'},pool,'pool')}<input id="query" placeholder="Tìm story, caption…" value="${esc(storyQuery)}"></div><div id="tools">${gridBar()}</div><div id="gridRows">${gridRows()}</div></div>`;
}
function queueView(){
 return heading('Hàng đợi','B0–B4 xử lý nội dung. Lịch Facebook được quản lý riêng.',running?btn('pause',paused?'Tiếp tục':'Tạm dừng','clock'):primary('run','Chạy hàng đợi','bolt'))+
 strip(btn('retryJobs','Thêm bài lỗi','warning'),btn('audioQueue','Âm thanh','music'),btn('website','Website','link'),btn('clearQ','Bỏ toàn bộ','close'))+
 box('Thứ tự xử lý',activeJobs().map((i,j)=>{
  const s=stories[i];return item(s.title,'#'+(j+1)+' · '+(tracks[s.track]||'Mặc định')+' · '+s.seconds+'s',tag(batch[0]===i?(paused?'Tạm dừng':'Đang chạy'):batch.includes(i)?'Chờ':s.error?'Có lỗi':steps(s).every(Boolean)?'Hoàn tất':'Chờ',s.error?'issue':batch.includes(i)?'draft':'sent')+mini('up:'+i,'upload','Đưa lên đầu')+mini('detail:'+i,'edit','Mở story')+mini('pick:'+i,'close','Bỏ hàng'),thumb(s.art))
 }).join(''),btn('go:stories','Stories','stack'))+logs('AI')
}
function artOptions(art){
 return '<div class="prints">'+Array.from({length:6},(_,j)=>`<label><input type="radio" name="art" aria-label="Ảnh ${j+1}" value="${j}" ${j==art?'checked':''}>${printArt(j)}</label>`).join('')+'</div>'
}
function creator(){
 return heading('Tạo story','Dùng nội dung gốc hoặc trích thử từ một liên kết.',btn('pipeline','Pipeline','tune'))+
 `<form id="creator" class="box form">
 ${pair(field('title','Tiêu đề','','text','required maxlength="120"'),select('preset','Preset',presets.map(p=>p.name),defaults.preset))}
 ${field('source','Link Facebook hoặc Reel','','text','placeholder="https://facebook.example/reel/…"')}
 ${strip(btn('extract','Trích link','link'),btn('aiInput','AI viết nháp','spark'))}
 ${area('input','Nội dung gốc','',4)}${area('text','Caption · có thể sửa sau','',2)}
 <div>Ảnh minh họa mẫu${artOptions(1)}</div>
 <footer><button value="save">Lưu nháp</button><button value="run">Chạy B0–B4</button><button class="primary" value="schedule">Lưu và lên lịch</button></footer></form>`
}
function createSubmit(form,action){
 const f=readForm(form);
 if(!f.title.trim()||!(f.input.trim()||f.text.trim()))return toast('Nhập tiêu đề và nội dung');
 const i=addStory(f.title,f.text||f.input,{input:f.input||f.text,art:+f.art,preset:+f.preset,source:f.source,photo:true,seo:''});
 pool='all';go('stories');logEvent('Stories','Tạo '+f.title);
 if(action==='run'){queue(i);start([i])}
 if(action==='schedule')$('[data-do="new:'+i+'"]').click();
}
function detail(id,b=1){
 const i=+id,s=stories[i];b=+b;
 const fields=[
 field('source','Nguồn',s.source)+area('input','Dữ liệu B0',s.input)+check('ref','Giữ ảnh tham chiếu',s.refs.length),
 area('text','Caption',s.text,5)+select('preset','Preset',presets.map(p=>p.name),s.preset)+btn('translate:'+i,'Dịch thử','spark'),
 select('mode','Cách lấy ảnh',['Tạo ảnh','Tìm kiếm','Tải ảnh mẫu'],s.mode||0)+field('keyword','Từ khóa / URL tham chiếu',s.keyword||s.title)+artOptions(s.art)+check('photo','Dùng ảnh này cho B2',s.photo),
 area('seo','Bài SEO',s.seo,7)+field('site','Link website',s.site),
 pair(select('track','Âm thanh',tracks,s.track),field('seconds','Thời lượng (giây)',s.seconds,'number','min="3" max="180" required'))+field('videoLink','Link video',s.videoLink||'')+hint(s.origin?'Video mẫu từ '+s.origin:s.video?'Video B4 có trong workspace. Chưa xác nhận nguồn cho Reel.':'Cần ảnh B2 để ghép video.')
 ];
 ask(esc(s.title),tabs(stages.map((t,j)=>'B'+j+' '+t),b,'detail:'+i)+fields[b]+
 (b>0&&b<4?select('provider','Provider riêng cho bước này',providers.map(p=>p.name),s.overrides[b]??defaults.providers[b-1]):'')+
 strip(btn('step:'+i+':'+b,['Trích lại','Tạo caption','Tạo ảnh','Viết SEO','Ghép video'][b],'spark'),btn('pick:'+i,jobs.includes(i)?'Bỏ hàng':'Xếp hàng','list'),btn('more:'+i,'Thêm','more')),
 f=>{editStep(s,b,f);finish('Đã lưu B'+b)},'Lưu B'+b,true)
}
function editStep(s,b,f){
 if(b===0){s.input=f.input;s.source=f.source;s.refs=f.ref?[s.art]:[]}
 if(b===1){s.text=f.text;s.preset=+f.preset}
 if(b===2){s.photo=!!f.photo;s.art=+f.art;s.keyword=f.keyword;s.mode=+f.mode;if(s.photo)s.error=''}
 if(b===3){s.seo=f.seo;s.site=f.site}
 if(b===4){s.track=+f.track;s.seconds=+f.seconds;s.videoLink=f.videoLink}
 if(f.provider)s.overrides[b]=+f.provider
}
function pipeline(){
 ask('Cấu hình pipeline',select('preset','Preset mặc định',presets.map(p=>p.name),defaults.preset)+defaults.providers.map((v,i)=>select('p'+i,'B'+(i+1)+' · '+stages[i+1],providers.map(p=>p.name),v)).join('')+check('same','Dùng provider B1 cho tất cả')+check('fallback','Cho phép dùng ảnh B0 khi thiếu B2 trên website',defaults.fallback)+check('auto','Làm mới Stories mỗi 5 giây',defaults.auto),f=>{
 defaults.preset=+f.preset;defaults.providers=[0,1,2].map(i=>Number(f['p'+(f.same?0:i)]));defaults.fallback=!!f.fallback;defaults.auto=!!f.auto;finish('Đã lưu cấu hình')
 })
}
function website(){
 const list=activeJobs();
 modal('Đăng lên website','<div class="form">'+select('site','Website',sites,siteIndex)+strip(btn('siteLogin','Đăng nhập thử'),btn('publish:all','Đăng hàng đợi','send'),btn('stopWeb','Dừng'))+
 list.map(i=>{const s=stories[i];return item(s.title,s.webError||s.site||(s.seo?'Chờ đăng':'Thiếu SEO'),btn((s.webError?'reconcile:':'publish:')+i,s.webError?'Đối soát':s.site?'Đăng lại':'Đăng')+mini('detail:'+i+':3','link','Sửa link'))}).join('')+(list.length?'':empty('Xếp story vào hàng đợi trước.'))+'</div>');
 $('#panel select').onchange=e=>siteIndex=+e.target.value
}
let siteIndex=0,webTask;
function postWeb(ids){
 const id=ids.shift();if(id===undefined)return;
 const s=stories[id];
 if(!s.text||!s.seo||!(s.photo||defaults.fallback&&s.refs.length))s.webError='Thiếu B1, ảnh hoặc SEO';
 else{s.site='https://site-'+(siteIndex+1)+'.example/story-'+id+'-'+eventLog.length;s.webError=''}
 logEvent('Website',s.title+' · '+(s.webError||s.site));
 if(panel.open&&$('#dialogTitle').textContent==='Đăng lên website')website();
 webTask=setTimeout(()=>postWeb(ids),900)
}
function media(){
 const mode=subview||'all';
 const list=available().flatMap(s=>[...(s.photo?['Ảnh']:[]),...(s.video?['Video']:[]),...(s.refs.length?['Tham chiếu']:[])].map(k=>({...s,k}))).filter(s=>mode==='all'||s.k===mode);
 return heading('Thư viện media',list.length+' tài sản trong '+esc(workspace),btn('go:audio','Âm thanh','music'))+tabs({all:'Tất cả','Ảnh':'Ảnh',Video:'Video','Tham chiếu':'Tham chiếu'},mode)+'<div class="gallery">'+list.map(s=>act('detail:'+s.i+':'+(s.k==='Ảnh'?2:s.k==='Video'?4:0),printArt(s.art)+'<strong>'+esc(s.title)+'</strong><small>'+s.k+'</small>','media')).join('')+'</div>'
}
function showTrack(index){
 const length=24+Number(index)*9;
 clearInterval(playTimer);
 modal('Thời lượng âm thanh','<div class="form">'+item(tracks[index],'MP3 · Mô phỏng không phát tiếng',tag(length+' giây'))+
 '<input type="range" id="trackCursor" aria-label="Vị trí phát mẫu" value="0" min="0" max="'+length+'" step="1" style="accent-color:#f4ac63;width:100%">'+
 strip('<strong id="trackTime"></strong>','<button type="button" id="toggleTrack">Phát thử</button>',btn('defaultTrack:'+index,'Đặt mặc định','music','primary'))+'</div>');
 const slider=panel.querySelector('#trackCursor'),label=panel.querySelector('#trackTime'),button=panel.querySelector('#toggleTrack');
 const stamp=sec=>Math.floor(sec/60)+':'+pad(sec%60);
 let playing=false;
 function update(){
  if(+slider.value===length)playing=false;
  label.textContent=stamp(+slider.value)+' / '+stamp(length);
  button.textContent=playing?'Tạm dừng':+slider.value===length?'Phát lại':'Phát thử';
 }
 slider.oninput=update;
 button.onclick=()=>{
  if(+slider.value===length)slider.value=0;
  playing=!playing;update()
 };
 update();
 playTimer=setInterval(()=>{
  if(!panel.open||!slider.isConnected){clearInterval(playTimer);return}
  if(playing){slider.stepUp();update()}
 },1000)
}
function audio(){
 return heading('Âm thanh','Thử chọn file mẫu và thời lượng cho video B4.',btn('collection','Bộ sưu tập','add')+primary('track','Thêm file mẫu'))+
 tabs(collections,currentCollection,'collectionPick')+
 box('Danh sách âm thanh',tracks.map((t,i)=>audioGroups[i]===currentCollection?item(t,'MP3 · '+(24+i*9)+' giây',strip(mini('showTrack:'+i,'clock','Xem thời lượng'),defaults.track===i?tag('Mặc định','sent'):btn('defaultTrack:'+i,'Đặt mặc định'),mini('renameTrack:'+i,'edit','Đổi tên'),mini('deleteTrack:'+i,'close','Xóa')),icon('music')):'').join(''),btn('deleteCollection','Xóa bộ'))+
 box('Ghép video',item('FFmpeg · Sẵn sàng',tracks[defaults.track]+' · '+defaults.seconds+' giây',btn('audioQueue','Áp dụng cho hàng đợi')))
}
function presetsView(){
 return heading('Presets','Bộ prompt cho Caption, Ảnh và SEO.',primary('preset','Tạo preset'))+
 box('Bộ prompt',presets.map((p,i)=>item(p.name,p.desc,(defaults.preset===i?tag('Đang dùng','sent'):btn('presetUse:'+i,'Áp dụng'))+mini('preset:'+i,'edit','Sửa')+mini('delPreset:'+i,'close','Xóa'),icon('spark'))).join(''))
}
function promptCheck(f){
 const norm=t=>t.toUpperCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[^A-ZĐ]/g,'');
 return Object.entries({caption:['CAPTION CŨ','DỮ LIỆU'],image:['CAPTION MỚI TẠO'],seo:['CAPTION MỚI TẠO','DỮ LIỆU']}).filter(([k,vs])=>f[k].trim()&&!(f[k].match(/<[^<>]+>|\{[^{}]+\}/g)||[]).some(t=>vs.map(norm).includes(norm(t)))).map(([k,vs])=>k+' thiếu <'+vs.join('> hoặc <')+'>').join(' · ')
}
function dupScan(threshold=50){
 const candidates=available(),hits=[];
 const words=t=>new Set(t.toLowerCase().match(/[\p{L}0-9]+/gu)||[]);
 candidates.forEach((s,j)=>{const a=words(s.text);for(const b of candidates.slice(j+1)){
  const z=words(b.text),score=Math.round(200*[...a].filter(w=>z.has(w)).length/(a.size+z.size));
  if(score>=threshold)hits.push([s,b,score])
 }});
 modal('So sánh caption','<div class="form">'+tabs({50:'≥ 50%',70:'≥ 70%',90:'≥ 90%'},threshold,'dups')+(hits.sort((a,b)=>b[2]-a[2]).map(([a,b,n])=>item(n+'% · '+a.title,b.title,btn('compare:'+a.i+':'+b.i,'So sánh'))).join('')||empty('Không có cặp nào đạt ngưỡng'))+'</div>')
}
function downloadMock(name,body){
 const a=document.createElement('a');a.download=name;a.href=URL.createObjectURL(new Blob([body],{type:'text/plain;charset=utf-8'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
register({stories:library,queue:queueView,create:creator,media,audio,presets:presetsView},{
 showTrack,detail,pipeline,website,dups:arg=>dupScan(Number(arg)||50),
 compare:(i,j)=>modal('So sánh hai bản',pair(...[i,j].map(n=>'<div class="pad">'+esc(stories[n].text)+'<p>'+btn('detail:'+n,'Sửa caption')+'</p></div>'))),
 pool:k=>{pool=k;render()},
 columns:()=>{defaults.cols=!defaults.cols;render()},
 all:()=>{const ids=[...document.querySelectorAll('[data-pick]')].map(n=>+n.dataset.pick);const clear=ids.every(i=>picked.has(i));ids.forEach(i=>clear?picked.delete(i):picked.add(i));render()},
 addPicked:()=>{picked.forEach(queue);picked.clear();finish('Đã cập nhật hàng đợi')},
 pick:id=>{const i=+id;if(jobs.includes(i))unqueue(i);else queue(i);finish(jobs.includes(i)?'Đã thêm vào hàng đợi':'Đã bỏ khỏi hàng đợi')},
 retryJobs:()=>{available().filter(s=>s.error).forEach(s=>queue(s.i));finish('Đã xếp các bài lỗi')},
 up:i=>{if(running)return toast('Chờ lô hiện tại kết thúc');unqueue(+i);jobs.unshift(+i);render()},
 pause:()=>{paused=!paused;render()},run:()=>start(activeJobs()),clearQ:()=>confirmMock('Bỏ toàn bộ hàng đợi','Giữ nguyên nội dung các story.',()=>activeJobs().forEach(unqueue)),
 mark:()=>confirmMock('Đánh dấu đã đăng',activeJobs().length+' story trong hàng đợi. Thao tác này không đăng lên Facebook.',()=>activeJobs().forEach(i=>stories[i].posted=true)),
 extract:()=>{const f=$('#creator').elements;f.source.value||='https://facebook.example/reel/42';f.title.value||='Cà phê bên ô cửa nắng';f.input.value=stories[1].text;f.art.value='1';toast('Đã trích caption và ảnh mẫu')},
 aiInput:()=>{const f=$('#creator').elements;f.title.value||='Mùa nắng trên phố';f.input.value=f.title.value+'. Câu chuyện bắt đầu từ một hàng cây, một góc phố và buổi sáng trong lành.'},
 translate:i=>{$('#ask textarea').value='A quiet moment in the city. '+stories[i].title+' · A travel diary.'},
 step:(i,b)=>{const s=stories[i];editStep(s,+b,readForm($('#ask')));runStep(s,+b);detail(i,b);$('#problem').textContent=s.error||'Đã tạo bản mẫu B'+b},
 more:i=>modal(esc(stories[i].title),'<div class="form">'+[ ['single','Chạy B0–B4'],['detail','Sửa nội dung'],['package','Đóng gói / Sao chép'],['flag','Đánh dấu đã đăng'],['new','Lên lịch Facebook'],['archive','Lưu trữ story'] ].map(([k,l])=>btn(k+':'+i,l)).join('')+'</div>'),
 single:i=>{queue(+i);start([+i])},flag:i=>{stories[i].posted=true;finish('Đã đánh dấu')},
 archive:i=>confirmMock('Lưu trữ story','Ẩn khỏi Stories, giữ lịch sử đã có.',()=>{stories[i].archived=true;unqueue(+i);picked.delete(+i)}),
 package:i=>{const s=stories[i];ask('Đóng gói',select('format','Định dạng',['Markdown','Văn bản thường','HTML'],0)+area('body','Nội dung có thể chọn và sao chép',s.text+'\n\n'+s.seo+'\n'+s.site,7),f=>{downloadMock('story-'+i+['.md','.txt','.html'][+f.format],f.format==='2'?'<meta charset="utf-8"><pre>'+esc(f.body)+'</pre>':f.format==='1'?f.body.replaceAll('#',''):f.body);finish('Đã xuất bản mẫu')},'Tải xuống')},
 import:()=>ask('Nhập / Xuất',strip(btn('export','Xuất JSON','upload'),btn('sampleFile','Dùng file mẫu'),btn('b0batch','Trích B0 hàng đợi'))+area('lines','Dán nội dung · mỗi dòng là một story','',5)+check('skip','Bỏ qua caption giống hệt',true),f=>{
 let n=0;for(const t of f.lines.split('\n').map(t=>t.trim()).filter(Boolean)){if(f.skip&&stories.some(s=>s.text===t))continue;addStory(t.slice(0,60),t);n++}
 if(!n)return 'Không có dòng mới';pool='all';finish('Đã nhập '+n+' story')
 },'Nhập'),
 sampleFile:()=>$('#ask textarea').value='Một ngày ở Hội An\nTàu đêm qua đèo Hải Vân\n'+stories[1].text,
 export:()=>downloadMock('stories-demo.json',JSON.stringify(available(),null,2)),
 b0batch:()=>{activeJobs().forEach(i=>runStep(stories[i],0));finish('Đã trích B0 mẫu')},
 audioQueue:()=>ask('Âm thanh hàng đợi',select('track','File',tracks,defaults.track)+field('seconds','Giây',defaults.seconds,'number','min="3" max="180" required')+check('clear','Xóa gán riêng'),f=>{
 if(!f.clear){defaults.track=+f.track;defaults.seconds=+f.seconds}
 activeJobs().forEach(i=>Object.assign(stories[i],{track:defaults.track,seconds:defaults.seconds}));finish('Đã áp dụng âm thanh')
 }),
 collectionPick:i=>{currentCollection=+i;render()},
 collection:()=>ask('Bộ sưu tập mới',field('name','Tên'),f=>{if(!f.name.trim())return 'Cần tên bộ';currentCollection=collections.push(f.name)-1;finish('Đã tạo bộ')}),
 deleteCollection:()=>{if(audioGroups.includes(currentCollection)||collections.length<2)return toast('Chỉ có thể xóa bộ trống');collections.splice(currentCollection,1);audioGroups.forEach((g,j)=>{if(g>currentCollection)audioGroups[j]--});currentCollection=0;finish('Đã xóa bộ mẫu')},
 track:()=>ask('Thêm âm thanh mẫu',field('name','Tên file','Bình minh.mp3'),f=>{tracks.push(f.name);audioGroups.push(currentCollection);finish('Đã thêm file')}),
 renameTrack:i=>ask('Sửa tên',field('name','Tên',tracks[i]),f=>{tracks[i]=f.name;finish('Đã lưu')}),
 deleteTrack:i=>{if(defaults.track===+i)return toast('Hãy chọn mặc định khác trước');confirmMock('Xóa file mẫu','Story dùng file này sẽ chuyển về mặc định.',()=>{tracks.splice(i,1);audioGroups.splice(i,1);stories.forEach(s=>s.track=s.track===+i?defaults.track:s.track);if(defaults.track>i)defaults.track--;stories.forEach(s=>{if(s.track>i)s.track--})})},
 defaultTrack:i=>{defaults.track=+i;finish('Đã chọn âm thanh')},
 preset:i=>{const p=presets[i]||{};ask('Preset',pair(field('name','Tên',p.name),field('desc','Mô tả',p.desc))+area('caption','Caption',p.caption||'<CAPTION CŨ>',2)+area('image','Ảnh',p.image||'<CAPTION MỚI TẠO>',2)+area('seo','SEO',p.seo||'<DỮ LIỆU>',2)+btn('checkVars','Kiểm tra biến'),f=>{if(!f.name.trim())return 'Nhập tên preset';if(i===undefined)presets.push(f);else presets[i]=f;finish('Đã lưu. '+promptCheck(f))})},
 checkVars:()=>$('#problem').textContent=promptCheck(readForm($('#ask')))||'Đã đủ biến.',
 presetUse:i=>{defaults.preset=+i;finish('Đã áp dụng')},
 delPreset:i=>{if(defaults.preset===+i)return toast('Chọn preset khác trước');confirmMock('Xóa preset','Các story liên quan sẽ dùng preset mặc định.',()=>{presets.splice(i,1);stories.forEach(s=>{if(s.preset===+i)s.preset=defaults.preset;if(s.preset>i)s.preset--});if(defaults.preset>i)defaults.preset--})},
 siteLogin:()=>{logEvent('Website','Đã kết nối '+sites[siteIndex]);$('#panel [data-do="siteLogin"]').textContent='Đã đăng nhập'},
 publish:i=>{clearTimeout(webTask);if(i!=='all'&&stories[i].site)return confirmMock('Đăng lại bài mẫu','Tạo bản mới ở website mẫu.',()=>postWeb([+i]));postWeb(i==='all'?activeJobs().filter(n=>!stories[n].site&&!stories[n].webError):[+i])},
 stopWeb:()=>{clearTimeout(webTask);finish('Đã dừng đăng website')},
 reconcile:i=>{const s=stories[i];if(s.webError==='Chưa xác minh'){s.site='https://site.example/found-'+i;s.webError='';website()}else detail(i,3)}
});
document.addEventListener('input',e=>{
 if(e.target.id==='query')$('#gridRows').innerHTML=gridRows();
 if(e.target.hasAttribute('data-pick')){const i=+e.target.dataset.pick;e.target.checked?picked.add(i):picked.delete(i);$('#tools').innerHTML=gridBar()}
});
