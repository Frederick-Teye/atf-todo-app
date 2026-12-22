from __future__ import annotations

import json

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.db import transaction
from django.db.models import Count, Max, Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import LoginForm, SignUpForm, TodoItemForm, TodoListForm
from .models import TodoItem, TodoList


def _user_lists_queryset(user):
    """Return lists owned by `user` annotated with SQL open and total item counts."""
    return TodoList.objects.filter(owner=user).annotate(
        open_count=Count("items", filter=Q(items__is_done=False)),
        total_count=Count("items"),
    )


def _list_counts(todo_list: TodoList, user) -> dict[str, int]:
    """Compute open and total item counts for an owned list in SQL."""
    counts = TodoItem.objects.filter(
        todo_list=todo_list,
        todo_list__owner=user,
    ).aggregate(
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


class CustomLoginView(LoginView):
    template_name = "registration/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class CustomLogoutView(LogoutView):
    def post(self, request: HttpRequest, *args, **kwargs) -> HttpResponse:
        messages.info(request, "You have been logged out.")
        return super().post(request, *args, **kwargs)


@require_http_methods(["GET", "POST"])
def signup_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("list_index")

    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f"Welcome, {user.username}! Your account is ready.")
            return redirect("list_index")
    else:
        form = SignUpForm()

    return render(request, "registration/signup.html", {"form": form})


@login_required
@require_GET
def list_index(request: HttpRequest) -> HttpResponse:
    lists = _user_lists_queryset(request.user)
    form = TodoListForm()
    return render(
        request,
        "todos/list_index.html",
        {
            "lists": lists,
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

    lists = _user_lists_queryset(request.user)
    return render(
        request,
        "todos/list_index.html",
        {
            "lists": lists,
            "form": form,
        },
        status=400,
    )


@login_required
@require_GET
def list_detail(request: HttpRequest, pk: int) -> HttpResponse:
    todo_list = get_object_or_404(_user_lists_queryset(request.user), pk=pk)
    items = TodoItem.objects.filter(
        todo_list=todo_list,
        todo_list__owner=request.user,
    )
    item_form = TodoItemForm()
    return render(
        request,
        "todos/list_detail.html",
        {
            "todo_list": todo_list,
            "items": items,
            "item_form": item_form,
        },
    )


@login_required
@require_http_methods(["GET", "POST"])
def list_edit(request: HttpRequest, pk: int) -> HttpResponse:
    todo_list = get_object_or_404(TodoList, pk=pk, owner=request.user)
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
    todo_list = get_object_or_404(_user_lists_queryset(request.user), pk=pk)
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
@require_POST
def item_create(request: HttpRequest, list_pk: int) -> HttpResponse:
    todo_list = get_object_or_404(_user_lists_queryset(request.user), pk=list_pk)
    form = TodoItemForm(request.POST)
    if form.is_valid():
        with transaction.atomic():
            max_pos = TodoItem.objects.filter(
                todo_list=todo_list,
                todo_list__owner=request.user,
            ).aggregate(max_pos=Max("position"))["max_pos"]
            next_pos = 0 if max_pos is None else max_pos + 1

            item = form.save(commit=False)
            item.todo_list = todo_list
            item.is_done = False
            item.position = next_pos
            item.save()

        messages.success(request, f'Added task "{item.title}".')
        return redirect("list_detail", pk=todo_list.pk)

    items = TodoItem.objects.filter(
        todo_list=todo_list,
        todo_list__owner=request.user,
    )
    return render(
        request,
        "todos/list_detail.html",
        {
            "todo_list": todo_list,
            "items": items,
            "item_form": form,
        },
        status=400,
    )


@login_required
@require_POST
def item_toggle(request: HttpRequest, list_pk: int, item_pk: int) -> HttpResponse:
    item = get_object_or_404(
        TodoItem,
        pk=item_pk,
        todo_list_id=list_pk,
        todo_list__owner=request.user,
    )
    item.is_done = not item.is_done
    item.save(update_fields=["is_done"])

    if _wants_json(request):
        counts = _list_counts(item.todo_list, request.user)
        return JsonResponse(
            {
                "id": item.id,
                "is_done": item.is_done,
                "open_count": counts["open_count"],
                "total_count": counts["total_count"],
            }
        )

    return redirect("list_detail", pk=list_pk)


@login_required
@require_http_methods(["GET", "POST"])
def item_edit(request: HttpRequest, list_pk: int, item_pk: int) -> HttpResponse:
    item = get_object_or_404(
        TodoItem,
        pk=item_pk,
        todo_list_id=list_pk,
        todo_list__owner=request.user,
    )
    if request.method == "POST":
        form = TodoItemForm(request.POST, instance=item)
        if form.is_valid():
            item.title = form.cleaned_data["title"]
            item.save(update_fields=["title"])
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
            "todo_list": item.todo_list,
            "item": item,
            "form": form,
        },
        status=status_code,
    )


@login_required
@require_POST
def item_delete(request: HttpRequest, list_pk: int, item_pk: int) -> HttpResponse:
    item = get_object_or_404(
        TodoItem,
        pk=item_pk,
        todo_list_id=list_pk,
        todo_list__owner=request.user,
    )
    todo_list = item.todo_list
    title = item.title
    item.delete()

    if _wants_json(request):
        counts = _list_counts(todo_list, request.user)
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

    todo_list = TodoList.objects.filter(pk=pk, owner=request.user).first()
    if todo_list is None:
        return JsonResponse({"error": "List not found."}, status=404)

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
            TodoItem.objects.filter(
                todo_list=todo_list,
                todo_list__owner=request.user,
            ).only("id", "position")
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

    counts = _list_counts(todo_list, request.user)
    return JsonResponse(
        {
            "status": "ok",
            "ordered_ids": ordered_ids,
            "open_count": counts["open_count"],
            "total_count": counts["total_count"],
        }
    )
