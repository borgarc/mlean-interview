from datetime import datetime

from django.db.models import F
from django.db.models.fields.tuple_lookups import Tuple, TupleGreaterThan, TupleLessThan
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import Cursor, CursorPagination


class WorkOrderCursorPagination(CursorPagination):
    """Keyset pagination over (sort field, id).

    DRF's stock CursorPagination positions on the sort field alone and skips ties
    with an OFFSET capped at 1,000: past that, a run of equal due dates loops on
    the same page forever. Here the cursor holds the boundary row's (value, id) and
    a page is `WHERE (value, id) > (cursor) ORDER BY value, id LIMIT n`: no OFFSET,
    so with a (facility, value, id) index (#32) every page costs the same.

    Reuses DRF's cursor encoding (`?cursor=`) and response shape (next/previous/
    results, no count); replaces how a page is cut. Both sort fields are non-null
    datetimes, which is what the cursor position stores.
    """

    page_size = 50
    default_ordering = "-created_at"
    orderings = {default_ordering: ("-created_at", "-id"), "due_date": ("due_date", "id")}
    ordering = orderings[default_ordering]
    invalid_cursor_message = "Invalid cursor: follow the `next`/`previous` links as given."

    def get_ordering(self, request, queryset, view):
        """The ?ordering= name and its (sort field, tie-break) pair."""
        name = request.query_params.get("ordering", self.default_ordering)
        if name not in self.orderings:
            raise ValidationError({"ordering": f"Use one of: {', '.join(self.orderings)}."})
        return name, self.orderings[name]

    def decode_cursor(self, request):
        # DRF answers 404 to an unreadable cursor; it's a bad parameter like any other.
        try:
            return super().decode_cursor(request)
        except NotFound as error:
            raise ValidationError({"cursor": self.invalid_cursor_message}) from error

    def paginate_queryset(self, queryset, request, view=None):
        self.request = request
        self.base_url = request.build_absolute_uri()
        ordering_name, (sort, tie_break) = self.get_ordering(request, queryset, view)
        self.cursor = self.decode_cursor(request)
        sort_field = sort.lstrip("-")
        backwards = self.cursor is not None and self.cursor.reverse
        # Walking back a descending order (or forward an ascending one) means
        # rows greater than the cursor.
        ascending = sort.startswith("-") == backwards
        if backwards:
            sort, tie_break = _flip(sort), _flip(tie_break)

        queryset = queryset.order_by(sort, tie_break)
        if self.cursor is not None:
            after = TupleGreaterThan if ascending else TupleLessThan
            boundary = _parse_position(self.cursor.position, ordering_name)
            queryset = queryset.filter(after(Tuple(F(sort_field), F("id")), boundary))

        rows = list(queryset[: self.page_size + 1])
        more = len(rows) > self.page_size
        self.page = rows[: self.page_size]
        if backwards:
            self.page.reverse()
            self.has_next, self.has_previous = True, more
        else:
            self.has_next, self.has_previous = more, self.cursor is not None
        self.display_page_controls = self.has_next or self.has_previous
        # The links' cursors, worked out now while the ordering is at hand.
        self.next_position = (
            _position(self.page[-1], ordering_name, sort_field) if self.page else None
        )
        self.previous_position = (
            _position(self.page[0], ordering_name, sort_field) if self.page else None
        )
        return self.page

    def get_next_link(self):
        if not (self.has_next and self.page):
            return None
        return self.encode_cursor(Cursor(0, False, self.next_position))

    def get_previous_link(self):
        if not (self.has_previous and self.page):
            return None
        return self.encode_cursor(Cursor(0, True, self.previous_position))


def _position(work_order, ordering_name, sort_field):
    # The ordering travels in the cursor too: a position on created_at means
    # nothing under ?ordering=due_date.
    value = getattr(work_order, sort_field).isoformat()
    return f"{ordering_name}|{value}|{work_order.pk}"


def _parse_position(position, ordering_name):
    try:
        cursor_ordering, value, pk = position.split("|")
        boundary = datetime.fromisoformat(value), int(pk)
    except (AttributeError, ValueError) as error:
        raise ValidationError(
            {"cursor": WorkOrderCursorPagination.invalid_cursor_message}
        ) from error
    if cursor_ordering != ordering_name:
        raise ValidationError({"cursor": "This cursor belongs to another ordering."})
    return boundary


def _flip(field):
    return field[1:] if field.startswith("-") else f"-{field}"
