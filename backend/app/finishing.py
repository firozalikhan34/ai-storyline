import os, subprocess
from pathlib import Path

def burn_captions(root):
    root=Path(root).resolve()
    font=os.getenv("CAPTION_FONT","Nirmala UI" if os.name=="nt" else "Noto Sans Devanagari")
    if any(c in font for c in "';,:"):raise ValueError("Invalid caption font")
    vf="subtitles=subtitles.srt:force_style='FontName="+font+",FontSize=19,Outline=2,Shadow=1,Alignment=2,MarginV=65'"
    subprocess.run(["ffmpeg","-y","-i","final_video.mp4","-vf",vf,"-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p","-an","captioned.mp4"],cwd=root,check=True,stderr=subprocess.PIPE,timeout=600)
    (root/"captioned.mp4").replace(root/"final_video.mp4")
