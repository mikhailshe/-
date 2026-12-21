"""Общие операции учёта изменений на сайте и в Django Admin."""

def write_audit(request, obj, action):
    from events.models import AuditLog
    if not isinstance(obj, AuditLog):
        AuditLog.objects.create(actor=request.user, object_type=obj._meta.label_lower, object_id=str(obj.pk), action=action, created_by=request.user, updated_by=request.user)


def save_authors(request, obj, change):
    if not change:
        obj.created_by = request.user
    obj.updated_by = request.user
    if hasattr(obj, "uploaded_by_id") and not change:
        obj.uploaded_by = request.user


def audit_action(obj, previous, change):
    if change and hasattr(obj, "status") and previous and previous.status != obj.status and obj._meta.label_lower == "events.event":
        return {"published": "publish", "sales_stopped": "sales_stop", "cancelled": "cancel"}.get(obj.status, "update")
    return "update" if change else "create"


