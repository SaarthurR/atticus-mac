"""Translation boundaries and engine locale selection without live asks."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.test_onboarding_page import HARNESS

ROOT = Path(__file__).resolve().parents[1]


class I18nTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'darwin', 'macOS WebKit check')
    def test_simplified_chinese_pages_fit_in_light_and_dark_webkit(self):
        probes = {
            'settings': (780, 560, """
st.load({prefs:{uiLanguage:'auto', hotkeyLabel:'⌃⌥Space', speechModel:'whisper', whisperLanguage:'zh'}});
st.tab('general');
const choice = document.querySelector('[data-k=uiLanguage]');
if (choice.value !== 'auto' || document.documentElement.lang !== 'zh-Hans') throw Error('System language');
choice.value = 'zh-Hans'; choice.dispatchEvent(new Event('change'));
const label = choice.closest('.row').querySelector('b');
if (label.textContent !== '界面语言' || choice.selectedOptions[0].textContent !== '简体中文') throw Error('Language menu');
const rows = [...document.querySelectorAll('section .row')].filter(row => row.getBoundingClientRect().width);
if (!rows.length || rows.some(row => row.scrollWidth > row.clientWidth + 1)) throw Error('Settings overflow');
st.tab('voice');
const whisper = document.querySelector('[data-k=whisperLanguage]');
if (whisper.value !== 'zh' || whisper.selectedOptions[0].textContent !== '中文') throw Error('Whisper language');
const model = document.querySelector('[data-k=whisperModel]');
model.value = 'turbo'; model.dispatchEvent(new Event('change'));
st.whisper({server:true, models:[{id:'turbo', progress:.42}]});
if (document.getElementById('wtext').textContent !== '正在下载 42%…') throw Error('Whisper progress');
choice.value = 'en'; choice.dispatchEvent(new Event('change'));
if (label.textContent !== 'Interface language' || whisper.value !== 'zh') throw Error('Switch to English');
"""),
            'onboarding': (480, 420, """
document.getElementById('start').click();
document.getElementById('next').click();
document.getElementById('next').click();
ob.prefs({hotkeyLabel:'⌃⌥Space'});
ob.keys('⌃⌥Space');
await Promise.resolve();
const cap = document.querySelector('#trykeys [data-key=Space]');
if (cap.textContent !== '空格键' || !cap.classList.contains('lit')) throw Error('Shortcut caps');
const pages = [...document.querySelectorAll('.page')];
for (const page of pages) {
  pages.forEach(other => other.classList.toggle('on', other === page));
  if (page.scrollWidth > page.clientWidth + 1) throw Error('Onboarding overflow: ' + page.id);
}
"""),
            'ui': (320, 420, """
while (!window.ui) await new Promise(resolve=>setTimeout(resolve,10));
ui.notice('Thinking…');
if (document.getElementById('status').textContent !== '正在思考…') throw Error('Status');
ui.ask(['General', 'Copy', true, '']);
const card = document.querySelector('.ok.retry'), buttons = [...card.querySelectorAll('button')];
if (card.querySelector('b').textContent !== 'General' || card.querySelector('p').textContent !== 'Copy') throw Error('Model copy modified');
if (buttons.map(b=>b.textContent).join(',') !== '暂不,重试') throw Error('Retry buttons');
if (buttons.some(b=>b.scrollWidth > b.clientWidth + 1)) throw Error('Clipped button');
buttons[1].click();
ui.listen();
ui.selected(['Sample text', true, true]);
const picks = [...document.querySelectorAll('.picks button')];
if (picks.length !== 5 || picks[0].firstChild.textContent !== '纠错' || picks[4].firstChild.textContent !== '翻译') throw Error('Rewrite picks');
picks[4].click();
[...document.querySelectorAll('.picks button')].at(-1).click();
if (document.getElementById('ask').value !== 'Translate to ') throw Error('Translation command prefix');
ui.listen();
ui.words('Fix');
ui.think();
ui.rewrite(['Edited text', 'replace', true, 'Sample text']);
const actions = [...document.querySelectorAll('.rewrite button')];
if (actions.map(b=>b.textContent).join(',') !== '替换,重试,复制') throw Error('Rewrite buttons');
if (actions.some(b=>b.scrollWidth > b.clientWidth + 1)) throw Error('Clipped rewrite button');
actions[0].click();
"""),
        }
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            source, binary = temp / 'page.swift', temp / 'page'
            source.write_text(HARNESS)
            build = subprocess.run(['swiftc', str(source), '-o', str(binary)], capture_output=True, text=True, timeout=60)
            self.assertEqual(build.returncode, 0, build.stderr)
            replacements = {
                '/*TOKENS*/': (ROOT / 'ui/tokens.css').read_text(),
                '/*ORBS*/': (ROOT / 'ui/orbs.js').read_text(),
                '/*I18N*/': "window.atticusLanguage = window.atticusAutoLanguage = 'zh-Hans';\n" + (ROOT / 'ui/i18n.js').read_text(),
            }
            for name, (width, height, probe) in probes.items():
                page = temp / (name + '.html')
                html = (ROOT / 'ui' / page.name).read_text()
                for marker, content in replacements.items():
                    html = html.replace(marker, content)
                page.write_text(html)
                for theme in ('light', 'dark'):
                    with self.subTest(page=name, theme=theme):
                        script = ("while(document.readyState !== 'complete') await new Promise(r=>setTimeout(r,10));\n"
                                  "if(document.documentElement.lang !== 'zh-Hans') throw Error('Initial language');\n"
                                  + probe + "\nreturn matchMedia('(prefers-color-scheme: dark)').matches;")
                        run = subprocess.run([str(binary), str(page), str(width), str(height), script, theme],
                                             capture_output=True, text=True, timeout=30)
                        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                        out = json.loads(run.stdout.strip().splitlines()[-1])
                        self.assertEqual(out['result'], theme == 'dark')
                        if name == 'ui':
                            self.assertIn({'pick': 'r'}, out['posts'])
                            self.assertIn({'replace': True}, out['posts'])

    @unittest.skipUnless(shutil.which('node'), 'needs Node')
    def test_translation_engine_without_a_window(self):
        for name in ('settings', 'onboarding', 'ui'):
            page = (ROOT / 'ui' / (name + '.html')).read_text()
            self.assertIn('/*I18N*/', page)
            self.assertIn("window.i18n?.start(", page)
        script = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
global.window = {atticusLanguage:'it',atticusAutoLanguage:'de'};
global.navigator = {language:'en-US'};
global.Node = {TEXT_NODE:3};
let mutate;
global.MutationObserver = class { constructor(callback){mutate=callback} observe(){} disconnect(){} };
function element(text, personal=false, attrs={}) {
  return {childNodes:[{nodeType:3,nodeValue:text}], closest:()=>personal,
    matches:()=>false, hasAttribute:k=>k in attrs, getAttribute:k=>attrs[k], setAttribute:(k,v)=>attrs[k]=v};
}
const label=element('  General  '), dynamic=element('Continue'), personal=element('General',true);
const ask=element('',false,{placeholder:'Ask Atticus…'}), answer=element('General');
let elements=[label,dynamic,personal,ask];
global.document={documentElement:{},body:{},querySelectorAll(selector){
  if(selector==='body,body *') return elements;
  assert(!selector.includes('thread')); return [ask];
}};
const source=fs.readFileSync('ui/i18n.js','utf8');
const maps=JSON.parse(source.split('  const maps = ')[1].split(';\n  let language')[0]);
assert.deepEqual(Object.keys(maps).sort(),['de','es','fr','it','zh-Hans']);
for(const [lang,map] of Object.entries(maps)) {
  if(lang==='zh-Hans') assert(Object.keys(maps.it).every(key=>map[key]));
  else assert.deepEqual(Object.keys(map).sort(),Object.keys(maps.it).sort());
}
for(const [key,value] of Object.entries(maps['zh-Hans'])) {
  const tokens = text => (text.match(/%@|\{\d+\}|<\/?[a-z]+>/g) || []).sort();
  assert.deepEqual(tokens(value),tokens(key),key);
}
for(const map of Object.values(maps)) {
  assert(map.Automatic);
  for(const name of ['English','Italiano','Español','Français','Deutsch']) assert.equal(map[name],name);
}
eval(source);
i18n=window.i18n; i18n.start('page');
assert.equal(label.childNodes[0].nodeValue,'  Generale  ');
assert.equal(dynamic.childNodes[0].nodeValue,'Continua');
assert.equal(personal.childNodes[0].nodeValue,'General');
dynamic.childNodes[0].nodeValue='Back'; mutate(); assert.equal(dynamic.childNodes[0].nodeValue,'Indietro');
dynamic.childNodes[0].nodeValue='Unmapped new copy'; mutate(); assert.equal(dynamic.childNodes[0].nodeValue,'Unmapped new copy');
for(const [lang,expected] of [['es','General'],['fr','Général'],['de','Allgemein'],['zh-Hans','通用'],['en','General'],['it','Generale']]) {
  i18n.setLanguage(lang); assert.equal(label.childNodes[0].nodeValue,`  ${expected}  `);
}
i18n.setLanguage('auto'); assert.equal(label.childNodes[0].nodeValue,'  Allgemein  ');
i18n.setLanguage('it'); elements.push(answer); i18n.start('labels');
assert.equal(ask.getAttribute('placeholder'),'Chiedi ad Atticus…');
assert.equal(answer.childNodes[0].nodeValue,'General');
i18n.setLanguage('de'); assert.equal(answer.childNodes[0].nodeValue,'General');
i18n.setLanguage('zh-Hans'); assert.equal(ask.getAttribute('placeholder'),'问问 Atticus…');
assert.equal(i18n.t('Learned “{0}”','General $&'),'已记住“General $&”');
assert.equal(i18n.t('constructor'),'constructor');
assert.equal(answer.childNodes[0].nodeValue,'General');
delete window.atticusAutoLanguage;
for(const [id,language] of [['zh','zh-Hans'],['zh_CN','zh-Hans'],['zh-SG','zh-Hans'],['zh-Hans-TW','zh-Hans'],
                            ['zh-TW','en'],['zh-Hant-CN','en'],['zh-HK','en'],['zh-MO','en'],['es-MX','es']]) {
  Object.defineProperty(navigator,'language',{value:id,configurable:true}); i18n.setLanguage('auto');
  assert.equal(document.documentElement.lang,language,id);
}
console.log('translation engine passed');
"""
        result = subprocess.run(['node', '-e', script], cwd=ROOT, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('translation engine passed', result.stdout)

    def test_automatic_speech_stays_english_and_wake_word_is_unchanged(self):
        swift = (ROOT / 'Atticus.swift').read_text()
        helper = swift[swift.index('func supportedSpeechLocale('):swift.index('\nfunc applySharing')]
        self.assertIn('language: String = Prefs.str("uiLanguage") == "auto" ? "en" : Prefs.uiLanguage', helper)
        prepare = swift[swift.index('    func prepareSpeech()'):swift.index('    var text =')]
        self.assertIn('let choice = Prefs.str("uiLanguage")', prepare)
        self.assertIn('let language = choice == "auto" ? "en" : Prefs.uiLanguage', prepare)
        self.assertIn('supportedSpeechLocale(locales, language: language)', prepare)
        self.assertIn('if choice != Prefs.str("uiLanguage")', prepare)
        self.assertEqual(swift.count('SFSpeechRecognizer(locale: Locale(identifier: "en-US"))'), 2)

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS Locale check')
    def test_speech_uses_exact_engine_locale_or_english(self):
        swift = (ROOT / 'Atticus.swift').read_text()
        helper = swift[swift.index('func supportedSpeechLocale('):swift.index('\nfunc applySharing')]
        resolver = swift[swift.index('    static func resolveUILanguage('):swift.index('    static func num(')]
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        source = Path(temp.name) / 'locales.swift'
        source.write_text('import Foundation\nenum Prefs { static var uiLanguage = "en"; static var choice = "auto"; static func str(_ key: String) -> String { choice }\n' + resolver + '}\n' + helper + '''
for code in ["it", "es", "fr", "de"] {
    let exact = Locale(identifier: code + "-CH")
    Prefs.uiLanguage = code; Prefs.choice = "auto"
    precondition(supportedSpeechLocale([exact]).identifier == "en-US")
    Prefs.choice = code
    precondition(supportedSpeechLocale([exact]) == exact)
    precondition(supportedSpeechLocale([]).identifier == "en-US")
    precondition(supportedSpeechLocale([Locale(identifier:"en-US"), exact], language:code) == exact)
    precondition(supportedSpeechLocale([Locale(identifier:"en-US")], language:code).identifier == "en-US")
    precondition(Prefs.resolveUILanguage(code + "-CH") == code)
}
precondition(supportedSpeechLocale([Locale(identifier:"en-GB")], language:"en").identifier == "en-US")
precondition(supportedSpeechLocale([], language:"it").identifier == "en-US")
for id in ["zh", "zh_CN", "zh-SG", "ZH_cn", "zh-Hans", "zh-Hans-HK"] {
    precondition(Prefs.resolveUILanguage(id) == "zh-Hans", id)
    precondition(Prefs.resolveUILanguage("auto", preferredLanguage: id) == "zh-Hans", id)
}
for id in ["zh-TW", "zh-HK", "zh-MO", "zh-Hant-CN", "yue-HK", "ja-JP"] {
    precondition(Prefs.resolveUILanguage(id) == "en", id)
    precondition(Prefs.resolveUILanguage("auto", preferredLanguage: id) == "en", id)
}
precondition(Prefs.resolveUILanguage("auto", preferredLanguage: nil) == "en")
let cn = Locale(identifier: "zh-Hans-CN"), sg = Locale(identifier: "zh_SG"), tw = Locale(identifier: "zh-TW"), en = Locale(identifier: "en-US")
Prefs.uiLanguage = "zh-Hans"; Prefs.choice = "zh-Hans"
precondition(supportedSpeechLocale([tw, sg, cn, en]) == cn)
precondition(supportedSpeechLocale([tw, sg, en]) == sg)
precondition(supportedSpeechLocale([tw, en]) == en)
precondition(supportedSpeechLocale([]) == en)
Prefs.choice = "auto"
precondition(supportedSpeechLocale([cn, en]) == en)
print("locale selection passed")
''')
        result = subprocess.run(['swift', str(source)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('locale selection passed', result.stdout)
