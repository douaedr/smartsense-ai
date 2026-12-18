import hmac

from django.conf import settings
from rest_framework import generics
from rest_framework.decorators import api_view
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from notifications.services import check_measure

from .models import Dht11
from .serializers import DHT11serialize


class DeviceKeyOrLoggedIn(BasePermission):
    """
    POST /post/ accepte :
      - l'ESP8266 s'il envoie l'en-tete X-API-KEY egal a DEVICE_API_KEY (.env),
      - un utilisateur connecte (formulaire de test de la page Incidents).
    Si DEVICE_API_KEY est vide, tout le monde peut envoyer (mode TP).
    """
    message = "Cle X-API-KEY manquante ou invalide."

    def has_permission(self, request, view):
        expected = getattr(settings, "DEVICE_API_KEY", "")
        if not expected or (request.user and request.user.is_authenticated):
            return True
        given = request.headers.get("X-API-KEY", "")
        return hmac.compare_digest(given, expected)


@api_view(['GET'])
def Dlist(request):
    all_data = Dht11.objects.all()
    data = DHT11serialize(all_data, many=True).data
    return Response({'data': data})


class Dhtviews(generics.CreateAPIView):
    queryset = Dht11.objects.all()
    serializer_class = DHT11serialize
    permission_classes = [DeviceKeyOrLoggedIn]

    def perform_create(self, serializer):
        data = serializer.save()
        print(">>> Mesure recue : temp =", data.temp, "hum =", data.hum)

        # Alertes Gmail / Telegram / ntfy (avec cooldown et historique).
        # La mesure reste enregistree meme si le systeme d'alertes plante.
        try:
            check_measure(data)
        except Exception as e:
            print(">>> Erreur systeme d'alertes :", e)
