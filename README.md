# Local Video Streamer API

A minimal FastAPI service that streams MP4 video files from your local disk to a web browser with full HTTP range request support.

## Features

- ✅ HTTP Range Requests (206 Partial Content)
- ✅ Chunked file streaming (1 MB chunks)
- ✅ Path traversal protection
- ✅ Auto-generated video listing
- ✅ Built-in HTML video player

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Add videos

Place `.mp4` files in the `videos/` directory.

### 3. Run server

```bash
python main.py
```

### 4. Access

- **List videos:** http://localhost:8000/
- **Stream video:** http://localhost:8000/video/your_video.mp4
- **Watch in browser:** http://localhost:8000/watch/your_video.mp4

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | List available videos |
| GET | `/video/{filename}` | Stream video with range support |
| GET | `/watch/{filename}` | HTML page with video player |

## How It Works

1. Browser requests video with `Range: bytes=0-` header
2. FastAPI reads file in 1 MB chunks from disk
3. Server responds with `206 Partial Content` and `Content-Range` header
4. Browser requests next chunk as user seeks or buffers
5. File is never fully loaded into memory

## Test with curl

```bash
# Get first 1 MB
curl -H "Range: bytes=0-1048575" http://localhost:8000/video/sample.mp4 -o chunk1.mp4

# Get bytes 1-2 MB
curl -H "Range: bytes=1048576-2097151" http://localhost:8000/video/sample.mp4 -o chunk2.mp4
```

## Security

- Files must be inside `videos/` directory
- Path traversal attempts are blocked
- Only `.mp4`, `.webm`, `.ogg` extensions allowed

## License

MIT