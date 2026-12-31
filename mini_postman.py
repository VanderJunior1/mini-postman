"""Mini Postman: cliente HTTP simples com interface gráfica."""
import http.client
import json
import os
import re
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText
from urllib.parse import quote, urlsplit

ARQUIVO = Path(__file__).with_name("colecao.json")
ARQ_VARS = Path(__file__).with_name("variaveis.json")

FUNDO, CAMPO, BORDA = "#1e1e2e", "#2a2a3c", "#45455e"
TEXTO, DESTAQUE = "#e4e4ef", "#7c6cf0"
FONTE, MONO = ("DejaVu Sans", 11), ("DejaVu Sans Mono", 11)

# ---------- arquivos ----------
def ler_json(arquivo):
    if not arquivo.exists():
        return {}
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        if not isinstance(dados, dict):
            raise ValueError("o conteúdo não é um objeto JSON")
        return dados
    except ValueError as e:
        copia = arquivo.with_name(f"{arquivo.name}.corrompido-{time.strftime('%Y%m%d-%H%M%S')}")
        arquivo.rename(copia)
        messagebox.showwarning("Arquivo inválido",
                               f"Não consegui ler {arquivo.name}: {e}\n\n"
                               f"Ele foi guardado como {copia.name} e o programa vai começar sem esses dados.")
        return {}

def gravar_json(arquivo, dados):
    # Grava em um temporário e troca no final, para nunca deixar o arquivo pela metade.
    # Só o dono pode ler (0600), pois pode haver tokens.
    temporario = arquivo.with_name(arquivo.name + ".tmp")
    temporario.unlink(missing_ok=True)
    with open(os.open(temporario, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        json.dump(dados, f, indent=2, ensure_ascii=False)
    os.replace(temporario, arquivo)

# ---------- body simplificado ----------
# Vírgula ou quebra de linha só separa campos quando vem outra "chave:" depois.
# Trechos entre aspas são consumidos inteiros, para não serem cortados.
SEPARADOR = re.compile(r'''"(?:\\.|[^"\\])*"|([,\n])(?=\s*[^\s,:"\[\]{}][^,:\n"\[\]{}]*:(?!//))''')

def separar_campos(texto):
    inicio = 0
    for m in SEPARADOR.finditer(texto):
        if m.group(1):
            yield texto[inicio:m.start()]
            inicio = m.end()
    yield texto[inicio:]

def converter_valor(valor):
    if re.fullmatch(r"\d{11}|\d{14}", valor):  # CPF, celular ou CNPJ: mantém como texto
        return valor
    try:
        return json.loads(valor)
    except ValueError:
        return valor

def converter_body(texto):
    """Converte "nome: Ana, idade: 3" em JSON. Se não for esse formato, devolve o texto como está."""
    if texto.lstrip().startswith(("{", "[")):
        return texto
    dados = {}
    for item in separar_campos(texto):
        item = item.strip().rstrip(",")
        if not item:
            continue
        chave, separador, valor = item.partition(":")
        if not separador:
            return texto
        dados[chave.strip()] = converter_valor(valor.strip())
    return json.dumps(dados, ensure_ascii=False)

# ---------- requisição HTTP ----------
def ler_headers(texto):
    headers = {}
    for linha in texto.splitlines():
        if ":" in linha:
            nome, valor = linha.split(":", 1)
            headers[nome.strip()] = valor.strip()
    return headers

def enviar_http(metodo, url, texto_headers, texto):
    """Envia a requisição e devolve (status, conteúdo)."""
    url = url.strip()
    if not re.match(r"https?://", url, re.IGNORECASE):
        url = "http://" + url
    u = urlsplit(url)
    caminho = (u.path or "/") + ("?" + u.query if u.query else "")
    caminho = quote(caminho, safe="/?&=%:@!$'()*+,;-._~[]")

    headers = ler_headers(texto_headers)
    if not texto.strip():
        texto = ""
    if texto and not any(n.lower() == "content-type" for n in headers):
        texto = converter_body(texto)
        headers["Content-Type"] = "application/json"
    body = texto.encode("utf-8") if texto else None

    Conexao = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    conn = Conexao(u.netloc, timeout=30)
    try:
        inicio = time.perf_counter()
        conn.request(metodo, caminho, body=body, headers=headers)
        r = conn.getresponse()
        conteudo = r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")
        tempo = round((time.perf_counter() - inicio) * 1000)
    finally:
        conn.close()

    try:
        conteudo = json.dumps(json.loads(conteudo), indent=2, ensure_ascii=False)
    except ValueError:
        pass
    destino = r.getheader("Location")
    seta = f" → {destino}" if destino and 300 <= r.status < 400 else ""
    return f"{r.status} {r.reason} ({tempo} ms){seta}", conteudo

# ---------- variáveis ----------
def substituir(texto, variaveis):
    """Troca cada {{nome}} pelo valor da variável."""
    def trocar(m):
        if m.group(1) not in variaveis:
            raise ValueError(f"Variável '{m.group(1)}' não definida. Requisição não enviada.")
        return str(variaveis[m.group(1)])
    return re.sub(r"\{\{(\w+)\}\}", trocar, texto)

def separar_capturas(texto_headers):
    """Separa as linhas "@nome = caminho" dos headers de verdade."""
    capturas, linhas = [], []
    for linha in texto_headers.splitlines():
        if linha.strip().startswith("@"):
            nome, _, caminho = linha.strip()[1:].partition("=")
            capturas.append((nome.strip(), caminho.strip()))
        else:
            linhas.append(linha)
    return capturas, "\n".join(linhas)

def buscar_valor(conteudo, caminho):
    """Busca um caminho como "data.itens.0.id" na resposta JSON."""
    valor = json.loads(conteudo)
    for parte in caminho.split("."):
        valor = valor[int(parte)] if isinstance(valor, list) else valor[parte]
    return str(valor)

def fazer_requisicao(metodo, url, texto_headers, texto, variaveis):
    """Envia com as variáveis aplicadas e devolve (status, conteúdo, variáveis capturadas)."""
    capturas, texto_headers = separar_capturas(texto_headers)
    status, conteudo = enviar_http(metodo, substituir(url, variaveis),
                                   substituir(texto_headers, variaveis),
                                   substituir(texto, variaveis))
    capturadas = {}
    if status.startswith("2"):
        for nome, caminho in capturas:
            try:
                capturadas[nome] = buscar_valor(conteudo, caminho)
                status += f" | {nome} salvo"
            except (ValueError, KeyError, IndexError, TypeError):
                status += f" | não achei '{caminho}' na resposta"
    return status, conteudo, capturadas

# ---------- envio pela janela ----------
def ler_campos():
    return {"metodo": metodo.get(), "url": url.get(),
            "headers": headers.get("1.0", "end-1c"),
            "body": body.get("1.0", "end-1c")}

def enviar(event=None):
    if str(botao["state"]) == "disabled":
        return "break"
    c = ler_campos()
    saida = []

    def trabalhar():  # roda em outra thread: não pode mexer na interface
        try:
            texto_status, conteudo, capturadas = fazer_requisicao(
                c["metodo"], c["url"], c["headers"], c["body"], variaveis)
            if capturadas:
                variaveis.update(capturadas)
                gravar_json(ARQ_VARS, variaveis)
            saida.append((texto_status, conteudo))
        except Exception as e:
            saida.append(("Erro", str(e)))

    def verificar():
        if not saida:
            janela.after(100, verificar)
            return
        status.config(text=saida[0][0])
        resposta.delete("1.0", "end")
        resposta.insert("1.0", saida[0][1])
        botao.config(state="normal")

    botao.config(state="disabled")
    status.config(text="Enviando...")
    threading.Thread(target=trabalhar, daemon=True).start()
    verificar()
    return "break"

# ---------- coleção ----------
def gravar_colecao():
    gravar_json(ARQUIVO, colecao)
    nomes.config(values=sorted(colecao))

def salvar(event=None):
    global aberta
    nome = nomes.get().strip()
    if not nome:
        status.config(text="Digite um nome para a requisição antes de salvar")
        return "break"
    nova = ler_campos()
    if (nome in colecao and nome != aberta and colecao[nome] != nova
            and not messagebox.askyesno("Substituir", f"Já existe '{nome}'. Substituir?")):
        return "break"
    colecao[nome] = nova
    aberta = nome
    gravar_colecao()
    status.config(text=f"Salvo: {nome}")
    return "break"

def carregar(event=None):
    global aberta
    aberta = nomes.get()
    item = colecao[aberta]
    metodo.set(item["metodo"])
    url.delete(0, "end")
    url.insert(0, item["url"])
    for campo, chave in ((headers, "headers"), (body, "body")):
        campo.delete("1.0", "end")
        campo.insert("1.0", item[chave])
    resposta.delete("1.0", "end")
    status.config(text="")

def excluir():
    nome = nomes.get().strip()
    if nome in colecao and messagebox.askyesno("Excluir", f"Excluir '{nome}'?"):
        del colecao[nome]
        nomes.set("")
        gravar_colecao()
        status.config(text=f"Excluído: {nome}")

# ---------- Ctrl+A e links ----------
def selecionar_tudo(event):
    w = event.widget
    if isinstance(w, tk.Text):
        w.tag_add("sel", "1.0", "end-1c")
    else:
        w.select_range(0, "end")
    return "break"

def marcar_links(event=None):
    if not resposta.edit_modified():
        return
    resposta.tag_remove("link", "1.0", "end")
    for m in re.finditer(r"""https?://[^\s"'<>]+""", resposta.get("1.0", "end-1c")):
        link = m.group().rstrip(".,;:)]}")
        inicio = f"1.0+{m.start()}c"
        resposta.tag_add("link", inicio, f"{inicio}+{len(link)}c")
    resposta.edit_modified(False)

def abrir_link(event):
    trecho = resposta.tag_prevrange("link", "current+1c")
    if trecho:
        webbrowser.open(resposta.get(*trecho))

# ---------- componentes ----------
def aplicar_estilo():
    janela.configure(bg=FUNDO)
    estilo = ttk.Style()
    estilo.theme_use("clam")
    estilo.configure(".", background=FUNDO, foreground=TEXTO, font=FONTE)
    estilo.configure("TEntry", fieldbackground=CAMPO, insertcolor=TEXTO,
                     bordercolor=BORDA, lightcolor=CAMPO, darkcolor=CAMPO, padding=8)
    estilo.configure("TCombobox", fieldbackground=CAMPO, background=CAMPO,
                     arrowcolor=TEXTO, bordercolor=BORDA,
                     lightcolor=CAMPO, darkcolor=CAMPO, padding=8)
    estilo.map("TCombobox", fieldbackground=[("readonly", CAMPO)],
               foreground=[("readonly", TEXTO)],
               selectbackground=[("readonly", CAMPO)],
               selectforeground=[("readonly", TEXTO)])
    estilo.configure("TButton", background=DESTAQUE, foreground="white", borderwidth=0,
                     padding=(20, 9), font=("DejaVu Sans", 11, "bold"))
    estilo.map("TButton", background=[("disabled", BORDA), ("active", "#9488f5")])
    janela.option_add("*TCombobox*Listbox.background", CAMPO)
    janela.option_add("*TCombobox*Listbox.foreground", TEXTO)

def caixa(titulo, altura):
    ttk.Label(janela, text=titulo).pack(anchor="w", padx=8)
    campo = ScrolledText(janela, height=altura, undo=True, font=MONO,
                         bg=CAMPO, fg=TEXTO, insertbackground=TEXTO,
                         relief="flat", padx=10, pady=8, selectbackground=DESTAQUE,
                         highlightthickness=1, highlightbackground=BORDA,
                         highlightcolor=DESTAQUE)
    campo.frame.config(bg=FUNDO)
    campo.vbar.config(bg=BORDA, troughcolor=FUNDO, activebackground=DESTAQUE,
                      relief="flat", borderwidth=0, highlightthickness=0)
    campo.pack(fill="both", expand=True, padx=8, pady=(0, 8))
    campo.bind("<Control-Return>", enviar)
    return campo

def dica(widget, texto):
    caixinha = None

    def mostrar(event):
        nonlocal caixinha
        esconder()
        caixinha = tk.Toplevel(widget)
        caixinha.wm_overrideredirect(True)  # sem barra de título
        tk.Label(caixinha, text=texto, bg=BORDA, fg="white",
                 font=("DejaVu Sans", 10), padx=8, pady=4).pack()
        caixinha.update_idletasks()
        x = widget.winfo_rootx() + widget.winfo_width() - caixinha.winfo_reqwidth()
        y = widget.winfo_rooty() + widget.winfo_height() + 4
        caixinha.wm_geometry(f"+{x}+{y}")

    def esconder(event=None):
        nonlocal caixinha
        if caixinha:
            caixinha.destroy()
            caixinha = None

    widget.bind("<Enter>", mostrar)
    widget.bind("<Leave>", esconder)
    widget.bind("<ButtonPress>", esconder)

# ---------- janela ----------
janela = tk.Tk()
janela.title("Mini Postman")
janela.geometry("850x700")
aplicar_estilo()

barra = ttk.Frame(janela)
barra.pack(fill="x", padx=8, pady=(8, 0))
ttk.Label(barra, text="Coleção").pack(side="left")
nomes = ttk.Combobox(barra, font=FONTE)
nomes.pack(side="left", fill="x", expand=True, padx=8)
ttk.Button(barra, text="Salvar", command=salvar).pack(side="left")
ttk.Button(barra, text="Excluir", command=excluir).pack(side="left", padx=(8, 0))

topo = ttk.Frame(janela)
topo.pack(fill="x", padx=8, pady=8)
metodo = ttk.Combobox(topo, width=9, state="readonly", font=FONTE,
                      values=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"])
metodo.set("GET")
metodo.pack(side="left")
url = ttk.Entry(topo, font=MONO)
url.insert(0, "http://localhost:8080/")
url.pack(side="left", fill="x", expand=True, padx=8)
botao = ttk.Button(topo, text="Enviar", command=enviar)
botao.pack(side="left")
dica(botao, "Enviar (Ctrl+Enter)")

headers = caixa("Headers (Nome: valor, um por linha)", 4)
body = caixa("Body", 8)
status = ttk.Label(janela, text="", font=("TkDefaultFont", 12, "bold"))
status.pack(anchor="w", padx=8)
resposta = caixa("Resposta", 15)

# ---------- atalhos e eventos ----------
nomes.bind("<<ComboboxSelected>>", carregar)
url.bind("<Return>", enviar)
janela.bind_all("<Control-s>", salvar)
janela.bind_all("<Control-q>", lambda e: janela.destroy())
janela.bind_all("<Control-Q>", lambda e: janela.destroy())  # com Caps Lock
for w in (url, headers, body, resposta):
    w.bind("<Control-a>", selecionar_tudo)
    w.bind("<Control-A>", selecionar_tudo)  # com Caps Lock

resposta.tag_config("link", foreground="#8ab4f8", underline=True)
resposta.tag_bind("link", "<Button-1>", abrir_link)
resposta.tag_bind("link", "<Enter>", lambda e: resposta.config(cursor="hand2"))
resposta.tag_bind("link", "<Leave>", lambda e: resposta.config(cursor="xterm"))
resposta.bind("<<Modified>>", marcar_links)

# ---------- dados salvos ----------
colecao = ler_json(ARQUIVO)
variaveis = ler_json(ARQ_VARS)
aberta = None  # nome da requisição carregada ou salva por último
nomes.config(values=sorted(colecao))

janela.mainloop()
