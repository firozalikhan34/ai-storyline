# AI Shorts Studio

An initial working AI-assisted YouTube Shorts production studio.

## Working features
- Modern React UI: create and manage projects, edit storyboards, preview media
- Python FastAPI + SQLite backend
- Scene-specific AI storyboard with Groq/OpenRouter fallback, credentials required
- Cloudflare Workers AI still-image generation, credentials required
- Manual image/video uploads per scene
- FFmpeg 1080×1920 motion-zoom MP4 rendering with optional user-uploaded voiceover/music mix and scene-aligned SRT export
- Export MP4 and storyboard JSON
- Docker Compose, CI checks

## Important limitations
**This is not yet a complete one-click YouTube Shorts generator.** Cloud text/image APIs require your own credentials and available quotas. Real AI video generation, automatic Hindi speech synthesis, automatic sound design, burned-in captions, animated maps, reference-character locking, user authentication, direct YouTube publishing and stock acquisition are not implemented. Do not expose the API publicly without authentication. Review historical facts manually before publishing.

## Run
```bash
cp .env.example .env
# Add GROQ_API_KEY or OPENROUTER_API_KEY to .env
# Optional CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN
docker compose up --build -d
```

Dashboard: http://localhost:3000 ; API docs: http://localhost:8000/docs

Start with topic **नालंदा विश्वविद्यालय की तबाही**, History, Hindi, 40 seconds, Cinematic 2D, Hybrid. Generate storyboard, generate or upload every scene's media, render, then download the MP4. Upload voiceover and licensed music from the editor if needed; otherwise the video is silent. Subtitle SRT export is scene-aligned.

For development use Python 3.12+ and Node 22. Install backend requirements then run `uvicorn app.main:app --reload` in backend; in frontend run `npm install && npm run dev`.
