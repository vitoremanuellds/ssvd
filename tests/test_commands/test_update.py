"""Tests for ssvd.commands — the update handler (program folders)."""

import unittest
from argparse import Namespace
from ssvd import cache, commands, registry
from ssvd.errors import SsvdError
from tests.harness import HomeRedirectTests
from tests.test_commands.support import make_folder


class UpdateTests(HomeRedirectTests):
    PREFIX = "ssvd-update-"

    def _register(self, program: str = "testprog", **folder_kw) -> None:
        folder = make_folder(self.home, name=program, **folder_kw)
        registry.save_record(program, folder.resolve(), "pointer")

    def _update(self, program: str | None = "testprog") -> int:
        return commands.update(self.console, Namespace(program=program))

    def test_given_registered_folder_when_updated_then_cache_written_and_reported(self):
        # arrange
        self._register()
        # act
        code = self._update()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(), "updated testprog: 2 versions\n"
        )
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["b1", "b2"]
        )

    def test_given_manifest_variables_when_updated_then_passed_to_script_env(self):
        # arrange: the env-script pair comes from the manifest's variables
        self._register(
            env_script=True,
            variables={"FIXTURE_VERSION": "v9", "FIXTURE_URL": "https://x/y"},
        )
        # act
        code = self._update()
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["v9"]
        )

    def test_given_no_program_when_updated_then_every_program_refreshed(self):
        # arrange
        self._register("testprog")
        self._register("otherprog")
        # act
        code = self._update(None)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(),
            "updated otherprog: 2 versions\nupdated testprog: 2 versions\n",
        )
        for program in ("otherprog", "testprog"):
            self.assertEqual(
                [p.version for p in cache.load_versions(program)], ["b1", "b2"]
            )

    def test_given_one_broken_folder_when_updated_all_then_others_still_updated(self):
        # arrange: good program first alphabetically, broken one second
        self._register("aaa-good")
        broken = make_folder(self.home, name="zzz-bad")
        (broken / "versions.py").write_text("raise SystemExit(1)\n")
        registry.save_record("zzz-bad", broken.resolve(), "pointer")
        # act
        code = self._update(None)
        # assert: exit 1, good program refreshed, broken one uncached
        self.assertEqual(code, 1)
        self.assertIn("updated aaa-good: 2 versions\n", self.console.stdout.getvalue())
        self.assertIn("ssvd:", self.console.stderr.getvalue())
        self.assertEqual(
            [p.version for p in cache.load_versions("aaa-good")], ["b1", "b2"]
        )
        with self.assertRaises(SsvdError):
            cache.load_versions("zzz-bad")

    def test_given_broken_versions_script_when_updated_then_error_and_no_cache(self):
        # arrange
        folder = make_folder(self.home)
        (folder / "versions.py").write_text("import sys\nprint('boom', file=sys.stderr)\nraise SystemExit(1)\n")
        registry.save_record("testprog", folder.resolve(), "pointer")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._update()
        self.assertIn("boom", str(ctx.exception))
        with self.assertRaises(SsvdError):
            cache.load_versions("testprog")

    def test_given_broken_script_when_reupdated_then_previous_cache_survives(self):
        # arrange: seed a good cache, then break the script
        self._register()
        self._update()
        make_folder(self.home, name="testprog").joinpath("versions.py").write_text(
            "raise SystemExit(1)\n"
        )
        # act / assert
        with self.assertRaises(SsvdError):
            self._update()
        self.assertEqual(
            [p.version for p in cache.load_versions("testprog")], ["b1", "b2"]
        )

    def test_given_moved_pointer_when_updated_then_error_names_path(self):
        # arrange
        registry.save_record("testprog", self.home / "gone", "pointer")
        # act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._update()
        self.assertIn(str(self.home / "gone"), str(ctx.exception))

    def test_given_unregistered_program_when_updated_then_error(self):
        # arrange / act / assert
        with self.assertRaises(SsvdError) as ctx:
            self._update("ghost")
        self.assertIn("not registered", str(ctx.exception))

    def test_given_no_programs_when_updated_then_exit_0_and_nothing_printed(self):
        # arrange / act
        code = self._update(None)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(self.console.stdout.getvalue(), "")

    def test_given_update_argv_when_run_through_cli_then_exit_0(self):
        # arrange
        self._register()
        from ssvd import cli
        # act
        code = cli.main(["update", "testprog"], console=self.console)
        # assert
        self.assertEqual(code, 0)
        self.assertEqual(
            self.console.stdout.getvalue(), "updated testprog: 2 versions\n"
        )


if __name__ == "__main__":
    unittest.main()