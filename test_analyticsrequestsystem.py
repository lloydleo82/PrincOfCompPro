"""Automated tests mapped to the requirements (FR01-FR12) and test table in the report."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta

import analyticsrequestsystem as ars


def make_manager(tmpdir):
    return ars.RequestManager(os.path.join(tmpdir, "test_requests.json"))


def scripted_input(answers):
    """Return an input() replacement that yields the given answers in order."""
    iterator = iter(answers)
    return lambda _prompt="": next(iterator)


class TestUserClasses(unittest.TestCase):

    def test_user_stores_name_and_email(self):  # OOP: encapsulation
        user = ars.User("Ada", "ada@example.com")
        self.assertEqual(user.name, "Ada")
        self.assertEqual(user.email, "ada@example.com")
        self.assertIn("Ada", user.get_details())

    def test_analyst_inherits_from_user(self):  # OOP: inheritance
        analyst = ars.Analyst("Ben", "ben@example.com", "Forecasting")
        self.assertIsInstance(analyst, ars.User)

    def test_polymorphism_get_details(self):  # OOP: polymorphism
        user = ars.User("Ada", "ada@example.com")
        analyst = ars.Analyst("Ben", "ben@example.com", "Forecasting")
        self.assertNotEqual(user.get_details(), analyst.get_details())
        self.assertIn("Speciality: Forecasting", analyst.get_details())
        self.assertNotIn("Speciality", user.get_details())

    def test_empty_name_rejected(self):
        with self.assertRaises(ars.ValidationError):
            ars.User("   ", "a@example.com")

    def test_invalid_email_rejected(self):
        for bad in ["plainaddress", "a@b", "@example.com", "a@.com"]:
            with self.subTest(email=bad):
                with self.assertRaises(ars.ValidationError):
                    ars.User("Ada", bad)


class TestCreateAndValidate(unittest.TestCase):  # FR01-FR03, FR11

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.manager = make_manager(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_request_with_unique_sequential_id(self):  # FR01, FR02
        r1 = self.manager.create_request("T1", "D", "Sales", "Report",
                                         "High", "2030-01-31")
        r2 = self.manager.create_request("T2", "D", "Ops", "Automation",
                                         "Low", "2030-02-28")
        self.assertEqual(r1.request_id, "AR-0001")
        self.assertEqual(r2.request_id, "AR-0002")
        self.assertNotEqual(r1.request_id, r2.request_id)

    def test_required_fields_rejected(self):  # FR11
        with self.assertRaises(ars.ValidationError):
            self.manager.create_request("", "D", "Sales", "Report",
                                        "High", "2030-01-31")
        with self.assertRaises(ars.ValidationError):
            self.manager.create_request("T", "D", "  ", "Report",
                                        "High", "2030-01-31")

    def test_invalid_date_rejected(self):  # FR11
        for bad in ["31/01/2030", "2030-13-01", "tomorrow", ""]:
            with self.subTest(date=bad):
                with self.assertRaises(ars.ValidationError):
                    self.manager.create_request("T", "D", "S", "Report",
                                                "High", bad)

    def test_invalid_priority_and_type_rejected(self):  # FR03, FR11
        with self.assertRaises(ars.ValidationError):
            self.manager.create_request("T", "D", "S", "Report",
                                        "Urgent!!", "2030-01-31")
        with self.assertRaises(ars.ValidationError):
            self.manager.create_request("T", "D", "S", "Gossip",
                                        "High", "2030-01-31")

    def test_record_fields_stored(self):  # FR03
        r = self.manager.create_request("Churn dashboard", "Build it",
                                        "Marketing", "Report", "critical",
                                        "2030-05-01")
        self.assertEqual(r.priority, "Critical")  # case normalised
        self.assertEqual(r.status, "New")
        self.assertEqual(r.due_date, date(2030, 5, 1))
        self.assertEqual(r.date_created, date.today())


class TestAssignUpdateSearch(unittest.TestCase):  # FR04-FR07

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.manager = make_manager(self.tmp.name)
        self.manager.add_analyst("Ben", "ben@example.com", "Forecasting")
        self.r1 = self.manager.create_request(
            "Churn dashboard", "Build it", "Marketing", "Report",
            "High", "2030-01-31")
        self.r2 = self.manager.create_request(
            "Fraud check", "Investigate", "Risk", "Data Investigation",
            "Critical", "2030-02-28")

    def tearDown(self):
        self.tmp.cleanup()

    def test_assign_analyst(self):  # FR04
        self.manager.assign_analyst("ar-0001", "ben")  # case/ID insensitive
        self.assertEqual(self.r1.assigned_analyst, "Ben")
        self.assertEqual(self.r1.status, "Assigned")

    def test_assign_unknown_analyst_rejected(self):
        with self.assertRaises(ars.ValidationError):
            self.manager.assign_analyst("AR-0001", "Nobody")

    def test_update_status(self):  # FR05
        self.manager.update_status("AR-0002", "In Progress")
        self.assertEqual(self.r2.status, "In Progress")

    def test_invalid_status_rejected(self):  # FR05, FR11
        with self.assertRaises(ars.ValidationError):
            self.manager.update_status("AR-0002", "Done")

    def test_invalid_request_id_rejected(self):  # Test table: invalid request ID
        with self.assertRaises(ars.ValidationError):
            self.manager.get_request("AR-9999")
        with self.assertRaises(ars.ValidationError):
            self.manager.assign_analyst("XYZ", "Ben")

    def test_view_all_sorted(self):  # FR06
        ids = [r.request_id for r in self.manager.all_requests()]
        self.assertEqual(ids, ["AR-0001", "AR-0002"])

    def test_search_matches_fields(self):  # FR07
        self.assertEqual([r.request_id for r in
                          self.manager.search_requests("churn")], ["AR-0001"])
        self.assertEqual([r.request_id for r in
                          self.manager.search_requests("risk")], ["AR-0002"])
        self.assertEqual(self.manager.search_requests("zzz-no-match"), [])

    def test_summary_counts_by_status(self):  # FR08
        self.manager.update_status("AR-0002", "Completed")
        counts = self.manager.summary()
        self.assertEqual(counts["New"], 1)
        self.assertEqual(counts["Completed"], 1)
        self.assertEqual(sum(counts.values()), 2)
        self.assertEqual(set(counts), set(ars.STATUSES))

    def test_overdue_detection(self):
        past = self.manager.create_request(
            "Old", "D", "S", "Report", "Low",
            (date.today() - timedelta(days=5)).strftime("%Y-%m-%d"))
        self.assertIn(past, self.manager.overdue_requests())
        self.manager.update_status(past.request_id, "Completed")
        self.assertNotIn(past, self.manager.overdue_requests())


class TestPersistence(unittest.TestCase):  # FR09, FR10, FR12

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "data.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_data_survives_restart(self):  # FR09, FR10, acceptance criteria
        m1 = ars.RequestManager(self.path)
        m1.add_analyst("Ben", "ben@example.com", "Forecasting")
        m1.create_request("Churn", "Build", "Marketing", "Report",
                          "High", "2030-01-31")
        m1.assign_analyst("AR-0001", "Ben")
        m1.update_status("AR-0001", "On Hold")

        m2 = ars.RequestManager(self.path)  # simulate restart
        message = m2.load()
        self.assertIn("Loaded 1 request(s)", message)
        r = m2.get_request("AR-0001")
        self.assertEqual(r.title, "Churn")
        self.assertEqual(r.assigned_analyst, "Ben")
        self.assertEqual(r.status, "On Hold")
        self.assertEqual(r.due_date, date(2030, 1, 31))

    def test_new_id_continues_after_reload(self):  # no duplicate IDs
        m1 = ars.RequestManager(self.path)
        m1.create_request("A", "D", "S", "Report", "Low", "2030-01-01")
        m1.create_request("B", "D", "S", "Report", "Low", "2030-01-01")
        m2 = ars.RequestManager(self.path)
        m2.load()
        r3 = m2.create_request("C", "D", "S", "Report", "Low", "2030-01-01")
        self.assertEqual(r3.request_id, "AR-0003")

    def test_missing_file_is_handled(self):
        m = ars.RequestManager(self.path)
        self.assertIn("No saved data", m.load())

    def test_corrupt_file_is_handled(self):  # Risk: corrupted JSON file
        with open(self.path, "w", encoding="utf-8") as h:
            h.write("{not valid json")
        m = ars.RequestManager(self.path)
        message = m.load()
        self.assertIn("corrupted", message)
        self.assertTrue(os.path.exists(self.path + ".corrupt.bak"))
        self.assertEqual(m.all_requests(), [])

    def test_saved_file_is_valid_json(self):
        m = ars.RequestManager(self.path)
        m.create_request("A", "D", "S", "Report", "Low", "2030-01-01")
        with open(self.path, encoding="utf-8") as h:
            data = json.load(h)
        self.assertEqual(len(data["requests"]), 1)


class TestConsoleMenu(unittest.TestCase):  # FR11 and end-to-end flows

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.manager = make_manager(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_menu(self, answers):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            ars.main_menu(self.manager, scripted_input(answers))
        return buffer.getvalue()

    def test_full_session_end_to_end(self):
        output = self.run_menu([
            "1",                               # create
            "Churn dashboard", "Build it", "Marketing",
            "1",                               # Report
            "3",                               # High
            "2030-01-31",
            "3",                               # assign
            "AR-0001",
            "Ben", "ben@example.com", "Forecasting",
            "4",                               # update status
            "AR-0001", "3",                    # In Progress
            "5", "churn",                      # search
            "6",                               # summary
            "9",                               # exit
        ])
        r = self.manager.get_request("AR-0001")
        self.assertEqual(r.status, "In Progress")
        self.assertEqual(r.assigned_analyst, "Ben")
        self.assertIn("Data saved. Goodbye.", output)
        self.assertIn("Request created with ID AR-0001", output)

    def test_invalid_menu_selection(self):  # Test table
        output = self.run_menu(["99", "9"])
        self.assertIn("Invalid selection", output)

    def test_create_flow_rejects_bad_date_then_accepts(self):
        output = self.run_menu([
            "1", "T", "D", "S", "1", "1",
            "2030/01/31",   # invalid
            "2030-01-31",   # valid
            "9",
        ])
        self.assertIn("Invalid date", output)
        self.assertEqual(len(self.manager.all_requests()), 1)


class TestEditAnalyst(unittest.TestCase):  # Edit an analyst loaded from file

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "data.json")
        m = ars.RequestManager(self.path)
        m.add_analyst("Ben", "ben@example.com", "Forecasting")
        m.create_request("Churn", "Build", "Marketing", "Report", "High", "2030-01-31")
        m.assign_analyst("AR-0001", "Ben")
        self.manager = ars.RequestManager(self.path)  # analysts loaded from file
        self.manager.load()

    def tearDown(self):
        self.tmp.cleanup()

    def run_edit(self, answers):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            ars.edit_analyst_flow(self.manager, scripted_input(answers))
        return buffer.getvalue()

    def test_update_email_and_speciality(self):
        self.manager.update_analyst("Ben", email="ben.new@example.com",
                                    speciality="Reporting")
        analyst = self.manager.get_analyst("ben")
        self.assertEqual(analyst.email, "ben.new@example.com")
        self.assertEqual(analyst.speciality, "Reporting")
        self.assertEqual(analyst.name, "Ben")

    def test_edit_persists_after_restart(self):
        self.manager.update_analyst("Ben", speciality="Reporting")
        m2 = ars.RequestManager(self.path)
        m2.load()
        self.assertEqual(m2.get_analyst("Ben").speciality, "Reporting")
        self.assertEqual(m2.get_request("AR-0001").assigned_analyst, "Ben")

    def test_blank_answers_keep_current_values(self):
        output = self.run_edit(["Ben", "", ""])
        analyst = self.manager.get_analyst("Ben")
        self.assertEqual(analyst.email, "ben@example.com")
        self.assertEqual(analyst.speciality, "Forecasting")
        self.assertIn("updated", output)

    def test_invalid_email_rejected_and_unchanged(self):
        with self.assertRaises(ars.ValidationError):
            self.manager.update_analyst("Ben", email="not-an-email")
        self.assertEqual(self.manager.get_analyst("Ben").email, "ben@example.com")

    def test_unknown_analyst_reported(self):
        # first answer is unknown (error shown, re-prompted), then a valid name and two blank keeps
        output = self.run_edit(["Nobody", "Ben", "", ""])
        self.assertIn("No analyst named", output)
        self.assertIn("updated", output)

    def test_no_analysts_message(self):
        empty = ars.RequestManager(os.path.join(self.tmp.name, "empty.json"))
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            ars.edit_analyst_flow(empty, scripted_input([]))
        self.assertIn("No analysts are loaded yet", buffer.getvalue())

    def test_menu_edit_option_reachable(self):
        buffer = io.StringIO()
        answers = ["7", "Ben", "", "", "9"]
        with redirect_stdout(buffer):
            ars.main_menu(self.manager, scripted_input(answers))
        self.assertIn("Analyst Ben updated", buffer.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
