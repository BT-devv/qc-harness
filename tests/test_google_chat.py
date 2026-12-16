import json
import subprocess
import unittest
from unittest.mock import Mock
from qc_harness.google_chat import GoogleChat, Policy, ChatError


class ChatTests(unittest.TestCase):
    def client(self, responses, **policy):
        runner = Mock(side_effect=[subprocess.CompletedProcess([], rc, json.dumps(body), 'SECRET') for rc, body in responses])
        return GoogleChat(Policy(**policy), runner, sleeper=lambda _: None), runner

    def test_unapproved_space_never_calls_cli(self):
        chat, runner = self.client([])
        with self.assertRaisesRegex(ChatError, 'SPACE_NOT_APPROVED'):
            list(chat.message_pages('spaces/test'))
        runner.assert_not_called()

    def test_inventory_requires_consent(self):
        chat, runner = self.client([])
        with self.assertRaisesRegex(ChatError, 'INVENTORY_NOT_APPROVED'):
            list(chat.space_pages())
        runner.assert_not_called()

    def test_message_pagination_preserves_query(self):
        chat, runner = self.client([(0, {'messages': [{'name': 'a'}], 'nextPageToken': 'opaque'}), (0, {'messages': [{'name': 'b'}]})], approved_spaces=('spaces/test',))
        pages = list(chat.message_pages('spaces/test', 'spaces/test/threads/t'))
        self.assertEqual([p.items[0]['name'] for p in pages], ['a', 'b'])
        first, second = [json.loads(c.args[0][6]) for c in runner.call_args_list]
        self.assertEqual(second, dict(first, pageToken='opaque'))
        self.assertEqual(first['filter'], 'thread.name = spaces/test/threads/t')
        self.assertEqual(runner.call_args.args[0][1:5], ['chat', 'spaces', 'messages', 'list'])
        self.assertFalse(runner.call_args.kwargs['shell'])

    def test_cross_space_thread_is_blocked(self):
        chat, runner = self.client([], approved_spaces=('spaces/test',))
        with self.assertRaisesRegex(ChatError, 'INVALID_THREAD'):
            list(chat.message_pages('spaces/test', 'spaces/other/threads/t'))
        runner.assert_not_called()

    def test_empty_space_is_valid(self):
        chat, _ = self.client([(0, {})], approved_spaces=('spaces/test',))
        self.assertEqual(list(chat.message_pages('spaces/test'))[0].items, [])

    def test_inventory_fields_are_minimal(self):
        chat, runner = self.client([(0, {'spaces': [{'name': 'spaces/test'}]})], allow_space_inventory=True)
        self.assertEqual(len(list(chat.space_pages())), 1)
        self.assertEqual(json.loads(runner.call_args.args[0][5])['fields'], 'spaces(name),nextPageToken')

    def test_error_categories_and_redaction(self):
        for code, category in [(401, 'AUTH'), (403, 'PERMISSION_OR_API_DISABLED'), (429, 'RATE_LIMIT'), (400, 'API_ERROR')]:
            with self.subTest(code=code):
                chat, _ = self.client([(1, {'error': {'code': code, 'message': 'SECRET'}})] * 4, allow_space_inventory=True)
                with self.assertRaises(ChatError) as ctx:
                    list(chat.space_pages())
                self.assertEqual(str(ctx.exception), category)

    def test_page_limit_reports_incomplete(self):
        chat, _ = self.client([(0, {'nextPageToken': 'opaque'})], allow_space_inventory=True, max_pages=1)
        with self.assertRaisesRegex(ChatError, 'PAGE_LIMIT_INCOMPLETE'):
            list(chat.space_pages())

    def test_pagination_cycle(self):
        chat, _ = self.client([(0, {'nextPageToken': 'x'}), (0, {'nextPageToken': 'x'})], allow_space_inventory=True)
        with self.assertRaisesRegex(ChatError, 'PAGINATION_CYCLE'):
            list(chat.space_pages())

    def test_invalid_policy(self):
        for settings in [{'page_size': 0}, {'page_size': 1001}, {'max_pages': 0}, {'max_pages': 101}, {'allow_space_inventory': 'yes'}, {'approved_spaces': ['spaces/a/../b']}]:
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                Policy(**settings)

    def test_bad_response(self):
        for body in [[], {'spaces': 'SECRET'}, {'nextPageToken': 123}]:
            chat, _ = self.client([(0, body)], allow_space_inventory=True)
            with self.assertRaisesRegex(ChatError, 'INVALID_RESPONSE'):
                list(chat.space_pages())

    def test_timeout_redacted(self):
        runner = Mock(side_effect=subprocess.TimeoutExpired('SECRET', 45))
        with self.assertRaisesRegex(ChatError, '^TIMEOUT$'):
            list(GoogleChat(Policy(allow_space_inventory=True), runner, sleeper=lambda _: None).space_pages())

    def test_cli_missing(self):
        runner = Mock(side_effect=FileNotFoundError('SECRET'))
        with self.assertRaisesRegex(ChatError, '^CLI_UNAVAILABLE$'):
            list(GoogleChat(Policy(allow_space_inventory=True), runner, sleeper=lambda _: None).space_pages())


if __name__ == '__main__':
    unittest.main()
