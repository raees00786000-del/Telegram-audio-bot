import gc
import json
import os
import subprocess
import time
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
4. Neeche `while True:` se pehle (`set_bot_commands()` ke baad) ye code chipka do:
   ```python
   class HealthHandler(BaseHTTPRequestHandler):

     def do_GET(self):
       self.send_response(200)
       self.end_headers()
       self.wfile.write(b"OK")

     def log_message(self, format, *args):
       return


   def start_health_server():
     port = int(os.environ.get("PORT", "10000"))
     server = HTTPServer(("0.0.0.0", port), HealthHandler)
     threading.Thread(target=server.serve_forever, daemon=True).start()


   start_health_server()
import urllib.parse
import urllib.request

TOKEN = os.environ.get("BOT_TOKEN", "").strip()
BASE = f"https://api.telegram.org/bot{TOKEN}"
CACHE_FILE = "last_results.json"
DATA_FILE = "user_data.json"
MAX_AUDIO_BYTES = 45 * 1024 * 1024


def send_reply(chat_id, text, reply_markup=None):
  try:
    payload = {"chat_id": chat_id, "text": text}
    if reply_markup is not None:
      payload["reply_markup"] = json.dumps(reply_markup, ensure_ascii=False)
    data = urllib.parse.urlencode(payload).encode("utf-8")
    req = urllib.request.Request(f"{BASE}/sendMessage", data=data, method="POST")
    with urllib.request.urlopen(req, timeout=20) as sr:
      return json.loads(sr.read().decode()).get("ok", False)
  except Exception as e:
    print("send_reply error:", e)
    return False


def set_bot_commands():
  commands = [
      {"command": "start", "description": "Main menu dekho"},
      {"command": "playlist", "description": "Playlist banao ya chalao"},
      {"command": "next", "description": "Playlist ka agla track chalao"},
      {"command": "profile", "description": "Profile aur favourite songs dekho"},
      {"command": "fav", "description": "Current song ko favourite mein jodo"},
      {"command": "help", "description": "Hinglish guide dekho"},
  ]
  try:
    data = urllib.parse.urlencode({
        "commands": json.dumps(commands, ensure_ascii=False)
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE}/setMyCommands", data=data, method="POST"
    )
    with urllib.request.urlopen(req, timeout=15) as r:
      print("3-line command menu set:", json.loads(r.read().decode()).get("ok"))
  except Exception as e:
    print("setMyCommands error:", e)


def answer_callback(callback_query_id, text=""):
  try:
    data = urllib.parse.urlencode({
        "callback_query_id": callback_query_id,
        "text": text,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE}/answerCallbackQuery", data=data, method="POST"
    )
    with urllib.request.urlopen(req, timeout=10) as r:
      r.read()
  except Exception:
    pass


def send_audio_file(chat_id, file_path, title):
  file_size = os.path.getsize(file_path)
  if file_size > MAX_AUDIO_BYTES:
    return "TOO_LARGE"

  boundary = "----BotAudioBoundary7MA4YWxkTrZu0gW"
  with open(file_path, "rb") as f:
    file_bytes = f.read()

  filename = os.path.basename(file_path)
  header = (
      f"--{boundary}\r\n"
      f'Content-Disposition: form-data; name="chat_id"\r\n\r\n'
      f"{chat_id}\r\n"
      f"--{boundary}\r\n"
      f'Content-Disposition: form-data; name="title"\r\n\r\n'
      f"{title[:60]}\r\n"
      f"--{boundary}\r\n"
      f'Content-Disposition: form-data; name="audio"; filename="{filename}"\r\n'
      f"Content-Type: audio/mpeg\r\n\r\n"
  ).encode("utf-8")
  footer = f"\r\n--{boundary}--\r\n".encode("utf-8")

  req = urllib.request.Request(
      f"{BASE}/sendAudio",
      data=header + file_bytes + footer,
      headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
      method="POST",
  )
  del file_bytes
  gc.collect()

  with urllib.request.urlopen(req, timeout=60) as r:
    res = json.loads(r.read().decode())
    return "OK" if res.get("ok") else "FAIL"


def format_duration(seconds):
  if not seconds:
    return "N/A"
  seconds = int(seconds)
  mins, secs = divmod(seconds, 60)
  hours, mins = divmod(mins, 60)
  if hours > 0:
    return f"{hours}:{mins:02d}:{secs:02d}"
  return f"{mins}:{secs:02d}"


def get_options(query_text, limit=6):
  cmd = [
      "yt-dlp",
      f"ytsearch{limit}:{query_text}",
      "--dump-single-json",
      "--flat-playlist",
      "--no-warnings",
  ]
  proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
  if proc.returncode != 0 or not proc.stdout:
    return []
  data = json.loads(proc.stdout)
  entries = data.get("entries", [])[:limit]
  options = []
  for item in entries:
    title = item.get("title", "Untitled")
    dur = format_duration(item.get("duration"))
    url = item.get("webpage_url") or item.get("url")
    if url and not str(url).startswith("http"):
      url = f"https://www.youtube.com/watch?v={url}"
    options.append({"title": title, "duration": dur, "url": url})
  return options


def download_light_audio(url, out_prefix="temp_track"):
  for old in os.listdir("."):
    if old.startswith(out_prefix):
      try:
        os.remove(old)
      except Exception:
        pass

  cmd = [
      "yt-dlp",
      "-f",
      "bestaudio[abr<=128]/bestaudio/worst",
      "--no-playlist",
      "--no-warnings",
      "-o",
      f"{out_prefix}.%(ext)s",
      url,
  ]
  proc = subprocess.run(cmd, capture_output=True, text=True, timeout=75)
  if proc.returncode != 0:
    return None

  for fname in os.listdir("."):
    if fname.startswith(out_prefix):
      return fname
  return None


def load_json(path, default):
  if os.path.exists(path):
    try:
      with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
    except Exception:
      return default
  return default


def save_json(path, data):
  try:
    with open(path, "w", encoding="utf-8") as f:
      json.dump(data, f, ensure_ascii=False)
  except Exception:
    pass


def build_buttons_keyboard(options):
  rows = []
  for idx, opt in enumerate(options):
    label = f"• {opt['duration']} • {opt['title']}"
    if len(label) > 58:
      label = label[:55] + "..."
    rows.append([{"text": label, "callback_data": f"pick:{idx}"}])
  return {"inline_keyboard": rows}


def deliver_track(chat_id, track):
  send_reply(chat_id, f"Audio bhej raha hoon: {track['title']}...")
  audio_file = download_light_audio(track["url"])
  if not audio_file:
    send_reply(chat_id, "Is track ki audio abhi nahi aa paayi.")
    return False

  try:
    status = send_audio_file(chat_id, audio_file, track["title"])
    if status == "TOO_LARGE":
      send_reply(chat_id, "Ye file badi hai, koi aur track try karo.")
      return False
    if status == "FAIL":
      send_reply(chat_id, "Audio bhejne mein dikkat aayi.")
      return False
    return True
  finally:
    if os.path.exists(audio_file):
      try:
        os.remove(audio_file)
      except Exception:
        pass
    gc.collect()


def ensure_user(store, uid):
  store.setdefault(
      uid,
      {
          "playlists": {},
          "favorites": [],
          "last_track": None,
          "active": None,
      },
  )
  store[uid].setdefault("playlists", {})
  store[uid].setdefault("favorites", [])
  store[uid].setdefault("last_track", None)
  store[uid].setdefault("active", None)


if not TOKEN:
  raise RuntimeError("BOT_TOKEN environment variable set nahi hai.")

cache = load_json(CACHE_FILE, {})
store = load_json(DATA_FILE, {})
set_bot_commands()
offset = None
print("Bot taiyar hai!")

while True:
  try:
    url = f"{BASE}/getUpdates?timeout=5"
    if offset is not None:
      url += f"&offset={offset}"

    with urllib.request.urlopen(url, timeout=12) as r:
      updates = json.loads(r.read().decode())

    for item in updates.get("result", []):
      offset = item["update_id"] + 1

      cb = item.get("callback_query")
      if cb:
        cb_id = cb.get("id")
        data_str = cb.get("data", "")
        msg = cb.get("message", {})
        chat_id = msg.get("chat", {}).get("id")

        if data_str.startswith("pick:") and chat_id:
          try:
            idx = int(data_str.split(":", 1)[1])
          except Exception:
            idx = -1

          uid = str(chat_id)
          ensure_user(store, uid)
          user_opts = cache.get(uid, [])
          if 0 <= idx < len(user_opts):
            chosen = user_opts[idx]
            store[uid]["last_track"] = chosen
            save_json(DATA_FILE, store)

            answer_callback(cb_id, "Audio laa raha hoon...")
            deliver_track(chat_id, chosen)
          else:
            answer_callback(cb_id, "Pehle naam likh kar search karo.")
        continue

      msg = item.get("message", {})
      chat_id = msg.get("chat", {}).get("id")
      text = msg.get("text", "").strip()

      if not chat_id or not text:
        continue

      uid = str(chat_id)
      ensure_user(store, uid)

      if text == "/start":
        send_reply(
            chat_id,
            "MAIN MENU\n\n"
            "Bas kisi song, nasheed, qawwali ya baat ka naam likho—buttons aa"
            " jayenge!\n\n"
            "/playlist new <naam> — Playlist banao\n"
            "/playlist add <naam> — Current track playlist mein jodo\n"
            "/playlist show <naam> — Playlist dekho\n"
            "/playlist play <naam> — Playlist chalao\n"
            "/next — Agla track chalao\n"
            "/fav — Current track favourite mein jodo\n"
            "/profile — Profile aur favourite songs dekho\n"
            "/help — Hinglish madad",
        )

      elif text == "/help":
        send_reply(
            chat_id,
            "HINGLISH HELP\n\n"
            "- Seedha naam likho aur button tap karo.\n"
            "- /playlist new <naam> se playlist banao, /playlist add <naam> se"
            " track jodo.\n"
            "- /playlist play <naam> se chalao aur /next se agle track par"
            " jao.\n"
            "- /fav se favourite mein jodo aur /profile se dekho.",
        )

      elif text == "/fav" or text == "/profile add":
        last_tr = store[uid].get("last_track")
        if not last_tr:
          send_reply(
              chat_id, "Pehle koi track chun kar chalao, fir /fav bhejo."
          )
        else:
          favs = store[uid]["favorites"]
          already = any(x.get("url") == last_tr.get("url") for x in favs)
          if already:
            send_reply(
                chat_id, f"'{last_tr['title']}' pehle se favourite mein hai."
            )
          else:
            favs.append(last_tr)
            save_json(DATA_FILE, store)
            send_reply(
                chat_id, f"'{last_tr['title']}' ko favourite songs mein joda!"
            )

      elif text == "/profile":
        favs = store[uid]["favorites"]
        pl_count = len(store[uid]["playlists"])
        lines = [
            "TUMHARI PROFILE\n",
            f"Total Playlists: {pl_count}",
            f"Favourite Songs: {len(favs)}\n",
        ]
        if favs:
          for i, tr in enumerate(favs, start=1):
            lines.append(f"{i}. {tr['title']} [{tr['duration']}]")
        else:
          lines.append(
              "Abhi koi favourite song nahi hai. Track chalane ke baad /fav"
              " bhejo."
          )
        send_reply(chat_id, "\n".join(lines))

      elif text.startswith("/playlist"):
        parts = text.split(maxsplit=2)
        sub = parts[1].lower() if len(parts) >= 2 else ""
        pl_name = parts[2].strip() if len(parts) >= 3 else ""
        playlists = store[uid]["playlists"]

        if sub == "new" and pl_name:
          if pl_name not in playlists:
            playlists[pl_name] = []
            save_json(DATA_FILE, store)
          send_reply(chat_id, f"Playlist '{pl_name}' taiyar hai.")

        elif sub == "add" and pl_name:
          last_tr = store[uid].get("last_track")
          if not last_tr:
            send_reply(chat_id, "Pehle koi track chun kar chalao, fir add karo.")
          else:
            playlists.setdefault(pl_name, []).append(last_tr)
            save_json(DATA_FILE, store)
            send_reply(chat_id, f"'{last_tr['title']}' ko '{pl_name}' mein joda.")

        elif sub == "show" and pl_name:
          tracks = playlists.get(pl_name, [])
          if not tracks:
            send_reply(chat_id, f"Playlist '{pl_name}' khali hai ya mili nahi.")
          else:
            lines = [f"Playlist '{pl_name}' ({len(tracks)} tracks):\n"]
            for i, tr in enumerate(tracks, start=1):
              lines.append(f"{i}. {tr['title']} [{tr['duration']}]")
            send_reply(chat_id, "\n".join(lines))

        elif sub == "play" and pl_name:
          tracks = playlists.get(pl_name, [])
          if not tracks:
            send_reply(chat_id, f"Playlist '{pl_name}' mein koi track nahi hai.")
          else:
            store[uid]["active"] = {"name": pl_name, "index": 0}
            save_json(DATA_FILE, store)
            deliver_track(chat_id, tracks[0])

        else:
          names = ", ".join(playlists.keys()) if playlists else "Abhi koi nahi"
          send_reply(
              chat_id,
              f"Tumhari playlists: {names}\n\n"
              "Use karne ka tareeka:\n"
              "/playlist new <naam>\n"
              "/playlist add <naam>\n"
              "/playlist show <naam>\n"
              "/playlist play <naam>",
          )

      elif text == "/next":
        active = store[uid].get("active")
        if not active:
          send_reply(chat_id, "Pehle /playlist play <naam> se playlist chalao.")
        else:
          pl_name = active["name"]
          tracks = store[uid]["playlists"].get(pl_name, [])
          next_idx = active["index"] + 1
          if next_idx < len(tracks):
            active["index"] = next_idx
            save_json(DATA_FILE, store)
            deliver_track(chat_id, tracks[next_idx])
          else:
            send_reply(chat_id, f"Playlist '{pl_name}' ke sab tracks poore ho gaye.")

      else:
        query_text = (
            text.replace("/play", "", 1).strip()
            if text.startswith("/play")
            else text
        )
        if not query_text:
          send_reply(chat_id, "Koi naam likho! Jaise: Nusrat Fateh Ali khan")
        else:
          options = get_options(query_text, limit=6)
          if options:
            cache[uid] = options
            save_json(CACHE_FILE, cache)
            kb = build_buttons_keyboard(options)
            send_reply(chat_id, f"🔎 {query_text}", reply_markup=kb)
          else:
            send_reply(chat_id, "Abhi results nahi mil paaye.")

    time.sleep(1)

  except Exception as e:
    print("Error aaya:", e)
    gc.collect()
    time.sleep(3)
