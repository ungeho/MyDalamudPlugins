"""pluginmaster.py のテスト。ネットワークは使わず、GitHub の応答を模したデータで確かめる。

  python -m unittest discover tests
"""

import io
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPOSITORY / "scripts"))
import pluginmaster as pm  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + (512).to_bytes(4, "big") * 2
README = f"前\n{pm.START}\n{pm.END}\n後\n"


class FakeGitHub:
    def __init__(self):
        self.files = {}

    def publish(self, name, version="1.2.0", tag=None, icon=PNG, files=None, **changes):
        repo, tag = f"someone/{name}", tag or f"v{version}"
        manifest = {
            "Author": "a", "Name": f"{name} 表示名", "InternalName": name, "AssemblyVersion": f"{version}.0", "Punchline": "p",
            "Description": "d", "DalamudApiLevel": 15, "RepoUrl": f"https://github.com/{repo}", "IconUrl": f"https://example.com/{name}.png",
            "Tags": ["x"], "知らない項目": 1, **changes}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for path, data in (files or {f"{name}.json": json.dumps(manifest), f"{name}.dll": "x"}).items():
                archive.writestr(path, data)
        url = f"https://github.com/{repo}/releases/download/{tag}/latest.zip"
        self.files[f"https://api.github.com/repos/{repo}/releases/latest"] = json.dumps(
            {"tag_name": tag, "assets": [{"name": "latest.zip", "browser_download_url": url, "updated_at": "2026-12-23T00:00:00Z"}]}).encode()
        self.files[url] = buffer.getvalue()
        self.files[manifest["IconUrl"]] = icon

    def __call__(self, url, api=False):
        return self.files.get(url)


class PluginMasterTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        (self.root / "icons").mkdir()
        self.github = FakeGitHub()
        self.register("One", "Two")
        (self.root / "pluginmaster.json").write_text("[]\n", "utf-8")
        (self.root / "README.md").write_text(README, "utf-8")

    def register(self, *names):
        plugins = [{"internalName": n, "repository": f"someone/{n}", "summary": "説明"} for n in names]
        (self.root / "plugins.json").write_text(json.dumps(plugins), "utf-8")
        for n in names:
            (self.root / "icons" / f"{n}.png").write_bytes(PNG)

    def update(self, *only):
        return pm.update(self.root, only, self.github)

    def master(self):
        return json.loads((self.root / "pluginmaster.json").read_text("utf-8"))

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def assert_rejected(self, text, *only):
        before = self.snapshot()
        with self.assertRaisesRegex(pm.Problem, text):
            self.update(*only)
        self.assertEqual(before, self.snapshot())

    def test_unpublished_plugin_is_not_registered(self):
        self.update()
        self.assertEqual([], self.master())
        self.assertIn("準備中", (self.root / "README.md").read_text("utf-8"))
        pm.check(self.root)

    def test_published_plugin_is_registered_from_its_manifest(self):
        self.github.publish("One")
        self.update()
        entry, = self.master()
        url = "https://github.com/someone/One/releases/download/v1.2.0/latest.zip"
        self.assertEqual([url] * 3, [entry[k] for k in pm.LINKS])
        self.assertEqual(("1.2.0.0", 15, "https://github.com/someone/One", 1797984000),
                         (entry["AssemblyVersion"], entry["DalamudApiLevel"], entry["RepoUrl"], entry["LastUpdate"]))
        self.assertNotIn("知らない項目", entry)
        self.assertIn("One 表示名", (self.root / "README.md").read_text("utf-8"))
        pm.check(self.root)

    def test_update_is_reproducible(self):
        self.github.publish("One")
        self.update()
        before = self.snapshot()
        self.update()
        self.assertEqual(before, self.snapshot())

    def test_other_entries_are_kept(self):
        self.github.publish("One")
        self.github.publish("Two")
        self.update()
        one = self.master()[0]
        self.github.publish("One", "1.3.0")
        self.github.publish("Two", "1.3.0")
        self.update("Two")
        self.assertEqual([one, "1.3.0.0"], [self.master()[0], self.master()[1]["AssemblyVersion"]])

    def test_problem_in_one_plugin_changes_nothing(self):
        self.github.publish("One")
        self.github.publish("Two", RepoUrl="https://github.com/someone/MyDalamudPlugins")
        self.assert_rejected("RepoUrl")

    def test_inconsistent_releases_are_rejected(self):
        cases = {
            "InternalName": {"InternalName": "Other"}, "バージョン": {"tag": "v9.9.9"}, "必要な項目": {"IconUrl": ""},
            "PNG": {"icon": b"not a png"}, "認証なし": {"icon": None}, "dll": {"files": {"One.json": "{}"}},
            "マニフェスト": {"files": {"One.dll": "x"}}, "整数": {"DalamudApiLevel": "15"}, "形式": {"AssemblyVersion": "1.x"},
        }
        for text, changes in cases.items():
            with self.subTest(text):
                self.github.publish("One", **changes)
                self.assert_rejected(text)

    def test_private_download_is_rejected(self):
        self.github.publish("One")
        del self.github.files["https://github.com/someone/One/releases/download/v1.2.0/latest.zip"]
        self.assert_rejected("認証なし")

    def test_downgrade_and_silent_change_are_rejected(self):
        self.github.publish("One")
        self.update()
        self.github.publish("One", "1.1.0")
        self.assert_rejected("バージョンを上げた")
        self.github.publish("One", Description="変えた")
        self.assert_rejected("バージョンを上げた")

    def test_registered_plugin_is_not_dropped_when_release_disappears(self):
        self.github.publish("One")
        self.update()
        self.github.files.clear()
        self.assert_rejected("見つかりません")

    def test_check_finds_manual_edits(self):
        self.github.publish("One")
        self.update()
        path = self.root / "pluginmaster.json"
        good = path.read_text("utf-8")
        for old, new in (("v1.2.0/", "v1.1.0/"), ('"RepoUrl": "https://github.com/someone/One"', '"RepoUrl": "https://example.com"'), ("1.2.0.0", "1.3.0.0")):
            path.write_text(good.replace(old, new), "utf-8")
            with self.assertRaises(pm.Problem):
                pm.check(self.root)
        path.write_text(good, "utf-8")
        self.register("Two")
        with self.assertRaisesRegex(pm.Problem, "plugins.json にない"):
            pm.check(self.root)

    def test_repository_is_consistent(self):
        pm.check(REPOSITORY)


if __name__ == "__main__":
    unittest.main()
