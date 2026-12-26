# Additional views for core app
@login_required
def reset_password(request, username):
    """Simple password reset - for development only."""
    from django.contrib.auth import get_password_hasher
    from django.contrib.auth.models import User

    hasher = get_password_hasher()

    if request.method == 'POST':
        new_password = request.POST.get('password')

        old_hash = hasher.hash(User.objects.get(username=username).password)
        User.objects.filter(username=username, password=old_hash).update(password=new_password)

        return redirect('core:users', 'Password reset successful for: {}'.format(username))

    return render(request, 'core/reset_password.html', {'username': username})
