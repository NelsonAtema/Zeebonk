"""Rebuild the packwiz pack from the Prism instance, then (with --publish) bump the version and push to GitHub.

usage: python tools/sync.py            (rebuild only, to look at the changes)
       python tools/sync.py --publish  (rebuild, bump the patch version, commit and push)
       python tools/sync.py --publish --message "Short title" [--message-file notes.txt]
                                       (the same, with that title and notes in the commit; the files that changed
                                        are always listed under them)

Mods, resource packs and shader packs that Prism installed from Modrinth or CurseForge become download links; any
other jar is looked up on Modrinth by its hash and, if not found there, copied into the pack itself.
"""
import hashlib, json, os, re, shutil, subprocess, sys, tomllib, urllib.request

PACK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = r"E:\minecraft\PrismLauncher\instances\where boys become guys QOL, opti, create,stripped\minecraft"
PACKWIZ = os.path.expanduser(r"~\go\bin\packwiz.exe")
CONTENT = ["mods", "resourcepacks", "shaderpacks"]
COPIED = ["config", "defaultconfigs"]
# never shipped: other people's caches and dumps, and files with generated secrets
# and personal ones: voice chat's microphone, sensitivity and per-player volumes, the shader choice (Iris) and JEI's bookmarks stay
# each player's own
SKIP = re.compile(r"(^|/)(spark|backups?|logs?|cache)(/|$)|\.(hprof|log|bak|old)$|resourceful-config-web\.json$"
                  r"|^iris\.properties$"
                  r"|^islandstructures-satchel-order\.txt$"  # each player's own satchel order (Z-014)
                  r"|^islandstructures-pinned-quests\.json$"  # each player's own pinned quests (Z-188)
                  r"|^diegesis-book\.properties$"  # where each player left the Diegesis 3D book (written by the game)
                  r"|(^|/)worldedit(/|$)"  # WorldEdit is the user's own tool (LOCAL_ONLY)
                  r"|^jei/world/"  # JEI's bookmarks and lookup history, per world and server
                  r"|(^|/)voicechat/(voicechat-client\.properties|player-volumes\.properties|category-volumes\.properties|username-cache\.json)$", re.I)
MAX_CONFIG_FILE = 2 * 1024 * 1024
# the user's own tools, never shipped to friends (mods and their config folders)
LOCAL_ONLY = re.compile(r"^worldedit"
                        r"|^create-?metallurgy", re.I)  # not tested on the server yet (2026-12-25); take this out, and the line in PINNED, to ship it
# config files the pack keeps as they are in the pack: the user's own Prism copy is not synced over them
PINNED = re.compile(r"^flightboost\.json$"  # the pack ships multiplier 3.0; the user plays with their own value
                    r"|^jei/client/jei-client\.ini$|^legendaryinventory/client\.toml$"  # the user's own window size and scroll bar
                    r"|^jade/sort-order\.json$|^jei/client/[a-z-]+-sort-order\.ini$|^submarine_hull\.json$"  # they list Create Metallurgy (see LOCAL_ONLY)
                    r"|^islandstructures-client\.json$"  # each player's own choices in our mod (Z-220)
                    r"|^handson_delight-book\.properties$"  # the recipe tabs the user opened last
                    r"|^contraptionlights-client\.toml$", re.I)  # the pack keeps contraption lights on; the user turned them off for themselves


def q(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    return json.dumps(v, ensure_ascii=False)


def write_meta(path, name, filename, download, update):
    lines = [f"name = {q(name)}", f"filename = {q(filename)}", 'side = "both"', "", "[download]"]
    lines += [f"{k} = {q(v)}" for k, v in download.items() if not (k == "url" and v == "")]
    for src, keys in update.items():
        lines += ["", f"[update.{src}]"] + [f"{k} = {q(v)}" for k, v in keys.items()]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def modrinth(path, body):
    req = urllib.request.Request("https://api.modrinth.com/v2/" + path, data=json.dumps(body).encode() if body else None,
                                 headers={"Content-Type": "application/json", "User-Agent": "zeebonk-pack-sync"})
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def sha1(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sync_content(d):
    src, dst = os.path.join(SRC, d), os.path.join(PACK, d)
    pinned = {}
    for root, _, files in os.walk(dst):
        for f in files:
            r = os.path.relpath(os.path.join(root, f), dst).replace("\\", "/")
            if PINNED.search(r):
                pinned[r] = open(os.path.join(root, f), "rb").read()
    shutil.rmtree(dst, ignore_errors=True)
    if not os.path.isdir(src):
        return
    os.makedirs(dst)
    metas = [os.path.join(src, ".index", f) for f in os.listdir(os.path.join(src, ".index"))] if os.path.isdir(os.path.join(src, ".index")) else []
    metas += [os.path.join(src, f) for f in os.listdir(src) if f.endswith(".pw.toml")]
    covered = set()
    for m in metas:
        with open(m, "rb") as f:
            t = tomllib.load(f)
        fn = t["filename"]
        if LOCAL_ONLY.search(fn):
            covered.add(fn)
            continue
        if not os.path.isfile(os.path.join(src, fn)):
            continue  # disabled or removed
        covered.add(fn)
        stem = os.path.basename(m)[: -len(".pw.toml")] if m.endswith(".pw.toml") else os.path.basename(m)[: -len(".toml")]
        write_meta(os.path.join(dst, stem + ".pw.toml"), t.get("name", fn), fn, t["download"], t.get("update", {}))
    raw = [f for f in os.listdir(src) if os.path.isfile(os.path.join(src, f)) and f not in covered
           and not f.endswith((".disabled", ".pw.toml")) and f.lower().endswith((".jar", ".zip")) and not LOCAL_ONLY.search(f)]
    hashes = {sha1(os.path.join(src, f)): f for f in raw}
    found = modrinth("version_files", {"algorithm": "sha1", "hashes": list(hashes)}) if hashes else {}
    for h, f in hashes.items():
        v = found.get(h)
        if v:
            file = next(x for x in v["files"] if x["hashes"]["sha1"] == h)
            stem = re.sub(r"[^a-z0-9]+", "-", v["name"].lower()).strip("-") or v["project_id"]
            write_meta(os.path.join(dst, f"{stem}-{v['project_id'].lower()}.pw.toml"), v["name"], f,
                       {"url": file["url"], "hash-format": "sha512", "hash": file["hashes"]["sha512"]},
                       {"modrinth": {"mod-id": v["project_id"], "version": v["id"]}})
        else:
            shutil.copy2(os.path.join(src, f), os.path.join(dst, f))
            print(f"  bundled {d}/{f}")


def sync_copied(d):
    src, dst = os.path.join(SRC, d), os.path.join(PACK, d)
    pinned = {}
    for root, _, files in os.walk(dst):
        for f in files:
            r = os.path.relpath(os.path.join(root, f), dst).replace("\\", "/")
            if PINNED.search(r):
                pinned[r] = open(os.path.join(root, f), "rb").read()
    shutil.rmtree(dst, ignore_errors=True)
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src).replace("\\", "/")
        dirs[:] = [x for x in dirs if not SKIP.search(f"{rel}/{x}/")]
        for f in files:
            p, r = os.path.join(root, f), f"{rel}/{f}".lstrip("./")
            if SKIP.search(r) or PINNED.search(r) or os.path.getsize(p) > MAX_CONFIG_FILE:
                continue
            os.makedirs(os.path.join(dst, os.path.dirname(r)), exist_ok=True)
            shutil.copy2(p, os.path.join(dst, r))
    for r, data in pinned.items():
        os.makedirs(os.path.join(dst, os.path.dirname(r)), exist_ok=True)
        open(os.path.join(dst, r), "wb").write(data)


def bump():
    p = os.path.join(PACK, "pack.toml")
    s = open(p, encoding="utf-8").read()
    m = re.search(r'^version = "(\d+)\.(\d+)\.(\d+)"', s, re.M)
    new = f"{m.group(1)}.{m.group(2)}.{int(m.group(3)) + 1}"
    open(p, "w", encoding="utf-8", newline="\n").write(s.replace(m.group(0), f'version = "{new}"'))
    return new


def arg(name):
    """The value after a command-line option, or None."""
    a = sys.argv
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else None


def commit_message(version):
    """'Pack 1.0.12: title', the notes, then the files that changed (pack bookkeeping left out)."""
    title = arg("--message")
    lines = [f"Pack {version}" + (f": {title}" if title else "")]
    notes_file = arg("--message-file")
    if notes_file:
        notes = open(notes_file, encoding="utf-8").read().strip()
        if notes:
            lines += ["", notes]
    out = subprocess.run(["git", "diff", "--cached", "--name-status"], cwd=PACK, capture_output=True, text=True, check=True)
    words = {"A": "added", "M": "updated", "D": "removed"}
    changed = []
    for row in out.stdout.splitlines():
        parts = row.split("\t")
        path = parts[-1]
        if path in ("pack.toml", "index.toml"):
            continue
        changed.append(f"- {words.get(parts[0][:1], 'changed')} {path}")
    if changed:
        lines += ["", "Files:"] + changed
    return "\n".join(lines) + "\n"


def main():
    for d in CONTENT:
        sync_content(d)
    for d in COPIED:
        sync_copied(d)
    subprocess.run([PACKWIZ, "refresh"], cwd=PACK, check=True)
    if "--publish" in sys.argv:
        git = lambda *a, **k: subprocess.run(["git", *a], cwd=PACK, check=True, **k)
        git("add", "-A")
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=PACK).returncode == 0:
            print("nothing changed: not published")
            return
        v = bump()
        subprocess.run([PACKWIZ, "refresh"], cwd=PACK, check=True)
        git("add", "-A")
        git("commit", "-q", "-F", "-", input=commit_message(v).encode("utf-8"))
        git("push", "-q", "origin", "HEAD:main")
        print(f"published {v}: friends get it next time they start the game")


if __name__ == "__main__":
    main()
