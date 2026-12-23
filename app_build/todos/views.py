from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Max, Q
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import TodoItemForm, TodoListForm, TodoListShareForm
from .models import TodoItem, TodoList, TodoListShare


def _annotate_list_counts(queryset):
    """Annotate list querysets with SQL counts using distinct=True to prevent join inflation."""
    today = timezone.localdate()
    return queryset.annotate(
        open_count=Count("items", filter=Q(items__is_done=False), distinct=True),
        total_count=Count("items", distinct=True),
        overdue_count=Count(
            "items",
            filter=Q(items__is_done=False, items__due_date__lt=today),
            distinct=True,
        ),
        share_count=Count("shares", distinct=True),
    )


def _owned_lists_queryset(user):
    return _annotate_list_counts(TodoList.objects.filter(owner=user))


def _shared_lists_for_user(user) -> list[dict]:
    shares = list(
        TodoListShare.objects.filter(user=user)
        .select_related("todo_list", "todo_list__owner")
        .order_by("created_at", "id")
    )
    if not shares:
        return []

    list_ids = [s.todo_list_id for s in shares]
    annotated_by_id = {
        tl.pk: tl
        for tl in _annotate_list_counts(
            TodoList.objects.filter(pk__in=list_ids).select_related("owner")
        )
    }
    return [
        {
            "todo_list": annotated_by_id[s.todo_list_id],
            "permission": s.permission,
            "permission_label": s.get_permission_display(),
        }
        for s in shares
        if s.todo_list_id in annotated_by_id
    ]


def _resolve_list_access(user, pk: int) -> tuple[TodoList | None, str | None]:
    """Return (todo_list, role) for owner ('owner') or collaborator ('edit'/'view').

    Unrelated users receive (None, None) so callers return 404 without leaking existence.
    """
    todo_list = (
        _annotate_list_counts(
            TodoList.objects.select_related("owner").filter(
                Q(pk=pk) & (Q(owner=user) | Q(shares__user=user))
            )
        )
        .distinct()
        .first()
    )
    if todo_list is None:
        return None, None
    if todo_list.owner_id == user.id:
        return todo_list, "owner"

    share = TodoListShare.objects.filter(todo_list=todo_list, user=user).first()
    if share is None:
        return None, None
    return todo_list, share.permission


def _require_list_access(
    user, pk: int, *, require_owner: bool = False, require_edit: bool = False
) -> tuple[TodoList, str]:
    todo_list, role = _resolve_list_access(user, pk)
    if todo_list is None or role is None:
        raise Http404("List not found.")
    if require_owner and role != "owner":
        raise PermissionDenied("Only the list owner can perform this action.")
    if require_edit and role not in {"owner", TodoListShare.Permission.EDIT}:
        raise PermissionDenied("You have view-only access to this list.")
    return todo_list, role


def _list_counts(todo_list: TodoList) -> dict[str, int]:
    """Compute open and total item counts for an already-authorized list in SQL."""
    counts = TodoItem.objects.filter(todo_list=todo_list).aggregate(
        open_count=Count("id", filter=Q(is_done=False)),
        total_count=Count("id"),
    )
    return {
        "open_count": counts["open_count"] or 0,
        "total_count": counts["total_count"] or 0,
    }


def _wants_json(request: HttpRequest) -> bool:
    accept = request.headers.get("Accept", "")
    return (
        "application/json" in accept
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
    )


@login_required
@require_GET
def list_index(request: HttpRequest) -> HttpResponse:
    lists = _owned_lists_queryset(request.user)
    shared_lists = _shared_lists_for_user(request.user)
    form = TodoListForm()
    return render(
        request,
        "todos/list_index.html",
        {
            "lists": lists,
            "shared_lists": shared_lists,
            "form": form,
        },
    )


@login_required
@require_POST
def list_create(request: HttpRequest) -> HttpResponse:
    form = TodoListForm(request.POST)
    if form.is_valid():
        todo_list = form.save(commit=False)
        todo_list.owner = request.user
        todo_list.save()
        messages.success(request, f'Created list "{todo_list.name}".')
        return redirect("list_detail", pk=todo_list.pk)

    lists = _owned_lists_queryset(request.user)
    shared_lists = _shared_lists_for_user(request.user)
    return render(
        request,
        "todos/list_index.html",
        {
            "lists": lists,
            "shared_lists": shared_lists,
            "form": form,
        },
        status=400,
    )


@login_required
@require_GET
def list_detail(request: HttpRequest, pk: int) -> HttpResponse:
    todo_list, role = _require_list_access(request.user, pk)
    status_filter = request.GET.get("filter", "all").strip().lower()
    if status_filter not in {"all", "open", "done"}:
        status_filter = "all"

    items = TodoItem.objects.filter(todo_list=todo_list)
    if status_filter == "open":
        items = items.filter(is_done=False)
    elif status_filter == "done":
        items = items.filter(is_done=True)

    is_owner = role == "owner"
    can_edit = role in {"owner", TodoListShare.Permission.EDIT}
    done_count = max(0, todo_list.total_count - todo_list.open_count)
    item_form = TodoItemForm()
    return render(
        request,
        "todos/list_detail.html",
        {
            "todo_list": todo_list,
            "items": items,
            "item_form": item_form,
            "status_filter": status_filter,
            "done_count": done_count,
            "is_owner": is_owner,
            "can_edit": can_edit,
            "user_role": role,
            "can_reorder": status_filter == "all" and can_edit,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def list_edit(request: HttpRequest, pk: int) -> HttpResponse:
    todo_list, _ = _require_list_access(request.user, pk, require_owner=True)
    if request.method == "POST":
        form = TodoListForm(request.POST, instance=todo_list)
        if form.is_valid():
            form.save()
            messages.success(request, f'Renamed list to "{todo_list.name}".')
            return redirect("list_detail", pk=todo_list.pk)
        status_code = 400
    else:
        form = TodoListForm(instance=todo_list)
        status_code = 200

    return render(
        request,
        "todos/list_form.html",
        {
            "todo_list": todo_list,
            "form": form,
        },
        status=status_code,
    )


@login_required
@require_http_methods(["GET", "POST"])
def list_delete(request: HttpRequest, pk: int) -> HttpResponse:
    todo_list, _ = _require_list_access(request.user, pk, require_owner=True)
    if request.method == "POST":
        list_name = todo_list.name
        todo_list.delete()
        messages.success(request, f'Deleted list "{list_name}".')
        return redirect("list_index")

    return render(
        request,
        "todos/list_confirm_delete.html",
        {"todo_list": todo_list},
    )


@login_required
@require_http_methods(["GET", "POST"])
def list_share(request: HttpRequest, pk: int) -> HttpResponse:
    todo_list, _ = _require_list_access(request.user, pk, require_owner=True)
    if request.method == "POST":
        form = TodoListShareForm(request.POST, owner=request.user)
        if form.is_valid():
            target_user = form.target_user
            permission = form.cleaned_data["permission"]
            share, created = TodoListShare.objects.update_or_create(
                todo_list=todo_list,
                user=target_user,
                defaults={"permission": permission},
            )
            perm_label = share.get_permission_display().lower()
            if created:
                messages.success(
                    request,
                    f'Shared "{todo_list.name}" with {target_user.username} ({perm_label}).',
                )
            else:
                messages.success(
                    request,
                    f"Updated {target_user.username}'s access to {perm_label}.",
                )
            return redirect("list_share", pk=todo_list.pk)
        status_code = 400
    else:
        form = TodoListShareForm(owner=request.user)
        status_code = 200

    shares = todo_list.shares.select_related("user").all()
    return render(
        request,
        "todos/list_share.html",
        {
            "todo_list": todo_list,
            "form": form,
            "shares": shares,
        },
        status=status_code,
    )


@login_required
@require_POST
def list_share_revoke(request: HttpRequest, pk: int, share_pk: int) -> HttpResponse:
    todo_list, _ = _require_list_access(request.user, pk, require_owner=True)
    share = get_object_or_404(
        TodoListShare.objects.select_related("user"),
        pk=share_pk,
        todo_list=todo_list,
    )
    revoked_username = share.user.username
    share.delete()
    messages.success(request, f"Removed {revoked_username} from \"{todo_list.name}\".")
    return redirect("list_share", pk=todo_list.pk)


@login_required
@require_POST
def list_leave(request: HttpRequest, pk: int) -> HttpResponse:
    todo_list, role = _resolve_list_access(request.user, pk)
    if todo_list is None or role is None:
        raise Http404("List not found.")
    if role == "owner":
        raise PermissionDenied("List owners cannot leave their own list.")

    TodoListShare.objects.filter(todo_list=todo_list, user=request.user).delete()
    messages.info(request, f'You left "{todo_list.name}".')
    return redirect("list_index")


@login_required
@require_POST
def list_clear_completed(request: HttpRequest, pk: int) -> HttpResponse:
    todo_list, _ = _require_list_access(request.user, pk, require_edit=True)
    with transaction.atomic():
        deleted_count, _ = TodoItem.objects.filter(
            todo_list=todo_list,
            is_done=True,
        ).delete()

        remaining_items = list(
            TodoItem.objects.filter(todo_list=todo_list).only("id", "position")
        )
        for idx, item in enumerate(remaining_items):
            item.position = idx
        if remaining_items:
            TodoItem.objects.bulk_update(remaining_items, ["position"])

    if deleted_count:
        label = "task" if deleted_count == 1 else "tasks"
        messages.success(request, f"Cleared {deleted_count} completed {label}.")
    else:
        messages.info(request, "No completed tasks to clear.")
    return redirect("list_detail", pk=todo_list.pk)


@require_POST
def item_create(request: HttpRequest, list_pk: int) -> HttpResponse:
    wants_json = _wants_json(request)
    if not request.user.is_authenticated:
        if wants_json:
            return JsonResponse({"error": "Authentication required."}, status=401)
        return redirect_to_login(request.get_full_path())

    todo_list, role = _resolve_list_access(request.user, list_pk)
    if todo_list is None or role is None:
        if wants_json:
            return JsonResponse({"error": "List not found."}, status=404)
        raise Http404("List not found.")
    if role not in {"owner", TodoListShare.Permission.EDIT}:
        if wants_json:
            return JsonResponse(
                {"error": "You have view-only access to this list."}, status=403
            )
        raise PermissionDenied("You have view-only access to this list.")

    form = TodoItemForm(request.POST)
    if form.is_valid():
        with transaction.atomic():
            max_pos = TodoItem.objects.filter(todo_list=todo_list).aggregate(
                max_pos=Max("position")
            )["max_pos"]
            next_pos = 0 if max_pos is None else max_pos + 1

            item = form.save(commit=False)
            item.todo_list = todo_list
            item.is_done = False
            item.position = next_pos
            item.save()

        if wants_json:
            status_filter = (
                request.POST.get("filter") or request.GET.get("filter") or "all"
            ).strip().lower()
            if status_filter not in {"all", "open", "done"}:
                status_filter = "all"
            row_html = render_to_string(
                "todos/_item_row.html",
                {
                    "todo_list": todo_list,
                    "item": item,
                    "can_edit": True,
                    "can_reorder": status_filter == "all",
                },
                request=request,
            )
            counts = _list_counts(todo_list)
            return JsonResponse(
                {
                    "status": "ok",
                    "id": item.id,
                    "title": item.title,
                    "row_html": row_html,
                    "open_count": counts["open_count"],
                    "total_count": counts["total_count"],
                },
                status=201,
            )

        messages.success(request, f'Added task "{item.title}".')
        return redirect("list_detail", pk=todo_list.pk)

    if wants_json:
        errors = {field: list(errs) for field, errs in form.errors.items()}
        return JsonResponse(
            {
                "error": "Please fix the highlighted fields.",
                "errors": errors,
            },
            status=400,
        )

    items = TodoItem.objects.filter(todo_list=todo_list)
    done_count = max(0, todo_list.total_count - todo_list.open_count)
    return render(
        request,
        "todos/list_detail.html",
        {
            "todo_list": todo_list,
            "items": items,
            "item_form": form,
            "status_filter": "all",
            "done_count": done_count,
            "is_owner": role == "owner",
            "can_edit": True,
            "user_role": role,
            "can_reorder": True,
        },
        status=400,
    )


@require_POST
def item_toggle(request: HttpRequest, list_pk: int, item_pk: int) -> HttpResponse:
    if not request.user.is_authenticated:
        if _wants_json(request):
            return JsonResponse({"error": "Authentication required."}, status=401)
        return redirect_to_login(request.get_full_path())

    todo_list, role = _resolve_list_access(request.user, list_pk)
    if todo_list is None or role is None:
        if _wants_json(request):
            return JsonResponse({"error": "List not found."}, status=404)
        raise Http404("List not found.")
    if role not in {"owner", TodoListShare.Permission.EDIT}:
        if _wants_json(request):
            return JsonResponse(
                {"error": "You have view-only access to this list."}, status=403
            )
        raise PermissionDenied("You have view-only access to this list.")

    item = TodoItem.objects.filter(pk=item_pk, todo_list=todo_list).first()
    if item is None:
        if _wants_json(request):
            return JsonResponse({"error": "Item not found."}, status=404)
        raise Http404("Item not found.")

    item.is_done = not item.is_done
    item.save(update_fields=["is_done"])

    if _wants_json(request):
        counts = _list_counts(todo_list)
        return JsonResponse(
            {
                "id": item.id,
                "is_done": item.is_done,
                "is_overdue": item.is_overdue,
                "is_due_today": item.is_due_today,
                "open_count": counts["open_count"],
                "total_count": counts["total_count"],
            }
        )

    return redirect("list_detail", pk=list_pk)


@login_required
@require_http_methods(["GET", "POST"])
def item_edit(request: HttpRequest, list_pk: int, item_pk: int) -> HttpResponse:
    todo_list, _ = _require_list_access(request.user, list_pk, require_edit=True)
    item = get_object_or_404(TodoItem, pk=item_pk, todo_list=todo_list)
    if request.method == "POST":
        form = TodoItemForm(request.POST, instance=item)
        if form.is_valid():
            item.title = form.cleaned_data["title"]
            item.due_date = form.cleaned_data.get("due_date")
            item.save(update_fields=["title", "due_date"])
            messages.success(request, "Updated task.")
            return redirect("list_detail", pk=list_pk)
        status_code = 400
    else:
        form = TodoItemForm(instance=item)
        status_code = 200

    return render(
        request,
        "todos/item_form.html",
        {
            "todo_list": todo_list,
            "item": item,
            "form": form,
        },
        status=status_code,
    )


@require_http_methods(["POST", "DELETE"])
def item_delete(request: HttpRequest, list_pk: int, item_pk: int) -> HttpResponse:
    is_json_request = request.method == "DELETE" or _wants_json(request)
    if not request.user.is_authenticated:
        if is_json_request:
            return JsonResponse({"error": "Authentication required."}, status=401)
        return redirect_to_login(request.get_full_path())

    todo_list, role = _resolve_list_access(request.user, list_pk)
    if todo_list is None or role is None:
        if is_json_request:
            return JsonResponse({"error": "Item not found."}, status=404)
        raise Http404("Item not found.")
    if role not in {"owner", TodoListShare.Permission.EDIT}:
        if is_json_request:
            return JsonResponse(
                {"error": "You have view-only access to this list."}, status=403
            )
        raise PermissionDenied("You have view-only access to this list.")

    item = TodoItem.objects.filter(pk=item_pk, todo_list=todo_list).first()
    if item is None:
        if is_json_request:
            return JsonResponse({"error": "Item not found."}, status=404)
        raise Http404("Item not found.")

    title = item.title
    item.delete()

    if is_json_request:
        counts = _list_counts(todo_list)
        return JsonResponse(
            {
                "deleted_id": item_pk,
                "open_count": counts["open_count"],
                "total_count": counts["total_count"],
            }
        )

    messages.success(request, f'Deleted task "{title}".')
    return redirect("list_detail", pk=list_pk)


@require_POST
def list_reorder(request: HttpRequest, pk: int) -> JsonResponse:
    """Persist drag-and-drop priority ordering (`position` only; never `is_done`)."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required."}, status=401)

    todo_list, role = _resolve_list_access(request.user, pk)
    if todo_list is None or role is None:
        return JsonResponse({"error": "List not found."}, status=404)
    if role not in {"owner", TodoListShare.Permission.EDIT}:
        return JsonResponse(
            {"error": "You have view-only access to this list."}, status=403
        )

    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid JSON payload."}, status=400)

    if not isinstance(payload, dict) or not isinstance(payload.get("ordered_ids"), list):
        return JsonResponse(
            {"error": 'Payload must be JSON containing an "ordered_ids" list.'},
            status=400,
        )

    ordered_ids = payload["ordered_ids"]
    if any(not isinstance(item_id, int) or isinstance(item_id, bool) for item_id in ordered_ids):
        return JsonResponse(
            {"error": "All ordered_ids entries must be integers."},
            status=400,
        )

    if len(ordered_ids) != len(set(ordered_ids)):
        return JsonResponse(
            {"error": "Duplicate item IDs are not allowed."},
            status=400,
        )

    with transaction.atomic():
        existing_items = list(
            TodoItem.objects.filter(todo_list=todo_list).only("id", "position")
        )
        items_by_id = {item.id: item for item in existing_items}

        if set(ordered_ids) != set(items_by_id.keys()):
            return JsonResponse(
                {"error": "Item IDs must match all items in this list exactly."},
                status=400,
            )

        items_to_update: list[TodoItem] = []
        for new_position, item_id in enumerate(ordered_ids):
            item = items_by_id[item_id]
            item.position = new_position
            items_to_update.append(item)

        if items_to_update:
            TodoItem.objects.bulk_update(items_to_update, ["position"])

    counts = _list_counts(todo_list)
    return JsonResponse(
        {
            "status": "ok",
            "ordered_ids": ordered_ids,
            "open_count": counts["open_count"],
            "total_count": counts["total_count"],
        }
    )
