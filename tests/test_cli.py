"""app/cli.py의 호스트 테스트. 창 세션은 가짜 클라이언트로 대신한다."""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import cli, i18n  # noqa: E402


class FakeClient:
    def __init__(self, status=None, events=None):
        self.status = status or {"ok": True, "running": False}
        self.events = list(events or [])
        self.calls = []
        self.closed = False

    def call(self, op, **kw):
        self.calls.append((op, kw))
        if op == "status":
            return dict(self.status)
        if op == "events":
            events, self.events = self.events, []
            return {"ok": True, "events": events, "next": kw.get("since", 0) + len(events)}
        if op == "answer":
            self.status["question"] = None
        return {"ok": True}

    def close(self):
        self.closed = True

    def ops(self):
        return [op for op, _ in self.calls]


def run(args, client=None, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "connect_session", return_value=client), \
            mock.patch("sys.stdin", io.StringIO(stdin)), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(args)
    return code, out.getvalue(), err.getvalue()


class CliTest(unittest.TestCase):
    def setUp(self):
        i18n.set_language("ko")

    def test_parse_numbers(self):
        self.assertEqual(cli.parse_numbers("3, 1,3", 5), [0, 2])
        self.assertIsNone(cli.parse_numbers("0", 5))
        self.assertIsNone(cli.parse_numbers("a", 5))
        self.assertIsNone(cli.parse_numbers("6", 5))

    def test_help_and_language(self):
        code, out, _ = run(["--lang", "en", "help"])
        self.assertEqual(code, 0)
        self.assertIn("Usage", out)
        code, out, _ = run(["--lang=ko", "help"])
        self.assertIn("사용", out)

    def test_unknown_command(self):
        code, _, err = run(["nope"])
        self.assertEqual(code, 2)
        self.assertIn("nope", err)

    def test_session_commands_need_a_session(self):
        for command in ("attach", "stop", "answer"):
            code, _, err = run([command])
            self.assertEqual(code, 1, command)

    def test_status_goes_to_the_session(self):
        client = FakeClient({"ok": True, "running": True, "current": "unlock",
                             "steps": {"setup": "done", "unlock": "running"},
                             "overall": {"fraction": 0.5}, "task": {"label": "probe", "info": "10초"},
                             "question": None})
        code, out, _ = run(["status"], client)
        self.assertEqual(code, 0)
        self.assertIn("50%", out)
        self.assertIn("probe", out)
        self.assertTrue(client.closed)

    def test_resume_does_not_start_a_second_flow(self):
        client = FakeClient({"ok": True, "running": True},
                            [{"seq": 0, "kind": "say", "text": "안녕"},
                             {"seq": 1, "kind": "finished", "text": "끝"}])
        code, out, _ = run([], client)
        self.assertEqual(code, 0)
        self.assertNotIn("start", client.ops())
        self.assertIn("안녕", out)

    def test_from_starts_the_window_flow(self):
        client = FakeClient({"ok": True, "running": False}, [{"seq": 0, "kind": "finished", "text": ""}])
        run(["from", "build"], client)
        self.assertIn(("start", {"mode": "from", "step": "build"}), client.calls)

    def test_answer_converts_by_kind(self):
        for question, text, value in [
                ({"id": 3, "kind": "choose", "text": "q", "options": ["a", "b"]}, "2", 1),
                ({"id": 4, "kind": "ask", "text": "q", "default": True}, "n", False),
                ({"id": 5, "kind": "choose_many", "text": "q",
                  "fields": [{"key": "value", "label": "q", "choices": [["ko", "한국어"], ["en", "영어"]],
                              "default": ["ko"], "help": "", "multi": True}]}, "2,1", ["ko", "en"]),
                ({"id": 6, "kind": "ask", "text": "q", "default": False, "danger": True}, "y", True)]:
            client = FakeClient({"ok": True, "running": True, "question": question})
            code, _, _ = run(["answer", text], client)
            self.assertEqual(code, 0)
            self.assertIn(("answer", {"id": question["id"], "value": value}), client.calls)

    def test_attach_answers_a_question_from_the_terminal(self):
        question = {"id": 7, "kind": "choose", "text": "베이스 GSI", "options": ["GAPPS", "VANILLA"], "default": 0}
        client = FakeClient({"ok": True, "running": True, "question": question})
        original = client.call

        def call(op, **kw):
            reply = original(op, **kw)
            if op == "answer":  # 답한 뒤에는 작업이 끝난다.
                client.events.append({"seq": 9, "kind": "finished", "text": ""})
            return reply
        client.call = call
        code, _, _ = run(["attach"], client, stdin="2\n")
        self.assertEqual(code, 0)
        self.assertIn(("answer", {"id": 7, "value": 1}), client.calls)

    def test_error_reply_is_reported(self):
        client = FakeClient()
        client.call = lambda op, **kw: {"ok": False, "error": "busy"}
        code, _, err = run(["stop"], client)
        self.assertEqual(code, 1)
        self.assertIn("busy", err)

    def test_terminal_choose_many(self):
        ui = cli.TerminalUI()
        choices = [("ko", "한국어"), ("en", "영어"), ("ja", "일본어")]
        with mock.patch("builtins.input", side_effect=["", ]), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ui.choose_many("언어", choices, ["en", "ko"]), ["ko", "en"])
        with mock.patch("builtins.input", side_effect=["9", "3,1"]), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ui.choose_many("언어", choices, ["ko"]), ["ko", "ja"])


if __name__ == "__main__":
    unittest.main()
