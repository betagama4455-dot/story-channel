import asyncio, subprocess, array, textwrap, os, json, base64, time, urllib.request, re
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1280, 720, 24
FONT = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
# name: (voice, pitch, rate, shirt colour, x position, size)
CAST = {
    "सूत्रधार": ("hi-IN-MadhurNeural", "-6Hz", "-5%", None, 0, 0),
    "बच्ची":   ("hi-IN-SwaraNeural", "+25Hz", "+8%", (209, 71, 122), 390, 0.8),
    "दादा":    ("hi-IN-MadhurNeural", "-22Hz", "-18%", (106, 123, 140), 890, 1.0),
}

G_VOICE = {"सूत्रधार": "Charon", "बच्ची": "Leda", "दादा": "Algenib"}
# effect tag in script.txt -> sound made by code (no copyright)
SFX = {
    "[गरज]": "anoisesrc=c=brown:d=2.5:a=0.9,lowpass=f=300,afade=t=out:st=0.6:d=1.9",
    "[हवा]": "anoisesrc=c=pink:d=2.5:a=0.25,bandpass=f=500:w=300,tremolo=f=0.7:d=0.8,afade=t=out:st=1.5:d=1",
    "[धड़कन]": "sine=f=55:d=2.5,volume='if(lt(mod(t,0.8),0.15),3,0)':eval=frame",
}

def gemini(name, style, text, out):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return False
    body = {"contents": [{"role": "user", "parts": [{"text": text,
                "speech_metadata": {"style": style or "natural storytelling"}}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"voice": G_VOICE[name]}}}}
    for model in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"):
        for attempt in range(2):
            try:
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    json.dumps(body).encode(), {"x-goog-api-key": key, "Content-Type": "application/json"})
                res = json.load(urllib.request.urlopen(req, timeout=180))
                data = res["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
                open(out, "wb").write(base64.b64decode(data))
                print("Gemini voice OK:", model)
                return True
            except Exception as e:
                print("Gemini error:", model, e)
                if getattr(e, "code", 0) != 429 or attempt:
                    break
                time.sleep(60)
    return False

async def speak(name, style, text, out):
    if gemini(name, style, text, out):
        return
    print("edge-tts backup voice used")
    import edge_tts
    voice, pitch, rate = CAST[name][:3]
    await edge_tts.Communicate(text, voice, pitch=pitch, rate=rate).save(out)

def samples(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "s16le",
                          "-ac", "1", "-ar", "24000", "-"], capture_output=True, check=True).stdout
    return array.array("h", raw)

def person(d, name, mouth, t, talking):
    _, _, _, shirt, x, s = CAST[name]
    y = 560 + (6 if talking and int(t * 4) % 2 else 0)
    def box(a, b, c, e):
        return [x + a * s, y + b * s, x + c * s, y + e * s]
    d.rounded_rectangle(box(-110, -130, 110, 80), 50, fill=shirt)
    d.ellipse(box(-95, -300, 95, -110), fill=(242, 190, 145))
    hair = (235, 235, 235) if name == "दादा" else (60, 40, 30)
    d.chord(box(-100, -310, 100, -150), 180, 360, fill=hair)
    blink = (t % 3) < 0.12
    for ex in (-35, 35):
        d.ellipse(box(ex - 10, -215 if blink else -228, ex + 10, -210 if blink else -200), fill=(30, 30, 30))
    d.ellipse(box(-30, -170, 30, -162 + mouth * 40), fill=(130, 40, 40))

def frame(cast, who, text, mouth, t):
    img = Image.new("RGB", (W, H), (20, 32, 70))
    d = ImageDraw.Draw(img)
    d.ellipse([1020, 60, 1130, 170], fill=(253, 240, 176))
    d.rectangle([0, 540, W, H], fill=(52, 72, 60))
    for name in cast:
        person(d, name, mouth if name == who else 0, t, name == who)
    z = 1 + 0.06 * min(t / 8, 1)          # slow camera zoom
    cw, ch = W / z, H / z
    img = img.resize((W, H), box=((W - cw) / 2, (H - ch) / 2, (W + cw) / 2, (H + ch) / 2))
    d = ImageDraw.Draw(img)
    lines = textwrap.wrap(text, 55)
    top = H - 40 - 52 * len(lines)
    d.rectangle([0, top - 15, W, H], fill=(0, 0, 0))
    font = ImageFont.truetype(FONT, 38)
    for i, line in enumerate(lines):
        d.text((W / 2, top + 52 * i), line, font=font, fill="white", anchor="ma")
    return img

def main():
    os.makedirs("out", exist_ok=True)
    lines = []
    for raw in open("script.txt", encoding="utf-8"):
        m = re.match(r"\s*([^:(\[]+?)\s*(?:\((.*?)\))?\s*(\[.*?\])?\s*:\s*(.+)", raw)
        if m and m[1] in CAST:
            lines.append((m[1], m[2], m[3], m[4].strip()))
    cast = [n for n in CAST if CAST[n][3] and any(n == l[0] for l in lines)]
    parts = []
    for i, (name, style, fx, text) in enumerate(lines):
        voice, mix, mp4 = f"out/{i}.voice", f"out/{i}.wav", f"out/{i}.mp4"
        asyncio.run(speak(name, style, text, voice))
        delay = 1.0 if fx in SFX else 0.0
        if delay:
            run(["-i", voice, "-f", "lavfi", "-i", SFX[fx], "-filter_complex",
                 "[0]aresample=44100,adelay=1000:all=1[v];[1]aresample=44100[f];[v][f]amix=duration=longest:normalize=0", mix])
        else:
            run(["-i", voice, "-ar", "44100", mix])
        a = array.array("h", [0] * int(24000 * delay)) + samples(voice)
        total = max(len(a), len(samples(mix)))
        a.extend([0] * (total - len(a) + 24000 // 3))     # short pause
        step = 24000 // FPS
        peak = max(map(abs, a)) or 1
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", mix, "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-af", "apad", "-shortest", mp4],
            stdin=subprocess.PIPE)
        for f in range(len(a) // step):
            chunk = a[f * step:(f + 1) * step]
            mouth = min(1, sum(map(abs, chunk)) / len(chunk) / peak * 5)
            img = frame(cast, name, text, mouth, f / FPS)
            if fx == "[गरज]" and (f < 3 or 6 <= f < 9):    # lightning flash
                img = Image.blend(img, Image.new("RGB", (W, H), "white"), 0.7)
            ff.stdin.write(img.tobytes())
        ff.stdin.close()
        if ff.wait():
            raise SystemExit("ffmpeg failed")
        parts.append(f"file '{i}.mp4'")
    open("out/list.txt", "w").write("\n".join(parts))
    run(["-f", "concat", "-i", "out/list.txt", "-c", "copy", "out/joined.mp4"])
    # soft mystery music made by code
    music = ("aevalsrc='0.05*(sin(2*PI*110*t)+sin(2*PI*130.8*t)+sin(2*PI*164.8*t))"
             "*(0.6+0.4*sin(2*PI*0.15*t))':s=44100")
    run(["-i", "out/joined.mp4", "-f", "lavfi", "-i", music, "-filter_complex",
         "[0:a][1:a]amix=duration=first:normalize=0[a]", "-map", "0:v", "-map", "[a]",
         "-c:v", "copy", "-c:a", "aac", "video.mp4"])

def run(args):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + args, check=True)

if __name__ == "__main__":
    main()
