import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.services.account_service import (
    AccountConfigurationError,
    AccountService,
    GuestQueryLimitError,
    InvalidCredentialsError,
    RateLimitError,
    VerificationCodeError,
)


class AccountServiceTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temporary_directory.name) / "accounts.sqlite3"
        self.sent_codes = []
        self.clock_value = [1_800_000_000.0]
        self.service = AccountService(
            self.database_path,
            mailer=lambda email, code, purpose: self.sent_codes.append(
                (email, code, purpose)
            ),
            secret_key="unit-test-auth-secret-" + "x" * 24,
            clock=lambda: self.clock_value[0],
        )

    def tearDown(self):
        self.temporary_directory.cleanup()

    @staticmethod
    def successful_response(answer="Verified response"):
        return {
            "success": True,
            "answer": answer,
            "agent_response": {"success": True, "results": []},
        }

    def register_user(self, email="member@example.com"):
        self.service.start_registration("GridPulse Member", email, "StrongPassword!123")
        code = self.sent_codes[-1][1]
        return self.service.complete_registration(email, code)

    def test_guest_identity_and_four_successful_query_limit_persist(self):
        guest_token, guest_id = self.service.create_guest()
        self.assertEqual(self.service.resolve_guest(guest_token), guest_id)
        self.assertEqual(self.service.guest_queries_remaining(guest_id), 4)
        self.assertFalse(
            self.service.record_interaction(
                "failed question",
                {"success": False, "agent_response": {"success": False}},
                guest_id=guest_id,
            )
        )
        self.assertEqual(self.service.guest_queries_remaining(guest_id), 4)

        for index in range(4):
            self.assertTrue(
                self.service.record_interaction(
                    f"question {index}",
                    self.successful_response(),
                    guest_id=guest_id,
                    interaction_id=f"guest-interaction-{index}",
                )
            )
        self.assertEqual(self.service.guest_queries_remaining(guest_id), 0)
        with self.assertRaises(GuestQueryLimitError):
            self.service.record_interaction(
                "fifth question",
                self.successful_response(),
                guest_id=guest_id,
            )
        restarted = AccountService(
            self.database_path,
            mailer=self.service._mailer,
            secret_key="unit-test-auth-secret-" + "x" * 24,
        )
        self.assertEqual(restarted.resolve_guest(guest_token), guest_id)
        self.assertEqual(restarted.guest_interaction_count(guest_id), 4)

    def test_registration_hashes_password_and_guest_history_transfers_once(self):
        _, guest_id = self.service.create_guest()
        self.service.record_interaction(
            "guest question", self.successful_response(), guest_id=guest_id
        )
        self.service.start_registration(
            "GridPulse Member", "member@example.com", "StrongPassword!123"
        )
        email, code, purpose = self.sent_codes[-1]
        self.assertEqual((email, purpose), ("member@example.com", "register"))
        connection = sqlite3.connect(self.database_path)
        try:
            pending_hash = connection.execute(
                "SELECT pending_password_hash FROM otp_challenges"
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertTrue(pending_hash.startswith("$argon2id$"))
        self.assertNotIn("StrongPassword!123", pending_hash)

        with self.assertRaises(VerificationCodeError):
            self.service.complete_registration(email, "000000" if code != "000000" else "000001")
        session_token, user = self.service.complete_registration(email, code)
        self.assertTrue(user["email_verified"])
        self.assertEqual(self.service.resolve_session(session_token)["user_id"], user["user_id"])
        self.assertEqual(self.service.transfer_guest_history(guest_id, user["user_id"]), 1)
        self.assertEqual(self.service.transfer_guest_history(guest_id, user["user_id"]), 0)
        history = self.service.list_history(user_id=user["user_id"])
        self.assertEqual([item["question"] for item in history], ["guest question"])

        with self.assertRaises(VerificationCodeError):
            self.service.complete_registration(email, code)

    def test_login_logout_and_history_are_account_scoped(self):
        first_token, first_user = self.register_user("first@example.com")
        _, second_user = self.register_user("second@example.com")
        self.service.record_interaction(
            "first private question",
            self.successful_response("first private answer"),
            user_id=first_user["user_id"],
        )
        self.service.record_interaction(
            "second private question",
            self.successful_response("second private answer"),
            user_id=second_user["user_id"],
        )

        with self.assertRaises(InvalidCredentialsError):
            self.service.login("first@example.com", "incorrect password")
        login_token, logged_in_user = self.service.login(
            "FIRST@example.com", "StrongPassword!123"
        )
        self.assertEqual(logged_in_user["user_id"], first_user["user_id"])
        self.assertEqual(
            [row["question"] for row in self.service.list_history(user_id=first_user["user_id"])],
            ["first private question"],
        )
        self.assertEqual(
            [row["question"] for row in self.service.list_history(user_id=second_user["user_id"])],
            ["second private question"],
        )

        restarted = AccountService(
            self.database_path,
            mailer=self.service._mailer,
            secret_key="unit-test-auth-secret-" + "x" * 24,
        )
        self.assertIsNotNone(restarted.resolve_session(first_token))
        restarted.revoke_session(login_token)
        self.assertIsNone(restarted.resolve_session(login_token))

    def test_otp_expiry_resend_throttle_and_single_use(self):
        self.service.start_registration(
            "GridPulse Member", "member@example.com", "StrongPassword!123"
        )
        original_code = self.sent_codes[-1][1]
        with self.assertRaises(RateLimitError):
            self.service.resend_challenge("member@example.com", "register")

        self.clock_value[0] += self.service.OTP_RESEND_SECONDS + 1
        self.service.resend_challenge("member@example.com", "register")
        replacement_code = self.sent_codes[-1][1]
        with self.assertRaises(VerificationCodeError):
            self.service.complete_registration("member@example.com", original_code)
        _, user = self.service.complete_registration("member@example.com", replacement_code)
        self.assertEqual(user["email"], "member@example.com")

    def test_missing_email_configuration_blocks_registration(self):
        service = AccountService(
            Path(self.temporary_directory.name) / "unconfigured.sqlite3",
            secret_key="",
        )
        self.assertIsNotNone(service.email_configuration_error)
        with self.assertRaises(AccountConfigurationError):
            service.start_registration(
                "GridPulse Member", "member@example.com", "StrongPassword!123"
            )


if __name__ == "__main__":
    unittest.main()
