"""Interactive Google Calendar adapter for the custom Windows clients."""
import datetime as dt
import hashlib, json, os, subprocess, sys, threading, time, uuid
import shutil
from smoothorbit.ledger import Ledger, content
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import Tk, Label, Entry, Button, messagebox

DEFAULT_ROOT = Path(os.environ["LOCALAPPDATA"]) / "SmoothOrbit"
ROOT = Path(os.environ.get("SMOOTHORBIT_HOME", DEFAULT_ROOT))
APP_ROOT = Path(__file__).resolve().parents[1]
EPOCH = dt.datetime(1970,1,1)
ZONE = dt.timezone(dt.timedelta(hours=5, minutes=30))
SCOPE = ["https://www.googleapis.com/auth/calendar.events.owned", "https://www.googleapis.com/auth/calendar.calendars.readonly"]

def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    temp.replace(path)

def login():
    import win32crypt
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    token = ROOT / "token.dpapi"
    if token.exists():
        data = win32crypt.CryptUnprotectData(token.read_bytes(),None,None,None,0)[1]
        creds = Credentials.from_authorized_user_info(json.loads(data), SCOPE)
    else:
        flow = InstalledAppFlow.from_client_secrets_file(str(ROOT/"client.json"), SCOPE)
        creds = flow.run_local_server(host="127.0.0.1", port=0, prompt="consent")

    service = build("calendar","v3",credentials=creds,cache_discovery=False)
    owner = service.calendars().get(calendarId="primary", fields="id").execute()["id"]
    account = ROOT / "account.json"
    if account.exists() and json.loads(account.read_text(encoding="utf8")) != owner:
        raise ValueError("This ledger belongs to another calendar")
    save(account, owner)
    encrypted = win32crypt.CryptProtectData(creds.to_json().encode(),None,None,None,None,0)
    temp = token.with_suffix(".new")
    temp.write_bytes(encrypted)
    temp.replace(token)
    return service.events()

def seconds(value):
    stamp = dt.datetime.fromisoformat(value.get("dateTime") or value["date"])
    if stamp.tzinfo:
        stamp = stamp.astimezone(ZONE).replace(tzinfo=None)
    return int((stamp-EPOCH).total_seconds())

def snapshot(api):
    now = dt.datetime.now(ZONE)
    page = None
    rows = []
    while True:
        result = api.list(calendarId="primary",singleEvents=True,showDeleted=False,
            timeMin=(now-dt.timedelta(days=60)).isoformat(),
            timeMax=(now+dt.timedelta(days=366)).isoformat(),pageToken=page,
            maxResults=2500,fields="nextPageToken,items(id,summary,start,end,etag,status)").execute()
        for item in result.get("items",[]):
            if item.get("status") == "cancelled": continue
            rows.append(dict(id=item["id"],title=item.get("summary","(Untitled)"),
                start=seconds(item["start"]),end=seconds(item["end"]),
                all_day="date" in item["start"],etag=item["etag"]))
        page = result.get("nextPageToken")
        if not page: return sorted(rows,key=lambda r:(r["start"],r["id"]))

def payload(title,start,end):
    if not title.strip(): raise ValueError("Enter a title.")
    result = {"summary":title.strip()}
    if (len(start)==10) != (len(end)==10): raise ValueError("Use matching date formats.")
    for key,value in (("start",start),("end",end)):
        if len(value)==10:
            result[key]={"date":dt.date.fromisoformat(value).isoformat()}
        else:
            stamp=dt.datetime.fromisoformat(value)
            if stamp.tzinfo: raise ValueError("Use local IST times.")
            result[key]={"dateTime":stamp.replace(tzinfo=ZONE).isoformat(),"timeZone":"Asia/Kolkata"}
    if seconds(result["end"])<=seconds(result["start"]): raise ValueError("End must follow start.")
    return result

def commit(api,row,body):
    if "id" not in row:
        if body is None: raise ValueError("No event selected")
        return api.insert(calendarId="primary",body=dict(body,id=row["new_id"])).execute()
    args=dict(calendarId="primary",eventId=row["id"])
    request=api.delete(**args) if body is None else api.patch(**args,body=body)
    request.headers["If-Match"]=row["etag"]
    return request.execute()

def editor(row):
    root=Tk()
    root.title("SmoothOrbit · Event editor (IST)")
    root.attributes("-topmost",True)
    fmt="%Y-%m-%d" if row["all_day"] else "%Y-%m-%d %H:%M:%S"
    key = row.get("id") or uuid.uuid4().hex
    end=row.get("end",row["start"]+(86400 if row["all_day"] else 3600))
    values=[row["title"]]+[(EPOCH+dt.timedelta(seconds=s)).strftime(fmt) for s in (row["start"],end)]
    boxes=[]
    for i,label in enumerate(["Title","Start","End (exclusive)"]):
        Label(root,text=label).grid(row=i,column=0,padx=10)
        box=Entry(root,width=48)
        box.insert(0,values[i])
        box.grid(row=i,column=1,padx=12,pady=8)
        boxes.append(box)
    def act(delete=False):
        try:
            if delete and not messagebox.askyesno("Google Calendar","Delete this event from the synced calendars?"): return
            value = None
            if not delete:
                body = payload(*(b.get() for b in boxes))
                value = dict(title=body["summary"], start=seconds(body["start"]),
                             end=seconds(body["end"]), all_day="date" in body["start"])
            save(ROOT/(uuid.uuid4().hex+".delta"), {"id":key,"base":row.get("rev",0),"value":value})
            root.destroy()
        except ValueError as exc: messagebox.showerror("Check event",str(exc))
        except Exception as exc:
            messagebox.showerror("Calendar",f"Could not confirm change ({getattr(exc,'status_code',type(exc).__name__)}). Check Google Calendar and reopen the event.")
    Button(root,text="Save",command=act).grid(row=3,column=1,pady=10)
    if "id" in row: Button(root,text="Delete",command=lambda:act(True)).grid(row=3,column=0)
    root.mainloop()


def as_body(row):
    fmt = "%Y-%m-%d" if row["all_day"] else "%Y-%m-%d %H:%M:%S"
    return payload(row["title"], *((EPOCH + dt.timedelta(seconds=row[k])).strftime(fmt)
                                    for k in ("start", "end")))


def fetch(api, key):
    try:
        item = api.get(calendarId="primary", eventId=key).execute()
    except Exception as exc:
        if getattr(exc, "status_code", 0) in (404, 410):
            return None, None
        raise
    if item.get("status") == "cancelled":
        return None, None
    return dict(title=item.get("summary", "(Untitled)"), start=seconds(item["start"]),
                end=seconds(item["end"]), all_day="date" in item["start"]), item["etag"]


def pull_single_events(book, api):
    # Google expands recurring series for the two apps separately. Standalone
    # events have no date cutoff. Save the cursor only after the last page.
    book.db.execute("create table if not exists cursor(token text)")
    cursor = book.db.execute("select token from cursor").fetchone()
    args = dict(calendarId="primary", singleEvents=False, showDeleted=True, maxResults=2500,
                fields="nextPageToken,nextSyncToken,items(id,summary,start,end,etag,status,recurrence,recurringEventId)")
    if cursor:
        args["syncToken"] = cursor[0]
    full_ids = set()
    while True:
        try:
            page = api.list(**args).execute()
        except Exception as exc:
            if getattr(exc, "status_code", 0) == 410 and "syncToken" in args:
                args.pop("syncToken")
                args.pop("pageToken", None)
                cursor = None
                continue
            raise
        for item in page.get("items", []):
            key = item["id"]
            full_ids.add(key)
            if item.get("status") == "cancelled":
                if book.get(key):
                    book.remote(key, None, None)
            elif not item.get("recurrence") and not item.get("recurringEventId"):
                value = dict(title=item.get("summary", "(Untitled)"), start=seconds(item["start"]),
                             end=seconds(item["end"]), all_day="date" in item["start"])
                book.remote(key, value, item["etag"])
        if not page.get("nextPageToken"):
            if not cursor:
                for old in list(book.db.execute("select id from events where etag is not null and dirty=0")):
                    if old["id"] not in full_ids:
                        value, tag = fetch(api, old["id"])
                        book.remote(old["id"], value, tag)
            with book.db:
                book.db.execute("delete from cursor")
                book.db.execute("insert into cursor values (?)", (page["nextSyncToken"],))
            return
        args["pageToken"] = page["nextPageToken"]


def cloud_cycle(book, api):
    # One writer owns the remote API. Local commits may arrive during a request.
    for old in list(book.db.execute("select * from events where dirty order by rowid")):
        key = old["id"]
        value = json.loads(old["data"]) if old["data"] else None
        tag = old["etag"]
        try:
            if value is None and tag is None:
                _, tag = fetch(api, key)
            if value or tag:
                result = commit(api, {"id":key, "etag":tag} if tag else {"new_id":key},
                                as_body(value) if value else None)
                tag = result.get("etag") if value else None
        except Exception as exc:
            if getattr(exc, "status_code", 0) not in (404, 409, 410, 412):
                raise
            other, tag = fetch(api, key)
            if other != value:
                book.remote(key, other, tag)
                continue
        with book.db:
            book.db.execute("update events set etag=?, dirty=(rev != ?) where id=?",
                            (tag, old["rev"], key))
    pull_single_events(book, api)
    seen = set()
    for row in snapshot(api):
        seen.add(row["id"])
        book.remote(row["id"], row, row["etag"])
    # Absence from a bounded listing cannot establish deletion.
    for old in list(book.db.execute("select id from events where etag is not null and dirty=0")):
        if old["id"] not in seen and "_" in old["id"]:
            value, tag = fetch(api, old["id"])
            book.remote(old["id"], value, tag)


def cloud(stop, wake, status):
    book = Ledger(ROOT/"events.sqlite")
    api = None
    while not stop.is_set():
        try:
            if not (ROOT/"client.json").exists() and not (ROOT/"token.dpapi").exists():
                status[0] = "Waiting for Google OAuth client"
            else:
                status[0] = "Contacting Google"
                api = api or login()
                cloud_cycle(book, api)
                status[0] = "Synced " + dt.datetime.now(ZONE).strftime("%H:%M IST")
        except Exception as exc:
            status[0] = "Google paused: " + type(exc).__name__ + " " + str(getattr(exc,"status_code",""))
        wake.wait(30)
        wake.clear()
    book.db.close()


def migrate_smooth(book):
    path = Path(os.environ.get("SMOOTH_HOME", Path(os.environ["LOCALAPPDATA"])/"Smooth"))/"events.json"
    if path.exists():
        edits = []
        for i, event in enumerate(json.loads(path.read_text(encoding="utf-8-sig"))):
            key = uuid.uuid5(uuid.NAMESPACE_URL, f"smooth/{i}/{event['title']}/{event['start']}").hex
            start = event["start"]
            day = start % 86400 == 0
            edits.append(dict(id=key, base=0, value=dict(title=event["title"], start=start,
                              end=start+(86400 if day else 3600), all_day=day)))
        book.apply("legacy-smooth-v1", edits)


def publish(book):
    rows = book.rows()
    path = ROOT/"events.json"
    encoded = json.dumps(rows, ensure_ascii=False)
    if not path.exists() or path.read_text(encoding="utf8") != encoded:
        save(path, rows)


def process(book, wake):
    pending = ROOT/"win.pending"
    if pending.exists():
        batch = json.loads(pending.read_text(encoding="utf-8-sig"))
        ack = ROOT/"win.ack"
        if not ack.exists() or json.loads(ack.read_text()) != batch["receipt"]:
            book.apply(batch["receipt"], batch["edits"])
            publish(book)
            save(ack, batch["receipt"])
            wake.set()
    for path in sorted(ROOT.glob("*.delta")):
        book.apply(path.name, [json.loads(path.read_text(encoding="utf-8-sig"))])
        path.unlink()
        wake.set()
    publish(book)
    for path in sorted(ROOT.glob("*.request")):
        row = json.loads(path.read_text(encoding="utf-8-sig"))
        if row.get("create"):
            key = uuid.uuid5(uuid.NAMESPACE_URL, path.name).hex
            row["end"] = row["start"] + (86400 if row["all_day"] else 3600)
            book.apply(path.name, [dict(id=key, base=0, value=row)])
            wake.set()
        else:
            if "id" in row:
                old = book.get(row["id"])
                if not old or not old["data"]:
                    continue_if_new = time.time() - path.stat().st_mtime < 6
                    if continue_if_new:
                        continue
                    path.unlink()
                    continue
                row = dict(json.loads(old["data"]), id=old["id"], rev=old["rev"])
            command = [sys.executable]
            if not getattr(sys, "frozen", False):
                command.append(str(APP_ROOT / "bridge.py"))
            subprocess.Popen([*command, "--editor", json.dumps(row)],
                             creationflags=subprocess.CREATE_NO_WINDOW)
        path.unlink()


def launch_clients():
    frozen = getattr(sys, "frozen", False)
    if frozen:
        from ctypes import windll

        root = Path(sys.executable).parent / "clients"
        clients = (root / "WinOrbit/WinOrbit.exe", root / "smooth.exe")
        # Keep the packaged Python DLL search path out of the desktop clients.
        windll.kernel32.SetDllDirectoryW(None)
    else:
        clients = (APP_ROOT / "build/WinOrbit/WinOrbit.exe",
                   APP_ROOT / "smooth/target/release/smooth.exe")
    try:
        for path in clients:
            args = ["--startup"] if path.stem == "WinOrbit" else []
            subprocess.Popen([str(path), *args], cwd=path.parent)
    finally:
        if frozen:
            windll.kernel32.SetDllDirectoryW(sys._MEIPASS)


def prepare_data_dir(root, legacy):
    import msvcrt
    if not root.exists() and legacy.is_dir():
        with (legacy / "lock").open("a+b") as lock:
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise OSError("Quit the previous calendar bridge before starting SmoothOrbit.") from exc
            if not root.exists():
                with TemporaryDirectory(dir=root.parent) as temp:
                    staging = Path(temp) / "data"
                    shutil.copytree(legacy, staging, ignore=shutil.ignore_patterns("lock", "*-shm"))
                    staging.rename(root)
    root.mkdir(parents=True, exist_ok=True)


def main():
    import msvcrt
    if "--editor" in sys.argv:
        editor(json.loads(sys.argv[-1]))
        return
    # Only the default location upgrades automatically. Custom homes stay explicit.
    legacy = DEFAULT_ROOT.with_name("DJCalendar") if ROOT == DEFAULT_ROOT else ROOT
    try:
        prepare_data_dir(ROOT, legacy)
    except OSError as exc:
        if "--prepare-data" in sys.argv:
            raise
        messagebox.showerror("SmoothOrbit", f"Could not prepare the data folder.\n\n{exc}")
        return
    if "--prepare-data" in sys.argv:
        return
    if getattr(sys, "frozen", False) or "--launch" in sys.argv:
        try:
            launch_clients()
        except OSError as exc:
            messagebox.showerror("SmoothOrbit", f"Could not start a bundled app.\n\n{exc}")
            return
    lock = open(ROOT/"lock", "a+b")
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        return
    import pystray
    from PIL import Image, ImageDraw

    book = Ledger(ROOT/"events.sqlite")
    migrate_smooth(book)
    publish(book)
    stop, wake = threading.Event(), threading.Event()
    status = ["Local sync active"]
    icon_image = Image.new("RGB", (64,64), "#174d57")
    pen = ImageDraw.Draw(icon_image)
    pen.rectangle((12,15,52,51), outline="white", width=4)
    pen.line((12,25,52,25), fill="white", width=4)
    def quit_bridge(icon):
        stop.set()
        wake.set()
        icon.stop()
    icon = pystray.Icon("SmoothOrbit", icon_image, "SmoothOrbit", pystray.Menu(
        pystray.MenuItem(lambda _: status[0], None, enabled=False),
        pystray.MenuItem("Sync now", lambda: wake.set()), pystray.MenuItem("Quit bridge", quit_bridge)))
    threading.Thread(target=icon.run, daemon=True).start()
    threading.Thread(target=cloud, args=(stop,wake,status), daemon=True).start()
    while not stop.is_set():
        try:
            process(book,wake)
            icon.title = "SmoothOrbit · " + status[0]
        except Exception as exc:
            icon.title = "SmoothOrbit · Local sync paused: " + type(exc).__name__
        stop.wait(0.75)


if __name__ == "__main__":
    main()
