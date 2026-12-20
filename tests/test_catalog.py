import json
import unittest

from bambu_settings import export, site
from bambu_settings.catalog import SUGGESTIONS_DIR, load_catalog, search, validate_setting


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = load_catalog()

    def test_catalog_is_valid(self):
        self.assertEqual([str(p) for p in self.cat.errors], [])

    def test_suggestions_are_valid(self):
        sug = load_catalog(SUGGESTIONS_DIR)
        self.assertEqual([str(p) for p in sug.errors], [])

    def test_ids_are_unique(self):
        ids = [s["id"] for s in self.cat.settings]
        self.assertEqual(len(ids), len(set(ids)))

    def test_search_text_and_tags(self):
        sug = load_catalog(SUGGESTIONS_DIR)
        self.assertIn("scarf-joint-seam", [s["id"] for s in search(sug, "scarf")])
        for s in search(sug, "", ["stringing"]):
            self.assertIn("stringing", s["tags"])
        self.assertEqual(search(self.cat, "definitely-not-a-setting"), [])

    def test_validator_flags_problems(self):
        problems = validate_setting({"id": "Bad Id", "category": "nope", "tags": ["x"]}, "x.yaml", ["seams"], {})
        text = " ".join(p.message for p in problems)
        self.assertIn("missing required field 'title'", text)
        self.assertIn("unknown category", text)
        self.assertIn("lower-case", text)

    def test_german_explanations_allowed_english_names_expected(self):
        problems = validate_setting(
            {"title": "Nahtposition", "summary": "Schöner drucken", "explanation": "Übergänge glätten"},
            "x.yaml", [], {},
        )
        texts = [p.message for p in problems if "umlaut" in p.message]
        self.assertEqual(len(texts), 0)
        problems = validate_setting({"title": "Nahtpositiön"}, "x.yaml", [], {})
        self.assertTrue(any("English Bambu Studio wording" in p.message for p in problems))

    def test_format_setting_roundtrip(self):
        import yaml
        from bambu_settings.catalog import format_setting
        for s in load_catalog(SUGGESTIONS_DIR).settings:
            data = {k: v for k, v in s.items() if not k.startswith("_")}
            self.assertEqual(yaml.safe_load(format_setting(data)), data)


class ExportTests(unittest.TestCase):
    def test_preset_shape(self):
        settings = [
            {"id": "a", "preset": {"type": "process", "values": {"seam_position": "back", "reduce_crossing_wall": True}}},
            {"id": "b", "preset": {"type": "process", "values": {"outer_wall_speed": 120}}},
            {"id": "c", "preset": {"type": "manual"}},
        ]
        preset, skipped = export.build_process_preset(settings, "Test")
        self.assertEqual(preset["inherits"], export.DEFAULT_BASE_PRESET)
        self.assertEqual(preset["from"], "User")
        self.assertEqual(preset["seam_position"], "back")
        self.assertEqual(preset["reduce_crossing_wall"], "1")
        self.assertEqual(preset["outer_wall_speed"], ["120"] * export.H2D_VARIANT_COUNT)
        self.assertEqual([s["id"] for s in skipped], ["c"])
        json.loads(export.dumps(preset))

    def test_conflict_detected(self):
        settings = [
            {"id": "a", "preset": {"type": "process", "values": {"seam_position": "back"}}},
            {"id": "b", "preset": {"type": "process", "values": {"seam_position": "aligned"}}},
        ]
        with self.assertRaises(export.ExportConflict):
            export.build_process_preset(settings, "Test")

    def test_whole_catalog_exports(self):
        preset, _ = export.build_process_preset(load_catalog(SUGGESTIONS_DIR).settings, "All")
        for key, value in preset.items():
            self.assertTrue(isinstance(value, str) or isinstance(value, list), key)


class SiteTests(unittest.TestCase):
    def test_render_embeds_catalog(self):
        cat = load_catalog()
        html = site.render(cat)
        self.assertNotIn(site.PLACEHOLDER, html)
        start = html.index('<script id="catalog-data" type="application/json">') + len('<script id="catalog-data" type="application/json">')
        data = json.loads(html[start:html.index("</script>", start)])
        self.assertEqual(len(data["settings"]), len(cat.settings))

    def test_payload_has_edit_links(self):
        data = site.catalog_payload(load_catalog())
        self.assertTrue(data["repo"].startswith("https://github.com/"))
        for s in data["settings"]:
            self.assertTrue(s["file"].startswith("settings/") and s["file"].endswith(".yaml"))


if __name__ == "__main__":
    unittest.main()
