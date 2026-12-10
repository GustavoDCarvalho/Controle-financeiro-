"""Versão web do app (Streamlit): entra/sai da Neon + contas a pagar.

Para rodar (instalar só uma vez):
    pip install streamlit
    streamlit run app.py

Depois abre no navegador do computador — e dá para abrir no iPhone
pelo mesmo Wi-Fi, no endereço que o Streamlit mostrar na tela.

A lógica (ler CSV, resumir, ordenar contas) está em extrato.py,
para não duplicar código entre a versão de terminal e a web.
"""

from __future__ import annotations

import streamlit as st

from extrato import gastos_por_categoria, ler_contas, ler_extrato, ordenar_contas, resumir, total_a_pagar_no_mes


def dinheiro(valor: float) -> str:
    texto = f"{abs(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


st.set_page_config(page_title="Meu controle Neon", page_icon="💰")
st.title("💰 Meu controle — Neon")
st.write("Envie o extrato exportado do app Neon (CSV ou PDF) e veja o que entra e sai.")

arquivo = st.file_uploader("Extrato da Neon (CSV ou PDF)", type=["csv", "pdf"])

if arquivo is not None:
    # Salva o upload num arquivo temporário para o leitor de extrato usar.
    sufixo = ".pdf" if arquivo.name.lower().endswith(".pdf") else ".csv"
    caminho = f"/tmp/extrato_neon{sufixo}"
    with open(caminho, "wb") as f:
        f.write(arquivo.getbuffer())

    movimentacoes = ler_extrato(caminho)
    resumo = resumir(movimentacoes)

    col1, col2, col3 = st.columns(3)
    col1.metric("Entrou", dinheiro(resumo.total_entradas))
    col2.metric("Saiu", dinheiro(resumo.total_saidas))
    col3.metric("Saldo", dinheiro(resumo.saldo))

    st.subheader("Saídas por categoria")
    por_categoria = gastos_por_categoria(movimentacoes)
    if por_categoria:
        st.dataframe(
            [{"Categoria": c, "Total (R$)": round(t, 2)} for c, t in por_categoria.items()],
            use_container_width=True,
        )
    else:
        st.write("Nenhuma saída no extrato.")

    st.subheader("Maiores saídas")
    for m in resumo.maiores_saidas(movimentacoes):
        st.write(f"{m.data} — {m.descricao}: {dinheiro(m.valor)}")

    st.subheader("Todas as movimentações")
    st.dataframe(
        [
            {"Data": m.data, "Descrição": m.descricao, "Valor (R$)": m.valor}
            for m in movimentacoes
        ],
        use_container_width=True,
    )
else:
    st.info("Sem extrato ainda — use o arquivo de exemplo para testar, ou exporte o seu no app Neon.")

st.subheader("Contas a pagar")
contas = ler_contas("contas.csv")
if contas:
    st.write(f"Total a pagar no mês (não pagas): **{dinheiro(total_a_pagar_no_mes(contas))}**")
    for conta in ordenar_contas(contas):
        estado = "✅ paga" if conta.pago else f"vence dia {conta.vencimento_dia}"
        st.write(f"- **{conta.nome}**: {dinheiro(conta.parcela)} — {estado}")
else:
    st.write("Nenhuma conta preenchida ainda. Edite o arquivo `contas.csv` com as suas 3 primeiras contas.")
