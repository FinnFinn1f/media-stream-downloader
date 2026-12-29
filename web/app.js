/* 流媒体下载器 · 网页界面。原生 JS，无构建步骤。 */
(() => {
  'use strict';

  const LANGS = ['zh', 'en'];
  const QUALITIES = ['best', '1080', '720', '480'];
  const FORMATS = ['mp3', 'm4a', 'opus', 'flac', 'wav'];
  const BITRATES = ['320', '256', '192', '128'];
  const BROWSERS = ['none', 'chrome', 'edge', 'firefox', 'brave'];
  const LOCAL_HOSTS = ['127.0.0.1', 'localhost', '[::1]'];

  const $ = (selector, root = document) => root.querySelector(selector);

  function load(key, fallback) {
    try {
      const raw = localStorage.getItem('media-downloader.' + key);
      return raw === null ? fallback : JSON.parse(raw);
    } catch (err) {
      return fallback;
    }
  }

  function save(key, value) {
    try {
      localStorage.setItem('media-downloader.' + key, JSON.stringify(value));
    } catch (err) { /* 存不了（比如隐私模式）就每次用默认值 */ }
  }

  const state = {
    lang: null,
    strings: {},
    token: null,
    status: null,
    jobs: [],
    files: [],
    // 文件就在这台设备上时，不需要“存到本机”的链接
    onThisDevice: LOCAL_HOSTS.includes(location.hostname),
    options: load('options', {
      mode: 'video', quality: '1080', fmt: 'mp3', bitrate: '192', browser: 'none', playlist: false, subfolder: '',
    }),
  };

  const t = (key, vars) => (state.strings[key] || key).replace(/\{(\w+)\}/g, (match, name) =>
    (vars && vars[name] !== undefined ? vars[name] : match));

  const isActive = (job) => job.state === 'queued' || job.state === 'running';

  async function api(path, init = {}) {
    const headers = Object.assign({ 'X-Auth-Token': state.token || '' }, init.headers);
    if (init.body !== undefined) headers['Content-Type'] = 'application/json';
    let response;
    try {
      response = await fetch(path, Object.assign({}, init, { headers }));
    } catch (err) {
      throw Object.assign(new Error('offline'), { code: 'offline' });  // 连不上服务
    }
    if (response.status === 401) throw Object.assign(new Error('unauthorized'), { code: 'unauthorized' });
    const data = await response.json().catch(() => null);
    if (!response.ok) {
      const code = (data && data.error) || 'error';
      throw Object.assign(new Error(code), { code });
    }
    return data;
  }

  function fmtSize(bytes) {
    if (!bytes) return '';
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    let value = bytes;
    let i = 0;
    while (value >= 1024 && i < units.length - 1) {
      value /= 1024;
      i += 1;
    }
    return (i === 0 ? Math.round(value) : value.toFixed(1)) + ' ' + units[i];
  }

  function fmtTime(seconds) {
    const total = Math.round(seconds);
    const h = Math.floor(total / 3600);
    const m = String(Math.floor((total % 3600) / 60)).padStart(2, '0');
    const s = String(total % 60).padStart(2, '0');
    return h ? h + ':' + m + ':' + s : m + ':' + s;
  }

  const fileUrl = (name) => '/files/' + name.split('/').map(encodeURIComponent).join('/');

  // 是否以“添加到主屏幕”后的全屏模式运行：iOS 看 navigator.standalone，其他平台看 display-mode
  const isStandalone = () => window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;

  // ---------- 提示 ----------
  let noticeText = '';

  function showNotice(text) {
    noticeText = text;
    const el = $('#notice');
    el.textContent = text;
    el.hidden = !text;
  }

  let toastTimer = null;

  function toast(text) {
    const el = $('#toast');
    el.textContent = text;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 2200);
  }

  function showGate() {
    $('#gate').hidden = false;
    $('#token-input').focus();
  }

  function reportError(err) {
    if (!err || err.code === 'offline') showNotice(t('web.offline'));
    else if (err.code === 'unauthorized') showGate();
    else showNotice(t('web.server_error', { msg: err.message }));
  }

  // ---------- 文案与选项 ----------
  function fillSelect(select, entries, selected) {
    select.textContent = '';
    for (const [value, label] of entries) {
      const option = document.createElement('option');
      option.value = value;
      option.textContent = label;
      select.append(option);
    }
    select.value = entries.some(([value]) => value === selected) ? selected : entries[0][0];
  }

  async function setLang(lang) {
    state.strings = await api('/api/i18n?lang=' + lang);
    state.lang = LANGS.includes(lang) ? lang : 'en';
    save('lang', state.lang);
    applyI18n();
  }

  function applyI18n() {
    for (const el of document.querySelectorAll('[data-i18n]')) el.textContent = t(el.dataset.i18n);
    for (const el of document.querySelectorAll('[data-i18n-ph]')) el.placeholder = t(el.dataset.i18nPh);
    document.documentElement.lang = state.lang === 'zh' ? 'zh-CN' : 'en';
    document.title = t('app.title');
    for (const button of document.querySelectorAll('.lang button')) {
      button.classList.toggle('on', button.dataset.lang === state.lang);
    }
    fillSelect($('#quality'), QUALITIES.map((q) => [q, t('opt.quality.' + q)]), state.options.quality);
    fillSelect($('#format'), FORMATS.map((f) => [f, t('opt.fmt.' + f)]), state.options.fmt);
    fillSelect($('#browser'), BROWSERS.map((b) => [b, t('opt.browser.' + b)]), state.options.browser);
    $('#subfolder').placeholder = t('web.subfolder_placeholder');
    for (const el of jobEls.values()) el.last = {};  // 强制用新语言重画
    renderOptions();
    renderEnv();
    renderJobs();
    renderFiles();
  }

  function renderOptions() {
    const audio = state.options.mode === 'audio';
    $('#quality-field').classList.toggle('hidden', audio);
    $('#format-field').classList.toggle('hidden', !audio);
    for (const button of document.querySelectorAll('#mode button')) {
      button.classList.toggle('on', button.dataset.value === state.options.mode);
    }
  }

  function renderEnv() {
    const box = $('#env-note');
    box.textContent = '';
    const status = state.status;
    if (!status) return;
    $('#save-path').textContent = t('web.save_to', {
      dir: status.download_dir + (state.options.subfolder ? '/' + state.options.subfolder : ''),
    });
    const notes = [];
    if (!status.ffmpeg) notes.push(t('env.ffmpeg_missing_long'));
    if (status.platform === 'android' && !status.android_storage_ready) notes.push(t('web.android_storage'));
    if (status.lan_url) notes.push(t('web.lan_note', { url: status.lan_url }));
    for (const text of notes) {
      const p = document.createElement('p');
      p.className = 'hint';
      p.textContent = text;
      box.append(p);
    }
  }

  function setOption(key, value) {
    state.options[key] = value;
    save('options', state.options);
    if (key === 'mode') renderOptions();
    if (key === 'subfolder') renderEnv();
  }

  // ---------- 任务列表 ----------
  const jobEls = new Map();

  function textButton(key, onClick) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'link';
    button.dataset.i18n = key;
    button.textContent = t(key);
    button.addEventListener('click', onClick);
    return button;
  }

  function buildJobEl(job) {
    const el = document.createElement('li');
    el.className = 'job';
    el.innerHTML = '<div class="row"><span class="name"></span><span class="badge"></span></div>'
      + '<div class="track"><div class="bar"></div></div>'
      + '<div class="meta"><span class="detail"></span><span class="tools"></span></div>'
      + '<ul class="files"></ul>';
    el.refs = {
      name: $('.name', el), badge: $('.badge', el), bar: $('.bar', el),
      detail: $('.detail', el), tools: $('.tools', el), files: $('.files', el),
    };
    el.cancel = textButton('act.cancel', () => act('/api/jobs/' + job.id + '/cancel', { method: 'POST' }));
    el.remove = textButton('web.remove', () => act('/api/jobs/' + job.id, { method: 'DELETE' }));
    el.refs.tools.append(el.cancel, el.remove);
    el.last = {};
    return el;
  }

  function appendFile(list, name, note, showLink) {
    const li = document.createElement('li');
    const path = document.createElement('span');
    path.className = 'path';
    path.textContent = note ? name + '  ·  ' + note : name;
    li.append(path);
    if (showLink) {
      const link = document.createElement('a');
      link.className = 'link';
      // <a> 链接带不了请求头，访问码只能写进网址
      link.href = fileUrl(name) + '?download=1' + (state.token ? '&token=' + encodeURIComponent(state.token) : '');
      link.textContent = t('web.save_device');
      if (isStandalone()) {
        // 全屏模式没有地址栏和返回按钮（主要见于 iPhone），在页内触发下载可能只剩一片空白；
        // 交给系统浏览器打开，由它弹出正常的下载界面
        link.target = '_blank';
        link.rel = 'noopener';
      }
      li.append(link);
    }
    list.append(li);
  }

  function updateJobEl(el, job) {
    const refs = el.refs;
    const last = el.last;
    const shown = job.cancelling ? 'cancelling'
      : (job.state === 'running' && job.note ? 'processing' : job.state);
    const name = job.title || job.url;
    if (last.name !== name) {
      refs.name.textContent = name;
      last.name = name;
    }
    if (last.shown !== shown || last.lang !== state.lang) {
      refs.badge.className = 'badge ' + shown;
      refs.badge.textContent = t('state.' + shown);
      last.shown = shown;
      last.lang = state.lang;
    }
    let width = 0;
    let sliding = false;
    if (job.percent != null) width = job.percent.toFixed(1);
    else if (shown === 'running') sliding = true;
    else if (shown === 'done') width = 100;
    refs.bar.style.width = width + '%';
    refs.bar.classList.toggle('indeterminate', sliding);

    const parts = [];
    if (job.state === 'running') {
      if (job.playlist_index && job.n_entries) {
        parts.push(t('progress.index', { i: job.playlist_index, n: job.n_entries }));
      }
      if (job.note) parts.push(t(job.note));
      else if (!job.done_bytes) parts.push(t('progress.resolve'));  // 还没开始传输才是“解析中”
      if (job.done_bytes) {
        parts.push(fmtSize(job.done_bytes) + (job.total_bytes ? ' / ' + fmtSize(job.total_bytes) : ''));
      }
      if (job.speed) parts.push(fmtSize(job.speed) + '/s');
      if (!job.note && job.eta != null) parts.push(t('time.left', { time: fmtTime(job.eta) }));
    } else if (job.state === 'error') {
      parts.push(job.error || '');
    }
    refs.detail.textContent = parts.filter(Boolean).join(' · ');

    const active = isActive(job);
    el.cancel.hidden = !active;
    el.cancel.disabled = !!job.cancelling;
    el.remove.hidden = active;

    const filesKey = job.files.join('\n');
    if (last.files !== filesKey) {
      refs.files.textContent = '';
      for (const file of job.files) appendFile(refs.files, file.split('/').pop(), '', !state.onThisDevice);
      last.files = filesKey;
    }
  }

  function renderJobs() {
    const list = $('#jobs');
    const seen = new Set();
    for (const job of state.jobs) {
      seen.add(job.id);
      let el = jobEls.get(job.id);
      if (!el) {
        el = buildJobEl(job);
        jobEls.set(job.id, el);
        list.insertBefore(el, $('.job', list));  // 新任务排在最上面；已有元素原地更新，不打断进度条动画
      }
      updateJobEl(el, job);
    }
    for (const [id, el] of jobEls) {
      if (!seen.has(id)) {
        el.remove();
        jobEls.delete(id);
      }
    }
    let empty = $('.empty', list);
    if (state.jobs.length === 0) {
      if (!empty) {
        empty = document.createElement('li');
        empty.className = 'empty';
        list.append(empty);
      }
      empty.textContent = t('web.no_tasks');
    } else if (empty) {
      empty.remove();
    }
  }

  function renderFiles() {
    const list = $('#files');
    list.textContent = '';
    if (!state.files.length) {
      const li = document.createElement('li');
      li.className = 'empty';
      li.textContent = t('web.no_files');
      list.append(li);
      return;
    }
    for (const file of state.files) appendFile(list, file.name, fmtSize(file.size), !state.onThisDevice);
  }

  // ---------- 轮询 ----------
  let timer = null;
  let looping = false;
  let wasActive = false;

  async function poll() {
    state.jobs = await api('/api/jobs');
    const active = state.jobs.some(isActive);
    if (wasActive && !active) await loadFiles();  // 刚刚全部结束，刷新文件列表
    wasActive = active;
    renderJobs();
  }

  async function loadFiles() {
    state.files = await api('/api/files');
    renderFiles();
  }

  async function loop() {
    clearTimeout(timer);
    if (looping) return;  // 已有一轮在跑，它结束时自然会安排下一次
    looping = true;
    try {
      await poll();
      if (noticeText === t('web.offline')) showNotice('');
    } catch (err) {
      reportError(err);
    }
    looping = false;
    timer = setTimeout(loop, state.jobs.some(isActive) ? 1000 : 4000);
  }

  async function act(path, init) {
    try {
      await api(path, init);
      await poll();
    } catch (err) {
      reportError(err);
    }
  }

  async function start() {
    const box = $('#urls');
    const options = Object.assign({}, state.options);
    delete options.subfolder;
    try {
      const jobs = await api('/api/jobs', {
        method: 'POST',
        body: JSON.stringify({ urls: box.value, subfolder: state.options.subfolder, options }),
      });
      box.value = '';
      showNotice('');
      toast(t('web.added', { n: jobs.length }));
      wasActive = true;
      loop();
    } catch (err) {
      if (err.code === 'no_urls') showNotice(t('web.need_url'));
      else if (err.code === 'bad_subfolder') showNotice(t('web.bad_subfolder'));
      else reportError(err);
    }
  }

  async function refreshStatus() {
    try {
      state.status = await api('/api/status');
      renderEnv();
      return null;
    } catch (err) {
      state.status = null;
      if (err.code === 'unauthorized') showGate();
      return err.code;
    }
  }

  // ---------- 事件 ----------
  function bindControls() {
    const opts = state.options;
    $('#subfolder').value = opts.subfolder || '';
    $('#playlist').checked = !!opts.playlist;
    fillSelect($('#bitrate'), BITRATES.map((b) => [b, b + ' kbps']), opts.bitrate);

    $('#start').addEventListener('click', start);
    $('#clear').addEventListener('click', () => act('/api/jobs', { method: 'DELETE' }));
    $('#refresh').addEventListener('click', loadFiles);
    $('#urls').addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) start();
    });

    for (const button of document.querySelectorAll('.lang button')) {
      button.addEventListener('click', () => setLang(button.dataset.lang).catch(reportError));
    }
    for (const button of document.querySelectorAll('#mode button')) {
      button.addEventListener('click', () => setOption('mode', button.dataset.value));
    }
    const onSelect = (id, key) => $(id).addEventListener('change', (event) => setOption(key, event.target.value));
    onSelect('#quality', 'quality');
    onSelect('#format', 'fmt');
    onSelect('#bitrate', 'bitrate');
    onSelect('#browser', 'browser');
    $('#subfolder').addEventListener('change', (event) => setOption('subfolder', event.target.value.trim()));
    $('#playlist').addEventListener('change', (event) => setOption('playlist', event.target.checked));

    const paste = $('#paste');
    if (navigator.clipboard && navigator.clipboard.readText) {
      paste.addEventListener('click', async () => {
        const box = $('#urls');
        try {
          const text = (await navigator.clipboard.readText()).trim();
          if (text) box.value = (box.value.trim() ? box.value.trim() + '\n' : '') + text + '\n';
        } catch (err) { /* 浏览器拒绝了读取剪贴板 */ }
        box.focus();
      });
    } else {
      paste.hidden = true;  // 局域网的 http 页面读不了剪贴板，长按输入框粘贴即可
    }

    $('#token-form').addEventListener('submit', async (event) => {
      event.preventDefault();
      state.token = $('#token-input').value.trim();
      save('token', state.token);
      const failure = await refreshStatus();
      if (failure) {
        $('#token-error').hidden = failure !== 'unauthorized';
        if (failure !== 'unauthorized') reportError({ code: failure, message: failure });
        return;
      }
      $('#gate').hidden = true;
      showNotice('');
      await poll().then(loadFiles).catch(reportError);
      loop();
    });

    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) loop();  // 从后台切回来时立刻刷新一次
    });

    if ('serviceWorker' in navigator && window.isSecureContext) {
      navigator.serviceWorker.register('/sw.js').catch(() => { /* 装不成 PWA 也不影响使用 */ });
    }
  }

  async function boot() {
    // 访问码可以写在网址里带进来；记住之后从地址栏抹掉
    const query = new URLSearchParams(location.search);
    if (query.get('token')) {
      state.token = query.get('token');
      save('token', state.token);
      query.delete('token');
      history.replaceState(null, '', location.pathname + (query.toString() ? '?' + query : ''));
    } else {
      state.token = load('token', null);
    }
    state.lang = load('lang', null) || ((navigator.language || '').toLowerCase().startsWith('zh') ? 'zh' : 'en');
    bindControls();
    try {
      await setLang(state.lang);
    } catch (err) {
      document.body.textContent = '连不上下载服务，请确认程序正在运行。 / Can\'t reach the download service. Make sure it is running.';
      return;
    }
    const failure = await refreshStatus();
    if (failure) {
      if (failure !== 'unauthorized') reportError({ code: failure, message: failure });
      return;
    }
    await poll().then(loadFiles).catch(reportError);
    loop();
  }

  boot();
})();
