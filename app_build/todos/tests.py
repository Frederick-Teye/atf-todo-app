import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from .models import TodoItem, TodoList, User as CustomUser

User = get_user_model()


class AuthAndSessionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="alice",
            password="StrongPassword123!",
        )
        self.todo_list = TodoList.objects.create(owner=self.user, name="Work")
        self.item = TodoItem.objects.create(
            todo_list=self.todo_list,
            title="Write tests",
            position=0,
        )

    def test_custom_user_model_is_configured(self):
        self.assertEqual(settings.AUTH_USER_MODEL, "todos.User")
        self.assertIs(get_user_model(), CustomUser)
        self.assertIsInstance(self.user, CustomUser)

    def test_unauthenticated_html_routes_redirect_to_login(self):
        for url in [
            reverse("list_index"),
            reverse("list_detail", args=[self.todo_list.pk]),
            reverse("list_delete", args=[self.todo_list.pk]),
        ]:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("login"), response["Location"])

    def test_unauthenticated_reorder_returns_explicit_401_json(self):
        reorder_url = reverse("list_reorder", args=[self.todo_list.pk])
        # Without Accept: application/json
        response = self.client.post(
            reorder_url,
            data=json.dumps({"ordered_ids": [self.item.pk]}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertEqual(response.json(), {"error": "Authentication required."})

        # With Accept: application/json
        response_json = self.client.post(
            reorder_url,
            data=json.dumps({"ordered_ids": [self.item.pk]}),
            content_type="application/json",
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(response_json.status_code, 401)
        self.assertEqual(response_json.json(), {"error": "Authentication required."})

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

        # Session persists across subsequent requests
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


class AntiIdorIsolationTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="alice", password="StrongPassword123!"
        )
        self.bob = User.objects.create_user(
            username="bob", password="StrongPassword123!"
        )
        self.alice_list = TodoList.objects.create(owner=self.alice, name="Alice Secret")
        self.alice_item = TodoItem.objects.create(
            todo_list=self.alice_list,
            title="Alice Task",
            position=0,
        )
        self.bob_list = TodoList.objects.create(owner=self.bob, name="Bob Public")
        self.bob_item = TodoItem.objects.create(
            todo_list=self.bob_list,
            title="Bob Task",
            position=0,
        )

    def test_dashboard_shows_only_owned_lists(self):
        self.client.force_login(self.bob)
        response = self.client.get(reverse("list_index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Bob Public")
        self.assertNotContains(response, "Alice Secret")

    def test_cross_user_access_returns_404_everywhere(self):
        self.client.force_login(self.bob)

        self.assertEqual(
            self.client.get(reverse("list_detail", args=[self.alice_list.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("list_edit", args=[self.alice_list.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("list_edit", args=[self.alice_list.pk]), {"name": "Hacked"}
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse("list_delete", args=[self.alice_list.pk])).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("list_delete", args=[self.alice_list.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("item_create", args=[self.alice_list.pk]),
                {"title": "Injected"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("item_toggle", args=[self.alice_list.pk, self.alice_item.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("item_edit", args=[self.alice_list.pk, self.alice_item.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("item_edit", args=[self.alice_list.pk, self.alice_item.pk]),
                {"title": "Tampered"},
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("item_delete", args=[self.alice_list.pk, self.alice_item.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("list_reorder", args=[self.alice_list.pk]),
                data=json.dumps({"ordered_ids": [self.alice_item.pk]}),
                content_type="application/json",
            ).status_code,
            404,
        )

        # Verify Alice's list and item remain completely intact
        self.alice_list.refresh_from_db()
        self.alice_item.refresh_from_db()
        self.assertEqual(self.alice_list.name, "Alice Secret")
        self.assertEqual(self.alice_item.title, "Alice Task")
        self.assertFalse(self.alice_item.is_done)

    def test_cross_list_item_access_for_same_owner_returns_404(self):
        self.client.force_login(self.alice)
        second_list = TodoList.objects.create(owner=self.alice, name="Alice Second")
        second_item = TodoItem.objects.create(
            todo_list=second_list, title="Second Item", position=0
        )

        # Accessing second_item under alice_list URL must 404
        self.assertEqual(
            self.client.post(
                reverse("item_toggle", args=[self.alice_list.pk, second_item.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("item_delete", args=[self.alice_list.pk, second_item.pk])
            ).status_code,
            404,
        )


class ListAndItemCrudTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="carol", password="StrongPassword123!"
        )
        self.client.force_login(self.user)

    def test_create_rename_and_reject_blank_list(self):
        blank_resp = self.client.post(reverse("list_create"), {"name": "   "})
        self.assertEqual(blank_resp.status_code, 400)
        self.assertEqual(TodoList.objects.count(), 0)

        create_resp = self.client.post(reverse("list_create"), {"name": "  Groceries  "})
        todo_list = TodoList.objects.get()
        self.assertEqual(todo_list.name, "Groceries")
        self.assertEqual(todo_list.owner, self.user)
        self.assertRedirects(create_resp, reverse("list_detail", args=[todo_list.pk]))

        rename_resp = self.client.post(
            reverse("list_edit", args=[todo_list.pk]), {"name": "Weekly Groceries"}
        )
        self.assertRedirects(rename_resp, reverse("list_detail", args=[todo_list.pk]))
        todo_list.refresh_from_db()
        self.assertEqual(todo_list.name, "Weekly Groceries")

    def test_list_delete_requires_explicit_post_confirmation(self):
        todo_list = TodoList.objects.create(owner=self.user, name="Temporary")
        TodoItem.objects.create(todo_list=todo_list, title="Item 1", position=0)

        # GET renders confirmation page and does NOT delete
        get_resp = self.client.get(reverse("list_delete", args=[todo_list.pk]))
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, "Confirm list deletion")
        self.assertContains(get_resp, 'method="post"', html=False)
        self.assertTrue(TodoList.objects.filter(pk=todo_list.pk).exists())

        # List detail and index expose Bootstrap modal backed by POST form
        detail_resp = self.client.get(reverse("list_detail", args=[todo_list.pk]))
        self.assertContains(detail_resp, 'id="deleteListModal"')
        self.assertContains(
            detail_resp, f'action="{reverse("list_delete", args=[todo_list.pk])}"'
        )

        # POST executes deletion and cascades items
        post_resp = self.client.post(reverse("list_delete", args=[todo_list.pk]))
        self.assertRedirects(post_resp, reverse("list_index"))
        self.assertFalse(TodoList.objects.filter(pk=todo_list.pk).exists())
        self.assertEqual(TodoItem.objects.count(), 0)

    def test_item_crud_open_counts_and_toggle_preserves_position(self):
        todo_list = TodoList.objects.create(owner=self.user, name="Sprint")
        self.client.post(reverse("item_create", args=[todo_list.pk]), {"title": "First"})
        self.client.post(reverse("item_create", args=[todo_list.pk]), {"title": "Second"})
        self.client.post(reverse("item_create", args=[todo_list.pk]), {"title": "Third"})

        items = list(todo_list.items.all())
        self.assertEqual([i.title for i in items], ["First", "Second", "Third"])
        self.assertEqual([i.position for i in items], [0, 1, 2])
        self.assertTrue(all(not i.is_done for i in items))

        # Blank item title rejected
        blank_item = self.client.post(
            reverse("item_create", args=[todo_list.pk]), {"title": "   "}
        )
        self.assertEqual(blank_item.status_code, 400)

        # Dashboard and detail show 3 open
        self.assertContains(self.client.get(reverse("list_index")), "3 open")
        self.assertContains(
            self.client.get(reverse("list_detail", args=[todo_list.pk])), "3 open"
        )

        # Toggle middle item via JSON fetch; position must remain 1
        middle = items[1]
        toggle_resp = self.client.post(
            reverse("item_toggle", args=[todo_list.pk, middle.pk]),
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(toggle_resp.status_code, 200)
        self.assertEqual(
            toggle_resp.json(),
            {"id": middle.pk, "is_done": True, "open_count": 2, "total_count": 3},
        )
        middle.refresh_from_db()
        self.assertTrue(middle.is_done)
        self.assertEqual(middle.position, 1)

        # Edit item title leaves position and is_done untouched
        edit_resp = self.client.post(
            reverse("item_edit", args=[todo_list.pk, middle.pk]),
            {"title": "Second (updated)"},
        )
        self.assertRedirects(edit_resp, reverse("list_detail", args=[todo_list.pk]))
        middle.refresh_from_db()
        self.assertEqual(middle.title, "Second (updated)")
        self.assertTrue(middle.is_done)
        self.assertEqual(middle.position, 1)

        # Delete item requires POST
        self.assertEqual(
            self.client.get(
                reverse("item_delete", args=[todo_list.pk, items[2].pk])
            ).status_code,
            405,
        )
        del_resp = self.client.post(
            reverse("item_delete", args=[todo_list.pk, items[2].pk])
        )
        self.assertRedirects(del_resp, reverse("list_detail", args=[todo_list.pk]))
        self.assertContains(
            self.client.get(reverse("list_detail", args=[todo_list.pk])), "1 open"
        )


class DragAndDropReorderTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="dana", password="StrongPassword123!"
        )
        self.other_user = User.objects.create_user(
            username="evan", password="StrongPassword123!"
        )
        self.todo_list = TodoList.objects.create(owner=self.user, name="Priorities")
        self.other_list = TodoList.objects.create(owner=self.user, name="Other List")
        self.evan_list = TodoList.objects.create(owner=self.other_user, name="Evan List")

        self.item_a = TodoItem.objects.create(
            todo_list=self.todo_list, title="A", position=0, is_done=False
        )
        self.item_b = TodoItem.objects.create(
            todo_list=self.todo_list, title="B", position=1, is_done=True
        )
        self.item_c = TodoItem.objects.create(
            todo_list=self.todo_list, title="C", position=2, is_done=False
        )
        self.other_item = TodoItem.objects.create(
            todo_list=self.other_list, title="Other", position=0, is_done=False
        )
        self.evan_item = TodoItem.objects.create(
            todo_list=self.evan_list, title="Evan", position=0, is_done=False
        )

        self.reorder_url = reverse("list_reorder", args=[self.todo_list.pk])
        self.client.force_login(self.user)

    def test_reorder_persists_position_only_and_never_mutates_is_done(self):
        new_order = [self.item_c.pk, self.item_a.pk, self.item_b.pk]
        response = self.client.post(
            self.reorder_url,
            data=json.dumps({"ordered_ids": new_order}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "status": "ok",
                "ordered_ids": new_order,
                "open_count": 2,
                "total_count": 3,
            },
        )

        # Verify DB positions and strict preservation of is_done
        reloaded = list(self.todo_list.items.all())
        self.assertEqual([i.pk for i in reloaded], new_order)
        self.assertEqual([i.position for i in reloaded], [0, 1, 2])
        self.assertEqual(
            [(i.title, i.is_done) for i in reloaded],
            [("C", False), ("A", False), ("B", True)],
        )

        # Survives fresh GET reload of list_detail
        detail_resp = self.client.get(reverse("list_detail", args=[self.todo_list.pk]))
        self.assertEqual(
            [i.pk for i in detail_resp.context["items"]],
            new_order,
        )

    def test_reorder_rejects_invalid_duplicate_missing_and_cross_list_ids(self):
        bad_payloads = [
            # Invalid JSON
            "not-json",
            # Missing ordered_ids key
            json.dumps({"ids": [self.item_a.pk, self.item_b.pk, self.item_c.pk]}),
            # Boolean masquerading as int
            json.dumps({"ordered_ids": [True, self.item_b.pk, self.item_c.pk]}),
            # String ID
            json.dumps({"ordered_ids": [str(self.item_a.pk), self.item_b.pk, self.item_c.pk]}),
            # Duplicate IDs
            json.dumps({"ordered_ids": [self.item_a.pk, self.item_a.pk, self.item_c.pk]}),
            # Missing ID (partial list)
            json.dumps({"ordered_ids": [self.item_a.pk, self.item_b.pk]}),
            # Cross-list ID belonging to same user
            json.dumps({"ordered_ids": [self.item_a.pk, self.item_b.pk, self.other_item.pk]}),
            # Cross-user ID
            json.dumps({"ordered_ids": [self.item_a.pk, self.item_b.pk, self.evan_item.pk]}),
        ]

        for body in bad_payloads:
            resp = self.client.post(
                self.reorder_url,
                data=body,
                content_type="application/json",
            )
            self.assertEqual(resp.status_code, 400, f"Expected 400 for payload: {body}")

        # Existing order remains untouched
        self.assertEqual(
            list(self.todo_list.items.values_list("id", flat=True)),
            [self.item_a.pk, self.item_b.pk, self.item_c.pk],
        )

    def test_reorder_rejects_get_method(self):
        response = self.client.get(self.reorder_url)
        self.assertEqual(response.status_code, 405)

    def test_reorder_enforces_csrf_token(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)

        # Missing CSRF header -> 403
        no_csrf = csrf_client.post(
            self.reorder_url,
            data=json.dumps(
                {"ordered_ids": [self.item_b.pk, self.item_a.pk, self.item_c.pk]}
            ),
            content_type="application/json",
        )
        self.assertEqual(no_csrf.status_code, 403)

        # Fetch page to acquire csrftoken cookie, then send valid X-CSRFToken -> 200
        csrf_client.get(reverse("list_detail", args=[self.todo_list.pk]))
        csrf_token = csrf_client.cookies["csrftoken"].value
        with_csrf = csrf_client.post(
            self.reorder_url,
            data=json.dumps(
                {"ordered_ids": [self.item_b.pk, self.item_a.pk, self.item_c.pk]}
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(with_csrf.status_code, 200)
        self.assertEqual(with_csrf.json()["status"], "ok")
