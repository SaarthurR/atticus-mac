"""Saved chats with scratch state and fake asks; execute through the VM runner only."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import atticus
from tests import run_swift


class ChatTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.prefs = {'saveChats': True, 'screen': 'never', 'learn': False, 'routing': 'cheapest', 'modelSuggestions': False}
        p = patch.multiple(atticus, DIR=tmp.name, HOME=tmp.name, RECENT=str(self.root/'recent.jsonl'),
                           PREFS=str(self.root/'settings.json'), WORKED=str(self.root/'worked.json'),
                           pref=lambda k,d:self.prefs.get(k,d))
        p.start(); self.addCleanup(p.stop)

    def turn(self, t=1, q='First question', a='Answer'):
        return {'t': t, 'q': q, 'a': a}

    def test_classification_skips_errors_drafts_and_half_heard_asks(self):
        self.assertTrue(atticus.plain_chat(True, False, None, 'ask', 'ask'))
        for ok, failed, replacement, task in ((False,False,None,'ask'), (True,True,None,'ask'),
                                              (True,False,'draft','ask'), (True,False,None,'remaining')):
            self.assertFalse(atticus.plain_chat(ok, failed, replacement, task, 'ask'))
        helper = shlex.quote(atticus.ME)
        for ran in ([], ['<Read>'], ['<WebSearch>', '<WebFetch>'], [f'python3 {helper} --window']):
            self.assertFalse(atticus.ran_actions(ran), ran)
        for ran in (['open -a Notes'], [f'python3 {helper} --draw'], ['<Bash>'], ['<Unknown>']):
            self.assertTrue(atticus.ran_actions(ran), ran)

    def test_an_action_joins_a_chat_but_never_starts_one(self):
        atticus.update_chats(turn=self.turn(1, 'pause music', 'Paused.'), join_only=True)   # a fresh box: no tab, no naming call
        self.assertEqual(atticus.saved_chats(), [])
        question = self.turn(2, 'Why is my build failing?')
        atticus.update_chats(turn=question)
        atticus.update_chats(turn=self.turn(3, 'Open the log', 'Opened.'), earlier=[question], join_only=True)
        self.assertEqual([[r['q'] for r in c['turns']] for c in atticus.saved_chats()], [['Why is my build failing?', 'Open the log']])

    def ask(self, question, answer, ran=(), ok=True, ui='0'):
        def fake(*args, **kwargs):
            worker.ok = ok; worker.work = False; worker.ran = list(ran); worker.cmds = []
            worker.observed = []; worker.handoff = None; worker.handoffs = []; worker.why = ''
            return answer, 0, []
        with patch.multiple(atticus, licensed=lambda:True, ping=lambda:None, start_ai=lambda *a:None, fast=lambda _:None,
                            front=lambda:('Fixture','Window'), osa=lambda *_:'', screens=lambda:[],
                            describe=lambda *_:'Fixture', me_line=lambda:'', selection_context=lambda:'',
                            relevant_rules=lambda _:'', workflows=lambda *args:'', tool_help=lambda *args,**kw:'',
                            memory_items=lambda:set(), memory_receipt=lambda _: '', relay=lambda *args:None,
                            log_turn=lambda *args,**kw:None, restore_focus=lambda *args:None, tip=lambda *args:None,
                            allow_focus=lambda *args:None), \
             patch.object(atticus, 'run', side_effect=fake) as worker, patch.object(atticus,'say'), \
             patch.dict(os.environ, {'ATTICUS_UI':ui,'ATTICUS_COMMIT':''}), \
             patch('sys.argv', ['atticus.py', question]):
            atticus.main()
        return worker.call_args.args[0]

    def test_real_asks_continue_reset_and_never_load_saved_context(self):
        self.ask('First private topic', 'Unique saved answer')
        self.ask('Tell me more', 'Second answer', ['<WebSearch>'])
        chats = atticus.saved_chats()
        self.assertEqual(len(chats), 1)
        self.assertEqual(len(chats[0]['turns']), 2)
        self.ask('Action request', 'Opened.', ['open -a Notes'])   # kept as question and answer, never its commands
        self.assertEqual([r['q'] for r in atticus.saved_chats()[0]['turns']], ['First private topic', 'Tell me more', 'Action request'])
        self.assertNotIn('open -a', (self.root/'chats.json').read_text())
        (self.root/'recent.jsonl').unlink()
        self.ask('Open Safari', 'Opened.', ['open -a Safari'])   # an action alone in a fresh box starts no chat
        self.assertEqual(len(atticus.saved_chats()), 1)
        (self.root/'recent.jsonl').unlink()
        prompt = self.ask('Fresh topic', 'Fresh answer')
        self.assertEqual(len(atticus.saved_chats()), 2)
        self.assertNotIn('First private topic', prompt)
        self.assertNotIn('Unique saved answer', prompt)
        self.assertEqual(atticus.agent_history(), [])
        self.assertNotIn('Unique saved answer', atticus.agent_context('First private topic'))

    def test_open_chat_keeps_an_old_answer_without_replaying_its_shortcut(self):
        with patch.dict(os.environ, {'ATTICUS_LIVE':'1'}), patch('time.time', return_value=atticus.time.time()-720):
            atticus.remember_turn('Which dye?', 'Indigo', shortcut={'key':'mix dye'}, agents=['abc'])
        with patch.object(atticus, 'unlearn') as forget, patch.object(atticus, 'agent_history', return_value=[
                {'id':'one', 'handoffId':'abc', 'status':'done', 'ended':1}]):
            prompt = self.ask('No, how much of it did they use?', 'Two spoons', ui='1')
        self.assertIn('A: Indigo', prompt)
        self.assertIn('This chat started tasks one', prompt)
        self.assertNotIn('mix dye', prompt)
        forget.assert_not_called()
        self.assertEqual(atticus.recent()[0]['q'], 'Which dye?')

    def test_fifth_ask_keeps_first_answer_across_model_change(self):
        self.ask('Pick a fabric', 'Linen', ui='1')
        for q in ('Pattern?', 'Color?', 'Width?'): self.ask(q, 'Any', ui='1')
        with patch.object(atticus, 'ask_model', return_value='opus'):
            prompt = self.ask('What fabric did we pick?', 'Linen', ui='1')
        self.assertTrue(prompt.startswith('Earlier:\nQ: Pick a fabric\nA: Linen\n'))

    def test_short_reply_to_open_question_after_pause(self):
        with patch.dict(os.environ, {'ATTICUS_UI':'1'}):
            with patch('time.time', return_value=atticus.time.time()-720):
                atticus.remember_turn('Pick a color', 'Try teal?')
            self.assertIsNone(atticus.fast('yes'))

    def test_standalone_ask_does_not_revive_old_chat_or_seed_the_next_one(self):
        with patch('time.time', return_value=atticus.time.time()-7200):
            self.ask('Old box', 'Red', ui='1')
            self.assertIn('Red', self.ask('Old typed ask', 'Blue'))
        prompt = self.ask('Same box', 'Green', ui='1')
        self.assertIn('Red', prompt)
        self.assertNotIn('Blue', prompt)
        self.assertNotIn('Red', self.ask('Standalone', 'Yellow'))

    def test_overflow_drops_a_batch_of_whole_exchanges(self):
        for n in range(41): atticus.remember_turn(str(n), str(n))
        self.assertEqual([r['q'] for r in atticus.recent()], [str(n) for n in range(10, 41)])

    def test_long_chat_bounds_questions_and_keeps_latest_draft(self):
        turns = [self.turn(n, 'q'*5000, 'a'*5000) for n in range(40)]
        text = atticus.earlier_chat(turns)
        self.assertLessEqual(len(text), 20000)
        self.assertEqual(text.count('Q: '), 40)
        self.assertTrue(text.endswith('A: ' + 'a'*4000 + '\n'))

    def test_save_setting_off_keeps_existing_chats(self):
        self.ask('Saved topic', 'Saved answer')
        saved = atticus.saved_chats()
        self.prefs['saveChats'] = False
        self.ask('Unsaved topic', 'Unsaved answer')
        self.assertEqual(atticus.saved_chats(), saved)
        (self.root/'chats.json').unlink()
        self.ask('Still off', 'Answer')
        self.assertFalse((self.root/'chats.json').exists())

    def test_unsaved_action_turn_between_answers_keeps_one_chat(self):
        first, action = self.turn(1), self.turn(2, 'Open Notes', 'Opened.')
        atticus.update_chats(turn=first)
        atticus.update_chats(turn=self.turn(3), earlier=[first, action])
        self.assertEqual([len(c['turns']) for c in atticus.saved_chats()], [2])

    def test_picked_tab_continues_its_chat_and_is_the_open_one(self):
        old, new = [self.turn(1, 'Old topic'), self.turn(2)], [self.turn(3, 'New topic')]
        atticus.update_chats(turn=old[0]); atticus.update_chats(turn=old[1], earlier=old[:1]); atticus.update_chats(turn=new[0])
        self.assertEqual(atticus.chats_event()['current'], '')
        # Atticus.swift's resumeChat: the chat's turns become the box conversation, kept past 10 minutes for the app
        (self.root/'recent.jsonl').write_text(''.join(json.dumps({**r, 'app_chat': True}) + '\n' for r in old))
        event = atticus.chats_event()
        self.assertEqual(event['current'], event['chats'][1]['id'])
        with patch.dict(os.environ, {'ATTICUS_UI': '1'}):
            self.assertEqual([r['q'] for r in atticus.chat_turns()], ['Old topic', 'First question'])
            atticus.update_chats(turn=self.turn(4, 'Follow-up'), earlier=atticus.chat_turns())
        chats = atticus.saved_chats()
        self.assertEqual([[r['q'] for r in c['turns']] for c in chats], [['Old topic', 'First question', 'Follow-up'], ['New topic']])

    def test_swift_resume_writes_the_rows_python_continues(self):
        # Atticus.swift's own resumeChat against a real chats.json: Python must read its rows back as this chat, exactly.
        turns = [self.turn(1765912345.123456 + n * 0.123456789, f'Q{n} “quotes” 旅行', f'A{n}\nline') for n in range(45)]
        earlier = []
        for turn in turns: atticus.update_chats(turn=turn, earlier=earlier); earlier.append(turn)
        atticus.update_chats(turn=self.turn(9e9, 'Newer chat'))
        picked = atticus.saved_chats()[1]['id']
        source = (Path(__file__).resolve().parents[1] / 'Atticus.swift').read_text()
        start = source.index('    func resumeChat(_ id: String) -> Bool {')
        recent = json.dumps(str(self.root / 'recent.jsonl'))
        (self.root / 'recent.jsonl').write_text('{"t": 1, "q": "Before +", "a": "A"}\n')
        out = run_swift(self, f'import Foundation\nfinal class Box {{ let recent = {recent}; var lastDone = Date.distantPast\n'
                              + source[start:source.index('\n    }\n', start) + 7] + '}\n'
                              + f'let box = Box(); box.resumeChat(""); print(!FileManager.default.fileExists(atPath: box.recent))\n'
                              + f'print(!box.resumeChat("unknown") && box.lastDone == .distantPast)\n'
                              + f'print(box.resumeChat({json.dumps(picked)}) && box.lastDone != .distantPast)\n')
        self.assertEqual(out.split(), ['true', 'true', 'true'])   # "+" ends the conversation; an unknown id writes nothing; the picked one is the box's again
        self.assertEqual((self.root / 'recent.jsonl').stat().st_mode & 0o777, 0o600)
        with patch.dict(os.environ, {'ATTICUS_UI': '1'}):   # app turns: kept as context however old they are
            self.assertEqual([(r['t'], r['q'], r['a']) for r in atticus.chat_turns()], [(r['t'], r['q'], r['a']) for r in turns[-40:]])
            self.assertEqual(atticus.chats_event()['current'], picked)
            atticus.update_chats(turn=self.turn(9e9 + 1, 'Follow-up'), earlier=atticus.chat_turns())
        chats = atticus.saved_chats()   # the follow-up joined the picked chat, which moved to the front
        self.assertEqual([(c['id'] == picked, c['turns'][-1]['q']) for c in chats], [(True, 'Follow-up'), (False, 'Newer chat')])

    def test_ai_title_is_cleaned_made_once_and_never_replaces_a_typed_name(self):
        atticus.update_chats(turn=self.turn(1, "what's this?", 'A React key warning: give each item a key.'))
        first = atticus.saved_chats()[0]['id']
        with patch.object(atticus, 'meeting_call', return_value=('"React key warning."\nMore text', {})) as call:
            atticus.title_chat(first); atticus.title_chat(first)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(call.call_args.kwargs['model'], 'haiku')
        self.assertIn('A React key warning', call.call_args.args[1])
        self.assertEqual(atticus.saved_chats()[0]['title'], 'React key warning')
        atticus.update_chats(turn=self.turn(2, 'Other topic'))
        second = atticus.saved_chats()[0]['id']
        def renamed_meanwhile(*args, **kwargs):
            atticus.update_chats(identifier=second, title='My name'); return 'AI name', {}
        with patch.object(atticus, 'meeting_call', side_effect=subprocess.TimeoutExpired('claude', 45)):
            atticus.title_chat(second)   # a slow answer is not a crash: the chat keeps its plain title
        self.assertEqual(atticus.saved_chats()[0]['title'], 'Other topic')
        with patch.object(atticus, 'meeting_call', side_effect=renamed_meanwhile):
            atticus.title_chat(second)
        self.assertEqual(atticus.saved_chats()[0]['title'], 'My name')

    def test_tabs_are_named_one_call_at_a_time_and_once_each(self):
        for n in range(6): atticus.update_chats(turn=self.turn(n, f'Question {n}'))
        atticus.update_chats(identifier=atticus.saved_chats()[1]['id'], title='Typed name')
        manager = atticus.Agents(emit=lambda _: None, launch=lambda _: None); self.addCleanup(manager.close)
        titler = Mock(); titler.poll.return_value = None
        with patch.object(atticus.subprocess, 'Popen', return_value=titler) as popen:
            manager.name_chats(); manager.name_chats()   # the first is still running
            self.assertEqual(popen.call_count, 1)
            titler.poll.return_value = 1   # each one fails: the next tab, never the same chat twice
            for _ in range(5): manager.name_chats()
            tabs = atticus.saved_chats()[:4]
            self.assertEqual([c.args[0][-2:] for c in popen.call_args_list], [['--title-chat', c['id']] for c in tabs if not c.get('titled')])
            self.prefs['client'] = 'codex'; atticus.update_chats(turn=self.turn(9, 'New'))
            manager.name_chats()
            self.assertEqual(popen.call_count, 3)

    def test_only_chats_saved_with_claude_are_ever_named(self):
        # Before naming: a name typed in Agents left no mark, and nothing was meant for Claude. A chat saved with Codex keeps its words too.
        old = [{'id': 'r'*32, 'title': 'Tax notes 2026', 'created': 1, 'turns': [self.turn(1, 'how much do I owe')]},
               {'id': 'o'*32, 'title': 'what did we decide', 'created': 2, 'turns': [self.turn(2, 'what did we decide')]}]
        (self.root/'chats.json').write_text(json.dumps(old))
        self.prefs['client'] = 'codex'; atticus.update_chats(turn=self.turn(3, 'Private Codex question'))
        self.prefs['client'] = 'claude'
        manager = atticus.Agents(emit=lambda _: None, launch=lambda _: None); self.addCleanup(manager.close)
        with patch.object(atticus.subprocess, 'Popen') as popen, patch.object(atticus, 'meeting_call') as call:
            manager.name_chats()
            for chat in atticus.saved_chats(): atticus.title_chat(chat['id'])
        popen.assert_not_called(); call.assert_not_called()
        self.assertEqual([c['title'] for c in atticus.saved_chats()], ['Private Codex question', 'Tax notes 2026', 'what did we decide'])

    def test_naming_respects_disabled_saving_and_client_changes(self):
        first = self.turn(1)
        atticus.update_chats(turn=first)
        identifier = atticus.saved_chats()[0]['id']
        manager = atticus.Agents(emit=lambda _: None, launch=lambda _: None); self.addCleanup(manager.close)
        with patch.object(atticus.subprocess, 'Popen') as spawn, patch.object(atticus, 'meeting_call') as call:
            self.prefs['saveChats'] = False
            manager.name_chats()
            atticus.title_chat(identifier)
            self.prefs.update(saveChats=True, client='codex')
            atticus.update_chats(turn=self.turn(2, 'Private follow-up'), earlier=[first])
            self.prefs['client'] = 'claude'
            manager.name_chats()
            atticus.title_chat(identifier)
        spawn.assert_not_called()
        call.assert_not_called()

    def test_cap_and_private_storage(self):
        earlier = []
        for n in range(55):
            turn = self.turn(n)
            atticus.update_chats(turn=turn, earlier=earlier); earlier.append(turn)
        self.assertEqual(len(atticus.saved_chats()[0]['turns']), 50)
        atticus.update_chats(turn=self.turn(100, a='界'*350000))
        chats = atticus.saved_chats()
        self.assertEqual(len(chats), 1)
        self.assertEqual(chats[0]['created'], 100)
        self.assertLessEqual((self.root/'chats.json').stat().st_size, 1_000_000)
        for name in ('chats.json', 'chats.lock'):
            self.assertEqual((self.root/name).stat().st_mode & 0o777, 0o600)

    def test_rename_command_validation_and_delivery(self):
        atticus.update_chats(turn=self.turn())
        events = []
        manager = atticus.Agents(emit=events.append, launch=lambda _:None)
        self.addCleanup(manager.close)
        identifier = atticus.saved_chats()[0]['id']
        manager.command({'action':'chats'})
        self.assertEqual(events[-1]['chats'], atticus.saved_chats())
        manager.command({'action':'rename', 'id':identifier, 'title':'  New title  '})
        self.assertEqual(atticus.saved_chats()[0]['title'], 'New title')
        self.assertEqual(events[-1], {'event':'chats', 'chats':atticus.saved_chats(), 'current':''})
        saved = (self.root/'chats.json').read_bytes()
        for title in ('', '  ', 12, None, []):
            manager.command({'action':'rename','id':identifier,'title':title})
        before = len(events)
        manager.command({'action':'rename','id':'unknown','title':'Ignored'})
        self.assertEqual(len(events), before)
        self.assertEqual((self.root/'chats.json').read_bytes(), saved)
        events.clear(); manager.tick()
        self.assertTrue(any(e.get('event') == 'chats' for e in events))
        self.assertFalse(manager.rows)
