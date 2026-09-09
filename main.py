"""
Local Video Streamer API
Streams MP4 files from disk to browser with HTTP range support.
"""

from pathlib import Path
from urllib.parse import quote
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, HTMLResponse

app = FastAPI(title="Local Video Streamer")

# Configure your video directory
VIDEO_DIR = Path(__file__).parent / "videos"
VIDEO_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {".mp4", ".webm", ".ogg"}
MIME_TYPES = {
    ".mp4": "video/mp4",
    ".webm": "video/webm",
    ".ogg": "video/ogg",
}


def get_video_path(filename: str) -> Path:
    """Safely resolve video file path."""
    file_path = (VIDEO_DIR / filename).resolve()
    if not file_path.is_relative_to(VIDEO_DIR.resolve()):
        raise HTTPException(status_code=403, detail="Access denied")
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Video not found")
    return file_path


@app.get("/")
async def root():
    """List available videos."""
    videos = [
        f.name
        for f in VIDEO_DIR.iterdir()
        if f.is_file() and f.suffix.lower() in ALLOWED_EXTENSIONS
    ]
    return {"videos": videos, "count": len(videos)}


@app.get("/video/{filename}")
async def stream_video(filename: str, request: Request):
    """Stream video with HTTP range support."""
    file_path = get_video_path(filename)

    file_size = file_path.stat().st_size
    range_header = request.headers.get("range")

    # Default: send entire file
    start = 0
    end = file_size - 1
    status_code = 200

    if range_header:
        # Parse Range header: "bytes=start-end"
        range_spec = range_header.replace("bytes=", "").strip()
        try:
            if "-" in range_spec:
                start_str, end_str = range_spec.split("-")
                start = int(start_str) if start_str else 0
                end = int(end_str) if end_str else file_size - 1
        except (ValueError, IndexError):
            raise HTTPException(status_code=416, detail="Invalid range")

        # Validate range
        if start < 0 or start >= file_size or end < start:
            raise HTTPException(status_code=416, detail="Range not satisfiable")

        end = min(end, file_size - 1)
        status_code = 206  # Partial Content

    def iter_file():
        """Stream file in chunks."""
        chunk_size = 1024 * 1024  # 1 MB chunks
        with open(file_path, "rb") as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = f.read(min(chunk_size, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    media_type = MIME_TYPES.get(file_path.suffix.lower(), "video/octet-stream")

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(end - start + 1),
        "Content-Type": media_type,
    }

    return StreamingResponse(
        iter_file(),
        status_code=status_code,
        headers=headers,
        media_type=media_type,
    )


@app.get("/watch/{filename}")
async def watch_video(filename: str):
    """Return an HTML page with video player."""
    file_path = get_video_path(filename)
    if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported format {file_path.suffix}")

    media_type = MIME_TYPES.get(file_path.suffix.lower(), "video/mp4")
    encoded_filename = quote(filename)

    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>Watch {filename}</title>
        <style>
            body {{ margin: 0; background: #0b0f19; color: #fff; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; display: flex; flex-direction: column; justify-content: center; align-items: center; min-height: 100vh; }}
            .container {{ width: 90%; max-width: 960px; display: flex; flex-direction: column; align-items: center; gap: 16px; }}
            h1 {{ font-size: 1.25rem; font-weight: 500; color: #94a3b8; margin: 0; }}
            video {{ width: 100%; max-height: 80vh; border-radius: 12px; box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5), 0 8px 10px -6px rgba(0, 0, 0, 0.5); background: #000; }}
            a {{ color: #38bdf8; text-decoration: none; font-size: 0.9rem; }}
            a:hover {{ text-decoration: underline; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>{filename}</h1>
            <video controls autoplay playsinline>
                <source src="/video/{encoded_filename}" type="{media_type}">
                Your browser does not support the video tag.
            </video>
            <a href="/">← Back to video list</a>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)