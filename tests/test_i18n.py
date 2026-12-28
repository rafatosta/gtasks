import ast
import gettext
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from gtasks import i18n

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("msgfmt") and shutil.which("msgcmp"), "Requires GNU Gettext")
class InternationalizationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.locale_dir = Path(cls.folder.name)
        cls.languages = (ROOT / "po/LINGUAS").read_text().splitlines()
        for language in cls.languages:
            destination = cls.locale_dir / language / "LC_MESSAGES/gtasks.mo"
            destination.parent.mkdir(parents=True)
            subprocess.run(["msgfmt", "--check", "--check-format", "-o", str(destination),
                            str(ROOT / "po" / f"{language}.po")], check=True)
        cls.catalog = gettext.translation("gtasks", str(cls.locale_dir), languages=["pt_BR"])

    def tearDown(self):
        i18n.configure()

    def test_english_fallback_and_portuguese_translation(self):
        i18n.configure(self.locale_dir, ["en_US"])
        self.assertEqual(i18n._("Save"), "Save")
        i18n.configure(self.locale_dir, ["pt_BR"])
        self.assertEqual(i18n._("Save"), "Salvar")
        self.assertEqual(i18n._("Preferences"), "Preferências")
        i18n.configure(self.locale_dir, ["xx"])
        self.assertEqual(i18n._("Save"), "Save")

    def test_new_languages_translate_and_preserve_format_fields(self):
        for language in ("es", "zh_CN", "hi", "ar", "fr"):
            with self.subTest(language=language):
                i18n.configure(self.locale_dir, [language])
                self.assertNotEqual(i18n._("Save"), "Save")
                self.assertIn("Example", i18n._("Options for {name}").format(name="Example"))

    def test_user_content_is_not_translated_or_reinterpreted(self):
        i18n.configure(self.locale_dir, ["pt_BR"])
        name = "Save {name} & <custom>"
        message = i18n._("Options for {name}").format(name=name)
        self.assertEqual(message, "Opções de " + name)
        self.assertEqual(i18n._("Subtask of {title}").format(title="Save"), "Subtarefa de Save")

    def test_every_marked_source_message_has_a_translation(self):
        covered = 0
        for path in (ROOT / "gtasks").rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id == "_" and node.args
                        and isinstance(node.args[0], ast.Constant)):
                    message = node.args[0].value
                    self.assertIn(message, self.catalog._catalog, f"Missing translation in {path}: {message}")
                    covered += 1
        self.assertGreater(covered, 100)
        for language in self.languages:
            subprocess.run(["msgcmp", str(ROOT / "po" / f"{language}.po"),
                            str(ROOT / "po/gtasks.pot")], check=True)

    def test_locale_environment_selects_interface_and_date_format(self):
        code = "from gtasks.i18n import _; from datetime import date; print(_('Save')); print(date(2026, 10, 19).strftime('%x'))"
        for language, locale, expected in [("en_US", "en_US.UTF-8", "Save\n10/19/2026"),
                                            ("pt_BR", "pt_BR.UTF-8", "Salvar\n19/10/2026")]:
            with self.subTest(language=language):
                env = {**os.environ, "GTASKS_LOCALEDIR": str(self.locale_dir),
                       "LANGUAGE": language, "LC_ALL": locale}
                result = subprocess.run([shutil.which("python3"), "-c", code], cwd=ROOT,
                                        env=env, capture_output=True, text=True, check=True)
                # CI images may only provide C.UTF-8; translation must still work.
                self.assertEqual(result.stdout.splitlines()[0], expected.splitlines()[0])
                available = subprocess.run(["locale", "-a"], capture_output=True, text=True).stdout
                if locale.lower().replace("-", "") in available.lower().replace("-", ""):
                    self.assertEqual(result.stdout.strip(), expected)

    def test_desktop_and_appstream_metadata_are_translated(self):
        with tempfile.TemporaryDirectory() as folder:
            for kind, suffix in [("desktop", "desktop"), ("xml", "metainfo.xml")]:
                output = Path(folder) / suffix
                subprocess.run(["msgfmt", "--" + kind,
                    "--template=" + str(ROOT / ("data/io.github.rafatosta.gtasks." + suffix + ".in")),
                    "-d", str(ROOT / "po"), "-o", str(output)], check=True)
                content = output.read_text()
                if kind == "desktop":
                    self.assertIn("Organize suas tarefas, localmente e com o Google", content)
                    self.assertIn("Organize your tasks, locally and with Google", content)
                    self.assertIn("Organiza tus tareas, localmente y con Google", content)
                else:
                    self.assertIn('xml:lang="pt-BR"', content)
                    self.assertIn('xml:lang="es"', content)
                    self.assertIn('xml:lang="zh-Hans-CN"', content)

    def test_every_appstream_text_is_translated(self):
        # msgfmt leaves a text without a translation in English and does not warn.
        xml = ET.parse(ROOT / "data/io.github.rafatosta.gtasks.metainfo.xml.in").getroot()
        texts = {node.text for node in xml.iter() if node.tag in ("summary", "p", "li", "caption")}
        for language in (ROOT / "po/LINGUAS").read_text().split():
            with self.subTest(language=language), tempfile.TemporaryDirectory() as folder:
                catalog = Path(folder) / "gtasks.mo"
                subprocess.run(["msgfmt", "-o", str(catalog), str(ROOT / f"po/{language}.po")], check=True)
                with catalog.open("rb") as file:
                    translated = gettext.GNUTranslations(file)
                self.assertEqual([text for text in texts if translated.gettext(text) == text], [])


class StandaloneBundleTest(unittest.TestCase):
    def test_translations_are_kept_in_the_single_file_bundle(self):
        manifest = json.loads((ROOT / 'io.github.rafatosta.gtasks.json').read_text())
        self.assertIs(manifest.get('separate-locales'), False,
                      'The GitHub bundle must not require a separate .Locale extension')
