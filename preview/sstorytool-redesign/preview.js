const ICONS = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  layers: '<path d="m12 3 8 4-8 4-8-4 8-4Z"/><path d="m4 12 8 4 8-4"/><path d="m4 17 8 4 8-4"/>',
  queue: '<path d="M4 7h11"/><path d="M4 12h11"/><path d="M4 17h7"/><path d="m17 15 3 3-3 3"/><path d="M20 18h-7"/>',
  spark: '<path d="m12 3 1.6 5.4L19 10l-5.4 1.6L12 17l-1.6-5.4L5 10l5.4-1.6L12 3Z"/><path d="m19 16 .6 2.1L22 19l-2.4.9L19 22l-.6-2.1L16 19l2.4-.9L19 16Z"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9" r="1.5"/><path d="m4 17 5-5 4 4 3-3 5 5"/>',
  music: '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
  settings: '<path d="M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z"/><path d="M4.9 4.9 7 7m10-2.1L15 7m0 10 2.1 2.1M7 17l-2.1 2.1M3 12h3m12 0h3M12 3v3m0 12v3"/>',
  folder: '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5h5l2 2h8A1.5 1.5 0 0 1 21 8.5v9A1.5 1.5 0 0 1 19.5 19h-15A1.5 1.5 0 0 1 3 17.5v-11Z"/>',
  search: '<circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 5 5"/>',
  bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9"/><path d="M10 21h4"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  play: '<path d="m9 6 9 6-9 6V6Z"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  alert: '<path d="M12 4 2.8 20h18.4L12 4Z"/><path d="M12 10v4m0 3h.01"/>',
  eye: '<path d="M2.5 12s3.4-6 9.5-6 9.5 6 9.5 6-3.4 6-9.5 6-9.5-6-9.5-6Z"/><circle cx="12" cy="12" r="2.5"/>',
  more: '<circle cx="5" cy="12" r="1" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1" fill="currentColor" stroke="none"/><circle cx="19" cy="12" r="1" fill="currentColor" stroke="none"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 13v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.7-3L3 11"/><path d="M3 5v6h6"/><path d="M4 13a8 8 0 0 0 14.7 3L21 13"/><path d="M21 19v-6h-6"/>',
  download: '<path d="M12 3v12m0 0 4-4m-4 4-4-4M5 20h14"/>',
  save: '<path d="M5 3h11l3 3v15H5V3Z"/><path d="M8 3v6h8V3M8 21v-6h8v6"/>',
  video: '<rect x="3" y="5" width="13" height="14" rx="2"/><path d="m16 10 5-3v10l-5-3"/>',
  copy: '<rect x="8" y="8" width="11" height="11" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>'
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const icon = (name) => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24">${ICONS[name] || ICONS.grid}</svg>`;
const escapeHtml = (value) => String(value ?? '').replace(/[&<>'"]/g, (char) => ({ '&':'&amp;', '<':'&lt;', '>':'&gt;', "'":'&#39;', '"':'&quot;' }[char]));
const formatNumber = (value) => new Intl.NumberFormat('vi-VN').format(value);

const stories = [
  { id: 'story_012', topic: 'Một góc Hà Nội sau cơn mưa', source: 'FB import · 12 phút trước', states: { b0:'done', b1:'done', b2:'done', b3:'running', b4:'queued' }, status:'running', updated:'09:42', caption:'Hà Nội sau cơn mưa luôn có một vẻ dịu dàng rất riêng.' },
  { id: 'story_011', topic: '3 quán cà phê có view hoàng hôn', source: 'Tạo tay · hôm nay', states: { b0:'done', b1:'done', b2:'done', b3:'done', b4:'done' }, status:'done', updated:'09:18', caption:'Ba địa chỉ dành cho những buổi chiều muốn chậm lại.' },
  { id: 'story_010', topic: 'Món ăn đường phố không thể bỏ qua', source: 'FB import · hôm nay', states: { b0:'done', b1:'done', b2:'review', b3:'queued', b4:'queued' }, status:'review', updated:'08:56', caption:'Có những món ăn chỉ cần một lần thử là nhớ cả thành phố.' },
  { id: 'story_009', topic: 'Checklist du lịch cuối tuần', source: 'Tạo tay · hôm qua', states: { b0:'done', b1:'done', b2:'done', b3:'done', b4:'queued' }, status:'queued', updated:'Hôm qua', caption:'Một checklist nhỏ để chuyến đi ngắn vẫn thật trọn vẹn.' },
  { id: 'story_008', topic: 'Ánh sáng trong căn phòng nhỏ', source: 'Tạo tay · hôm qua', states: { b0:'done', b1:'done', b2:'done', b3:'done', b4:'done' }, status:'done', updated:'Hôm qua', caption:'Chỉ cần đổi hướng ánh sáng, căn phòng đã có một nhịp sống khác.' },
  { id: 'story_007', topic: 'Những con đường mùa thu', source: 'FB import · 2 ngày trước', states: { b0:'done', b1:'done', b2:'done', b3:'review', b4:'queued' }, status:'review', updated:'2 ngày trước', caption:'Mùa thu đi qua bằng những con đường phủ đầy lá.' }
];

const queueJobs = [
  { id:'story_012', topic:'Một góc Hà Nội sau cơn mưa', stage:'B3 · SEO', progress:72, status:'running', detail:'Đang viết bài SEO bằng OpenRouter' },
  { id:'story_010', topic:'Món ăn đường phố không thể bỏ qua', stage:'B2 · Ảnh', progress:42, status:'queued', detail:'Đợi provider hình ảnh rảnh' },
  { id:'story_009', topic:'Checklist du lịch cuối tuần', stage:'B4 · Video', progress:100, status:'done', detail:'Đã ghép ảnh + âm thanh' }
];

const state = {
  view: 'overview',
  storyFilter: 'all',
  storySearch: '',
  assetTab: 'all',
  configTab: 'workspace',
  modalStory: null,
  modalTab: 'summary',
  collapsed: false,
  pipelineRunning: false,
  providerSync: true,
  b2Mode: 'create'
};

const viewMeta = {
  overview: ['TỔNG QUAN', 'WORKSPACE OVERVIEW'], stories: ['STORIES', 'STORY GRID'], queue: ['HÀNG ĐỢI', 'PIPELINE QUEUE'], create: ['TẠO STORY', 'CREATE STORY'], assets: ['MEDIA', 'ASSETS LIBRARY'], audio: ['ÂM THANH', 'AUDIO LIBRARY'], settings: ['CẤU HÌNH', 'CONFIGURATION']
};

function pageHeader(eyebrow, title, copy, actions = '') {
  return `<div class="view-heading"><div><p class="eyebrow">${eyebrow}</p><h1>${title}</h1><p>${copy}</p></div><div class="heading-actions">${actions}</div></div>`;
}

function button(label, action, kind = 'quiet', extra = '') {
  return `<button class="button button-${kind}" data-action="${action}" type="button" ${extra}>${label}</button>`;
}

function statusBadge(status, label) {
  const labels = { done:'Hoàn tất', running:'Đang chạy', review:'Cần xem lại', queued:'Đang chờ', neutral:'Chưa chạy' };
  return `<span class="status-badge ${status}"><i class="status-dot is-${status === 'done' ? 'green' : status === 'running' ? 'amber' : status === 'review' ? 'red' : status === 'queued' ? 'cyan' : 'neutral'}"></i>${label || labels[status] || labels.neutral}</span>`;
}

function stagePills(story) {
  return `<div class="stage-pills">${['b0','b1','b2','b3','b4'].map((step) => `<span class="stage-pill ${story.states[step] || ''}" title="${step.toUpperCase()}">${step.toUpperCase().replace('B','')}</span>`).join('')}</div>`;
}

function metrics() {
  return `<div class="metric-strip">
    <article class="metric-tile is-cyan"><span class="metric-label"><span class="status-dot is-cyan"></span>Tổng stories</span><strong class="metric-value">12</strong><small class="metric-note">+3 trong tuần này</small></article>
    <article class="metric-tile is-amber"><span class="metric-label"><span class="status-dot is-amber"></span>Đang xử lý</span><strong class="metric-value">4</strong><small class="metric-note">3 trong pipeline · 1 B4</small></article>
    <article class="metric-tile is-green"><span class="metric-label"><span class="status-dot is-green"></span>Đã hoàn tất</span><strong class="metric-value">8</strong><small class="metric-note">Sẵn sàng copy / publish</small></article>
    <article class="metric-tile is-red"><span class="metric-label"><span class="status-dot is-red"></span>Cần xem lại</span><strong class="metric-value">3</strong><small class="metric-note">Tập trung xử lý trước</small></article>
  </div>`;
}

function pipelineSummary() {
  const steps = [
    ['B0','Import','12/12 đã có input','done',100], ['B1','Caption','12/12 đã có caption','done',100], ['B2','Ảnh','11/12 đã có ảnh','done',92], ['B3','SEO','8/12 đã có bài SEO','running',67], ['B4','Video','6/12 đã có video','review',50]
  ];
  return `<article class="card pipeline-card"><div class="card-head"><div><h2>Pipeline workspace</h2><p>Tiến độ tổng hợp của 12 story đang mở</p></div><button class="card-link" data-view="queue" type="button">Mở hàng đợi ›</button></div><div class="pipeline-flow">${steps.map(([number,title,note,status,progress]) => `<div class="pipeline-step is-${status}"><div class="step-kicker"><span class="step-number">${number}</span><span>${status === 'done' ? '✓' : status === 'running' ? '●' : '!'}</span></div><div class="step-title">${title}</div><div class="step-note">${note}</div><div class="step-progress"><i style="width:${progress}%"></i></div></div>`).join('')}</div></article>`;
}

function queuePreview() {
  return `<article class="card"><div class="card-head"><div><h2>Đang xử lý</h2><p>Những việc cần được theo dõi trong phiên này</p></div><button class="card-link" data-view="queue" type="button">Xem tất cả ›</button></div><div class="card-body"><div class="queue-list">${queueJobs.map((job, index) => `<div class="queue-row"><div class="queue-thumb tone-${index + 1}"></div><div class="queue-copy"><strong>${job.topic}</strong><span>${job.stage} · ${job.detail}</span></div>${statusBadge(job.status)}<span class="queue-time">${job.progress}%</span></div>`).join('')}</div></div></article>`;
}

function activityPreview() {
  const items = [
    ['is-green','story_011 đã hoàn tất pipeline','B1 · B2 · B3 · B4 đều sẵn sàng','09:18'],
    ['is-amber','story_012 chuyển sang B3','Provider OpenRouter bắt đầu viết SEO','09:42'],
    ['','Đã nhập 4 story mới','Nguồn: Facebook public post','Hôm qua']
  ];
  return `<article class="card"><div class="card-head"><div><h2>Hoạt động gần đây</h2><p>Dấu vết thao tác trong workspace</p></div><button class="card-link" data-action="notifications" type="button">Tất cả ›</button></div><div class="card-body"><div class="activity-list">${items.map(([tone,title,copy,time]) => `<div class="activity ${tone}"><span class="activity-dot"></span><div><strong>${title}</strong><p>${copy}</p></div><time>${time}</time></div>`).join('')}</div></div></article>`;
}

function renderOverview() {
  return `${pageHeader('WORKSPACE OVERVIEW','Một nơi cho toàn bộ story','Theo dõi pipeline, xử lý bài cần chú ý và bắt đầu story mới từ cùng một workspace.', `${button(`${icon('plus')} Tạo story`, 'go-create', 'primary')}${button(`${icon('refresh')} Làm mới`, 'refresh', 'quiet')}`)}
    ${metrics()}${pipelineSummary()}<div class="two-col section-gap">${queuePreview()}${activityPreview()}</div>`;
}

function filteredStories() {
  const search = state.storySearch.trim().toLowerCase();
  return stories.filter((story) => {
    const filterMatch = state.storyFilter === 'all' || story.status === state.storyFilter;
    const searchMatch = !search || [story.id, story.topic, story.source, story.caption].join(' ').toLowerCase().includes(search);
    return filterMatch && searchMatch;
  });
}

function renderStories() {
  const visibleStories = filteredStories();
  const pills = [['all','Tất cả','12'],['running','Đang chạy','4'],['review','Cần xem lại','3'],['done','Hoàn tất','8']];
  return `${pageHeader('STORY GRID','Stories','Một bảng điều khiển tập trung cho toàn bộ story, trạng thái từng bước và thao tác nhanh.', `${button(`${icon('download')} Export`, 'toast-export', 'quiet')}${button(`${icon('plus')} Tạo story`, 'go-create', 'primary')}`)}
    <div class="toolbar"><div class="filter-group"><span class="filter-label">Lọc</span>${pills.map(([key,label,count]) => `<button class="filter-pill ${state.storyFilter === key ? 'is-active' : ''}" data-action="story-filter" data-filter="${key}" type="button">${label}<span>${count}</span></button>`).join('')}</div><div class="toolbar-right"><div class="search-box">${icon('search')}<input data-story-search type="search" value="${escapeHtml(state.storySearch)}" placeholder="Tìm story, topic, caption…" /></div><select class="select-control" aria-label="Sắp xếp"><option>Mới cập nhật</option><option>Story ID</option><option>Trạng thái</option></select></div></div>
    <div class="table-wrap"><table class="story-table"><thead><tr><th>Story</th><th>Nội dung</th><th>Pipeline</th><th>Trạng thái</th><th>Cập nhật</th><th></th></tr></thead><tbody>${visibleStories.length ? visibleStories.map((story) => `<tr><td><span class="story-id">${story.id}</span></td><td class="story-title"><strong>${story.topic}</strong><span>${story.source}</span></td><td>${stagePills(story)}</td><td>${statusBadge(story.status)}</td><td>${story.updated}</td><td><div class="table-actions"><button class="table-action" data-action="open-story" data-id="${story.id}" type="button" title="Xem story">${icon('eye')}</button><button class="table-action" data-action="edit-story" data-id="${story.id}" type="button" title="Mở trong Tạo story">${icon('external')}</button><button class="table-action" data-action="story-menu" data-id="${story.id}" type="button" title="Thêm thao tác">${icon('more')}</button></div></td></tr>`).join('') : `<tr><td colspan="6"><div class="empty-state"><div>${icon('search')}<strong>Không có story phù hợp</strong><p>Thử đổi bộ lọc hoặc từ khóa tìm kiếm.</p></div></div></td></tr>`}</tbody></table></div>`;
}

function providerPanel() {
  const rows = [['INPUT','OpenRouter','deepseek/deepseek-chat'],['B1 · CAPTION','OpenRouter','deepseek/deepseek-chat'],['B2 · ẢNH','Codex CLI','local'],['B3 · SEO','OpenRouter','claude-sonnet-4.5']];
  return `<article class="card"><div class="card-head"><div><h2>Provider & model</h2><p>Chọn bộ AI cho từng bước của pipeline</p></div><label class="switch"><input data-provider-sync type="checkbox" ${state.providerSync ? 'checked' : ''}/><span></span></label></div><div class="card-body"><div class="switch-row"><span>Dùng 1 provider cho tất cả bước</span><span style="color:var(--amber)">${state.providerSync ? 'Đang đồng bộ' : 'Chọn riêng từng bước'}</span></div><div class="provider-list">${rows.map(([step,provider,model]) => `<div class="provider-row"><span class="provider-step">${step}</span><select class="select-control"><option>${provider}</option><option>OpenRouter</option><option>Codex CLI</option></select><select class="select-control"><option>${model}</option><option>claude-sonnet-4.5</option><option>gpt-4o-mini</option></select></div>`).join('')}</div></div></article>`;
}

function workflowCard(step, title, subtitle, body, actionLabel, action, stateClass = '') {
  return `<article class="card workflow-card ${stateClass}"><div class="card-head"><div><span class="step-badge">${step}</span><span class="workflow-title"><strong>${title}</strong><span>${subtitle}</span></span></div>${statusBadge(stateClass.replace('is-','') || 'neutral')}</div><div class="card-body">${body}${actionLabel ? `<div class="workflow-actions">${button(actionLabel, action, action === 'run-pipeline' ? 'primary' : 'quiet','')}${step !== 'B4' ? '<span class="field-help">Kết quả được lưu trong folder story.</span>' : ''}</div>` : ''}</div></article>`;
}

function renderCreate() {
  const runLabel = state.pipelineRunning ? 'Đang chạy pipeline…' : `${icon('play')} Chạy pipeline B1 → B2 → B3`;
  const b1Body = `<div class="content-preview">Hà Nội sau cơn mưa luôn có một vẻ dịu dàng rất riêng. Những con phố phản chiếu ánh đèn, chậm rãi và gần gũi — một thành phố khiến người ta muốn đi bộ thêm một đoạn.</div>`;
  const b2Body = `<div class="workflow-body-grid"><div><div class="field"><label>Cách lấy ảnh</label><div class="asset-tabs"><button class="tab-button ${state.b2Mode === 'create' ? 'is-active' : ''}" data-action="b2-mode" data-mode="create" type="button">Tạo ảnh</button><button class="tab-button ${state.b2Mode === 'search' ? 'is-active' : ''}" data-action="b2-mode" data-mode="search" type="button">Tìm kiếm</button></div></div><div class="field"><label>Prompt tạo ảnh</label><div class="content-preview is-muted">Cover editorial: một góc Hà Nội sau mưa, cinematic, ánh đèn vàng phản chiếu trên mặt đường…</div></div></div><div class="image-preview"><span class="image-label">B2 · COVER IMAGE</span></div></div>`;
  const b3Body = `<div class="content-preview">## Hà Nội sau cơn mưa\n\nCó một Hà Nội rất khác sau cơn mưa. Không ồn ào, không vội vã — chỉ còn lại những vệt sáng kéo dài trên mặt đường và mùi cây cối ẩm mềm trong không khí.\n\n**Một khoảnh khắc đủ để thành phố chậm lại.**</div>`;
  const b4Body = `<div class="workflow-body-grid"><div><div class="field"><label>Audio collection</label><select class="select-control"><option>Nhạc nền 2026 · 18 files</option><option>City mood · 12 files</option></select></div><div class="field" style="margin-top:10px"><label>Độ dài video</label><input class="text-input" type="number" value="15" /></div></div><div class="video-preview"><span class="play-circle">${icon('play')}</span></div></div>`;
  return `${pageHeader('CREATE STORY','Tạo story','Bắt đầu từ input, đi qua từng bước AI và nhìn thấy output ngay trong cùng một workspace.', `${button('Lưu nháp','save-draft','quiet')}${button(runLabel,'run-pipeline','primary', state.pipelineRunning ? 'disabled' : '')}`)}
    <div class="create-layout"><div class="sticky-col"><article class="card"><div class="card-head"><div><h2>Story brief</h2><p>Thông tin đầu vào của story</p></div><span class="story-id">story_new</span></div><div class="card-body"><div class="form-stack"><div class="field"><label>Chủ đề / topic</label><input class="text-input" value="Một góc Hà Nội sau cơn mưa" /></div><div class="field"><label>Nội dung gốc *</label><textarea class="text-area">Hà Nội sau cơn mưa luôn có một vẻ dịu dàng rất riêng. Những con phố phản chiếu ánh đèn, chậm rãi và gần gũi.</textarea><span class="field-help">Input có thể là caption cũ, ghi chú hoặc nội dung trích từ Facebook.</span></div><div class="field"><label>Preset chung</label><select class="select-control"><option>Travel editorial · Preset mặc định</option><option>Food & lifestyle</option><option>Short-form viral</option></select></div><div class="field"><label>Nguồn Facebook (B0)</label><input class="text-input" placeholder="https://www.facebook.com/reel/…" value="https://facebook.com/reel/demo-hanoi" /></div><button class="import-drop" data-action="import-demo" type="button">${icon('external')}<span><strong>Trích + preview từ link</strong>Chỉ đọc preview, chưa ghi vào story</span></button></div></div></article>${providerPanel()}</div><div class="workflow-stack">${workflowCard('B1','Caption','Viết lại caption theo preset',b1Body,'Tạo lại caption','rerun-b1','is-done')}${workflowCard('B2','Ảnh','Tạo hoặc tìm cover image',b2Body,'Tạo lại ảnh','rerun-b2','is-running')}${workflowCard('B3','Bài SEO','Viết bài SEO / blog markdown',b3Body,'Viết lại SEO','rerun-b3','is-done')}${workflowCard('B4','Video','Ghép ảnh + audio thành video',b4Body,'Mở trình ghép B4','open-b4','neutral')}</div></div>`;
}

function renderQueue() {
  return `${pageHeader('PIPELINE QUEUE','Hàng đợi xử lý','Theo dõi các job đang chạy, tạm dừng hoặc tiếp tục mà không rời workspace.', `${button(`${icon('play')} Chạy hàng đợi`, 'queue-run', 'primary')}${button('Tạm dừng tất cả','queue-pause','quiet')}`)}<div class="queue-stats"><div class="queue-stat is-amber"><span>Đang chạy</span><strong>1</strong></div><div class="queue-stat"><span>Đang chờ</span><strong>1</strong></div><div class="queue-stat is-green"><span>Hoàn tất hôm nay</span><strong>8</strong></div><div class="queue-stat is-red"><span>Cần xem lại</span><strong>2</strong></div></div><article class="card"><div class="card-head"><div><h2>Pipeline jobs</h2><p>Thứ tự chạy nối tiếp · workspace Story Lab</p></div><span class="status-badge running"><i class="status-dot is-amber"></i>Worker local</span></div><div class="card-body"><div class="job-list">${queueJobs.map((job, index) => `<div class="job-row"><div class="job-step">${job.stage.split(' ')[0]}</div><div class="job-copy"><strong>${job.topic}</strong><span>${job.detail}</span></div><div><div class="progress-line ${job.status === 'done' ? 'done' : ''}"><i style="width:${job.progress}%"></i></div><div class="progress-label"><span>${job.stage}</span><span>${job.progress}%</span></div></div><div>${job.status === 'running' ? button('Theo dõi','toast-follow','quiet','class="button button-small button-quiet"') : job.status === 'queued' ? button('Chạy tiếp','queue-advance','primary','class="button button-small button-primary"') : statusBadge(job.status)}</div></div>`).join('')}</div></div></article><div class="two-col section-gap"><article class="card"><div class="card-head"><div><h2>Quy tắc an toàn</h2><p>Điều khiển batch có thể dự đoán</p></div></div><div class="card-body"><div class="setting-list"><div class="setting-item"><div><strong>Chạy nối tiếp từng story</strong><span>Một worker local, không gọi trùng hai lượt cho cùng story.</span></div><label class="switch"><input type="checkbox" checked><span></span></label></div><div class="setting-item"><div><strong>Bỏ qua bước đã hoàn tất</strong><span>Chỉ chạy lại khi bạn chủ động chọn chạy riêng bước đó.</span></div><label class="switch"><input type="checkbox" checked><span></span></label></div></div></div></article><article class="card"><div class="card-head"><div><h2>Log phiên</h2><p>Thao tác gần nhất của worker</p></div><button class="card-link" data-action="clear-log" type="button">Xóa log</button></div><div class="card-body"><div class="activity-list"><div class="activity is-amber"><span class="activity-dot"></span><div><strong>B3 đang chạy cho story_012</strong><p>Provider: OpenRouter · model: claude-sonnet-4.5</p></div><time>09:42</time></div><div class="activity is-green"><span class="activity-dot"></span><div><strong>B4 hoàn tất cho story_009</strong><p>Video 15s · City mood / track_07.mp3</p></div><time>09:36</time></div></div></div></article></div>`;
}

function renderAssets() {
  const items = [['tone-1','hanoi-rain.png','B2 · Generated','story_012'],['tone-2','coffee-sunset.jpg','B2 · Stock','story_011'],['tone-3','street-food.png','B0 · Reference','story_010'],['tone-4','autumn-road.jpg','B2 · Generated','story_007'],['tone-1','city-mood.mp3','Audio · 02:14','Nhạc nền 2026'],['tone-3','story-011.mp4','B4 · 15s video','story_011']];
  const tabs = [['all','Tất cả'],['images','Ảnh'],['audio','Âm thanh'],['video','Video']];
  return `${pageHeader('MEDIA LIBRARY','Thư viện media','Tập trung ảnh tham chiếu, ảnh tạo mới, audio và video output theo workspace.',`${button(`${icon('upload')} Thêm asset`, 'toast-upload', 'primary')}`)}<div class="asset-tabs">${tabs.map(([key,label]) => `<button class="tab-button ${state.assetTab === key ? 'is-active' : ''}" data-action="asset-tab" data-tab="${key}" type="button">${label}</button>`).join('')}</div><div class="asset-grid">${items.filter((item) => state.assetTab === 'all' || (state.assetTab === 'images' && item[2].includes('B2') || state.assetTab === 'audio' && item[2].includes('Audio') || state.assetTab === 'video' && item[2].includes('B4'))).map(([tone,name,type,owner]) => `<article class="asset-card"><div class="asset-art ${tone}">${type.includes('Audio') ? icon('music') : type.includes('Video') ? icon('video') : icon('image')}<span>${type}</span></div><div class="asset-meta"><strong>${name}</strong><span>${owner} · ${type.split(' · ')[0]}</span></div></article>`).join('')}</div>`;
}

function renderAudio() {
  return `${pageHeader('AUDIO LIBRARY','Âm thanh','Quản lý collection và chọn track mặc định cho B4 mà không lẫn vào màn hình tạo story.',`${button(`${icon('plus')} Tạo collection`, 'create-collection', 'primary')}`)}<div class="two-col"><article class="card"><div class="card-head"><div><h2>Nhạc nền 2026</h2><p>Collection đang được workspace sử dụng</p></div>${statusBadge('done','18 files')}</div><div class="card-body"><div class="queue-list"><div class="queue-row"><div class="queue-thumb tone-2">${icon('music')}</div><div class="queue-copy"><strong>City lights after rain.mp3</strong><span>02:14 · 3.2 MB · picked for story_012</span></div><button class="table-action" data-action="toast-play" type="button">${icon('play')}</button></div><div class="queue-row"><div class="queue-thumb tone-3">${icon('music')}</div><div class="queue-copy"><strong>Slow morning walk.wav</strong><span>01:48 · 12.1 MB · ambient</span></div><button class="table-action" data-action="toast-play" type="button">${icon('play')}</button></div><div class="queue-row"><div class="queue-thumb tone-4">${icon('music')}</div><div class="queue-copy"><strong>Quiet street.flac</strong><span>03:07 · 18.4 MB · ambient</span></div><button class="table-action" data-action="toast-play" type="button">${icon('play')}</button></div></div></div></article><div class="sticky-col"><article class="card"><div class="card-head"><div><h2>Workspace defaults</h2><p>Thiết lập dùng cho B4</p></div></div><div class="card-body"><div class="form-stack"><div class="field"><label>Collection mặc định</label><select class="select-control"><option>Nhạc nền 2026</option><option>City mood</option></select></div><div class="field"><label>Thời lượng mỗi video</label><input class="text-input" value="15" type="number" /></div><div class="setting-item"><div><strong>Random track theo story ID</strong><span>Đảm bảo cùng story luôn nhận cùng một track.</span></div><label class="switch"><input type="checkbox" checked><span></span></label></div>${button(`${icon('save')} Lưu cho workspace`, 'save-audio', 'primary')}</div></div></article><article class="card"><div class="card-head"><div><h2>FFmpeg</h2><p>Chương trình ghép video local</p></div>${statusBadge('done','Sẵn sàng')}</div><div class="card-body"><span class="field-help">ffmpeg.exe · PATH · ffprobe OK</span></div></article></div></div>`;
}

function renderSettings() {
  const tabs = [['workspace','Workspace'],['providers','Providers'],['presets','Presets'],['audio','Âm thanh'],['website','Website']];
  const body = {
    workspace: `<div class="settings-grid"><article class="card"><div class="card-head"><div><h2>Workspace đang mở</h2><p>Folder chứa story và file output</p></div>${statusBadge('done','Đang mở')}</div><div class="card-body"><div class="form-stack"><div class="field"><label>Đường dẫn folder</label><input class="text-input" value="D:\\StoryWork\\Story Lab" /></div><div class="field"><label>Workspace label</label><input class="text-input" value="Story Lab" /></div>${button(`${icon('save')} Lưu workspace`, 'save-settings', 'primary')}</div></div></article><article class="card"><div class="card-head"><div><h2>Workspace health</h2><p>Kiểm tra nhanh cấu trúc folder</p></div></div><div class="card-body"><div class="setting-list"><div class="setting-item"><div><strong>12 story folders</strong><span>Đã đọc story_001 → story_012.</span></div>${statusBadge('done','OK')}</div><div class="setting-item"><div><strong>DATA / REFS / AUDIO</strong><span>Đường dẫn dữ liệu ngoài code.</span></div>${statusBadge('done','OK')}</div><div class="setting-item"><div><strong>Backup trước khi triển khai</strong><span>Preview không đụng vào dữ liệu thật.</span></div>${statusBadge('neutral','Preview')}</div></div></div></article></div>`,
    providers: `<div class="two-col"><article class="card"><div class="card-head"><div><h2>Providers</h2><p>Thông tin hiển thị mẫu · chưa ghi vào DB</p></div>${button(`${icon('plus')} Thêm provider`, 'add-provider', 'primary')}</div><div class="card-body"><div class="form-stack"><div class="provider-card"><div class="provider-logo">OR</div><div><strong>OpenRouter</strong><span>OpenAI-compatible · 4 models · API key trong .env</span></div><div class="provider-actions">${statusBadge('done','Default')}</div></div><div class="provider-card"><div class="provider-logo">CX</div><div><strong>Codex CLI</strong><span>Local · image generation · profile Son</span></div><div class="provider-actions">${statusBadge('done','Ready')}</div></div></div></div></article><article class="card"><div class="card-head"><div><h2>Provider safety</h2><p>Không hiển thị raw API key trên UI</p></div></div><div class="card-body"><div class="setting-list"><div class="setting-item"><div><strong>API key source</strong><span>Tên biến môi trường, không phải giá trị key.</span></div><span class="story-id">OPENROUTER_API_KEY</span></div><div class="setting-item"><div><strong>Test kết nối</strong><span>Chỉ chạy khi bạn bấm chủ động.</span></div>${button('Test connection','toast-provider-test','quiet','class="button button-small button-quiet"')}</div></div></div></article></div>`,
    presets: `<div class="two-col"><article class="card"><div class="card-head"><div><h2>Presets theo chủ đề</h2><p>Prompt bundle dùng cho cả workspace</p></div>${button(`${icon('plus')} Preset mới`, 'add-preset', 'primary')}</div><div class="card-body"><div class="queue-list"><div class="queue-row"><div class="provider-logo">TR</div><div class="queue-copy"><strong>Travel editorial</strong><span>Caption · image · keywords · SEO · input</span></div>${statusBadge('done','Đang dùng')}</div><div class="queue-row"><div class="provider-logo">FD</div><div class="queue-copy"><strong>Food & lifestyle</strong><span>Preset sẵn sàng cho topic ẩm thực</span></div>${statusBadge('neutral','Chưa dùng')}</div></div></div></article><article class="card"><div class="card-head"><div><h2>Prompt preview</h2><p>Token được thay trước khi gửi provider</p></div></div><div class="card-body"><div class="content-preview">Viết lại caption từ <CAPTION CŨ> theo giọng editorial, ngắn gọn và giàu hình ảnh.\n\nB2 tự động nhận <CAPTION MỚI TẠO>.</div></div></article></div>`,
    audio: `<div class="settings-grid"><article class="card"><div class="card-head"><div><h2>Audio collections</h2><p>Quản lý bộ âm thanh</p></div>${statusBadge('done','3 collections')}</div><div class="card-body"><div class="setting-list"><div class="setting-item"><div><strong>Nhạc nền 2026</strong><span>18 files · 42:15 tổng thời lượng</span></div>${statusBadge('done','Đang dùng')}</div><div class="setting-item"><div><strong>City mood</strong><span>12 files · 28:40 tổng thời lượng</span></div>${statusBadge('neutral','Sẵn sàng')}</div></div></div></article><article class="card"><div class="card-head"><div><h2>Video defaults</h2><p>Thiết lập B4 chung</p></div></div><div class="card-body"><div class="form-stack"><div class="field"><label>Seconds per video</label><input class="text-input" value="15" /></div><div class="field"><label>FFmpeg path</label><input class="text-input" value="PATH / ffmpeg.exe" /></div>${button(`${icon('save')} Lưu thiết lập`, 'save-settings', 'primary')}</div></div></article></div>`,
    website: `<article class="card"><div class="card-head"><div><h2>Website targets</h2><p>Mục tiêu đăng bài từ News modal</p></div>${button(`${icon('plus')} Thêm site`, 'add-site', 'primary')}</div><div class="card-body"><div class="queue-list"><div class="queue-row"><div class="provider-logo">US</div><div class="queue-copy"><strong>US News PV247</strong><span>https://usnewspv247.danhngon.pro</span></div>${statusBadge('done','Active')}</div><div class="queue-row"><div class="provider-logo">NP</div><div class="queue-copy"><strong>News PH Van</strong><span>https://newsphvan.danhngon.pro</span></div>${statusBadge('done','Active')}</div></div></div></article>`
  }[state.configTab];
  return `${pageHeader('SYSTEM','Cấu hình','Tách cấu hình khỏi luồng sáng tạo, nhưng vẫn giữ đủ workspace, provider, preset, âm thanh và website.', `${button(`${icon('refresh')} Kiểm tra hệ thống`, 'system-check', 'quiet')}`)}<div class="config-tabs">${tabs.map(([key,label]) => `<button class="config-tab ${state.configTab === key ? 'is-active' : ''}" data-action="config-tab" data-tab="${key}" type="button">${label}</button>`).join('')}</div>${body}`;
}

function modalStoryContent(story, tab) {
  if (tab === 'summary') return `<div class="two-col"><div class="modal-content"><div class="modal-copy"><strong>${escapeHtml(story.topic)}</strong>\n\n${escapeHtml(story.caption)}\n\nNguồn: ${escapeHtml(story.source)}</div><div class="card"><div class="card-head"><h3>Pipeline state</h3>${statusBadge(story.status)}</div><div class="card-body">${stagePills(story)}</div></div></div><div class="modal-content"><div class="modal-image"></div><div class="field-help">Ảnh cover B2 · image.png · 1.8 MB</div></div></div>`;
  if (tab === 'b0') return `<div class="modal-content"><div class="field"><label>Input / caption gốc</label><textarea class="text-area">Hà Nội sau cơn mưa luôn có một vẻ dịu dàng rất riêng. Những con phố phản chiếu ánh đèn, chậm rãi và gần gũi.</textarea></div><div class="modal-actions">${button(`${icon('save')} Lưu input`, 'save-modal', 'primary')}</div></div>`;
  if (tab === 'b1') return `<div class="modal-content"><div class="field"><label>Caption B1 · có thể sửa tay</label><textarea class="text-area">${escapeHtml(story.caption)} Những khoảnh khắc như thế này khiến một ngày bình thường trở nên đáng nhớ hơn.</textarea></div><div class="modal-actions">${button(`${icon('copy')} Copy caption`, 'toast-copy', 'quiet')}${button(`${icon('save')} Lưu caption`, 'save-modal', 'primary')}</div></div>`;
  if (tab === 'b2') return `<div class="modal-content"><div class="modal-image" style="min-height:340px"></div><div class="modal-actions">${button(`${icon('refresh')} Tạo lại ảnh`, 'rerun-b2', 'quiet')}${button(`${icon('download')} Tải ảnh`, 'toast-download', 'primary')}</div></div>`;
  if (tab === 'b3') return `<div class="modal-content"><div class="modal-copy"><strong>Hà Nội sau cơn mưa: một nhịp sống chậm</strong>\n\nCó một Hà Nội rất khác sau cơn mưa. Không ồn ào, không vội vã — chỉ còn lại những vệt sáng kéo dài trên mặt đường và mùi cây cối ẩm mềm trong không khí.\n\nMột khoảnh khắc đủ để thành phố chậm lại.</div><div class="modal-actions">${button(`${icon('copy')} Copy SEO`, 'toast-copy', 'quiet')}${button('Viết lại SEO','rerun-b3','primary')}</div></div>`;
  return `<div class="modal-content"><div class="video-preview" style="min-height:300px"><span class="play-circle">${icon('play')}</span></div><div class="modal-actions">${button('Chọn file + giây','toast-audio','quiet')}${button(`${icon('video')} Ghép B4`, 'rerun-b4', 'primary')}</div></div>`;
}

function openStoryModal(id, tab = 'summary') {
  state.modalStory = stories.find((story) => story.id === id) || stories[0];
  state.modalTab = tab;
  $('#modal-backdrop').classList.add('is-open');
  $('#modal-title').textContent = `${state.modalStory.id} · ${state.modalStory.topic}`;
  $('#modal-subtitle').textContent = 'Xem nội dung và chạy lại từng bước mà không rời Grid';
  renderModalBody();
}

function renderModalBody() {
  if (!state.modalStory) return;
  const tabs = [['summary','Tổng quan'],['b0','B0 Input'],['b1','B1 Caption'],['b2','B2 Ảnh'],['b3','B3 SEO'],['b4','B4 Video']];
  $('#modal-body').innerHTML = `<div class="modal-tabs">${tabs.map(([key,label]) => `<button class="modal-tab ${state.modalTab === key ? 'is-active' : ''}" data-action="modal-tab" data-tab="${key}" type="button">${label}</button>`).join('')}</div>${modalStoryContent(state.modalStory, state.modalTab)}`;
}

function showToast(message, type = 'success') {
  const toast = document.createElement('div');
  toast.className = `toast ${type === 'error' ? 'is-error' : ''}`;
  toast.innerHTML = `<span class="toast-mark">${type === 'error' ? '!' : '✓'}</span><span>${escapeHtml(message)}</span>`;
  $('#toast-region').appendChild(toast);
  setTimeout(() => toast.remove(), 3400);
}

function render() {
  const [crumb] = viewMeta[state.view];
  $('#breadcrumb-current').textContent = crumb;
  $$('.nav-item[data-view]').forEach((item) => item.classList.toggle('is-active', item.dataset.view === state.view));
  const pages = { overview:renderOverview, stories:renderStories, queue:renderQueue, create:renderCreate, assets:renderAssets, audio:renderAudio, settings:renderSettings };
  $('#app-content').innerHTML = pages[state.view]();
  hydrateIcons($('#app-content'));
  bindViewInputs();
}

function hydrateIcons(root = document) {
  $$('[data-icon]', root).forEach((element) => {
    const name = element.dataset.icon;
    if (!element.querySelector('svg')) element.innerHTML = icon(name);
  });
}

function bindViewInputs() {
  const search = $('[data-story-search]');
  if (search) search.addEventListener('input', (event) => { state.storySearch = event.target.value; render(); const next = $('[data-story-search]'); next?.focus(); next?.setSelectionRange(state.storySearch.length, state.storySearch.length); });
  $('[data-provider-sync]')?.addEventListener('change', (event) => { state.providerSync = event.target.checked; render(); showToast(state.providerSync ? 'Đã đồng bộ provider cho toàn pipeline.' : 'Đã bật chế độ chọn provider riêng từng bước.'); });
}

document.addEventListener('click', (event) => {
  const viewTarget = event.target.closest('[data-view]');
  if (viewTarget) { state.view = viewTarget.dataset.view; render(); return; }
  const actionTarget = event.target.closest('[data-action]');
  if (!actionTarget) return;
  const action = actionTarget.dataset.action;
  if (action === 'toggle-sidebar') { state.collapsed = !state.collapsed; $('#app-shell').classList.toggle('is-sidebar-collapsed', state.collapsed); return; }
  if (action === 'go-create') { state.view = 'create'; render(); return; }
  if (action === 'refresh' || action === 'system-check') { showToast('Workspace đã được kiểm tra. Không có thay đổi mới.'); return; }
  if (action === 'story-filter') { state.storyFilter = actionTarget.dataset.filter; render(); return; }
  if (action === 'asset-tab') { state.assetTab = actionTarget.dataset.tab; render(); return; }
  if (action === 'config-tab') { state.configTab = actionTarget.dataset.tab; render(); return; }
  if (action === 'open-story') { openStoryModal(actionTarget.dataset.id); return; }
  if (action === 'edit-story') { state.view = 'create'; render(); showToast(`Đã mở ${actionTarget.dataset.id} trong luồng Tạo story.`); return; }
  if (action === 'modal-tab') { state.modalTab = actionTarget.dataset.tab; renderModalBody(); return; }
  if (action === 'close-modal') { $('#modal-backdrop').classList.remove('is-open'); state.modalStory = null; return; }
  if (action === 'workspace') { showToast('Workspace switcher đang ở chế độ preview. Dữ liệu thật sẽ được nối ở bước triển khai.'); return; }
  if (action === 'notifications') { showToast('Bạn có 3 story cần xem lại và 1 job đang chạy.'); return; }
  if (action === 'search') { state.view = 'stories'; render(); setTimeout(() => $('[data-story-search]')?.focus(), 0); return; }
  if (action === 'run-pipeline') {
    state.pipelineRunning = true; render();
    setTimeout(() => { state.pipelineRunning = false; stories[0].states.b3 = 'done'; stories[0].states.b4 = 'running'; stories[0].status = 'running'; render(); showToast('Pipeline đã chạy xong B1 → B3. B4 đang chờ ghép video.'); }, 1500);
    return;
  }
  if (action === 'save-draft' || action === 'save-settings' || action === 'save-audio' || action === 'save-modal') { showToast('Đã lưu thay đổi vào preview state.'); return; }
  if (action === 'b2-mode') { state.b2Mode = actionTarget.dataset.mode; render(); return; }
  if (action === 'queue-run') { showToast('Đã giao 2 job cho local worker.'); return; }
  if (action === 'queue-pause') { showToast('Hàng đợi đã tạm dừng.', 'error'); return; }
  if (action === 'queue-advance') { showToast('Job tiếp theo đã được giao cho worker.'); return; }
  if (action === 'rerun-b1' || action === 'rerun-b2' || action === 'rerun-b3' || action === 'rerun-b4') { showToast(`Đã mô phỏng chạy lại ${action.replace('rerun-','').toUpperCase()}.`); return; }
  if (action === 'toast-export') { showToast('Bản export mẫu đã sẵn sàng trong preview.'); return; }
  if (action === 'toast-upload' || action === 'create-collection' || action === 'add-provider' || action === 'add-preset' || action === 'add-site') { showToast('Thao tác này đã được mô phỏng — chưa ghi file thật.'); return; }
  if (action === 'toast-copy') { showToast('Đã copy nội dung mẫu vào clipboard preview.'); return; }
  if (action === 'toast-download') { showToast('Đã mô phỏng tải asset.'); return; }
  if (action === 'toast-play') { showToast('Đang phát thử track mẫu.'); return; }
  if (action === 'toast-provider-test') { showToast('Kết nối mẫu thành công · 128 ms.'); return; }
  if (action === 'toast-follow' || action === 'clear-log' || action === 'import-demo' || action === 'toast-audio') { showToast('Đã mô phỏng thao tác trong preview.'); return; }
  if (action === 'story-menu') { showToast(`Menu thao tác cho ${actionTarget.dataset.id} sẽ gồm chạy lại, copy và chuyển thùng rác.`); return; }
});

$('#modal-backdrop').addEventListener('click', (event) => { if (event.target.id === 'modal-backdrop') $('#modal-backdrop').classList.remove('is-open'); });
document.addEventListener('keydown', (event) => { if (event.key === 'Escape') $('#modal-backdrop').classList.remove('is-open'); });

hydrateIcons();
render();
