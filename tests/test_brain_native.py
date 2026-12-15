"""Exercise SettingsWindow → atticus.py --state → WebKit with a learned shortcut."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

DRIVER = r'''
NSApplication.shared.setActivationPolicy(.accessory)
DispatchQueue.main.async {
    settings.open(tab: "memory")
    Timer.scheduledTimer(withTimeInterval: 0.1, repeats: true) { _ in
        settings.web?.evaluateJavaScript("""
        (() => {
          const row = document.querySelector('[data-profile-id]');
          if (!row) return;
          document.getElementById('showBrain').click();
          return [row.value, document.querySelector('#memoryCanvas g[id^=dot]')?.getAttribute('aria-label')];
        })()
        """) { value, _ in
            if let labels = value as? [String] { print(labels.joined(separator: "|")); exit(0) }
        }
    }
}
DispatchQueue.main.asyncAfter(deadline: .now() + 12) { print("Settings did not render the saved fact"); exit(1) }
NSApplication.shared.run()
'''


class BrainTests(unittest.TestCase):
    def test_profile_with_learned_shortcut(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / 'settings.json').write_text('{"stats":false,"apiBase":"https://example.invalid"}')
            (d / 'skills.json').write_text('{"open notebook":{"cmds":[],"reply":"Notebook opened."}}')
            fact = dict(id='f1', category='basics', kind='name', value='Mira', source='you', date='2026-01-01')
            (d / 'me.json').write_text(json.dumps({'version': 2, 'facts': [fact]}))

            # Skip onboarding and background startup. Keep the real window, helper and message handlers.
            src = (ROOT / 'Atticus.swift').read_text()
            start = src.index('if !UserDefaults.standard.bool(forKey: "onboarded")', src.index('let onboarding = Onboarding()'))
            end = src.index('let launched = Date()', start)
            (d / 'main.swift').write_text(src[:start] + src[end:src.index('let delegate = Delegate()')] + DRIVER)
            build = subprocess.run(['swiftc', d / 'main.swift', '-o', d / 'Atticus'], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            env = dict(os.environ, ATTICUS_DIR=tmp, ATTICUS_RESOURCES_DIR=str(ROOT))
            app = subprocess.run([d / 'Atticus'], env=env, capture_output=True, text=True, timeout=25)
            self.assertEqual(app.returncode, 0, app.stdout + app.stderr)
            self.assertIn('name: Mira|name: Mira', app.stdout)
