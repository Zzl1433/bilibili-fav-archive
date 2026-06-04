# B站收藏夹本地备份程序

一个本地运行的 B站收藏夹归档工具。它会定时读取你的收藏夹列表和视频元数据，保存标题、简介、封面、UP主、收藏时间等信息，并可以用 yt-dlp 下载视频文件。内置 FastAPI 服务和本地网页，用来浏览和预览已归档内容。

## 功能

- 每 5 分钟自动同步 B站收藏夹
- 保存收藏夹和视频元数据到 SQLite
- 保存封面到 `data/covers/`
- 保存原始视频信息到 `data/metadata/`
- 可选自动下载视频到 `data/videos/`
- 提供本地网页浏览、搜索、按收藏夹筛选、预览已下载视频

## 安装

```bash
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
```

需要下载视频时，建议先安装 `ffmpeg`，否则部分 B站音视频分离格式可能无法合并。

## 配置

复制示例配置：

```bash
cp config.example.yaml config.yaml
```

编辑 `config.yaml`：

```yaml
bilibili:
  cookie: "SESSDATA=...; bili_jct=...; DedeUserID=..."
  user_id: "你的B站UID"

sync:
  interval_minutes: 5
  auto_download: false
  page_size: 20

storage:
  data_dir: "./data"

download:
  quality: "bestvideo+bestaudio/best"
```

Cookie 只在本机用于访问 B站接口和 yt-dlp，不会上传到其他服务。第一版建议保持 `auto_download: false`，先同步元数据，确认列表正常后再手动或改配置下载。

## 运行

```bash
uvicorn app.main:app --reload
```

打开：

```text
http://127.0.0.1:8000
```

服务启动后会自动开启定时同步。也可以在网页右上角点击“立即同步”。

## API

- `GET /api/status` 查看配置和调度状态
- `POST /api/sync` 立即同步
- `POST /api/sync?auto_download=true` 立即同步并下载视频
- `GET /api/favorites` 查看收藏夹
- `GET /api/videos` 查看视频
- `GET /api/videos?favorite_id=123&q=关键词` 筛选视频
- `POST /api/videos/{bvid}/download` 下载单个视频

## 数据目录

```text
data/
  archive.db      SQLite 数据库
  covers/         封面
  metadata/       B站接口原始 JSON
  videos/         下载的视频
```

`config.yaml` 和 `data/` 已加入 `.gitignore`，避免把 Cookie 或本地归档数据提交进 Git。
