import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import check_courses as watcher
import common
import telegram_commands as commands

HTML = (Path(__file__).parent / 'fixtures/classes.html').read_text()
COURSE = dict(course_id='1', semester_id='2', timespan_id='3',
              course_name='TEST 101', watch_classes=['A'])


class BotTests(unittest.TestCase):
    def test_unauthorized_command_advances_offset_without_mutating(self):
        cfg = {'courses': [COURSE.copy()]}
        update = {'update_id': 10, 'message': {'chat': {'id': 99, 'type': 'private'},
                                               'text': '/untrack 1'}}
        with patch.object(commands, 'TELEGRAM_CHAT_ID', '42'), \
             patch.object(commands, 'load_config', return_value=cfg), \
             patch.object(commands, 'load_offset', return_value=0), \
             patch.object(commands, 'telegram_get_updates', return_value=[update]), \
             patch.object(commands, 'save_config'), patch.object(commands, 'save_offset') as save:
            self.assertEqual(commands.collect_replies(), [])
        save.assert_called_once_with(11)
        self.assertEqual(len(cfg['courses']), 1)

    def test_group_requires_allowed_sender(self):
        message = {'chat': {'id': -42, 'type': 'supergroup'}, 'from': {'id': 10}}
        with patch.object(commands, 'TELEGRAM_CHAT_ID', '-42'), \
             patch.dict(os.environ, {'TELEGRAM_ALLOWED_USER_IDS': '10, 20'}):
            self.assertTrue(commands.authorized(message))
            self.assertFalse(commands.authorized({**message, 'from': {'id': 30}}))

    def test_parser(self):
        self.assertEqual(common.parse_class_list(HTML)[0]['slots'], 2)
        self.assertEqual(common.parse_class_list(HTML.replace('>2<', '>Hết chỗ<'))[0]['slots'], 0)
        with self.assertRaises(ValueError):
            common.parse_class_list('<html>Lỗi</html>')

    @patch.object(watcher, 'fetch_class_list_html')
    def test_baseline_survives_bad_html_and_resets_for_new_term(self, fetch):
        state, errors = {}, []
        cfg = {'courses': [COURSE.copy()]}
        fetch.return_value = HTML
        self.assertEqual(watcher.check_watched_classes(cfg, state), [])
        before = state.copy()
        for bad in ('<html>Lỗi</html>', HTML.replace('>2<', '>Không rõ<')):
            fetch.return_value = bad
            self.assertEqual(watcher.check_watched_classes(cfg, state, errors), [])
            self.assertEqual(state, before)
        self.assertEqual(len(errors), 2)
        fetch.return_value = HTML.replace('>2<', '>3<')
        self.assertEqual(len(watcher.check_watched_classes(cfg, state)), 1)
        cfg['courses'][0]['semester_id'] = '4'
        self.assertEqual(watcher.check_watched_classes(cfg, state), [])

    def test_select_rejects_ambiguous_code(self):
        cfg = {'courses': [COURSE.copy()]}
        row = HTML.split('<tr class="lop">')[1].split('</tr>')[0]
        duplicate = '<tr class="lop">' + row.replace('TEST101001', 'TEST101002') + '</tr>'
        with patch.object(commands, 'fetch_class_list_html', return_value=HTML.replace('</table>', duplicate + '</table>')):
            self.assertTrue(commands.cmd_select(cfg, ['1', 'A']).startswith('❌'))
            self.assertEqual(cfg['courses'][0]['watch_classes'], ['A'])
            commands.cmd_select(cfg, ['1', 'TEST101002'])
            self.assertEqual(cfg['courses'][0]['watch_classes'], ['TEST101002'])

    def test_telegram_plain_text_chunks_and_retries_rate_limit(self):
        limited = Mock(status_code=429)
        limited.json.return_value = {'parameters': {'retry_after': 1}}
        ok = Mock(ok=True, status_code=200)
        ok.json.return_value = {'ok': True}
        text = '<&>\n' * 800
        with patch.object(common, 'TELEGRAM_TOKEN', 'test'), patch.object(common, 'TELEGRAM_CHAT_ID', '42'), \
             patch.object(common.requests, 'post', side_effect=[limited, ok, ok]) as post, patch.object(common.time, 'sleep'):
            common.telegram_send_message(text)
        parts = [call.kwargs['json'] for call in post.call_args_list]
        self.assertEqual(parts[0], parts[1])
        self.assertEqual(''.join(part['text'] for part in parts[1:]), text)
        self.assertTrue(all('parse_mode' not in part for part in parts))

    def test_failed_alert_keeps_pending_state(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(common, 'STATE_PATH', Path(tmp) / 'state.json'):
            common.save_state({'_pending_alerts': ['pending']})
            with patch.object(watcher, 'send_change_summary', side_effect=RuntimeError):
                with self.assertRaises(SystemExit):
                    watcher.deliver_pending()
            self.assertEqual(common.load_state()['_pending_alerts'], ['pending'])
            with patch.object(watcher, 'send_change_summary'):
                watcher.deliver_pending()
            self.assertNotIn('_pending_alerts', common.load_state())
