# 流媒体下载器

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

输入网址即可下载视频或音频的桌面小工具，基于 [yt-dlp](https://github.com/yt-dlp/yt-dlp)，支持 YouTube、Bilibili、Twitter/X、Vimeo 等 1000+ 网站。

## 运行

**Windows**：双击 `启动下载器.bat`。第一次运行会自动安装依赖（需要电脑上有 Python 3，并已加入 PATH）。

**macOS**：双击 `启动下载器.command`。第一次运行会在程序目录里创建独立的运行环境并安装依赖，需要一点时间；之后直接启动。

- 需要先安装 Python 3：从 [python.org](https://www.python.org/downloads/macos/) 下载安装包（勾选“Add Python to PATH”），或执行 `brew install python`。
- 运行期间弹出的终端窗口不要关，关掉它程序也会退出。
- 如果双击时系统拒绝运行（多见于从网页下载 ZIP 解压出来的情况）：在文件上**右键 → 打开**；仍不行就在终端里执行 `xattr -d com.apple.quarantine 启动下载器.command`。

也可以在命令行里运行：

```
pip install -r requirements.txt
python media_downloader.py
```

## 使用方法

1. 把网址粘贴进输入框。**每行一个**，可以一次贴很多链接；直接粘贴带链接的文字也行，程序会自动把链接挑出来。
2. 选择要下载**视频**还是**音频**。
   - 视频：可选画质（最佳 / 1080p / 720p / 480p 及以下），保存为 MP4，优先使用兼容性最好的 H.264 编码。
   - 音频：可选格式（MP3 / M4A / OPUS / FLAC / WAV）和码率。
3. 选择保存目录，点**开始下载**。

### 其他选项

- **登录信息**：选择一个浏览器，程序会读取该浏览器里已登录的账号，用于下载需要登录才能观看或观看高清的内容（例如 B 站登录后才能看 1080p）。读取时请先关闭对应的浏览器。
- **下载整个播放列表**：勾选后，播放列表 / 多 P 视频会完整下载，并按 `列表名/001 - 标题.mp4` 的结构放进单独的文件夹。不勾选时只下载链接指向的那一个视频。
- **完成后打开文件夹**：下载结束后自动打开保存目录。

已经下载过的文件不会重复下载。

## 常见问题

**提示失败 / ERROR**

- 日志里出现 `login required`、`members-only` 或只能下到低画质：把“登录信息”改成你登录了该网站的浏览器再试。
- macOS 上读取 Chrome / Edge 的登录信息时，系统可能弹出“钥匙串访问”的确认框，请选择“允许”。
- 有些网站（如 YouTube）需要能访问它的网络环境。
- 受 DRM 加密保护的内容（各平台的付费 / 会员专享影剧）无法下载。
- 网站改版后旧版 yt-dlp 会失效，运行 `pip install -U yt-dlp` 更新即可。

**提示找不到可用的 ffmpeg**

音频提取和高清视频的合并需要 ffmpeg 4.0 及以上。运行 `pip install imageio-ffmpeg` 即可（启动脚本默认已安装，Windows 和 macOS 都会自动带上对应的 ffmpeg）。

## 说明

请只下载你有权保存的内容，并遵守相应网站的服务条款。

## 许可证

本项目基于 [MIT License](LICENSE) 开源，可自由使用、修改和分发。
