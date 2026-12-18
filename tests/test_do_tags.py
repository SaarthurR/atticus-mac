"""[do …] action tags run in this process as their text streams in, through the gate: fake Claude streams, helpers stubbed."""
import contextlib
import io
import json
import os
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import atticus
from tests.test_stream import message


class Input(io.StringIO):
    def close(self): pass


class DoTagTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory(); self.addCleanup(self.root.cleanup)
        self.ask = Path(self.root.name, 'ask'); self.ask.mkdir()
        patcher = patch.multiple(atticus, DIR=self.root.name, HOME=self.root.name, PREFS=str(Path(self.root.name) / 'settings.json'))
        patcher.start(); self.addCleanup(patcher.stop)
        self.calls, self.place_many = [], atticus.place_many
        for name, reply in (('show', 'opened Safari'), ('place_many', 'Safari window -> left of laptop'), ('hands', ('clicked', True))):
            stub = patch.object(atticus, name, side_effect=lambda *a, n=name, r=reply: self.calls.append((n, a)) or r)
            stub.start(); self.addCleanup(stub.stop)
        stub = patch.object(atticus, 'free_focus'); stub.start(); self.addCleanup(stub.stop)

    def run_turns(self, *turns):
        """turns: (reply text, final result text) per model turn."""
        rows = []
        for text, final in turns:
            rows += message(text) + [{'type': 'result', 'result': final, 'total_cost_usd': .001}]
        p = Mock(); p.stdin = Input(); p.ask = str(self.ask); p.returncode = 0; p.relaying = True; p.stdout = map(json.dumps, rows)
        with patch.dict(os.environ, {'ATTICUS_UI': '1', 'ATTICUS_COMMIT': '', 'ATTICUS_ASK': str(self.ask)}), \
             patch.object(atticus.threading, 'Timer'), patch.object(atticus, 'preview_commands'), patch.object(atticus, 'step_screen', return_value=None), \
             contextlib.redirect_stdout(io.StringIO()) as out:
            reply, _, steps = atticus.run('Request: fixture', p)
        sent = [json.loads(line) for line in p.stdin.getvalue().splitlines()]
        return reply, steps, sent, out.getvalue()

    def test_tags_run_once_in_order_in_one_turn(self):
        text = 'Opening it. [do --show "Safari"] [do --place Safari left laptop] Safari is on the left. [done]'
        reply, steps, sent, out = self.run_turns((text, text))
        self.assertEqual(self.calls, [('show', ('Safari', True)), ('place_many', (['Safari', 'left', 'laptop'],))])
        self.assertEqual(len(sent), 1)   # one model turn: nothing went back
        self.assertEqual(reply, 'Opening it. Safari is on the left.')
        self.assertEqual(len(steps), 2)
        self.assertIn('▸ ', out)
        # booked as the Bash command it stands for: learnable and replayable like before
        self.assertEqual(atticus.run.cmds, [shlex.join([atticus.ME, '--show', 'Safari']), shlex.join([atticus.ME, '--place', 'Safari', 'left', 'laptop'])])
        self.assertTrue(atticus.run.ok)

    def test_final_look_returns_one_image_once_and_leaves_display_choice_to_read(self):
        path = self.ask / 'frame.jpg'
        path.write_bytes(b'frame')
        shot = (str(path), 'Screen 1')
        tag = '[do --look]'
        with patch.object(atticus, 'look', side_effect=[[shot], [shot], [shot, (str(path), 'Screen 2')], [shot]]):
            _, _, sent, _ = self.run_turns(*[(tag, tag)] * 4, ('Blue. [done]', 'Blue. [done]'))
        first, same, many, again = [row['message']['content'] for row in sent[1:]]
        self.assertEqual(first[-1]['source']['data'], 'ZnJhbWU=')
        self.assertIn('screen unchanged', same[-1]['text'])
        self.assertEqual(len(many), 1)
        self.assertIn('Screen 2:', many[0]['text'])
        self.assertIn('screen unchanged', again[-1]['text'])
        self.assertTrue(json.loads(Path(atticus.step_state_path(str(self.ask))).read_text())['image_loop'])

    def test_draw_mapping_uses_actual_capture_pixels_without_sips(self):
        def capture(cmd, **kw):
            self.assertEqual(cmd[:2], [atticus.APP, '--look'])
            Path(cmd[3]).write_bytes(b'frame')
            return Mock(returncode=0, stdout='pixels 1280 799\n')
        with patch.dict(os.environ, ATTICUS_ASK=str(self.ask)), patch.object(atticus, 'draw_target', return_value={}), \
             patch.object(atticus, 'screens', return_value=[('Desk', 0, 0, 1280, 800, False)]), \
             patch.object(atticus.subprocess, 'run', capture):
            atticus.look()
        mapping = json.loads((self.ask / 'draw-screens.json').read_text())
        self.assertEqual(mapping['screens']['1']['pixels'], [1280, 799])

    def test_look_attaches_request_display_only_when_unambiguous(self):
        displays = [('Laptop', 0, 0, 1280, 800, True), ('Desk', -1280, 0, 1280, 800, False)]
        def capture(cmd, **kw):
            self.assertEqual(cmd[:2], [atticus.APP, '--look'])
            Path(cmd[3]).write_bytes(cmd[2].encode())
            return Mock(returncode=0, stdout='')
        with patch.dict(os.environ, ATTICUS_SCREEN='Desk'), patch.object(atticus, 'screens', return_value=displays), \
             patch.object(atticus, 'pref', side_effect=lambda k, d: False if k == 'draw' else d), \
             patch.object(atticus.subprocess, 'run', capture):
            tag = '[do --look]'
            _, _, sent, _ = self.run_turns((tag, tag), ('Done. [done]', 'Done. [done]'))
            receipt, image = sent[1]['message']['content']
            self.assertIn('Attached picture: Screen 2', receipt['text'])
            self.assertIn('Screen 1:', receipt['text'])
            self.assertEqual(image['source']['data'], 'Mg==')
            displays[0] = ('Desk', *displays[0][1:])
            pictures = []
            atticus.look(pictures=pictures)
            self.assertEqual(pictures, [])

    def test_follow_up_receipt_survives_tool_feedback(self):
        tags = ' '.join(f'[do --show {name}]' for name in 'ABCDEFG')
        with patch.multiple(atticus, TURN={'step_times': []}, RECENT=str(self.ask / 'recent.jsonl'),
                            checkpoint=Mock(), do_action=Mock(side_effect=[('private', False)] * 5 + [('error', True)])):
            self.run_turns((tags, tags), ('Stopped. [done]', 'Stopped. [done]'))
            atticus.remember_turn('Open them', 'Stopped.')
            self.assertEqual(atticus.earlier_chat(atticus.recent()),
                             'Q: Open them\nA: Stopped.\nActions:\nok: Opening B\nok: Opening C\nok: Opening D\n'
                             'ok: Opening E\nfailed: Opening F\nnot run: Opening G\n')
            atticus.TURN.clear()
            atticus.remember_turn('Why?', 'An error.')
            self.assertEqual(atticus.earlier_chat(atticus.recent()), 'Q: Open them\nA: Stopped.\nQ: Why?\nA: An error.\n')

    def test_denied_tag_is_refused_and_the_rest_stop(self):
        text = '[do --hands label "Send"] [do --show Safari] Done. [done]'
        reply, _, sent, _ = self.run_turns((text, text), ('It was not allowed.', 'It was not allowed.'))
        self.assertEqual(self.calls, [])   # the gate refused the first; the second never ran
        self.assertEqual(len(sent), 2)
        back = sent[1]['message']['content'][0]['text']
        self.assertIn('--hands label "Send"] failed: Use atticus.py --hands', back)
        self.assertIn('--show Safari] failed: not run', back)
        self.assertEqual(reply, 'It was not allowed.')

    def test_video_promises_through_the_model_path(self):
        moved = []
        with patch.multiple(atticus, place_many=self.place_many, proc_of=lambda app: app, request_screen=lambda: 'current',
                            place=lambda app, where='full', screen='current', title='': moved.append((app, where)) or f'{app} window -> {where} of {screen}',
                            search=lambda q: f'1. result for {q}', window_text=lambda app, offset=0, ocr=False: 'Window text: fixture page'):
            text = '[do --place "Google Chrome" left current + Terminal right current] Chrome left, Terminal right. [done]'
            self.assertEqual(self.run_turns((text, text))[0], 'Chrome left, Terminal right.')
            self.assertEqual(moved, [('Google Chrome', 'left'), ('Terminal', 'right')])
            for tag, seen in (('--search "weather today"', 'result for weather today'), ('--window', 'fixture page')):
                first = f'[do {tag}]'
                reply, _, sent, _ = self.run_turns((first, first), ('Answer from it. [done]', 'Answer from it. [done]'))
                self.assertIn(seen, sent[1]['message']['content'][0]['text']); self.assertEqual(reply, 'Answer from it.')

    def test_unlisted_flag_never_runs(self):
        self.assertEqual(atticus.do_action(['--fast', 'open Safari']), ('--fast is not an action; use Bash.', True))

    def test_risky_tag_waits_for_the_allow_card(self):
        with patch.object(atticus, 'risky', return_value='Click this?'), patch.object(atticus, 'ask_user', return_value=None) as card, \
             patch.dict(os.environ, {'ATTICUS_ASK': str(self.ask), 'ATTICUS_COMMIT': ''}):
            out, failed = atticus.do_action(['--hands', 'click', 'Buy'])
        self.assertTrue(failed); self.assertIn('The user said no', out)
        self.assertEqual(card.call_args[0][0]['q'], 'Click this?')
        self.assertEqual(self.calls, [])

    def test_cancel_during_a_tag_ends_the_ask(self):
        def cancelled(pictures):
            atticus.STOPPING = True   # what stop_workers does on the app's SIGTERM, then sys.exit(0)
            raise SystemExit(0)
        with patch.object(atticus, 'STOPPING', False), patch.object(atticus, 'main', side_effect=cancelled), \
             patch.dict(os.environ, {'ATTICUS_ASK': str(self.ask), 'ATTICUS_COMMIT': ''}), self.assertRaises(SystemExit):
            atticus.do_action(['--show', 'Safari'])

    def test_box_events_from_a_tag_reach_the_relay_not_the_model(self):
        target = '▣ ' + json.dumps({'app': 'Safari', 'window': 'Start'})
        with patch.object(atticus, 'show', side_effect=lambda *a: atticus.emit([target]) or 'opened Safari'), \
             patch.dict(os.environ, {'ATTICUS_ASK': str(self.ask), 'ATTICUS_COMMIT': '', 'ATTICUS_RELAY_OWNER': str(os.getpid())}):
            out, failed = atticus.do_action(['--show', 'Safari'])
        self.assertEqual((out, failed), ('opened Safari', False))
        self.assertEqual([p.read_text() for p in self.ask.glob('hands-*')], [target])

    def test_a_job_that_needs_the_result_gets_its_second_turn(self):
        first = 'Checking. [do --hands click "Play"]'
        reply, _, sent, _ = self.run_turns((first, first), ('It is playing. [do --show Safari] [done]', 'It is playing. [do --show Safari] [done]'))
        self.assertEqual([c[0] for c in self.calls], ['hands', 'show'])
        self.assertEqual(len(sent), 2)
        self.assertIn('[do --hands click "Play"] ok: clicked', sent[1]['message']['content'][0]['text'])
        self.assertEqual(reply, 'It is playing.')


if __name__ == '__main__':
    unittest.main()
