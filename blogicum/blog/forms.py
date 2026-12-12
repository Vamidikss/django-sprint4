from datetime import timedelta
import re

from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import Comment, Location, Post

User = get_user_model()

STOP_WORDS = {
    'тест',
    'test',
    'qwerty',
    'asdf',
    'йцукен',
    'фигня',
    'хз',
    'нет',
    'none',
    'null',
    'неизвестно',
    'где-то',
    'тут',
    'там',
}

VOWELS_PATTERN = re.compile(r'[аеёиоуыэюяaeiouy]', re.IGNORECASE)
ALLOWED_LOCATION_PATTERN = re.compile(r'^[А-Яа-яЁёA-Za-z0-9\s\-\.,«»"]+$')
REPEATED_CHARS_PATTERN = re.compile(r'(.)\1{4,}', re.IGNORECASE)


def validate_and_normalize_location(raw_name):
    """Очищает и проверяет название местоположения на мусор и ошибки."""
    cleaned = ' '.join(raw_name.strip().split())
    if len(cleaned) < 3 or len(cleaned) > 120:
        raise forms.ValidationError(
            'Название местоположения должно содержать от 3 до 120 символов.'
        )
    if not ALLOWED_LOCATION_PATTERN.match(cleaned):
        raise forms.ValidationError(
            'Допускаются только буквы, цифры, пробелы, дефис, точка и запятая.'
        )
    letters = re.findall(r'[А-Яа-яЁёA-Za-z]', cleaned)
    if len(letters) < 2 or not VOWELS_PATTERN.search(cleaned):
        raise forms.ValidationError(
            'Укажите корректное реальное название места.'
        )
    if REPEATED_CHARS_PATTERN.search(cleaned):
        raise forms.ValidationError(
            'Название содержит слишком много повторяющихся символов.'
        )
    words = {w.strip('.,-"«»').lower() for w in cleaned.split()}
    if words & STOP_WORDS or cleaned.lower() in STOP_WORDS:
        raise forms.ValidationError(
            'Недопустимое или тестовое название местоположения.'
        )
    return cleaned[0].upper() + cleaned[1:]


class PostForm(forms.ModelForm):
    """Форма для создания и редактирования публикации."""

    new_location = forms.CharField(
        label='Или добавьте новое местоположение',
        required=False,
        max_length=120,
        help_text=(
            'Если нужного места нет в списке выше, введите его название '
            '(появится в общем списке после проверки модератором).'
        ),
    )

    class Meta:
        model = Post
        exclude = ('author', 'is_moderated')
        widgets = {
            'pub_date': forms.DateTimeInput(
                format='%Y-%m-%dT%H:%M',
                attrs={'type': 'datetime-local'},
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['pub_date'].required = False
        self.fields['location'].queryset = Location.objects.filter(
            is_published=True
        ).order_by('name')
        self.fields['location'].empty_label = 'Планета Земля (не выбрано)'

        field_order = [
            'title',
            'text',
            'pub_date',
            'location',
            'new_location',
            'category',
            'image',
            'is_published',
        ]
        self.order_fields(
            [f for f in field_order if f in self.fields]
        )

        if self.instance and self.instance.pk and self.instance.is_moderated:
            self.fields['is_published'].disabled = True
            self.fields['is_published'].help_text = (
                'Публикация скрыта администратором. Восстановление недоступно.'
            )

    def clean_new_location(self):
        """Проверяет название нового местоположения, если оно введено."""
        raw_name = self.cleaned_data.get('new_location', '')
        if not raw_name or not raw_name.strip():
            return ''
        return validate_and_normalize_location(raw_name)

    def clean_pub_date(self):
        """Проверяет, что дата публикации не указана в прошлом."""
        pub_date = self.cleaned_data.get('pub_date')
        if not pub_date:
            return timezone.now()

        if (
            self.instance
            and self.instance.pk
            and self.instance.pub_date == pub_date
        ):
            return pub_date

        if pub_date < timezone.now() - timedelta(minutes=1):
            raise forms.ValidationError(
                'Нельзя указывать прошедшее время публикации. '
                'Укажите текущее или будущее время.'
            )
        return pub_date

    def clean_is_published(self):
        """Гарантирует сохранение статуса сокрытия, если пост снят админом."""
        if self.instance and self.instance.pk and self.instance.is_moderated:
            return False
        return self.cleaned_data.get('is_published', True)


class CommentForm(forms.ModelForm):
    """Форма для добавления и редактирования комментария."""

    class Meta:
        model = Comment
        fields = ('text',)


class UserEditForm(forms.ModelForm):
    """Форма для редактирования личных данных пользователя."""

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'username', 'email')
