from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import User as CustomUser

User = get_user_model()

TEST_OAUTH_PROVIDERS = {
    "google": {
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"access_type": "online"},
        "OAUTH_PKCE_ENABLED": True,
        "APP": {
            "client_id": "test-google-client-id.apps.googleusercontent.com",
            "secret": "test-google-secret",
            "key": "",
        },
    },
    "github": {
        "SCOPE": ["read:user", "user:email"],
        "APP": {
            "client_id": "test-github-client-id",
            "secret": "test-github-secret",
            "key": "",
        },
    },
}


class AccountsAuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="StrongPassword123!",
        )

    def test_custom_user_model_is_configured_in_accounts(self):
        self.assertEqual(settings.AUTH_USER_MODEL, "accounts.User")
        self.assertIs(get_user_model(), CustomUser)
        self.assertIsInstance(self.user, CustomUser)

    def test_signup_labels_username_and_persists_session(self):
        get_resp = self.client.get(reverse("signup"))
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(
            get_resp,
            '<label for="id_username" class="form-label">Username</label>',
            html=True,
        )
        self.assertEqual(get_resp.context["form"].fields["username"].label, "Username")

        post_resp = self.client.post(
            reverse("signup"),
            {
                "username": "new_user",
                "password1": "VerySecurePass456!",
                "password2": "VerySecurePass456!",
            },
        )
        self.assertRedirects(post_resp, reverse("list_index"))
        self.assertTrue(User.objects.filter(username="new_user").exists())

        dash_resp = self.client.get(reverse("list_index"))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, "new_user")

    def test_signup_with_email_rejects_duplicate_and_allows_email_login(self):
        signup_resp = self.client.post(
            reverse("signup"),
            {
                "username": "emily",
                "email": "Emily@Example.com",
                "password1": "VerySecurePass456!",
                "password2": "VerySecurePass456!",
            },
        )
        self.assertRedirects(signup_resp, reverse("list_index"))
        emily = User.objects.get(username="emily")
        self.assertEqual(emily.email, "emily@example.com")
        self.assertTrue(
            EmailAddress.objects.filter(user=emily, email="emily@example.com").exists()
        )

        # Log out and verify duplicate email is rejected on signup
        self.client.post(reverse("logout"))
        dup_resp = self.client.post(
            reverse("signup"),
            {
                "username": "emily_clone",
                "email": "EMILY@example.com",
                "password1": "VerySecurePass456!",
                "password2": "VerySecurePass456!",
            },
        )
        self.assertEqual(dup_resp.status_code, 200)
        self.assertContains(dup_resp, "An account with this email already exists.")
        self.assertFalse(User.objects.filter(username="emily_clone").exists())

        # Log back in using email address
        login_resp = self.client.post(
            reverse("login"),
            {"username": "emily@example.com", "password": "VerySecurePass456!"},
        )
        self.assertRedirects(login_resp, reverse("list_index"))

    def test_signup_rejects_duplicate_username(self):
        response = self.client.post(
            reverse("signup"),
            {
                "username": "alice",
                "password1": "VerySecurePass456!",
                "password2": "VerySecurePass456!",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "is-invalid")
        self.assertEqual(User.objects.filter(username="alice").count(), 1)

    def test_authenticated_user_redirected_from_signup(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("signup"))
        self.assertRedirects(response, reverse("list_index"))

    def test_invalid_login_shows_clear_error(self):
        response = self.client.post(
            reverse("login"),
            {"username": "alice", "password": "wrong-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "alert-danger")

    def test_logout_requires_post_and_clears_session(self):
        self.client.force_login(self.user)
        get_logout = self.client.get(reverse("logout"))
        self.assertEqual(get_logout.status_code, 405)

        post_logout = self.client.post(reverse("logout"))
        self.assertRedirects(post_logout, reverse("login"))
        self.assertEqual(self.client.get(reverse("list_index")).status_code, 302)

    def test_signup_and_logout_enforce_csrf(self):
        csrf_client = Client(enforce_csrf_checks=True)
        signup_resp = csrf_client.post(
            reverse("signup"),
            {
                "username": "csrf_user",
                "password1": "VerySecurePass456!",
                "password2": "VerySecurePass456!",
            },
        )
        self.assertEqual(signup_resp.status_code, 403)
        self.assertFalse(User.objects.filter(username="csrf_user").exists())

        csrf_client.force_login(self.user)
        logout_resp = csrf_client.post(reverse("logout"))
        self.assertEqual(logout_resp.status_code, 403)

    @override_settings(GOOGLE_OAUTH_ENABLED=False, GITHUB_OAUTH_ENABLED=False)
    def test_oauth_buttons_hidden_when_env_vars_unset(self):
        for route in [reverse("login"), reverse("signup")]:
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200)
            self.assertNotContains(resp, "Continue with Google")
            self.assertNotContains(resp, "Continue with GitHub")

    @override_settings(
        GOOGLE_OAUTH_ENABLED=True,
        GITHUB_OAUTH_ENABLED=True,
        SOCIALACCOUNT_PROVIDERS=TEST_OAUTH_PROVIDERS,
    )
    def test_oauth_buttons_render_post_forms_and_get_does_not_auto_redirect(self):
        for route in [reverse("login"), reverse("signup")]:
            resp = self.client.get(route)
            self.assertEqual(resp.status_code, 200)
            html = resp.content.decode("utf-8")
            self.assertContains(resp, "Continue with Google")
            self.assertContains(resp, "Continue with GitHub")
            self.assertContains(resp, 'class="bi bi-google"', html=False)
            self.assertContains(resp, 'class="bi bi-github"', html=False)
            self.assertContains(resp, 'action="/accounts/google/login/"', html=False)
            self.assertContains(resp, 'action="/accounts/github/login/"', html=False)
            # Social login buttons appear BELOW the local credential form
            self.assertLess(
                html.index(f'action="{route}"'),
                html.index('action="/accounts/google/login/"'),
            )

        # SOCIALACCOUNT_LOGIN_ON_GET=False prevents GET auto-redirect (Login CSRF defense)
        get_google = self.client.get("/accounts/google/login/")
        self.assertEqual(get_google.status_code, 200)
        self.assertContains(get_google, "Continue with Google")

        get_github = self.client.get("/accounts/github/login/")
        self.assertEqual(get_github.status_code, 200)
        self.assertContains(get_github, "Continue with GitHub")

    def test_connected_accounts_page_requires_auth(self):
        url = reverse("socialaccount_connections")
        unauth = self.client.get(url)
        self.assertEqual(unauth.status_code, 302)
        self.assertIn(reverse("login"), unauth["Location"])

        self.client.force_login(self.user)
        authed = self.client.get(url)
        self.assertEqual(authed.status_code, 200)
        self.assertContains(authed, "Connected Accounts")

    def test_allauth_security_defaults_are_hardened(self):
        self.assertFalse(settings.SOCIALACCOUNT_LOGIN_ON_GET)
        self.assertFalse(settings.SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT)
        self.assertFalse(settings.SOCIALACCOUNT_STORE_TOKENS)
        self.assertTrue(settings.SOCIALACCOUNT_PROVIDERS["google"]["OAUTH_PKCE_ENABLED"])
