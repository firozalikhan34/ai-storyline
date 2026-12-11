import json, os, uuid, subprocess, shutil, asyncio, base64, io
from pathlib import Path
from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from PIL import Image, ImageOps
from sqlalchemy import create_engine, Column, String, Integer, Text, ForeignKey, select
from sqlalchemy.orm import declarative_base, sessionmaker, relationship, selectinload
import httpx

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[2]/".env")
ROOT=Path(os.getenv("STUDIO_DATA_DIR","storage"));ROOT.mkdir(parents=True,exist_ok=True)
URL=os.getenv("DATABASE_URL",f"sqlite:///{ROOT/'studio.db'}")
engine=create_engine(URL,connect_args={"check_same_thread":False} if URL.startswith("sqlite") else {})
Session=sessionmaker(bind=engine)
Base=declarative_base()
class Project(Base):
    __tablename__="projects"
    id=Column(String,primary_key=True);topic=Column(Text,nullable=False);category=Column(String,default="History")
    language=Column(String,default="Hindi");style=Column(String,default="Cinematic 2D")
    mode=Column(String,default="Hybrid");duration=Column(Integer,default=40);status=Column(String,default="draft")
    error=Column(Text,default="");title=Column(Text,default="")
    scenes=relationship("Scene",cascade="all, delete-orphan",order_by="Scene.number")
class Scene(Base):
    __tablename__="scenes"
    id=Column(String,primary_key=True);project_id=Column(String,ForeignKey("projects.id"))
    number=Column(Integer);duration=Column(Integer);narration=Column(Text,default="")
    visual_prompt=Column(Text,default="");motion_prompt=Column(Text,default="")
    media_kind=Column(String,default="image_animation");characters=Column(Text,default="[]")
    image_path=Column(Text);video_path=Column(Text)
Base.metadata.create_all(engine)
app=FastAPI(title="AI Shorts Studio")
app.add_middleware(CORSMiddleware,allow_origins=os.getenv("CORS_ORIGINS","http://localhost:5173,http://localhost:3000").split(","),allow_methods=["*"],allow_headers=["*"])
class NewProject(BaseModel):
    topic:str=Field(min_length=3,max_length=600)
    category:str="History";language:str="Hindi";style:str="Cinematic 2D"
    mode:str="Hybrid";duration:int=Field(default=40,ge=15,le=180)
class SceneEdit(BaseModel):
    narration:str|None=None;visual_prompt:str|None=None;motion_prompt:str|None=None;media_kind:str|None=None
def folder(pid):
    p=ROOT/"projects"/pid;p.mkdir(parents=True,exist_ok=True);return p
def get(db,pid):
    p=db.scalar(select(Project).where(Project.id==pid).options(selectinload(Project.scenes)))
    if not p:raise HTTPException(404,"Project not found")
    return p
def out(p):
    return {"id":p.id,"topic":p.topic,"title":p.title,"category":p.category,"language":p.language,"style":p.style,
      "mode":p.mode,"duration":p.duration,"status":p.status,"error":p.error,"scenes":[
      {"id":s.id,"number":s.number,"duration":s.duration,"narration":s.narration,"visual_prompt":s.visual_prompt,
      "motion_prompt":s.motion_prompt,"media_kind":s.media_kind,"characters":json.loads(s.characters or "[]"),
      "image_url":f"/api/projects/{p.id}/scenes/{s.id}/image" if s.image_path else None,
      "video_url":f"/api/projects/{p.id}/scenes/{s.id}/video" if s.video_path else None} for s in p.scenes]}
@app.get("/api/health")
def health():return {"ok":True,"ffmpeg":bool(shutil.which("ffmpeg")),
  "story_providers":{"groq":bool(os.getenv("GROQ_API_KEY")),"openrouter":bool(os.getenv("OPENROUTER_API_KEY"))},
  "image_provider":bool(os.getenv("CLOUDFLARE_ACCOUNT_ID") and os.getenv("CLOUDFLARE_API_TOKEN"))}
@app.get("/api/projects")
def projects():
    with Session() as db:return [out(p) for p in db.scalars(select(Project).options(selectinload(Project.scenes))).all()]
@app.post("/api/projects",status_code=201)
def create(data:NewProject):
    with Session() as db:
        p=Project(id=str(uuid.uuid4()),**data.model_dump(),title=data.topic);db.add(p);db.commit();return out(get(db,p.id))
@app.get("/api/projects/{pid}")
def project(pid:str):
    with Session() as db:return out(get(db,pid))
SYSTEM="You are a documentary filmmaker. Return only JSON with title, scenes, seo. Each scene needs narration in the requested language, visual_prompt and motion_prompt in English, characters array, duration integer, media_kind. Be cautious about disputed historical details. Scenes must be distinct. Include a character bible with stable appearance descriptions, repeat the exact descriptions in each relevant scene visual_prompt and characters array, and never insert unrelated recurring characters. Include SEO title, description, hashtags, tags. No markdown."
async def story_ai(p):
    request=f"Topic: {p.topic}; category: {p.category}; language: {p.language}; style: {p.style}; target length: {p.duration} seconds. Return exactly {max(2,round(p.duration/8))} cinematic scenes with a hook, middle, ending and scene-specific visuals. Keep voiceover natural and historically cautious."
    choices=[("GROQ_API_KEY","https://api.groq.com/openai/v1","GROQ_MODEL","llama-3.3-70b-versatile"),
      ("OPENROUTER_API_KEY","https://openrouter.ai/api/v1","OPENROUTER_MODEL","openrouter/free")]
    errors=[]
    for secret,base,model_key,default in choices:
        if not os.getenv(secret):continue
        try:
            async with httpx.AsyncClient(timeout=90) as client:
                r=await client.post(base+"/chat/completions",headers={"Authorization":"Bearer "+os.environ[secret]},
                   json={"model":os.getenv(model_key,default),"messages":[{"role":"system","content":SYSTEM},{"role":"user","content":request}],"temperature":0.6})
                r.raise_for_status()
                raw=r.json()["choices"][0]["message"]["content"].strip()
                if raw.startswith("```"):raw=raw.split("\n",1)[-1].rsplit("```",1)[0]
                data=json.loads(raw)
                if not isinstance(data.get("scenes"),list) or not 1<=len(data["scenes"])<=36 or any(not isinstance(x,dict) or not x.get("narration") or not x.get("visual_prompt") for x in data["scenes"]):raise ValueError("Invalid scenes returned")
                return data
        except Exception as exc:errors.append(f"{secret}: {str(exc)[:160]}")
    raise RuntimeError("; ".join(errors) if errors else "Configure GROQ_API_KEY or OPENROUTER_API_KEY")
@app.post("/api/projects/{pid}/story")
async def plan(pid:str):
    with Session() as db:
        p=get(db,pid);p.status="planning";db.commit()
        try:
            response=await story_ai(p)
            raw=response["scenes"]
            n=len(raw);lengths=[p.duration//n+(1 if i<p.duration%n else 0) for i in range(n)]
            p.scenes.clear();db.flush()
            for i,item in enumerate(raw):
                db.add(Scene(id=str(uuid.uuid4()),project_id=pid,number=i+1,duration=lengths[i],
                  narration=str(item.get("narration","")),visual_prompt=str(item.get("visual_prompt","")),
                  motion_prompt=str(item.get("motion_prompt","Slow dolly shot")),characters=json.dumps(item.get("characters",[]),ensure_ascii=False),
                  media_kind="image_animation" if p.mode=="Free" else item.get("media_kind","image_animation")))
            p.status="planned";p.error="";p.title=str(response.get("title",p.topic))
            folder(pid).joinpath("story.json").write_text(json.dumps(response,ensure_ascii=False,indent=2),encoding="utf-8")
            db.commit();return out(get(db,pid))
        except Exception as exc:
            p.status="failed";p.error=str(exc)[:1000];db.commit();raise HTTPException(502,p.error)
@app.patch("/api/projects/{pid}/scenes/{sid}")
def edit(pid:str,sid:str,patch:SceneEdit):
    with Session() as db:
        p=get(db,pid);s=next((x for x in p.scenes if x.id==sid),None)
        if not s:raise HTTPException(404)
        for key,value in patch.model_dump(exclude_unset=True).items():
            if key=="media_kind" and value not in ("image_animation","ai_video","stock"):raise HTTPException(422,"Invalid media kind")
            setattr(s,key,value)
        db.commit();return out(get(db,pid))
@app.post("/api/projects/{pid}/scenes/{sid}/generate-image")
async def generate_image(pid:str,sid:str):
    with Session() as db:
        p=get(db,pid);s=next((x for x in p.scenes if x.id==sid),None)
        if not s:raise HTTPException(404)
        account=os.getenv("CLOUDFLARE_ACCOUNT_ID");token=os.getenv("CLOUDFLARE_API_TOKEN")
        if not account or not token:raise HTTPException(424,"Cloudflare image API credentials not configured")
        model=os.getenv("CLOUDFLARE_IMAGE_MODEL","@cf/black-forest-labs/flux-1-schnell")
        prompt=s.visual_prompt+"; recurring character reference descriptions: "+(s.characters or "[]")+"; "+p.style+", cinematic vertical 9:16, no text"
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                r=await client.post(f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
                   headers={"Authorization":"Bearer "+token},json={"prompt":prompt})
                r.raise_for_status()
                content=r.content if r.headers.get("content-type","").startswith("image/") else base64.b64decode(r.json()["result"]["image"])
            image=Image.open(io.BytesIO(content)).convert("RGB")
            dest=folder(pid)/f"scene_{s.number:03d}.jpg"
            ImageOps.fit(image,(1080,1920),Image.Resampling.LANCZOS).save(dest,quality=90)
            s.image_path=str(dest);db.commit();return out(get(db,pid))
        except Exception as exc:raise HTTPException(502,f"Image API failure: {str(exc)[:200]}")
@app.post("/api/projects/{pid}/scenes/{sid}/upload")
async def upload(pid:str,sid:str,file:UploadFile=File(...)):
    with Session() as db:
        p=get(db,pid);s=next((x for x in p.scenes if x.id==sid),None)
        if not s:raise HTTPException(404)
        types={"image/jpeg":".jpg","image/png":".png","image/webp":".webp","video/mp4":".mp4","video/webm":".webm"}
        if file.content_type not in types:raise HTTPException(415,"Unsupported file type")
        data=await file.read(35*1024*1024+1)
        if len(data)>35*1024*1024:raise HTTPException(413,"Maximum 35 MB")
        path=folder(pid)/f"uploaded_{s.number:03d}{types[file.content_type]}";path.write_bytes(data)
        if file.content_type.startswith("image/"):
            try:
                with Image.open(path) as im:im.verify()
            except Exception: path.unlink(missing_ok=True);raise HTTPException(422,"Invalid image")
            s.image_path=str(path)
        else:s.video_path=str(path)
        db.commit();return out(get(db,pid))
@app.get("/api/projects/{pid}/scenes/{sid}/{kind}")
def media(pid:str,sid:str,kind:str):
    with Session() as db:
        p=get(db,pid);s=next((x for x in p.scenes if x.id==sid),None)
        if not s or kind not in ("image","video"):raise HTTPException(404)
        filename=s.image_path if kind=="image" else s.video_path
        if not filename or not Path(filename).exists():raise HTTPException(404)
        return FileResponse(filename)
@app.post("/api/projects/{pid}/audio/{kind}")
async def upload_audio(pid:str,kind:str,file:UploadFile=File(...)):
    if kind not in ("voiceover","music"):raise HTTPException(404,"Unsupported audio kind")
    if file.content_type not in ("audio/mpeg","audio/wav","audio/x-wav","audio/mp4","audio/ogg"):
        raise HTTPException(415,"Upload an MP3, WAV, M4A or OGG audio file")
    with Session() as db:get(db,pid)
    data=await file.read(40*1024*1024+1)
    if len(data)>40*1024*1024:raise HTTPException(413,"Maximum 40 MB")
    ext={"audio/mpeg":".mp3","audio/wav":".wav","audio/x-wav":".wav","audio/mp4":".m4a","audio/ogg":".ogg"}[file.content_type]
    path=folder(pid)/(kind+ext)
    for existing in folder(pid).glob(kind+".*"):
        if existing.is_file():existing.unlink()
    path.write_bytes(data)
    return {"uploaded":True,"kind":kind,"filename":path.name}

def write_subtitles(p):
    from datetime import timedelta
    def stamp(sec):
        ms=round(sec*1000)
        hh,ms=divmod(ms,3600000);mm,ms=divmod(ms,60000);ss,ms=divmod(ms,1000)
        return f"{hh:02}:{mm:02}:{ss:02},{ms:03}"
    start=0;lines=[]
    for i,s in enumerate(p.scenes,1):
        end=start+s.duration
        text=(s.narration or "").strip()
        if text:lines.append(f"{i}\n{stamp(start)} --> {stamp(end)}\n{text}\n")
        start=end
    (folder(p.id)/"subtitles.srt").write_text("\n".join(lines),encoding="utf-8")

def render_task(pid):
    with Session() as db:
        p=get(db,pid)
        try:
            files=[]
            for s in p.scenes:
                dest=folder(pid)/f"clip_{s.number:03d}.mp4"
                if s.video_path and Path(s.video_path).exists():
                    args=["ffmpeg","-y","-i",s.video_path,"-t",str(s.duration),"-vf","scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,tpad=stop_mode=clone:stop_duration=180,format=yuv420p","-an","-c:v","libx264","-preset","veryfast",str(dest)]
                elif s.image_path and Path(s.image_path).exists():
                    frames=s.duration*30
                    vf=f"scale=1200:2134:force_original_aspect_ratio=increase,crop=1200:2134,zoompan=z='min(zoom+0.00065,1.12)':d={frames}:s=1080x1920:fps=30,format=yuv420p"
                    args=["ffmpeg","-y","-loop","1","-i",s.image_path,"-vf",vf,"-frames:v",str(frames),"-an","-c:v","libx264",str(dest)]
                else:raise RuntimeError(f"Scene {s.number} lacks media")
                subprocess.run(args,check=True,stderr=subprocess.PIPE,timeout=240)
                files.append(dest)
            concat=folder(pid)/"concat.txt";concat.write_text("".join(f"file '{f.name}'\n" for f in files))
            subprocess.run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",str(folder(pid)/"final_video.mp4")],check=True,stderr=subprocess.PIPE,timeout=300)
            write_subtitles(p)
            from .finishing import burn_captions
            burn_captions(folder(pid))
            voice=next(iter(folder(pid).glob("voiceover.*")),None)
            music=next(iter(folder(pid).glob("music.*")),None)
            if voice or music:
                silent=folder(pid)/"final_video.mp4"
                mixed=folder(pid)/"mixed_video.mp4"
                cmd=["ffmpeg","-y","-i",str(silent)]
                if voice:cmd.extend(["-i",str(voice)])
                if music:cmd.extend(["-i",str(music)])
                cmd.extend(["-map","0:v:0"])
                if voice and music:
                    cmd.extend(["-filter_complex",f"[1:a]volume=1.0[a];[2:a]volume=0.16[b];[a][b]amix=inputs=2:duration=longest:dropout_transition=2[m]","-map","[m]"])
                elif voice:cmd.extend(["-map","1:a:0"])
                else:cmd.extend(["-filter_complex","[1:a]volume=0.16[a]","-map","[a]"])
                cmd.extend(["-c:v","copy","-c:a","aac","-t",str(p.duration),"-movflags","+faststart",str(mixed)])
                subprocess.run(cmd,check=True,stderr=subprocess.PIPE,timeout=300)
                mixed.replace(silent)
            p.status="completed";p.error=""
        except Exception as exc:p.status="failed";p.error=str(exc)[:1000]
        db.commit()
@app.post("/api/projects/{pid}/render")
def render(pid:str,bg:BackgroundTasks):
    with Session() as db:
        p=get(db,pid)
        if not p.scenes or not all((s.image_path and Path(s.image_path).exists()) or (s.video_path and Path(s.video_path).exists()) for s in p.scenes):raise HTTPException(409,"All scenes require media")
        if p.status in ("rendering","producing"):raise HTTPException(409,"Already rendering")
        p.status="rendering";p.error="";db.commit()
    bg.add_task(render_task,pid);return {"status":"rendering"}
@app.get("/api/projects/{pid}/download/{asset}")
def download(pid:str,asset:str):
    if asset not in ("final_video.mp4","story.json","subtitles.srt","voiceover.mp3","seo.json","thumbnail.jpg"):raise HTTPException(404)
    with Session() as db:get(db,pid)
    path=folder(pid)/asset
    if not path.exists():raise HTTPException(404)
    return FileResponse(path,filename=asset)

# Automatic production orchestrator. Provider failures are visible and retryable.
async def produce_task(pid):
    from .production import narrate, soundtrack, extras, video_clip
    try:
        with Session() as db:
            p=get(db,pid); needs_story=not p.scenes
        if needs_story: await plan(pid)
        with Session() as db:
            p=get(db,pid);p.status="producing";db.commit()
            ids=[x.id for x in p.scenes]
        for sid in ids:
            with Session() as db:
                p=get(db,pid);sc=next(x for x in p.scenes if x.id==sid)
                needs=not (sc.image_path and Path(sc.image_path).exists()) and not (sc.video_path and Path(sc.video_path).exists())
            if needs: await generate_image(pid,sid)
            with Session() as db:
                p=get(db,pid);sc=next(x for x in p.scenes if x.id==sid)
                if p.mode=="AI Video" or (p.mode=="Hybrid" and sc.media_kind=="ai_video"):
                    if not sc.video_path:
                        clip=await video_clip(sc,folder(pid))
                        if clip:sc.video_path=str(clip)
                        elif p.mode=="AI Video":raise RuntimeError("AI Video mode requires a configured video provider")
                        else:sc.media_kind="image_animation"
                        db.commit()
        with Session() as db:
            p=get(db,pid)
            await narrate(p,folder(pid))
            soundtrack(p,folder(pid))
            extras(p,folder(pid))
            p.status="rendering";db.commit()
        await asyncio.to_thread(render_task,pid)
    except Exception as exc:
        with Session() as db:
            p=get(db,pid);p.status="failed";p.error=str(getattr(exc,"detail",exc))[:1000];db.commit()

@app.post("/api/projects/{pid}/produce",status_code=202)
def produce(pid:str,bg:BackgroundTasks):
    with Session() as db:
        p=get(db,pid)
        if p.status in ("planning","producing","rendering"):raise HTTPException(409,"Production already running")
        p.status="producing";p.error="";db.commit()
    bg.add_task(produce_task,pid)
    return {"status":"producing"}
