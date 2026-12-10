# App de controle financeiro — Neon (versão inicial)
# Gustavo — dev júnior em Python
#
# O que este projeto faz, sem conectar no banco:
# 1. Lê o extrato da Neon exportado do app (CSV ou PDF) e resume o que entra e sai.
# 2. Organiza dívidas e contas a pagar por vencimento e urgência.
#
# Por que não conecta direto na Neon (por enquanto):
# - A Neon não tem login pela web; o extrato completo é só no app do celular.
# - Conexão automática precisaria de Open Finance + backend autorizado pelo
#   Banco Central — é um passo 2, não vem pronto num app simples.
# - Por isso o passo 1 é manual e seguro: você exporta o extrato no app
#   (tela inicial > seu nome > "solicitar documentos" > "extrato do período")
#   e joga o CSV aqui. Nada de senha, CPF ou selfie neste projeto.
#
# Como rodar (só Python, sem instalar nada):
#   python3 resumo.py exemplo_extrato_neon.csv
#   python3 resumo.py --contas contas.csv exemplo_extrato_neon.csv
#
# Com interface web (opcional, precisa instalar 1 vez):
#   pip install streamlit
#   streamlit run app.py
#
# Arquivos:
# - extrato.py ............. lógica principal (ler CSV/PDF, resumir, ordenar contas)
# - resumo.py .............. versão de terminal, usa extrato.py
# - app.py ................. versão web (Streamlit), usa extrato.py
# - exemplo_extrato_neon.csv  dados FALSOS, só para testar e aprender
# - contas.csv ............. modelo vazio de dívidas/contas (mesma estrutura
#                            do organizador criado em 2026-12-08)
# - README.md .............. passo a passo em português
"""Lógica do app: ler extrato, resumir entradas/saídas e ordenar contas.

Só usa a biblioteca padrão do Python — nada para instalar.
Feito para ser lido por quem está aprendendo: cada função tem um
comentário explicando o que ela faz e por quê.
"""

from __future__ import annotations

import csv
import re
import zlib
from dataclasses import dataclass
from datetime import date
from pathlib import Path


# --- Modelos: o que é uma movimentação e o que é uma conta a pagar ---

@dataclass
class Movimentacao:
    """Uma linha do extrato: quando, o quê e quanto (positivo = entrou)."""

    data: str  # mantemos como texto (ex.: "2026-12-05") para não complicar
    descricao: str
    valor: float  # > 0 entrou, < 0 saiu


@dataclass
class Conta:
    """Uma dívida ou conta fixa: o quê, quanto por mês e quando vence."""

    nome: str
    tipo: str  # "dívida" ou "conta fixa"
    valor_total: float
    parcela: float
    vencimento_dia: int  # dia do mês, ex.: 10
    pago: bool


# --- Ler valores em formato brasileiro: "R$ 1.234,56" ou "-850,00" ---

def ler_valor(texto: str) -> float:
    """Converte um valor em texto para número.

    Aceita "R$ 1.234,56", "1234.56", "-850,00" e "(50,00)".
    O truque: tirar o "R$", tirar os pontos de milhar e trocar
    a vírgula decimal por ponto, que é o formato do Python.
    """
    texto = (texto or "").strip()
    if not texto:
        return 0.0
    negativo = texto.startswith("(") and texto.endswith(")")
    # Tira "R$", parênteses e espaços: "-R$ 450,50" e "R$ -450,50"
    # viram "-450,50", que o float() aceita. Sem isso, o sinal
    # ficava separado do número ("- 450,50") e a linha era
    # descartada em silêncio pelo leitor de extrato.
    texto = (
        texto.replace("R$", "").replace("(", "").replace(")", "").replace(" ", "").strip()
    )
    if "," in texto:
        # Formato brasileiro: ponto é milhar, vírgula é decimal.
        texto = texto.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", texto):
        # Só pontos de milhar, sem centavos: "1.234" = 1234.
        texto = texto.replace(".", "")
    # Sem vírgula e sem padrão de milhar, o ponto já é decimal: "3500.00".
    valor = float(texto)
    return -abs(valor) if negativo else valor


# --- Ler o extrato em PDF (o formato que a Neon pode exportar) ---
#
# Por que duas rotas: se o `pypdf` estiver instalado, usamos ele
# (extração mais fiel); se não, usamos só a biblioteca padrão:
# descomprimimos os fluxos do PDF (FlateDecode) e lemos os textos
# dos operadores Tj/TJ. Assim o terminal continua sem instalar nada.
# Limite honesto: o layout exato do PDF real da Neon ainda não foi
# visto — se alguma linha vier estranha, o Gustavo manda o PDF e
# a gente ajusta o parser para aquele layout.

_DATA_RE = re.compile(r"(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2}|\d{2}/\d{2})")
_VALOR_RE = re.compile(
    r"(-?\s*R\$\s*-?[\d.]+,\d{2}|-?[\d.]+,\d{2}-?|-?R\$\s*-?[\d,]+\.\d{2})"
)


def _decodificar_texto_pdf(bruto: bytes) -> str:
    """Decodifica um pedaço de texto de PDF (latin-1 ou UTF-16BE)."""
    if bruto.startswith(b"\xfe\xff"):
        try:
            return bruto[2:].decode("utf-16-be")
        except UnicodeDecodeError:
            pass
    return bruto.decode("latin-1", errors="replace")


def _extrair_texto_pdf_stdlib(caminho: Path) -> str:
    """Extrai o texto de um PDF só com a biblioteca padrão.

    Procura cada `stream ... endstream`, descomprime com zlib
    (FlateDecode, o mais comum) e junta os textos de cada
    operador Tj/TJ — um por linha, para o parser abaixo ler.
    """
    dados = caminho.read_bytes()
    partes: list[str] = []
    for bloco in re.finditer(rb"stream\r?\n(.*?)endstream", dados, re.DOTALL):
        try:
            conteudo = zlib.decompress(bloco.group(1).strip())
        except zlib.error:
            continue  # fluxo sem compressão ou outro filtro: pula
        texto = conteudo.decode("latin-1", errors="replace")
        # "(texto) Tj" ou "[(a) -10 (b)] TJ": cada operador vira uma linha.
        for operador in re.finditer(
            r"\((?:\\.|[^()\\])*\)\s*Tj|\[(?:[^\[\]]|\((?:\\.|[^()\\])*\))*\]\s*TJ",
            texto,
        ):
            pedacos = re.findall(r"\((?:\\.|[^()\\])*\)", operador.group(0))
            linha = ""
            for pedaco in pedacos:
                corpo = pedaco[1:-1]
                corpo = re.sub(
                    r"\\([0-7]{1,3})",
                    lambda m: chr(int(m.group(1), 8)),
                    corpo,
                )
                corpo = (
                    corpo.replace("\\(", "(")
                    .replace("\\)", ")")
                    .replace("\\\\", "\\")
                    .replace("\\n", " ")
                )
                linha += _decodificar_texto_pdf(corpo.encode("latin-1", errors="replace"))
            if linha.strip():
                partes.append(linha.strip())
    return "\n".join(partes)


def _extrair_texto_pdf(caminho: Path) -> str:
    """Texto de um PDF: `pypdf` se estiver instalado, senão stdlib.

    O `pypdf` é necessário para o PDF real da Neon: ele guarda o
    texto em códigos hexadecimais (`<05> Tj`) com um mapa
    ToUnicode, que a rota só-biblioteca-padrão (que só lê
    `(texto) Tj`) não entende — sem ele, o texto vem vazio e o
    leitor voltava 0 movimentações. Para PDFs simples, a rota
    stdlib continua funcionando.
    """
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]

        return "\n".join(
            (pagina.extract_text() or "") for pagina in PdfReader(str(caminho)).pages
        )
    except ImportError:
        return _extrair_texto_pdf_stdlib(caminho)
    except Exception:
        # PDF estranho para o pypdf: tenta a rota stdlib antes de desistir.
        return _extrair_texto_pdf_stdlib(caminho)


def _normalizar_data(texto: str) -> str:
    """'05/12/2026' vira '2026-12-05'; '05/12' fica como está."""
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", texto):
        dia, mes, ano = texto.split("/")
        return f"{ano}-{mes}-{dia}"
    return texto


def _ler_movimentacoes_de_texto(texto: str) -> list[Movimentacao]:
    """Lê movimentações de linhas de texto (texto extraído de um PDF).

    Espera linhas como `05/12/2026 Pix recebido R$ 200,00` ou
    `05/12/2026 Mercado -R$ 450,50`. O valor é o último número
    monetário da linha; um `D` no fim marca saída, um `C` entrada.
    Se a descrição está numa linha e o valor na seguinte, as duas
    são juntadas.
    """
    movimentacoes: list[Movimentacao] = []
    pendente: str | None = None  # linha com data+descrição, à espera do valor
    for linha_bruta in texto.splitlines():
        linha = " ".join(linha_bruta.split())
        if not linha:
            continue
        data_match = _DATA_RE.search(linha)
        valor_match = list(_VALOR_RE.finditer(linha))
        if data_match and not valor_match and pendente is None:
            pendente = linha  # descrição sem valor: espera a próxima linha
            continue
        if pendente is not None and data_match is None:
            linha = f"{pendente} {linha}"  # junta descrição + valor
            pendente = None
            data_match = _DATA_RE.search(linha)
            valor_match = list(_VALOR_RE.finditer(linha))
        if not valor_match:
            pendente = None
            continue
        ultimo = valor_match[-1]
        token = ultimo.group(0)
        try:
            valor = ler_valor(token.rstrip("-") if token.endswith("-") else token)
        except (ValueError, TypeError):
            continue
        if token.endswith("-") or token.startswith("-"):
            valor = -abs(valor)
        resto = linha[ultimo.end():].strip()
        if resto.startswith("D") and valor > 0:
            valor = -valor  # "R$ 450,50 D" = débito = saída
        if valor == 0:
            continue
        descricao = linha
        if data_match:
            descricao = descricao.replace(data_match.group(0), " ", 1)
        descricao = descricao.replace(token, " ", 1)
        descricao = re.sub(r"\s+[CD]\s*$", "", descricao)  # tira o "C"/"D" do fim
        descricao = " ".join(descricao.replace("-", " ").split()).strip(" -")
        movimentacoes.append(
            Movimentacao(
                data=_normalizar_data(data_match.group(0)) if data_match else "",
                descricao=descricao or "Movimentação",
                valor=valor,
            )
        )
    return movimentacoes


def _eh_entrada_neon(descricao: str) -> bool:
    """Entrada ou saída no extrato da Neon, pela descrição.

    "PIX recebido", "TED recebido" e "PIX devolvido" são entradas;
    "PIX enviado", compra no cartão e aplicação são saídas.
    É só um palpite inicial — o saldo confirma, na função abaixo.
    """
    texto = (descricao or "").lower()
    return "recebido" in texto or "devolvido" in texto


def _ler_movimentacoes_neon(texto: str) -> list[Movimentacao]:
    """Lê o extrato real da Neon (o PDF que vem do app).

    O layout dele é uma tabela com as colunas
    Descrição | Data | Hora | Valor | Saldo | Cartão, por exemplo:
    `PIX enviado para ... 18/01/2026 21 22 R$ 26,96 R$ 8,04 -`
    O primeiro R$ é o valor da movimentação e o segundo é o
    saldo depois dela — o parser antigo pegava o último, ou
    seja, o saldo, e por isso errava tudo.

    O sinal (entrou/saiu) vem da variação do saldo: se o saldo
    subiu exatamente o valor, entrou; se caiu exatamente o
    valor, saiu. Na primeira linha, sem saldo anterior para
    comparar, vale a descrição ("recebido" = entrou).
    O cabeçalho de cada página ("Descrição Data Hora...") é
    cortado da descrição, para não sujar o nome da movimentação.
    """
    plano = re.sub(r"\s+", " ", texto.replace("\x00", " "))
    padrao = re.compile(
        r"(.+?)\s+(\d{2}/\d{2}/\d{4})\s+(\d{2})\s+(\d{2})\s+"
        r"R\$\s+([\d.]+,\d{2})\s+R\$\s+([\d.]+,\d{2})\s+-"
    )
    encontradas = padrao.findall(plano)
    if not encontradas:
        return []
    movimentacoes: list[Movimentacao] = []
    saldo_anterior: float | None = None
    for descricao_bruta, data, _hora, _minuto, valor_txt, saldo_txt in encontradas:
        descricao = descricao_bruta.strip()
        marcador = "Descrição Data Hora Valor Saldo Cartão"
        if marcador in descricao:
            descricao = descricao.rsplit(marcador, 1)[-1].strip()
        descricao = " ".join(descricao.split())
        valor = ler_valor(valor_txt)
        saldo = ler_valor(saldo_txt)
        if valor == 0:
            continue
        if saldo_anterior is None:
            entrou = _eh_entrada_neon(descricao)
        else:
            variacao = round(saldo - saldo_anterior, 2)
            if abs(variacao - valor) < 0.01:
                entrou = True
            elif abs(variacao + valor) < 0.01:
                entrou = False
            else:  # saldo não bateu: confia na descrição
                entrou = _eh_entrada_neon(descricao)
        saldo_anterior = saldo
        movimentacoes.append(
            Movimentacao(
                data=_normalizar_data(data),
                descricao=descricao or "Movimentação",
                valor=valor if entrou else -valor,
            )
        )
    return movimentacoes


def ler_extrato_pdf(caminho: str | Path) -> list[Movimentacao]:
    """Lê um extrato em PDF e devolve a lista de movimentações.

    Primeiro tenta o layout real da Neon (tabela com Valor e
    Saldo); se não for esse layout, usa o leitor genérico de
    linhas com data + valor (o PDF de exemplo do projeto).
    """
    texto = _extrair_texto_pdf(Path(caminho))
    neon = _ler_movimentacoes_neon(texto)
    if neon:
        return neon
    return _ler_movimentacoes_de_texto(texto)


# --- Ler o extrato (CSV ou PDF) ---

def _achar_coluna(nomes: list[str], *palavras: str) -> str | None:
    """Acha a coluna certa mesmo que o CSV venha com outro nome.

    O extrato da Neon pode chamar a coluna de "Data", "data",
    "Descrição" ou "Histórico" — procuramos por palavras-chave
    em vez de exigir o nome exato.
    """
    for nome in nomes:
        minusculo = nome.strip().lower()
        if any(palavra in minusculo for palavra in palavras):
            return nome
    return None


def ler_extrato(caminho: str | Path) -> list[Movimentacao]:
    """Lê um extrato (CSV ou PDF) e devolve a lista de movimentações.

    CSV: aceita separador "," ou ";" e valores em formato brasileiro.
    PDF: extrai o texto e lê as linhas com data + valor.
    Linhas sem valor são ignoradas.
    """
    caminho = Path(caminho)
    if caminho.suffix.lower() == ".pdf":
        return ler_extrato_pdf(caminho)
    texto = caminho.read_text(encoding="utf-8-sig")
    # Descobre o separador pela primeira linha ("," ou ";").
    primeira_linha = texto.splitlines()[0] if texto.splitlines() else ""
    delimitador = ";" if primeira_linha.count(";") > primeira_linha.count(",") else ","

    leitor = csv.DictReader(texto.splitlines(), delimiter=delimitador)
    if not leitor.fieldnames:
        return []
    coluna_data = _achar_coluna(leitor.fieldnames, "data", "date")
    coluna_descricao = _achar_coluna(leitor.fieldnames, "desc", "hist", "lan")
    coluna_valor = _achar_coluna(leitor.fieldnames, "valor", "value", "amount")

    movimentacoes: list[Movimentacao] = []
    for linha in leitor:
        if coluna_valor is None:
            break
        try:
            valor = ler_valor(linha[coluna_valor])
        except (ValueError, TypeError):
            continue  # linha sem valor válido: pula, não quebra o app
        if valor == 0:
            continue
        movimentacoes.append(
            Movimentacao(
                data=(linha[coluna_data] or "").strip() if coluna_data else "",
                descricao=(linha[coluna_descricao] or "").strip() if coluna_descricao else "",
                valor=valor,
            )
        )
    return movimentacoes


# --- Classificar gastos por categoria (a partir da descrição) ---
#
# Regra simples, fácil de mexer: cada categoria tem palavras-chave.
# Se a descrição contém uma delas, a movimentação cai naquela
# categoria; se não contém nenhuma, vai para "Outros". Entradas
# (valor positivo) sempre caem em "Entradas". Para personalizar,
# basta acrescentar palavras na lista da categoria — por exemplo,
# o nome do mercado onde o Gustavo costuma comprar.
# A comparação ignora maiúsculas e acentos ("Mercado" = "mercado").

import unicodedata


def _sem_acento(texto: str) -> str:
    """Tira acentos para comparar ('supermercado' acha 'supermercado')."""
    return "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )


CATEGORIAS = {
    "Mercado": ["mercado", "supermercado", "feira", "padaria", "acougue", "hortifruti"],
    "Moradia": ["aluguel", "condominio", "iptu", "luz", "energia", "agua", "esgoto", "gas"],
    "Alimentação": ["lanche", "restaurante", "ifood", "rappi", "delivery", "cafe", "cafeteria", "bar", "pizza"],
    "Transporte": ["uber", "99", "combustivel", "gasolina", "estacionamento", "passagem", "metro", "onibus", "trem", "pedagio"],
    "Contas": ["internet", "telefone", "celular", "plano", "assinatura", "netflix", "spotify", "streaming"],
    "Saúde": ["farmacia", "drogaria", "medico", "consulta", "exame", "dentista", "plano de saude"],
    "Lazer": ["cinema", "show", "jogo", "parque", "viagem", "hotel"],
    "Educação": ["curso", "escola", "faculdade", "livro"],
}


def classificar(descricao: str, valor: float) -> str:
    """Devolve a categoria de uma movimentação pela descrição e pelo sinal."""
    if valor > 0:
        return "Entradas"
    texto = _sem_acento((descricao or "").lower())
    for categoria, palavras in CATEGORIAS.items():
        if any(palavra in texto for palavra in palavras):
            return categoria
    return "Outros"


def gastos_por_categoria(movimentacoes: list[Movimentacao]) -> dict[str, float]:
    """Soma quanto saiu em cada categoria (valor positivo = quanto saiu).

    Devolve do maior gasto para o menor, para o Gustavo ver
    de cara para onde o dinheiro está indo.
    """
    totais: dict[str, float] = {}
    for m in movimentacoes:
        if m.valor >= 0:
            continue
        categoria = classificar(m.descricao, m.valor)
        totais[categoria] = totais.get(categoria, 0.0) + (-m.valor)
    return dict(sorted(totais.items(), key=lambda item: item[1], reverse=True))


# --- Resumir: o que entra, o que sai, o saldo ---

@dataclass
class Resumo:
    total_entradas: float
    total_saidas: float  # valor positivo: quanto saiu no total
    saldo: float
    quantidade: int

    def maiores_saidas(self, movimentacoes: list[Movimentacao], n: int = 5) -> list[Movimentacao]:
        """As n maiores saídas, da maior para a menor."""
        saidas = [m for m in movimentacoes if m.valor < 0]
        return sorted(saidas, key=lambda m: m.valor)[:n]


def resumir(movimentacoes: list[Movimentacao]) -> Resumo:
    """Soma entradas e saídas. Entrada = valor positivo; saída = negativo."""
    entradas = sum(m.valor for m in movimentacoes if m.valor > 0)
    saidas = -sum(m.valor for m in movimentacoes if m.valor < 0)
    return Resumo(
        total_entradas=entradas,
        total_saidas=saidas,
        saldo=entradas - saidas,
        quantidade=len(movimentacoes),
    )


# --- Contas a pagar: ler e ordenar por vencimento e urgência ---

def ler_contas(caminho: str | Path) -> list[Conta]:
    """Lê contas.csv (mesma estrutura do organizador de 2026-12-08)."""
    caminho = Path(caminho)
    if not caminho.exists():
        return []
    with caminho.open(encoding="utf-8-sig", newline="") as arquivo:
        leitor = csv.DictReader(arquivo)
        contas: list[Conta] = []
        for linha in leitor:
            nome = (linha.get("O que é") or "").strip()
            if not nome:
                continue
            try:
                contas.append(
                    Conta(
                        nome=nome,
                        tipo=(linha.get("Tipo (dívida / conta fixa)") or "").strip(),
                        valor_total=ler_valor(linha.get("Valor total (R$)") or "0"),
                        parcela=ler_valor(linha.get("Parcela (R$)") or "0"),
                        vencimento_dia=int(
                            re.sub(r"\D", "", linha.get("Vencimento (dia)") or "0") or 0
                        ),
                        pago=(linha.get("Pago?") or "").strip().lower() in ("sim", "s", "yes", "true", "1"),
                    )
                )
            except ValueError:
                continue
        return contas


def ordenar_contas(contas: list[Conta], hoje: date | None = None) -> list[Conta]:
    """Ordena as contas não pagas por urgência.

    Ordem: 1º as já vencidas neste mês, 2º as que vencem primeiro,
    3º as pagas (vão para o fim). É a mesma regra do organizador:
    vencimento mais próximo primeiro, com juros/multa e contas
    essenciais como critério de desempate na hora de decidir.
    """
    hoje = hoje or date.today()
    dia_hoje = hoje.day

    def chave(conta: Conta) -> tuple[int, int]:
        if conta.pago:
            return (2, conta.vencimento_dia)  # pagas: fim da lista
        vencida = 0 if conta.vencimento_dia < dia_hoje else 1
        return (vencida, conta.vencimento_dia)

    return sorted(contas, key=chave)


def total_a_pagar_no_mes(contas: list[Conta]) -> float:
    """Soma das parcelas das contas ainda não pagas."""
    return sum(c.parcela for c in contas if not c.pago)
