"""Enregistre la clé API Groq dans le Gestionnaire d'identifiants Windows.

Usage (depuis le dossier engine) :
    .venv\\Scripts\\python.exe -m handify.setup_key          # saisie masquée, puis test de la clé
    .venv\\Scripts\\python.exe -m handify.setup_key --delete # efface la clé

La clé n'est jamais écrite dans un fichier : le moteur la lit dans le coffre de Windows
(service « handify », compte « groq_api_key »).
"""
from __future__ import annotations

import argparse
import getpass
import sys

import httpx
import keyring

SERVICE, ACCOUNT = "handify", "groq_api_key"


def main() -> int:
    ap = argparse.ArgumentParser(description="Clé Groq de HANDIFY")
    ap.add_argument("--delete", action="store_true", help="efface la clé enregistrée")
    a = ap.parse_args()
    if a.delete:
        try:
            keyring.delete_password(SERVICE, ACCOUNT)
            print("Clé effacée.")
        except keyring.errors.PasswordDeleteError:
            print("Aucune clé enregistrée.")
        return 0
    key = getpass.getpass("Clé API Groq (https://console.groq.com/keys) : ").strip()
    if not key:
        print("Aucune clé saisie.")
        return 1
    r = httpx.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=15)
    if r.status_code == 401:
        print("Clé refusée par Groq (401). Rien n'a été enregistré.")
        return 1
    if r.status_code == 403:
        print("Groq refuse l'accès depuis ce réseau (403, VPN ?). La clé est enregistrée quand même.")
    keyring.set_password(SERVICE, ACCOUNT, key)
    print("Clé enregistrée dans le Gestionnaire d'identifiants Windows.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
