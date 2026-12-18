"""Protection des pages et de l'API du dashboard par connexion."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse


def api_login_required(view):
    """Comme login_required, mais renvoie une erreur JSON 401 au lieu d'une redirection."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Connexion requise"}, status=401)
        return view(request, *args, **kwargs)
    return wrapper


page = login_required
