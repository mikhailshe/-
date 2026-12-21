from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from .models import Role, User


class AccountTests(TestCase):
    def test_email_uniqueness_and_legacy_empty_values(self):
        User.objects.create_user(username="one",email="same@example.test")
        user=User(username="two",email="SAME@example.test",role=Role.objects.get(name="buyer"))
        with self.assertRaises(ValidationError):
            user.full_clean(exclude=["password"])
        with self.assertRaises(IntegrityError),transaction.atomic():
            User.objects.create_user(username="duplicate",email="SAME@example.test")
        User.objects.create_user(username="empty1")
        User.objects.create_user(username="empty2")
        self.assertEqual(User.objects.filter(email="").count(),2)

    def test_business_admin_role_does_not_grant_admin_access(self):
        user=User.objects.create_user(username="business_admin",role=Role.objects.get_or_create(name="admin")[0])
        self.client.force_login(user)
        self.assertFalse(user.is_staff)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code,302)

    def test_limited_staff_cannot_change_users_groups_or_privileges(self):
        user=User.objects.create_user(username="staff",is_staff=True)
        user.user_permissions.set(Permission.objects.filter(content_type__app_label__in=["accounts","auth"]))
        self.client.force_login(user)
        for name,args in (("accounts_user_changelist",[]),("accounts_user_add",[]),("accounts_user_change",[user.pk]),("auth_group_changelist",[]),("auth_group_add",[])):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse("admin:"+name,args=args)).status_code,403)
        response=self.client.post(reverse("admin:accounts_user_change",args=[user.pk]),{"username":"staff","is_superuser":"on","is_staff":"on"})
        self.assertEqual(response.status_code,403)
        user.refresh_from_db()
        self.assertFalse(user.is_superuser)

    def test_superuser_can_assign_group_through_user_admin(self):
        editor=User.objects.create_superuser(username="editor")
        user=User.objects.create_user(username="member")
        group=Group.objects.create(name="Редакторы")
        self.client.force_login(editor)
        response=self.client.post(reverse("admin:accounts_user_change",args=[user.pk]),{"username":user.username,"full_name":"Учебный пользователь","first_name":"","last_name":"","email":"","phone":"","role":user.role_id,"is_active":"on","groups":[group.pk],"_save":"Сохранить"})
        self.assertEqual(response.status_code,302)
        self.assertEqual(list(user.groups.all()),[group])
        user.refresh_from_db()
        self.assertEqual(user.updated_by,editor)

    def test_user_and_permission_form_labels_are_russian(self):
        from .admin import RussianGroupForm
        from django.contrib import admin
        from django.test import RequestFactory
        editor=User.objects.create_superuser(username="editor")
        request=RequestFactory().get("/admin/")
        request.user=editor
        model_admin=admin.site._registry[User]
        form=model_admin.get_form(request,editor)()
        for name,field in form.fields.items():
            with self.subTest(field=name):
                self.assertRegex(str(field.label),r"[А-Яа-яЁё]")
        permission=Permission.objects.filter(content_type__app_label="events").first()
        self.assertRegex(form.fields["user_permissions"].label_from_instance(permission),r"^(Добавление|Изменение|Удаление|Просмотр):")
        group_form=RussianGroupForm()
        self.assertRegex(group_form.fields["permissions"].label_from_instance(permission),r"^(Добавление|Изменение|Удаление|Просмотр):")

    def test_new_admin_user_requires_email_but_legacy_edit_allows_blank(self):
        editor=User.objects.create_superuser(username="editor")
        self.client.force_login(editor)
        password="Учебный_пароль_1234_длинный"
        response=self.client.post(reverse("admin:accounts_user_add"),{"username":"without_email","usable_password":"true","password1":password,"password2":password,"_save":"Сохранить"})
        self.assertEqual(response.status_code,200)
        self.assertIn("email",response.context["adminform"].form.errors)
        self.assertFalse(User.objects.filter(username="without_email").exists())

    def test_standard_password_change_hashes_and_audits_without_secret(self):
        from events.models import AuditLog
        editor=User.objects.create_superuser(username="editor")
        user=User.objects.create_user(username="member",password="old_test_password")
        self.client.force_login(editor)
        password="New_Учебный_пароль_82749234"
        response=self.client.post(reverse("admin:auth_user_password_change",args=[user.pk]),{"usable_password":"true","password1":password,"password2":password})
        self.assertEqual(response.status_code,302)
        user.refresh_from_db()
        self.assertTrue(user.check_password(password))
        self.assertEqual(user.updated_by,editor)
        entry=AuditLog.objects.get(object_type="accounts.user",object_id=str(user.pk),action="update")
        self.assertEqual(entry.actor,editor)
        self.assertNotIn(password,str(entry.__dict__))
        response=self.client.get(reverse("admin:auth_user_password_change",args=[user.pk]))
        self.assertNotContains(response,"If disabled")
        for field in response.context["form"].fields.values():
            self.assertRegex(str(field.label),r"[А-Яа-яЁё]")
