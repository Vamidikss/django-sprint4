from django.contrib import admin, messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import path, reverse
from django.utils.html import format_html

from .models import Category, Comment, Location, Post


class HideActionMixin:
    """Миксин с действиями сокрытия, кнопками в списке и пагинацией."""

    list_per_page = 10
    list_max_show_all = 100
    actions = ('hide_selected', 'publish_selected')

    @admin.action(description='Скрыть выбранные объекты')
    def hide_selected(self, request, queryset):
        if queryset.model is Post:
            updated = queryset.update(is_published=False, is_moderated=True)
        else:
            updated = queryset.update(is_published=False)
        self.message_user(
            request,
            f'Скрыто объектов: {updated}.',
            messages.SUCCESS,
        )

    @admin.action(description='Опубликовать выбранные объекты')
    def publish_selected(self, request, queryset):
        if queryset.model is Post:
            updated = queryset.update(is_published=True, is_moderated=False)
        else:
            updated = queryset.update(is_published=True)
        self.message_user(
            request,
            f'Опубликовано объектов: {updated}.',
            messages.SUCCESS,
        )

    def get_urls(self):
        urls = super().get_urls()
        info = (self.model._meta.app_label, self.model._meta.model_name)
        custom_urls = [
            path(
                '<int:object_id>/toggle-publish/',
                self.admin_site.admin_view(self.toggle_publish_view),
                name='%s_%s_toggle_publish' % info,
            ),
        ]
        return custom_urls + urls

    def toggle_publish_view(self, request, object_id):
        obj = get_object_or_404(self.model, pk=object_id)
        obj.is_published = not obj.is_published
        if isinstance(obj, Post):
            obj.is_moderated = not obj.is_published
        obj.save()
        status_text = 'опубликован' if obj.is_published else 'скрыт'
        self.message_user(
            request,
            f'Объект «{obj}» успешно {status_text}.',
            messages.SUCCESS,
        )
        changelist_url = reverse(
            'admin:%s_%s_changelist'
            % (self.model._meta.app_label, self.model._meta.model_name)
        )
        return redirect(changelist_url)

    @admin.display(description='Быстрые действия')
    def quick_actions(self, obj):
        info = (self.model._meta.app_label, self.model._meta.model_name)
        toggle_url = reverse(
            'admin:%s_%s_toggle_publish' % info, args=[obj.pk]
        )
        delete_url = reverse('admin:%s_%s_delete' % info, args=[obj.pk])
        toggle_label = 'Скрыть' if obj.is_published else 'Опубликовать'
        toggle_bg = '#ba2121' if obj.is_published else '#28a745'
        return format_html(
            '<a class="button" style="background:{}; color:#fff; '
            'padding:3px 8px; margin-right:5px;" href="{}">{}</a>'
            '<a class="button" style="background:#6c757d; color:#fff; '
            'padding:3px 8px;" href="{}">Удалить</a>',
            toggle_bg,
            toggle_url,
            toggle_label,
            delete_url,
        )


@admin.register(Category)
class CategoryAdmin(HideActionMixin, admin.ModelAdmin):
    """Настройки отображения категорий в панели администратора."""

    list_display = ('title', 'is_published', 'created_at', 'quick_actions')
    list_editable = ('is_published',)


@admin.register(Location)
class LocationAdmin(HideActionMixin, admin.ModelAdmin):
    """Настройки отображения местоположений в панели администратора."""

    list_display = ('name', 'is_published', 'created_at', 'quick_actions')
    list_editable = ('is_published',)
    list_filter = ('is_published',)
    search_fields = ('name',)
    ordering = ('is_published', 'name')


@admin.register(Post)
class PostAdmin(HideActionMixin, admin.ModelAdmin):
    """Настройки отображения публикаций в панели администратора."""

    list_display = (
        'title',
        'pub_date',
        'author',
        'location',
        'category',
        'is_published',
        'quick_actions',
    )
    list_editable = ('is_published', 'category')
    search_fields = ('title', 'text')
    list_filter = ('category', 'is_published', 'is_moderated')
    readonly_fields = ('is_moderated',)

    def save_model(self, request, obj, form, change):
        """Отслеживает ручное снятие/возврат публикации администратором."""
        if 'is_published' in form.changed_data:
            obj.is_moderated = not obj.is_published
        super().save_model(request, obj, form, change)


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    """Настройки отображения комментариев в панели администратора."""

    list_display = ('text', 'post', 'author', 'created_at', 'quick_actions')
    search_fields = ('text',)
    list_per_page = 10
    list_max_show_all = 100

    @admin.display(description='Действия')
    def quick_actions(self, obj):
        delete_url = reverse('admin:blog_comment_delete', args=[obj.pk])
        return format_html(
            '<a class="button" style="background:#ba2121; color:#fff; '
            'padding:3px 8px;" href="{}">Удалить</a>',
            delete_url,
        )
