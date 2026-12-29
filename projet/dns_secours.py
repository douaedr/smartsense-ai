"""
Recherche d'adresse de secours.

Certains partages de connexion ne repondent plus aux demandes DNS alors qu'Internet marche.
Quand la recherche normale echoue, l'adresse est demandee en HTTPS a 1.1.1.1 puis 8.8.8.8.
Le nom du site ne change pas : les certificats sont verifies comme d'habitude.
"""
import ipaddress
import json
import socket
import time
import urllib.request

SERVEURS = ("https://1.1.1.1/dns-query", "https://8.8.8.8/resolve")
_normal = socket.getaddrinfo
_cache = {}  # nom -> (adresses, fin de validite)


def demander(nom):
    """Adresses IPv4 du nom, ou liste vide."""
    adresses, fin = _cache.get(nom, ([], 0))
    if adresses and time.monotonic() < fin:
        return adresses
    for serveur in SERVEURS:
        try:
            requete = urllib.request.Request(f"{serveur}?name={nom}&type=A",
                                             headers={"Accept": "application/dns-json"})
            with urllib.request.urlopen(requete, timeout=6) as r:
                reponses = json.load(r).get("Answer", [])
            adresses = [a["data"] for a in reponses if a.get("type") == 1]
        except (OSError, ValueError):
            continue
        if adresses:
            _cache[nom] = (adresses, time.monotonic() + 300)
            print(f">>> DNS de secours utilise pour {nom}", flush=True)
            return adresses
    return []


def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    try:
        return _normal(host, port, family, type, proto, flags)
    except socket.gaierror:
        nom = host.decode() if isinstance(host, bytes) else host
        # Noms sans point (broker, web) et adresses IP : rien a chercher sur Internet
        if not nom or "." not in nom or family == socket.AF_INET6:
            raise
        try:
            ipaddress.ip_address(nom)
        except ValueError:
            pass
        else:
            raise
        resultats = []
        for ip in demander(nom):
            resultats += _normal(ip, port, socket.AF_INET, type, proto, flags)
        if not resultats:
            raise
        return resultats


def activer():
    socket.getaddrinfo = getaddrinfo
