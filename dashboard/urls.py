from django.contrib.auth import views as auth_views
from django.urls import path

from . import api, views
from .auth import api_login_required as A
from .auth import page as P

urlpatterns = [
    # Connexion
    path("accounts/login/", auth_views.LoginView.as_view(template_name="dashboard/login.html",
                                                         redirect_authenticated_user=True, next_page="/"),
         name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(next_page="/accounts/login/"), name="logout"),

    # Pages (connexion obligatoire)
    path("", P(views.dashboard_home), name="dashboard"),
    path("analytics/", P(views.analytics), name="analytics"),
    path("alerts/", P(views.alerts), name="alerts"),
    path("incidents/", P(views.incidents), name="incidents"),
    path("operators/", P(views.operators), name="operators"),
    path("assistant/", P(views.assistant), name="assistant"),
    path("history/", P(views.history), name="history"),
    path("history/export/csv/", P(views.history_export_csv), name="history-csv"),
    path("history/print/", P(views.history_print), name="history-print"),

    # API JSON utilisee par les pages (connexion obligatoire)
    path("api/stats/", A(api.stats), name="api-stats"),
    path("api/alerts/", A(api.alerts), name="api-alerts"),
    path("api/history/", A(api.history), name="api-history"),
    path("api/history/aggregate/", A(api.history_aggregate), name="api-history-aggregate"),
    path("api/assistant/", A(api.assistant_api), name="api-assistant"),
    path("api/analytics/", A(api.analytics), name="api-analytics"),
    path("api/incidents/current/", A(api.incidents_current), name="api-incidents-current"),
    path("api/incidents/archive/", A(api.incidents_archive), name="api-incidents-archive"),
    path("api/incidents/<int:incident_id>/ack/", A(api.incident_ack), name="api-incident-ack"),
    path("api/operators/", A(api.operators_api), name="api-operators"),
    path("api/operators/<int:operator_id>/", A(api.operator_update), name="api-operator-update"),
    path("api/operators/<int:operator_id>/delete/", A(api.operator_delete), name="api-operator-delete"),
]
