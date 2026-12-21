import tempfile
from io import BytesIO
from pathlib import Path
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from .models import AuditLog, Event, EventCategory, EventImage
from .uploads import validate_event_image


def photo(name="photo.png", format="PNG", size=(120, 80)):
    data = BytesIO()
    Image.new("RGB", size, "#09947d").save(data, format=format)
    return SimpleUploadedFile(name, data.getvalue(), content_type="image/" + format.lower())


class EventImageTests(TestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.addCleanup(self.media.cleanup)
        settings = override_settings(MEDIA_ROOT=self.media.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = get_user_model().objects.create_superuser(username="editor")
        self.event = Event.objects.create(title="Событие с фото", slug="photo-event", description="Описание", organizer=self.user, category=EventCategory.objects.create(name="Концерты"), status="published")
        self.client.force_login(self.user)

    def test_real_formats_upload_only_static_only_and_file_priority(self):
        for name, format in (("a.jpg", "JPEG"), ("b.png", "PNG"), ("c.webp", "WEBP")):
            image = EventImage.objects.create(event=self.event, image=photo(name, format), alt_text="Фотография")
            self.assertTrue(Path(image.image.path).exists())
            self.assertTrue(image.url.startswith("/media/event_images/"))
            self.assertNotEqual(name, Path(image.image.name).name)
        legacy = EventImage.objects.create(event=self.event, storage_key="events/img/hero-concert.webp", alt_text="Концерт")
        self.assertEqual(legacy.url, "/static/events/img/hero-concert.webp")
        legacy.image = photo()
        legacy.save()
        self.assertTrue(legacy.url.startswith("/media/"))
        self.assertEqual(legacy.storage_key, "events/img/hero-concert.webp")

    def test_first_photo_fallback_and_explicit_cover_on_both_pages(self):
        first = EventImage.objects.create(event=self.event, image=photo(), alt_text="Первое фото", sort_order=2)
        self.assertEqual(self.event.cover_image.pk, first.pk)
        for url in ("/events/", self.event.get_absolute_url()):
            self.assertContains(self.client.get(url), first.url)
        cover = EventImage.objects.create(event=self.event, image=photo("second.webp", "WEBP"), alt_text="Обложка", sort_order=9, is_cover=True)
        self.assertEqual(self.event.cover_image.pk, cover.pk)
        for url in ("/events/", self.event.get_absolute_url()):
            self.assertContains(self.client.get(url), cover.url)
        with self.assertRaises(ValidationError):
            EventImage.objects.create(event=self.event, image=photo(), alt_text="Вторая обложка", is_cover=True)

    def test_rejects_empty_fake_corrupt_wrong_extension_and_limits(self):
        with self.assertRaises(ValidationError):
            EventImage(event=self.event, alt_text="Пустое фото").full_clean()
        cases = [SimpleUploadedFile("bad.png", b"<script>bad</script>"), SimpleUploadedFile("bad.svg", b"<svg/>"), photo("wrong.jpg"), SimpleUploadedFile("broken.png", b"\x89PNG\r\n\x1a\nBAD"), SimpleUploadedFile("large.png", b"x" * (5 * 1024 * 1024 + 1)), photo("pixels.png", size=(5000, 4001))]
        for file in cases:
            with self.subTest(name=file.name), self.assertRaises(ValidationError):
                validate_event_image(file)
        self.assertEqual(EventImage.objects.count(), 0)

    def test_filename_is_generated_and_clear_preserves_old_static_asset(self):
        image = EventImage.objects.create(event=self.event, image=photo("../../danger.png"), storage_key="events/img/hero-concert.webp", alt_text="Фото")
        self.assertNotIn("danger", image.image.name)
        self.assertNotIn("..", image.image.name)
        image.image = ""
        image.save()
        self.assertEqual(image.url, "/static/events/img/hero-concert.webp")

    def test_missing_uploaded_file_falls_back_without_broken_cover(self):
        image = EventImage.objects.create(event=self.event, image=photo(), storage_key="events/img/hero-concert.webp", alt_text="Фото", is_cover=True)
        Path(image.image.path).unlink()
        self.assertEqual(image.url, "/static/events/img/hero-concert.webp")
        image.storage_key = ""
        image.image = ""
        EventImage.objects.filter(pk=image.pk).update(storage_key="", image="")
        self.assertIsNone(self.event.cover_image)

    def test_admin_standalone_upload_and_preview_authors_audit(self):
        response = self.client.post(reverse("admin:events_eventimage_add"), {"event": self.event.pk, "image": photo(), "storage_key": "", "alt_text": "Новое фото", "sort_order": 0, "_save": "Сохранить"})
        self.assertEqual(response.status_code, 302)
        image = self.event.images.get()
        self.assertEqual(image.uploaded_by, self.user)
        self.assertEqual(image.created_by, self.user)
        self.assertTrue(AuditLog.objects.filter(object_type="events.eventimage", object_id=str(image.pk), action="create").exists())
        response = self.client.get(reverse("admin:events_eventimage_change", args=[image.pk]))
        self.assertContains(response, image.url)
        self.assertContains(response, 'type="file"')
        self.assertContains(response, 'enctype="multipart/form-data"')
        self.assertContains(self.client.get("/events/"), image.url)

    def test_admin_inline_upload_and_bad_file_roll_back(self):
        payload = {"title": self.event.title, "slug": self.event.slug, "description": self.event.description, "organizer": self.user.pk, "category": self.event.category_id, "age_rating": 0, "publish_0": "2026-10-20", "publish_1": "12:00:00", "status": "published", "images-TOTAL_FORMS": 1, "images-INITIAL_FORMS": 0, "images-0-image": photo(), "images-0-storage_key": "", "images-0-alt_text": "Загрузка из формы события", "images-0-is_cover": "on", "images-0-sort_order": 0, "sessions-TOTAL_FORMS": 0, "sessions-INITIAL_FORMS": 0, "_save": "Сохранить"}
        url = reverse("admin:events_event_change", args=[self.event.pk])
        self.assertContains(self.client.get(url), 'enctype="multipart/form-data"')
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        image = self.event.images.get()
        self.assertEqual(image.updated_by, self.user)
        self.assertEqual(self.event.cover_image.pk, image.pk)
        self.assertContains(self.client.get(self.event.get_absolute_url()), image.url)
        before = EventImage.objects.count()
        response = self.client.post(reverse("admin:events_eventimage_add"), {"event": self.event.pk, "image": SimpleUploadedFile("bad.png", b"not an image"), "alt_text": "Ошибка", "sort_order": 0})
        self.assertEqual(response.status_code, 200)
        self.assertIn("image", response.context["adminform"].form.errors)
        self.assertEqual(EventImage.objects.count(), before)
        ordinary = get_user_model().objects.create_user(username="visitor")
        self.client.force_login(ordinary)
        self.assertEqual(self.client.post(url, {}).status_code, 302)

    def test_inline_cover_swap_works_regardless_of_sort_order(self):
        first = EventImage.objects.create(event=self.event, storage_key="events/img/jazz-evening.webp", alt_text="Новое главное фото", sort_order=0)
        previous = EventImage.objects.create(event=self.event, storage_key="events/img/hero-concert.webp", alt_text="Старая обложка", sort_order=9, is_cover=True)
        payload = {"title": self.event.title, "slug": self.event.slug, "description": self.event.description, "organizer": self.user.pk, "category": self.event.category_id, "age_rating": 0, "publish_0": "2026-10-20", "publish_1": "12:00:00", "status": "published", "images-TOTAL_FORMS": 2, "images-INITIAL_FORMS": 2, "sessions-TOTAL_FORMS": 0, "sessions-INITIAL_FORMS": 0, "_save": "Сохранить"}
        for i, image in enumerate((first, previous)):
            payload.update({f"images-{i}-id": image.pk, f"images-{i}-storage_key": image.storage_key, f"images-{i}-alt_text": image.alt_text, f"images-{i}-sort_order": image.sort_order})
        payload["images-0-is_cover"] = "on"
        response = self.client.post(reverse("admin:events_event_change", args=[self.event.pk]), payload)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.event.cover_image.pk, first.pk)
        self.assertEqual(self.event.images.filter(is_cover=True).count(), 1)
