"""AI build workspaces: ids, states, rename, delete, and the prompts a session is started with."""

import os
import shutil
import unittest

import tests                                         # noqa: F401  (sets the throwaway data folder)
from src.files import read_json, read_text, write_json, write_text
from src import paths
from src.model import assistant
from src.model.build import Build, BuildError, codex_args, engines, slug
from src.model.settings import SETTINGS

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
        request = read_text(os.path.join(build.dir, "REQUEST.md"))
        self.assertIn("- Id: night-harbour", request)
        self.assertIn(paths.APP_DIR, request)
        prompt = read_text(os.path.join(build.dir, "PROMPT.txt"))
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
        write_json(build.manifest_path, {"id": "night-harbour", "name": "Night Harbour"})
        self.assertIn("(build)", build.rename("  Blue   Harbour "))
        self.assertEqual(build.info()["name"], "Blue Harbour")
        self.assertEqual(read_json(build.manifest_path)["name"], "Blue Harbour")
        self.assertIn("- Name: Blue Harbour", read_text(os.path.join(build.dir, "REQUEST.md")))
        write_json(build.manifest_path, {"id": "night-harbour", "name": "Written Later By The AI"})
        build.apply_name()                                          # the pack follows the renamed build
        self.assertEqual(read_json(build.manifest_path)["name"], "Blue Harbour")
        with self.assertRaises(BuildError):
            build.rename("")
        self.assertEqual(build.state()["state"], "pack-ready")

    def test_resume_writes_the_fix_prompt(self):
        build = self.new()
        build.resume(findings="  ERROR   icons: 2 dock app(s) have no icon", dry=True)
        prompt = read_text(os.path.join(build.dir, "FIX_PROMPT.txt"))
        self.assertIn("stopped before the pack was finished", prompt)
        self.assertIn("2 dock app(s) have no icon", prompt)
        self.assertNotIn("resumed", build.info())                   # a dry run records nothing

    def test_edit_writes_the_edit_prompt(self):
        build = self.new()
        with self.assertRaises(BuildError):                         # nothing finished to edit yet
            build.edit("make the cross bolder", dry=True)
        os.makedirs(build.pack_dir)
        write_json(build.manifest_path, {"id": "night-harbour", "name": "Night Harbour"})
        with self.assertRaises(BuildError):
            build.edit("   ", dry=True)
        write_text(os.path.join(build.dir, "THEME_SPEC.md"), "an old copy of the spec")
        self.assertEqual(build.edit("Draw The Life as a cross on a hill", dry=True), "claude")
        prompt = read_text(os.path.join(build.dir, "EDIT_PROMPT.txt"))
        self.assertIn("Draw The Life as a cross on a hill", prompt)
        self.assertIn("not the installed version", prompt)
        self.assertNotIn("{", prompt)                               # every placeholder filled
        spec = read_text(os.path.join(build.dir, "THEME_SPEC.md"))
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

    def test_an_edit_session_shows_as_building(self):
        """an Edit or Fix session starts in a build that already has a report: it is building until it
        writes a newer one"""
        build = self.new()
        os.makedirs(build.pack_dir)
        write_json(build.manifest_path, {"id": "night-harbour", "name": "Night Harbour"})
        report = os.path.join(build.dir, "REPORT.md")
        write_text(report, "first session's report")
        open_session = {build.dir: [12345]}
        self.assertNotEqual(build.state(sessions=open_session)["state"], "building")    # first session done
        build.edit("make the sea calmer", dry=True)                 # writes EDIT_PROMPT.txt: a new session
        started = build.session_started()
        os.utime(report, (started - 60, started - 60))              # the report is the earlier session's
        self.assertEqual(build.state(sessions=open_session)["state"], "building")
        self.assertEqual(build.state(sessions={})["state"], "pack-ready")              # its terminal closed
        write_text(report, "first session's report\n\n## Edit\nthe sea is calmer")   # the edit reports
        self.assertEqual(build.state(sessions=open_session)["state"], "pack-ready")

    def test_model_and_effort_reach_the_cli(self):
        build = self.new()
        args = build.launch_args("claude", "opus", "high", "--permission-mode plan", "reference.png")
        self.assertEqual(args, ["--add-dir", paths.APP_DIR, "--model", "opus", "--effort", "high",
                                "--permission-mode", "plan"])          # your own flags come last and win
        self.assertEqual(build.launch_args("claude", "", "", "", "reference.png"), ["--add-dir", paths.APP_DIR])
        args = build.launch_args("codex", "gpt-x", "xhigh", "", "reference.png")
        self.assertIn("--model", args)
        self.assertEqual(args[args.index("-c") + 1], 'model_reasoning_effort="xhigh"')
        self.assertEqual(args[-2:], ["-i", "reference.png"])
        with self.assertRaises(BuildError):
            build.launch_args("claude", "", "", "--name 'unclosed", "reference.png")

    def test_build_records_its_model(self):
        build = Build.create("Deep Sea", PICTURE, "dark", "claude", dry=True, model="sonnet", effort="max")
        info = build.info()
        self.assertEqual((info["model"], info["effort"]), ("sonnet", "max"))
        self.assertEqual(build._session_options(info, None, None, None, None)[1:3], ("sonnet", "max"))
        self.assertEqual(build._session_options(info, None, "", "low", None)[1:3], ("", "low"))   # explicit wins

    def test_each_engine_remembers_its_choice(self):
        SETTINGS.save(assistant={})
        self.assertEqual(assistant.chosen(["claude"]), {"engine": "claude", "model": "", "effort": "", "flags": ""})
        assistant.choose("codex", "gpt-x", "high", "")
        assistant.choose("claude", "opus", "max", "--verbose")
        self.assertEqual(assistant.chosen(["claude", "codex"])["model"], "opus")
        self.assertEqual(assistant.remembered("codex")["model"], "gpt-x")
        self.assertEqual(assistant.chosen(["codex"])["engine"], "codex")      # claude not installed: next one
        assistant.choose("claude", "opus", "ultra-mega")                       # an effort the model lacks
        self.assertEqual(assistant.chosen(["claude"])["effort"], "")           # falls back to the CLI's own
        self.assertIn("Claude Code", assistant.describe(assistant.chosen(["claude"])))
        self.assertEqual(assistant.session_args("codex", "", ""), [])
        SETTINGS.save(assistant={})

    def test_delete(self):
        build = self.new()
        build.delete()
        self.assertFalse(os.path.exists(build.dir))
        self.assertEqual(Build.all(), [])


if __name__ == "__main__":
    unittest.main()
