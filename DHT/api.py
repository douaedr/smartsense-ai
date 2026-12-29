import hmac

from django.conf import settings
from rest_framework import generics
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response

from incidents.services import get_operator

from .models import Dht11
from .serializers import DHT11serialize
from .services import MesureInvalide, enregistrer_mesure


class DeviceKeyOrLoggedIn(BasePermission):
    """
    POST /post/ accepte :
      - l'ESP8266 s'il envoie l'en-tete X-API-KEY egal a DEVICE_API_KEY (.env),
      - un operateur connecte (formulaire de test de la page Incidents).
    Si DEVICE_API_KEY est vide, tout le monde peut envoyer, mais seulement avec DEBUG=True.
    """
    message = "Cle X-API-KEY manquante ou invalide."

    def has_permission(self, request, view):
        expected = getattr(settings, "DEVICE_API_KEY", "")
        user = request.user
        if (not expected and settings.DEBUG) or (user and user.is_authenticated and not user.is_staff
                                                     and get_operator(user)):
            return True
        given = request.headers.get("X-API-KEY", "")
        return bool(expected) and hmac.compare_digest(given, expected)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def Dlist(request):
    all_data = Dht11.objects.all()
    data = DHT11serialize(all_data, many=True).data
    return Response({'data': data})


class Dhtviews(generics.CreateAPIView):
    queryset = Dht11.objects.all()
    serializer_class = DHT11serialize
    permission_classes = [DeviceKeyOrLoggedIn]

    def perform_create(self, serializer):
        d = serializer.validated_data
        try:
            serializer.instance = enregistrer_mesure(d.get("temp"), d.get("hum"))
        except (MesureInvalide, TypeError) as e:
            raise ValidationError({"error": str(e)})
