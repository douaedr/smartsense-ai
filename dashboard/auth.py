"""
Protection des pages et de l'API : connexion obligatoire, et pas d'administrateur.
L'administrateur gère les comptes et les réglages dans /admin/ ; il n'entre pas dans l'application.
"""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import redirect


def api_login_required(view):
    """Comme page(), mais renvoie une erreur JSON au lieu d'une redirection."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "Connexion requise"}, status=401)
        if request.user.is_staff:
            return JsonResponse({"error": "Réservé aux opérateurs"}, status=403)
        return view(request, *args, **kwargs)
    return wrapper


def page(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.user.is_staff:
            return redirect("admin:index")
        return view(request, *args, **kwargs)
    return login_required(wrapper)
