#!/usr/bin/env python3
# CK-NEXUS local control server — รันใน Termux ผูกที่ 127.0.0.1 เท่านั้น
# ใช้ gh ที่ล็อกอินไว้แล้ว ไม่รับ/ไม่เก็บ token ใด ๆ
# เริ่มแบบจำลอง:  python ck_server.py        เริ่มแบบส่งจริง:  DRY=0 python ck_server.py
import json, os, re, subprocess, threading, time, secrets, http.server, datetime

OWNER = os.environ.get("CK_OWNER", "spinlnw10-art")
REPO = os.environ.get("CK_REPO", "ck-nexus")
DRY = os.environ.get("DRY", "1") != "0"
PORT = int(os.environ.get("PORT", "8080"))
EVERY = int(os.environ.get("CK_EVERY", "600"))
TOKEN = secrets.token_urlsafe(24)
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = {"time": None, "errors": {}, "cards": [], "preview": {}}
LOG = []
LOCK = threading.Lock()
R = "repos/%s/%s" % (OWNER, REPO)


def gh(args, method=None, inp=None):
    cmd = ["gh", "api"] + (["-X", method] if method else []) + args
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=90, input=inp)
    if p.returncode:
        raise RuntimeError(p.stderr.strip()[:160] or "gh error")
    return p.stdout


def one(path):
    return json.loads(gh([path]))


def lines(path, jq):
    out = gh(["--paginate", path, "--jq", jq])
    return [json.loads(x) for x in out.splitlines() if x.strip()]


def age(iso):
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))).days


def refresh():
    cards, err, prev = [], {}, {"label_stale": [], "rerun_failed": []}

    def card(t, v, n="", k="info"):
        cards.append({"t": t, "v": str(v), "n": n, "k": k})

    def safe(name, f):
        try:
            f()
        except Exception as e:
            err[name] = str(e)
            card(name, "ดึงไม่ได้", str(e), "off")

    def repos():
        r = lines("user/repos?affiliation=owner&per_page=100", "{private,fork}")
        pv = sum(1 for x in r if x["private"]); fk = sum(1 for x in r if x["fork"])
        card("Repo ของบัญชี", len(r), "public %d · private %d · fork %d" % (len(r) - pv, pv, fk))

    def branches():
        card("Branch ของ " + REPO, len(lines(R + "/branches?per_page=100", ".[]|.name")), "นับครบทุกหน้า")

    def prs():
        p = lines(R + "/pulls?state=open&per_page=100", ".[]|{number,draft,updated_at}")
        dr = [x for x in p if x["draft"]]
        st = [x["number"] for x in dr if age(x["updated_at"]) > 14]
        prev["label_stale"] = st
        card("Open PR", len(p), "draft %d · draft ค้าง >14 วัน %d" % (len(dr), len(st)), "warn" if st else "info")

    def issues():
        a = one(R)["open_issues_count"]
        q = "repo:%s/%s type:issue state:open" % (OWNER, REPO)
        b = json.loads(gh(["-X", "GET", "search/issues", "-f", "q=" + q]))["total_count"]
        c = len(lines(R + "/issues?state=open&per_page=100", ".[]|select(.pull_request|not)|.number"))
        same = a == b == c
        card("Open Issues (รวม PR / search / นับเอง)", "%s / %s / %s" % (a, b, c),
             "ตรงกัน" if same else "ไม่ตรงกัน ต้องตรวจ Query/Pagination", "ok" if same else "bad")

    def closed():
        d = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
        q = "repo:%s/%s type:issue state:closed closed:>=%s" % (OWNER, REPO, d)
        n = json.loads(gh(["-X", "GET", "search/issues", "-f", "q=" + q]))["total_count"]
        card("Issues ที่ปิดใน 30 วัน", n, "ผิดปกติ ตาม audit เดิม" if n == 0 else "มีการปิดต่อเนื่อง", "warn" if n == 0 else "ok")

    def pr442():
        p = one(R + "/pulls/442")
        card("PR #442", "Draft" if p["draft"] else p["state"], "mergeable=%s (ต้องตรวจเอง)" % p["mergeable"], "warn")

    def runs():
        w = json.loads(gh([R + "/actions/runs?per_page=100"]))
        rs = w["workflow_runs"]
        c = lambda k: sum(1 for x in rs if x["conclusion"] == k)
        prev["rerun_failed"] = [x["id"] for x in rs if x["conclusion"] == "failure"][:10]
        card("Actions 100 run ล่าสุด", "ผ่าน %d · ล้ม %d" % (c("success"), c("failure")),
             "ยกเลิก %d · ตัวอย่าง ไม่ใช่อัตราของทั้งหมด (%s run)" % (c("cancelled"), w["total_count"]), "warn" if c("failure") else "ok")

    def rate():
        r = one("rate_limit")["resources"]["core"]
        card("Rate limit", "%d/%d" % (r["remaining"], r["limit"]), "", "bad" if r["remaining"] < 20 else "ok")

    for n, f in [("Repo", repos), ("Branch", branches), ("PR", prs), ("Issues", issues), ("ปิด 30 วัน", closed),
                 ("PR #442", pr442), ("Actions", runs), ("Rate limit", rate)]:
        safe(n, f)
    for n in ["Webhooks", "Deploy keys", "สิทธิ์ GitHub App", "Secret scanning"]:
        card(n, "ตรวจไม่ได้", "ต้องตรวจเองที่ Settings ห้ามถือว่าผ่าน", "off")
    with LOCK:
        DATA.update({"time": datetime.datetime.now().isoformat(timespec="seconds"), "errors": err, "cards": cards, "preview": prev})


SECRET = re.compile(r"(^|/)(\.env(\..*)?|.*\.pem|id_rsa.*|.*\.keys?)$")
RANK = {"secret": 0, "test": 1, "doc": 2}


def hint(r):
    if "unixepoch" in r:
        return "SQLite เก่าเกินไป: ต้อง SQLite >= 3.38 แล้วรันเทสต์ซ้ำ (ห้ามแก้เทสต์)"
    if "seccomp" in r or "no_new_privs" in r:
        return "sandbox ได้สิทธิ์ไม่พอ: รันใน container ที่สิทธิ์ตามสเปก แล้วรันซ้ำ"
    if "ROUTE_NOT_FOUND" in r or "permission_denied_before_proxy" in r:
        return "Gateway R9: ตรวจ route/permission ก่อนแตะโค้ด"
    if "ROLLED_BACK" in r or "candidate_ready" in r:
        return "Pipeline state ไม่ตรง: ไล่ log ว่าเป็น ENV หรือ CODE"
    if "super(type" in r:
        return "dependency/typing: ตรวจเวอร์ชันแพ็กเกจที่ติดตั้ง"
    return "ยังไม่รู้สาเหตุ: อ่าน traceback แล้วจัดกลุ่ม ENV หรือ CODE"


def scan():
    out = {}

    def bad(p, k, msg, fix):
        out.setdefault(p, []).append({"k": k, "msg": msg, "fix": fix})

    try:
        tr = json.loads(gh([R + "/git/trees/HEAD?recursive=1"]))
    except Exception as e:
        with LOCK:
            DATA["files"] = {"err": str(e)[:160], "list": []}
        return
    paths = [x["path"] for x in tr["tree"] if x["type"] == "blob"]
    for p in paths:
        out.setdefault(p, [])
        if SECRET.search(p):
            bad(p, "secret", "ชื่อไฟล์เสี่ยงมีความลับ (ไม่เปิดค่า)", "สแกนด้วย gitleaks --redact แล้ว rotate key ที่เจอ ห้ามแสดงค่า")
    py, node = "pyproject.toml" in paths, "package.json" in paths
    for p in paths:
        if p.endswith("connect.txt") and py and not node:
            try:
                t = gh(["-H", "Accept: application/vnd.github.raw", R + "/contents/" + p])
                if "npm ci" in t or "npm test" in t:
                    bad(p, "doc", "เอกสารยังสั่ง npm แต่ repo เป็น Python", 'แทนด้วย pip install -e ".[dev]" แล้ว pytest -q (ระบุ Python 3.11, SQLite >= 3.38)')
            except Exception:
                pass
    lg, tl = os.environ.get("CK_LOG", "/tmp/ck-pytest.log"), None
    if os.path.exists(lg):
        txt = open(lg, encoding="utf-8", errors="replace").read()
        tl = {"time": datetime.datetime.fromtimestamp(os.path.getmtime(lg)).isoformat(timespec="seconds")}
        for m in re.finditer(r"^FAILED (\S+?)::(\S+)(?: - (.*))?$", txt, re.M):
            why = m.group(3) or ""
            bad(m.group(1), "test", m.group(2) + (": " + why[:120] if why else ""), hint(why + m.group(2)))
    lst = [{"p": p, "bad": sorted(out[p], key=lambda b: RANK[b["k"]])} for p in sorted(out)]
    with LOCK:
        DATA["files"] = {"list": lst, "time": datetime.datetime.now().isoformat(timespec="seconds"),
                         "testlog": tl, "trunc": bool(tr.get("truncated"))}


def loop():
    while True:
        try:
            refresh()
            scan()
        except Exception as e:
            LOG.append("refresh error: " + str(e))
        time.sleep(EVERY)


def act(aid):
    with LOCK:
        ids = list(DATA["preview"].get(aid, []))
    if not ids:
        return {"ok": False, "msg": "ไม่มีรายการ"}
    done, fail = 0, []
    for i in ids:
        line = "%s %s #%s" % ("[จำลอง]" if DRY else "[จริง]", aid, i)
        try:
            if not DRY:
                if aid == "label_stale":
                    gh(["%s/issues/%s/labels" % (R, i), "-f", "labels[]=needs-decision"], "POST")
                else:
                    gh(["%s/actions/runs/%s/rerun-failed-jobs" % (R, i)], "POST")
            done += 1
            LOG.append(line + " สำเร็จ")
        except Exception as e:
            fail.append(str(i)); LOG.append(line + " ล้มเหลว: " + str(e)); break
    with open(os.path.join(HERE, "ck-actions.log"), "a", encoding="utf-8") as f:
        f.write("\n".join(LOG[-len(ids):]) + "\n")
    return {"ok": not fail, "done": done, "fail": fail, "dry": DRY}


def gate_list(pairs):
    return [{"ok": bool(a), "m": b} for a, b in pairs]


def rel_gates():
    g = []
    try:
        t = gh(["-H", "Accept: application/vnd.github.raw", R + "/contents/RELEASE_STATUS.md"]).upper()
        g.append((not re.search(r"NO[- ]GO", t), "RELEASE_STATUS.md ต้องไม่ระบุ NO-GO"))
    except Exception:
        g.append((False, "อ่าน RELEASE_STATUS.md ไม่ได้"))
    F = DATA.get("files") or {}
    L = F.get("list") or []
    g.append((bool(F.get("testlog")) and not any(b["k"] == "test" for f in L for b in f["bad"]), "ผลเทสต์ล่าสุดต้องไม่มีไฟล์ล้ม (ต้องมี log)"))
    g.append((bool(L) and not any(b["k"] == "secret" for f in L for b in f["bad"]), "สแกนไฟล์แล้วและต้องไม่มีไฟล์เสี่ยงความลับค้างอยู่ (P0)"))
    return g


def pr_gates(n):
    p = json.loads(gh(["%s/pulls/%s" % (R, n)]))
    last = {}
    for x in lines("%s/pulls/%s/reviews?per_page=100" % (R, n), ".[]|{u:.user.login,s:.state}"):
        if x["s"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            last[x["u"]] = x["s"]
    ok = [u for u, st in last.items() if st == "APPROVED" and u != p["user"]["login"]]
    ch = [u for u, st in last.items() if st == "CHANGES_REQUESTED"]
    return [(p["state"] == "open", "PR ยังเปิดอยู่"), (not p["draft"], "ไม่ใช่ Draft"),
            (p["mergeable_state"] == "clean", "พร้อม merge (checks ผ่าน ไม่มี conflict) — ตอนนี้: %s" % p["mergeable_state"]),
            (len(ok) > 0, "ต้องมี approve จากคนอื่นที่ไม่ใช่เจ้าของ PR"), (not ch, "ไม่มีใครขอให้แก้ (changes requested)")]


def inbox_items():
    items, errs = [], []

    def part(name, f):
        try:
            f()
        except Exception as e:
            errs.append(name + ": " + str(e)[:140])

    def notif():
        seen = set()
        for n in json.loads(gh(["notifications?participating=true&per_page=50"]) or "[]"):
            if n["repository"]["full_name"] != OWNER + "/" + REPO or n["subject"]["type"] != "PullRequest":
                continue
            num = n["subject"]["url"].rstrip("/").split("/")[-1]
            if num in seen:
                continue
            seen.add(num)
            try:
                g = pr_gates(num)
            except Exception as e:
                g = [(False, "ตรวจ PR ไม่ได้: " + str(e)[:80])]
            items.append({"key": "merge:" + num, "kind": "merge", "title": "Merge PR #%s — %s" % (num, n["subject"]["title"]),
                          "why": "การแจ้งเตือน GitHub: " + n["reason"], "gates": gate_list(g), "can": all(a for a, _ in g),
                          "detail": "merge ตามวิธี %s" % os.environ.get("CK_MERGE_METHOD", "squash")})

    def deploy():
        rg = None
        for r in json.loads(gh([R + "/actions/runs?status=waiting&per_page=20"]))["workflow_runs"]:
            pend = json.loads(gh(["%s/actions/runs/%s/pending_deployments" % (R, r["id"])]))
            mine = [e for e in pend if e.get("current_user_can_approve")]
            if not mine:
                continue
            rg = rg or rel_gates()
            nm = ", ".join(e["environment"]["name"] for e in mine)
            items.append({"key": "deploy:%s" % r["id"], "kind": "deploy", "title": "อนุมัติ deploy: " + nm,
                          "why": "workflow %s รอการอนุมัติ" % r.get("name", ""), "gates": gate_list(rg), "can": all(a for a, _ in rg),
                          "detail": "run %s · environment %s" % (r["id"], nm), "envs": [e["environment"]["id"] for e in mine]})

    def push():
        d = os.environ.get("CK_REPO_DIR")
        if not (d and os.path.isdir(d)):
            return
        git = lambda *a: subprocess.run(["git", "-C", d] + list(a), capture_output=True, text=True, timeout=60)
        git("fetch", "origin", "main")
        lr = git("rev-list", "--left-right", "--count", "origin/main...HEAD").stdout.split()
        if len(lr) == 2 and int(lr[1]) > 0:
            behind, ahead = int(lr[0]), int(lr[1])
            g = [(os.environ.get("CK_ALLOW_PUSH_MAIN") == "1", "ต้องเปิดเองด้วย CK_ALLOW_PUSH_MAIN=1 (ปิดเป็นค่าเริ่มต้น)"),
                 (behind == 0, "ไม่ล้าหลัง origin/main (fast-forward เท่านั้น)"),
                 (not git("status", "--porcelain").stdout.strip(), "working tree สะอาด")] + rel_gates()[1:]
            items.append({"key": "push:main", "kind": "push", "title": "push main (%d commit)" % ahead,
                          "why": "commit ในเครื่องที่ยังไม่ขึ้น origin/main", "gates": gate_list(g), "can": all(a for a, _ in g),
                          "detail": git("log", "--oneline", "origin/main..HEAD").stdout.strip()[:600]})

    part("แจ้งเตือน", notif); part("deploy", deploy); part("push", push)
    return items, errs


def inbox_loop():
    while True:
        it, errs = inbox_items()
        with LOCK:
            DATA["inbox"] = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "items": it, "errs": errs}
        time.sleep(int(os.environ.get("CK_NOTIFY_EVERY", "60")))


def act_key(key):
    items, _ = inbox_items()
    it = next((x for x in items if x["key"] == key), None)
    if not it:
        return {"ok": False, "msg": "ไม่พบคำขอนี้แล้ว (อาจจัดการไปแล้ว)"}
    if not it["can"]:
        return {"ok": False, "msg": "เงื่อนไขยังไม่ผ่าน", "gates": it["gates"]}
    line = "%s %s" % ("[จำลอง]" if DRY else "[จริง]", key)
    try:
        if not DRY:
            ref = key.split(":")[1]
            if it["kind"] == "merge":
                gh(["%s/pulls/%s/merge" % (R, ref), "-f", "merge_method=" + os.environ.get("CK_MERGE_METHOD", "squash")], "PUT")
            elif it["kind"] == "deploy":
                gh(["%s/actions/runs/%s/pending_deployments" % (R, ref), "--input", "-"], "POST",
                   json.dumps({"environment_ids": it["envs"], "state": "approved", "comment": "approved from ck-nexus"}))
            else:
                q = subprocess.run(["git", "-C", os.environ["CK_REPO_DIR"], "push", "origin", "HEAD:main"], capture_output=True, text=True, timeout=120)
                if q.returncode:
                    raise RuntimeError(q.stderr[-160:])
        LOG.append(line + " สำเร็จ"); res = {"ok": True, "dry": DRY}
    except Exception as e:
        LOG.append(line + " ล้มเหลว: " + str(e)); res = {"ok": False, "msg": str(e)[:160]}
    with open(os.path.join(HERE, "ck-actions.log"), "a", encoding="utf-8") as f:
        f.write(LOG[-1] + "\n")
    return res


class H(http.server.BaseHTTPRequestHandler):
    def _ok(self):
        host = self.headers.get("Host", "")
        org = self.headers.get("Origin")
        good = ("127.0.0.1:%d" % PORT, "localhost:%d" % PORT)
        return host in good and (org is None or org in ("http://" + g for g in good) or org in ["http://" + g for g in good])

    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if not self._ok():
            return self._send(403, "{}")
        if self.path in ("/", "/index.html"):
            html = open(os.path.join(HERE, "ck-nexus-auto.html"), encoding="utf-8").read().replace("__TOKEN__", TOKEN)
            return self._send(200, html, "text/html")
        if self.path == "/map":
            html = open(os.path.join(HERE, "ck-nexus-map.html"), encoding="utf-8").read().replace("__TOKEN__", TOKEN)
            return self._send(200, html, "text/html")
        if self.path == "/inbox":
            html = open(os.path.join(HERE, "ck-nexus-inbox.html"), encoding="utf-8").read().replace("__TOKEN__", TOKEN)
            return self._send(200, html, "text/html")
        if self.path.startswith("/data.json"):
            with LOCK:
                d = dict(DATA, dry=DRY, repo=OWNER + "/" + REPO, log=LOG[-15:])
            return self._send(200, json.dumps(d, ensure_ascii=False))
        self._send(404, "{}")

    def do_POST(self):
        if not self._ok() or self.headers.get("X-CK-Token") != TOKEN:
            return self._send(403, "{}")
        n = int(self.headers.get("Content-Length", "0") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._send(400, "{}")
        if self.path == "/refresh":
            threading.Thread(target=lambda: (refresh(), scan()), daemon=True).start()
            return self._send(200, '{"ok":true}')
        if self.path == "/act" and body.get("key"):
            return self._send(200, json.dumps(act_key(str(body["key"])), ensure_ascii=False))
        if self.path == "/act" and body.get("id") in ("label_stale", "rerun_failed"):
            return self._send(200, json.dumps(act(body["id"]), ensure_ascii=False))
        self._send(400, "{}")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    threading.Thread(target=loop, daemon=True).start()
    threading.Thread(target=inbox_loop, daemon=True).start()
    print("CK-NEXUS: http://127.0.0.1:%d  โหมด: %s" % (PORT, "จำลอง (ไม่ส่งจริง)" if DRY else "ส่งจริง"))
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
