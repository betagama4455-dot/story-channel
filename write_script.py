import json, os, re, time, urllib.request

topic = open("topic.txt", encoding="utf-8").read().strip()
prompt = f"""विषय: {topic}
इस पर हिंदी में बच्चों-बड़ों के लिए रोचक कहानी वाली वीडियो स्क्रिप्ट लिखो, लगभग 12 संवाद।
पहली लाइन में रहस्य या झटका हो। तथ्य सही हों, जो पक्का न हो वो मत लिखो।
किरदार सिर्फ़: सूत्रधार, बच्ची, दादा।
हर लाइन ठीक इस रूप में हो, और कुछ मत लिखो:
नाम (english voice style) [effect]: संवाद
[effect] ज़रूरत हो तभी, और सिर्फ़ [गरज], [हवा] या [धड़कन] में से एक।"""

body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode()
for model in ["gemini-flash-latest", "gemini-flash-lite-latest"] * 2:
    try:
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            body, {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"})
        res = json.load(urllib.request.urlopen(req, timeout=180))
        text = "".join(p.get("text", "") for p in res["candidates"][0]["content"]["parts"])
        lines = [l.replace("*", "").strip() for l in text.splitlines()]
        lines = [l for l in lines if re.match(r"(सूत्रधार|बच्ची|दादा)[^:]*:\s*\S", l)]
        if len(lines) < 4:
            raise ValueError("script too short")
        open("script.txt", "w", encoding="utf-8").write("\n".join(lines) + "\n")
        print("\n".join(lines))
        break
    except Exception as e:
        print("Error:", model, e)
        time.sleep(30)
else:
    raise SystemExit("Script not created")
