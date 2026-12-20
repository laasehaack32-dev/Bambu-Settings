import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from bambu_settings import export, profiles
from bambu_settings.catalog import load_catalog


def write_profile(folder: Path, data: dict) -> None:
    (folder / f"{data['id']}.yaml").write_text(profiles.format_profile(data), encoding="utf-8")


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = load_catalog()

    def test_repository_profiles_are_valid(self):
        _, problems = profiles.load_profiles(self.cat)
        self.assertEqual([str(p) for p in problems if p.level == "error"], [])

    def test_overrides_win_and_per_extruder_keys_expand(self):
        p = {
            "id": "t", "name": "Test @H2D", "description": "x",
            "settings": ["avoid-crossing-walls"],
            "overrides": {"reduce_crossing_wall": "0", "outer_wall_speed": "90", "spiral_mode": True},
        }
        preset = profiles.build_profile_preset(p, self.cat)
        self.assertEqual(preset["reduce_crossing_wall"], "0")
        self.assertEqual(preset["outer_wall_speed"], ["90"] * export.H2D_VARIANT_COUNT)
        self.assertEqual(preset["spiral_mode"], "1")
        self.assertEqual(list(preset)[:2], ["from", "inherits"])

    def test_unknown_setting_is_an_error(self):
        problems = profiles.validate_profile(
            {"id": "t", "name": "T", "description": "x", "settings": ["nope"]}, "t.yaml", self.cat
        )
        self.assertTrue(any("not in the catalog" in p.message for p in problems))

    def test_roundtrip_through_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "profiles"
            folder.mkdir()
            data = {
                "id": "vase", "name": "Vase @H2D", "description": "Meine Vase.",
                "base_preset": "0.20mm Standard @BBL H2D", "tags": ["vase"], "settings": [],
                "overrides": {"spiral_mode": "1", "outer_wall_speed": ["80", "90"]},
            }
            write_profile(folder, data)
            loaded, problems = profiles.load_profiles(self.cat, folder)
            self.assertEqual(problems, [])
            self.assertEqual(loaded[0]["overrides"], data["overrides"])


class ImportTests(unittest.TestCase):
    PRESET = {
        "from": "User", "inherits": "0.20mm Standard @BBL H2D", "name": "My Vase",
        "print_settings_id": "My Vase", "version": "2.0.0.0",
        "spiral_mode": "1", "outer_wall_speed": ["100"] * 7, "wall_loops": "1",
    }

    def test_import_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "vase.json"
            f.write_text(json.dumps(self.PRESET), encoding="utf-8")
            (_, data), = profiles.read_bambu_presets(f)
            p = profiles.profile_from_bambu_preset(data, "vase")
            self.assertEqual(p["name"], "My Vase")
            self.assertEqual(p["base_preset"], "0.20mm Standard @BBL H2D")
            self.assertEqual(p["overrides"], {"spiral_mode": "1", "outer_wall_speed": "100", "wall_loops": "1"})

    def test_import_bundle_zip_finds_process_presets_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "bundle.bbscfg"
            with zipfile.ZipFile(f, "w") as zf:
                zf.writestr("process/My Vase.json", json.dumps(self.PRESET))
                zf.writestr("filament/PLA.json", json.dumps({"type": "filament", "name": "PLA"}))
            found = profiles.read_bambu_presets(f)
            self.assertEqual([d["name"] for _, d in found], ["My Vase"])


if __name__ == "__main__":
    unittest.main()
