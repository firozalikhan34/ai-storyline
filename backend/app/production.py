import os, json, subprocess, math, wave, struct
from pathlib import Path
import httpx
from PIL import Image, ImageOps

def run(args):
    subprocess.run(args,check=True,stderr=subprocess.PIPE,timeout=180)

async def narrate(p,root):
    # Azure Speech REST: official API, free-tier resource may be used.
    key=os.getenv("AZURE_SPEECH_KEY");region=os.getenv("AZURE_SPEECH_REGION")
    if not key or not region:raise RuntimeError("Configure AZURE_SPEECH_KEY and AZURE_SPEECH_REGION for automatic narration")
    from xml.sax.saxutils import escape
    voice=os.getenv("TTS_VOICE") or ("en-US-JennyNeural" if p.language=="English" else "hi-IN-MadhurNeural")
    clips=[]
    async with httpx.AsyncClient(timeout=90) as client:
        for s in p.scenes:
            ssml=f'<speak version="1.0" xml:lang="{voice[:5]}"><voice name="{voice}">{escape(s.narration)}</voice></speak>'
            r=await client.post(f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",headers={"Ocp-Apim-Subscription-Key":key,"Content-Type":"application/ssml+xml","X-Microsoft-OutputFormat":"audio-24khz-48kbitrate-mono-mp3"},content=ssml.encode())
            r.raise_for_status()
            raw=root/f"speech_{s.number}.mp3";raw.write_bytes(r.content)
            duration=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(raw)]))
            ratio=max(1,duration/max(.1,s.duration-.15))
            filters=[]
            while ratio>2:filters.append("atempo=2");ratio/=2
            filters.extend([f"atempo={ratio:.5f}","apad"])
            dest=root/f"speech_{s.number}.wav"
            run(["ffmpeg","-y","-i",str(raw),"-af",",".join(filters),"-t",str(s.duration),"-ar","24000","-ac","1",str(dest)])
            clips.append(dest)
    listing=root/"speech_concat.txt";listing.write_text("".join(f"file '{x.name}'\n" for x in clips))
    for old in root.glob("voiceover.*"):old.unlink()
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(listing),"-c:a","libmp3lame",str(root/"voiceover.mp3")])

def soundtrack(p,root):
    if any(root.glob("music.*")):return
    # Original procedural ambient bed; no third-party music assets.
    rate=16000
    with wave.open(str(root/"music.wav"),"wb") as w:
        w.setparams((1,2,rate,0,"NONE","not compressed"))
        for sec in range(p.duration):
            buf=bytearray()
            for i in range(rate):
                t=sec+i/rate
                fade=min(1,t/2,max(0,(p.duration-t)/2))
                base=55 if p.category=="Horror" else 65.406
                sample=sum(math.sin(2*math.pi*base*k*t)*a for k,a in [(1,.45),(1.5,.25),(2,.12)])
                buf.extend(struct.pack("<h",int(4500*fade*sample*(.8+.2*math.sin(t*.8)))))
            w.writeframes(buf)

def extras(p,root):
    data=json.loads((root/"story.json").read_text(encoding="utf-8")) if (root/"story.json").exists() else {}
    (root/"seo.json").write_text(json.dumps(data.get("seo") or {"title":p.title,"description":" ".join(s.narration for s in p.scenes),"hashtags":["#Shorts"],"tags":[p.category,p.topic]},ensure_ascii=False,indent=2),encoding="utf-8")
    for s in p.scenes:
        if s.image_path:
            with Image.open(s.image_path) as im:ImageOps.fit(im.convert("RGB"),(1080,1920)).save(root/"thumbnail.jpg",quality=92)
            break

async def video_clip(scene,root):
    # Optional self-hosted image-to-video adapter; explicit opt-in.
    endpoint=os.getenv("VIDEO_PROVIDER_URL")
    if not endpoint:return None
    if not scene.image_path:return None
    async with httpx.AsyncClient(timeout=300) as client:
        with open(scene.image_path,"rb") as image:
            r=await client.post(endpoint,files={"image":("scene.jpg",image,"image/jpeg")},data={"prompt":scene.motion_prompt,"duration":str(scene.duration)},headers={"Authorization":"Bearer "+os.getenv("VIDEO_PROVIDER_TOKEN","")})
        r.raise_for_status()
        if not r.headers.get("content-type","").startswith("video/"):raise RuntimeError("Video adapter must return video bytes")
        path=root/f"generated_{scene.number}.mp4";path.write_bytes(r.content)
        return path
