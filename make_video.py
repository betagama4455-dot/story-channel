import asyncio, subprocess, array, textwrap, os
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1280, 720, 24
FONT = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf"
# name: (voice, pitch, rate, shirt colour, x position, size)
CAST = {
    "सूत्रधार": ("hi-IN-MadhurNeural", "-6Hz", "-5%", None, 0, 0),
    "बच्ची":   ("hi-IN-SwaraNeural", "+25Hz", "+8%", (209, 71, 122), 390, 0.8),
    "दादा":    ("hi-IN-MadhurNeural", "-22Hz", "-18%", (106, 123, 140), 890, 1.0),
}

async def speak(name, text, out):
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
    lines = [l.split(":", 1) for l in open("script.txt", encoding="utf-8") if ":" in l]
    lines = [(n.strip(), t.strip()) for n, t in lines]
    cast = [n for n in CAST if CAST[n][3] and any(n == a for a, _ in lines)]
    parts = []
    for i, (name, text) in enumerate(lines):
        mp3, mp4 = f"out/{i}.mp3", f"out/{i}.mp4"
        asyncio.run(speak(name, text, mp3))
        a = samples(mp3)
        step = 24000 // FPS
        peak = max(map(abs, a)) or 1
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", mp3, "-c:v", "libx264",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-ac", "2", "-shortest", mp4],
            stdin=subprocess.PIPE)
        for f in range(len(a) // step):
            chunk = a[f * step:(f + 1) * step]
            mouth = min(1, sum(map(abs, chunk)) / len(chunk) / peak * 5)
            ff.stdin.write(frame(cast, name, text, mouth, f / FPS).tobytes())
        ff.stdin.close()
        if ff.wait():
            raise SystemExit("ffmpeg failed")
        parts.append(f"file '{i}.mp4'")
    open("out/list.txt", "w").write("\n".join(parts))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", "out/list.txt",
                    "-c", "copy", "video.mp4"], check=True)

if __name__ == "__main__":
    main()
