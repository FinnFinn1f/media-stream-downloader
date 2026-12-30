# 流媒体下载器 · Media Downloader

**[中文](#中文)** | **[English](#english)**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

输入网址即可下载视频或音频，基于 [yt-dlp](https://github.com/yt-dlp/yt-dlp)，支持 YouTube、Bilibili、Twitter/X、Vimeo 等 1000+ 网站。提供桌面版和网页版两种界面，中英文双语；网页版可以在安卓（Termux）上运行。另附一个能在 iPhone 的 Safari 里直接运行的 B 站下载用户脚本。

Paste a link and download video or audio. Powered by [yt-dlp](https://github.com/yt-dlp/yt-dlp), it works with YouTube, Bilibili, X, Vimeo and 1000+ more sites. It comes as a desktop app and a mobile-friendly web app, in Chinese and English, and the web app runs on Android through Termux. A companion userscript downloads Bilibili videos right inside Safari on an iPhone.

---

## 中文

### 两种界面

| | 桌面版 | 网页版 |
|---|---|---|
| 适用于 | Windows / macOS / Linux 电脑 | 电脑浏览器、手机浏览器、安卓 Termux |
| 启动 | 双击 `start-gui.bat`（Windows），或 `python media_downloader.py` | 双击 `start-web.bat`（Windows），或 `python downloader/server.py --open` |
| 特点 | 原生窗口，带日志 | 手机优先的布局，可“添加到主屏幕”；局域网内可用手机遥控电脑 |

### 功能

- **视频**：四档画质可选，保存为 MP4，优先使用兼容性最好的 H.264 编码
- **音频**：MP3 / M4A / OPUS / FLAC / WAV，可选码率
- 一次粘贴多个链接，也可以直接粘贴一段带链接的文字
- 支持播放列表和多 P 视频，按 `列表名/001 - 标题.mp4` 存放
- 可借用浏览器里已登录的账号，下载需要登录或高清的内容
- 已下载过的文件不会重复下载

### 桌面版

需要 Python 3.8 或更新版本。

- **Windows**：双击 `start-gui.bat`，第一次运行会自动安装依赖。
- **其他系统**：

  ```
  pip install -r requirements.txt
  python media_downloader.py
  ```

界面语言默认跟随系统，也可以在右上角切换。

### 网页版（电脑）

- Windows 下双击 `start-web.bat`，或者运行 `python downloader/server.py --open`，浏览器会自动打开。
- **用手机遥控电脑**：运行

  ```
  python downloader/server.py --open --lan
  ```

  然后在同一 Wi-Fi 下的手机浏览器里打开命令行窗口显示的“局域网访问”地址。出于安全考虑会自动生成一个访问码，地址里已经带上。文件下载到电脑上，在手机页面里点“存到本机”即可取回。

### iPhone：用户脚本（不需要电脑）

想在 iPhone 上直接下载、不借助电脑，可以用配套的[用户脚本](userscript/bilibili-downloader.user.js)。它是 yt-dlp 里针对 B 站的那一部分的 JavaScript 版本，运行在 Safari 的 B 站页面里：没有服务器，也不是 App。支持 B 站的普通视频（`/video/BV…`）和番剧、影视（`/bangumi/play/ep…`、`ss…`），不支持课程。

**安装**

1. 在 App Store 安装 **Userscripts**（免费、开源）；其他支持用户脚本的 Safari 扩展也可以。
2. 在 iPhone 的“设置” → Safari → “扩展”里打开 Userscripts，并允许它访问 `bilibili.com`。
3. 给 Userscripts 指定一个存放脚本的目录（iCloud 云盘或“我的 iPhone”都行）。
4. 在该目录中新建文件 `bilibili-downloader.user.js`，把仓库里这个文件的内容完整粘贴进去。
5. 用 Safari 打开任意 B 站视频页或番剧页，右下角会出现粉色的“下载”按钮。

**三种下载方式**

| 方式 | 画质 | 说明 |
|---|---|---|
| 单文件 | 最高 720P | 在新标签页打开 B 站自带的 MP4，点“分享 → 存储到文件”保存。几乎不占内存，最稳妥 |
| 下载 MP4（合并音画） | 登录后 1080P 及以上 | 把视频流和音频流下载后合并成一个文件，不转码。全程在内存里进行，视频越大越容易让 Safari 闪退；超过约 300 MB 会先提醒 |
| 仅音频 | AAC | 保存为 m4a |

合并完成后点“保存…”，在系统分享面板里选“存储视频”（存进“照片”App）或“存储到文件”。如果没有弹出分享面板，长按下方的链接选“下载”。

**使用提示**

- 未登录时只有 360P 和 480P；在 Safari 里登录 B 站后可以选 1080P 及以上。
- 下载期间保持屏幕常亮、不要切换 App，否则 iOS 会暂停页面。
- 多 P 视频可以在面板里切换分 P。
- 番剧页面可以在面板里切换剧集，花絮、预告等按分区列出；文件名形如 `凡人修仙传 第1话 标题-480p.mp4`。
- 番剧的会员剧集：没有大会员时 B 站只给几分钟的试看片段，面板会提示并只提供试看的单文件；登录有大会员的账号后就能下载完整的一集。
- 电脑上同一个脚本也可以装进 Tampermonkey、Violentmonkey 等脚本扩展。

**已知限制**

- 脚本只在桌面版 Chrome 的 B 站页面上做过端到端测试，**没有在真机 iPhone 上验证过**。遇到问题欢迎提 issue。

### iPhone / iPad（遥控电脑）

桌面版和网页版无法在 iPhone 上运行，但可以用 iPhone 遥控电脑，并把文件存回手机：

1. 在电脑上运行 `python downloader/server.py --lan`。Windows 弹出防火墙提示时请选择**允许**，否则手机连不上。
2. 让 iPhone 连上和电脑同一个 Wi-Fi，用 **Safari** 打开命令行里显示的“局域网访问”地址（已经带着访问码）。地址很长，可以用微信、QQ 之类发到手机上再点开。
3. 点“存到本机”，文件会保存到“文件”App 的“下载”文件夹。想把视频存进“照片”App：在“文件”里长按这个视频 → 分享 → “存储视频”。
4. 想像 App 一样全屏使用：在 Safari 里点“分享” → “添加到主屏幕”。如果打开后再次要求输入访问码，重新输入一次即可。

电脑不方便一直开着时，也可以用一台安卓手机（Termux）运行 `media-downloader --lan` 来充当下载主机。

### 安卓（Termux）

桌面版的界面技术无法在安卓上运行，所以安卓使用的是网页版，由 Termux 提供运行环境。这也是在安卓上运行 yt-dlp 的通行做法。

1. 安装 [Termux](https://github.com/termux/termux-app#installation)（从 F-Droid 或 GitHub Releases 下载；应用商店里的旧版本已停止维护）。
2. 打开 Termux，粘贴下面这一行并回车：

   ```
   pkg install -y wget && bash <(wget -qO- https://raw.githubusercontent.com/FinnFinn1f/media-stream-downloader/main/termux-setup.sh)
   ```

   脚本会安装 Python、ffmpeg、yt-dlp 和本程序，并请求存储权限。同意之后，下载的文件会直接出现在手机的“下载”目录里。
3. 以后每次使用，在 Termux 里输入：

   ```
   media-downloader
   ```

   浏览器会自动打开。在浏览器菜单里选择“添加到主屏幕”，就能像 App 一样全屏使用。
4. 想让同一 Wi-Fi 里的其他手机、电脑也能使用：`media-downloader --lan`。

小提示：

- 下载大文件时让 Termux 保持在后台运行，并在 Termux 的常驻通知上点 **Acquire wake-lock**，避免被系统休眠。
- 下载依赖很慢时，先运行 `termux-change-repo` 换一个离你近的软件源。
- 文件默认保存在 `~/storage/downloads/MediaDownloader`；没有授予存储权限时保存在 `~/downloads`，页面顶部会给出提示。

### 使用方法

1. 把网址粘贴进输入框，**每行一个**。
2. 选择要下载**视频**还是**音频**，以及画质或格式。
3. 点**开始下载**。

“登录信息”选项使用的是**运行程序的那台设备**上浏览器里的账号，读取时请先关闭对应的浏览器。

### 常见问题

**提示失败**

- 日志或任务里出现 `login required`、`members-only`，或者只能下到低画质：把“登录信息”改成你登录了该网站的浏览器再试。
- 有些网站（如 YouTube）需要能访问它的网络环境。
- 受 DRM 加密保护的内容（各平台的付费、会员专享影剧）无法下载。
- 网站改版后旧版 yt-dlp 会失效，运行 `pip install -U yt-dlp` 更新即可。

**提示找不到可用的 ffmpeg**

提取音频和高清视频的合并需要 ffmpeg 4.0 及以上。Windows 上运行 `pip install imageio-ffmpeg`（启动脚本默认已安装），Termux 里运行 `pkg install ffmpeg`。

**Windows 弹出防火墙提示**

使用 `--lan` 时系统可能询问是否允许 Python 访问网络。勾选“专用网络”并允许即可；只在本机使用则可以直接取消。

### 说明

请只下载你有权保存的内容，并遵守相应网站的服务条款。

### 许可证

本项目基于 [MIT License](LICENSE) 开源，可自由使用、修改和分发。

---

## English

### Two interfaces

| | Desktop app | Web app |
|---|---|---|
| Runs on | Windows / macOS / Linux computers | Any computer or phone browser; Android through Termux |
| Start | Double-click `start-gui.bat` (Windows), or `python media_downloader.py` | Double-click `start-web.bat` (Windows), or `python downloader/server.py --open` |
| Highlights | Native window with a log | Mobile-first layout that can be added to the home screen; control a computer from your phone over the LAN |

### Features

- **Video**: four quality levels, saved as MP4, preferring H.264 for the best player compatibility
- **Audio**: MP3 / M4A / OPUS / FLAC / WAV with a selectable bitrate
- Paste several links at once, or a block of text that contains links
- Playlists and multi-part videos, stored as `Playlist/001 - Title.mp4`
- Optional use of a browser's signed-in session for members-only or HD content
- Files you already downloaded are skipped

### Desktop app

Requires Python 3.8 or newer.

- **Windows**: double-click `start-gui.bat`. Dependencies are installed automatically on the first run.
- **Other systems**:

  ```
  pip install -r requirements.txt
  python media_downloader.py
  ```

The interface language follows your system by default; switch it in the top-right corner.

### Web app (computer)

- On Windows double-click `start-web.bat`, or run `python downloader/server.py --open`; your browser opens automatically.
- **Control a computer from your phone**: run

  ```
  python downloader/server.py --open --lan
  ```

  then open the "LAN" address printed in the terminal from a phone on the same Wi-Fi. An access code is generated automatically and is already part of the address. Files land on the computer; tap "Save to this device" to copy one to your phone.

### iPhone: userscript (no computer needed)

To download on the iPhone itself without a computer, use the companion [userscript](userscript/bilibili-downloader.user.js). It is the Bilibili part of yt-dlp rewritten in JavaScript and runs inside the Bilibili page in Safari: no server and no app. It supports regular Bilibili videos (`/video/BV…`) and bangumi / shows (`/bangumi/play/ep…`, `ss…`), not courses.

**Install**

1. Install **Userscripts** from the App Store (free and open source); any other Safari extension that runs userscripts also works.
2. In iPhone Settings → Safari → Extensions, turn on Userscripts and allow it on `bilibili.com`.
3. Pick a folder for Userscripts to keep its scripts in (iCloud Drive or On My iPhone both work).
4. In that folder create a file named `bilibili-downloader.user.js` and paste in the whole contents of that file from this repository.
5. Open any Bilibili video or bangumi page in Safari; a pink "下载" (Download) button appears in the bottom-right corner.

**Three ways to download**

| Way | Quality | Notes |
|---|---|---|
| 单文件 (single file) | up to 720p | Opens Bilibili's own MP4 in a new tab; use "Share → Save to Files". Uses almost no memory, the most reliable option |
| 下载 MP4 (muxed) | 1080p and above when signed in | Downloads the video and audio streams and joins them into one file without re-encoding. Everything is held in memory, so long videos may crash Safari; you are warned above roughly 300 MB |
| 仅音频 (audio only) | AAC | Saved as m4a |

After muxing, tap "保存…" (Save) and pick "Save Video" (to Photos) or "Save to Files" in the share sheet. If no share sheet appears, long-press the link below and choose Download.

**Tips**

- Signed out you get 360p and 480p only; sign in to Bilibili in Safari for 1080p and above.
- Keep the screen on and stay in the page while it downloads, or iOS suspends it.
- Multi-part videos can be switched inside the panel.
- On bangumi pages the panel lists every episode, with trailers and extras grouped by section; files are named like `标题 第1话 Episode title-480p.mp4`.
- Premium episodes of bangumi: without a Premium account Bilibili only serves a few minutes of preview. The panel says so and offers only that preview as a single file; sign in with a Premium account to download the whole episode.
- On a computer the same script also works in Tampermonkey, Violentmonkey and similar extensions.

**Known limits**

- It was tested end to end on the desktop Chrome version of the Bilibili page only, **not on a real iPhone**. Please open an issue if something goes wrong.

### iPhone / iPad (remote control)

The desktop and web apps cannot run on an iPhone, but the iPhone can control a computer and save files back to the phone:

1. On the computer run `python downloader/server.py --lan`. If Windows shows a firewall prompt, choose **Allow**, otherwise the phone cannot connect.
2. Connect the iPhone to the same Wi-Fi and open the "LAN" address printed in the terminal (it already contains the access code) in **Safari**. The address is long; send it to the phone in a chat app and tap it there.
3. Tap "Save to this device"; the file goes to the Downloads folder in the Files app. To put a video into Photos: in Files, long-press the video → Share → "Save Video".
4. For a full-screen, app-like experience: in Safari tap Share → "Add to Home Screen". If it asks for the access code again when opened, enter it once more.

When the computer can't stay on, an Android phone running `media-downloader --lan` in Termux can act as the download host instead.

### Android (Termux)

The desktop interface technology does not run on Android, so Android uses the web app with Termux providing the runtime. This is the standard way to run yt-dlp on Android.

1. Install [Termux](https://github.com/termux/termux-app#installation) (from F-Droid or GitHub Releases; the old Play Store version is no longer maintained).
2. Open Termux, paste this line and press Enter:

   ```
   pkg install -y wget && bash <(wget -qO- https://raw.githubusercontent.com/FinnFinn1f/media-stream-downloader/main/termux-setup.sh)
   ```

   The script installs Python, ffmpeg, yt-dlp and this app, then asks for storage permission. Once granted, downloads go straight to your phone's Downloads folder.
3. From then on, start it in Termux with:

   ```
   media-downloader
   ```

   Your browser opens automatically. Use the browser menu's "Add to Home screen" to run it full-screen like an app.
4. To let other phones and computers on the same Wi-Fi use it too: `media-downloader --lan`.

Tips:

- For long downloads, keep Termux alive and tap **Acquire wake-lock** on its persistent notification so the system doesn't put it to sleep.
- If package downloads are slow, run `termux-change-repo` and pick a mirror closer to you.
- Files are saved to `~/storage/downloads/MediaDownloader`, or to `~/downloads` when storage permission has not been granted (the page shows a hint).

### How to use

1. Paste links into the box, **one per line**.
2. Choose **Video** or **Audio**, plus the quality or format.
3. Tap **Start download**.

The "Sign-in" option uses an account signed in to a browser **on the device running the app**; close that browser first so its cookies can be read.

### Troubleshooting

**A task fails**

- The log says `login required` or `members-only`, or you only get low quality: set "Sign-in" to a browser where you are signed in to that site.
- Some sites (such as YouTube) need network access to them.
- DRM-protected content (paid or members-only films and shows) cannot be downloaded.
- When a site changes and old yt-dlp versions stop working, run `pip install -U yt-dlp`.

**"No usable ffmpeg found"**

Extracting audio and merging HD video need ffmpeg 4.0 or newer. On Windows run `pip install imageio-ffmpeg` (the launcher does this by default); in Termux run `pkg install ffmpeg`.

**Windows Firewall prompt**

With `--lan`, Windows may ask whether Python may access the network. Tick "Private networks" and allow it, or simply cancel if you only use the app on this computer.

### Notes

Only download what you have the right to save, and follow each site's terms of service.

### Development

The download logic lives in `downloader/core.py`, all UI strings in `downloader/i18n.py`, and the web server in `downloader/server.py`. Run the tests with:

```
python -m unittest discover -s tests -t .
```

### License

Released under the [MIT License](LICENSE).
