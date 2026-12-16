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


DETAIL_URL = ('https://courses.duytan.edu.vn/Sites/Home_ChuongTrinhDaoTao.aspx'
              '?p=home_listcoursedetail&courseid=615&timespan=96&t=s')
DETAIL = (Path(__file__).parent / 'fixtures/course_detail.html').read_bytes()


class TrackLinkTests(unittest.TestCase):
    def test_detail_link_tracks_without_defaults_or_custom_name(self):
        cfg = {'courses': []}
        response = Mock(content=DETAIL)
        with patch.object(common.requests, 'get', return_value=response) as get, \
             patch.object(commands, 'fetch_class_list_html', return_value=HTML) as fetch:
            reply = commands.process_message(cfg, '/track ' + DETAIL_URL)
        fetch.assert_called_once_with('615', '107', '96')
        self.assertEqual(get.call_args.kwargs['params']['timespan'], '96')
        self.assertIn('kỳ 107, đợt 96', reply)
        self.assertEqual(cfg['courses'][0]['course_name'], 'TEST 101')
        self.assertNotIn('semester_id', cfg)

    def test_ambiguous_term_does_not_save_or_fetch_classes(self):
        cfg = {'courses': []}
        conflict = DETAIL + DETAIL.replace(b'semesterid=107', b'semesterid=108')
        with patch.object(common.requests, 'get', return_value=Mock(content=conflict)), \
             patch.object(commands, 'fetch_class_list_html') as fetch:
            reply = commands.cmd_track(cfg, [DETAIL_URL])
        self.assertIn('nhiều kỳ', reply)
        self.assertEqual(cfg['courses'], [])
        fetch.assert_not_called()

    def test_result_link_uses_explicit_term_but_does_not_save_on_parse_error(self):
        cfg = {'courses': [], 'semester_id': '95', 'timespan_id': '95'}
        link = common.BASE_URL + '?courseid=615&semesterid=107&timespan=96'
        with patch.object(commands, 'fetch_class_list_html', return_value='<html>Lỗi</html>') as fetch:
            self.assertIn('Chưa thêm môn', commands.cmd_track(cfg, [link]))
        fetch.assert_called_once_with('615', '107', '96')
        self.assertEqual(cfg['courses'], [])

    def test_unknown_host_is_not_fetched(self):
        with patch.object(common.requests, 'get') as get:
            reply = commands.cmd_track({'courses': []}, [DETAIL_URL.replace(common.DTU_HOST, 'example.org')])
        self.assertIn('Chưa thêm môn', reply)
        get.assert_not_called()

    def test_help_lists_every_command(self):
        reply = commands.process_message({}, '/help')
        for name in commands.COMMANDS:
            self.assertIn(name, reply)

    def test_detail_without_links_uses_verified_term_without_hocky(self):
        cfg = {'courses': []}
        with patch.object(common.requests, 'get', return_value=Mock(content=b'<html>No class links</html>')), \
             patch.object(commands, 'fetch_class_list_html', return_value=HTML) as fetch:
            reply = commands.cmd_track(cfg, [DETAIL_URL.replace('615', '1860')])
        fetch.assert_called_once_with('1860', '96', '96')
        self.assertIn('kỳ 96, đợt 96', reply)
        self.assertEqual(cfg['verified_semesters'], {'96': '96'})
        self.assertNotIn('semester_id', cfg)

    def test_unknown_timespan_does_not_reuse_defaults_or_verified_old_term(self):
        cfg = {'courses': [], 'semester_id': '96', 'timespan_id': '96', 'verified_semesters': {'96': '96'}}
        with patch.object(commands, 'discover_semester', side_effect=common.SemesterNotFound), \
             patch.object(commands, 'fetch_class_list_html') as fetch:
            reply = commands.cmd_track(cfg, [DETAIL_URL.replace('timespan=96', 'timespan=97')])
        fetch.assert_not_called()
        self.assertIn('Chưa xác minh được học kỳ cho đợt 97', reply)
        self.assertEqual(cfg['courses'], [])

    def test_new_timespan_can_learn_and_reuse_distinct_semester(self):
        cfg = {'courses': []}
        link = DETAIL_URL.replace('timespan=96', 'timespan=97')
        with patch.object(commands, 'discover_semester', side_effect=['108', common.SemesterNotFound]), \
             patch.object(commands, 'fetch_class_list_html', return_value=HTML) as fetch:
            commands.cmd_track(cfg, [link])
            reply = commands.cmd_track(cfg, [link.replace('615', '1860')])
        self.assertEqual(cfg['verified_semesters'], {'97': '108'})
        fetch.assert_called_with('1860', '108', '97')
        self.assertIn('kỳ 108, đợt 97', reply)


class PrivateDataTests(unittest.TestCase):
    def test_templates_validate_without_revealing_data(self):
        from validate_private_data import validate
        validate(Path(__file__).resolve().parents[1] / 'examples/data')

    def test_missing_private_state_fails_closed(self):
        from validate_private_data import validate
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                validate(tmp)


class TokenReminderTests(unittest.TestCase):
    def test_only_four_and_one_days_trigger(self):
        from datetime import date, timedelta
        from token_reminders import build_reminders

        settings = {'DTU_CRON_TOKEN_EXPIRES_ON': '2027-10-16',
                    'DTU_DATA_TOKEN_EXPIRES_ON': '2027-12-16'}
        for expiry, name in ((date(2027, 10, 16), 'dtu-keycron'),
                             (date(2027, 12, 16), 'DTU_DATA_TOKEN')):
            for remaining in (5, 4, 3, 2, 1, 0, -1):
                messages, invalid = build_reminders(expiry - timedelta(days=remaining), settings)
                self.assertEqual(invalid, [])
                self.assertEqual(len(messages), int(remaining in (4, 1)))
                if messages:
                    self.assertIn(f'{name} còn {remaining} ngày', messages[0])

    def test_invalid_date_does_not_block_other_reminder(self):
        from datetime import date
        from token_reminders import build_reminders

        messages, invalid = build_reminders(date(2027, 12, 15), {
            'DTU_CRON_TOKEN_EXPIRES_ON': '2027-02-30',
            'DTU_DATA_TOKEN_EXPIRES_ON': '2027-12-16',
        })
        self.assertEqual(invalid, ['DTU_CRON_TOKEN_EXPIRES_ON'])
        self.assertEqual(len(messages), 1)
        self.assertIn('DTU_DATA_TOKEN còn 1 ngày', messages[0])


class StatusDiagnosticsTests(unittest.TestCase):
    def test_status_lists_safe_reasons_without_legacy_exception_text(self):
        errors = [{'course_id': '615', 'reason': 'fetch'},
                  {'course_id': '1860', 'reason': 'section'},
                  'legacy https://example.org/private-query']
        with patch.object(commands, 'load_state', return_value={'_check_errors': errors}):
            reply = commands.cmd_status({'courses': []}, [])
        self.assertIn('Môn 615: Không tải được danh sách lớp', reply)
        self.assertIn('Môn 1860: Không tìm thấy lớp', reply)
        self.assertNotIn('private-query', reply)

    def test_failed_fetch_records_category_not_raw_exception(self):
        errors = []
        with patch.object(watcher, 'fetch_class_list_html', side_effect=OSError('private-query')):
            watcher.check_watched_classes({'courses': [COURSE]}, {}, errors)
        self.assertEqual(errors, [{'course_id': COURSE['course_id'], 'reason': 'fetch'}])


class CheckCommandTests(unittest.TestCase):
    def test_check_reads_selected_classes_only_and_does_not_modify_state(self):
        from copy import deepcopy

        # Resolve a short code and its full registration code to the same class.
        cfg = {'courses': [dict(COURSE, watch_classes=['A', 'TEST101001']),
                           dict(COURSE, course_id='2', course_name='Skipped', watch_classes=[])]}
        before = deepcopy(cfg)
        row = HTML.split('<tr class="lop">')[1].split('</tr>')[0]
        extra = '<tr class="lop">' + row.replace('TEST 101 A', 'TEST 101 B').replace('TEST101001', 'TEST101002') + '</tr>'
        html = HTML.replace('</table>', extra + '</table>')
        with patch.object(commands, 'fetch_class_list_html', return_value=html) as fetch, \
             patch.object(commands, 'load_state') as state:
            reply = commands.process_message(cfg, '/check')
        fetch.assert_called_once_with('1', '2', '3')
        state.assert_not_called()
        self.assertEqual(cfg, before)
        self.assertEqual(reply.count('A (TEST101001): còn 2 chỗ'), 1)
        self.assertNotIn('TEST101002', reply)
        self.assertNotIn('Skipped', reply)

    def test_check_continues_after_fetch_error_and_distinguishes_full_from_unknown(self):
        cfg = {'courses': [dict(COURSE, course_id=str(i)) for i in (1, 2, 3)]}
        with patch.object(commands, 'fetch_class_list_html', side_effect=[
                OSError('raw error'), HTML.replace('>2<', '>0<'), HTML.replace('>2<', '>N/A<')]):
            reply = commands.process_message(cfg, '/check')
        self.assertIn('Không đọc được danh sách lớp', reply)
        self.assertNotIn('raw error', reply)
        self.assertIn('hết chỗ', reply)
        self.assertIn('chưa rõ số chỗ', reply)

    def test_check_without_selected_classes_does_not_fetch(self):
        with patch.object(commands, 'fetch_class_list_html') as fetch:
            reply = commands.process_message({'courses': [dict(COURSE, watch_classes=[])]}, '/check')
        self.assertIn('Chưa chọn lớp', reply)
        fetch.assert_not_called()
