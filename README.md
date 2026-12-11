# AI Shorts Studio

## Windows (no Docker)
Install Python 3.12+, Node.js 22+, Git, FFmpeg and FFprobe on PATH.
Copy .env.example to .env in the repository root. Configure Groq or OpenRouter, Cloudflare Workers AI, and Azure Speech credentials. Use free-tier resources where available; quotas and billing depend on provider accounts. Run start-windows.bat, then open http://localhost:5173.

Click Generate Complete Video. The pipeline plans scenes, generates stills, optionally requests video from a configured adapter, synthesizes speech, adds procedural ambient music, exports SRT, SEO and a thumbnail, and renders MP4. Generate / Resume retries failed projects while preserving existing scene media.

## Limitations
Hybrid without a configured VIDEO_PROVIDER_URL uses animated stills. AI Video requires a compatible custom endpoint accepting multipart image, prompt, duration and returning video bytes. No verified free hosted video provider is bundled. Captions are separate SRT, not burned in. Thumbnail is a scene image. Character references are prompt-based, not locked. Historical fact checking is manual. No public authentication; run locally only. Real provider calls require credentials and have not been validated end-to-end.

Docker remains optional.
