from dataclasses import dataclass
from datetime import datetime

from django.db.models import F
from django.db.models.fields.tuple_lookups import Tuple, TupleGreaterThan, TupleLessThan
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.pagination import Cursor, CursorPagination


@dataclass(frozen=True)
class Ordering:
    """A ?ordering= value: how the page is sorted and how ties are broken."""

    sort: str  # e.g. "due_date", or "-created_at" for descending
    tie_break: str  # "id" in the sort's direction: equal values still have one order

    @property
    def name(self):
        """As given in ?ordering= and stored in the cursor."""
        return self.sort

    @property
    def field(self):
        return self.sort.lstrip("-")


DEFAULT_ORDERING = Ordering(sort="-created_at", tie_break="-id")
ORDERINGS = {
    ordering.name: ordering
    for ordering in (DEFAULT_ORDERING, Ordering(sort="due_date", tie_break="id"))
}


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
    ordering = (DEFAULT_ORDERING.sort, DEFAULT_ORDERING.tie_break)
    invalid_cursor_message = "Invalid cursor: follow the `next`/`previous` links as given."

    def get_ordering(self, request, queryset, view):
        # DRF's contract: the order_by fields. paginate_queryset needs the whole
        # Ordering and asks _requested_ordering directly.
        ordering = self._requested_ordering(request)
        return ordering.sort, ordering.tie_break

    def decode_cursor(self, request):
        # DRF answers 404 to an unreadable cursor; it's a bad parameter like any other.
        try:
            return super().decode_cursor(request)
        except NotFound as error:
            raise ValidationError({"cursor": self.invalid_cursor_message}) from error

    def paginate_queryset(self, queryset, request, view=None):
        # Per-request state, set here as DRF does (self.cursor, self.page…).
        self.request = request
        self.base_url = request.build_absolute_uri()
        self.requested_ordering = self._requested_ordering(request)
        self.cursor = self.decode_cursor(request)
        sort, tie_break = self.requested_ordering.sort, self.requested_ordering.tie_break
        backwards = self.cursor is not None and self.cursor.reverse
        # Walking back a descending order (or forward an ascending one) means
        # rows greater than the cursor.
        ascending = sort.startswith("-") == backwards
        if backwards:
            sort, tie_break = _flip(sort), _flip(tie_break)

        queryset = queryset.order_by(sort, tie_break)
        if self.cursor is not None:
            after = TupleGreaterThan if ascending else TupleLessThan
            boundary = self._parse_position(self.cursor.position)
            field = self.requested_ordering.field
            queryset = queryset.filter(after(Tuple(F(field), F("id")), boundary))

        rows = list(queryset[: self.page_size + 1])
        more = len(rows) > self.page_size
        self.page = rows[: self.page_size]
        if backwards:
            self.page.reverse()
            self.has_next, self.has_previous = True, more
        else:
            self.has_next, self.has_previous = more, self.cursor is not None
        self.display_page_controls = self.has_next or self.has_previous
        return self.page

    def get_next_link(self):
        if not (self.has_next and self.page):
            return None
        return self.encode_cursor(Cursor(0, False, self._position(self.page[-1])))

    def get_previous_link(self):
        if not (self.has_previous and self.page):
            return None
        return self.encode_cursor(Cursor(0, True, self._position(self.page[0])))

    def _requested_ordering(self, request):
        name = request.query_params.get("ordering", DEFAULT_ORDERING.name)
        if name not in ORDERINGS:
            raise ValidationError({"ordering": f"Use one of: {', '.join(ORDERINGS)}."})
        return ORDERINGS[name]

    def _position(self, work_order):
        # The ordering travels in the cursor too: a position on created_at means
        # nothing under ?ordering=due_date.
        value = getattr(work_order, self.requested_ordering.field).isoformat()
        return f"{self.requested_ordering.name}|{value}|{work_order.pk}"

    def _parse_position(self, position):
        try:
            ordering_name, value, pk = position.split("|")
            boundary = datetime.fromisoformat(value), int(pk)
        except (AttributeError, ValueError) as error:
            raise ValidationError({"cursor": self.invalid_cursor_message}) from error
        if ordering_name != self.requested_ordering.name:
            raise ValidationError({"cursor": "This cursor belongs to another ordering."})
        return boundary


def _flip(field):
    return field[1:] if field.startswith("-") else f"-{field}"
