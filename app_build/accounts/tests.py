from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import User as CustomUser

User = get_user_model()


class AccountsAuthTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="alice",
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
