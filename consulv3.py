#!/usr/bin/env python3
"""
consul.py v6 — extração completa de dados
  [1] Telefone  -> phonenumbers (offline, todos os formatos) + Veriphone (todos os campos)
  [2] CPF       -> Hydra (nome, nascimento, sexo) + JSON completo
  [3] Nome      -> Hydra search (paginado)
  [4] CEP       -> ViaCEP (todos os campos)
  [5] Estado das chaves
  [6] Enriquecimento por telefone (DirectD) — requer DIRECTD_KEY
Sem argumentos: menu. Com argumentos: modo direto.
"""
import os, sys, json
import requests
import phonenumbers
from phonenumbers import (carrier, geocoder, timezone, number_type,
                          PhoneNumberType, PhoneNumberFormat)

# ----------------------------- CORES -----------------------------------
class C:
    R="\033[1;31m"; G="\033[1;32m"; Y="\033[1;33m"; B="\033[1;34m"
    M="\033[1;35m"; C="\033[1;36m"; W="\033[1;37m"
    DIM="\033[2m"; BOLD="\033[1m"; END="\033[0m"

BANNER = f"""{C.C}{C.BOLD}
   ██████╗ ██████╗ ███╗   ██╗███████╗██╗   ██╗██╗ █████╗
  ██╔══██╗██╔══██╗████╗  ██║██╔════╝██║   ██║██║██╔══██╗
  ██║  ██║██████╔╝██╔██╗ ██║███████╗██║   ██║██║███████║
  ██║  ██║██╔══██╗██║╚██╗██║╚════██║██║   ██║██║██╔══██║
  ██████╔╝██║  ██║██║ ╚████║███████║╚██████╔╝██║██║  ██║
  ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═══╝╚══════╝ ╚═════╝ ╚═╝╚═╝  ╚═╝{C.END}{C.DIM}
        consulta completa de dados com consentimento — v6{C.END}
"""
LINHA = f"{C.M}{'─' * 58}{C.END}"

# --------------------------- CONFIG ------------------------------------
VERIPHONE_KEY = os.environ.get("VERIPHONE_KEY")
HYDRA_KEY     = os.environ.get("HYDRA_KEY")
DIRECTD_KEY   = os.environ.get("DIRECTD_KEY")
HYDRA_BASE    = "https://api.hydracpf.com/v1"

TIPOS = {
    PhoneNumberType.FIXED_LINE: "fixo",
    PhoneNumberType.MOBILE: "móvel",
    PhoneNumberType.FIXED_LINE_OR_MOBILE: "fixo ou móvel",
    PhoneNumberType.TOLL_FREE: "número gratuito",
    PhoneNumberType.PREMIUM_RATE: "tarifa premium",
    PhoneNumberType.SHARED_COST: "custo partilhado",
    PhoneNumberType.VOIP: "VoIP",
    PhoneNumberType.PERSONAL_NUMBER: "número pessoal",
    PhoneNumberType.PAGER: "pager",
    PhoneNumberType.UAN: "UAN",
    PhoneNumberType.VOICEMAIL: "voicemail",
    PhoneNumberType.UNKNOWN: "desconhecido",
}

# --------------------------- UTILS -------------------------------------
def so_digitos(s):
    return "".join(c for c in str(s) if c.isdigit())

def cpf_valido(c):
    c = so_digitos(c)
    if len(c) != 11 or len(set(c)) == 1:
        return False
    for i in range(9, 11):
        s = sum(int(c[j]) * ((i + 1) - j) for j in range(i))
        d = (s * 10) % 11
        d = 0 if d == 10 else d
        if d != int(c[i]):
            return False
    return True

def mostrar(titulo, dados, raw=None):
    print(LINHA)
    print(f"{C.Y}{C.BOLD}  {titulo}{C.END}")
    print(LINHA)
    if isinstance(dados, dict):
        for k, v in dados.items():
            cor = C.G if v not in (None, "", "-", False) else C.R
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)
            print(f"  {C.C}{k:>28}{C.END} : {cor}{v}{C.END}")
    else:
        print(json.dumps(dados, indent=2, ensure_ascii=False))
    if raw is not None:
        print(f"\n  {C.DIM}[resposta completa da API]{C.END}")
        print(json.dumps(raw, indent=2, ensure_ascii=False))
    print(LINHA)

def pausa():
    input(f"\n{C.DIM}  [Enter para voltar ao menu]{C.END}")

def limpar(obj):
    """Remove chaves com valor vazio/None de dicionários (recursivo)."""
    if isinstance(obj, dict):
        return {k: limpar(v) for k, v in obj.items()
                if v not in (None, "", [], {})}
    if isinstance(obj, list):
        return [limpar(i) for i in obj]
    return obj

# --------------------------- TELEFONE ----------------------------------
def normalizar_tel(raw):
    raw = raw.strip()
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    if not raw.startswith("+"):
        for regiao in ("BR", "PT"):
            num = phonenumbers.parse(raw, regiao)
            if phonenumbers.is_valid_number(num):
                return (phonenumbers.format_number(
                            num, PhoneNumberFormat.E164), num)
        raise ValueError("Número inválido em BR e PT; inclui o código do país.")
    num = phonenumbers.parse(raw)
    if not phonenumbers.is_valid_number(num):
        raise ValueError("Número inválido segundo o plano de numeração.")
    return phonenumbers.format_number(num, PhoneNumberFormat.E164), num

def consultar_phone(raw):
    e164, num = normalizar_tel(raw)
    tz = ", ".join(timezone.time_zones_for_number(num))
    res = {
        "E.164": e164,
        "Internacional": phonenumbers.format_number(num, PhoneNumberFormat.INTERNATIONAL),
        "Nacional": phonenumbers.format_number(num, PhoneNumberFormat.NATIONAL),
        "RFC3966 (tel:)": phonenumbers.format_number(num, PhoneNumberFormat.RFC3966),
        "Código do país": f"+{num.country_code}",
        "Número nacional": num.national_number,
        "Prefixo de área": num.national_number and
            (str(num.national_number)[:2] if phonenumbers.region_code_for_number(num) == "BR"
             else (geocoder.description_for_number(num, "pt") or "-")),
        "País (ISO)": phonenumbers.region_code_for_number(num),
        "Região (plano)": geocoder.description_for_number(num, "pt") or "-",
        "Fuso horário": tz or "-",
        "Operadora original": carrier.name_for_number(num, "pt") or "-",
        "Tipo de linha": TIPOS.get(number_type(num), "?"),
        "É válido": phonenumbers.is_valid_number(num),
        "É possível": phonenumbers.is_possible_number(num),
    }
    if not VERIPHONE_KEY:
        res["Veriphone"] = "chave não configurada"
        return res, None
    try:
        r = requests.get("https://api.veriphone.io/v2/verify",
                         params={"key": VERIPHONE_KEY, "phone": e164}, timeout=20)
        d = r.json()
    except requests.RequestException as e:
        res["Veriphone erro"] = str(e)
        return res, None
    if r.status_code != 200 or "error" in d:
        res["Veriphone erro"] = d.get("error", {}).get("message", f"HTTP {r.status_code}")
        return res, None
    res.update({
        "Veriphone válida": d.get("phone_valid"),
        "Veriphone operadora": d.get("carrier"),
        "Veriphone tipo": d.get("type_text") or d.get("phone_type"),
        "Veriphone país": f'{d.get("country","-")} (+{d.get("country_prefix","?")})',
        "Veriphone região": d.get("region") or "-",
        "Veriphone cidade": d.get("city") or "-",
        "Veriphone fuso": d.get("timezone") or "-",
        "Veriphone prefixo área": d.get("area_code") or "-",
    })
    return res, d

# ------------------------------- CPF -----------------------------------
def consultar_cpf(raw):
    cpf = so_digitos(raw)
    res = {"CPF": cpf, "Válido (dígito)": cpf_valido(cpf)}
    if not cpf_valido(cpf):
        return res, None
    if not HYDRA_KEY:
        res["Hydra"] = "chave não configurada"
        return res, None
    try:
        r = requests.get(f"{HYDRA_BASE}/cpf/{cpf}",
                         headers={"x-api-key": HYDRA_KEY,
                                  "accept": "application/json"}, timeout=30)
        d = r.json()
    except requests.RequestException as e:
        res["Hydra erro"] = str(e)
        return res, None
    except ValueError:
        res["Hydra erro"] = f"resposta não-JSON (HTTP {r.status_code})"
        return res, None
    if r.status_code != 200 or not d.get("success"):
        err = d.get("error") or {}
        res["Hydra erro"] = err.get("code") or err.get("message") or f"HTTP {r.status_code}"
        return res, None
    dados = d.get("data", {})
    meta = d.get("meta") or {}
    res.update({
        "Nome completo": dados.get("nome_completo"),
        "Data de nascimento": dados.get("data_nascimento"),
        "Sexo": "Masculino" if dados.get("sexo") == "M"
               else "Feminino" if dados.get("sexo") == "F" else dados.get("sexo"),
        "Hydra request_id": meta.get("request_id"),
        "Hydra cache": meta.get("cached"),
        "Hydra timestamp": meta.get("timestamp"),
    })
    # campos extra que o provedor venha a acrescentar no futuro
    for k, v in dados.items():
        if k not in ("cpf", "nome_completo", "data_nascimento", "sexo") and v:
            res[f"Hydra extra: {k}"] = v
    return res, d

# ------------------------------ NOME -----------------------------------
def consultar_nome(q, limite=10):
    if not HYDRA_KEY:
        return {"erro": "HYDRA_KEY não configurada"}, None
    try:
        r = requests.get(f"{HYDRA_BASE}/name/search",
                         params={"q": q, "limit": limite},
                         headers={"x-api-key": HYDRA_KEY}, timeout=30)
        return r.json(), r.json()
    except requests.RequestException as e:
        return {"erro": str(e)}, None

# ------------------------------- CEP -----------------------------------
def consultar_cep(raw):
    cep = so_digitos(raw)
    res = {"CEP": cep}
    if len(cep) != 8:
        res["erro"] = "CEP deve ter 8 dígitos"
        return res, None
    try:
        r = requests.get(f"https://viacep.com.br/ws/{cep}/json/", timeout=15)
        d = r.json()
    except requests.RequestException as e:
        res["erro"] = str(e)
        return res, None
    if d.get("erro"):
        res["ViaCEP"] = "CEP não encontrado"
        return res, None
    res.update({
        "Logradouro": d.get("logradouro"),
        "Complemento": d.get("complemento") or "-",
        "Bloco/Unidade": d.get("unidade") or "-",
        "Bairro": d.get("bairro"),
        "Cidade": d.get("localidade"),
        "UF": d.get("uf"),
        "Estado": d.get("estado"),
        "Região": d.get("regiao"),
        "IBGE (município)": d.get("ibge"),
        "Código área cidade": d.get("ddd"),
        "SIAFI": d.get("gia") or d.get("siafi"),
    })
    return res, d

# ------------------- ENRIQUECIMENTO (DirectD, opcional) ----------------
def consultar_enriquecimento(raw):
    if not DIRECTD_KEY:
        return {"erro": "DIRECTD_KEY não configurada "
                        "(directd.com.br → Enriquecimento de Lead, R$0,16/consulta)"}, None
    e164, _ = normalizar_tel(raw)
    dig = e164.lstrip("+")
    ddd_num = dig[2:] if dig.startswith("55") else dig
    try:
        r = requests.get("https://apiv3.directd.com.br/api/EnriquecimentoLead",
                         params={"Celular": ddd_num, "Token": DIRECTD_KEY}, timeout=40)
    except requests.RequestException as e:
        return {"erro": str(e)}, None
    try:
        d = r.json()
    except ValueError:
        return {"erro": f"HTTP {r.status_code}: {r.text[:200]}"}, None
    if r.status_code != 200:
        return {"erro": f"HTTP {r.status_code}", "detalhe": d}, d
    # mapeia os campos típicos; mostra tudo no raw
    dados = d.get("data", d)
    res = {
        "CPF": dados.get("cpf") or dados.get("CPF"),
        "Nome": dados.get("nome") or dados.get("NOME"),
        "Nascimento": dados.get("nascimento") or dados.get("NASC"),
        "Nome da mãe": dados.get("nome_mae") or dados.get("NOME_MAE"),
    }
    return res, d

# ------------------------------ MENU -----------------------------------
def menu_phone():
    raw = input(f"\n{C.C}  Número (ex: +5577988240997): {C.END}").strip()
    if not raw:
        return
    try:
        res, rawd = consultar_phone(raw)
        mostrar("TELEFONE — DADOS COMPLETOS", res, rawd)
    except Exception as e:
        mostrar("TELEFONE", {"erro": str(e)})
    pausa()

def menu_cpf():
    raw = input(f"\n{C.C}  CPF: {C.END}").strip()
    if not raw:
        return
    res, rawd = consultar_cpf(raw)
    mostrar("CPF — DADOS COMPLETOS", res, rawd)
    pausa()

def menu_nome():
    raw = input(f"\n{C.C}  Nome (mín. 2 caracteres): {C.END}").strip()
    if not raw:
        return
    res, rawd = consultar_nome(raw)
    mostrar("BUSCA POR NOME", limpar(res), rawd)
    pausa()

def menu_cep():
    raw = input(f"\n{C.C}  CEP: {C.END}").strip()
    if not raw:
        return
    res, rawd = consultar_cep(raw)
    mostrar("ENDEREÇO — ViaCEP COMPLETO", res, rawd)
    pausa()

def menu_enriquecer():
    raw = input(f"\n{C.C}  Celular BR (DDD+número, ex: 77988240997): {C.END}").strip()
    if not raw:
        return
    res, rawd = consultar_enriquecimento(raw)
    mostrar("ENRIQUECIMENTO (DirectD)", res, rawd)
    pausa()

def menu_chaves():
    print(LINHA)
    print(f"{C.Y}  Estado das chaves{C.END}")
    for nome, val in (("Veriphone", VERIPHONE_KEY),
                      ("Hydra", HYDRA_KEY),
                      ("DirectD", DIRECTD_KEY)):
        estado = f"{C.G}OK{C.END}" if val else f"{C.R}não configurada{C.END}"
        print(f"    {nome:<10}: {estado}")
    print(LINHA)
    print(f"""{C.DIM}
  Para configurar:
    echo 'export VERIPHONE_KEY="..."' >> ~/.bashrc
    echo 'export HYDRA_KEY="..."' >> ~/.bashrc
    echo 'export DIRECTD_KEY="..."' >> ~/.bashrc   # opcional (pago)
    source ~/.bashrc
{C.END}""")
    pausa()

def item_menu(num, titulo, sub):
    return f"  {C.Y}{C.BOLD}[{num}]{C.END} {C.W}{titulo:<28}{C.END}{C.DIM}{sub}{C.END}"

MENU = f"""{BANNER}{LINHA}
{item_menu(1, "Telefone completo",   "formatos, região, operadora, fuso, Veriphone")}
{item_menu(2, "CPF completo",        "nome, nascimento, sexo + JSON Hydra")}
{item_menu(3, "Buscar por nome",     "Hydra search")}
{item_menu(4, "CEP completo",        "logradouro, bairro, IBGE, DDD, região")}
{item_menu(5, "Estado das chaves",   "verificar configuração")}
{item_menu(6, "Enriquecer celular",  "DirectD: CPF, nome, mãe (pago, opcional)")}
{item_menu(0, "Sair", "")}
{LINHA}"""

def menu():
    while True:
        print(MENU)
        op = input(f"  {C.M}{C.BOLD}▶ {C.END}").strip()
        acoes = {"1": menu_phone, "2": menu_cpf, "3": menu_nome,
                 "4": menu_cep, "5": menu_chaves, "6": menu_enriquecer}
        if op in acoes:
            acoes[op]()
        elif op in ("0", "q", "sair"):
            print(f"\n  {C.G}Até já!{C.END}\n")
            break
        else:
            print(f"  {C.R}Opção inválida.{C.END}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        if sys.argv[1].lower() in ("phone", "cpf", "cep", "nome", "enriquecer"):
            modo = sys.argv[1].lower()
            valor = sys.argv[2] if len(sys.argv) > 2 else ""
        else:
            valor = sys.argv[1]
            dig = so_digitos(valor)
            modo = ("phone" if valor.startswith(("+", "00"))
                    else "cpf" if len(dig) == 11 and cpf_valido(dig)
                    else "cep" if len(dig) == 8 else "phone")
        try:
            if modo == "phone":
                out, _ = consultar_phone(valor)
            elif modo == "cpf":
                out, _ = consultar_cpf(valor)
            elif modo == "cep":
                out, _ = consultar_cep(valor)
            elif modo == "enriquecer":
                out, _ = consultar_enriquecimento(valor)
            else:
                out, _ = consultar_nome(valor)
        except Exception as e:
            sys.exit(f"Erro: {e}")
        print(json.dumps(limpar(out), indent=2, ensure_ascii=False))
    else:
        menu()
