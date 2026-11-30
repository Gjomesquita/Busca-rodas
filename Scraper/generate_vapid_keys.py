"""Gera um par de chaves VAPID para Web Push.

- Escreve a chave PRIVADA em Scraper/.env (VAPID_PRIVATE_KEY=...) — não commitar.
- Imprime a chave PÚBLICA (base64url, 65 bytes) para colar no frontend
  (web-interface/src/services/notificationService.js).

Uso:
    cd Scraper
    python generate_vapid_keys.py
"""

import base64
import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec


def b64url(data: bytes) -> str:
    """Encode bytes as base64url sem padding (formato esperado pelo Web Push)."""
    return base64.urlsafe_b64encode(data).decode('utf-8').rstrip('=')


def main():
    private_key = ec.generate_private_key(ec.SECP256R1())

    # pywebpush espera o escalar privado de 32 bytes em base64url
    private_scalar = private_key.private_numbers().private_value.to_bytes(32, 'big')
    # A chave pública do navegador é o ponto não comprimido X9.62 (65 bytes, 0x04...)
    public_point = private_key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint
    )

    private_b64 = b64url(private_scalar)
    public_b64 = b64url(public_point)

    env_path = os.path.join(os.path.dirname(__file__), '.env')
    with open(env_path, 'w', encoding='utf-8') as f:
        f.write(f"VAPID_PRIVATE_KEY={private_b64}\n")

    print("Chaves VAPID geradas com sucesso!")
    print(f"Chave privada salva em: {env_path} (nao commitar)")
    print()
    print("Chave PUBLICA (cole em web-interface/src/services/notificationService.js):")
    print(public_b64)


if __name__ == '__main__':
    main()
