from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone

import streamlit as st
from streamlit_cookies_controller import CookieController

from backend.services.account_service import AccountError, AccountService


AUTH_COOKIE_NAME = "gp_account_session"
SENSITIVE_WIDGET_KEYS = (
    "account_login_password",
    "account_register_password",
    "account_register_confirm",
    "account_reset_password",
    "account_reset_confirm",
    "account_change_current_password",
    "account_change_new_password",
    "account_change_confirm_password",
)


def clear_sensitive_form_state() -> None:
    if not st.session_state.pop("_clear_account_sensitive_fields", False):
        return
    for key in SENSITIVE_WIDGET_KEYS:
        if key in st.session_state:
            del st.session_state[key]


def _set_auth_cookie(
    cookies: CookieController,
    token: str,
    secure: bool,
) -> None:
    cookies.set(
        AUTH_COOKIE_NAME,
        token,
        expires=datetime.now(timezone.utc) + timedelta(days=30),
        secure=secure,
        same_site="strict",
    )


def _complete_sign_in(
    service: AccountService,
    cookies: CookieController,
    token: str,
    user: dict,
    guest_id: str,
    secure: bool,
    transfer_history: bool,
) -> None:
    message = f"Signed in as {user['full_name']}."
    if transfer_history:
        try:
            transferred = service.transfer_guest_history(guest_id, user["user_id"])
            if transferred:
                message += f" Transferred {transferred} guest conversation(s) to History."
        except AccountError:
            message += " Guest history transfer did not complete; you can retry in Settings."
    _set_auth_cookie(cookies, token, secure)
    st.session_state["account_flash"] = message
    st.session_state["_clear_account_sensitive_fields"] = True
    st.rerun()


def _show_login(
    service: AccountService,
    cookies: CookieController,
    guest_id: str,
    secure: bool,
) -> None:
    with st.form("account_login_form"):
        email = st.text_input("Email address", key="account_login_email")
        password = st.text_input(
            "Password", type="password", key="account_login_password"
        )
        transfer = st.checkbox(
            "Transfer this browser's guest Agent history to my account",
            value=True,
            key="account_login_transfer_history",
        )
        submitted = st.form_submit_button("Log in", use_container_width=True)
    if submitted:
        try:
            token, user = service.login(email, password)
            _complete_sign_in(service, cookies, token, user, guest_id, secure, transfer)
        except AccountError as error:
            st.error(str(error))


def _show_registration(
    service: AccountService,
    cookies: CookieController,
    guest_id: str,
    secure: bool,
) -> None:
    pending_email = st.session_state.get("registration_pending_email")
    if not pending_email:
        if service.email_configuration_error:
            st.info(
                "Email verification is required. "
                + service.email_configuration_error
            )
        with st.form("account_registration_form"):
            full_name = st.text_input("Full name", key="account_register_name")
            email = st.text_input("Email address", key="account_register_email")
            password = st.text_input(
                "Password", type="password", key="account_register_password"
            )
            confirm = st.text_input(
                "Confirm password", type="password", key="account_register_confirm"
            )
            submitted = st.form_submit_button(
                "Send verification code", use_container_width=True
            )
        if submitted:
            if password != confirm:
                st.error("The passwords do not match.")
                return
            try:
                service.start_registration(full_name, email, password)
                st.session_state["registration_pending_email"] = email.strip()
                st.session_state["_clear_account_sensitive_fields"] = True
                st.rerun()
            except AccountError as error:
                st.error(str(error))
        st.caption(
            "Use at least 12 characters with three of these: lowercase, uppercase, "
            "number, and symbol. Passwords are stored only as Argon2 hashes."
        )
        return

    st.info(f"Enter the six-digit verification code sent to {pending_email}.")
    with st.form("account_registration_verify_form"):
        code = st.text_input("Email verification code", max_chars=6)
        transfer = st.checkbox(
            "Transfer this browser's guest Agent history to my new account",
            value=True,
            key="account_register_transfer_history",
        )
        submitted = st.form_submit_button("Verify email and create account")
    verify_col, resend_col = st.columns(2)
    with verify_col:
        if submitted:
            try:
                token, user = service.complete_registration(pending_email, code)
                st.session_state.pop("registration_pending_email", None)
                _complete_sign_in(
                    service, cookies, token, user, guest_id, secure, transfer
                )
            except AccountError as error:
                st.error(str(error))
    with resend_col:
        if st.button("Resend code", key="account_register_resend"):
            try:
                service.resend_challenge(pending_email, "register")
                st.success("A new verification code was sent.")
            except AccountError as error:
                st.error(str(error))
    if st.button("Use a different email", key="account_register_change_email"):
        st.session_state.pop("registration_pending_email", None)
        st.rerun()


def _show_password_reset(service: AccountService) -> None:
    pending_email = st.session_state.get("password_reset_pending_email")
    if not pending_email:
        with st.form("password_reset_request_form"):
            email = st.text_input("Account email address", key="account_reset_email")
            submitted = st.form_submit_button("Send password reset code")
        if submitted:
            try:
                service.start_password_reset(email)
                st.session_state["password_reset_pending_email"] = email.strip()
                st.session_state["account_flash"] = (
                    "If an account exists for that address, a reset code has been emailed."
                )
                st.rerun()
            except AccountError as error:
                st.error(str(error))
        return

    if service.email_configuration_error:
        st.info("Password reset requires email delivery. " + service.email_configuration_error)
    st.info(f"Enter the reset code sent to {pending_email}.")
    with st.form("password_reset_complete_form"):
        code = st.text_input("Password reset code", max_chars=6)
        password = st.text_input(
            "New password", type="password", key="account_reset_password"
        )
        confirm = st.text_input(
            "Confirm new password", type="password", key="account_reset_confirm"
        )
        submitted = st.form_submit_button("Reset password")
    if submitted:
        if password != confirm:
            st.error("The passwords do not match.")
            return
        try:
            service.complete_password_reset(pending_email, code, password)
            st.session_state.pop("password_reset_pending_email", None)
            st.session_state["_clear_account_sensitive_fields"] = True
            st.session_state["account_flash"] = (
                "Password reset complete. Log in using your new password."
            )
            st.rerun()
        except AccountError as error:
            st.error(str(error))
    if st.button("Resend reset code", key="account_reset_resend"):
        try:
            service.resend_challenge(pending_email, "password_reset")
            st.success("A new reset code was sent if that account exists.")
        except AccountError as error:
            st.error(str(error))


def render_settings(
    service: AccountService,
    cookies: CookieController,
    user: dict | None,
    guest_id: str,
    session_token: str | None,
    secure_cookie: bool,
    identity_ready: bool,
) -> None:
    clear_sensitive_form_state()
    st.markdown(
        '<div class="gp-hero"><h1>Settings <span class="gp-cyan">& Profile</span></h1>'
        "<p>Manage your account, appearance and personal recommendations.</p></div>",
        unsafe_allow_html=True,
    )
    flash = st.session_state.pop("account_flash", None)
    if flash:
        st.success(flash)

    personal_tab, security_tab, appearance_tab, personalization_tab = st.tabs(
        [
            "Personal Information",
            "Login and Registration / Account Security",
            "Appearance",
            "Personalization",
        ]
    )
    with personal_tab:
        if user:
            st.markdown(
                '<div class="gp-panel-title">Account profile</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f"**Name:** {html.escape(user['full_name'])}  \n"
                f"**Email:** {html.escape(user['email'])}  \n"
                "**Email status:** Verified",
                unsafe_allow_html=True,
            )
            with st.form("account_edit_name_form"):
                new_name = st.text_input(
                    "Full name", value=user["full_name"], key="account_edit_name"
                )
                submitted = st.form_submit_button("Save profile")
            if submitted:
                try:
                    service.update_name(user["user_id"], new_name)
                    st.session_state["account_flash"] = "Profile updated."
                    st.rerun()
                except AccountError as error:
                    st.error(str(error))

            pending_email = st.session_state.get("email_change_pending")
            if pending_email:
                st.info(f"Verify the new email address {pending_email}.")
                with st.form("account_email_verify_form"):
                    code = st.text_input("Email verification code", max_chars=6)
                    submitted = st.form_submit_button("Verify new email")
                if submitted:
                    try:
                        service.complete_email_change(
                            user["user_id"], pending_email, code
                        )
                        st.session_state.pop("email_change_pending", None)
                        st.session_state["account_flash"] = "Email address updated."
                        st.rerun()
                    except AccountError as error:
                        st.error(str(error))
                if st.button("Resend email change code", key="account_email_resend"):
                    try:
                        service.resend_challenge(
                            pending_email, "email_change", user["user_id"]
                        )
                        st.success("A new verification code was sent.")
                    except AccountError as error:
                        st.error(str(error))
            else:
                with st.form("account_edit_email_form"):
                    new_email = st.text_input(
                        "Change email address", key="account_new_email"
                    )
                    submitted = st.form_submit_button("Send email verification")
                if submitted:
                    try:
                        service.start_email_change(user["user_id"], new_email)
                        st.session_state["email_change_pending"] = new_email.strip()
                        st.rerun()
                    except AccountError as error:
                        st.error(str(error))

            guest_history = service.list_history(guest_id=guest_id)
            if guest_history:
                st.info(
                    f"{len(guest_history)} guest conversation(s) are available to transfer."
                )
                if st.button(
                    "Transfer guest history to this account",
                    key="account_transfer_guest_history",
                ):
                    try:
                        moved = service.transfer_guest_history(
                            guest_id, user["user_id"]
                        )
                        st.session_state["account_flash"] = (
                            f"Transferred {moved} guest conversation(s) to History."
                        )
                        st.rerun()
                    except AccountError as error:
                        st.error(str(error))
        else:
            st.info("You are using GridPulse as a guest. Registration is optional.")
            if "profile_name" not in st.session_state:
                st.session_state.profile_name = ""
            st.text_input(
                "Display name (this browser session)",
                key="profile_name",
                placeholder="Enter your name",
            )

        if "profile_location" not in st.session_state:
            st.session_state.profile_location = "Bengaluru, Karnataka"
        if "profile_role" not in st.session_state:
            st.session_state.profile_role = "Student"
        location_options = [
            "Bengaluru, Karnataka", "Mysuru, Karnataka", "Mangaluru, Karnataka",
            "Hubballi, Karnataka", "New Delhi, Delhi", "Mumbai, Maharashtra",
            "Pune, Maharashtra", "Nagpur, Maharashtra", "Chennai, Tamil Nadu",
            "Coimbatore, Tamil Nadu", "Hyderabad, Telangana", "Warangal, Telangana",
            "Kolkata, West Bengal", "Siliguri, West Bengal", "Bhubaneswar, Odisha",
            "Cuttack, Odisha", "Puri, Odisha", "Ahmedabad, Gujarat", "Surat, Gujarat",
            "Jaipur, Rajasthan", "Jodhpur, Rajasthan", "Lucknow, Uttar Pradesh",
            "Varanasi, Uttar Pradesh", "Patna, Bihar", "Ranchi, Jharkhand",
            "Raipur, Chhattisgarh", "Bhopal, Madhya Pradesh", "Indore, Madhya Pradesh",
            "Kochi, Kerala", "Thiruvananthapuram, Kerala", "Guwahati, Assam",
            "Shillong, Meghalaya", "Imphal, Manipur", "Aizawl, Mizoram",
            "Kohima, Nagaland", "Agartala, Tripura", "Itanagar, Arunachal Pradesh",
            "Gangtok, Sikkim", "Chandigarh", "Srinagar, Jammu and Kashmir",
            "Leh, Ladakh", "Port Blair, Andaman and Nicobar Islands",
            "Kavaratti, Lakshadweep", "Daman, Dadra and Nagar Haveli and Daman and Diu",
            "Panaji, Goa", "Amritsar, Punjab", "Ludhiana, Punjab",
            "Dehradun, Uttarakhand", "Shimla, Himachal Pradesh", "Gurugram, Haryana",
            "Puducherry",
        ]
        if st.session_state.profile_location not in location_options:
            st.session_state.profile_location = "Bengaluru, Karnataka"
        st.selectbox(
            "Location · City / State",
            location_options,
            key="profile_location",
            help="Type to search or scroll through locations.",
        )
        st.selectbox(
            "Profile type",
            ["Student", "Household user", "Business user", "Researcher", "Other"],
            key="profile_role",
        )
        st.caption(
            "Location and profile type personalize this browser session; account name "
            "and email are stored in the account database."
        )

    with security_tab:
        if not identity_ready:
            st.warning(
                "Browser cookie storage is unavailable. Enable cookies and reload "
                "before registering, logging in or using persistent Agent history."
            )
        elif user:
            st.markdown(f"Signed in as **{html.escape(user['email'])}**.")
            with st.form("account_change_password_form"):
                current_password = st.text_input(
                    "Current password",
                    type="password",
                    key="account_change_current_password",
                )
                new_password = st.text_input(
                    "New password",
                    type="password",
                    key="account_change_new_password",
                )
                confirm_password = st.text_input(
                    "Confirm new password",
                    type="password",
                    key="account_change_confirm_password",
                )
                submitted = st.form_submit_button("Change password")
            if submitted:
                if new_password != confirm_password:
                    st.error("The passwords do not match.")
                else:
                    try:
                        service.change_password(
                            user["user_id"],
                            current_password,
                            new_password,
                            session_token,
                        )
                        st.session_state["_clear_account_sensitive_fields"] = True
                        st.session_state["account_flash"] = "Password changed."
                        st.rerun()
                    except AccountError as error:
                        st.error(str(error))
            if st.button("Log out", key="account_logout"):
                service.revoke_session(session_token)
                if cookies.get(AUTH_COOKIE_NAME):
                    cookies.remove(
                        AUTH_COOKIE_NAME,
                        secure=secure_cookie,
                        same_site="strict",
                    )
                st.session_state["account_flash"] = "You have been logged out."
                st.rerun()
        else:
            login_tab, registration_tab, reset_tab = st.tabs(
                ["Log in", "Register", "Forgot password"]
            )
            with login_tab:
                _show_login(service, cookies, guest_id, secure_cookie)
            with registration_tab:
                _show_registration(service, cookies, guest_id, secure_cookie)
            with reset_tab:
                _show_password_reset(service)

    with appearance_tab:
        if "ui_theme" not in st.session_state:
            st.session_state.ui_theme = "Dark"
        if "ui_brightness" not in st.session_state:
            st.session_state.ui_brightness = 100
        st.radio("Display mode", ["Dark", "Light"], horizontal=True, key="ui_theme")
        st.slider(
            "Brightness", min_value=70, max_value=120, step=5, key="ui_brightness"
        )
        if st.session_state.ui_theme == "Light":
            st.caption("Light mode uses the app-wide high-contrast pastel-blue theme.")
        else:
            st.markdown(
                "<style>.stApp{filter:brightness("
                + str(st.session_state.ui_brightness / 100)
                + ")}</style>",
                unsafe_allow_html=True,
            )
        st.caption("The existing dark navy, cyan and electric-blue theme remains the default.")

    with personalization_tab:
        if "profile_interests" not in st.session_state:
            st.session_state.profile_interests = [
                "Electricity demand", "Generation trends"
            ]
        st.multiselect(
            "Topics you want to see more often",
            [
                "Electricity demand", "Peak demand", "Energy shortages",
                "Power generation", "Renewable energy", "Power stations",
                "Weather context", "Energy conservation",
            ],
            key="profile_interests",
        )
        st.selectbox(
            "Recommendation style",
            [
                "Balanced", "More analytical detail",
                "Simple explanations", "Action-oriented tips",
            ],
            key="recommendation_style",
        )
        st.caption(
            "Your language selector remains in the app header. These choices do not "
            "alter official data or model outputs."
        )


def render_history(
    service: AccountService,
    user: dict | None,
    guest_id: str,
    identity_ready: bool,
) -> None:
    st.markdown(
        '<div class="gp-hero"><h1>Conversation <span class="gp-cyan">History</span></h1>'
        "<p>Review and reopen completed GridPulse Agent conversations.</p></div>",
        unsafe_allow_html=True,
    )
    if not identity_ready:
        st.warning(
            "Browser cookie storage is unavailable. Enable cookies and reload to "
            "access this browser's saved history."
        )
        return
    if user:
        history = service.list_history(user_id=user["user_id"])
        owner_kwargs = {"user_id": user["user_id"]}
    else:
        history = service.list_history(guest_id=guest_id)
        owner_kwargs = {"guest_id": guest_id}
        st.info(
            "Guest history is saved for this browser. You can transfer it to an "
            "account after registering or logging in."
        )

    if not history:
        st.info("No completed Agent conversations are saved yet.")
        return

    for item in history:
        timestamp = item["created_at"].astimezone(timezone.utc).strftime(
            "%d %b %Y, %H:%M UTC"
        )
        title = item["question"].replace("\n", " ")[:90]
        with st.expander(f"{timestamp} · {title}"):
            st.markdown("**You asked**")
            st.markdown(html.escape(item["question"]), unsafe_allow_html=True)
            st.markdown("**GridPulse response**")
            st.markdown(
                html.escape(item["answer"]).replace("\n", "  \n"),
                unsafe_allow_html=True,
            )
            if st.button(
                "Reopen in GridPulse Agent",
                key=f"history_reopen_{item['interaction_id']}",
            ):
                st.session_state["agent_question"] = item["question"]
                st.session_state["agent_response"] = item["response"]
                st.session_state["agent_response_question"] = item["question"]
                st.session_state["_pending_navigation"] = "GridPulse Agent"
                st.rerun()

    if not user:
        st.caption("Sign in from Settings to transfer these conversations to an account.")
    if st.checkbox(
        "I understand this permanently deletes the conversations shown here.",
        key=f"history_clear_confirm_{user['user_id'] if user else guest_id}",
    ):
        if st.button("Clear conversation history", type="secondary"):
            removed = service.clear_history(**owner_kwargs)
            st.session_state["history_flash"] = (
                f"Deleted {removed} conversation(s) from this history."
            )
            st.rerun()
