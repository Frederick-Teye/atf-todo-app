import datetime
import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from config.sanitizers import sanitize_plain_text

from .models import TodoItem, TodoList, TodoListShare

User = get_user_model()


class TodoAuthGateTests(TestCase):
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

    def test_unauthenticated_item_toggle_returns_401_json_and_redirects_html(self):
        toggle_url = reverse("item_toggle", args=[self.todo_list.pk, self.item.pk])

        json_resp = self.client.post(toggle_url, HTTP_ACCEPT="application/json")
        self.assertEqual(json_resp.status_code, 401)
        self.assertEqual(json_resp.json(), {"error": "Authentication required."})

        html_resp = self.client.post(toggle_url)
        self.assertEqual(html_resp.status_code, 302)
        self.assertIn(reverse("login"), html_resp["Location"])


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
            {
                "id": middle.pk,
                "is_done": True,
                "is_overdue": False,
                "is_due_today": False,
                "open_count": 2,
                "total_count": 3,
            },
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

    def test_list_detail_renders_clean_draggable_rows_without_move_buttons(self):
        response = self.client.get(reverse("list_detail", args=[self.todo_list.pk]))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")

        self.assertIn(
            f'data-reorder-url="{reverse("list_reorder", args=[self.todo_list.pk])}"',
            html,
        )
        self.assertIn(f'data-item-id="{self.item_a.pk}"', html)
        self.assertNotIn("move-item-up-btn", html)
        self.assertNotIn("move-item-down-btn", html)
        self.assertNotIn('draggable="true"', html)


class InputSanitizationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="frank", password="StrongPassword123!"
        )
        self.client.force_login(self.user)

    def test_plain_text_preserves_special_chars_without_double_escaping(self):
        self.client.post(reverse("list_create"), {"name": "R&D < $500"})
        todo_list = TodoList.objects.get(owner=self.user)
        self.assertEqual(todo_list.name, "R&D < $500")

        self.client.post(
            reverse("item_create", args=[todo_list.pk]),
            {"title": 'Buy milk & eggs "today" > 2L'},
        )
        item = TodoItem.objects.get(todo_list=todo_list)
        self.assertEqual(item.title, 'Buy milk & eggs "today" > 2L')

        # Rendered HTML escapes once (no double-escaping like &amp;amp;)
        detail_resp = self.client.get(reverse("list_detail", args=[todo_list.pk]))
        self.assertContains(detail_resp, "R&amp;D &lt; $500", html=False)
        self.assertNotContains(detail_resp, "&amp;amp;")

    def test_strips_html_scripts_comments_and_entity_encoded_payloads(self):
        self.client.post(
            reverse("list_create"),
            {"name": "<script>alert(1)</script>Work List"},
        )
        todo_list = TodoList.objects.get(owner=self.user)
        self.assertEqual(todo_list.name, "Work List")

        self.client.post(
            reverse("list_edit", args=[todo_list.pk]),
            {"name": "<!-- hidden --><b>Renamed</b> List"},
        )
        todo_list.refresh_from_db()
        self.assertEqual(todo_list.name, "Renamed List")

        self.client.post(
            reverse("item_create", args=[todo_list.pk]),
            {"title": "<b>Urgent</b> <img src=x onerror=alert(1)> call Bob"},
        )
        item = TodoItem.objects.get(todo_list=todo_list)
        self.assertEqual(item.title, "Urgent call Bob")

        self.client.post(
            reverse("item_edit", args=[todo_list.pk, item.pk]),
            {"title": "&lt;script&gt;alert(1)&lt;/script&gt;Clean title"},
        )
        item.refresh_from_db()
        self.assertEqual(item.title, "Clean title")

    def test_rejects_html_only_payloads_with_400(self):
        bad_list = self.client.post(
            reverse("list_create"), {"name": "<script>alert(1)</script>"}
        )
        self.assertEqual(bad_list.status_code, 400)
        self.assertEqual(TodoList.objects.count(), 0)

        todo_list = TodoList.objects.create(owner=self.user, name="Valid")
        bad_item = self.client.post(
            reverse("item_create", args=[todo_list.pk]),
            {"title": "<img src=x onerror=alert(1)>"},
        )
        self.assertEqual(bad_item.status_code, 400)
        self.assertEqual(TodoItem.objects.count(), 0)

    def test_normalizes_control_characters_and_rejects_null_bytes(self):
        todo_list = TodoList.objects.create(owner=self.user, name="Notes")

        # Django's ProhibitNullCharactersValidator rejects raw null bytes with 400
        null_resp = self.client.post(
            reverse("item_create", args=[todo_list.pk]),
            {"title": "Line 1\x00Line 2"},
        )
        self.assertEqual(null_resp.status_code, 400)
        self.assertEqual(TodoItem.objects.count(), 0)

        # Direct sanitizer call also strips null bytes + control chars
        self.assertEqual(sanitize_plain_text("Line 1\x00\n\tLine 2"), "Line 1 Line 2")

        # Non-null control characters / newlines / tabs normalize cleanly via form
        ctrl_resp = self.client.post(
            reverse("item_create", args=[todo_list.pk]),
            {"title": "Line 1\n\t\x07Line 2"},
        )
        self.assertRedirects(ctrl_resp, reverse("list_detail", args=[todo_list.pk]))
        item = TodoItem.objects.get(todo_list=todo_list)
        self.assertEqual(item.title, "Line 1 Line 2")


class HttpDeleteMethodTests(TestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="grace", password="StrongPassword123!"
        )
        self.bob = User.objects.create_user(
            username="heidi", password="StrongPassword123!"
        )
        self.alice_list = TodoList.objects.create(owner=self.alice, name="Alice List")
        self.alice_other_list = TodoList.objects.create(
            owner=self.alice, name="Alice Other"
        )
        self.item_1 = TodoItem.objects.create(
            todo_list=self.alice_list, title="Open task", position=0, is_done=False
        )
        self.item_2 = TodoItem.objects.create(
            todo_list=self.alice_list, title="Done task", position=1, is_done=True
        )
        self.other_item = TodoItem.objects.create(
            todo_list=self.alice_other_list, title="Other", position=0, is_done=False
        )

    def test_item_delete_accepts_http_delete_with_csrf_and_returns_json(self):
        url = reverse("item_delete", args=[self.alice_list.pk, self.item_1.pk])
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.alice)

        # Missing CSRF token -> 403
        no_csrf = csrf_client.delete(url)
        self.assertEqual(no_csrf.status_code, 403)
        self.assertTrue(TodoItem.objects.filter(pk=self.item_1.pk).exists())

        # Valid CSRF header -> 200 JSON with updated counts
        csrf_client.get(reverse("list_detail", args=[self.alice_list.pk]))
        csrf_token = csrf_client.cookies["csrftoken"].value
        resp = csrf_client.delete(
            url,
            HTTP_X_CSRFTOKEN=csrf_token,
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            resp.json(),
            {"deleted_id": self.item_1.pk, "open_count": 0, "total_count": 1},
        )
        self.assertFalse(TodoItem.objects.filter(pk=self.item_1.pk).exists())

    def test_unauthenticated_item_delete_returns_401_json_for_delete_and_redirects_for_post(
        self,
    ):
        url = reverse("item_delete", args=[self.alice_list.pk, self.item_1.pk])

        del_resp = self.client.delete(url)
        self.assertEqual(del_resp.status_code, 401)
        self.assertEqual(del_resp.json(), {"error": "Authentication required."})

        post_resp = self.client.post(url)
        self.assertEqual(post_resp.status_code, 302)
        self.assertIn(reverse("login"), post_resp["Location"])
        self.assertTrue(TodoItem.objects.filter(pk=self.item_1.pk).exists())

    def test_cross_user_and_cross_list_item_delete_returns_404_json(self):
        # Cross-user DELETE -> 404 JSON
        self.client.force_login(self.bob)
        cross_user = self.client.delete(
            reverse("item_delete", args=[self.alice_list.pk, self.item_1.pk])
        )
        self.assertEqual(cross_user.status_code, 404)
        self.assertEqual(cross_user.json(), {"error": "Item not found."})
        self.assertTrue(TodoItem.objects.filter(pk=self.item_1.pk).exists())

        # Same-user cross-list DELETE -> 404 JSON
        self.client.force_login(self.alice)
        cross_list = self.client.delete(
            reverse("item_delete", args=[self.alice_list.pk, self.other_item.pk])
        )
        self.assertEqual(cross_list.status_code, 404)
        self.assertEqual(cross_list.json(), {"error": "Item not found."})
        self.assertTrue(TodoItem.objects.filter(pk=self.other_item.pk).exists())

    def test_list_delete_rejects_http_delete_and_requires_post(self):
        self.client.force_login(self.alice)
        resp = self.client.delete(reverse("list_delete", args=[self.alice_list.pk]))
        self.assertEqual(resp.status_code, 405)
        self.assertTrue(TodoList.objects.filter(pk=self.alice_list.pk).exists())


class DueDateTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="ivan", password="StrongPassword123!"
        )
        self.todo_list = TodoList.objects.create(owner=self.user, name="Deadlines")
        self.client.force_login(self.user)

    def test_create_and_edit_item_with_due_date_and_overdue_highlighting(self):
        two_days_ago = timezone.localdate() - datetime.timedelta(days=2)
        yesterday = timezone.localdate() - datetime.timedelta(days=1)
        today = timezone.localdate()
        tomorrow = timezone.localdate() + datetime.timedelta(days=1)

        # Past due date rejected on new item creation
        past_resp = self.client.post(
            reverse("item_create", args=[self.todo_list.pk]),
            {"title": "Past task", "due_date": yesterday.isoformat()},
        )
        self.assertEqual(past_resp.status_code, 400)
        self.assertContains(past_resp, "Due date cannot be in the past.", status_code=400)
        self.assertEqual(TodoItem.objects.count(), 0)

        # Creating a task due today succeeds
        today_resp = self.client.post(
            reverse("item_create", args=[self.todo_list.pk]),
            {"title": "Today task", "due_date": today.isoformat()},
        )
        self.assertRedirects(today_resp, reverse("list_detail", args=[self.todo_list.pk]))

        # Simulate an already-overdue task created earlier
        item = TodoItem.objects.create(
            todo_list=self.todo_list,
            title="File taxes",
            position=1,
            due_date=yesterday,
        )
        self.assertTrue(item.is_overdue)

        # Overdue row and badge appear on list detail and dashboard
        detail = self.client.get(reverse("list_detail", args=[self.todo_list.pk]))
        self.assertContains(detail, "todo-item-overdue")
        self.assertContains(detail, "Overdue")
        self.assertContains(self.client.get(reverse("list_index")), "1 overdue")

        # Editing the title of an already-overdue item while keeping its date succeeds
        title_edit = self.client.post(
            reverse("item_edit", args=[self.todo_list.pk, item.pk]),
            {"title": "File 2026 taxes", "due_date": yesterday.isoformat()},
        )
        self.assertRedirects(title_edit, reverse("list_detail", args=[self.todo_list.pk]))
        item.refresh_from_db()
        self.assertEqual(item.title, "File 2026 taxes")
        self.assertEqual(item.due_date, yesterday)

        # Editing an existing item allows changing due_date to a past date
        past_edit = self.client.post(
            reverse("item_edit", args=[self.todo_list.pk, item.pk]),
            {"title": "File 2026 taxes", "due_date": two_days_ago.isoformat()},
        )
        self.assertRedirects(past_edit, reverse("list_detail", args=[self.todo_list.pk]))
        item.refresh_from_db()
        self.assertEqual(item.due_date, two_days_ago)
        self.assertTrue(item.is_overdue)

        # Toggling to done clears overdue flag and overdue highlight
        toggle_resp = self.client.post(
            reverse("item_toggle", args=[self.todo_list.pk, item.pk]),
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(toggle_resp.status_code, 200)
        self.assertFalse(toggle_resp.json()["is_overdue"])
        item.refresh_from_db()
        self.assertFalse(item.is_overdue)

        # Updating due_date to tomorrow via item_edit preserves position and is_done
        edit_resp = self.client.post(
            reverse("item_edit", args=[self.todo_list.pk, item.pk]),
            {"title": "File 2026 taxes", "due_date": tomorrow.isoformat()},
        )
        self.assertRedirects(edit_resp, reverse("list_detail", args=[self.todo_list.pk]))
        item.refresh_from_db()
        self.assertEqual(item.due_date, tomorrow)
        self.assertTrue(item.is_done)

    def test_invalid_due_date_rejected_with_400(self):
        resp = self.client.post(
            reverse("item_create", args=[self.todo_list.pk]),
            {"title": "Bad date task", "due_date": "not-a-date"},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(TodoItem.objects.count(), 0)


class FilterAndClearCompletedTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="judy", password="StrongPassword123!"
        )
        self.other = User.objects.create_user(
            username="mallory", password="StrongPassword123!"
        )
        self.todo_list = TodoList.objects.create(owner=self.user, name="Filter List")
        self.open_1 = TodoItem.objects.create(
            todo_list=self.todo_list, title="Open 1", position=0, is_done=False
        )
        self.done_1 = TodoItem.objects.create(
            todo_list=self.todo_list, title="Done 1", position=1, is_done=True
        )
        self.open_2 = TodoItem.objects.create(
            todo_list=self.todo_list, title="Open 2", position=2, is_done=False
        )
        self.client.force_login(self.user)

    def test_filter_all_open_done_and_disable_reorder_when_filtered(self):
        url = reverse("list_detail", args=[self.todo_list.pk])

        all_resp = self.client.get(f"{url}?filter=all")
        self.assertEqual([i.pk for i in all_resp.context["items"]], [self.open_1.pk, self.done_1.pk, self.open_2.pk])
        self.assertContains(all_resp, 'data-reorder-enabled="true"')

        open_resp = self.client.get(f"{url}?filter=open")
        self.assertEqual([i.pk for i in open_resp.context["items"]], [self.open_1.pk, self.open_2.pk])
        self.assertContains(open_resp, 'data-reorder-enabled="false"')

        done_resp = self.client.get(f"{url}?filter=done")
        self.assertEqual([i.pk for i in done_resp.context["items"]], [self.done_1.pk])
        self.assertContains(done_resp, 'data-reorder-enabled="false"')

        # Unknown filter falls back safely to all
        unknown_resp = self.client.get(f"{url}?filter=bogus")
        self.assertEqual(unknown_resp.context["status_filter"], "all")
        self.assertEqual(len(unknown_resp.context["items"]), 3)

    def test_clear_completed_requires_post_and_compacts_remaining_positions(self):
        clear_url = reverse("list_clear_completed", args=[self.todo_list.pk])

        # GET rejected with 405
        self.assertEqual(self.client.get(clear_url).status_code, 405)

        # Unrelated user gets 404
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(clear_url).status_code, 404)
        self.assertTrue(TodoItem.objects.filter(pk=self.done_1.pk).exists())

        # Owner POST deletes only completed items and compacts remaining positions
        self.client.force_login(self.user)
        resp = self.client.post(clear_url)
        self.assertRedirects(resp, reverse("list_detail", args=[self.todo_list.pk]))
        self.assertFalse(TodoItem.objects.filter(pk=self.done_1.pk).exists())
        remaining = list(self.todo_list.items.all())
        self.assertEqual([(i.pk, i.position) for i in remaining], [(self.open_1.pk, 0), (self.open_2.pk, 1)])


class ListSharingTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="owner_user", password="StrongPassword123!"
        )
        self.editor = User.objects.create_user(
            username="editor_user", password="StrongPassword123!"
        )
        self.viewer = User.objects.create_user(
            username="viewer_user", password="StrongPassword123!"
        )
        self.outsider = User.objects.create_user(
            username="outsider_user", password="StrongPassword123!"
        )
        self.todo_list = TodoList.objects.create(owner=self.owner, name="Team Board")
        self.item_1 = TodoItem.objects.create(
            todo_list=self.todo_list, title="Task 1", position=0, is_done=False
        )
        self.item_2 = TodoItem.objects.create(
            todo_list=self.todo_list, title="Task 2", position=1, is_done=True
        )

    def test_owner_can_share_update_and_revoke_and_counts_do_not_inflate(self):
        self.client.force_login(self.owner)
        share_url = reverse("list_share", args=[self.todo_list.pk])

        # Reject self-share and unknown username
        self.assertEqual(
            self.client.post(
                share_url, {"username": "owner_user", "permission": "edit"}
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                share_url, {"username": "nobody_here", "permission": "edit"}
            ).status_code,
            400,
        )

        # Share with two collaborators (editor + viewer)
        resp1 = self.client.post(
            share_url, {"username": "editor_user", "permission": "edit"}
        )
        self.assertRedirects(resp1, share_url)
        resp2 = self.client.post(
            share_url, {"username": "viewer_user", "permission": "view"}
        )
        self.assertRedirects(resp2, share_url)

        # SQL counts remain exact (not multiplied by 2 shares)
        dash = self.client.get(reverse("list_index"))
        self.assertContains(dash, "1 open")
        self.assertContains(dash, "Shared (2)")
        detail = self.client.get(reverse("list_detail", args=[self.todo_list.pk]))
        self.assertEqual(detail.context["todo_list"].open_count, 1)
        self.assertEqual(detail.context["todo_list"].total_count, 2)

        # Revoke viewer share
        viewer_share = TodoListShare.objects.get(
            todo_list=self.todo_list, user=self.viewer
        )
        revoke_resp = self.client.post(
            reverse("list_share_revoke", args=[self.todo_list.pk, viewer_share.pk])
        )
        self.assertRedirects(revoke_resp, share_url)
        self.assertFalse(TodoListShare.objects.filter(pk=viewer_share.pk).exists())

        # Revoked viewer immediately gets 404
        self.client.force_login(self.viewer)
        self.assertEqual(
            self.client.get(
                reverse("list_detail", args=[self.todo_list.pk])
            ).status_code,
            404,
        )

    def test_editor_permissions_vs_owner_only_actions(self):
        TodoListShare.objects.create(
            todo_list=self.todo_list,
            user=self.editor,
            permission=TodoListShare.Permission.EDIT,
        )
        self.client.force_login(self.editor)

        # Visible under Shared With Me
        dash = self.client.get(reverse("list_index"))
        self.assertContains(dash, "Shared With Me")
        self.assertContains(dash, "Team Board")

        # Can view, add, toggle, edit, reorder, and clear completed
        self.assertEqual(
            self.client.get(
                reverse("list_detail", args=[self.todo_list.pk])
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                reverse("item_create", args=[self.todo_list.pk]),
                {"title": "Editor task"},
            ).status_code,
            302,
        )
        new_item = TodoItem.objects.get(title="Editor task")
        self.assertEqual(
            self.client.post(
                reverse("list_reorder", args=[self.todo_list.pk]),
                data=json.dumps(
                    {"ordered_ids": [new_item.pk, self.item_1.pk, self.item_2.pk]}
                ),
                content_type="application/json",
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                reverse("item_toggle", args=[self.todo_list.pk, self.item_1.pk]),
                HTTP_ACCEPT="application/json",
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                reverse("list_clear_completed", args=[self.todo_list.pk])
            ).status_code,
            302,
        )

        # Owner-only endpoints return 403 for editor
        self.assertEqual(
            self.client.post(
                reverse("list_edit", args=[self.todo_list.pk]), {"name": "Hijacked"}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("list_delete", args=[self.todo_list.pk])
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                reverse("list_share", args=[self.todo_list.pk])
            ).status_code,
            403,
        )

        # Editor can leave the shared list
        leave_resp = self.client.post(reverse("list_leave", args=[self.todo_list.pk]))
        self.assertRedirects(leave_resp, reverse("list_index"))
        self.assertEqual(
            self.client.get(
                reverse("list_detail", args=[self.todo_list.pk])
            ).status_code,
            404,
        )

    def test_viewer_is_read_only_and_outsider_gets_404_everywhere(self):
        TodoListShare.objects.create(
            todo_list=self.todo_list,
            user=self.viewer,
            permission=TodoListShare.Permission.VIEW,
        )

        # Viewer can read, but gets 403 on all mutations
        self.client.force_login(self.viewer)
        detail = self.client.get(reverse("list_detail", args=[self.todo_list.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, 'data-reorder-enabled="false"')

        self.assertEqual(
            self.client.post(
                reverse("item_create", args=[self.todo_list.pk]), {"title": "Nope"}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("item_toggle", args=[self.todo_list.pk, self.item_1.pk]),
                HTTP_ACCEPT="application/json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.delete(
                reverse("item_delete", args=[self.todo_list.pk, self.item_1.pk])
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("list_reorder", args=[self.todo_list.pk]),
                data=json.dumps({"ordered_ids": [self.item_2.pk, self.item_1.pk]}),
                content_type="application/json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("list_clear_completed", args=[self.todo_list.pk])
            ).status_code,
            403,
        )

        # Outsider still gets 404 everywhere (zero existence leakage)
        self.client.force_login(self.outsider)
        self.assertEqual(
            self.client.get(
                reverse("list_detail", args=[self.todo_list.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(
                reverse("list_share", args=[self.todo_list.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.post(
                reverse("list_leave", args=[self.todo_list.pk])
            ).status_code,
            404,
        )
        self.assertEqual(
            self.client.delete(
                reverse("item_delete", args=[self.todo_list.pk, self.item_1.pk])
            ).status_code,
            404,
        )


class AccessibilityAndThemeTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="a11y_user", password="StrongPassword123!"
        )
        self.todo_list = TodoList.objects.create(owner=self.user, name="Accessible List")
        self.item = TodoItem.objects.create(
            todo_list=self.todo_list, title="Keyboard task", position=0
        )
        self.client.force_login(self.user)

    def test_dark_mode_and_skip_link_landmarks_present(self):
        dash = self.client.get(reverse("list_index"))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, 'data-bs-theme="light"')
        self.assertContains(dash, 'id="theme-toggle"')
        self.assertContains(dash, 'id="theme-toggle-icon"')
        self.assertContains(dash, 'class="theme-icon-light"')
        self.assertContains(dash, 'class="theme-icon-dark"')
        self.assertContains(dash, "&#127769;")
        self.assertContains(dash, "&#9728;&#65039;")
        self.assertContains(dash, 'aria-label="Switch to dark mode"')
        self.assertNotContains(dash, ">Dark mode<")
        self.assertContains(dash, "bootstrap-icons")
        self.assertContains(
            dash,
            'integrity="sha384-XGjxtQfXaH2tnPFa9x+ruJTuLE3Aa6LhHSWRr1XeTyhezb4abCG4ccI5AkVDxqC+"',
            html=False,
        )
        self.assertContains(dash, "pulsenote-theme")
        self.assertContains(dash, "todos/ui.js")
        self.assertContains(dash, 'data-loading-text="Creating..."')
        self.assertContains(dash, "todos/theme.js")
        self.assertContains(dash, 'href="#main-content"')
        self.assertContains(dash, 'id="main-content"')
        self.assertContains(dash, 'aria-label="Main navigation"')
        self.assertNotContains(dash, "bg-white")
        self.assertNotContains(dash, "link-dark")

    def test_ajax_item_create_returns_201_row_html_and_structured_errors(self):
        create_url = reverse("item_create", args=[self.todo_list.pk])
        tomorrow = (timezone.localdate() + datetime.timedelta(days=1)).isoformat()
        yesterday = (timezone.localdate() - datetime.timedelta(days=1)).isoformat()

        # Valid JSON POST returns 201 with server-rendered <li> partial and counts
        resp = self.client.post(
            create_url,
            {"title": "<b>No-reload</b> task & test", "due_date": tomorrow, "filter": "all"},
            HTTP_ACCEPT="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(resp.status_code, 201)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["title"], "No-reload task & test")
        self.assertEqual(data["open_count"], 2)
        self.assertEqual(data["total_count"], 2)
        self.assertIn(f'data-item-id="{data["id"]}"', data["row_html"])
        self.assertIn("No-reload task &amp; test", data["row_html"])

        # Filter=open returns 201 with non-draggable row (no drag-handle / tabindex)
        open_resp = self.client.post(
            create_url,
            {"title": "Filtered task", "filter": "open"},
            HTTP_ACCEPT="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(open_resp.status_code, 201)
        open_data = open_resp.json()
        self.assertEqual(open_data["open_count"], 3)
        self.assertEqual(open_data["total_count"], 3)
        self.assertNotIn("drag-handle", open_data["row_html"])
        self.assertNotIn('tabindex="0"', open_data["row_html"])

        # Validation errors (blank title + past due_date) return 400 structured JSON
        bad_resp = self.client.post(
            create_url,
            {"title": "   ", "due_date": yesterday},
            HTTP_ACCEPT="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(bad_resp.status_code, 400)
        bad_data = bad_resp.json()
        self.assertIn("title", bad_data["errors"])
        self.assertIn("due_date", bad_data["errors"])

        # CSRF enforcement on JSON item_create
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        csrf_resp = csrf_client.post(
            create_url,
            {"title": "No CSRF"},
            HTTP_ACCEPT="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(csrf_resp.status_code, 403)

        # View-only collaborator receives 403 JSON; unrelated outsider receives 404 JSON
        viewer = User.objects.create_user(username="ajax_viewer", password="Password123!")
        outsider = User.objects.create_user(username="ajax_outsider", password="Password123!")
        TodoListShare.objects.create(
            todo_list=self.todo_list,
            user=viewer,
            permission=TodoListShare.Permission.VIEW,
        )

        self.client.force_login(viewer)
        viewer_resp = self.client.post(
            create_url,
            {"title": "Viewer blocked"},
            HTTP_ACCEPT="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(viewer_resp.status_code, 403)
        self.assertEqual(
            viewer_resp.json(),
            {"error": "You have view-only access to this list."},
        )

        self.client.force_login(outsider)
        outsider_resp = self.client.post(
            create_url,
            {"title": "Outsider blocked"},
            HTTP_ACCEPT="application/json",
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(outsider_resp.status_code, 404)
        self.assertEqual(outsider_resp.json(), {"error": "List not found."})

        # Unauthenticated JSON request returns 401 JSON
        self.client.logout()
        unauth_resp = self.client.post(
            create_url,
            {"title": "Blocked"},
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(unauth_resp.status_code, 401)
        self.assertEqual(unauth_resp.json(), {"error": "Authentication required."})

    def test_keyboard_reordering_attributes_and_live_regions_present(self):
        detail = self.client.get(reverse("list_detail", args=[self.todo_list.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, 'id="reorder-hint"')
        self.assertContains(detail, "data-mobile-hint=")
        self.assertContains(detail, "Space + Arrow keys")
        self.assertContains(detail, "Alt + Arrow keys")
        self.assertContains(detail, 'id="empty-list-title"')
        self.assertContains(detail, 'id="empty-list-body"')
        self.assertContains(detail, 'id="delete-modal-item-count"')
        self.assertContains(detail, 'data-can-edit="true"')
        self.assertContains(detail, 'data-total-count="1"')
        self.assertContains(detail, 'tabindex="0"')
        self.assertContains(detail, 'aria-describedby="reorder-keyboard-hint"')
        self.assertContains(detail, 'id="reorder-keyboard-hint"')
        self.assertContains(detail, 'role="status"')
        self.assertContains(detail, 'aria-live="polite"')
        self.assertContains(detail, 'role="alert"')
        self.assertNotContains(detail, "move-item-up-btn")
        self.assertNotContains(detail, "move-item-down-btn")

        # Filtered view omits data-mobile-hint so initReorderHint preserves the filter notice
        filtered = self.client.get(f"{reverse('list_detail', args=[self.todo_list.pk])}?filter=open")
        self.assertEqual(filtered.status_code, 200)
        self.assertNotContains(filtered, "data-mobile-hint=")
        self.assertContains(filtered, "Switch to <strong>All</strong> to drag and reorder tasks.")
