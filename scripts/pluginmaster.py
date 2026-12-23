"""共通配布リポジトリの pluginmaster.json と README の一覧を、作り直し・検証する。

使い方(標準ライブラリだけで動く。Python 3.10 以降):
  python scripts/pluginmaster.py update [InternalName ...]
      plugins.json の各プラグインの、公開済みの最新 Release から配布情報を作る。
      名前を書くと、そのプラグインだけを更新する。1つでも問題があれば、何も書き換えない。
  python scripts/pluginmaster.py check
      ネットワークを使わずに、配布情報・アイコン・README の整合性を確かめる。
  python scripts/pluginmaster.py readme
      README の一覧だけを作り直す(plugins.json の説明を変えたとき)。
"""

import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSET = "latest.zip"
ICON_SIZE = 512
START, END = "<!-- plugins:start -->", "<!-- plugins:end -->"
LINKS = ("DownloadLinkInstall", "DownloadLinkUpdate", "DownloadLinkTesting")
REQUIRED = ("Author", "Name", "InternalName", "AssemblyVersion", "Punchline", "Description", "DalamudApiLevel", "RepoUrl", "IconUrl")

# Release の zip にあるマニフェストから、そのまま写す項目。ここに書いた順に出力する。
COPIED = (
    "Author", "Name", "InternalName", "AssemblyVersion", "Punchline", "Description", "Changelog", "ApplicableVersion",
    "MinimumDalamudVersion", "DalamudApiLevel", "RepoUrl", "IconUrl", "ImageUrls", "Tags", "CategoryTags",
    "LoadRequiredState", "LoadSync", "LoadPriority", "CanUnloadAsync", "AcceptsFeedback", "FeedbackMessage",
)


class Problem(Exception):
    """配布情報として登録できない理由。"""


def fetch(url, api=False):
    """本文を返す。見つからなければ None。

    トークンは GitHub の API にだけ付ける。配布物とアイコンは、利用者と同じく認証なしで取得し、誰でも取得できることを確かめる。
    """
    headers = {"User-Agent": "MyDalamudPlugins"}
    if api:
        headers["Accept"] = "application/vnd.github+json"
        if token := os.environ.get("GITHUB_TOKEN"):
            headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise Problem(f"{url} を取得できません(HTTP {error.code})") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise Problem(f"{url} を取得できません({error})") from error


def version(text):
    if not isinstance(text, str) or not re.fullmatch(r"\d+(\.\d+){1,3}", text):
        raise Problem(f"バージョンの形式が正しくありません: {text!r}")
    parts = [int(part) for part in text.split(".")]
    return tuple(parts + [0] * (4 - len(parts)))


def check_icon(data, where):
    size = (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")) if data[:8] == b"\x89PNG\r\n\x1a\n" else None
    if size != (ICON_SIZE, ICON_SIZE):
        raise Problem(f"{where}: {ICON_SIZE}×{ICON_SIZE} の PNG ではありません")


def check_entry(plugin, entry):
    """1件の配布情報が、plugins.json と Dalamud の仕様に合うことを確かめる。"""
    name, repo = plugin["internalName"], plugin["repository"]
    if missing := [key for key in REQUIRED if not entry.get(key)]:
        raise Problem(f"{name}: 必要な項目がありません: {', '.join(missing)}")
    if entry["InternalName"] != name:
        raise Problem(f"{name}: InternalName が {entry['InternalName']} になっています")
    version(entry["AssemblyVersion"])
    if type(entry["DalamudApiLevel"]) is not int:
        raise Problem(f"{name}: DalamudApiLevel が整数ではありません")
    if entry["RepoUrl"] != f"https://github.com/{repo}":
        raise Problem(f"{name}: RepoUrl は開発リポジトリ(https://github.com/{repo})にしてください: {entry['RepoUrl']}")
    if not entry["IconUrl"].startswith("https://"):
        raise Problem(f"{name}: IconUrl が https ではありません")
    links = {entry.get(key) for key in LINKS}
    match = re.fullmatch(rf"https://github\.com/{re.escape(repo)}/releases/download/v([\d.]+)/{re.escape(ASSET)}", str(entry.get(LINKS[0])))
    if len(links) != 1 or not match or version(match[1]) != version(entry["AssemblyVersion"]):
        raise Problem(f"{name}: ダウンロード URL が、開発リポジトリの同じバージョンの Release を指していません")
    if type(entry.get("LastUpdate")) is not int:
        raise Problem(f"{name}: LastUpdate がありません")


def build_entry(plugin, fetch=fetch):
    """公開済みの最新 Release から、配布情報とアイコンを作る。公開済みの Release がなければ None。"""
    name, repo = plugin["internalName"], plugin["repository"]
    # 下書きとプレリリースは、この API の結果に含まれない。非公開のリポジトリは 404 になる。
    body = fetch(f"https://api.github.com/repos/{repo}/releases/latest", api=True)
    if body is None:
        return None
    release = json.loads(body)
    asset = next((a for a in release["assets"] if a["name"] == ASSET), None)
    if asset is None:
        raise Problem(f"{name}: Release {release['tag_name']} に {ASSET} がありません")
    package = fetch(asset["browser_download_url"])
    if package is None:
        raise Problem(f"{name}: {asset['browser_download_url']} を認証なしで取得できません(リポジトリは公開されていますか)")
    try:
        with zipfile.ZipFile(io.BytesIO(package)) as archive:
            if f"{name}.dll" not in archive.namelist():
                raise Problem(f"{name}: zip に {name}.dll がありません")
            manifest = json.loads(archive.read(f"{name}.json").decode("utf-8-sig"))
    except (zipfile.BadZipFile, KeyError, ValueError) as error:
        raise Problem(f"{name}: zip からマニフェストを読めません({error})") from error

    entry = {key: manifest[key] for key in COPIED if key in manifest}
    entry.update({"IsHide": False, "IsTestingExclusive": False})
    entry.update({key: asset["browser_download_url"] for key in LINKS})
    entry["LastUpdate"] = int(datetime.fromisoformat(asset["updated_at"].replace("Z", "+00:00")).timestamp())
    check_entry(plugin, entry)

    icon = fetch(entry["IconUrl"])
    if icon is None:
        raise Problem(f"{name}: IconUrl を認証なしで取得できません: {entry['IconUrl']}")
    check_icon(icon, f"{name} の IconUrl")
    return entry, icon


def merge(old, new):
    """公開済みの情報を、古い版や、同じ番号で中身の違う版に置き換えない。"""
    if old is None or old == new:
        return new
    if version(new["AssemblyVersion"]) <= version(old["AssemblyVersion"]):
        raise Problem(
            f"{new['InternalName']}: 登録済みは {old['AssemblyVersion']}、最新の Release は {new['AssemblyVersion']} です。"
            "内容を変えるときは、バージョンを上げた Release を公開してください")
    return new


def load(root):
    plugins = json.loads((root / "plugins.json").read_text("utf-8"))
    master = json.loads((root / "pluginmaster.json").read_text("utf-8"))
    names = [p["internalName"] for p in plugins]
    if len({n.lower() for n in names}) != len(names):
        raise Problem("plugins.json に同じ internalName があります")
    for p in plugins:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", p["internalName"]) or not re.fullmatch(r"[\w.-]+/[\w.-]+", p["repository"]) or not p["summary"]:
            raise Problem(f"plugins.json の書き方が正しくありません: {p}")
    entries = {entry["InternalName"]: entry for entry in master}
    if len(entries) != len(master):
        raise Problem("pluginmaster.json に同じ InternalName があります")
    if unknown := set(entries) - set(names):
        raise Problem(f"plugins.json にないプラグインが pluginmaster.json にあります: {', '.join(sorted(unknown))}")
    return plugins, entries


def dump(plugins, entries):
    master = [entries[p["internalName"]] for p in plugins if p["internalName"] in entries]
    return json.dumps(master, ensure_ascii=False, indent=2) + "\n"


def render_readme(text, plugins, entries):
    rows = ["| | プラグイン | 説明 | 状態 | 開発・不具合報告 |", "|---|---|---|---|---|"]
    for p in plugins:
        name, url = p["internalName"], f"https://github.com/{p['repository']}"
        entry = entries.get(name)
        title = entry["Name"] if entry else name
        status = f"公開中<br>{entry['AssemblyVersion']}(API {entry['DalamudApiLevel']})" if entry else "**準備中**<br>まだ導入できません"
        links = f"[リポジトリ]({url})<br>[不具合報告]({url}/issues)" if entry else f"[リポジトリ]({url})<br>(公開前は開けません)"
        rows.append(f"| <img src=\"icons/{name}.png\" width=\"64\" alt=\"\"> | **{title}** | {p['summary'].replace('|', '&#124;')} | {status} | {links} |")
    if text.count(START) != 1 or text.count(END) != 1:
        raise Problem("README.md に一覧の目印がありません")
    head, rest = text.split(START)
    return f"{head}{START}\n" + "\n".join(rows) + f"\n{END}{rest.split(END)[1]}"


def write(path, text):
    path.write_text(text, "utf-8", newline="\n")


def update(root, only=(), fetch=fetch):
    plugins, entries = load(root)
    if unknown := set(only) - {p["internalName"] for p in plugins}:
        raise Problem(f"plugins.json にありません: {', '.join(sorted(unknown))}")
    icons, messages = {}, []
    for plugin in plugins:
        name = plugin["internalName"]
        if only and name not in only:
            continue
        old, built = entries.get(name), build_entry(plugin, fetch)
        if built is None:
            if old is not None:
                raise Problem(f"{name}: 登録済みですが、公開済みの Release が見つかりません")
            messages.append(f"{name}: 公開済みの Release がないので、準備中のままにします")
            continue
        entries[name], icons[name] = merge(old, built[0]), built[1]
        messages.append(f"{name}: {'変更なし' if old == built[0] else '更新'}({built[0]['AssemblyVersion']})")
    readme = render_readme((root / "README.md").read_text("utf-8"), plugins, entries)
    # ここまで問題がなければ、まとめて書く。
    for name, data in icons.items():
        (root / "icons" / f"{name}.png").write_bytes(data)
    write(root / "pluginmaster.json", dump(plugins, entries))
    write(root / "README.md", readme)
    return messages


def check(root):
    plugins, entries = load(root)
    for plugin in plugins:
        name = plugin["internalName"]
        icon = root / "icons" / f"{name}.png"
        if not icon.exists():
            raise Problem(f"icons/{name}.png がありません")
        check_icon(icon.read_bytes(), f"icons/{name}.png")
        if name in entries:
            check_entry(plugin, entries[name])
    if (root / "pluginmaster.json").read_text("utf-8") != dump(plugins, entries):
        raise Problem("pluginmaster.json の並びか書式が違います。手で編集せず、update を使ってください")
    readme = (root / "README.md").read_text("utf-8")
    if readme != render_readme(readme, plugins, entries):
        raise Problem("README.md の一覧が古くなっています。readme を実行してください")
    return [f"問題なし: 登録 {len(plugins)} 件、公開中 {len(entries)} 件"]


def main(arguments):
    try:
        match arguments:
            case ["update", *only]:
                messages = update(ROOT, only)
            case ["check"]:
                messages = check(ROOT)
            case ["readme"]:
                plugins, entries = load(ROOT)
                write(ROOT / "README.md", render_readme((ROOT / "README.md").read_text("utf-8"), plugins, entries))
                messages = ["README.md の一覧を作り直しました"]
            case _:
                print(__doc__)
                return 2
    except Problem as problem:
        print(f"エラー: {problem}", file=sys.stderr)
        return 1
    print("\n".join(messages))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
