"""
Local Video Streamer API
Streams MP4 files from disk to browser with HTTP range support.
"""

from pathlib import Path
from urllib.parse import quote
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, HTMLResponse, FileResponse

app = FastAPI(title="Local Video Streamer")

# Configure your video and ad directories
VIDEO_DIR = Path(__file__).parent / "videos"
VIDEO_DIR.mkdir(exist_ok=True)

ADS_DIR = Path(__file__).parent / "ads"
ADS_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {".mp4", ".webm", ".ogg"}
ALLOWED_AD_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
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


@app.get("/ad")
async def get_ad():
    """Serve a static ad image from the ads/ directory."""
    ad_files = sorted(
        f for f in ADS_DIR.iterdir()
        if f.is_file() and f.suffix.lower() in ALLOWED_AD_EXTENSIONS
    )
    if not ad_files:
        raise HTTPException(status_code=404, detail="No ad image found")

    # Prefer a custom user ad over the bundled default_ad.svg
    custom_ads = [f for f in ad_files if f.name != "default_ad.svg"]
    chosen = custom_ads[0] if custom_ads else ad_files[0]
    return FileResponse(chosen)


@app.get("/watch/{filename}")
async def watch_video(
    filename: str,
    ad_at: float | None = None,
    ad_duration: int = 5,
):
    """Return an HTML page with video player and mid-roll static image ad."""
    file_path = get_video_path(filename)
    if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported format {file_path.suffix}")

    media_type = MIME_TYPES.get(file_path.suffix.lower(), "video/mp4")
    encoded_filename = quote(filename)
    ad_at_js = "null" if ad_at is None else str(max(0.0, ad_at))
    ad_duration_safe = max(1, ad_duration)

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
            .player-wrapper {{ position: relative; width: 100%; border-radius: 12px; overflow: hidden; box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5), 0 8px 10px -6px rgba(0, 0, 0, 0.5); background: #000; }}
            video {{ width: 100%; max-height: 80vh; display: block; background: #000; }}
            .ad-overlay {{ position: absolute; inset: 0; background: #000; display: none; flex-direction: column; justify-content: center; align-items: center; z-index: 10; }}
            .ad-overlay.active {{ display: flex; }}
            .ad-overlay img {{ width: 100%; height: 100%; object-fit: contain; }}
            .ad-badge {{ position: absolute; top: 14px; left: 14px; background: rgba(15, 23, 42, 0.85); color: #facc15; padding: 6px 12px; border-radius: 6px; font-size: 0.85rem; font-weight: 600; }}
            .ad-skip {{ position: absolute; bottom: 18px; right: 18px; background: rgba(15, 23, 42, 0.9); color: #fff; border: 1px solid rgba(255, 255, 255, 0.3); padding: 8px 16px; border-radius: 6px; font-size: 0.9rem; cursor: pointer; }}
            .ad-skip:disabled {{ opacity: 0.6; cursor: not-allowed; }}
            a {{ color: #38bdf8; text-decoration: none; font-size: 0.9rem; }}
            a:hover {{ text-decoration: underline; }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>{filename}</h1>
            <div class="player-wrapper">
                <video id="video-player" controls autoplay playsinline>
                    <source src="/video/{encoded_filename}" type="{media_type}">
                    Your browser does not support the video tag.
                </video>
                <div id="ad-overlay" class="ad-overlay">
                    <div id="ad-badge" class="ad-badge">Ad • {ad_duration_safe}s</div>
                    <img src="/ad" alt="Advertisement">
                    <button id="ad-skip" class="ad-skip" disabled>Skip Ad</button>
                </div>
            </div>
            <a href="/">← Back to video list</a>
        </div>
        <script>
            const video = document.getElementById("video-player");
            const adOverlay = document.getElementById("ad-overlay");
            const adBadge = document.getElementById("ad-badge");
            const adSkipBtn = document.getElementById("ad-skip");

            const AD_AT_OVERRIDE = {ad_at_js};
            const AD_DURATION = {ad_duration_safe};
            const SKIP_AFTER = Math.min(2, AD_DURATION);

            let adTriggerTime = AD_AT_OVERRIDE;
            let hasShownAd = false;
            let adTimer = null;

            video.addEventListener("loadedmetadata", () => {{
                if (adTriggerTime === null && Number.isFinite(video.duration)) {{
                    adTriggerTime = video.duration / 2;
                }}
            }});

            function finishAd() {{
                if (adTimer) {{
                    clearInterval(adTimer);
                    adTimer = null;
                }}
                adOverlay.classList.remove("active");
                video.play();
            }}

            function startAd() {{
                hasShownAd = true;
                video.pause();
                adOverlay.classList.add("active");

                let remaining = AD_DURATION;
                let elapsed = 0;
                adBadge.textContent = `Ad • ${{remaining}}s`;
                adSkipBtn.disabled = true;
                adSkipBtn.textContent = `Skip in ${{SKIP_AFTER}}s`;

                adTimer = setInterval(() => {{
                    remaining -= 1;
                    elapsed += 1;

                    if (remaining <= 0) {{
                        finishAd();
                        return;
                    }}

                    adBadge.textContent = `Ad • ${{remaining}}s`;
                    if (elapsed >= SKIP_AFTER) {{
                        adSkipBtn.disabled = false;
                        adSkipBtn.textContent = "Skip Ad →";
                    }} else {{
                        adSkipBtn.textContent = `Skip in ${{SKIP_AFTER - elapsed}}s`;
                    }}
                }}, 1000);
            }}

            adSkipBtn.addEventListener("click", finishAd);

            video.addEventListener("timeupdate", () => {{
                if (!hasShownAd && adTriggerTime !== null && video.currentTime >= adTriggerTime) {{
                    startAd();
                }}
            }});
        </script>
    </body>
    </html>
    """
    return HTMLResponse(content=html)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)