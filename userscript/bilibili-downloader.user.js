// ==UserScript==
// @name         Bilibili 视频下载（iPhone 可用）
// @name:en      Bilibili Video Downloader (works on iPhone)
// @namespace    https://github.com/FinnFinn1f/media-stream-downloader
// @version      1.1.0
// @description  在 B 站的视频和番剧页面加一个下载按钮：把音视频合并成一个 MP4，或只下载音频。全部在浏览器里完成，不需要电脑或服务器，可在 iPhone 的 Safari 里运行（配合 Userscripts 等脚本扩展）。请只下载你有权保存的内容。
// @description:en Adds a download button to Bilibili video and bangumi pages that muxes video and audio into one MP4, or saves audio only. Everything runs in the browser, so it works in Safari on iPhone with a userscript extension. Only download what you have the right to save.
// @match        https://www.bilibili.com/video/*
// @match        https://www.bilibili.com/bangumi/play/*
// @match        https://m.bilibili.com/video/*
// @run-at       document-idle
// @grant        none
// @noframes
// ==/UserScript==

// 这是 yt-dlp 里专门针对 B 站的那一部分的纯 JavaScript 版本：
// 取播放信息 → 下载分离的音视频流 → 合并成一个 MP4 → 交给浏览器保存。
// 不依赖任何外部库，也不需要 ffmpeg，为的是在没有 Node、内存有限的 iPhone 上也能跑。
// 支持普通视频（/video/BV…）和番剧、影视（/bangumi/play/ep…、ss…）。

(() => {
  'use strict';
  if (window.__biliDownloader) return; // B 站是单页应用，脚本可能被注入多次

  // ---------- 文案 ----------
  const TEXT = {
    zh: {
      button: '下载', noVideo: '这个页面里没有可下载的视频', close: '关闭', part: '分 P', episode: '选集', episodes: '正片', quality: '画质', audio: '音频',
      size: '约 {0}', start: '下载 MP4（合并音画）', audioOnly: '仅音频', single: '单文件 {0}', previewTag: '（试看）',
      singleHint: '单文件会在新标签页打开，点“分享 → 存储到文件”即可保存。它最省内存，但画质最高只有 720P。',
      preview: '当前账号只能看这一集的前 {0} 分钟试看。要下载完整的一集，请在 Safari 里登录有大会员的 B 站账号后刷新页面。',
      loading: '正在获取视频信息…', fetching: '正在下载{0}…', videoStream: '视频流', audioStream: '音频流',
      merging: '正在合并…', done: '已生成 {0}（{1}）', save: '保存…', longPress: '没反应？长按这里 → 下载',
      cancel: '取消', cancelled: '已取消', failed: '失败：{0}', blocked: '请求被 B 站拦截，刷新页面后再试',
      drm: '这一集的视频流加了密，无法下载', needVip: '这一集需要大会员，请先在 Safari 里登录 B 站',
      stalled: '网络中途卡住了，换个地址也没恢复，请稍后再试',
      large: '这个画质大约 {0}，iPhone 可能因为内存不足在最后一步闪退。建议选低一档，或改用单文件方式。仍要继续吗？',
      keepScreen: '下载期间请保持屏幕常亮。',
    },
    en: {
      button: 'Save', noVideo: 'There is no downloadable video on this page', close: 'Close', part: 'Part', episode: 'Episode', episodes: 'Episodes', quality: 'Quality', audio: 'Audio',
      size: '~{0}', start: 'Download MP4 (muxed)', audioOnly: 'Audio only', single: 'Single file {0}', previewTag: ' (preview)',
      singleHint: 'The single file opens in a new tab; use "Share → Save to Files" there. It uses the least memory but tops out at 720p.',
      preview: 'The current account can only watch the first {0} minutes of this episode. To download the whole episode, sign in to Bilibili in Safari with a Premium account and reload.',
      loading: 'Loading video info…', fetching: 'Downloading {0}…', videoStream: 'video', audioStream: 'audio',
      merging: 'Muxing…', done: 'Created {0} ({1})', save: 'Save…', longPress: 'Nothing happened? Long-press here → Download',
      cancel: 'Cancel', cancelled: 'Cancelled', failed: 'Failed: {0}', blocked: 'Blocked by Bilibili. Reload the page and try again',
      drm: 'The streams of this episode are encrypted and cannot be downloaded', needVip: 'This episode needs a Bilibili Premium account. Sign in to Bilibili in Safari first',
      stalled: 'The download stalled and the backup addresses did not respond. Try again later',
      large: 'This quality is about {0}. An iPhone may run out of memory and crash near the end. Pick a lower quality or use the single-file option. Continue anyway?',
      keepScreen: 'Keep the screen on while it downloads.',
    },
  };
  const LANG = String(navigator.language || '').toLowerCase().startsWith('zh') ? 'zh' : 'en';
  const t = (key) => TEXT[LANG][key];
  const fmt = (key, ...args) => args.reduce((text, arg, i) => text.replace('{' + i + '}', arg), t(key));
  const bytes = (n) => (n >= 1048576 ? Math.round(n / 1048576) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB');
  const SIZE_LIMIT = 300 * 1048576; // 超过这个大小先提醒：iPhone 的标签页内存有限

  // ---------- B 站接口 ----------
  // 不带签名的 playurl 接口仍然可用，返回的流和带签名的一样，所以这里不做签名。
  // 在视频页里发请求，浏览器会自动带上登录 cookie 和 Referer，登录后能拿到更高画质。
  // 普通视频的数据在 data 里，番剧（B 站内部叫 pgc）的在 result 里。
  async function request(path, params, field) {
    const res = await fetch('https://api.bilibili.com' + path + '?' + new URLSearchParams(params).toString(), { credentials: 'include' });
    const data = await res.json();
    if (data.code !== 0) {
      const err = new Error(data.code === -412 ? t('blocked') : data.code === -10403 ? t('needVip') : data.message || data.code);
      err.code = data.code;
      throw err;
    }
    return data[field];
  }
  const api = (path, params) => request(path, params, 'data');
  const pgc = (path, params) => request(path, params, 'result');

  // 识别页面地址：普通视频 /video/BV…；番剧 /bangumi/play/ep…（某一集）或 ss…（整部）
  function parseId(href) {
    const path = new URL(href).pathname;
    let match = /\/video\/(BV[0-9A-Za-z]{10}|av\d+)/i.exec(path);
    if (match) {
      const id = match[1];
      return { kind: 'video', key: id, params: /^bv/i.test(id) ? { bvid: id } : { aid: id.slice(2) } };
    }
    if ((match = /\/bangumi\/play\/ep(\d+)/i.exec(path))) return { kind: 'bangumi', key: 'ep' + match[1], epId: Number(match[1]) };
    if ((match = /\/bangumi\/play\/ss(\d+)/i.exec(path))) return { kind: 'bangumi', key: 'ss' + match[1], seasonId: Number(match[1]) };
    return null;
  }

  const CODEC_RANK = { 7: 0, 12: 1, 13: 2 }; // H.264 → HEVC → AV1：前两种 iPhone 都能直接播放
  const CODEC_NAME = { 7: 'H.264', 12: 'HEVC', 13: 'AV1' };
  const AUDIO_RATE = { 30216: '64k', 30232: '132k', 30280: '192k' };
  const QUALITY_NAME = { 6: '240P', 16: '360P', 32: '480P', 64: '720P', 74: '720P60', 80: '1080P', 112: '1080P+', 116: '1080P60', 120: '4K', 127: '8K' };
  const codecRank = (v) => (v.codecid in CODEC_RANK ? CODEC_RANK[v.codecid] : 9);
  const clean = (text) => String(text || '').replace(/[\\/:*?"<>|\u0000-\u001f]/g, ' ').replace(/\s+/g, ' ').trim();

  function splitStreams(dash) {
    // 同一画质可能有多种编码，各留一种最兼容的
    const videos = new Map();
    for (const v of dash.video || []) {
      const cur = videos.get(v.id);
      if (!cur || codecRank(v) < codecRank(cur)) videos.set(v.id, v);
    }
    const audios = new Map();
    for (const a of dash.audio || []) {
      if (!/^mp4a/.test(a.codecs || '')) continue; // 只取 AAC，其他编码 iPhone 未必能播
      if (!audios.has(a.id) || a.bandwidth > audios.get(a.id).bandwidth) audios.set(a.id, a);
    }
    return { videos: [...videos.values()].sort((a, b) => b.id - a.id), audios: [...audios.values()].sort((a, b) => a.id - b.id) };
  }

  const zipDesc = (info) => {
    const desc = {};
    (info.accept_quality || []).forEach((q, i) => { desc[q] = (info.accept_description || [])[i]; });
    return desc;
  };
  // “音画合一”的单文件 MP4，B 站在给低版本网页用
  const singleFile = (play) => {
    const file = play && play.durl && play.durl[0];
    return file ? { url: file.url, quality: play.quality || 0, seconds: (file.length || 0) / 1000 } : null;
  };

  // 普通视频：分离的音视频流，外加一个单文件（取不到也不影响主流程）
  async function videoSources(base, seconds) {
    const [dash, single] = await Promise.all([
      api('/x/player/playurl', { ...base, fnval: 16, fnver: 0, fourk: 1 }),
      api('/x/player/playurl', { ...base, platform: 'html5', high_quality: 1, qn: 127 }).catch(() => null),
    ]);
    return { dash: dash.dash || {}, desc: zipDesc(dash), single: singleFile(single), seconds, preview: false };
  }

  // 番剧：没有大会员时，会员剧集只会返回一小段试看（以单文件形式给出）
  async function bangumiSources(item) {
    const data = await pgc('/pgc/player/web/v2/playurl', { fnval: 12240, ep_id: item.epId });
    const info = data.video_info || {};
    const dash = info.dash || {};
    const preview = (data.play_check || {}).play_detail === 'PLAY_PREVIEW';
    let single = singleFile(info);
    if (!single && (dash.video || []).length) {
      // 能看完整的一集时，再向旧接口要一个单文件（游客只有 360P）
      single = await pgc('/pgc/player/web/playurl', { ep_id: item.epId, cid: item.cid, platform: 'html5', high_quality: 1 }).then(singleFile).catch(() => null);
    }
    return { dash, desc: zipDesc(info), single, seconds: item.seconds || Math.round((info.timelength || 0) / 1000), preview };
  }

  // 番剧页面里挂的 UP 主视频：先查它的 cid 和 bvid，再按普通视频取播放地址
  async function userSources(item) {
    const video = await api('/x/web-interface/view', { aid: item.aid });
    const page = (video.pages || [])[0] || {};
    return videoSources({ ...(video.bvid ? { bvid: video.bvid } : { aid: item.aid }), cid: page.cid }, page.duration || video.duration || 0);
  }

  // 把两种页面的信息统一成：一组条目（普通视频的各个分 P，或番剧的各集）和取播放地址的方法
  async function loadInfo(id) {
    if (id.kind === 'video') {
      const video = await api('/x/web-interface/view', id.params);
      const pages = video.pages || [];
      // playurl 接口只认 bvid，不认 aid
      const key = video.bvid ? { bvid: video.bvid } : id.params;
      return {
        selector: t('part'),
        items: pages.map((p) => ({ cid: p.cid, seconds: p.duration || 0 })),
        entries: pages.map((p, i) => [String(i), pages.length > 1 ? `P${i + 1} ${p.part || ''}`.trim() : '']),
        heading: () => video.title || '',
        fileBase: (i) => clean(video.title) + (pages.length > 1 ? `-P${i + 1}` : ''),
        sources: (item) => videoSources({ ...key, cid: item.cid }, item.seconds || video.duration || 0),
      };
    }
    // 番剧：正片在 episodes 里；花絮、预告、短片等分散在各个 section 里
    const season = await pgc('/pgc/view/web/season', id.epId ? { ep_id: id.epId } : { season_id: id.seasonId });
    const name = season.season_title || season.title || '';
    const items = [];
    const groups = [];
    const seen = new Set();
    const collect = (list, groupLabel) => {
      const entries = [];
      (list || []).forEach((ep) => {
        if (!ep || !ep.id || seen.has(ep.id)) return;
        seen.add(ep.id);
        const number = String(ep.title || '').trim(), subtitle = String(ep.long_title || '').trim();
        const label = `${number} ${subtitle}`.trim() + (ep.badge ? ` · ${ep.badge}` : '');
        entries.push([String(items.length), label]);
        items.push({
          heading: `${name} · ${number} ${subtitle}`.trim(),
          fileBase: `${name} ${/^\d+$/.test(number) ? `第${number}话` : number} ${subtitle}`.trim(),
          epId: ep.id, cid: ep.cid || 0, aid: !ep.cid && ep.aid ? ep.aid : 0, seconds: Math.round((ep.duration || 0) / 1000),
        });
      });
      if (entries.length) groups.push({ label: groupLabel, items: entries });
    };
    collect(season.episodes, t('episodes'));
    (season.section || []).forEach((section) => collect(section.episodes, section.title || ''));
    return {
      selector: t('episode'),
      items,
      entries: groups,
      heading: (i) => items[i].heading,
      fileBase: (i) => clean(items[i].fileBase),
      // 个别分区（比如“UP论道”）放的是 UP 主的普通视频，没有番剧流，按普通视频处理
      sources: (item) => (item.aid ? userSources(item) : bangumiSources(item)),
    };
  }

  // ---------- 下载 ----------
  const STALL_TIMEOUT = 20000; // CDN 偶尔会在中途停住不传；这么久没有新数据就换一个地址
  // 给 promise 加一个“多久没动静就算失败”的限制
  const within = (promise, ms, message) => {
    let timer;
    return Promise.race([promise, new Promise((_, reject) => { timer = setTimeout(() => reject(new Error(message)), ms); })]).finally(() => clearTimeout(timer));
  };

  // 返回按顺序到达的数据块，不拼成一整块，省一倍内存
  async function fetchStream(url, backups, signal, onProgress) {
    let lastError;
    for (const target of [url, ...(backups || [])]) {
      const controller = new AbortController();
      const abort = () => controller.abort();
      if (signal) { signal.addEventListener('abort', abort); if (signal.aborted) abort(); }
      try {
        const res = await within(fetch(target, { credentials: 'omit', referrerPolicy: 'origin', signal: controller.signal }), STALL_TIMEOUT, t('stalled')); // 备用 CDN 会检查 Referer
        if (!res.ok) throw new Error('HTTP ' + res.status);
        const total = Number(res.headers.get('content-length')) || 0;
        const chunks = [];
        let got = 0;
        const reader = res.body.getReader();
        for (;;) {
          const { done, value } = await within(reader.read(), STALL_TIMEOUT, t('stalled'));
          if (done) break;
          chunks.push(value);
          got += value.length;
          onProgress(got, total);
        }
        return chunks;
      } catch (err) {
        if (signal && signal.aborted) throw err; // 用户点了取消
        lastError = err;
        controller.abort(); // 超时或出错：断开这条连接，换下一个地址再试
      } finally {
        if (signal) signal.removeEventListener('abort', abort);
      }
    }
    throw lastError;
  }

  // ---------- 合并：两条单轨道的分段 MP4 → 一条多轨道的分段 MP4 ----------
  // B 站的每条流都是 ftyp + moov + sidx + (moof + mdat) × N。合并时各个盒子原样复制，
  // 只改轨道编号和片段序号，再把各条流的片段按时间先后交错排列。媒体数据不动，所以不用转码。

  const put32 = (buf, pos, value) => {
    buf[pos] = value >>> 24; buf[pos + 1] = (value >>> 16) & 255; buf[pos + 2] = (value >>> 8) & 255; buf[pos + 3] = value & 255;
  };
  const u64 = (buf, pos) => { const v = new DataView(buf.buffer, buf.byteOffset + pos, 8); return v.getUint32(0) * 4294967296 + v.getUint32(4); };
  const put64 = (buf, pos, value) => {
    const v = new DataView(buf.buffer, buf.byteOffset + pos, 8);
    v.setUint32(0, Math.floor(value / 4294967296));
    v.setUint32(4, value % 4294967296);
  };

  // 把一组数据块当成一个连续文件来读
  function reader(chunks) {
    const starts = [];
    let length = 0;
    for (const c of chunks) { starts.push(length); length += c.length; }
    const locate = (pos) => { // 二分找出某个位置落在哪一块
      let lo = 0, hi = starts.length - 1;
      while (lo < hi) {
        const mid = (lo + hi + 1) >> 1;
        if (starts[mid] <= pos) lo = mid; else hi = mid - 1;
      }
      return lo;
    };
    const byte = (pos) => { const i = locate(pos); return chunks[i][pos - starts[i]]; };
    const u32 = (pos) => {
      let i = locate(pos), off = pos - starts[i], value = 0;
      for (let n = 0; n < 4; n++) {
        if (off === chunks[i].length) { i++; off = 0; }
        value = value * 256 + chunks[i][off++];
      }
      return value;
    };
    const pieces = (pos, end) => { // 把 [pos, end) 拆成若干落在单块里的片
      const out = [];
      let i = pos < end ? locate(pos) : 0, off = pos < end ? pos - starts[i] : 0;
      while (pos < end) {
        const n = Math.min(end - pos, chunks[i].length - off);
        out.push(chunks[i].subarray(off, off + n));
        pos += n; i++; off = 0;
      }
      return out;
    };
    const copy = (pos, end) => { // 取出一份连续的副本，用于解析小盒子
      const parts = pieces(pos, end);
      const out = new Uint8Array(end - pos);
      let written = 0;
      for (const p of parts) { out.set(p, written); written += p.length; }
      return out;
    };
    return { length, byte, u32, pieces, copy, type: (pos) => String.fromCharCode(byte(pos + 4), byte(pos + 5), byte(pos + 6), byte(pos + 7)) };
  }

  function boxes(r, from, to) {
    const out = [];
    let pos = from;
    while (pos + 8 <= to) {
      let size = r.u32(pos), header = 8;
      if (size === 1) { size = r.u32(pos + 8) * 4294967296 + r.u32(pos + 12); header = 16; }
      else if (size === 0) size = to - pos;
      if (size < header || pos + size > to) break; // 结构对不上就到此为止
      out.push({ type: r.type(pos), start: pos, body: pos + header, end: pos + size });
      pos += size;
    }
    return out;
  }

  // 读入一条流：取出它的 trak、trex 和所有片段，并把轨道编号改成 newId
  function readTrack(chunks, newId) {
    const r = reader(chunks);
    const top = boxes(r, 0, r.length);
    const moov = top.find((b) => b.type === 'moov');
    if (!moov) throw new Error('moov not found');
    const m = reader([r.copy(moov.start, moov.end)]); // moov 不到 1 KB，复制成连续内存再解析
    const kid = (box, name) => (box ? boxes(m, box.body, box.end).find((b) => b.type === name) : undefined);
    const trak = boxes(m, 8, m.length).find((b) => b.type === 'trak');
    const mvex = boxes(m, 8, m.length).find((b) => b.type === 'mvex');
    const tkhd = kid(trak, 'tkhd');
    const mdhd = kid(kid(trak, 'mdia'), 'mdhd');
    const trex = kid(mvex, 'trex');
    if (!tkhd || !mdhd || !trex) throw new Error('unexpected track layout');
    const trakCopy = m.copy(trak.start, trak.end);
    const trexCopy = m.copy(trex.start, trex.end);
    put32(trakCopy, tkhd.body - trak.start + (m.byte(tkhd.body) ? 20 : 12), newId); // tkhd.track_ID
    put32(trexCopy, 12, newId); // trex.track_ID
    const timescale = m.u32(mdhd.body + (m.byte(mdhd.body) ? 20 : 12));
    const stsd = kid(kid(kid(kid(trak, 'mdia'), 'minf'), 'stbl'), 'stsd');
    const entry = stsd ? m.type(stsd.body + 8) : '';
    if (/^en/.test(entry)) throw new Error(t('drm')); // encv / enca：加密过的流，不处理

    const frags = [];
    top.forEach((b, i) => {
      if (b.type !== 'moof') return;
      const next = top[i + 1];
      const hasData = next && next.type === 'mdat';
      const dataStart = hasData ? next.body : b.end;
      const dataEnd = hasData ? next.end : b.end;
      const head = r.copy(b.start, dataStart); // moof 本身，可能还夹着别的小盒子
      const frag = { time: 0, head, seqPos: -1, basePos: -1, base: 0, src: b.start, data: r.pieces(dataStart, dataEnd) };
      boxes(r, b.body, b.end).forEach((k) => {
        if (k.type === 'mfhd') frag.seqPos = k.body + 4 - b.start;
        else if (k.type === 'traf') {
          boxes(r, k.body, k.end).forEach((f) => {
            if (f.type === 'tfhd') {
              const flags = r.u32(f.body) & 0xffffff;
              put32(head, f.body + 4 - b.start, newId); // tfhd.track_ID
              if (flags & 1) { frag.basePos = f.body + 8 - b.start; frag.base = u64(head, frag.basePos); } // 绝对位置，搬家后要重算
            } else if (f.type === 'tfdt') {
              frag.time = r.byte(f.body) ? r.u32(f.body + 4) * 4294967296 + r.u32(f.body + 8) : r.u32(f.body + 4);
            }
          });
        }
      });
      frag.time /= timescale;
      frags.push(frag);
    });
    return { trak: trakCopy, trex: trexCopy, frags, entry, isVideo: entry !== 'mp4a' };
  }

  const concat = (list) => {
    const out = new Uint8Array(list.reduce((sum, a) => sum + a.length, 0));
    let written = 0;
    for (const a of list) { out.set(a, written); written += a.length; }
    return out;
  };
  const fourcc = (text) => Uint8Array.from(text, (c) => c.charCodeAt(0));
  const words = (...values) => { const out = new Uint8Array(values.length * 4); values.forEach((v, i) => put32(out, i * 4, v)); return out; };
  const box = (type, payload) => { const out = new Uint8Array(8 + payload.length); put32(out, 0, out.length); out.set(fourcc(type), 4); out.set(payload, 8); return out; };

  function fileHeader(tracks) {
    const video = tracks.find((x) => x.isVideo);
    const brands = video ? ['isom', 'iso2', video.entry === 'avc1' ? 'avc1' : /^(hev1|hvc1)$/.test(video.entry) ? 'hvc1' : 'mp41', 'mp41']
      : ['M4A ', 'M4A ', 'mp42', 'isom'];
    return box('ftyp', concat([fourcc(brands[0]), words(0x200), ...brands.slice(1).map(fourcc)]));
  }

  function movieHeader(tracks, seconds) {
    const ms = Math.max(0, Math.round((seconds || 0) * 1000));
    const mvhd = new Uint8Array(100); // version 0
    const v = new DataView(mvhd.buffer);
    v.setUint32(12, 1000); // timescale
    v.setUint32(16, ms);
    v.setUint32(20, 0x10000); // rate 1.0
    v.setUint16(24, 0x100); // volume 1.0
    v.setUint32(36, 0x10000); v.setUint32(52, 0x10000); v.setUint32(68, 0x40000000); // 单位矩阵
    v.setUint32(96, 3); // next_track_ID
    return box('moov', concat([box('mvhd', mvhd), ...tracks.map((x) => x.trak),
      box('mvex', concat([box('mehd', words(0, ms)), ...tracks.map((x) => x.trex)]))]));
  }

  function mux(tracks, seconds) {
    const frags = [];
    tracks.forEach((track, ti) => track.frags.forEach((f, fi) => frags.push({ f, ti, fi })));
    frags.sort((a, b) => a.f.time - b.f.time || a.ti - b.ti || a.fi - b.fi);
    const parts = [fileHeader(tracks), movieHeader(tracks, seconds)];
    let pos = parts[0].length + parts[1].length;
    frags.forEach((e, i) => {
      const f = e.f;
      if (f.seqPos >= 0) put32(f.head, f.seqPos, i + 1); // 片段序号在整份文件里唯一且递增
      if (f.basePos >= 0) put64(f.head, f.basePos, f.base - f.src + pos);
      parts.push(f.head);
      let added = f.head.length;
      for (const p of f.data) { parts.push(p); added += p.length; }
      pos += added;
    });
    return new Blob(parts, { type: tracks.some((x) => x.isVideo) ? 'video/mp4' : 'audio/mp4' });
  }

  // ---------- 界面 ----------
  const CSS = {
    fab: 'box-sizing:border-box;position:fixed;right:14px;bottom:calc(14px + env(safe-area-inset-bottom));width:54px;height:54px;border:0;border-radius:50%;background:#fb7299;color:#fff;'
      + 'font:600 15px/54px -apple-system,system-ui,"PingFang SC","Microsoft YaHei",sans-serif;text-align:center;box-shadow:0 4px 14px rgba(0,0,0,.3);cursor:pointer;',
    panel: 'position:fixed;left:50%;bottom:0;transform:translateX(-50%);width:440px;max-width:100%;max-height:86vh;overflow:auto;box-sizing:border-box;'
      + 'background:#fff;color:#18191c;border-radius:16px 16px 0 0;box-shadow:0 -8px 32px rgba(0,0,0,.28);'
      + 'padding:14px 16px calc(18px + env(safe-area-inset-bottom));font:15px/1.5 -apple-system,system-ui,"PingFang SC","Microsoft YaHei",sans-serif;',
    head: 'display:flex;align-items:flex-start;gap:10px;',
    title: 'flex:1;min-width:0;font-weight:600;word-break:break-all;max-height:3.1em;overflow:hidden;',
    close: 'box-sizing:border-box;flex:none;width:38px;height:38px;border:0;border-radius:50%;background:#f1f2f3;color:#61666d;font:22px/38px sans-serif;cursor:pointer;',
    row: 'display:flex;gap:10px;align-items:center;margin-top:12px;',
    label: 'flex:none;width:3.2em;color:#61666d;',
    select: 'box-sizing:border-box;flex:1;min-width:0;min-height:40px;padding:8px 10px;font:inherit;color:inherit;background:#f1f2f3;border:1px solid #e3e5e7;border-radius:8px;'
      + '-webkit-appearance:none;appearance:none;',
    primary: 'box-sizing:border-box;display:block;width:100%;min-height:46px;margin-top:14px;border:0;border-radius:10px;background:#fb7299;color:#fff;'
      + 'font:inherit;font-weight:600;cursor:pointer;',
    secondary: 'box-sizing:border-box;flex:1;min-width:0;min-height:44px;display:inline-flex;align-items:center;justify-content:center;text-align:center;padding:8px 6px;white-space:nowrap;'
      + 'border:1px solid #e3e5e7;border-radius:10px;background:#fff;color:#18191c;font:inherit;text-decoration:none;cursor:pointer;',
    hint: 'margin:10px 0 0;font-size:12px;color:#9499a0;',
    notice: 'margin:10px 0 0;padding:8px 10px;border-radius:8px;background:#fff1f4;color:#c9375c;font-size:13px;',
    status: 'display:flex;gap:12px;align-items:center;margin-top:12px;font-size:14px;color:#61666d;',
    statusText: 'flex:1;min-width:0;word-break:break-all;',
    cancel: 'box-sizing:border-box;flex:none;min-height:40px;padding:6px 12px;border:1px solid #e3e5e7;border-radius:8px;background:#fff;color:#61666d;font:inherit;cursor:pointer;',
    track: 'height:6px;margin-top:8px;border-radius:3px;background:#e3e5e7;overflow:hidden;',
    bar: 'height:100%;width:0;background:#fb7299;transition:width .2s;',
    link: 'display:block;margin-top:4px;padding:8px 0;text-align:center;color:#008ac5;font-size:14px;',
  };
  const element = (tag, css, text) => {
    const el = document.createElement(tag);
    el.style.cssText = css;
    if (text != null) el.textContent = text;
    return el;
  };
  const show = (el, visible) => { el.hidden = !visible; };
  // entries 是 [值, 文字] 的列表，或者 { label, items: [[值, 文字], …] } 的分组
  const fill = (select, entries) => {
    select.textContent = '';
    for (const entry of entries) {
      if (Array.isArray(entry)) { select.append(new Option(entry[1], entry[0])); continue; }
      const group = document.createElement('optgroup');
      group.label = entry.label;
      entry.items.forEach(([value, text]) => group.append(new Option(text, value)));
      select.append(group);
    }
  };

  // 界面放在 Shadow DOM 里，B 站自己的样式影响不到它
  const host = document.createElement('div');
  host.style.cssText = 'position:fixed;top:0;left:0;width:0;height:0;z-index:2147483647;';
  const root = host.attachShadow({ mode: 'open' });
  // 这些控件带着行内的 display 样式，会盖掉 hidden 属性自带的 display:none，所以在这里补一条规则
  const style = document.createElement('style');
  style.textContent = '[hidden]{display:none !important}';
  root.append(style);
  const fab = element('button', CSS.fab, t('button'));
  const panel = element('div', CSS.panel);
  const titleEl = element('div', CSS.title);
  const closeBtn = element('button', CSS.close, '×');
  const head = element('div', CSS.head);
  head.append(titleEl, closeBtn);
  const partSelect = element('select', CSS.select);
  const qualitySelect = element('select', CSS.select);
  const audioSelect = element('select', CSS.select);
  const row = (labelText, control) => { const r = element('div', CSS.row); r.append(element('span', CSS.label, labelText), control); return r; };
  const partLabel = element('span', CSS.label, t('part'));
  const partRow = element('div', CSS.row);
  partRow.append(partLabel, partSelect);
  const qualityRow = row(t('quality'), qualitySelect);
  const audioRow = row(t('audio'), audioSelect);
  const startBtn = element('button', CSS.primary, t('start'));
  const audioOnlyBtn = element('button', CSS.secondary, t('audioOnly'));
  const singleLink = element('a', CSS.secondary);
  singleLink.target = '_blank';
  singleLink.rel = 'noopener';
  const tools = element('div', CSS.row);
  tools.append(audioOnlyBtn, singleLink);
  const hint = element('p', CSS.hint, t('singleHint'));
  const notice = element('p', CSS.notice);
  const statusText = element('span', CSS.statusText);
  const cancelBtn = element('button', CSS.cancel, t('cancel'));
  const status = element('div', CSS.status);
  status.append(statusText, cancelBtn);
  const bar = element('div', CSS.bar);
  const progressTrack = element('div', CSS.track);
  progressTrack.append(bar);
  const saveBtn = element('button', CSS.primary, t('save'));
  const longPress = element('a', CSS.link, t('longPress'));
  panel.append(head, partRow, qualityRow, audioRow, startBtn, tools, hint, notice, status, progressTrack, saveBtn, longPress);
  root.append(fab, panel);
  show(panel, false);

  const state = { id: null, info: null, part: 0, options: null, seconds: 0, job: null, ticket: 0, url: null };
  const idle = () => { statusText.textContent = t('keepScreen'); show(cancelBtn, false); show(progressTrack, false); [startBtn, audioOnlyBtn].forEach((b) => { b.disabled = false; }); };
  const busy = (text) => {
    statusText.textContent = text;
    show(cancelBtn, true);
    show(progressTrack, true);
    bar.style.width = '0';
    [startBtn, audioOnlyBtn].forEach((b) => { b.disabled = true; });
  };
  const failed = (err) => { show(cancelBtn, false); show(progressTrack, false); statusText.textContent = fmt('failed', err.message || err); };

  function resetResult() {
    if (state.url) URL.revokeObjectURL(state.url);
    state.url = null;
    show(saveBtn, false);
    show(longPress, false);
  }

  async function loadOptions() {
    const ticket = ++state.ticket;
    const item = state.info.items[state.part];
    state.options = null;
    busy(t('loading'));
    show(startBtn, false);
    show(audioOnlyBtn, false);
    show(singleLink, false);
    show(qualityRow, false);
    show(audioRow, false);
    show(hint, false);
    show(notice, false);
    try {
      const sources = await state.info.sources(item);
      if (ticket !== state.ticket) return; // 用户已经切到了别的分 P / 别的集
      state.options = splitStreams(sources.dash);
      state.seconds = sources.seconds || 0;
      const streamSize = (s) => bytes(s.size || (s.bandwidth * state.seconds) / 8);
      fill(qualitySelect, state.options.videos.map((v) => [
        String(v.id),
        `${sources.desc[v.id] || v.height + 'P'} · ${CODEC_NAME[v.codecid] || ''} · ${fmt('size', streamSize(v))}`,
      ]));
      fill(audioSelect, state.options.audios.map((a) => [String(a.id), `AAC ${AUDIO_RATE[a.id] || Math.round(a.bandwidth / 1000) + 'k'}`]));
      show(qualityRow, state.options.videos.length > 0);
      show(audioRow, state.options.audios.length > 0);
      // 默认选 132k：手机上够用，体积也小
      const preferred = state.options.audios.find((a) => a.id === 30232) || state.options.audios[state.options.audios.length - 1];
      if (preferred) audioSelect.value = String(preferred.id);
      const hasDash = state.options.videos.length > 0 && state.options.audios.length > 0;
      // 试看片段只给单文件，不提供合并（它只有几分钟）
      show(startBtn, hasDash && !sources.preview);
      show(audioOnlyBtn, state.options.audios.length > 0 && !sources.preview);
      show(singleLink, !!sources.single);
      show(hint, !!sources.single && !sources.preview);
      if (sources.single) {
        const name = QUALITY_NAME[sources.single.quality] || sources.single.quality;
        singleLink.href = sources.single.url;
        singleLink.textContent = sources.preview ? fmt('single', name) + t('previewTag') : fmt('single', name);
      }
      if (sources.preview) notice.textContent = fmt('preview', Math.max(1, Math.round((sources.single ? sources.single.seconds : 0) / 60)));
      show(notice, sources.preview);
      idle();
    } catch (err) {
      if (ticket !== state.ticket) return;
      failed(err);
    }
  }

  async function open() {
    show(panel, true);
    show(fab, false);
    resetResult();
    try {
      const id = parseId(location.href);
      if (!id) throw new Error(t('noVideo'));
      if (!state.id || state.id.key !== id.key) {
        state.id = id;
        state.info = await loadInfo(id);
      }
      const info = state.info;
      if (!info.items.length) throw new Error(t('noVideo'));
      // 番剧按地址里的 ep 定位到当前集；其余按 ?p= 的序号（从 1 开始）
      const wanted = Number(new URLSearchParams(location.search).get('p')) || 1;
      const current = id.epId ? info.items.findIndex((item) => item.epId === id.epId) : -1;
      state.part = Math.min(Math.max(current >= 0 ? current : wanted - 1, 0), info.items.length - 1);
      partLabel.textContent = info.selector;
      titleEl.textContent = info.heading(state.part);
      fill(partSelect, info.entries);
      show(partRow, info.items.length > 1);
      partSelect.value = String(state.part);
      await loadOptions();
    } catch (err) {
      failed(err);
    }
  }

  function fileName(audioOnly, video) {
    const base = state.info.fileBase(state.part).slice(0, 80);
    return audioOnly ? `${base}.m4a` : `${base}-${video.height}p.mp4`;
  }

  function saveLink(url, name) {
    const a = document.createElement('a');
    a.href = url;
    a.download = name;
    a.rel = 'noopener';
    a.style.display = 'none';
    document.body.appendChild(a);
    a.click();
    a.remove();
  }

  function finish(blob, name) {
    const url = URL.createObjectURL(blob);
    state.url = url;
    state.job = null;
    const file = new File([blob], name, { type: blob.type });
    saveBtn.onclick = async () => {
      // iPhone 上最好用的保存方式：系统分享面板，可以直接“存储视频”或“存储到文件”
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        try {
          await navigator.share({ files: [file], title: name });
          return;
        } catch (err) {
          if (err.name === 'AbortError') return; // 用户自己关掉了分享面板
        }
      }
      saveLink(url, name);
    };
    longPress.href = url;
    longPress.download = name;
    show(cancelBtn, false);
    show(progressTrack, false);
    [startBtn, audioOnlyBtn].forEach((b) => { b.disabled = false; });
    statusText.textContent = fmt('done', name, bytes(blob.size));
    show(saveBtn, true);
    show(longPress, true);
    saveLink(url, name); // 自动尝试一次；被浏览器拦下也不影响用上面的按钮
  }

  async function startMux(audioOnly) {
    const options = state.options;
    if (!options) return null;
    const video = options.videos.find((v) => String(v.id) === qualitySelect.value);
    const audio = options.audios.find((a) => String(a.id) === audioSelect.value);
    if (!audio || (!video && !audioOnly)) return null;
    const sizeOf = (s) => s.size || (s.bandwidth * state.seconds) / 8;
    const estimate = audioOnly ? sizeOf(audio) : sizeOf(video) + sizeOf(audio);
    if (estimate > SIZE_LIMIT && !window.confirm(fmt('large', bytes(estimate)))) return null;

    const job = { controller: new AbortController() };
    state.job = job;
    resetResult();
    const report = (label) => (got, total) => {
      statusText.textContent = fmt('fetching', label) + (total ? ` ${bytes(got)} / ${bytes(total)}` : ` ${bytes(got)}`);
      if (total) bar.style.width = Math.min(100, got * 100 / total).toFixed(1) + '%';
    };
    try {
      const tracks = [];
      if (!audioOnly) {
        busy(fmt('fetching', t('videoStream')));
        tracks.push(readTrack(await fetchStream(video.base_url, video.backup_url, job.controller.signal, report(t('videoStream'))), 1));
      }
      busy(fmt('fetching', t('audioStream')));
      tracks.push(readTrack(await fetchStream(audio.base_url, audio.backup_url, job.controller.signal, report(t('audioStream'))), audioOnly ? 1 : 2));
      if (state.job !== job) return null;
      busy(t('merging'));
      await new Promise((resolve) => setTimeout(resolve, 50)); // 让界面先画出“正在合并”
      const blob = mux(tracks, state.seconds);
      if (state.job !== job) return null;
      finish(blob, fileName(audioOnly, video));
      return blob;
    } catch (err) {
      if (state.job !== job) return null;
      if (err.name === 'AbortError') {
        idle();
        statusText.textContent = t('cancelled');
      } else {
        failed(err);
      }
      return null;
    }
  }

  fab.addEventListener('click', open);
  closeBtn.addEventListener('click', () => { show(panel, false); show(fab, true); });
  partSelect.addEventListener('change', () => {
    state.part = Number(partSelect.value);
    titleEl.textContent = state.info.heading(state.part);
    loadOptions();
  });
  startBtn.addEventListener('click', () => startMux(false));
  audioOnlyBtn.addEventListener('click', () => startMux(true));
  cancelBtn.addEventListener('click', () => {
    const job = state.job;
    if (!job) return;
    state.job = null; // 之后的“已中止”错误会被 startMux 当成过期任务忽略，所以界面在这里复原
    job.controller.abort();
    idle();
    statusText.textContent = t('cancelled');
  });
  document.body.appendChild(host);

  // 留给调试和自动化测试用的入口
  window.__biliDownloader = { version: '1.1.0', api, pgc, parseId, loadInfo, fetchStream, readTrack, mux, open, startMux, state,
    ui: { fab, panel, qualitySelect, audioSelect, partSelect, startBtn, audioOnlyBtn, singleLink, notice, statusText, saveBtn, longPress } };
})();
