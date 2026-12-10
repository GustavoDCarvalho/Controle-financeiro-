# Meu controle — Neon

App inicial para ver **o que entra e sai da Neon** e organizar **dívidas e contas por vencimento** — feito para o Gustavo, dev júnior em Python, aprender mexendo no próprio projeto.

> ⚠️ **Os números de exemplo são falsos.** O arquivo `exemplo_extrato_neon.csv` serve só para testar. Nenhum dado real da conta do Gustavo está aqui, e nada neste projeto pede senha, CPF ou selfie.

## O que já funciona

- **Terminal (sem instalar nada):** lê o extrato em CSV ou PDF e mostra entrou / saiu / saldo + maiores saídas + saídas por categoria.
- **Web (Streamlit):** mesma lógica, com upload de CSV ou PDF e tabelas na tela.
- **Contas a pagar:** lê `contas.csv` e ordena por urgência — vencidas primeiro, depois as que vencem antes, pagas no fim.

## Como rodar — terminal

```bash
cd app-controle-neon
python3 resumo.py exemplo_extrato_neon.csv
```

Resultado esperado com o exemplo:

```
Extrato: exemplo_extrato_neon.csv (6 movimentações)
  Entrou: R$ 3.700,00
  Saiu:   R$ 1.795,40
  Saldo:  R$ 1.904,60
```

## Como rodar — web

```bash
pip install -r requirements.txt
streamlit run app.py
```

Abre no navegador do computador. No iPhone, dá para abrir pelo mesmo Wi-Fi no endereço que o Streamlit mostrar.

## Como usar com o seu extrato de verdade

1. No iPhone, abra o app Neon → toque no seu nome → **“solicitar documentos”** → **“extrato do período”** (30 dias, 3, 6 ou 9 meses).
2. Salve o arquivo como vier (CSV ou PDF) e rode `python3 resumo.py <seu-arquivo.csv>` ou `python3 resumo.py <seu-arquivo.pdf>`, ou envie pelo upload no `app.py`.
3. Preencha `contas.csv` com as 3 contas que mais pesam ou vencem primeiro — é a mesma estrutura do organizador criado em 2026-12-08 (`workspace/financas/organizador-dividas-e-contas.csv`).

O leitor aceita separador `,` ou `;`, valores `R$ 1.234,56` ou `1234.56` (inclusive negativos como `-R$ 450,50` ou `R$ -1.200,00`), e colunas com nomes diferentes (Data/Descrição/Valor ou variações). No PDF, ele lê linhas com data + valor (inclusive `R$ 1.200,00 D` para débito e descrição numa linha e valor na seguinte) — testado com um PDF de exemplo falso em 2026-12-10: 7 movimentações, Entrou R$ 3.700,00 / Saiu R$ 1.825,30 / Saldo R$ 1.874,70. O PDF real da Neon também funciona desde 2026-12-10: ele vem como tabela Descrição/Data/Hora/Valor/Saldo, com o texto em códigos hexadecimais — por isso precisa do `pypdf` instalado (`pip install -r requirements.txt`). O leitor pega o primeiro R$ (o Valor, não o Saldo) e decide entrada/saída pela variação do saldo. Também testado com um extrato real da Neon.

## O que NÃO faz (de propósito)

- **Não conecta na Neon sozinho.** A Neon não tem login pela web; o extrato é só no app. Conexão automática seria via Open Finance, com autorização no ambiente do banco e backend autorizado pelo Banco Central — passo 2, fora deste app inicial.
- **Não move dinheiro, não paga conta, não pede senha.**

## Próximos passos sugeridos (para aprender)

1. ✅ Classificar gastos por categoria (mercado, moradia, alimentação...) a partir da descrição — pronto em 2026-12-10, em `extrato.py` (`CATEGORIAS` + `classificar()`). Com o exemplo: Moradia R$ 1.200,00 / Mercado R$ 450,50 / Contas R$ 99,90 / Alimentação R$ 45,00. Para personalizar, basta acrescentar palavras-chave na categoria.
2. Gráfico de entradas x saídas por mês.
3. Alerta quando uma conta vence em menos de 3 dias.
4. Só depois: estudar Open Finance para importar o extrato sem exportar manualmente.

## Arquivos

| Arquivo | Para quê |
|---|---|
| `extrato.py` | Lógica: ler CSV ou PDF, resumir, ordenar contas (só biblioteca padrão; `pypdf` opcional) |
| `resumo.py` | Versão de terminal |
| `app.py` | Versão web (Streamlit) |
| `exemplo_extrato_neon.csv` | Dados falsos para testar |
| `contas.csv` | Modelo vazio de dívidas/contas |
| `requirements.txt` | Só `streamlit`, para a versão web |
