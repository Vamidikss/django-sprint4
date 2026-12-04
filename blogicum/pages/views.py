from django.shortcuts import render
from django.views.generic import TemplateView


class AboutView(TemplateView):
    """CBV для отображения статичной страницы «О проекте»."""

    template_name = 'pages/about.html'


class RulesView(TemplateView):
    """CBV для отображения статичной страницы «Наши правила»."""

    template_name = 'pages/rules.html'


def csrf_failure(request, reason=''):
    """Отображает кастомную страницу ошибки 403 при сбое проверки CSRF."""
    return render(request, 'pages/403csrf.html', status=403)


def page_not_found(request, exception):
    """Отображает кастомную страницу ошибки 404 (страница не найдена)."""
    return render(request, 'pages/404.html', status=404)


def server_error(request):
    """Отображает кастомную страницу ошибки 500 (внутренняя ошибка)."""
    return render(request, 'pages/500.html', status=500)
