'use strict';
const $ = selector => document.querySelector(selector);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
const e = escapeHTML;
const paths = {
    preferences:'M10 2h4l.6 2.6 2.1 1.2 2.6-.7 2 3.5-1.9 1.9v3l1.9 1.9-2 3.5-2.6-.7-2.1 1.2L14 22h-4l-.6-2.6-2.1-1.2-2.6.7-2-3.5 1.9-1.9v-3L2.7 8.6l2-3.5 2.6.7 2.1-1.2ZM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0Z',
    globe:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0ZM16 12c0 5.2-1.8 9.5-4 9.5S8 17.2 8 12s1.8-9.5 4-9.5 4 4.3 4 9.5ZM3 12h18',
    inbox:'M5 4h14l3 10v5a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-5L5 4ZM2 14h6l2 3h4l2-3h6',
    folder:'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM3 10h18',
    sources:'M3 5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-1-2ZM9 18h7l4 3v-3a2 2 0 0 0 1-2V8',
    agents:'m8 4-6 8 6 8m8-16 6 8-6 8m-2-16-4 16',
    plus:'M12 5v14M5 12h14', search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5',
    copy:'M9 8h10a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2ZM3 16V5a2 2 0 0 1 2-2h10',
    arrow:'M5 19 19 5M6 5h13v13', close:'M6 6l12 12M6 18 18 6', check:'m4 12 5 5L20 6',
    terminal:'M4 6l6 6-6 6m9 0h7', chat:'M21 11a9 8 0 1 0-16 5l-1 5 6-2a9 8 0 0 0 11-8ZM8 11h.3m3.7 0h.3m3.7 0h.3',
    bolt:'M14 2 4 14h7l-1 8 10-12h-7Z',
    file:'M5 4a1 1 0 0 1 1-1h8l5 5v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1ZM14 3v6h5M9 13h6m-6 4h4',
};
function icon(key, size=18) {
    return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
}
function channel(name) {
    if(name==='飞书') {
        return `<span class="channel feishu"><svg viewBox="0 0 32 32" aria-hidden="true">
            <path fill="#cfc1ff" d="M11 22h9a5 5 0 0 0 5-5v-5a3 3 0 0 1 3 3v11a.8.8 0 0 1-1.3.6L23 24h-9a3.2 3.2 0 0 1-3-2Z"/>
            <path fill="white" d="M8 6h11a4 4 0 0 1 4 4v6a4 4 0 0 1-4 4h-9l-4.5 3.3a.94.94 0 0 1-1.5-.8V10a4 4 0 0 1 4-4Z"/>
            <path d="M9 11h9m-9 4h5" stroke="#7045de" stroke-width="2.2" stroke-linecap="round"/>
        </svg></span>`;
    }
    const [style, key] = ({'企业微信':['wecom','chat'],'钉钉':['ding','bolt'],Slack:['slack','sources']})[name] || ['','file'];
    return `<span class="channel ${style}">${icon(key,17)}</span>`;
}
const pages = {sources:'快捷交办',folder:'项目',agents:'智能体',inbox:'历史记录',preferences:'设置'};
let api, state, config, page='sources', filter='all', selected='', current, tab='raw', revision=0, timer, dirty=false;
const modal = $('#modal');
const itemPrompts = new Map();
const button = (action, label, cls='', symbol='', key='') =>
    `<button type="button" class="${cls}" data-action="${action}" data-key="${e(key)}">${symbol ? icon(symbol,16):''}${e(t(label))}</button>`;
const option = (id, title, value) => `<option value="${e(id)}" ${id===value?'selected':''}>${e(title)}</option>`;
const projectLabel = CSS.supports('appearance','base-select')
    ? '<button type="button"><selectedcontent></selectedcontent></button>' : '';
const projects = id => config.projects.map(p => option(p.id,p.name,id)).join('');
const checked = value => value?'checked':'';
function notice(message) {
    if (!message) return;
    clearTimeout(timer);
    $('#toast').textContent=t(message);
    $('#toast').hidden=false;
    timer=setTimeout(()=>$('#toast').hidden=true,3600);
}
function error(message) {
    const line = modal.open ? $('#modal .error') : $('#saveError');
    if (line) line.textContent=message;
    else notice(message);
}
window.addEventListener('unhandledrejection', event=>error(event.reason?.message || String(event.reason)));
async function refresh() {
    state = await api.state();
    config = state.config;
}
function header(action='') {
    return `<header><div class="title-block"><h1>${t(pages[page])}</h1>${state.demo?`<span class="tag blue">${t('演示模式')}</span>`:''}</div>${action}</header>`;
}
function blank(title, text, buttons, symbol='chat') {
    return `<div class="blank"><div class="art"><div>${icon(symbol,26)}<i></i></div><div>${icon('arrow',24)}<i></i></div></div>
        <h2>${title}</h2><p>${text}</p><div class="actions">${buttons}</div></div>`;
}
function render(next=page) {
    revision++;
    dirty=false;
    page=next;
    sidebar();
    if(page==='inbox'){
        $('#main').innerHTML=header(button('paste','粘贴反馈','primary','plus'))+
            `<div class="split"><div class="messages"><div class="tools">
                <label class="search">${icon('search',17)}<input type="search" id="query" placeholder="${t('搜索反馈')}" aria-label="${t('搜索反馈')}"><kbd>Ctrl+K</kbd></label>
                <div class="tabs filters"></div></div><div id="items"></div></div><div class="detail"></div></div>`;
        loadList();
    }else if(page==='preferences') renderPreferences();
    else if(page==='folder') renderProjects();
    else renderSettings();
}
function tabs(items, active, action){
    return Object.entries(items).map(([id,label])=>button(action,label,id===active?'active':'','',id)).join('');
}
function onboarding(){
    return blank(t('还没有交办记录'),t('在聊天里选中文字并触发快捷交办，原文和草稿会保存在这里。'),button('example','试用示例反馈','outline','file')+button('go-sources','配置快捷交办','primary','sources'));
}
async function loadList() {
    const version=++revision, query=$('#query').value;
    const launch=$('[data-action=deliver]');
    if(launch) launch.disabled=true;
    const list=await api.records(query,filter);
    if(version!==revision) return;
    if(!list.length&&!query&&filter==='all'){
        $('.split').outerHTML=onboarding();
        return;
    }
    $('.filters').innerHTML=tabs({all:'全部',pending:'待交办',opened:'已打开'},filter,'filter');
    const first=list.find(row=>row.id===selected)||list[0];
    selected=first?.id||'';
    $('#items').innerHTML=list.map(row=>`<button class="msg ${selected===row.id?'selected':''}" data-action="select" data-key="${e(row.id)}">
        <div class="row">${channel(row.source)}${t(row.source)}<time>${e(row.time.slice(5,16))}</time></div>
        <strong>${e(row.title)}</strong><div class="row bottom"><span class="ellipsis">${e(row.sender||t('未署名'))}</span>·
        <span>${t(row.opened?'已打开':'待交办')}</span>
        ${row.imageCount?`<span class="img-count">${row.missing?t('待补图'):t('图片')+' × '+row.imageCount}</span>`:''}</div></button>`).join('')||`<p class="meta no-match">${t('没有匹配的反馈')}</p>`;
    if(!first){
        $('.detail').innerHTML=blank(t('没有匹配的反馈'),t('试试其他关键词，或查看全部反馈。'),button('reset','查看全部','outline'),'search');
        return;
    }
    $('.msg.selected').scrollIntoView({block:'nearest'});
    const item=await api.detail(selected,itemPrompts.get(selected) ?? null);
    if(version!==revision) return;
    current=item;
    current.title=first.title;
    $('.detail').innerHTML=`<div class="read"><div class="spread">
        <span class="ref">#${e(item.id.slice(0,8).toUpperCase())}</span><span class="tag ${item.opened_at?'success':'blue'}">${t(item.opened_at?'已打开':'待交办')}</span></div>
        <h2>${e(first.title)}</h2><div class="contact">${channel(item.source)}<b>${e(item.sender||t(item.source))}</b>
        <small>${item.sender?t(item.source)+'　·　':''}${e(item.sent_at||item.captured_at.slice(0,16))}</small></div>
        <div class="tabs preview"></div><div class="message-text"></div></div>
        <section class="handoff"><h3>${t('交办到项目')}</h3><div class="row">${config.projects.length?
            `<select id="target" aria-label="${t('目标项目')}">${projectLabel}${projects(item.project)}</select><span class="agent-name"></span>`:
            `<small>${t('添加项目后，即可在指定代码目录中打开智能体。')}</small>`}</div>
            <div class="actions">${button('copy','复制草稿','outline','copy')}<span id="launch"></span></div>
        </section>`;
    showTab();
    targetChanged();
}
function showTab(){
    const prompt=itemPrompts.get(current.id) ?? config.prompt;
    $('.preview').innerHTML=tabs({raw:'反馈内容',draft:'交办草稿'},tab,'tab')+
        button('item-prompt',prompt?'编辑提示词':'添加提示词','link',prompt?'file':'plus');
    const lines=current.text.split('\n');
    if(current.sender) lines.shift();
    const box=$('.message-text');
    if(tab==='draft'){box.textContent=current.draft;return;}
    if(lines[0]?.trim()===current.title && lines.slice(1).join('').trim()) lines.shift();
    if(!current.images.length){
        box.textContent=lines.join('\n');
        return;
    }
    const parts=lines.join('\n').split('\ufffc');
    box.innerHTML=parts.map((part,i)=>{
        if(!i)return e(part);
        const src=current.previews[i-1], label=t('图片')+' '+i;
        const media=src?`<button class="image-preview" data-action="view_image" data-key="${i}">
            <img src="${e(src)}" alt="${label}"><span>${label} · ${t('查看大图')}${icon('arrow',14)}</span></button>`:
            `<div class="missing-image"><span>${label} · ${t('未获取图片')}</span>
            ${current.images[i-1]?t('请重新采集'):button('fill_image','补充图片','outline','plus',i)}</div>`;
        return media+e(part);
    }).join('');
}
function targetChanged(){
    const p=config.projects.find(p=>p.id===$('#target')?.value);
    if(p){
        $('.agent-name').textContent=p.agent;
        $('#target').title=p.directory;
    }
    $('#launch').innerHTML=p?button('deliver',p.agent==='Codex'?'打开 Codex 草稿':`${t('启动')} ${p.agent}`,'primary','arrow'):
        button('edit','添加项目','primary','plus');
}
function renderProjects(){
    $('#main').innerHTML=header(button('edit','添加项目','primary','plus'))+
        (config.projects.length?`<div class="setting-scroll"><div class="settings"><h2 class="setting-title">${t('本地项目')}</h2>
        <p class="description">${t('每个项目对应一个代码目录。未指定去向的反馈会使用默认项目。')}</p>
        <div class="panel">${config.projects.map(p=>`<section class="row">
            <span class="tile">${icon('folder',21)}</span><div class="grow"><h3 class="project-name">${e(p.name)}
            ${p.id===config.default_id?`<span class="tag blue">${t('默认')}</span>`:''}</h3><p>${e(p.directory)}</p></div>
            <span class="agent-name">${e(p.agent)}</span>${button('edit','编辑','outline','',p.id)}${button('remove','移除','danger','',p.id)}
            </section>`).join('')}</div>${button('go-sources','为消息来源指定项目','link','sources')}</div></div>`:
        blank(t('先选一个代码目录'),t('选择项目和智能体，之后可直接从聊天窗口交办。'),button('edit','选择目录并配置','primary','folder'),'folder'));
}
const toggle=(id,label,on)=>`<input type="checkbox" role="switch" class="switch" id="${id}" aria-label="${label}" ${checked(on)}>`;
const browse=(id,value,placeholder)=>`<div class="row"><input id="${id}" aria-label="${t(placeholder)}" value="${e(value)}" placeholder="${t(placeholder)}">${button('browse','浏览','outline','folder',id)}</div>`;
function sourcesView(){
    const mode=config.choose_on_capture?'choose':config.auto_open?'direct':'save';
    return `<div class="quick-head spread"><div class="grow"><h2 class="setting-title">${t('选中文字，直接交办')}</h2>
        <p class="description">${t('只响应下方启用的聊天应用。关闭设置窗口后，快捷交办会留在系统托盘。')}</p></div>
        ${toggle('enabled',t('启用快捷交办'),config.capture_enabled)}</div>
        <div class="panel controls">
        <section class="spread"><div class="grow"><h3>${t('触发方式')}</h3>
        <p>${t('选中聊天文字后，按下鼠标滚轮或使用快捷键。')}</p></div>
        <div class="row trigger"><select id="mode" aria-label="${t('触发方式')}">${option('middle',t('鼠标中键'),config.capture_mode)}${option('keyboard',t('键盘快捷键'),config.capture_mode)}</select>
        <input aria-label="${t('快捷键')}" id="hotkey" value="${e(config.hotkey)}" ${config.capture_mode==='middle'?'hidden':''}></div></section>
        <section class="spread"><div class="grow"><h3>${t('触发后')}</h3><p id="behaviorHint"></p></div>
        <select id="behavior" aria-label="${t('触发后')}">${option('direct',t('直接交办'),mode)}${option('choose',t('在鼠标旁选项目'),mode)}${option('save',t('仅保存记录'),mode)}</select></section>
        <section class="spread" id="cliRow"><div><h3>${t('允许直接启动 Claude Code 和 Pi')}</h3><p>${t('命令行可能立即处理反馈。关闭时，这两类项目只保存记录。')}</p></div>
        ${toggle('cli',t('允许直接启动命令行'),config.launch_cli)}</section></div>
        <div class="spread route-title"><h2 class="setting-title">${t('消息来源与项目')}</h2>${button('edit','添加项目','link','plus')}</div>
        ${!config.projects.length?`<p class="note">${t('还没有项目。添加代码目录并选择智能体后，即可交办。')}</p>`:''}
        <div class="panel routes">${config.sources.map((s,i)=>
            `<section><div class="row">${channel(s.name)}<h3 class="grow">${t(s.name)}</h3>
            <span class="binding" id="bind${i}"></span>
            <select class="route" id="route${i}" aria-label="${t(s.name)} ${t('目标项目')}">${projectLabel}${option('',config.projects.length?t('默认')+' · '+config.projects.find(p=>p.id===config.default_id)?.name:t('仅保存记录'),s.project_id)}${projects(s.project_id)}</select>
            ${toggle('src'+i,t(s.name),s.enabled)}</div>
            <details><summary>${t('客户端进程名')}</summary><input aria-label="${t(s.name)} ${t('客户端进程名')}" id="files${i}" value="${e(s.files.join(', '))}"></details></section>`).join('')}</div>
        <p class="description" id="conflict">${t('检测到派活记录器，企业微信用 Shift + 中键交办。请松开 Shift 以完成复制。若中键被其他工具占用，可改用快捷键。')}</p>
        <p class="description">${t('企业微信支持文字和图片。采集使用 Ctrl+C，会更新剪贴板。')}</p>`;
}
function updateControls(){
    if(!$('#behavior'))return;
    const mode=$('#behavior').value, middle=$('#mode').value==='middle';
    $('#hotkey').hidden=middle;
    $('#cliRow').hidden=mode!=='direct';
    $('#behaviorHint').textContent=t({direct:'按来源打开项目。Codex 会预填草稿，等待你确认。',choose:'弹出项目菜单，点选后启动智能体。按 Esc 取消。',save:'保存到本地历史记录，不启动智能体。'}[mode]);
    $('#conflict').hidden=!(state.recorder&&middle&&$('#src0').checked);
    config.sources.forEach((s,i)=>{
        const active=$('#enabled').checked&&$('#src'+i).checked;
        $('#bind'+i).textContent=active?(middle?(s.name==='企业微信'&&state.recorder?t('Shift + 中键'):t('鼠标中键')):$('#hotkey').value):t('已关闭');
        $('#route'+i).title=$('#route'+i).selectedOptions[0].textContent;
    });
}
function sidebar(){
    document.documentElement.lang=state.language==='en'?'en':'zh-CN';
    document.title=$('#brandName').textContent=t('捎一下');
    $('#preferences').innerHTML=icon('preferences',19)+t(pages.preferences);
    $('#preferences').classList.toggle('current',page==='preferences');
    $('#nav').innerHTML=Object.entries(pages).filter(([id])=>id!=='preferences').map(([id,name])=>
        `${id==='inbox'?`<div class="nav-label">${t('更多')}</div>`:''}<button class="nav-item ${page===id?'current':''}" data-page="${id}">${icon(id,19)}${t(name)}</button>`).join('');
    statusView();
}
function statusView(){
    $('#status').innerHTML=`<span class="dot ${state.listening?'on':''}"></span>${t(state.demo?'演示模式':state.error?'快捷键异常':state.listening?'后台运行中':state.paused?'恢复快捷交办':'快捷交办已关闭')}`;
    $('#status').dataset.action=state.paused?'resume':'go-sources';
}
function settingsData(){
    if(page==='agents') return {claude:$('#claude').value,pi:$('#pi').value};
    return {enabled:$('#enabled').checked, mode:$('#mode').value, hotkey:$('#mode').value==='keyboard'?$('#hotkey').value:config.hotkey,
        behavior:$('#behavior').value,cli:$('#cli').checked,
        sources:config.sources.map((_,i)=>({enabled:$('#src'+i).checked,files:$('#files'+i).value,project_id:$('#route'+i).value}))};
}
function renderPreferences(){
    $('#main').innerHTML=header()+`<div class="setting-scroll"><div class="settings preferences">
        <h2 class="setting-title">${t('通用')}</h2>
        <div class="panel">
            <section class="row"><span class="tile">${icon('globe',21)}</span>
                <div class="grow"><h3><label for="lang">${t('界面语言')}</label></h3>
                <p>${t('切换界面语言，不翻译原文和提示词。')}</p></div>
                <select id="lang">${option('system',t('跟随系统'),config.language)}${option('zh','简体中文',config.language)}${option('en','English',config.language)}</select>
            </section>
            <section class="row"><span class="tile">${icon('file',21)}</span>
                <div class="grow"><h3>${t('默认提示词')}</h3>
                <p>${t(config.prompt?'交办时会在原文前添加提示词。':'仅交办原文，不添加提示词。')}</p></div>
                ${button('default-prompt',config.prompt?'编辑提示词':'添加提示词','outline',config.prompt?'':'plus')}
            </section>
            <section class="row"><span class="tile">${icon('folder',21)}</span>
                <div class="grow"><h3>${t('本地数据')}</h3>
                <p>${t('查看保存在这台电脑上的设置、历史记录和草稿。')}</p></div>
                ${button('directory','打开文件夹','outline','arrow')}
            </section>
        </div></div></div>`;
    $('#lang').onchange=changeLanguage;
}
function renderSettings(){
    const tray=state.tray?button('hide','收起到托盘','outline','inbox'):'';
    $('#main').innerHTML=header(tray)+`<div class="setting-scroll"><div class="settings ${page}">${page==='sources'?sourcesView():agentsView()}</div></div>
        <div class="setting-footer actions"><div id="saveError" class="error grow" role="alert">${e(state.error)}</div>${button('reset','还原更改','outline')}${button('save','保存设置','primary','check')}</div>`;
    updateControls();
}
function restoreForm(){
    return [...document.querySelectorAll('.setting-scroll input,.setting-scroll select,.setting-scroll details')].map(el=>
        ({value:el.value,checked:el.checked,open:el.open,id:el.id}));
}
function redraw(){
    const fields=dirty?restoreForm():[], scroll=$('.setting-scroll')?.scrollTop;
    render();
    if(fields.length){
        document.querySelectorAll('.setting-scroll input,.setting-scroll select,.setting-scroll details').forEach((el,i)=>{
            const field=fields[i];
            if(!field||field.id!==el.id)return;
            if(el.tagName==='DETAILS') el.open=field.open;
            else if(el.type==='checkbox') el.checked=field.checked;
            else if(el.tagName!=='SELECT'||[...el.options].some(o=>o.value===field.value)) el.value=field.value;
        });
        updateControls();
        markDirty();
    }
    if($('.setting-scroll')) $('.setting-scroll').scrollTop=scroll||0;
}
function markDirty(){
    dirty=true;
    const hide=$('[data-action=hide]');
    if(hide) hide.lastChild.textContent=t('保存并收起');
}
function agentsView(){
    return `<h2 class="setting-title">${t('本机智能体')}</h2><p class="description">${t('在「项目」中指定使用哪一个智能体。命令行工具默认从系统路径查找。')}</p>
        <div class="panel">${['Codex','Claude Code','Pi'].map((name,i)=>{
            const id=['','claude','pi'][i];
            return `<section><div class="row"><span class="tile t${i}">${icon(i?'terminal':'agents',21)}</span>
                <div class="grow"><h3>${name}</h3><p>${t(i?'在项目目录启动命令行会话。':'在桌面应用中打开草稿，由你确认发送。')}</p></div>
                <span class="tag ${state.available[name]?'success':''}">${t(state.available[name]?'已检测到':'未检测到')}</span>
                ${i?button('probe','检测版本','outline','',id):button('test','打开测试草稿','outline')}</div>
                ${i?`<div class="field">${browse(id,config[id+'_exe'],'可选，指定本机 .exe 路径')}</div><div id="${id}Result" class="meta"></div>`:''}</section>`;
        }).join('')}</div>`;
}
function showDialog(title,body,action,label,key=''){
    modal.innerHTML=`<form><div class="spread"><h2>${t(title)}</h2><button type="button" aria-label="${t('关闭')}" data-action="close">${icon('close')}</button></div>
        ${body}<div class="error" role="alert"></div><div class="actions">${button('close','取消','outline')}
        <button class="primary ${action==='confirm-remove'?'destructive':''}" type="submit" data-key="${e(key)}">${t(label)}</button></div></form>`;
    modal.querySelector('form').onsubmit=event=>{
        event.preventDefault();
        handle(action,key,modal.querySelector('[type=submit]'));
    };
    modal.showModal();
    modal.querySelector('textarea,input')?.focus();
}
function promptDialog(single){
    const value=single ? itemPrompts.get(current.id) ?? config.prompt : config.prompt;
    const hint=single?'仅用于这条记录，重启后恢复默认。留空只交办原文。':'用于所有项目，放在原文前。留空只交办原文。';
    showDialog(single?'本条提示词':'默认提示词',`<p class="description">${t(hint)}</p>
        <label class="field"><textarea id="prompt" aria-label="${t('提示词')}" rows="5"
        placeholder="${t('例如：把这条需求整理成验收标准')}"></textarea></label>
        ${button('clear-prompt','清空','link')}`,single?'apply-prompt':'prompt',single?'应用':'保存设置');
    $('#prompt').value=value;
}
function projectDialog(p){
    const isDefault=!config.projects.length||p?.id===config.default_id;
    showDialog(p?'编辑项目':'添加项目',`<div class="field">${t('代码目录')}${browse('directory',p?.directory||'','选择本地项目文件夹')}</div>
        <label class="field">${t('项目名称')}<input id="name" required maxlength="50" value="${e(p?.name)}" placeholder="${t('例如，素材管理后台')}"></label>
        <label class="field">${t('智能体')}<select id="agent">${['Codex','Claude Code','Pi'].map(a=>option(a,a,p?.agent)).join('')}</select></label>
        <label class="row">${toggle('default',t('默认项目'),isDefault)}${t('设为默认项目')}</label>`,'project','保存项目',p?.id);
    $('#default').disabled=isDefault;
}
function copyDraft(){
    const field=document.createElement('textarea');
    field.style.cssText='position:fixed;left:-9999px';
    field.value=current.draft;
    document.body.append(field);
    field.select();
    const copied=document.execCommand('copy');
    field.remove();
    notice(copied?'已复制交办草稿':'复制失败，请在交办草稿中手动复制。');
}
async function handle(action,key,control){
    let data={}, op=action;
    switch(action){
        case 'close': return modal.close();
        case 'go-sources': if(page==='sources')return; return navigate('sources');
        case 'filter': filter=key; tab='raw'; return loadList();
        case 'select': selected=key; tab='raw'; return loadList();
        case 'tab': tab=key; return showTab();
        case 'reset': filter='all'; return render();
        case 'copy': return copyDraft();
        case 'default-prompt': return promptDialog(false);
        case 'item-prompt': return promptDialog(true);
        case 'clear-prompt': $('#prompt').value=''; return $('#prompt').focus();
        case 'prompt': data.value=$('#prompt').value; break;
        case 'apply-prompt': {
            const item=current, value=$('#prompt').value.trim();
            const detail=await api.detail(item.id,value);
            if(current!==item || !modal.open || !control.isConnected) return;
            itemPrompts.set(item.id,value);
            item.draft=detail.draft;
            modal.close();
            tab='draft';
            return showTab();
        }
        case 'view_image': case 'fill_image': data={id:current.id,slot:Number(key)};break;
        case 'paste': return showDialog('粘贴反馈',`<label class="field">${t('聊天原文')}<textarea id="text" placeholder="${t('粘贴一条或多条聊天消息…')}" rows="7" required maxlength="100000"></textarea></label>`,'add','加入收件箱');
        case 'edit': return projectDialog(config.projects.find(p=>p.id===key));
        case 'remove': return showDialog('移除项目',`<p class="description">${e(config.projects.find(p=>p.id===key).name)} · ${t('只移除配置，文件和历史记录会保留。关联来源将使用默认项目。')}</p>`,'confirm-remove','确认移除',key);
        case 'browse': {
            const path=await api.choose(key==='directory');
            if(path&&$('#'+key)){
                $('#'+key).value=path;
                if(key==='directory'&&!$('#name').value) $('#name').value=path.split(/[\\/]/).pop().slice(0,50);
                if(key!=='directory') markDirty();
            }
            return;
        }
        case 'example': op='add'; data.example=true; break;
        case 'add': data.text=$('#text').value; break;
        case 'deliver': data={id:current.id,project:$('#target').value,prompt:itemPrompts.get(current.id) ?? null};break;
        case 'project': data={id:key||'',directory:$('#directory').value,name:$('#name').value,agent:$('#agent').value,default:$('#default').checked};break;
        case 'confirm-remove': op='remove';data.id=key;break;
        case 'save': op=page;data=settingsData();break;
        case 'hide': if(dirty){op=page;data=settingsData();}break;
        case 'probe': data={agent:key==='pi'?'Pi':'Claude Code',path:$('#'+key).value};break;
        case 'discard': modal.close();return render(key);
    }
    control.disabled=true;
    try {
        const result=await api.action(op,data);
        if(!control.isConnected) {
            if(!result.error && ['agents','sources','project','remove'].includes(op)) await refresh();
            return;
        }
        if(op==='probe'){
            $('#'+key+'Result').textContent=result.message||result.error;
            return;
        }
        if(result.error) return error(result.error);
        if(op==='prompt') itemPrompts.clear();
        if(modal.open&&modal.contains(control)) modal.close();
        notice(result.message);
        if(['test','directory','hide','resume','view_image'].includes(op)) return;
        if(op==='add'){selected=result.id;tab='raw';filter='all';return render('inbox');}
        if(op==='deliver'||op==='fill_image') return loadList();
        await refresh();
        if(op==="project" && dirty) redraw(); else render();
        if(action==='hide') await api.action('hide',{});
    } finally {control.disabled=false;}
}
function navigate(next){
    if(next===page)return;
    if(dirty) return showDialog('放弃未保存的更改？','<p class="description">' + t('切换页面后将恢复上次保存的设置。') + '</p>','discard','放弃更改',next);
    return render(next);
}
for(const name of ['dragover','drop']) document.addEventListener(name,event=>event.preventDefault());
document.addEventListener('click',event=>{
    const b=event.target.closest('button');
    if(!b) return;
    if(b.dataset.page) return navigate(b.dataset.page);
    if(b.dataset.action) handle(b.dataset.action,b.dataset.key,b);
});
document.addEventListener('input',event=>{
    if(event.target.id==='query'){tab='raw';loadList();}
    if(event.target.id!=='lang' && event.target.closest('.setting-scroll')) {markDirty(); updateControls();}
});
document.addEventListener('change',event=>{
    if(event.target.id==='target') targetChanged();
    if(event.target.closest('.setting-scroll')) updateControls();
});
document.addEventListener('keydown',event=>{
    if(event.ctrlKey&&event.key.toLowerCase()==='k'&&!modal.open&&$('#query')){
        event.preventDefault();$('#query').focus();
    }
});
window.onCaptured=result=>{
    notice(result.message);
    if(result.id&&page==='inbox'&&!modal.open){
        selected=result.id;filter='all';tab='raw';render();
    }
};
function wire(){
    window.onRestore=async()=>{
        const previous=state?.language;
        await refresh();
        if(previous!==state.language) return redraw();
        statusView();
        if(page==='sources'){
            updateControls();
            $('#saveError').textContent=state.error;
        }
    };
}
async function changeLanguage(event){
    const el=event.target;
    el.disabled=true;
    try{
        const result=await api.action('language',{value:el.value});
        if(result.error){el.value=config.language;return error(result.error);}
        await refresh();
        redraw();
        $('#lang')?.focus({preventScroll:true});
        notice(result.message);
    } finally { el.disabled=false; }
}
async function init(){
    if(api) return;
    api=window.pywebview.api;
    wire();
    await refresh();
    render();
    notice(state.error);
}
window.addEventListener('pywebviewready',init);
if(window.pywebview?.api) init();
