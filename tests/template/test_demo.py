import unittest

from examples.knowledge_demo import Answer, KnowledgeDemo


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.demo = KnowledgeDemo()

    def ask(self, run="one", question="retention"):
        return self.demo.ask("alice", "north", run, question)

    def test_scope_and_citations(self):
        self.assertEqual(self.ask(), Answer("North keeps reports for 30 days.", ("N1",)))
        with self.assertRaises(PermissionError):
            self.demo.ask("alice", "south", "one", "retention")
        self.assertEqual(self.demo.credits["south"], 2)

    def test_no_evidence(self):
        self.assertEqual(self.ask(question="unknown"), Answer("Insufficient evidence"))

    def test_revoked_access_blocks_replay(self):
        self.ask()
        self.demo.members.clear()
        with self.assertRaises(PermissionError):
            self.ask()

    def test_deleted_passage_is_not_replayed(self):
        self.ask()
        self.demo.passages.clear()
        with self.assertRaises(ValueError):
            self.ask()
        self.assertFalse(self.ask("two").sources)

    def test_bounded_usage(self):
        self.ask()
        self.ask()
        self.assertEqual(self.demo.credits["north"], 1)
        with self.assertRaises(ValueError):
            self.ask(question="another request")
        self.ask("two")
        with self.assertRaisesRegex(ValueError, "Quota"):
            self.ask("three")

    def test_invalid_source_and_timeout(self):
        self.demo.model = lambda question, context: Answer("Wrong", ("S1",))
        with self.assertRaisesRegex(ValueError, "Invalid citations"):
            self.ask()

        def timeout(question, context):
            raise TimeoutError()

        self.demo.model = timeout
        with self.assertRaises(TimeoutError):
            self.ask()
        self.assertEqual(self.demo.credits["north"], 2)
