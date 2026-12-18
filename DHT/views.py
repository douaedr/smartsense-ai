from django.shortcuts import render


def dashboard(request):
    """Premier tableau de bord du TP (conserve sur /legacy/)."""
    return render(request, "dashboard.html")
