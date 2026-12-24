"""ui/settings.html in a real offscreen WKWebView with a recording bridge: no app, window or user settings."""
import contextlib
import io
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''import Cocoa
import WebKit
// Loads the page like SettingsWindow, runs argv[2] as an async function body, prints {"result", "posts"}.
final class Harness: NSObject, WKScriptMessageHandler, WKNavigationDelegate {
    var posts: [Any] = []
    func userContentController(_ c: WKUserContentController, didReceive m: WKScriptMessage) { posts.append(m.body) }
    func webView(_ v: WKWebView, didFinish n: WKNavigation!) {
        v.callAsyncJavaScript(CommandLine.arguments[2], arguments: [:], in: nil, in: .page) { r in
            switch r {
            case .success(let x):
                let out = try! JSONSerialization.data(withJSONObject: ["result": x ?? NSNull(), "posts": self.posts])
                print(String(data: out, encoding: .utf8)!); exit(0)
            case .failure(let e): print(e); exit(1)
            }
        }
    }
}
let nsapp = NSApplication.shared
let h = Harness(), cfg = WKWebViewConfiguration()
cfg.userContentController.add(h, name: "st")
let v = WKWebView(frame: NSRect(x: 0, y: 0, width: 780, height: 560), configuration: cfg)
v.navigationDelegate = h
v.loadHTMLString(try! String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8), baseURL: nil)
DispatchQueue.main.asyncAfter(deadline: .now() + 20) { print("timeout"); exit(1) }
nsapp.run()
'''
SETUP = '''
st.load({prefs: {hotkeyLabel: '⌃⌥Space', volume: .16, meeting: true}});
const use = {asks: 0, usd: 0, secs: 0};
st.state({today: use, week: use, all: use, rules: ['Keep it short'], skills: [{say: 'focus mode', reply: 'Done'}],
  me: {facts: [{id: 'f1', category: 'basics', kind: 'name', value: 'Sam', source: 'you', date: ''}]}, plan: {ok: true, text: 'Ready'}});
const tick = ms => new Promise(r => setTimeout(r, ms));
'''


@unittest.skipUnless(sys.platform == 'darwin', 'macOS WebKit page check')
class SettingsPageTests(unittest.TestCase):
    def test_brain_limits_shared_name_connections(self):
        out = self.page("""
const edges = values => brainEdges(values.map(value => ({value, category:'notes', kind:'note'})));
const names = ['Luma','Kivo','Tavi','Nori','Zuno','Bela','Pavo'];
return [edges(Array(6).fill('Luma')).length, edges([names.join(' '), ...names]).length,
        edges(['Luma Luma', 'Luma']).map(e => e[2])];
""")
        self.assertEqual(out['result'], [0, 6, ['Both mention Luma']])

    def test_auto_minimize_hydrates_and_updates_without_reopening_settings(self):
        out = self.page("""
st.load({prefs:{hotkeyLabel:'⌃⌥Space',autoMinimize:true}});
const toggle=document.querySelector('[data-k=autoMinimize]'), first=toggle.checked;
toggle.click();st.load({prefs:{hotkeyLabel:'⌃⌥Space',autoMinimize:true}});const fromBox=toggle.checked;
st.load({prefs:{hotkeyLabel:'⌃⌥Space',autoMinimize:false}});
return {first,fromBox,off:!toggle.checked};
""")
        self.assertEqual(out['result'], {'first':True,'fromBox':True,'off':True})
        self.assertEqual([p for p in out['posts'] if p.get('k')=='autoMinimize'], [{'do':'set','k':'autoMinimize','v':False}])
        native=(ROOT/'Atticus.swift').read_text()
        self.assertIn('Atticus.settings.apply("autoMinimize", on); Atticus.settings.push()',native)
        self.assertIn('if k == "autoMinimize" { app.js("autoMinimize", Prefs.bool("autoMinimize")) }',native)

    def test_segmented_choices_use_radio_keys_and_skip_disabled_options(self):
        out = self.page('''
st.load({prefs:{hotkeyLabel:'⌃⌥Space',routing:'balanced',client:'claude',dictateHotkeyLabel:'fn',dictateMode:'verbatim'}});
st.tab('brain');
const group=document.querySelector('[data-k=routing]'), choices=[...group.querySelectorAll('button')];
choices[1].focus(); choices[1].dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));
const after=[group.getAttribute('role'),choices.map(b=>b.getAttribute('role')),choices.map(b=>b.getAttribute('aria-checked')),choices.map(b=>b.tabIndex)];
choices[2].dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowDown',bubbles:true,cancelable:true}));
st.load({prefs:{hotkeyLabel:'⌃⌥Space',client:'pi',dictateMode:'cleanup',dictateHotkeyLabel:'fn'}}); st.tab('dictation');
const mode=document.querySelector('[data-k=dictateMode] button');
mode.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));
return [after,mode.tabIndex];
''')
        self.assertEqual(out['result'], [['radiogroup', ['radio']*3, ['false','false','true'], [-1,-1,0]], 0])
        changes = [p for p in out['posts'] if isinstance(p, dict) and p.get('do') == 'set']
        self.assertEqual(changes, [{'do':'set','k':'routing','v':'capable'}, {'do':'set','k':'routing','v':'cheapest'}])

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()

    def browser(self):   # tests that only read files need no compiler
        src, binary = Path(self.tmp.name) / 'page.swift', Path(self.tmp.name) / 'page'
        if not binary.exists():
            src.write_text(HARNESS)
            built = subprocess.run(['swiftc', str(src), '-o', str(binary)], capture_output=True, text=True)
            assert built.returncode == 0, built.stderr
        return str(binary)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def page(self, script, translated=False):
        path = Path(self.tmp.name) / 'settings.html'
        html = (ROOT / 'ui/settings.html').read_text().replace('/*TOKENS*/', (ROOT / 'ui/tokens.css').read_text())
        if translated:
            i18n = "window.atticusAutoLanguage = 'en';\n" + (ROOT / 'ui/i18n.js').read_text()
            html = html.replace('/*I18N*/', i18n)
        path.write_text(html)
        p = subprocess.run([self.browser(), str(path), SETUP + script], capture_output=True, text=True,
                           timeout=30, env={**os.environ, 'ATTICUS_DIR': self.tmp.name})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return json.loads(p.stdout.strip().splitlines()[-1])

    def test_models_show_one_short_localized_line_for_the_selected_mode(self):
        html = (ROOT / 'ui/settings.html').read_text().replace('/*TOKENS*/', (ROOT / 'ui/tokens.css').read_text()).replace('/*I18N*/', (ROOT / 'ui/i18n.js').read_text())
        page = Path(self.tmp.name) / 'settings.html'
        page.write_text(html)
        script = SETUP + r"""
st.tab('brain');
const lines=[], translated=[], fits=[];
for(const language of ['en','it','de','es','fr']) {
  st.load({prefs:{hotkeyLabel:'⌃⌥Space',routing:'balanced',uiLanguage:language}});
  for(const mode of ['cheapest','balanced','capable']) {
    document.querySelector('[data-k=routing] [data-v='+mode+']').click();
    await tick(30);
    const note=$('routingwhy'), text=note.textContent;
    if(language==='en')lines.push(text); else translated.push(text);
    const style=getComputedStyle(note);
    fits.push(note.children.length===0 && note.getBoundingClientRect().height<=parseFloat(style.lineHeight)+1
      && note.scrollWidth<=note.clientWidth && !/[×≈]|\d/.test($('models').textContent));
  }
}
return {lines,translated,fits};
"""
        p = subprocess.run([self.browser(), str(page), script], capture_output=True, text=True,
                           timeout=30, env={**os.environ, 'ATTICUS_DIR': self.tmp.name})
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        out = json.loads(p.stdout.strip().splitlines()[-1])
        lines = ['Haiku for everything. Lightest on your plan.',
                 'Haiku for quick asks; work model otherwise.',
                 'Work model for everything. Highest plan use.']
        self.assertEqual(out['result']['lines'], lines)
        self.assertTrue(all(out['result']['fits']))
        self.assertTrue(all(t not in lines for t in out['result']['translated']))
        self.assertEqual(len(set(out['result']['translated'])), 12)
        changes = [p for p in out['posts'] if isinstance(p, dict) and p.get('k') == 'routing']
        self.assertEqual([p['v'] for p in changes], ['cheapest','balanced','capable'] * 5)

    def test_type_right_away_is_one_switch_beside_the_shortcut(self):
        sys.path.insert(0, str(ROOT)); import atticus
        page, i18n = (ROOT / 'ui/settings.html').read_text(), (ROOT / 'ui/i18n.js').read_text()
        self.assertEqual(atticus.switches().get('typeRight'), 'Type right away')   # settings by voice find it too
        self.assertNotIn('data-k="input"', page); self.assertNotIn('P.input', page)
        maps = json.loads(i18n.split('  const maps = ')[1].split(';\n  let language')[0])
        for text in ['Type right away', 'Start typing after the shortcut to ask in words.']:
            self.assertTrue(all(text in mapping for mapping in maps.values()), text)
        for text in ['Shortcut opens', 'Typing', 'Press to type. Return sends.']:
            self.assertNotIn(f'"{text}":', i18n)
        out = self.page("""st.load({prefs:{hotkeyLabel:'⌃⌥Space',typeRight:true,talkMode:'hold'}});
            const t=document.querySelector('[data-k=typeRight]'), mode=document.querySelector('[data-k=talkMode]');
            const before=[t.checked, mode.closest('.row').hidden, t.closest('.group')===mode.closest('.group'), $('schint').textContent];
            t.click(); await tick(20); return [...before, t.checked];""")
        self.assertEqual(out['result'], [True, False, True, 'Hold it, talk, let go.', False])
        self.assertTrue(any(isinstance(p, dict) and p.get('do') == 'set' and p.get('k') == 'typeRight' and p.get('v') is False for p in out['posts']))

    def test_wake_word_defaults_off_and_saves_one_toggle(self):
        out = self.page("""const wake=document.querySelector('[data-k=wakeWord]');
            const before=wake.checked; wake.click(); await tick(20);
            st.load({prefs:{hotkeyLabel:'⌃⌥Space',wakeWord:false}});
            return [before,wake.checked,wake.closest('section').id === 'voice',wake.closest('.row').previousElementSibling === document.querySelector('[data-k=microphone]').closest('.row')];""")
        self.assertEqual(out['result'], [False, False, True, True])
        self.assertIn({'do': 'set', 'k': 'wakeWord', 'v': True}, out['posts'])

    def test_model_suggestion_switch_is_independent_and_keep_model_is_visible(self):
        out = self.page("""st.load({prefs:{hotkeyLabel:'⌃⌥Space',modelSuggestions:false,tips:false,model:'opus',routing:'capable'}});
            const toggle=document.querySelector('[data-k=modelSuggestions]');
            const before=toggle.checked; toggle.click(); await tick(20);
            return [before,toggle.checked,P.tips,
                document.querySelector('[data-k=model] .on').dataset.v,document.querySelector('[data-k=routing] .on').dataset.v];""")
        self.assertEqual(out['result'], [False, True, False, 'opus', 'capable'])
        self.assertEqual([p for p in out['posts'] if p.get('do') == 'set'],
                         [{'do':'set','k':'modelSuggestions','v':True}])

    def test_drawing_model_saves_and_restores_the_selected_choice(self):
        out = self.page("""st.load({prefs:{hotkeyLabel:'⌃⌥Space',routing:'balanced',drawModel:'sonnet'}});
            const group=document.querySelector('[data-k=drawModel]');
            group.querySelector('[data-v=opus]').click(); await tick(20);
            st.load({prefs:{hotkeyLabel:'⌃⌥Space',routing:'balanced',drawModel:'opus'}});
            return [...group.querySelectorAll('.on')].map(b=>b.dataset.v);""")
        self.assertEqual(out['result'], ['opus'])
        self.assertIn({'do': 'set', 'k': 'drawModel', 'v': 'opus'}, out['posts'])

    def test_wake_word_name_saves_trimmed_and_shows_saved(self):
        out = self.page("""const name=document.querySelector('[data-k=wakeWordName]');
            st.load({prefs:{hotkeyLabel:'⌃⌥Space',wakeWordName:'Jarvis'}}); const shown=name.value;
            name.value='  Friday '; name.dispatchEvent(new Event('change')); await tick(20);
            return shown;""")
        self.assertEqual(out['result'], 'Jarvis')
        self.assertIn({'do': 'set', 'k': 'wakeWordName', 'v': 'Friday'}, out['posts'])

    def test_voice_speed_saves_on_release_and_speaks_one_demo(self):
        out = self.page("""st.load({prefs:{hotkeyLabel:'⌃⌥Space',voiceRate:196}});
            const r=document.querySelector('[data-k=voiceRate]'), shown=[r.value,$('ratev').textContent];
            for (const v of [220,240,252]) { r.value=v; r.dispatchEvent(new Event('input')); }
            await tick(20); const dragging=[$('ratev').textContent];
            r.dispatchEvent(new Event('change')); await tick(20);
            window.i18n.setLanguage('it'); r.dispatchEvent(new Event('change')); await tick(20);
            return [...shown,...dragging];""", translated=True)
        self.assertEqual(out['result'], ['196', '1.1×', '1.4×'])
        speed = [p for p in out['posts'] if p.get('k') == 'voiceRate' or p.get('do') == 'testVoice']
        self.assertEqual(speed, [{'do': 'set', 'k': 'voiceRate', 'v': 252}, {'do': 'testVoice', 'text': 'This is how fast I will talk.'},
                                 {'do': 'set', 'k': 'voiceRate', 'v': 252}, {'do': 'testVoice', 'text': 'Ecco quanto velocemente parlerò.'}])   # drag ticks post nothing
        native = (ROOT/'Atticus.swift').read_text()
        self.assertIn('"voiceRate": 196]', native)
        self.assertIn('rate: Double = Prefs.num("voiceRate")', native)
        test_voice = native[native.index('case "testVoice":'):native.index('case "preview":')]
        self.assertLess(test_voice.index('app.shush()'), test_voice.index('b["text"]'))   # a playing demo stops before the next starts

    def test_sharing_switch_shows_saved_choice(self):
        out = self.page("""st.load({prefs:{hotkeyLabel:'⌃⌥Space',hideWhenSharing:true}});
            const before=document.querySelector('[data-k=hideWhenSharing]').checked;
            st.load({prefs:{hotkeyLabel:'⌃⌥Space',hideWhenSharing:false}});
            return [before,document.querySelector('[data-k=hideWhenSharing]').checked];""")
        self.assertEqual(out['result'], [True, False])
        self.assertNotIn({'do': 'set', 'k': 'hideWhenSharing', 'v': False}, out['posts'])

    def test_row_lines_stay_short(self):
        page = (ROOT / 'ui/settings.html').read_text()
        lines = [re.sub(r'<i class="info"[^>]*>i</i>|<[^>]+>', '', m).strip() for m in re.findall(r'</b><span[^>]*>(.*?)</span></div>', page) if '${' not in m]
        self.assertGreater(len(lines), 40)
        self.assertEqual([t for t in lines if len(t.split()) > 14], [])   # rare detail goes in an info tip
        self.assertTrue(all(re.search(r'<i class="info" title="[^"]+">i</i></span>', m) for m in re.findall(r'<span>[^<]*<i class="info".*?</span>', page)))
        self.assertIn('Risky actions need approval. Background agents use a scratch folder.', page)

    def test_whisper_rows_follow_the_speech_model_and_report_status(self):
        out = self.page("""const rows=()=>[...document.querySelectorAll('[data-w]')].map(r=>!r.hidden);
            const W=(over,models)=>({server:true,model:'turbo',running:false,error:null,models:models||[{id:'turbo',name:'Turbo',size:'574 MB',have:false,progress:null},
              {id:'large',name:'Large v3',size:'1.1 GB',have:true,progress:null},{id:'small',name:'Small',size:'190 MB',have:false,progress:.42}],...over});
            const shown=()=>[$('wtext').textContent,['winstall','wdownload','wcancel'].filter(b=>!$(b).hidden).join()];
            P.speechModel='speech'; P.whisperModel='turbo'; paint();
            st.whisper(W({server:false}));
            const early=rows(); set('speechModel','speech'); const speech=rows(), stored=[!$('wstored').hidden,$('wstoredb').textContent];
            document.querySelector('[data-k=speechModel] [data-v=whisper]').click(); const whisper=rows();
            const states=[shown()]; st.whisper(W({server:false,installing:true})); states.push(shown());
            st.whisper(W({server:true})); states.push(shown(), [$('wdownload').textContent]);
            $('wdownload').click();
            document.querySelector('[data-k=whisperModel]').value='small'; document.querySelector('[data-k=whisperModel]').onchange(); states.push(shown()); $('wcancel').click();
            document.querySelector('[data-k=whisperModel]').value='large'; document.querySelector('[data-k=whisperModel]').onchange(); states.push(shown(), [$('wtext').closest('.row').hidden]); $('wstoredb').querySelector('button').click(); const after=P.speechModel;
            document.querySelector('[data-k=whisperModel]').value='turbo'; document.querySelector('[data-k=whisperModel]').onchange();
            st.whisper(W({error:'Download failed. Check your connection and try again.'})); states.push(shown()); $('wdownload').click();
            const lang=document.querySelector('[data-k=whisperLanguage]'); lang.value='id'; lang.onchange();
            return [early,speech,whisper,states,P.whisperLanguage,lang.value,stored,after];""")
        self.assertEqual(out['result'], [[False] * 3, [False] * 3, [True] * 3,
            [['Needs whisper.cpp.', 'winstall'], ['Installing whisper.cpp… You can keep using your Mac.', ''], ['Model not downloaded.', 'wdownload'], ['Download 574 MB'], ['Downloading 42%…', 'wcancel'],
             ['Ready. Runs on this Mac.', ''], [True], ['Download failed. Check your connection and try again.', 'wdownload']], 'id', 'id', [True, 'Delete Large v3 · 1.1 GB'], 'speech'])
        for m in [{'do': 'set', 'k': 'speechModel', 'v': 'whisper'}, {'do': 'set', 'k': 'whisperModel', 'v': 'small'}, {'do': 'set', 'k': 'whisperLanguage', 'v': 'id'},
                  {'do': 'whisperDownload', 'id': 'turbo'}, {'do': 'whisperCancel', 'id': 'small'}, {'do': 'whisperDelete', 'id': 'large'}]:
            self.assertIn(m, out['posts'])

    def test_whisper_install_button_posts_install(self):
        out = self.page("""st.tab('voice'); set('speechModel','whisper'); st.whisper({server:false,models:[]}); $('winstall').click();
            const sel=document.querySelector('[data-k=whisperModel]'); sel.focus(); st.whisper({server:true,models:[]}); st.whisper({server:true,models:[]});
            return [document.activeElement===sel,$('wtext').textContent];""")
        self.assertEqual(out['result'], [True, 'Model not downloaded.'])
        self.assertIn({'do': 'whisperInstall'}, out['posts'])

    def test_notice_shows_and_its_action_runs_once(self):
        out = self.page('''st.notice({text: 'Couldn’t save that change, so the old setting is back.'});
            const shown = !$('notice').hidden && $('noticebtn').hidden;
            let ran = 0; showNotice('Rule forgotten.', 'Undo', () => ran++); $('noticebtn').click();
            return [shown, ran, $('notice').hidden];''')
        self.assertEqual(out['result'], [True, 1, True])

    def test_dictation_stays_off_until_its_shortcut_is_recorded(self):
        out = self.page("""const field=$('dictatechange'),mode=()=>document.querySelector('[data-k=dictateMode]').closest('.row').classList.contains('dim');
            const before=[field.textContent,$('dictateclear').hidden,mode()];
            field.click(); await tick(20); const typing=[field.textContent,field.classList.contains('rec')];
            st.rec('⌃⌥'); const held=[...field.querySelectorAll('.cap')].map(c=>c.textContent).join('');
            st.load({prefs:{hotkeyLabel:'⌃⌥Space',dictateHotkeyLabel:'⌃⌥D'}});
            const set=[[...field.querySelectorAll('.cap')].map(c=>c.textContent).join(''),field.classList.contains('rec'),$('dictateclear').hidden,mode()];
            $('dictateclear').click(); await tick(20);
            return [before,typing,held,set];""")
        self.assertEqual(out['result'], [['Record Shortcut', True, True], ['Type Shortcut', True], '⌃⌥', ['⌃⌥D', False, False, False]])
        self.assertIn({'do': 'recordDictate'}, out['posts'])
        self.assertIn({'do': 'clearDictate'}, out['posts'])

    def test_a_greyed_row_ignores_clicks_and_keys_until_it_is_live_again(self):
        out = self.page("""const click=b=>{b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect();document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.click();};
            const key=b=>{b.focus();document.activeElement.dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight',bubbles:true,cancelable:true}));};
            const btn=(k,v)=>document.querySelector(`[data-k=${k}] [data-v=${v}]`), saved=()=>[P.drawModel,P.dictateMode];
            const tries=()=>{st.tab('brain');click(btn('drawModel','opus'));key(btn('drawModel','sonnet'));
              st.tab('dictation');click(btn('dictateMode','cleanup'));key(btn('dictateMode','verbatim'));return saved();};
            st.load({prefs:{hotkeyLabel:'⌃⌥Space',client:'claude',routing:'capable',drawModel:'sonnet',dictateMode:'verbatim'}});
            const off=tries();
            st.load({prefs:{hotkeyLabel:'⌃⌥Space',client:'claude',routing:'balanced',drawModel:'sonnet',dictateMode:'verbatim',dictateHotkeyLabel:'fn'}});
            st.tab('brain');click(btn('drawModel','opus'));const drawn=P.drawModel;
            st.tab('dictation');key(btn('dictateMode','verbatim'));
            return [off,drawn,P.dictateMode];""")
        self.assertEqual(out['result'], [['sonnet', 'verbatim'], 'opus', 'cleanup'])
        changes = [p for p in out['posts'] if isinstance(p, dict) and p.get('do') == 'set']
        self.assertEqual(changes, [{'do':'set','k':'drawModel','v':'opus'}, {'do':'set','k':'dictateMode','v':'cleanup'}])

    def test_globe_key_fix_shows_only_while_macos_takes_fn(self):
        out = self.page("""st.load({prefs:{hotkeyLabel:'⌃⌥Space',dictateHotkeyLabel:'fn'},globeTaken:true});
            const row=$('globefix'), shown=[!row.hidden,row.textContent.includes('Set Press 🌐 key to Do Nothing'),$('dictatehint').textContent];
            row.querySelector('button').click(); await tick(20); st.globe(false);
            return [shown,row.hidden];""")
        self.assertEqual(out['result'], [[True, True, 'Hold to talk. Double-tap to lock.'], True])
        self.assertIn({'do': 'globeKey'}, out['posts'])

    def test_cleanup_is_disabled_with_a_reason_for_pi_and_devin(self):
        out = self.page("""const state=client=>{st.load({prefs:{client,hotkeyLabel:'⌃⌥Space',dictateHotkeyLabel:'⌃⌥D',dictateMode:'cleanup'}});
            const clean=document.querySelector('[data-k=dictateMode] [data-v=cleanup]');
            return [clean.disabled,$('dictatemodehint').textContent];};
            return [state('pi'),state('devin'),state('codex'),state('claude')];""")
        self.assertEqual(out['result'], [[True, 'Clean up needs Claude.'],
                                         [True, 'Clean up needs Claude.'],
                                         [True, 'Clean up needs Claude.'],
                                         [False, 'Clean up drops fillers, fixes misheard words.']])

    def test_dictation_clash_warns_in_its_row_then_settles(self):
        out = self.page("""st.load({prefs:{hotkeyLabel:'⌃⌥Space',dictateHotkeyLabel:'⌃⌥D'},dictateHotkeyTaken:true});
            const taken=[$('dictatehint').textContent,$('dictatehint').className,$('dictatechange').classList.contains('bad')];
            $('dictatechange').click(); await tick(20); st.taken('dictate',true); st.load({prefs:{hotkeyLabel:'⌃⌥Space',dictateHotkeyLabel:'⌃⌥D'}});
            const own=[$('dictatehint').textContent,$('dictatehint').className,$('schint').className];
            return [taken,own];""")
        taken, own = out['result']
        self.assertEqual(taken[1:], ['taken', True])
        self.assertIn('Another app uses this shortcut', taken[0])
        self.assertEqual(own, ['That’s already your Atticus shortcut. Kept your old one.', 'warn', ''])

    def test_sections_open_at_top_and_apps_opens_under_account(self):
        out = self.page("""const main=document.querySelector('main');st.tab('brain');main.scrollTop=300;const scrolled=main.scrollTop>0;
            st.tab('account');st.tab('brain');const top=main.scrollTop;st.tab('apps');
            return [scrolled,top,$('apps').classList.contains('on'),document.querySelector('nav button.on')?.dataset.s];""")
        self.assertEqual(out['result'], [True, 0, True, 'account'])
        self.assertIn({'do': 'apps'}, out['posts'])

    def test_smallest_window_shows_every_sidebar_row_and_clips_no_page(self):
        native = (ROOT / 'Atticus.swift').read_text()
        width, height = map(int, re.search(r'w\.contentMinSize = NSSize\(width: (\d+), height: (\d+)\)', native[native.index('final class SettingsWindow'):]).groups())
        out = self.page(f"""const html=document.documentElement;html.style.width=document.body.style.width='{width}px';html.style.height=document.body.style.height='{height}px';
            st.apps([{{id:'Notes',name:'Notes',icon:'',suggested:true,status:'new'}},{{id:'Mail',name:'Mail',icon:'',suggested:true,status:'new'}}]);
            st.state({{today:{{asks:140,usd:12.5,secs:3.8,agentCalls:20,agentUsd:4.25}},week:{{asks:140,usd:12.5,secs:3.8}},all:{{asks:140,usd:12.5,secs:3.8}},rules:[],skills:[],plan:{{ok:true,text:'Ready'}}}});
            const nav=document.querySelector('nav'), out=[];
            if(nav.scrollHeight>nav.clientHeight) out.push('sidebar '+nav.scrollHeight+' > '+nav.clientHeight);
            for(const s of [...document.querySelectorAll('main > section')].map(e=>e.id).filter(id=>id!=='find')){{
              st.tab(s); await tick(350); const edge=$(s).getBoundingClientRect().right+1;
              for(const e of $(s).querySelectorAll('*')){{const r=e.getBoundingClientRect(); if(r.width&&r.right>edge) out.push(s+': '+(e.id||e.className||e.tagName)+' '+Math.round(r.right-edge));}}
            }}
            return out;""")
        self.assertEqual(out['result'], [])

    def test_nix_install_shows_its_real_update_path(self):
        out = self.page("""st.load({prefs:{hotkeyLabel:'⌃⌥Space'},managedUpdates:true,update:'Run nix profile upgrade or nix run again.',version:'1.3.3 · Nix'});
            return [$('autoUpdateRow').hidden,$('checkUpdate').hidden,$('updateTitle').textContent,$('upstatus').textContent,$('aboutver').textContent];""")
        self.assertEqual(out['result'], [True, True, 'Updates are managed by Nix', 'Run nix profile upgrade or nix run again.', 'Version 1.3.3 · Nix'])

    def test_retired_settings_are_hidden_and_keep_saved_values(self):
        sys.path.insert(0, str(ROOT)); import atticus
        source, page = (ROOT / 'Atticus.swift').read_text(), (ROOT / 'ui/settings.html').read_text()
        retired = re.findall(r'"(\w+)"', source[source.index('static let retiredKeys'):source.index(']', source.index('static let retiredKeys'))])
        self.assertIn('workIn', retired)
        defaults = source[source.index('static let defaults'):source.index('static let retiredKeys')]
        self.assertIn('"quietAudio": false', defaults)
        self.assertNotIn('retiredKeys.filter', source)
        for key in retired:
            with self.subTest(key=key):
                self.assertIn(f'"{key}":', defaults)   # new users still receive a value
                self.assertNotIn(f'data-k="{key}"', page)
                self.assertNotIn(key, atticus.switches())
                self.assertNotIn(key, atticus.picks())
        self.assertEqual(len(page.split('<nav>')[1].split('</nav>')[0].split('data-s=')) - 1, 11)   # 10 pages and Report feedback

    def test_pages_wear_their_sidebar_color_and_row_actions_show_on_focus(self):
        out = self.page("""document.body.classList.add('reduce');
            const nav=[...document.querySelectorAll('nav button[data-s] .ni')].map(i=>i.style.background);
            const titled=[...document.querySelectorAll('nav button[data-s] .ni')].map(i=>$(i.parentNode.dataset.s).querySelector('h1 .ni')?.style.background===i.style.background);
            st.load({prefs:{hotkeyLabel:'⌃⌥Space'},routines:[{id:'r',kind:'interval',every:3600,ask:'Check'}]}); const x=$('routines').querySelector('.x');
            const reveal=[...document.styleSheets[0].cssRules].find(r=>r.selectorText?.includes('.row:hover > .x'))?.selectorText||'';   // a windowless view never takes focus
            return [new Set(nav).size===nav.length,titled,getComputedStyle(x).opacity,reveal.includes('.row:focus-within > .x'),!!$('general').querySelector('[data-do=quit]'),!!$('account').querySelector('[data-do=quit]')];""")
        distinct, titled, hidden, keyboard, quit_general, quit_account = out['result']
        self.assertTrue(distinct)
        self.assertEqual(titled, [True] * 9 + [False])   # About has its own big icon
        self.assertEqual((hidden, keyboard), ('0', True))
        self.assertEqual((quit_general, quit_account), (True, False))

    def test_search_finds_rows_on_every_page_and_opens_the_one_clicked(self):
        out = self.page("""const q=$('setq'), find=text=>{q.value=text;q.oninput();return [...$('find').querySelectorAll('h3')].map(h=>h.textContent);};
            const voice=find('VOICE'), none=find('zzqx'), empty=$('find').textContent;
            $('findbtn').click(); const open=q.parentNode.classList.contains('finding');
            find('preview window'); $('find').querySelector('.row').click(); await tick(20);
            const opened=[document.querySelector('section.on').id,document.querySelector('nav button.on').dataset.s,q.value,document.querySelector('[data-k=miniScreen]').closest('.row').classList.contains('flash'),open,q.parentNode.classList.contains('finding')];
            find('speech'); q.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true})); const back=document.querySelector('section.on').id;
            st.load({prefs:{hotkeyLabel:'⌃⌥Space',uiLanguage:'it'}}); const it=find('microfono');
            return [voice,none,empty,opened,back,it,$('find').querySelectorAll('[id]').length];""", translated=True)
        voice, none, empty, opened, back, it, ids = out['result']
        self.assertEqual(voice[0], 'Voice & Sound')
        self.assertEqual(none, []); self.assertIn('No results', empty)
        self.assertEqual(opened, ['box', 'box', '', True, True, False])   # the icon opens the field; a picked result folds it back
        self.assertEqual(back, 'box')
        self.assertIn('Voce e suono', it)
        self.assertEqual(ids, 0)

    def test_long_asks_always_move_so_there_is_no_choice(self):
        sys.path.insert(0, str(ROOT)); import atticus
        for gone in ('agentsAuto', 'longAsks'):
            self.assertNotIn(gone, (ROOT / 'ui/settings.html').read_text())
            self.assertNotIn(gone, atticus.switches())
            self.assertNotIn(gone, atticus.picks())
        self.assertEqual(atticus.picks()['dictateMode'][1], {'Verbatim': 'verbatim', 'Clean up': 'cleanup'})

    def test_scheduled_routines_list_and_remove(self):
        out = self.page("""st.load({prefs:{hotkeyLabel:'⌃⌥Space'},routines:[
              {id:'weekday',kind:'time',at:'08:00',days:'weekdays',ask:'Summarize my calendar'},
              {id:'hourly',kind:'interval',every:3600,ask:'Check the fixture'}]});
            const labels=[...$('routines').querySelectorAll('.t b')].map(e=>e.textContent);
            $('routines').querySelector('.x').click(); return labels;""")
        self.assertEqual(out['result'], ['Weekdays at 8:00 AM', 'Every hour'])
        self.assertIn({'do': 'routineRemove', 'id': 'weekday'}, out['posts'])

    def test_single_deletes_wait_for_undo(self):
        out = self.page('''const row = () => document.querySelector('#rules [data-i="0"]').closest('.row');
            document.querySelector('#rules [data-i="0"]').click(); const hidden = row().hidden;
            $('noticebtn').click(); const back = !row().hidden;
            document.querySelector('[data-profile-drop="f1"]').click();
            document.querySelector('[data-u="0"]').click();   // a second delete sends the first
            const closing = st.flush(); await tick(30);
            return [hidden, back, closing];''')
        hidden, back, closing = out['result']
        self.assertTrue(hidden and back)
        self.assertEqual(closing, {'do': 'unlearn', 'say': 'focus mode'})
        self.assertEqual([p for p in out['posts'] if p.get('do') in ('forget', 'me', 'unlearn')], [{'do': 'me', 'action': 'drop', 'id': 'f1'}])

    def test_custom_server_says_whether_it_answered(self):
        out = self.page('''$('apiBase').value = 'http://localhost:1'; $('apiBase').onchange(); const checking = $('srvnote').textContent;
            st.models({base: P.apiBase, key: P.apiKey || '', list: []}); const none = $('srvnote').textContent;
            st.models({base: P.apiBase, key: P.apiKey || '', list: ['m1', 'm2']}); return [checking, none, $('srvnote').textContent, P.apiModel];''')
        checking, none, found, model = out['result']
        self.assertEqual(checking, 'Checking the server…')
        self.assertIn('No models found there', none)
        self.assertTrue(found.startswith('Found 2 models') and model == 'm1')
        self.assertIn({'do': 'models'}, out['posts'])

    def test_running_local_server_can_fill_address_and_model(self):
        out = self.page("""P.client='pi'; st.local([{name:'Ollama',base:'http://localhost:11434',models:['qwen3']}]);
            const offered=!$('localserver').hidden&&$('uselocal').textContent==='Use Ollama';
            $('uselocal').click(); return [offered,P.client,P.apiBase,P.apiModel,$('localserver').hidden];""")
        self.assertEqual(out['result'], [True, 'claude', 'http://localhost:11434', 'qwen3', True])
        self.assertIn({'do': 'set', 'k': 'client', 'v': 'claude'}, out['posts'])
        self.assertIn({'do': 'set', 'k': 'apiBase', 'v': 'http://localhost:11434'}, out['posts'])
        self.assertIn({'do': 'set', 'k': 'apiModel', 'v': 'qwen3'}, out['posts'])

    def test_pi_client_explains_its_provider_and_hides_claude_models(self):
        out = self.page("""st.load({prefs:{client:'pi',hotkeyLabel:'⌃⌥Space'}});
            const model=document.querySelector('[data-k=model]').closest('.row');
            return [$('brainlede').textContent,$('clientwhy').textContent,model.hidden,$('planname').textContent,$('safenote').title,$('agentsettings').hidden];""")
        lede, why, hidden, plan, safety, agents_hidden = out['result']
        self.assertIn('selected in Pi', lede)
        self.assertIn('local models', why)
        self.assertTrue(hidden)
        self.assertEqual(plan, 'Pi')
        self.assertIn('approval', safety)
        self.assertTrue(agents_hidden)

    def test_codex_client_explains_its_plan_and_hides_claude_models(self):
        out = self.page("""st.load({prefs:{client:'codex',hotkeyLabel:'⌃⌥Space'}});
            const model=document.querySelector('[data-k=model]').closest('.row');
            return [$('brainlede').textContent,$('clientwhy').textContent,model.hidden,$('planname').textContent,$('safenote').title,$('agentsettings').hidden,$('server').hidden,
                    document.querySelector('[data-k=client] [data-v=codex]').classList.contains('on')];""")
        self.assertEqual(out['result'], ['Atticus thinks with Codex, on your ChatGPT plan.', 'Your ChatGPT plan, through the Codex CLI.', True, 'Codex',
                                         'Every Codex command waits for approval. File-edit, MCP and subagent tools stay off.', True, True, True])

    def test_other_clients_show_their_sign_in_on_the_intelligence_page(self):
        out = self.page("""st.load({prefs:{client:'codex',hotkeyLabel:'⌃⌥Space'}});
            st.state({today: use, week: use, all: use, rules: [], skills: [], me: {facts: []}, plan: {ok: false, text: 'Sign in to Codex to start.'}, asks: []});
            const codex=[$('clientplan').hidden,$('planname2').textContent,$('ptext2').textContent,$('pdot2').classList.contains('bad'),$('pbtn2').style.display];
            st.load({prefs:{client:'claude',hotkeyLabel:'⌃⌥Space'}});
            return [...codex,$('clientplan').hidden];""")
        self.assertEqual(out['result'], [False, 'Codex', 'Sign in to Codex to start.', True, '', True])

    def test_codex_gets_intelligence_modes_and_its_own_model_lists(self):
        out = self.page("""st.load({prefs:{client:'codex',hotkeyLabel:'⌃⌥Space',routing:'balanced',codexModel:'sol',codexDrawModel:'retired'}});
            const row=k=>document.querySelector(`[data-k=${k}]`).closest('.row'), sel=k=>document.querySelector(`select[data-k=${k}]`);
            const unlisted=[row('codexModel').hidden,row('codexDrawModel').hidden,!row('routing').hidden];
            st.codexModels({list:[]}); unlisted.push(row('codexModel').hidden,row('codexDrawModel').hidden);
            st.codexModels({list:[{slug:'sol',name:'Sol'},{slug:'astra',name:'Astra'}]});
            const shown=['routing','modelSuggestions','codexModel','codexDrawModel','model','drawModel'].map(k=>!row(k).hidden);
            const picked=[sel('codexModel').value,sel('codexDrawModel').value,[...sel('codexModel').options].map(o=>o.textContent),$('routingwhy').textContent];
            sel('codexDrawModel').value='astra'; sel('codexDrawModel').dispatchEvent(new Event('change'));
            document.querySelector('[data-k=routing] [data-v=capable]').click();
            const capable=[$('routingwhy').textContent,row('codexDrawModel').classList.contains('dim'),!row('codexModel').classList.contains('dim')];
            st.load({prefs:{client:'pi',hotkeyLabel:'⌃⌥Space'}});
            return {unlisted,shown,picked,capable,pi:[$('models').hidden,row('codexModel').hidden]};""")
        r = out['result']
        self.assertEqual(r['unlisted'], [True, True, True, True, True])   # no list (yet, or a missing cache): no picker, Intelligence modes still shown
        self.assertEqual(out['posts'].count({'do': 'codexModels'}), 1)   # asked once, when Codex's rows first show
        self.assertEqual(r['shown'], [True, True, True, True, False, False])   # Claude's Sonnet/Opus rows stay hidden
        self.assertEqual(r['picked'], ['sol', '', ['Codex default', 'Sol', 'Astra'], 'Low effort for quick asks; medium otherwise.'])
        self.assertEqual(r['capable'], ['High effort for everything. Highest plan use.', True, True])
        self.assertEqual(r['pi'], [True, True])
        sets = [p for p in out['posts'] if isinstance(p, dict) and p.get('do') == 'set']
        self.assertEqual(sets, [{'do': 'set', 'k': 'codexDrawModel', 'v': 'astra'}, {'do': 'set', 'k': 'routing', 'v': 'capable'}])

    def test_stale_server_models_cannot_change_the_current_model(self):
        out = self.page("""P.apiBase='server-b'; P.apiKey='key-b';
            st.models({base:'server-b',key:'key-b',list:['b']});
            st.models({base:'server-a',key:'key-a',list:['a']});
            st.models({base:'server-b',key:'old-key',list:['old']});
            return [P.apiModel, $('apimodels').options[0].value, $('srvnote').textContent];""")
        self.assertEqual(out['result'][0:2], ['b', 'b'])
        self.assertIn('Found 1 model', out['result'][2])
        self.assertFalse(any(p.get('value') in ('a', 'old') for p in out['posts']))

    def test_history_lists_searches_and_copies_answers(self):
        out = self.page('''st.state({today: use, week: use, all: use, rules: [], skills: [], me: {facts: []}, plan: {ok: true, text: ''},
              asks: [{at: '2026-10-15 09:30:00', task: 'weather', reply: 'Sunny'}, {at: '2026-10-14 08:00:00', task: 'open notes', reply: 'Opened Notes'}]});
            const all = $('asklist').querySelectorAll('.row').length;
            $('askq').value = 'notes'; $('askq').oninput(); const rows = [...$('asklist').querySelectorAll('.row b')].map(b => b.textContent);
            $('asklist').querySelector('.x.copy').click(); return [all, rows];''')
        self.assertEqual(out['result'], [2, ['open notes']])
        self.assertIn({'do': 'copy', 'text': 'Opened Notes'}, out['posts'])

    def test_history_expands_full_text_and_keeps_stopped_asks_copyable(self):
        out = self.page(r'''st.tab('usage');
            const task = 'Plan a garden\n' + 'Include herbs and flowers. '.repeat(40), reply = 'First line\nSecond line\n' + 'Plant mint. '.repeat(100);
            st.state({today: use, week: use, all: use, rules: [], skills: [], me: {facts: []}, plan: {ok: true, text: ''},
              asks: [{at: '2026-10-15 09:30:00', task, reply, status: 'failed'}, {at: '2026-10-14 08:00:00', task: 'Add a shaded bed', reply: '', status: 'cancelled'}]});
            const detail = $('asklist').querySelector('details'), summary = detail.querySelector('summary');
            const closed = !detail.open; summary.click();
            const expanded = detail.open && detail.querySelector('b').textContent === task && detail.querySelector('.answer').textContent === reply;
            const styles = [getComputedStyle(detail.querySelector('b')).whiteSpace, getComputedStyle(detail.querySelector('.answer')).webkitLineClamp];
            $('asklist').querySelector('.x.copy').click(); const copyKeptOpen = detail.open;
            summary.click(); const closedAgain = !detail.open;
            const failed = summary.textContent.includes('Failed');
            $('askq').value = 'shaded'; $('askq').oninput();
            const stopped = $('asklist').textContent.includes('Stopped');
            $('asklist').querySelector('.x.copy').click();
            return {closed, expanded, copyKeptOpen, closedAgain, failed, stopped, styles, reply};''')
        result = out['result']
        for key in ('closed', 'expanded', 'copyKeptOpen', 'closedAgain', 'failed', 'stopped'):
            self.assertTrue(result[key], key)
        self.assertEqual(result['styles'], ['pre-wrap', 'none'])
        self.assertIn({'do': 'copy', 'text': result['reply']}, out['posts'])
        self.assertIn({'do': 'copy', 'text': 'Add a shaded bed'}, out['posts'])

    def test_import_failure_offers_the_settings_that_fix_it(self):
        out = self.page('''st.profileImport({errors: ['mail'], errorReasons: {mail:'automation'}, counts: {contacts: 3}}); const one = $('profileStatus').textContent;
            $('profileStatus').querySelector('.btn').click();
            st.profileImport({errors: ['contacts', 'mail'], errorReasons: {contacts:'automation',mail:'automation'}, counts: {}}); return [one, $('profileStatus').textContent];''')
        one, both = out['result']
        self.assertIn('3 from Contacts', one); self.assertIn('Allow Mail in Automation', one)
        self.assertIn('Allow Contacts and Mail in Automation', both)
        self.assertIn({'do': 'automation'}, out['posts'])

    def test_ai_import_waits_for_the_answer_shows_it_and_adds_one_undoable_batch(self):
        out = self.page("""st.tab('memory'); $('aiOpen').click();
            const picking = !$('aiImport').hidden && !$('aiPick').hidden;
            document.querySelector('[data-ai=claude]').click(); const waiting = $('aiText').textContent;
            st.aiImport({phase:'preview', facts:[{category:'people', kind:'sister', value:'Maya'}, {category:'notes', kind:'plan', value:'Trip in March'}]});
            const preview = [$('aiText').textContent, $('aiFacts').textContent, $('aiAdd').hidden];
            $('aiAdd').click(); st.aiImport({phase:'added', ids:['a1', 'a2']});
            const added = [$('aiImport').hidden, $('noticetext').textContent]; $('noticebtn').click();
            $('aiOpen').click(); document.querySelector('[data-ai=gemini]').click(); st.aiImport({phase:'preview', facts:[]});
            const nothing = [$('aiText').textContent, $('aiAdd').hidden, $('aiCancel').textContent]; $('aiCancel').click();
            const closed = $('aiImport').hidden;
            $('aiOpen').click(); document.querySelector('[data-ai=chatgpt]').click(); st.aiImport({phase:'preview', facts:[{category:'notes', kind:'note', value:'Cello'}]});
            $('aiAdd').click(); $('aiCancel').click(); st.aiImport({phase:'added', ids:['a3']});
            return {picking, waiting, preview, added, nothing, closed, late: $('noticetext').textContent};""")
        r = out['result']
        self.assertTrue(r['picking'])
        self.assertEqual(r['waiting'], 'Paste it, send, then copy the answer.')
        self.assertEqual(r['preview'], ['Add 2 details from Claude?', 'sister: MayaPeopleplan: Trip in MarchNotes', False])
        self.assertEqual(r['added'], [True, 'Added 2 details from Claude.'])
        self.assertEqual(r['nothing'], ['Gemini shared nothing new.', True, 'Done'])
        self.assertTrue(r['closed'])
        self.assertEqual(r['late'], 'Added 1 detail from ChatGPT.')   # closed while adding: Undo is still offered
        self.assertIn({'do': 'aiImport', 'source': 'claude'}, out['posts'])
        self.assertIn({'do': 'aiImportAdd'}, out['posts'])
        self.assertIn({'do': 'aiImportUndo', 'ids': ['a1', 'a2']}, out['posts'])
        self.assertIn({'do': 'aiImportCancel'}, out['posts'])

    def test_import_read_failure_offers_retry_without_false_permission_action(self):
        out = self.page("""st.profileImport({errors:['contacts','mail'],errorReasons:{contacts:'read',mail:'automation'},counts:{}});
            const mixed=$('profileStatus').textContent;
            st.profileImport({errors:['mail'],errorReasons:{mail:'read'},counts:{contacts:2}});
            return [mixed,$('profileStatus').textContent,$('profileStatus').querySelectorAll('.btn').length];""")
        self.assertIn('Allow Mail in Automation', out['result'][0])
        self.assertNotIn('Allow Contacts', out['result'][0])
        self.assertIn('Try importing again', out['result'][1])
        self.assertEqual(out['result'][2], 0)

    def test_state_lists_recent_answers_newest_first(self):
        sys.path.insert(0, str(ROOT)); import atticus
        rows = [{'at': '2026-10-14 08:00:00', 'task': 'open notes', 'reply': 'Opened Notes', 'usd': 0, 'secs': 1},
                {'id': '1-1', 'at': '2026-10-15 09:00:00', 'task': 'weather', 'status': 'running', 'pid': os.getpid()},   # a checkpoint with no answer yet
                {'at': '2026-10-15 09:30:00', 'task': 'weather', 'reply': 'Sunny', 'usd': 0, 'secs': 1}]
        with tempfile.TemporaryDirectory() as root:
            Path(root, 'log.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
            with patch.object(atticus, 'DIR', root), patch.object(atticus, 'MEMORY', str(Path(root) / 'memory.md')), \
                 patch.object(atticus, 'SKILLS', str(Path(root) / 'skills.json')), patch.object(atticus, 'plan', return_value={}), \
                 patch.object(atticus, 'me', return_value={}), patch('sys.argv', ['atticus.py', '--state']), \
                 contextlib.redirect_stdout(io.StringIO()) as out:
                atticus.main()
        self.assertEqual([(a['task'], a['reply']) for a in json.loads(out.getvalue())['asks']], [('weather', 'Sunny'), ('weather', ''), ('open notes', 'Opened Notes')])


if __name__ == '__main__':
    unittest.main()
