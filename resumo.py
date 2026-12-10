"""Versão de terminal do app: resume o extrato e lista as contas.

Uso:
    python3 resumo.py exemplo_extrato_neon.csv
    python3 resumo.py extrato_neon.pdf
    python3 resumo.py --contas contas.csv exemplo_extrato_neon.csv

Não precisa instalar nada — só Python 3.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from extrato import gastos_por_categoria, ler_contas, ler_extrato, ordenar_contas, resumir, total_a_pagar_no_mes


def dinheiro(valor: float) -> str:
    """Formata número como R$ 1.234,56 (formato brasileiro)."""
    texto = f"{abs(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Resumo do extrato Neon + contas a pagar")
    parser.add_argument("extrato", help="CSV ou PDF do extrato (ex.: exemplo_extrato_neon.csv)")
    parser.add_argument("--contas", default="contas.csv", help="CSV de dívidas/contas (padrão: contas.csv)")
    args = parser.parse_args()

    movimentacoes = ler_extrato(args.extrato)
    resumo = resumir(movimentacoes)

    print(f"\nExtrato: {args.extrato} ({resumo.quantidade} movimentações)")
    print(f"  Entrou: {dinheiro(resumo.total_entradas)}")
    print(f"  Saiu:   {dinheiro(resumo.total_saidas)}")
    print(f"  Saldo:  {dinheiro(resumo.saldo)}")

    maiores = resumo.maiores_saidas(movimentacoes)
    if maiores:
        print("\nMaiores saídas:")
        for m in maiores:
            print(f"  {m.data}  {m.descricao}  {dinheiro(m.valor)}")

    por_categoria = gastos_por_categoria(movimentacoes)
    if por_categoria:
        print("\nSaídas por categoria:")
        for categoria, total in por_categoria.items():
            print(f"  {categoria}: {dinheiro(total)}")

    contas = ler_contas(args.contas) if Path(args.contas).exists() else []
    if contas:
        print(f"\nContas a pagar no mês: {dinheiro(total_a_pagar_no_mes(contas))}")
        for conta in ordenar_contas(contas):
            estado = "paga" if conta.pago else f"vence dia {conta.vencimento_dia}"
            print(f"  - {conta.nome}: {dinheiro(conta.parcela)} ({estado})")


if __name__ == "__main__":
    main()
