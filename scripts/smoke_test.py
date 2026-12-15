"""Verifica saúde básica da publicação (HTTP 200 e leitura dos JSONs públicos)."""

import argparse


def verificar_publicacao(base_url: str) -> None:
    """Stub para smoke test de disponibilidade HTTP 200 e JSONs públicos."""
    raise NotImplementedError(f"Smoke test para {base_url} ainda não implementado.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke test pós-deploy da plataforma.")
    parser.add_argument("--url", required=True, help="URL base publicada no Vercel.")
    args = parser.parse_args(argv)
    verificar_publicacao(args.url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
