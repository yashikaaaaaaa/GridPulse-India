from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import sqlite3
import time
import unicodedata
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Callable, Iterator

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


class AccountError(Exception):
    """Base error for account operations that can be shown to an end user."""


class AccountConfigurationError(AccountError):
    pass


class EmailDeliveryError(AccountError):
    pass


class RateLimitError(AccountError):
    pass


class InvalidCredentialsError(AccountError):
    pass


class VerificationCodeError(AccountError):
    pass


class GuestQueryLimitError(AccountError):
    pass


class AccountConflictError(AccountError):
    pass


class AccountService:
    GUEST_QUERY_LIMIT = 4
    OTP_TTL_SECONDS = 10 * 60
    OTP_RESEND_SECONDS = 60
    OTP_DAILY_LIMIT = 5
    OTP_ATTEMPT_LIMIT = 5
    SESSION_TTL_SECONDS = 30 * 24 * 60 * 60
    LOGIN_FAILURE_LIMIT = 10
    LOGIN_WINDOW_SECONDS = 15 * 60

    def __init__(
        self,
        database_path: str | Path | None = None,
        mailer: Callable[[str, str, str], None] | None = None,
        secret_key: str | None = None,
        clock: Callable[[], float] | None = None,
    ) -> None:
        project_root = Path(__file__).resolve().parents[2]
        configured_path = database_path or os.getenv(
            "GRIDPULSE_ACCOUNT_DB", str(project_root / "data" / "accounts.sqlite3")
        )
        self.database_path = Path(configured_path)
        self._mailer = mailer
        self._secret_key = secret_key if secret_key is not None else os.getenv("AUTH_SECRET_KEY", "")
        self._clock = clock or time.time
        self._password_hasher = PasswordHasher()
        self._smtp_host = os.getenv("GRIDPULSE_SMTP_HOST", "").strip()
        self._smtp_port = os.getenv("GRIDPULSE_SMTP_PORT", "587").strip()
        self._smtp_username = os.getenv("GRIDPULSE_SMTP_USERNAME", "")
        self._smtp_password = os.getenv("GRIDPULSE_SMTP_PASSWORD", "")
        self._smtp_from = os.getenv("GRIDPULSE_SMTP_FROM_EMAIL", "").strip()
        self._smtp_ssl = os.getenv("GRIDPULSE_SMTP_USE_SSL", "false").strip().lower() in {
            "1", "true", "yes",
        }
        self._initialize_database()

    @property
    def email_configuration_error(self) -> str | None:
        if len(self._secret_key.encode("utf-8")) < 32:
            return "Set AUTH_SECRET_KEY to a random secret of at least 32 characters."
        if self._mailer is not None:
            return None
        if not self._smtp_host or not self._smtp_from:
            return (
                "Configure GRIDPULSE_SMTP_HOST and GRIDPULSE_SMTP_FROM_EMAIL "
                "to send verification email."
            )
        if bool(self._smtp_username) != bool(self._smtp_password):
            return "Configure both GRIDPULSE_SMTP_USERNAME and GRIDPULSE_SMTP_PASSWORD, or neither."
        try:
            port = int(self._smtp_port)
        except ValueError:
            return "GRIDPULSE_SMTP_PORT must be a valid port number."
        if not 1 <= port <= 65535:
            return "GRIDPULSE_SMTP_PORT must be between 1 and 65535."
        return None

    def _initialize_database(self) -> None:
        if str(self.database_path) != ":memory:":
            self.database_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS guests (
                    guest_id TEXT PRIMARY KEY,
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    email_verified INTEGER NOT NULL CHECK (email_verified = 1),
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS otp_challenges (
                    challenge_id TEXT PRIMARY KEY,
                    email TEXT NOT NULL COLLATE NOCASE,
                    purpose TEXT NOT NULL,
                    otp_digest TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    created_at REAL NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    consumed_at REAL,
                    delivery_status TEXT NOT NULL,
                    pending_name TEXT,
                    pending_password_hash TEXT,
                    pending_email TEXT,
                    user_id TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(user_id)
                );
                CREATE INDEX IF NOT EXISTS otp_challenges_lookup
                    ON otp_challenges(email, purpose, created_at DESC);
                CREATE TABLE IF NOT EXISTS otp_send_log (
                    email TEXT NOT NULL COLLATE NOCASE,
                    sent_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS otp_send_log_lookup
                    ON otp_send_log(email, sent_at DESC);
                CREATE TABLE IF NOT EXISTS login_attempts (
                    email TEXT NOT NULL COLLATE NOCASE,
                    attempted_at REAL NOT NULL,
                    succeeded INTEGER NOT NULL CHECK (succeeded IN (0, 1))
                );
                CREATE INDEX IF NOT EXISTS login_attempts_lookup
                    ON login_attempts(email, attempted_at DESC);
                CREATE TABLE IF NOT EXISTS account_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    last_used_at REAL,
                    revoked_at REAL,
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS interactions (
                    interaction_id TEXT PRIMARY KEY,
                    user_id TEXT,
                    guest_id TEXT,
                    question TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    completed_at REAL NOT NULL,
                    CHECK ((user_id IS NULL) != (guest_id IS NULL)),
                    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                    FOREIGN KEY (guest_id) REFERENCES guests(guest_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS interactions_user_history
                    ON interactions(user_id, completed_at DESC);
                CREATE INDEX IF NOT EXISTS interactions_guest_history
                    ON interactions(guest_id, completed_at DESC);
                """
            )
        if os.name != "nt" and str(self.database_path) != ":memory:":
            self.database_path.chmod(0o600)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(str(self.database_path), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _token_digest(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @staticmethod
    def normalize_email(email: str) -> str:
        normalized = unicodedata.normalize("NFKC", email).strip().casefold()
        if len(normalized) > 254 or not re.fullmatch(
            r"[^@\s]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
            r"[A-Za-z]{2,63}",
            normalized,
        ):
            raise AccountError("Enter a valid email address.")
        return normalized

    @staticmethod
    def _validate_name(full_name: str) -> str:
        name = unicodedata.normalize("NFKC", full_name).strip()
        if not 2 <= len(name) <= 80 or any(ord(char) < 32 for char in name):
            raise AccountError("Full name must be between 2 and 80 characters.")
        return name

    @staticmethod
    def validate_password(password: str) -> None:
        if len(password) < 12 or len(password) > 128:
            raise AccountError("Use a password between 12 and 128 characters.")
        character_groups = sum(
            bool(pattern.search(password))
            for pattern in (
                re.compile(r"[a-z]"),
                re.compile(r"[A-Z]"),
                re.compile(r"\d"),
                re.compile(r"[^A-Za-z0-9]"),
            )
        )
        if character_groups < 3:
            raise AccountError(
                "Use at least three of: lowercase, uppercase, number, and symbol."
            )

    def create_guest(self, token: str | None = None) -> tuple[str, str]:
        if token:
            guest_id = self.resolve_guest(token)
            if guest_id:
                return token, guest_id
        guest_token = secrets.token_urlsafe(32)
        guest_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO guests (guest_id, token_hash, created_at) VALUES (?, ?, ?)",
                (guest_id, self._token_digest(guest_token), self._clock()),
            )
        return guest_token, guest_id

    def resolve_guest(self, token: str | None) -> str | None:
        if not token or len(token) > 128:
            return None
        with self._connect() as connection:
            row = connection.execute(
                "SELECT guest_id FROM guests WHERE token_hash = ?",
                (self._token_digest(token),),
            ).fetchone()
        return str(row["guest_id"]) if row else None

    def _otp_digest(self, challenge_id: str, email: str, purpose: str, code: str) -> str:
        message = f"{challenge_id}:{email}:{purpose}:{code}".encode("utf-8")
        return hmac.new(self._secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()

    def _send_email(self, email: str, code: str, purpose: str) -> None:
        configuration_error = self.email_configuration_error
        if configuration_error:
            raise AccountConfigurationError(configuration_error)
        subjects = {
            "register": "Verify your GridPulse India account",
            "password_reset": "Reset your GridPulse India password",
            "email_change": "Verify your new GridPulse India email",
        }
        message = EmailMessage()
        message["Subject"] = subjects[purpose]
        message["From"] = self._smtp_from
        message["To"] = email
        message.set_content(
            f"Your GridPulse India verification code is {code}.\n\n"
            f"It expires in {self.OTP_TTL_SECONDS // 60} minutes and can be used once. "
            "If you did not request this, you can ignore this email."
        )
        try:
            port = int(self._smtp_port)
            if self._smtp_ssl:
                with smtplib.SMTP_SSL(
                    self._smtp_host, port, timeout=15
                ) as client:
                    if self._smtp_username:
                        client.login(self._smtp_username, self._smtp_password)
                    client.send_message(message)
            else:
                with smtplib.SMTP(self._smtp_host, port, timeout=15) as client:
                    client.ehlo()
                    client.starttls()
                    client.ehlo()
                    if self._smtp_username:
                        client.login(self._smtp_username, self._smtp_password)
                    client.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            raise EmailDeliveryError(
                "The verification email could not be sent. Check the SMTP configuration."
            ) from error

    def _issue_challenge(
        self,
        email: str,
        purpose: str,
        pending_name: str | None = None,
        pending_password_hash: str | None = None,
        pending_email: str | None = None,
        user_id: str | None = None,
    ) -> None:
        configuration_error = self.email_configuration_error
        if configuration_error:
            raise AccountConfigurationError(configuration_error)

        now = self._clock()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            latest = connection.execute(
                "SELECT sent_at FROM otp_send_log WHERE email = ? "
                "ORDER BY sent_at DESC LIMIT 1",
                (email,),
            ).fetchone()
            if latest and now - float(latest["sent_at"]) < self.OTP_RESEND_SECONDS:
                raise RateLimitError(
                    f"Wait {self.OTP_RESEND_SECONDS} seconds before requesting another code."
                )
            daily_count = connection.execute(
                "SELECT COUNT(*) AS count FROM otp_send_log "
                "WHERE email = ? AND sent_at >= ?",
                (email, now - 24 * 60 * 60),
            ).fetchone()["count"]
            if int(daily_count) >= self.OTP_DAILY_LIMIT:
                raise RateLimitError("The daily verification-code limit has been reached.")

            challenge_id = str(uuid.uuid4())
            code = f"{secrets.randbelow(1_000_000):06d}"
            digest = self._otp_digest(challenge_id, email, purpose, code)
            connection.execute(
                "UPDATE otp_challenges SET consumed_at = ? "
                "WHERE email = ? AND purpose = ? AND consumed_at IS NULL",
                (now, email, purpose),
            )
            connection.execute(
                """
                INSERT INTO otp_challenges (
                    challenge_id, email, purpose, otp_digest, expires_at,
                    created_at, delivery_status, pending_name,
                    pending_password_hash, pending_email, user_id
                ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?)
                """,
                (
                    challenge_id, email, purpose, digest,
                    now + self.OTP_TTL_SECONDS, now, pending_name,
                    pending_password_hash, pending_email, user_id,
                ),
            )
            connection.execute(
                "INSERT INTO otp_send_log (email, sent_at) VALUES (?, ?)",
                (email, now),
            )

        try:
            if self._mailer:
                self._mailer(email, code, purpose)
            else:
                self._send_email(email, code, purpose)
        except AccountError:
            with self._connect() as connection:
                connection.execute(
                    "UPDATE otp_challenges SET delivery_status = 'failed' "
                    "WHERE challenge_id = ?",
                    (challenge_id,),
                )
            raise
        except Exception as error:
            with self._connect() as connection:
                connection.execute(
                    "UPDATE otp_challenges SET delivery_status = 'failed' "
                    "WHERE challenge_id = ?",
                    (challenge_id,),
                )
            raise EmailDeliveryError(
                "The verification email could not be sent. Check the email provider configuration."
            ) from error

        with self._connect() as connection:
            connection.execute(
                "UPDATE otp_challenges SET delivery_status = 'sent' "
                "WHERE challenge_id = ?",
                (challenge_id,),
            )

    def start_registration(self, full_name: str, email: str, password: str) -> None:
        name = self._validate_name(full_name)
        normalized_email = self.normalize_email(email)
        self.validate_password(password)
        configuration_error = self.email_configuration_error
        if configuration_error:
            raise AccountConfigurationError(configuration_error)
        with self._connect() as connection:
            existing = connection.execute(
                "SELECT 1 FROM users WHERE email = ?", (normalized_email,)
            ).fetchone()
        if existing:
            raise AccountConflictError("An account already uses this email. Please log in.")
        password_hash = self._password_hasher.hash(password)
        self._issue_challenge(
            normalized_email,
            "register",
            pending_name=name,
            pending_password_hash=password_hash,
        )

    def resend_challenge(
        self,
        email: str,
        purpose: str,
        user_id: str | None = None,
    ) -> None:
        normalized_email = self.normalize_email(email)
        if purpose not in {"register", "password_reset", "email_change"}:
            raise AccountError("This verification flow cannot be resent.")
        with self._connect() as connection:
            challenge = connection.execute(
                """
                SELECT pending_name, pending_password_hash, pending_email, user_id
                FROM otp_challenges
                WHERE email = ? AND purpose = ?
                ORDER BY created_at DESC LIMIT 1
                """,
                (normalized_email, purpose),
            ).fetchone()
        if not challenge:
            raise VerificationCodeError("Start this verification flow to request a code.")
        challenge_user_id = challenge["user_id"]
        if purpose == "email_change" and (
            not user_id or str(challenge_user_id) != user_id
        ):
            raise AccountError("The verification request does not match this account.")
        self._issue_challenge(
            normalized_email,
            purpose,
            pending_name=challenge["pending_name"],
            pending_password_hash=challenge["pending_password_hash"],
            pending_email=challenge["pending_email"],
            user_id=challenge_user_id,
        )

    def _consume_challenge(self, email: str, purpose: str, code: str) -> sqlite3.Row:
        normalized_email = self.normalize_email(email)
        if not re.fullmatch(r"\d{6}", code.strip()):
            raise VerificationCodeError("Enter the six-digit verification code.")
        now = self._clock()
        error_message: str | None = None
        challenge: sqlite3.Row | None = None
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            challenge = connection.execute(
                """
                SELECT * FROM otp_challenges
                WHERE email = ? AND purpose = ? AND consumed_at IS NULL
                ORDER BY created_at DESC LIMIT 1
                """,
                (normalized_email, purpose),
            ).fetchone()
            if not challenge or challenge["delivery_status"] != "sent":
                error_message = "The verification code is invalid, expired, or already used."
            elif now > float(challenge["expires_at"]):
                error_message = "The verification code has expired. Request a new one."
            elif int(challenge["attempts"]) >= self.OTP_ATTEMPT_LIMIT:
                error_message = "Too many incorrect codes. Request a new verification code."
            else:
                expected = self._otp_digest(
                    str(challenge["challenge_id"]),
                    normalized_email,
                    purpose,
                    code.strip(),
                )
                if not hmac.compare_digest(str(challenge["otp_digest"]), expected):
                    connection.execute(
                        "UPDATE otp_challenges SET attempts = attempts + 1 "
                        "WHERE challenge_id = ?",
                        (challenge["challenge_id"],),
                    )
                    error_message = "The verification code is incorrect."
                else:
                    connection.execute(
                        "UPDATE otp_challenges SET consumed_at = ? "
                        "WHERE challenge_id = ? AND consumed_at IS NULL",
                        (now, challenge["challenge_id"]),
                    )
        if error_message:
            raise VerificationCodeError(error_message)
        if challenge is None:
            raise VerificationCodeError("The verification code is invalid.")
        return challenge

    def _create_session(
        self,
        connection: sqlite3.Connection,
        user_id: str,
    ) -> str:
        raw_token = secrets.token_urlsafe(32)
        now = self._clock()
        connection.execute(
            "INSERT INTO account_sessions "
            "(token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (self._token_digest(raw_token), user_id, now, now + self.SESSION_TTL_SECONDS),
        )
        return raw_token

    @staticmethod
    def _public_user(row: sqlite3.Row | dict) -> dict[str, str | bool]:
        return {
            "user_id": str(row["user_id"]),
            "full_name": str(row["full_name"]),
            "email": str(row["email"]),
            "email_verified": bool(row["email_verified"]),
        }

    def complete_registration(self, email: str, code: str) -> tuple[str, dict]:
        challenge = self._consume_challenge(email, "register", code)
        user_id = str(uuid.uuid4())
        now = self._clock()
        try:
            with self._connect() as connection:
                connection.execute(
                    """
                    INSERT INTO users (
                        user_id, full_name, email, password_hash,
                        email_verified, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, 1, ?, ?)
                    """,
                    (
                        user_id,
                        challenge["pending_name"],
                        self.normalize_email(email),
                        challenge["pending_password_hash"],
                        now,
                        now,
                    ),
                )
                token = self._create_session(connection, user_id)
                user = connection.execute(
                    "SELECT * FROM users WHERE user_id = ?", (user_id,)
                ).fetchone()
        except sqlite3.IntegrityError as error:
            raise AccountConflictError(
                "An account already uses this email. Please log in."
            ) from error
        return token, self._public_user(user)

    def login(self, email: str, password: str) -> tuple[str, dict]:
        normalized_email = self.normalize_email(email)
        now = self._clock()
        blocked = False
        token: str | None = None
        user: sqlite3.Row | None = None
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            failures = connection.execute(
                "SELECT COUNT(*) AS count FROM login_attempts "
                "WHERE email = ? AND succeeded = 0 AND attempted_at >= ?",
                (normalized_email, now - self.LOGIN_WINDOW_SECONDS),
            ).fetchone()["count"]
            if int(failures) >= self.LOGIN_FAILURE_LIMIT:
                blocked = True
            else:
                user = connection.execute(
                    "SELECT * FROM users WHERE email = ?", (normalized_email,)
                ).fetchone()
                verified = False
                if user:
                    try:
                        verified = self._password_hasher.verify(
                            str(user["password_hash"]), password
                        )
                    except (VerifyMismatchError, VerificationError, InvalidHashError):
                        verified = False
                connection.execute(
                    "INSERT INTO login_attempts (email, attempted_at, succeeded) "
                    "VALUES (?, ?, ?)",
                    (normalized_email, now, int(verified)),
                )
                if verified and user:
                    token = self._create_session(connection, str(user["user_id"]))
        if blocked:
            raise RateLimitError("Too many login attempts. Please wait and try again.")
        if token is None or user is None:
            raise InvalidCredentialsError("Email or password is incorrect.")
        return token, self._public_user(user)

    def resolve_session(self, token: str | None) -> dict | None:
        if not token or len(token) > 128:
            return None
        now = self._clock()
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT users.* FROM account_sessions
                JOIN users ON users.user_id = account_sessions.user_id
                WHERE account_sessions.token_hash = ?
                  AND account_sessions.revoked_at IS NULL
                  AND account_sessions.expires_at > ?
                """,
                (self._token_digest(token), now),
            ).fetchone()
            if row:
                connection.execute(
                    "UPDATE account_sessions SET last_used_at = ? "
                    "WHERE token_hash = ?",
                    (now, self._token_digest(token)),
                )
        return self._public_user(row) if row else None

    def revoke_session(self, token: str | None) -> None:
        if not token:
            return
        with self._connect() as connection:
            connection.execute(
                "UPDATE account_sessions SET revoked_at = ? "
                "WHERE token_hash = ? AND revoked_at IS NULL",
                (self._clock(), self._token_digest(token)),
            )

    def get_user(self, user_id: str) -> dict | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return self._public_user(row) if row else None

    def update_name(self, user_id: str, full_name: str) -> None:
        name = self._validate_name(full_name)
        with self._connect() as connection:
            result = connection.execute(
                "UPDATE users SET full_name = ?, updated_at = ? WHERE user_id = ?",
                (name, self._clock(), user_id),
            )
            if result.rowcount != 1:
                raise AccountError("The account could not be found.")

    def start_email_change(self, user_id: str, new_email: str) -> None:
        normalized_email = self.normalize_email(new_email)
        with self._connect() as connection:
            user = connection.execute(
                "SELECT email FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            existing = connection.execute(
                "SELECT 1 FROM users WHERE email = ?", (normalized_email,)
            ).fetchone()
        if not user:
            raise AccountError("The account could not be found.")
        if str(user["email"]) == normalized_email:
            raise AccountError("That is already the email on this account.")
        if existing:
            raise AccountConflictError("That email is already in use.")
        self._issue_challenge(
            normalized_email, "email_change", pending_email=normalized_email, user_id=user_id
        )

    def complete_email_change(self, user_id: str, new_email: str, code: str) -> None:
        normalized_email = self.normalize_email(new_email)
        challenge = self._consume_challenge(normalized_email, "email_change", code)
        if str(challenge["user_id"]) != user_id:
            raise VerificationCodeError("The verification code does not match this account.")
        with self._connect() as connection:
            try:
                result = connection.execute(
                    "UPDATE users SET email = ?, email_verified = 1, updated_at = ? "
                    "WHERE user_id = ?",
                    (normalized_email, self._clock(), user_id),
                )
            except sqlite3.IntegrityError as error:
                raise AccountConflictError("That email is already in use.") from error
            if result.rowcount != 1:
                raise AccountError("The account could not be found.")

    def change_password(
        self,
        user_id: str,
        current_password: str,
        new_password: str,
        current_session_token: str | None = None,
    ) -> None:
        self.validate_password(new_password)
        with self._connect() as connection:
            user = connection.execute(
                "SELECT password_hash FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if not user:
                raise AccountError("The account could not be found.")
            try:
                current_is_valid = self._password_hasher.verify(
                    str(user["password_hash"]), current_password
                )
            except (VerifyMismatchError, VerificationError, InvalidHashError):
                current_is_valid = False
            if not current_is_valid:
                raise InvalidCredentialsError("The current password is incorrect.")
            connection.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE user_id = ?",
                (self._password_hasher.hash(new_password), self._clock(), user_id),
            )
            if current_session_token:
                connection.execute(
                    "UPDATE account_sessions SET revoked_at = ? "
                    "WHERE user_id = ? AND token_hash != ? AND revoked_at IS NULL",
                    (
                        self._clock(), user_id,
                        self._token_digest(current_session_token),
                    ),
                )

    def start_password_reset(self, email: str) -> None:
        normalized_email = self.normalize_email(email)
        configuration_error = self.email_configuration_error
        if configuration_error:
            raise AccountConfigurationError(configuration_error)
        with self._connect() as connection:
            user = connection.execute(
                "SELECT user_id FROM users WHERE email = ?", (normalized_email,)
            ).fetchone()
        if user:
            self._issue_challenge(
                normalized_email, "password_reset", user_id=str(user["user_id"])
            )

    def complete_password_reset(self, email: str, code: str, new_password: str) -> None:
        normalized_email = self.normalize_email(email)
        self.validate_password(new_password)
        challenge = self._consume_challenge(normalized_email, "password_reset", code)
        with self._connect() as connection:
            connection.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE email = ?",
                (self._password_hasher.hash(new_password), self._clock(), normalized_email),
            )
            connection.execute(
                "UPDATE account_sessions SET revoked_at = ? "
                "WHERE user_id = ? AND revoked_at IS NULL",
                (self._clock(), challenge["user_id"]),
            )

    def guest_interaction_count(self, guest_id: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM interactions "
                "WHERE guest_id = ? AND user_id IS NULL",
                (guest_id,),
            ).fetchone()
        return int(row["count"])

    def guest_queries_remaining(self, guest_id: str) -> int:
        return max(0, self.GUEST_QUERY_LIMIT - self.guest_interaction_count(guest_id))

    def record_interaction(
        self,
        question: str,
        response: dict,
        user_id: str | None = None,
        guest_id: str | None = None,
        interaction_id: str | None = None,
    ) -> bool:
        if bool(user_id) == bool(guest_id):
            raise AccountError("A conversation must have exactly one owner.")
        agent_response = response.get("agent_response")
        if (
            response.get("success") is not True
            or not isinstance(agent_response, dict)
            or agent_response.get("success") is not True
        ):
            return False
        clean_question = question.strip()
        if not clean_question or len(clean_question) > 4000:
            raise AccountError("The question must contain between 1 and 4,000 characters.")
        answer = str(response.get("answer") or response.get("english_answer") or "").strip()
        if not answer or len(answer) > 100_000:
            raise AccountError("The completed answer is missing or too large to save.")
        serialized = json.dumps(response, ensure_ascii=False, default=str)
        if len(serialized.encode("utf-8")) > 500_000:
            raise AccountError("The response is too large to save in conversation history.")
        interaction_key = interaction_id or str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT 1 FROM interactions WHERE interaction_id = ?",
                (interaction_key,),
            ).fetchone()
            if existing:
                return False
            if guest_id:
                used = connection.execute(
                    "SELECT COUNT(*) AS count FROM interactions "
                    "WHERE guest_id = ? AND user_id IS NULL",
                    (guest_id,),
                ).fetchone()["count"]
                if int(used) >= self.GUEST_QUERY_LIMIT:
                    raise GuestQueryLimitError(
                        "The four free guest queries have been used. Register or log in to continue."
                    )
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO interactions (
                    interaction_id, user_id, guest_id, question, answer,
                    response_json, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    interaction_key, user_id, guest_id,
                    clean_question, answer, serialized, self._clock(),
                ),
            )
        return cursor.rowcount == 1

    def list_history(
        self,
        user_id: str | None = None,
        guest_id: str | None = None,
        limit: int = 100,
    ) -> list[dict]:
        if bool(user_id) == bool(guest_id):
            raise AccountError("History requires exactly one account or guest identity.")
        limit = max(1, min(int(limit), 200))
        owner_column, owner_id = ("user_id", user_id) if user_id else ("guest_id", guest_id)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM interactions WHERE {owner_column} = ? "
                "ORDER BY completed_at DESC LIMIT ?",
                (owner_id, limit),
            ).fetchall()
        history = []
        for row in rows:
            item = dict(row)
            item["response"] = json.loads(item.pop("response_json"))
            item["created_at"] = datetime.fromtimestamp(
                float(item.pop("completed_at")), timezone.utc
            )
            history.append(item)
        return history

    def clear_history(self, user_id: str | None = None, guest_id: str | None = None) -> int:
        if bool(user_id) == bool(guest_id):
            raise AccountError("History requires exactly one account or guest identity.")
        owner_column, owner_id = ("user_id", user_id) if user_id else ("guest_id", guest_id)
        with self._connect() as connection:
            cursor = connection.execute(
                f"DELETE FROM interactions WHERE {owner_column} = ?", (owner_id,)
            )
        return cursor.rowcount

    def transfer_guest_history(self, guest_id: str, user_id: str) -> int:
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE interactions SET user_id = ?, guest_id = NULL "
                "WHERE guest_id = ? AND user_id IS NULL",
                (user_id, guest_id),
            )
        return cursor.rowcount
