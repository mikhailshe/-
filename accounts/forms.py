from django.contrib.auth.forms import AdminPasswordChangeForm, AdminUserCreationForm, UserChangeForm
from .models import User


def permission_label(permission):
    verbs = {"add": "Добавление", "change": "Изменение", "delete": "Удаление", "view": "Просмотр"}
    verb = permission.codename.split("_", 1)[0]
    model = permission.content_type.model_class()
    name = str(model._meta.verbose_name) if model else permission.content_type.model
    return f"{verbs.get(verb, permission.codename)}: {name}"


class RussianUserCreationForm(AdminUserCreationForm):
    class Meta(AdminUserCreationForm.Meta):
        model = User
        fields = ("username", "email", "full_name", "role")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = True
        self.fields["usable_password"].help_text = "Разрешает вход по заданному паролю. При отключении вход по паролю недоступен."
        self.fields["role"].required = False
        from .models import Role
        self.fields["role"].initial = Role.objects.filter(name=Role.Name.BUYER).first()


class RussianUserChangeForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "user_permissions" in self.fields:
            self.fields["user_permissions"].label_from_instance = permission_label


class RussianPasswordChangeForm(AdminPasswordChangeForm):
    usable_password_help_text = 'Разрешает вход по паролю. <ul id="id_unusable_warning" class="messagelist"><li class="warning">При отключении текущий пароль будет удалён.</li></ul>'
