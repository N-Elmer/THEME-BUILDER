"""AI build workspaces: ids, states, rename, delete, and the prompts a session is started with."""

import json
import os
import shutil
import unittest

import tests                                         # noqa: F401  (sets the throwaway data folder)
from src import paths
from src.model.build import Build, BuildError, codex_args, engines, slug

PICTURE = os.path.join(paths.APP_DIR, "assets", "icons", "hicolor", "128x128", "apps",
                       "io.github.animatedwallpaper.ControlPanel.png")


class BuildTest(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(paths.BUILDS, ignore_errors=True)
        shutil.rmtree(paths.PACKS, ignore_errors=True)
        os.makedirs(paths.BUILDS)

    def new(self, name="Night Harbour"):
        return Build.create(name, PICTURE, "calm, dark blue", "claude", dry=True)

    def test_slug(self):
        self.assertEqual(slug("Night Harbour!"), "night-harbour")
        self.assertEqual(slug("default"), "default-2")              # so is a command word
        self.assertEqual(slug("?"), "theme")

    def test_fake_engine_is_found(self):
        self.assertIn("claude", engines())

    def test_create_prepares_the_workspace(self):
        build = self.new()
        for name in ("reference.png", "REQUEST.md", "THEME_SPEC.md", "PROMPT.txt", "build.json"):
            self.assertTrue(os.path.exists(os.path.join(build.dir, name)), name)
        request = open(os.path.join(build.dir, "REQUEST.md")).read()
        self.assertIn("- Id: night-harbour", request)
        self.assertIn(paths.APP_DIR, request)
        prompt = open(os.path.join(build.dir, "PROMPT.txt")).read()
        self.assertIn("animated-wallpaper pack new ./pack --id night-harbour", prompt)
        self.assertNotIn("{", prompt)                               # every placeholder was filled
        self.assertEqual(build.state()["state"], "stopped")
        self.assertEqual([b.dir for b in Build.all()], [build.dir])

    def test_only_build_folders_are_accepted(self):
        for folder in (paths.DATA_DIR, paths.BUILDS, paths.ASSETS):
            with self.assertRaises(BuildError):
                Build(folder)

    def test_rename_follows_into_the_pack(self):
        build = self.new()
        os.makedirs(build.pack_dir)
        json.dump({"id": "night-harbour", "name": "Night Harbour"}, open(build.manifest_path, "w"))
        self.assertIn("(build)", build.rename("  Blue   Harbour "))
        self.assertEqual(build.info()["name"], "Blue Harbour")
        self.assertEqual(json.load(open(build.manifest_path))["name"], "Blue Harbour")
        self.assertIn("- Name: Blue Harbour", open(os.path.join(build.dir, "REQUEST.md")).read())
        json.dump({"id": "night-harbour", "name": "Written Later By The AI"}, open(build.manifest_path, "w"))
        build.apply_name()                                          # the pack follows the renamed build
        self.assertEqual(json.load(open(build.manifest_path))["name"], "Blue Harbour")
        with self.assertRaises(BuildError):
            build.rename("")
        self.assertEqual(build.state()["state"], "pack-ready")

    def test_resume_writes_the_fix_prompt(self):
        build = self.new()
        build.resume(findings="  ERROR   icons: 2 dock app(s) have no icon", dry=True)
        prompt = open(os.path.join(build.dir, "FIX_PROMPT.txt")).read()
        self.assertIn("stopped before the pack was finished", prompt)
        self.assertIn("2 dock app(s) have no icon", prompt)
        self.assertNotIn("resumed", build.info())                   # a dry run records nothing

    def test_edit_writes_the_edit_prompt(self):
        build = self.new()
        with self.assertRaises(BuildError):                         # nothing finished to edit yet
            build.edit("make the cross bolder", dry=True)
        os.makedirs(build.pack_dir)
        json.dump({"id": "night-harbour", "name": "Night Harbour"}, open(build.manifest_path, "w"))
        with self.assertRaises(BuildError):
            build.edit("   ", dry=True)
        open(os.path.join(build.dir, "THEME_SPEC.md"), "w").write("an old copy of the spec")
        self.assertEqual(build.edit("Draw The Life as a cross on a hill", dry=True), "claude")
        prompt = open(os.path.join(build.dir, "EDIT_PROMPT.txt")).read()
        self.assertIn("Draw The Life as a cross on a hill", prompt)
        self.assertIn("not the installed version", prompt)
        self.assertNotIn("{", prompt)                               # every placeholder filled
        spec = open(os.path.join(build.dir, "THEME_SPEC.md")).read()
        self.assertIn("A Christian cross stays a prominent cross", spec)              # the session reads the spec as it is now
        self.assertNotIn("edits", build.info())                     # a dry run records nothing

    def test_codex_options(self):
        """Codex quits when given --add-dir in its read-only mode: a build always names a writable sandbox"""
        args = codex_args([])
        self.assertEqual(args[:2], ["--sandbox", "workspace-write"])
        self.assertIn(paths.DATA_DIR, args)
        self.assertNotIn(paths.APP_DIR, args)                       # the app's own files stay read-only
        self.assertEqual(codex_args(["-s", "read-only"]), ["-s", "read-only"])
        self.assertEqual(codex_args(["--dangerously-bypass-approvals-and-sandbox"]),
                         ["--dangerously-bypass-approvals-and-sandbox"])

    def test_delete(self):
        build = self.new()
        build.delete()
        self.assertFalse(os.path.exists(build.dir))
        self.assertEqual(Build.all(), [])


if __name__ == "__main__":
    unittest.main()
