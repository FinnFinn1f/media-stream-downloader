#!/data/data/com.termux/files/usr/bin/bash
# 在 Termux（安卓）里安装并配置流媒体下载器。重复运行即可更新到最新版。
#
# 一行安装（在 Termux 里粘贴执行）：
#   pkg install -y wget && bash <(wget -qO- https://raw.githubusercontent.com/FinnFinn1f/media-stream-downloader/main/termux-setup.sh)
#
# Install and set up Media Downloader inside Termux (Android). Re-run to update.
set -euo pipefail

REPO="https://github.com/FinnFinn1f/media-stream-downloader.git"
DIR="$HOME/media-stream-downloader"

if [ ! -d /data/data/com.termux ]; then
  echo "This script must be run inside Termux on Android."
  echo "这个脚本需要在安卓的 Termux 应用里运行。"
  exit 1
fi

echo "==> 更新软件源并安装依赖 / Updating packages and installing dependencies"
pkg update -y
pkg install -y python ffmpeg git

echo "==> 安装 yt-dlp / Installing yt-dlp"
python -m pip install -U yt-dlp

if [ -d "$DIR/.git" ]; then
  echo "==> 更新程序 / Updating the app"
  git -C "$DIR" pull --ff-only
else
  echo "==> 下载程序 / Downloading the app"
  git clone --depth 1 "$REPO" "$DIR"
fi

if [ ! -d "$HOME/storage/downloads" ]; then
  echo
  echo "==> 系统马上会请求存储权限。同意后，下载的文件会直接出现在手机的“下载”目录里。"
  echo "==> Android is about to ask for storage permission. Allow it so downloads land in your phone's Downloads folder."
  termux-setup-storage || true
fi

mkdir -p "$PREFIX/bin"
cat > "$PREFIX/bin/media-downloader" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
exec python "$DIR/downloader/server.py" --open "\$@"
EOF
chmod +x "$PREFIX/bin/media-downloader"

echo
echo "安装完成 / Installation complete."
echo
echo "以后在 Termux 里输入下面的命令即可启动，浏览器会自动打开："
echo "From now on, start the app by running this command; your browser opens automatically:"
echo
echo "    media-downloader"
echo
echo "让其他手机、电脑也能用 / Let other phones and computers use it too:"
echo
echo "    media-downloader --lan"
echo
