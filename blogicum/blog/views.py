from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.postgres.search import (
    SearchQuery,
    SearchRank,
    SearchVector,
    TrigramSimilarity,
)
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import CommentForm, PostForm, UserEditForm
from .models import Category, Comment, Location, Post

User = get_user_model()
POSTS_PER_PAGE = 10


def is_post_accessible(post, user):
    """Проверяет, доступен ли пост для просмотра и комментирования."""
    if post.author == user:
        return True
    return (
        post.is_published
        and post.category is not None
        and post.category.is_published
        and post.pub_date <= timezone.now()
    )


def get_posts_queryset(filter_published=True):
    """Формирует базовый QuerySet постов с подсчётом комментариев."""
    queryset = (
        Post.objects.select_related('author', 'location', 'category')
        .annotate(comment_count=Count('comments'))
        .order_by('-pub_date')
    )
    if filter_published:
        queryset = queryset.filter(
            is_published=True,
            category__isnull=False,
            category__is_published=True,
            pub_date__lte=timezone.now(),
        )
    return queryset


def get_or_create_location_for_post(location_name, user):
    """Находит существующую локацию без учёта регистра или создаёт новую."""
    target = location_name.strip().lower()
    for loc in Location.objects.all():
        if loc.name.strip().lower() == target:
            return loc
    # Локации от обычных пользователей отправляются на модерацию,
    # от администраторов — публикуются сразу
    return Location.objects.create(
        name=location_name,
        is_published=user.is_staff,
    )


def paginate_queryset(request, queryset):
    """Разбивает переданный QuerySet на страницы по 10 записей."""
    paginator = Paginator(queryset, POSTS_PER_PAGE)
    page_number = request.GET.get('page')
    return paginator.get_page(page_number)


def index(request):
    """Отображает главную страницу со списком опубликованных постов."""
    post_list = get_posts_queryset(filter_published=True)
    page_obj = paginate_queryset(request, post_list)
    return render(request, 'blog/index.html', {'page_obj': page_obj})


def category_posts(request, category_slug):
    """Отображает страницу выбранной категории с её публикациями."""
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True
    )
    post_list = get_posts_queryset(filter_published=True).filter(
        category=category
    )
    page_obj = paginate_queryset(request, post_list)
    context = {
        'category': category,
        'page_obj': page_obj,
    }
    return render(request, 'blog/category.html', context)


def search_posts(request):
    """Выполняет полнотекстовый поиск по опубликованным постам."""
    query = request.GET.get('q', '').strip()
    post_list = Post.objects.none()

    if query:
        base_queryset = get_posts_queryset(filter_published=True)
        search_vector = (
            SearchVector('title', weight='A', config='russian')
            + SearchVector('text', weight='B', config='russian')
        )
        search_query = SearchQuery(
            query, config='russian', search_type='websearch'
        )
        post_list = (
            base_queryset.annotate(
                rank=SearchRank(search_vector, search_query),
                similarity=TrigramSimilarity('title', query),
            )
            .filter(Q(rank__gte=0.05) | Q(similarity__gt=0.15))
            .order_by('-rank', '-similarity', '-pub_date')
        )

    page_obj = paginate_queryset(request, post_list)
    context = {
        'query': query,
        'page_obj': page_obj,
    }
    return render(request, 'blog/search.html', context)


def profile(request, username):
    """Отображает страницу профиля пользователя и его публикации."""
    profile_user = get_object_or_404(User, username=username)
    is_owner = request.user == profile_user
    post_list = get_posts_queryset(filter_published=not is_owner).filter(
        author=profile_user
    )
    page_obj = paginate_queryset(request, post_list)
    context = {
        'profile': profile_user,
        'page_obj': page_obj,
    }
    return render(request, 'blog/profile.html', context)


@login_required
def edit_profile(request):
    """Обрабатывает редактирование данных профиля текущего пользователя."""
    form = UserEditForm(request.POST or None, instance=request.user)
    if form.is_valid():
        form.save()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/user.html', {'form': form})


def post_detail(request, post_id):
    """Отображает отдельную публикацию, форму и список комментариев."""
    post = get_object_or_404(
        Post.objects.select_related('author', 'location', 'category'),
        pk=post_id,
    )
    if not is_post_accessible(post, request.user):
        raise Http404
    comments = post.comments.select_related('author')
    form = CommentForm()
    context = {
        'post': post,
        'form': form,
        'comments': comments,
    }
    return render(request, 'blog/detail.html', context)


@login_required
def create_post(request):
    """Обрабатывает создание новой публикации авторизованным пользователем."""
    form = PostForm(request.POST or None, files=request.FILES or None)
    if form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        new_loc_name = form.cleaned_data.get('new_location')
        if new_loc_name:
            post.location = get_or_create_location_for_post(
                new_loc_name, request.user
            )
        post.save()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def edit_post(request, post_id):
    """Обрабатывает редактирование существующей публикации её автором."""
    post = get_object_or_404(Post, pk=post_id)
    if post.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    form = PostForm(
        request.POST or None,
        files=request.FILES or None,
        instance=post,
    )
    if form.is_valid():
        updated_post = form.save(commit=False)
        if post.is_moderated:
            updated_post.is_published = False
        new_loc_name = form.cleaned_data.get('new_location')
        if new_loc_name:
            updated_post.location = get_or_create_location_for_post(
                new_loc_name, request.user
            )
        updated_post.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def delete_post(request, post_id):
    """Обрабатывает подтверждение и удаление публикации её автором."""
    post = get_object_or_404(Post, pk=post_id)
    if post.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    form = PostForm(instance=post)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {'form': form})


@login_required
def add_comment(request, post_id):
    """Добавляет новый комментарий к доступной публикации."""
    post = get_object_or_404(
        Post.objects.select_related('author', 'location', 'category'),
        pk=post_id,
    )
    # П. 2: запрещаем комментирование чужих скрытых/отложенных постов
    if not is_post_accessible(post, request.user):
        raise Http404

    form = CommentForm(request.POST or None)
    if form.is_valid():
        comment = form.save(commit=False)
        comment.author = request.user
        comment.post = post
        comment.save()
        return redirect('blog:post_detail', post_id=post_id)

    # Сохраняем ошибки формы при невалидном комментарии
    comments = post.comments.select_related('author')
    context = {
        'post': post,
        'form': form,
        'comments': comments,
    }
    return render(request, 'blog/detail.html', context)


@login_required
def edit_comment(request, post_id, comment_id):
    """Обрабатывает редактирование комментария его автором."""
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if comment.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    form = CommentForm(request.POST or None, instance=comment)
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    context = {
        'form': form,
        'comment': comment,
    }
    return render(request, 'blog/comment.html', context)


@login_required
def delete_comment(request, post_id, comment_id):
    """Обрабатывает подтверждение и удаление комментария его автором."""
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if comment.author != request.user:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, 'blog/comment.html', {'comment': comment})
